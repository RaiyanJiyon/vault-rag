import json
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import CurrentUser
from app.core.metrics import metrics
from app.core.permissions import get_allowed_departments
from app.core.rate_limit import query_rate_limiter
from app.models.conversation import Conversation, ConversationMessage
from app.schemas.query import QueryRequest, QueryResponse, SourceCitationResponse
from app.services.audit import AuditAction, AuditEventData, record_audit_event
from app.services.guardrails import (
    DEFAULT_REFUSAL_MESSAGE,
    REFUSAL_REASON_SENSITIVE,
    contains_sensitive_leak,
    sensitive_query_guard,
)
from app.services.rag import (
    build_rag_prompt,
    calculate_confidence_score,
    ollama_service,
    rag_pipeline,
)
from app.services.rag.answer_validation import (
    contains_redaction_placeholder,
    find_unsupported_quantities,
    generate_grounded_answer,
    select_used_chunks,
    strip_inline_source_references,
)
from app.services.rag.pipeline import INSUFFICIENT_CONTEXT_ANSWER, build_retrieval_query, resolve_authorized_documents
from app.services.retrieval import retriever_service
from app.services.retrieval.retriever import RetrievedChunk

logger = logging.getLogger(__name__)
router = APIRouter()


def _conversation_title(query_text: str) -> str:
    title = " ".join(query_text.split())
    if len(title) > 120:
        title = title[:117].rsplit(" ", 1)[0] or title[:117]
    return title


async def _retrieve_by_strategy(
    query_text: str,
    strategy: str,
    top_k: int,
    allowed_departments: list[str] | None,
) -> list[RetrievedChunk]:
    if strategy == "semantic":
        return await retriever_service.retrieve_semantic(
            query_text,
            top_k=top_k,
            allowed_departments=allowed_departments,
        )
    if strategy == "keyword":
        return await retriever_service.retrieve_keyword(
            query_text,
            top_k=top_k,
            allowed_departments=allowed_departments,
        )
    return await retriever_service.retrieve_hybrid(
        query_text,
        top_k=top_k,
        allowed_departments=allowed_departments,
    )


@dataclass(slots=True)
class _StreamAuditPayload:
    query_id: str
    confidence_score: int | None
    is_refusal: bool
    refusal_reason: str | None = None
    source_refs: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class _ConversationMessagePayload:
    role: str
    content: str
    sources: list[dict[str, Any]] = field(default_factory=list)
    confidence_score: int | None = None
    is_refusal: bool = False
    refusal_reason: str | None = None
    latency_ms: int | None = None


async def _record_stream_response(
    db: AsyncSession,
    request: Request,
    current_user: CurrentUser,
    audit_payload: _StreamAuditPayload,
) -> None:
    response_metadata: dict[str, object] = {
        "query_id": audit_payload.query_id,
        "confidence_score": audit_payload.confidence_score,
        "is_refusal": audit_payload.is_refusal,
    }
    if audit_payload.refusal_reason is not None:
        response_metadata["refusal_reason"] = audit_payload.refusal_reason
    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.RESPONSE_GENERATED,
            actor_id=current_user.id,
            actor_email=current_user.email,
            response_metadata=response_metadata,
            source_refs=audit_payload.source_refs,
            success=True,
        ),
        request=request,
    )
    await db.commit()


_STREAM_HOLD_RE = re.compile(
    r"(?i)"
    r"<[A-Z0-9_]*$|"
    r"[\[(]\s*(?:s(?:o(?:u(?:r(?:c(?:e)?)?)?)?|u(?:p(?:p(?:o(?:r(?:t(?:e(?:d)?)?)?)?)?)?)?|e(?:e)?)?|p(?:e(?:r)?)?|f(?:r(?:o(?:m)?)?)?)?$|"
    r"[\[(]\s*(?:(?:supported\s+by|see|per|from)\s+)?source(?:\s+\[?\d*\]?)?$|"
    r"\bsource(?:\s+\[?\d*)?$|"
    r"\b(?:account|acct|routing)[^.\n]{0,30}$|"
    r"\b\d{1,3}(?:-\d{0,2}(?:-\d{0,4})?)?$|"
    r"\b\d{4,17}$"
)


