from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.entities import (
    BookingDeal,
    Campaign,
    Conversation,
    ConversationParticipant,
    KocProfile,
    Message,
    PipelineStatusLog,
    RiskFlag,
    User,
)
from app.repositories.conversations import ConversationRepository
from app.risk.llm import LlmRiskProvider, get_llm_risk_provider
from app.risk.rules import message_keyword_risk, evaluate_conversation_risks
from app.schemas.common import normalize_channel
from app.services.audit import create_audit_log
from app.services.permissions import can_update_status, can_view_conversation, can_write_conversation


class ConversationService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = ConversationRepository(db)

    def create_conversation(
        self,
        *,
        current_user: User,
        koc_profile_id: str,
        campaign_id: str,
        channel: str,
        owner_user_id: str | None = None,
    ) -> Conversation:
        channel = normalize_channel(channel)
        owner = current_user
        if owner_user_id and owner_user_id != current_user.id:
            if current_user.role.name not in {"manager", "admin"}:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only managers can assign conversations")
            owner = self.db.get(User, owner_user_id)
            if owner is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Owner user not found")
            if current_user.role.name == "manager" and owner.team_id != current_user.team_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot assign outside your team")

        if self.db.get(KocProfile, koc_profile_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KOC profile not found")
        if self.db.get(Campaign, campaign_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")

        try:
            conversation = Conversation(
                koc_profile_id=koc_profile_id,
                campaign_id=campaign_id,
                owner_user_id=owner.id,
                team_id=owner.team_id,
                channel=channel,
                status="new_lead",
            )
            self.db.add(conversation)
            self.db.flush()
            self.db.add_all(
                [
                    ConversationParticipant(
                        conversation_id=conversation.id,
                        participant_type="booker",
                        user_id=owner.id,
                    ),
                    ConversationParticipant(
                        conversation_id=conversation.id,
                        participant_type="koc",
                        koc_profile_id=koc_profile_id,
                    ),
                ]
            )
            create_audit_log(
                self.db,
                actor_user_id=current_user.id,
                action="conversation.created",
                entity_type="conversation",
                entity_id=conversation.id,
                conversation_id=conversation.id,
                metadata={"channel": channel, "owner_user_id": owner.id},
            )
            self.db.commit()
            self.db.refresh(conversation)
            return conversation
        except Exception:
            self.db.rollback()
            raise

    def list_conversations(self, current_user: User) -> list[Conversation]:
        return self.repo.list_for_user(current_user)

    def get_authorized(self, conversation_id: str, current_user: User, *, write: bool = False) -> Conversation:
        conversation = self.repo.get(conversation_id)
        if conversation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
        allowed = can_write_conversation(current_user, conversation) if write else can_view_conversation(current_user, conversation)
        if not allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Conversation access denied")
        return conversation

    def list_messages(self, *, conversation_id: str, current_user: User) -> list[Message]:
        self.get_authorized(conversation_id, current_user)
        return self.repo.list_messages(conversation_id)

    def add_message(
        self,
        *,
        conversation_id: str,
        current_user: User,
        content: str,
        channel: str,
        direction: str = "outbound",
        external_message_id: str | None = None,
    ) -> Message:
        channel = normalize_channel(channel)
        conversation = self.get_authorized(conversation_id, current_user, write=True)
        if channel != conversation.channel:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Message channel does not match conversation channel")
        if external_message_id and self.repo.get_message_by_external_id(channel, external_message_id):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate external message id")

        try:
            message = Message(
                conversation_id=conversation.id,
                sender_user_id=current_user.id,
                direction=direction,
                channel=channel,
                content=content,
                external_message_id=external_message_id,
            )
            self.db.add(message)
            self.db.flush()

            finding = message_keyword_risk(message)
            if finding:
                self.db.add(
                    RiskFlag(
                        conversation_id=conversation.id,
                        message_id=message.id,
                        type=finding.type,
                        severity=finding.severity,
                        reason=finding.reason,
                    )
                )

            create_audit_log(
                self.db,
                actor_user_id=current_user.id,
                action="message.created",
                entity_type="message",
                entity_id=message.id,
                conversation_id=conversation.id,
                metadata={"channel": channel, "direction": direction},
            )
            self.db.commit()
            self.db.refresh(message)
            return message
        except Exception:
            self.db.rollback()
            raise

    def update_status(
        self,
        *,
        conversation_id: str,
        current_user: User,
        new_status: str,
        reason: str | None = None,
    ) -> Conversation:
        conversation = self.repo.get(conversation_id)
        if conversation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
        if not can_update_status(current_user, conversation):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Status update denied")

        if new_status == "lost" and not reason:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Lost reason is required")

        try:
            old_status = conversation.status
            conversation.status = new_status
            self.db.add(
                PipelineStatusLog(
                    conversation_id=conversation.id,
                    from_status=old_status,
                    to_status=new_status,
                    changed_by_user_id=current_user.id,
                    reason=reason,
                )
            )
            create_audit_log(
                self.db,
                actor_user_id=current_user.id,
                action="conversation.status_changed",
                entity_type="conversation",
                entity_id=conversation.id,
                conversation_id=conversation.id,
                metadata={"from_status": old_status, "to_status": new_status, "reason": reason},
            )
            self.db.commit()
            self.db.refresh(conversation)
            return conversation
        except Exception:
            self.db.rollback()
            raise

    def evaluate_and_persist_risks(
        self,
        *,
        conversation_id: str,
        current_user: User,
        deal_price: float | None,
        approval_status: str,
        koc_benchmark_price: float | None,
        pipeline_status: str,
    ) -> list[RiskFlag]:
        conversation = self.get_authorized(conversation_id, current_user)
        messages = self.repo.list_messages(conversation_id)
        findings = evaluate_conversation_risks(
            conversation_id=conversation_id,
            messages=messages,
            deal_price=deal_price,
            approval_status=approval_status,
            koc_benchmark_price=koc_benchmark_price,
            pipeline_status=pipeline_status,
        )
        try:
            deal = self.db.query(BookingDeal).filter(BookingDeal.conversation_id == conversation_id).one_or_none()
            if deal is None:
                deal = BookingDeal(conversation_id=conversation_id)
                self.db.add(deal)
            deal.final_price = deal_price
            deal.approval_status = approval_status

            flags: list[RiskFlag] = []
            for finding in findings:
                flag = RiskFlag(
                    conversation_id=conversation.id,
                    message_id=finding.message_id,
                    type=finding.type,
                    severity=finding.severity,
                    reason=finding.reason,
                )
                self.db.add(flag)
                flags.append(flag)
            create_audit_log(
                self.db,
                actor_user_id=current_user.id,
                action="risk.evaluated",
                entity_type="conversation",
                entity_id=conversation.id,
                conversation_id=conversation.id,
                metadata={"risk_count": len(flags)},
            )
            self.db.commit()
            for flag in flags:
                self.db.refresh(flag)
            return flags
        except Exception:
            self.db.rollback()
            raise

    def llm_review_and_persist_risks(
        self,
        *,
        conversation_id: str,
        current_user: User,
        deal_price: float | None,
        approval_status: str,
        koc_benchmark_price: float | None,
        pipeline_status: str,
        persist: bool = True,
        provider: LlmRiskProvider | None = None,
    ) -> dict:
        conversation = self.get_authorized(conversation_id, current_user)
        messages = self.repo.list_messages(conversation_id)
        provider = provider or get_llm_risk_provider()
        review = provider.review(
            conversation_id=conversation_id,
            messages=messages,
            deal_price=deal_price,
            approval_status=approval_status,
            koc_benchmark_price=koc_benchmark_price,
            pipeline_status=pipeline_status,
        )

        persisted_flags: list[RiskFlag] = []
        if persist:
            try:
                for finding in review.findings:
                    flag = RiskFlag(
                        conversation_id=conversation.id,
                        message_id=finding.evidence_message_ids[0] if finding.evidence_message_ids else None,
                        type=f"LLM_{finding.type}",
                        severity=finding.severity,
                        reason=f"{finding.reason} (confidence={finding.confidence:.2f})",
                    )
                    self.db.add(flag)
                    persisted_flags.append(flag)
                create_audit_log(
                    self.db,
                    actor_user_id=current_user.id,
                    action="risk.llm_reviewed",
                    entity_type="conversation",
                    entity_id=conversation.id,
                    conversation_id=conversation.id,
                    metadata={
                        "provider": review.provider,
                        "model": review.model,
                        "risk_count": len(review.findings),
                        "persisted": True,
                    },
                )
                self.db.commit()
                for flag in persisted_flags:
                    self.db.refresh(flag)
            except Exception:
                self.db.rollback()
                raise
        else:
            create_audit_log(
                self.db,
                actor_user_id=current_user.id,
                action="risk.llm_reviewed",
                entity_type="conversation",
                entity_id=conversation.id,
                conversation_id=conversation.id,
                metadata={
                    "provider": review.provider,
                    "model": review.model,
                    "risk_count": len(review.findings),
                    "persisted": False,
                },
            )
            self.db.commit()

        return {
            "provider": review.provider,
            "model": review.model,
            "persisted": persist,
            "extracted_terms": review.extracted_terms,
            "findings": review.findings,
            "persisted_flags": persisted_flags,
            "conversation_id": conversation.id,
        }
