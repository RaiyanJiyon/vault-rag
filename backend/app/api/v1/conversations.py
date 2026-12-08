import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import UserRole, get_allowed_departments, require_role
from app.models.conversation import Conversation, ConversationMessage
from app.models.user import User
from app.schemas.conversation import (
    ConversationCreateResponse,
    ConversationDetail,
    ConversationListResponse,
    ConversationMessageResponse,
    ConversationSummary,
    ConversationUpdate,
)

router = APIRouter()
ConversationUser = Annotated[
    User,
    Depends(require_role(UserRole.USER, UserRole.HR_MANAGER)),
]


def _conversation_is_within_current_scope(
    conversation: Conversation,
    allowed_departments: list[str] | None,
) -> bool:
    if allowed_departments is None:
        return True
    return set(conversation.allowed_departments).issubset(allowed_departments)


async def _get_owned_conversation(
    conversation_id: uuid.UUID,
    current_user: User,
    db: AsyncSession,
) -> Conversation:
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.owner_id == current_user.id,
        )
    )
    conversation = result.scalar_one_or_none()
    if conversation is None or not _conversation_is_within_current_scope(
        conversation,
        get_allowed_departments(current_user),
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conversation


@router.post(
    "",
    response_model=ConversationCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a conversation",
)
async def create_conversation(
    current_user: ConversationUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConversationCreateResponse:
    allowed_departments = get_allowed_departments(current_user)
    conversation = Conversation(
        owner_id=current_user.id,
        title="New chat",
        allowed_departments=allowed_departments or [],
    )
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return ConversationCreateResponse(id=conversation.id, title=conversation.title)


@router.get(
    "",
    response_model=ConversationListResponse,
    summary="List the current user's conversations",
)
async def list_conversations(
    current_user: ConversationUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
) -> ConversationListResponse:
    allowed_departments = get_allowed_departments(current_user) or []
    has_messages = select(ConversationMessage.id).where(ConversationMessage.conversation_id == Conversation.id).exists()
    filters = (
        Conversation.owner_id == current_user.id,
        Conversation.allowed_departments.contained_by(allowed_departments),
        has_messages,
    )

    total = await db.scalar(select(func.count()).select_from(Conversation).where(*filters))
    result = await db.execute(select(Conversation).where(*filters).order_by(Conversation.is_pinned.desc(), Conversation.updated_at.desc()).offset((page - 1) * page_size).limit(page_size))
    conversations = result.scalars().all()
    return ConversationListResponse(
        total=total or 0,
        page=page,
        page_size=page_size,
        items=[ConversationSummary.model_validate(conversation) for conversation in conversations],
    )


@router.patch(
    "/{conversation_id}",
    response_model=ConversationSummary,
    summary="Rename or pin a conversation",
)
async def update_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationUpdate,
    current_user: ConversationUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConversationSummary:
    conversation = await _get_owned_conversation(conversation_id, current_user, db)
    if payload.title is not None:
        conversation.title = payload.title
    if payload.is_pinned is not None:
        conversation.is_pinned = payload.is_pinned
    await db.commit()
    await db.refresh(conversation)
    return ConversationSummary.model_validate(conversation)


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetail,
    summary="Get a conversation and its messages",
)
async def get_conversation(
    conversation_id: uuid.UUID,
    current_user: ConversationUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConversationDetail:
    conversation = await _get_owned_conversation(conversation_id, current_user, db)
    result = await db.execute(select(ConversationMessage).where(ConversationMessage.conversation_id == conversation.id).order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc()))
    messages = result.scalars().all()
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        is_pinned=conversation.is_pinned,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[ConversationMessageResponse.model_validate(message) for message in messages],
    )


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete one of the current user's conversations",
)
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: ConversationUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.owner_id == current_user.id,
        )
    )
    conversation = result.scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    await db.delete(conversation)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