def _find_stream_hold_index(text: str) -> int | None:
    """Return buffer index from which to hold potential PII, placeholders, or `Source [N]` tags."""
    match = _STREAM_HOLD_RE.search(text)
    return match.start() if match else None


async def _record_conversation_message(
    db: AsyncSession,
    conversation: Conversation | None,
    message: _ConversationMessagePayload,
    *,
    commit: bool = True,
) -> None:
    if conversation is None:
        return
    db.add(
        ConversationMessage(
            conversation_id=conversation.id,
            role=message.role,
            content=message.content,
            sources=message.sources,
            confidence_score=message.confidence_score,
            is_refusal=message.is_refusal,
            refusal_reason=message.refusal_reason,
            latency_ms=message.latency_ms,
        )
    )
    conversation.updated_at = datetime.now(UTC)
    if commit:
        await db.commit()
    else:
        await db.flush()


async def _load_conversation_history(
    db: AsyncSession,
    conversation_id: uuid.UUID,
    *,
    before_message: ConversationMessage | None = None,
) -> list[tuple[str, str]]:
    """Fetch up to 4 recent non-refusal prior turns in chronological order."""
    conditions = [
        ConversationMessage.conversation_id == conversation_id,
        ConversationMessage.is_refusal.is_(False),
    ]
    if before_message is not None:
        conditions.append(tuple_(ConversationMessage.created_at, ConversationMessage.id) < tuple_(before_message.created_at, before_message.id))
    stmt = select(ConversationMessage).where(*conditions).order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc()).limit(4)
    rows = list((await db.execute(stmt)).scalars().all())
    rows.reverse()
    return [(msg.role, msg.content) for msg in rows]


async def _prepare_conversation(
    payload: QueryRequest,
    current_user: CurrentUser,
    db: AsyncSession,
    allowed_departments: list[str] | None,
    is_sensitive: bool,
) -> tuple[Conversation | None, list[tuple[str, str]]]:
    if payload.conversation_id is None:
        if payload.replace_message_id is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A conversation is required to edit a prompt")
        return None, []
    if current_user.role not in {"user", "hr_manager"}:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    result = await db.execute(
        select(Conversation).where(
            Conversation.id == payload.conversation_id,
            Conversation.owner_id == current_user.id,
        )
    )
    conversation = result.scalar_one_or_none()
    if conversation is None or not set(conversation.allowed_departments).issubset(allowed_departments or []):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    safe_query = "Sensitive question (redacted)" if is_sensitive else payload.query
    if payload.replace_message_id is not None:
        target_result = await db.execute(
            select(ConversationMessage).where(
                ConversationMessage.id == payload.replace_message_id,
                ConversationMessage.conversation_id == conversation.id,
                ConversationMessage.role == "user",
            )
        )
        target_message = target_result.scalar_one_or_none()
        latest_user_result = await db.execute(
            select(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == conversation.id,
                ConversationMessage.role == "user",
            )
            .order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc())
            .limit(1)
        )
        latest_user_message = latest_user_result.scalar_one_or_none()
        if target_message is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt not found")
        if latest_user_message is None or latest_user_message.id != target_message.id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only the latest prompt can be edited")

        history = await _load_conversation_history(db, conversation.id, before_message=target_message)
        if conversation.title == _conversation_title(target_message.content):
            conversation.title = _conversation_title(safe_query)
        target_message.content = safe_query
        conversation.updated_at = datetime.now(UTC)
        await db.execute(
            delete(ConversationMessage).where(
                ConversationMessage.conversation_id == conversation.id,
                tuple_(ConversationMessage.created_at, ConversationMessage.id) > tuple_(target_message.created_at, target_message.id),
            )
        )
        await db.flush()
        return conversation, history

    history = await _load_conversation_history(db, conversation.id)
    if conversation.title == "New chat":
        conversation.title = _conversation_title(safe_query)
    await _record_conversation_message(
        db,
        conversation,
        _ConversationMessagePayload(role="user", content=safe_query),
        commit=False,
    )
    return conversation, history


