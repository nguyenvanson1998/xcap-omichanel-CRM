from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models.entities import AuditLog, RiskFlag, User
from app.schemas.conversations import (
    AuditLogResponse,
    ConversationCreate,
    ConversationResponse,
    MessageCreate,
    MessageResponse,
    StatusUpdate,
)
from app.schemas.risk import RiskFlagResponse
from app.security.dependencies import get_current_user
from app.services.conversations import ConversationService

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post("", response_model=ConversationResponse, status_code=201)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationResponse:
    return ConversationService(db).create_conversation(
        current_user=current_user,
        koc_profile_id=payload.koc_profile_id,
        campaign_id=payload.campaign_id,
        channel=payload.channel,
        owner_user_id=payload.owner_user_id,
    )


@router.get("", response_model=list[ConversationResponse])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ConversationResponse]:
    return ConversationService(db).list_conversations(current_user)


@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
def list_messages(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MessageResponse]:
    return ConversationService(db).list_messages(conversation_id=conversation_id, current_user=current_user)


@router.post("/{conversation_id}/messages", response_model=MessageResponse, status_code=201)
def add_message(
    conversation_id: str,
    payload: MessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    return ConversationService(db).add_message(
        conversation_id=conversation_id,
        current_user=current_user,
        content=payload.content,
        channel=payload.channel,
        direction=payload.direction,
        external_message_id=payload.external_message_id,
    )


@router.patch("/{conversation_id}/status", response_model=ConversationResponse)
def update_status(
    conversation_id: str,
    payload: StatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationResponse:
    return ConversationService(db).update_status(
        conversation_id=conversation_id,
        current_user=current_user,
        new_status=payload.status,
        reason=payload.reason,
    )


@router.get("/{conversation_id}/risk-flags", response_model=list[RiskFlagResponse])
def list_risk_flags(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[RiskFlagResponse]:
    ConversationService(db).get_authorized(conversation_id, current_user)
    stmt = select(RiskFlag).where(RiskFlag.conversation_id == conversation_id).order_by(RiskFlag.created_at.desc())
    return list(db.scalars(stmt).all())


@router.get("/{conversation_id}/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AuditLogResponse]:
    ConversationService(db).get_authorized(conversation_id, current_user)
    stmt = select(AuditLog).where(AuditLog.conversation_id == conversation_id).order_by(AuditLog.created_at.asc())
    return list(db.scalars(stmt).all())

