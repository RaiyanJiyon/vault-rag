import json
import time
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.document import Document
from app.models.user import User
from app.schemas.query import QueryRequest, QueryResponse, SourceCitationResponse
from app.services.audit import AuditAction, AuditEventData, record_audit_event
from app.services.guardrails import sensitive_query_guard
from app.services.rag import (
    build_rag_prompt,
    calculate_confidence_score,
    ollama_service,
    rag_pipeline,
)
from app.services.retrieval import retriever_service

router = APIRouter()


@router.post(
    "",
    response_model=QueryResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit query and receive RAG answer",
)
async def submit_query(
    payload: QueryRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> QueryResponse:
    """Submit a question and receive a grounded RAG answer with source citations."""
    # 1. Audit event: QUERY_SUBMITTED
    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.QUERY_SUBMITTED,
            actor_id=current_user.id,
            actor_email=current_user.email,
            request_metadata={
                "query": payload.query,
                "options": payload.options.model_dump(),
            },
            success=True,
        ),
        request=request,
    )

    # 2. Execute RAG pipeline
    result = await rag_pipeline.execute(
        query=payload.query,
        db=db,
        top_k=payload.options.top_k,
        strategy=payload.options.retrieval_strategy,
    )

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
)
async def submit_query_stream(
    payload: QueryRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamingResponse:
    """Stream RAG response tokens via Server-Sent Events (SSE)."""
    query_id = str(uuid.uuid4())
    start_time = time.perf_counter()

    # Record QUERY_SUBMITTED
    await record_audit_event(
        db=db,
        event_data=AuditEventData(
            action_type=AuditAction.QUERY_SUBMITTED,
            actor_id=current_user.id,
            actor_email=current_user.email,
            request_metadata={
                "query": payload.query,
                "options": payload.options.model_dump(),
                "query_id": query_id,
            },
            success=True,
        ),
        request=request,
    )
    await db.commit()

    async def event_generator() -> AsyncIterator[str]:
        # 1. Guardrail check
        guard_result = sensitive_query_guard.evaluate(payload.query)
        if guard_result.is_sensitive:
            refusal_data = json.dumps(
                {
                    "query_id": query_id,
                    "answer": guard_result.refusal_message or "This information is confidential.",
                    "refusal_reason": guard_result.refusal_reason,
                    "is_refusal": True,
                }
            )
            yield f"event: refusal\ndata: {refusal_data}\n\n"
            yield f"event: done\ndata: {json.dumps({'finish_reason': 'refusal', 'latency_ms': 1})}\n\n"
            return

        # 2. Retrieval
        strat = payload.options.retrieval_strategy
        if strat == "semantic":
            chunks = await retriever_service.retrieve_semantic(payload.query, top_k=payload.options.top_k)
        elif strat == "keyword":
            chunks = await retriever_service.retrieve_keyword(payload.query, top_k=payload.options.top_k)
        else:
            chunks = await retriever_service.retrieve_hybrid(payload.query, top_k=payload.options.top_k)

        # 3. Filename enrichment
        doc_ids = {uuid.UUID(c.document_id) for c in chunks if c.document_id}
        doc_filename_map: dict[str, str] = {}
        if doc_ids:
            stmt = select(Document.id, Document.original_name).where(Document.id.in_(doc_ids))
            result = await db.execute(stmt)
            for row in result.all():
                doc_filename_map[str(row[0])] = row[1]

        sources_payload = [
            {
                "document_id": c.document_id,
                "document_filename": doc_filename_map.get(c.document_id, "unknown_document"),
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

        # 4. Stream LLM tokens
        prompt = build_rag_prompt(payload.query, chunks)
        full_answer_parts: list[str] = []
        async for token in ollama_service.generate_stream(prompt):
            full_answer_parts.append(token)
            yield f"event: token\ndata: {json.dumps({'token': token})}\n\n"

        total_latency_ms = round((time.perf_counter() - start_time) * 1000)
        yield f"event: done\ndata: {json.dumps({'finish_reason': 'stop', 'latency_ms': total_latency_ms})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