@router.post(
    "",
    response_model=QueryResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit query and receive RAG answer",
    dependencies=[Depends(query_rate_limiter)],
)
async def submit_query(
    payload: QueryRequest,
    request: Request,
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> QueryResponse:
    """Submit a question and receive a grounded, department-isolated RAG answer with citations."""
    allowed_departments = get_allowed_departments(current_user)

    # 1. Audit event: QUERY_SUBMITTED (redact raw query text when sensitive guard matches)
    pre_guard = sensitive_query_guard.evaluate(payload.query)
    logged_query = "[REDACTED_SENSITIVE_QUERY]" if pre_guard.is_sensitive else payload.query
    conversation, history = await _prepare_conversation(payload, current_user, db, allowed_departments, pre_guard.is_sensitive)
    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.QUERY_SUBMITTED,
            actor_id=current_user.id,
            actor_email=current_user.email,
            request_metadata={
                "query": logged_query,
                "options": payload.options.model_dump(),
            },
            success=True,
        ),
        request=request,
    )

    # 2. Execute RAG pipeline with department RBAC
    try:
        result = await rag_pipeline.execute(
            query=payload.query,
            db=db,
            top_k=payload.options.top_k,
            strategy=payload.options.retrieval_strategy,
            allowed_departments=allowed_departments,
            rerank=payload.options.rerank,
            history=history,
        )
    except httpx.TimeoutException as err:
        logger.warning("RAG pipeline timed out: %s", err)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Inference service timed out. Please try again.",
        ) from err
    except httpx.HTTPError as err:
        logger.error("RAG upstream HTTP failure: %s", err)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Upstream retrieval or inference service unavailable.",
        ) from err

    # 3. Audit event: RESPONSE_GENERATED
    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.RESPONSE_GENERATED,
            actor_id=current_user.id,
            actor_email=current_user.email,
            response_metadata={
                "query_id": result.query_id,
                "confidence_score": result.confidence_score,
                "is_refusal": result.is_refusal,
                "refusal_reason": result.refusal_reason,
            },
            source_refs=[{"document_id": s.document_id, "chunk_index": s.chunk_index} for s in result.sources],
            success=True,
        ),
        request=request,
    )
    if conversation is not None:
        await _record_conversation_message(
            db,
            conversation,
            _ConversationMessagePayload(
                role="assistant",
                content=result.answer,
                sources=[
                    {
                        "document_id": s.document_id,
                        "document_filename": s.document_filename,
                        "chunk_index": s.chunk_index,
                        "page_number": s.page_number,
                        "section": s.section,
                        "relevance_score": s.relevance_score,
                    }
                    for s in result.sources
                ],
                confidence_score=result.confidence_score,
                is_refusal=result.is_refusal,
                refusal_reason=result.refusal_reason,
            ),
            commit=False,
        )
    await db.commit()

    return QueryResponse(
        query_id=result.query_id,
        answer=result.answer,
        confidence_score=result.confidence_score,
        is_refusal=result.is_refusal,
        refusal_reason=result.refusal_reason,
        sources=[
            SourceCitationResponse(
                document_id=s.document_id,
                document_filename=s.document_filename,
                chunk_index=s.chunk_index,
                page_number=s.page_number,
                section=s.section,
                relevance_score=s.relevance_score,
            )
            for s in result.sources
        ],
        retrieval_metadata=result.retrieval_metadata,
    )


@dataclass(slots=True)
class _StreamContext:
    query_id: str
    query: str
    strategy: str
    start_time: float
    request: Request
    current_user: CurrentUser
    db: AsyncSession
    conversation: Conversation | None
    history: list[tuple[str, str]] = field(default_factory=list)


