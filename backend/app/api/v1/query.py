import json
import logging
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
from app.services.rag.pipeline import INSUFFICIENT_CONTEXT_ANSWER, resolve_authorized_documents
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


async def _record_conversation_message(
    db: AsyncSession,
    conversation: Conversation | None,
    message: _ConversationMessagePayload,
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
    await db.commit()


async def _prepare_conversation(
    payload: QueryRequest,
    current_user: CurrentUser,
    db: AsyncSession,
    allowed_departments: list[str] | None,
    is_sensitive: bool,
) -> Conversation | None:
    if payload.conversation_id is None:
        if payload.replace_message_id is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A conversation is required to edit a prompt")
        return None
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

        if conversation.title == _conversation_title(target_message.content):
            conversation.title = _conversation_title(safe_query)
        target_message.content = safe_query
        conversation.updated_at = datetime.now(UTC)
        await db.execute(
            delete(ConversationMessage).where(
                ConversationMessage.conversation_id == conversation.id,
                tuple_(ConversationMessage.created_at, ConversationMessage.id)
                > tuple_(target_message.created_at, target_message.id),
            )
        )
        await db.flush()
        return conversation

    if conversation.title == "New chat":
        conversation.title = _conversation_title(safe_query)
    await _record_conversation_message(
        db,
        conversation,
        _ConversationMessagePayload(role="user", content=safe_query),
    )
    return conversation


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
    conversation = await _prepare_conversation(payload, current_user, db, allowed_departments, pre_guard.is_sensitive)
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
    await db.commit()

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
        )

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

    conversation = await _prepare_conversation(payload, current_user, db, allowed_departments, pre_guard.is_sensitive)

    # Record QUERY_SUBMITTED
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

    async def event_generator() -> AsyncIterator[str]:
        # 1. Input Guardrail check
        if pre_guard.is_sensitive:
            refusal_msg = pre_guard.refusal_message or DEFAULT_REFUSAL_MESSAGE
            refusal_data = json.dumps(
                {
                    "query_id": query_id,
                    "answer": refusal_msg,
                    "refusal_reason": pre_guard.refusal_reason,
                    "is_refusal": True,
                }
            )
            await _record_stream_response(
                db,
                request,
                current_user,
                _StreamAuditPayload(
                    query_id=query_id,
                    confidence_score=None,
                    is_refusal=True,
                    refusal_reason=pre_guard.refusal_reason,
                ),
            )
            await _record_conversation_message(
                db,
                conversation,
                _ConversationMessagePayload(
                    role="assistant",
                    content=refusal_msg,
                    is_refusal=True,
                    refusal_reason=pre_guard.refusal_reason,
                    latency_ms=round((time.perf_counter() - start_time) * 1000),
                ),
            )
            yield f"event: refusal\ndata: {refusal_data}\n\n"
            yield f"event: done\ndata: {json.dumps({'finish_reason': 'refusal', 'latency_ms': 1})}\n\n"
            return

        try:
            # 2. RBAC-scoped Retrieval & authorized document resolution
            raw_chunks = await _retrieve_by_strategy(
                payload.query,
                payload.options.retrieval_strategy,
                payload.options.top_k,
                allowed_departments,
            )
            chunks, doc_filename_map = await resolve_authorized_documents(
                raw_chunks,
                db=db,
                allowed_departments=allowed_departments,
            )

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
            confidence = calculate_confidence_score(payload.query, chunks)

            metadata_event = json.dumps(
                {
                    "query_id": query_id,
                    "sources": sources_payload,
                    "confidence_score": confidence,
                    "is_refusal": False,
                }
            )
            yield f"event: metadata\ndata: {metadata_event}\n\n"

            # Short-circuit without invoking LLM if no authorized context exists
            if not chunks:
                yield f"event: token\ndata: {json.dumps({'token': INSUFFICIENT_CONTEXT_ANSWER})}\n\n"
                total_latency_ms = round((time.perf_counter() - start_time) * 1000)
                await _record_stream_response(
                    db,
                    request,
                    current_user,
                    _StreamAuditPayload(
                        query_id=query_id,
                        confidence_score=0,
                        is_refusal=False,
                    ),
                )
                await _record_conversation_message(
                    db,
                    conversation,
                    _ConversationMessagePayload(
                        role="assistant",
                        content=INSUFFICIENT_CONTEXT_ANSWER,
                        confidence_score=0,
                        latency_ms=total_latency_ms,
                    ),
                )
                yield f"event: done\ndata: {json.dumps({'finish_reason': 'stop', 'latency_ms': total_latency_ms})}\n\n"
                return

            # 4. Stream LLM tokens
            prompt = build_rag_prompt(payload.query, chunks)
            full_answer_parts: list[str] = []
            async for token in ollama_service.generate_stream(prompt):
                full_answer_parts.append(token)
                yield f"event: token\ndata: {json.dumps({'token': token})}\n\n"

            full_answer = "".join(full_answer_parts)
            leaked = contains_sensitive_leak(full_answer)
            if leaked:
                refusal_data = json.dumps(
                    {
                        "query_id": query_id,
                        "answer": DEFAULT_REFUSAL_MESSAGE,
                        "refusal_reason": REFUSAL_REASON_SENSITIVE,
                        "is_refusal": True,
                    }
                )
                yield f"event: refusal\ndata: {refusal_data}\n\n"

            total_latency_ms = round((time.perf_counter() - start_time) * 1000)
            source_refs = [] if leaked else [{"document_id": s["document_id"], "chunk_index": s["chunk_index"]} for s in sources_payload]
            await _record_stream_response(
                db,
                request,
                current_user,
                _StreamAuditPayload(
                    query_id=query_id,
                    confidence_score=None if leaked else confidence,
                    is_refusal=leaked,
                    refusal_reason=REFUSAL_REASON_SENSITIVE if leaked else None,
                    source_refs=source_refs,
                ),
            )
            await _record_conversation_message(
                db,
                conversation,
                _ConversationMessagePayload(
                    role="assistant",
                    content=DEFAULT_REFUSAL_MESSAGE if leaked else full_answer,
                    sources=[] if leaked else sources_payload,
                    confidence_score=None if leaked else confidence,
                    is_refusal=leaked,
                    refusal_reason=REFUSAL_REASON_SENSITIVE if leaked else None,
                    latency_ms=total_latency_ms,
                ),
            )
            yield f"event: done\ndata: {json.dumps({'finish_reason': 'refusal' if leaked else 'stop', 'latency_ms': total_latency_ms})}\n\n"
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
