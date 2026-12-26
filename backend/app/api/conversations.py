from __future__ import annotations

from uuid import uuid4

from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.conversation import Conversation
from ..models.message import ConversationMessage
from ..models.user import User
from ..schemas.conversation import (
    ConversationCreate,
    ConversationMessageCreate,
    ConversationMessageResponse,
    ConversationResponse,
)
from .deps import get_current_user, get_db

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _conversation(db: Session, user: User, conversation_id: str) -> Conversation:
    conversation = db.scalar(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    )
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conversation


@router.get("", response_model=list[ConversationResponse])
def list_conversations(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(
        select(Conversation).where(Conversation.user_id == current_user.id).order_by(Conversation.updated_at.desc())
    ))


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(payload: ConversationCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = Conversation(user_id=current_user.id, title=payload.title, thread_id=payload.thread_id or str(uuid4()))
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get("/{conversation_id}", response_model=ConversationResponse)
def get_conversation(conversation_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _conversation(db, current_user, conversation_id)


@router.get("/{conversation_id}/messages", response_model=list[ConversationMessageResponse])
def list_messages(conversation_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = _conversation(db, current_user, conversation_id)
    return list(db.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation.id)
        .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
    ))


@router.post("/{conversation_id}/messages", response_model=ConversationMessageResponse)
def append_message(conversation_id: str, payload: ConversationMessageCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = _conversation(db, current_user, conversation_id)
    if payload.request_id:
        existing = db.scalar(select(ConversationMessage).where(
            ConversationMessage.conversation_id == conversation.id,
            ConversationMessage.role == payload.role,
            ConversationMessage.request_id == payload.request_id,
        ))
        if existing is not None:
            return existing
    message = ConversationMessage(
        conversation_id=conversation.id,
        role=payload.role,
        content=payload.content,
        tool_calls=payload.tool_calls,
        message_metadata=payload.metadata,
        request_id=payload.request_id,
    )
    db.add(message)
    db.flush()
    conversation.updated_at = func.now()
    db.commit()
    db.refresh(message)
    return message


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = _conversation(db, current_user, conversation_id)
    db.delete(conversation)
    db.commit()