async def _emit_stream_refusal(
    ctx: _StreamContext,
    *,
    answer: str,
    refusal_reason: str | None,
    outcome: str,
) -> AsyncIterator[str]:
    elapsed = time.perf_counter() - ctx.start_time
    total_latency_ms = round(elapsed * 1000)
    metrics.rag_queries_total.inc(strategy=ctx.strategy, outcome=outcome)
    metrics.rag_query_duration_seconds.observe(elapsed, strategy=ctx.strategy)
    await _record_stream_response(
        ctx.db,
        ctx.request,
        ctx.current_user,
        _StreamAuditPayload(
            query_id=ctx.query_id,
            confidence_score=None,
            is_refusal=True,
            refusal_reason=refusal_reason,
        ),
    )
    await _record_conversation_message(
        ctx.db,
        ctx.conversation,
        _ConversationMessagePayload(
            role="assistant",
            content=answer,
            is_refusal=True,
            refusal_reason=refusal_reason,
            latency_ms=total_latency_ms,
        ),
    )
    refusal_data = json.dumps(
        {
            "query_id": ctx.query_id,
            "answer": answer,
            "refusal_reason": refusal_reason,
            "is_refusal": True,
        }
    )
    yield f"event: refusal\ndata: {refusal_data}\n\n"
    yield f"event: done\ndata: {json.dumps({'finish_reason': 'refusal', 'latency_ms': max(1, total_latency_ms)})}\n\n"


async def _emit_insufficient_context(
    ctx: _StreamContext,
    metadata_event: str,
) -> AsyncIterator[str]:
    yield f"event: metadata\ndata: {metadata_event}\n\n"
    yield f"event: token\ndata: {json.dumps({'token': INSUFFICIENT_CONTEXT_ANSWER})}\n\n"
    elapsed = time.perf_counter() - ctx.start_time
    total_latency_ms = round(elapsed * 1000)
    metrics.rag_queries_total.inc(strategy=ctx.strategy, outcome="insufficient_context")
    metrics.rag_query_duration_seconds.observe(elapsed, strategy=ctx.strategy)
    await _record_stream_response(
        ctx.db,
        ctx.request,
        ctx.current_user,
        _StreamAuditPayload(query_id=ctx.query_id, confidence_score=0, is_refusal=False),
    )
    await _record_conversation_message(
        ctx.db,
        ctx.conversation,
        _ConversationMessagePayload(
            role="assistant",
            content=INSUFFICIENT_CONTEXT_ANSWER,
            confidence_score=0,
            latency_ms=total_latency_ms,
        ),
    )
    yield f"event: done\ndata: {json.dumps({'finish_reason': 'stop', 'latency_ms': total_latency_ms})}\n\n"


def _split_stream_pending(pending: str) -> tuple[str, str]:
    """Split safe prefix from any incomplete PII, placeholder, or `Source [N]` tail."""
    hold_idx = _find_stream_hold_index(pending)
    if hold_idx is None:
        return pending, ""
    if hold_idx > 0:
        return pending[:hold_idx], pending[hold_idx:]
    return "", pending


def _sanitize_stream_text(text: str) -> tuple[str, bool]:
    """Check for leaks/placeholders and strip inline `Source [N]` labels."""
    if contains_sensitive_leak(text) or contains_redaction_placeholder(text):
        return "", True
    cleaned = strip_inline_source_references(text) if "source" in text.lower() else text
    return cleaned, False


async def _record_stream_success(
    ctx: _StreamContext,
    full_answer: str,
    sources_payload: list[dict[str, Any]],
    confidence: int,
) -> int:
    elapsed = time.perf_counter() - ctx.start_time
    total_latency_ms = round(elapsed * 1000)
    metrics.rag_queries_total.inc(strategy=ctx.strategy, outcome="answered")
    metrics.rag_query_duration_seconds.observe(elapsed, strategy=ctx.strategy)
    source_refs = [{"document_id": s["document_id"], "chunk_index": s["chunk_index"]} for s in sources_payload]
    await _record_stream_response(
        ctx.db,
        ctx.request,
        ctx.current_user,
        _StreamAuditPayload(
            query_id=ctx.query_id,
            confidence_score=confidence,
            is_refusal=False,
            source_refs=source_refs,
        ),
    )
    await _record_conversation_message(
        ctx.db,
        ctx.conversation,
        _ConversationMessagePayload(
            role="assistant",
            content=full_answer,
            sources=sources_payload,
            confidence_score=confidence,
            is_refusal=False,
            latency_ms=total_latency_ms,
        ),
    )
    return total_latency_ms


async def _iter_safe_stream_tokens(prompt: str) -> AsyncIterator[tuple[str, bool]]:
    """Yield `(safe_text, leaked)` pairs token-by-token using a rolling PII/placeholder lookahead."""
    pending = ""
    async for token in ollama_service.generate_stream(prompt):
        pending += token
        if contains_sensitive_leak(pending) or contains_redaction_placeholder(pending):
            yield "", True
            return

        safe_chunk, pending = _split_stream_pending(pending)
        if not safe_chunk:
            continue
        cleaned, chunk_leaked = _sanitize_stream_text(safe_chunk)
        if chunk_leaked:
            yield "", True
            return
        if cleaned:
            yield cleaned, False

    if pending:
        cleaned, tail_leaked = _sanitize_stream_text(pending)
        if tail_leaked:
            yield "", True
            return
        if cleaned:
            yield cleaned, False


async def _stream_rag_answer(
    ctx: _StreamContext,
    chunks: list[RetrievedChunk],
    sources_payload: list[dict[str, Any]],
) -> AsyncIterator[str]:
    prompt = build_rag_prompt(ctx.query, chunks, history=ctx.history)
    initial_meta = json.dumps({"query_id": ctx.query_id, "sources": [], "confidence_score": None, "is_refusal": False})
    emitted_parts: list[str] = []
    metadata_sent = False
    leaked = False

    async for cleaned, chunk_leaked in _iter_safe_stream_tokens(prompt):
        if chunk_leaked:
            leaked = True
            break
        if not metadata_sent:
            metadata_sent = True
            yield f"event: metadata\ndata: {initial_meta}\n\n"
        emitted_parts.append(cleaned)
        yield f"event: token\ndata: {json.dumps({'token': cleaned})}\n\n"

    full_answer = "".join(emitted_parts).strip()
    if leaked or contains_sensitive_leak(full_answer) or contains_redaction_placeholder(full_answer):
        async for sse_event in _emit_stream_refusal(
            ctx,
            answer=DEFAULT_REFUSAL_MESSAGE,
            refusal_reason=REFUSAL_REASON_SENSITIVE,
            outcome="refusal_output",
        ):
            yield sse_event
        return

    if full_answer and find_unsupported_quantities(full_answer, chunks):
        corrected = await generate_grounded_answer(
            generate=lambda p: ollama_service.generate(prompt=p),
            prompt=prompt,
            chunks=chunks,
            initial_answer=full_answer,
        )
        if contains_sensitive_leak(corrected) or contains_redaction_placeholder(corrected):
            async for sse_event in _emit_stream_refusal(
                ctx,
                answer=DEFAULT_REFUSAL_MESSAGE,
                refusal_reason=REFUSAL_REASON_SENSITIVE,
                outcome="refusal_output",
            ):
                yield sse_event
            return
        full_answer = corrected
        if not metadata_sent:
            metadata_sent = True
            yield f"event: metadata\ndata: {initial_meta}\n\n"
        yield f"event: replace\ndata: {json.dumps({'query_id': ctx.query_id, 'answer': full_answer})}\n\n"

    if not full_answer:
        full_answer = INSUFFICIENT_CONTEXT_ANSWER
        yield f"event: token\ndata: {json.dumps({'token': full_answer})}\n\n"

    used_chunks = select_used_chunks(full_answer, chunks)
    used_ids = {c.chunk_id for c in used_chunks}
    used_sources = [src for ch, src in zip(chunks, sources_payload, strict=True) if ch.chunk_id in used_ids]
    final_confidence = calculate_confidence_score(ctx.query, used_chunks) if used_chunks else 0
    final_meta = json.dumps(
        {
            "query_id": ctx.query_id,
            "sources": used_sources,
            "confidence_score": final_confidence,
            "is_refusal": False,
        }
    )
    yield f"event: metadata\ndata: {final_meta}\n\n"

    total_latency_ms = await _record_stream_success(ctx, full_answer, used_sources, final_confidence)
    yield f"event: done\ndata: {json.dumps({'finish_reason': 'stop', 'latency_ms': total_latency_ms})}\n\n"


@router.post(
    "/stream",
    status_code=status.HTTP_200_OK,
    summary="Submit query and receive streaming response (SSE)",
    dependencies=[Depends(query_rate_limiter)],
)
async def submit_query_stream(
    payload: QueryRequest,
    request: Request,
    current_user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamingResponse:
    """Stream department-isolated RAG response tokens via Server-Sent Events (SSE)."""
    query_id = str(uuid.uuid4())
    start_time = time.perf_counter()
    allowed_departments = get_allowed_departments(current_user)

    pre_guard = sensitive_query_guard.evaluate(payload.query)
    logged_query = "[REDACTED_SENSITIVE_QUERY]" if pre_guard.is_sensitive else payload.query
    conversation, history = await _prepare_conversation(payload, current_user, db, allowed_departments, pre_guard.is_sensitive)

    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.QUERY_SUBMITTED,
            actor_id=current_user.id,
            actor_email=current_user.email,
            request_metadata={
                "query": logged_query,
                "options": payload.options.model_dump(),
                "query_id": query_id,
            },
            success=True,
        ),
        request=request,
    )
    await db.commit()

    ctx = _StreamContext(
        query_id=query_id,
        query=payload.query,
        strategy=payload.options.retrieval_strategy,
        start_time=start_time,
        request=request,
        current_user=current_user,
        db=db,
        conversation=conversation,
        history=history,
    )

    async def event_generator() -> AsyncIterator[str]:
        if pre_guard.is_sensitive:
            async for sse_event in _emit_stream_refusal(
                ctx,
                answer=pre_guard.refusal_message or DEFAULT_REFUSAL_MESSAGE,
                refusal_reason=pre_guard.refusal_reason,
                outcome="refusal_input",
            ):
                yield sse_event
            return

        try:
            retrieval_query = build_retrieval_query(ctx.query, ctx.history)
            candidate_k = max(payload.options.top_k * 3, 15) if payload.options.rerank else payload.options.top_k
            raw_chunks = await _retrieve_by_strategy(retrieval_query, ctx.strategy, candidate_k, allowed_departments)
            if payload.options.rerank and raw_chunks:
                raw_chunks = await retriever_service.rerank_chunks(retrieval_query, raw_chunks, top_k=payload.options.top_k)
            chunks, doc_filename_map = await resolve_authorized_documents(raw_chunks, db=db, allowed_departments=allowed_departments)

            sources_payload = [
                {
                    "document_id": c.document_id,
                    "document_filename": doc_filename_map[c.document_id],
                    "chunk_index": c.chunk_index,
                    "page_number": c.page_number,
                    "section": c.section,
                    "relevance_score": c.score,
                }
                for c in chunks
            ]
            if not chunks:
                metadata_event = json.dumps({"query_id": query_id, "sources": [], "confidence_score": 0, "is_refusal": False})
                async for sse_event in _emit_insufficient_context(ctx, metadata_event):
                    yield sse_event
                return

            async for sse_event in _stream_rag_answer(ctx, chunks, sources_payload):
                yield sse_event
        except Exception as err:
            logger.exception("Streaming RAG error for query %s: %s", query_id, err)
            yield f"event: error\ndata: {json.dumps({'detail': 'Streaming generation failed'})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
