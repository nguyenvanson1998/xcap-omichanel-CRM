from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import Campaign, Conversation, Message, RiskFlag, Role, User
from app.repositories.conversations import ConversationRepository
from app.repositories.koc import KocRepository
from app.repositories.webhooks import WebhookRepository
from app.risk.rules import message_keyword_risk
from app.schemas.common import normalize_channel
from app.schemas.webhooks import WebhookMessagePayload, WebhookIngestResponse
from app.services.audit import create_audit_log


class WebhookIngestionService:
    def __init__(self, db: Session):
        self.db = db
        self.conversations = ConversationRepository(db)
        self.kocs = KocRepository(db)
        self.events = WebhookRepository(db)

    def ingest(
        self,
        *,
        channel: str,
        payload: WebhookMessagePayload,
        signature: str | None,
    ) -> WebhookIngestResponse:
        channel = normalize_channel(channel)
        raw_payload = payload.model_dump()

        if signature != settings.webhook_secret:
            self.events.create_event(
                channel=channel,
                raw_payload=raw_payload,
                signature_valid=False,
                status="rejected",
                external_event_id=payload.external_event_id,
                external_message_id=payload.external_message_id,
            )
            self.db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature")

        existing = self.conversations.get_message_by_external_id(channel, payload.external_message_id)
        if existing:
            self.events.create_event(
                channel=channel,
                raw_payload=raw_payload,
                signature_valid=True,
                status="duplicate",
                duplicate=True,
                external_event_id=payload.external_event_id,
                external_message_id=payload.external_message_id,
                message_id=existing.id,
            )
            self.db.commit()
            return WebhookIngestResponse(
                status="duplicate",
                duplicate=True,
                message_id=existing.id,
                conversation_id=existing.conversation_id,
            )

        try:
            channel_account = self.kocs.find_channel_account(channel, payload.external_sender_id)
            if channel_account is None:
                koc_profile, channel_account = self.kocs.create_placeholder_contact(
                    channel=channel,
                    external_sender_id=payload.external_sender_id,
                    display_name=payload.sender_display_name,
                )
            else:
                koc_profile = channel_account.koc_profile

            owner = self._default_owner()
            campaign = self._resolve_campaign(payload.campaign_id)
            conversation = self._active_conversation(
                koc_profile_id=koc_profile.id,
                channel=channel,
            )
            if conversation is None:
                conversation = Conversation(
                    koc_profile_id=koc_profile.id,
                    campaign_id=campaign.id,
                    owner_user_id=owner.id,
                    team_id=owner.team_id,
                    channel=channel,
                    status="contacted",
                )
                self.db.add(conversation)
                self.db.flush()
                create_audit_log(
                    self.db,
                    actor_user_id=None,
                    action="conversation.created_from_webhook",
                    entity_type="conversation",
                    entity_id=conversation.id,
                    conversation_id=conversation.id,
                    metadata={"channel": channel, "external_sender_id": payload.external_sender_id},
                )

            message = Message(
                conversation_id=conversation.id,
                sender_koc_profile_id=koc_profile.id,
                direction="inbound",
                channel=channel,
                content=payload.content,
                external_message_id=payload.external_message_id,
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

            self.events.create_event(
                channel=channel,
                raw_payload=raw_payload,
                signature_valid=True,
                status="processed",
                external_event_id=payload.external_event_id,
                external_message_id=payload.external_message_id,
                message_id=message.id,
            )
            create_audit_log(
                self.db,
                actor_user_id=None,
                action="message.received_webhook",
                entity_type="message",
                entity_id=message.id,
                conversation_id=conversation.id,
                metadata={"channel": channel, "external_message_id": payload.external_message_id},
            )
            self.db.commit()
            return WebhookIngestResponse(
                status="processed",
                duplicate=False,
                message_id=message.id,
                conversation_id=conversation.id,
                koc_profile_id=koc_profile.id,
            )
        except Exception:
            self.db.rollback()
            raise

    def _active_conversation(self, *, koc_profile_id: str, channel: str) -> Conversation | None:
        stmt = (
            select(Conversation)
            .where(
                Conversation.koc_profile_id == koc_profile_id,
                Conversation.channel == channel,
                Conversation.status.notin_(["lost", "deal_closed"]),
            )
            .order_by(Conversation.updated_at.desc())
        )
        return self.db.scalar(stmt)

    def _default_owner(self) -> User:
        stmt = (
            select(User)
            .join(Role, Role.id == User.role_id)
            .where(User.is_active.is_(True), Role.name.in_(["booker", "senior_booker"]))
            .order_by(User.created_at.asc())
        )
        owner = self.db.scalar(stmt)
        if owner is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="No active booker configured")
        return owner

    def _resolve_campaign(self, campaign_id: str | None) -> Campaign:
        if campaign_id:
            campaign = self.db.get(Campaign, campaign_id)
            if campaign is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
            return campaign
        stmt = select(Campaign).order_by(Campaign.created_at.asc())
        campaign = self.db.scalar(stmt)
        if campaign:
            return campaign
        campaign = Campaign(name="Webhook Default Campaign")
        self.db.add(campaign)
        self.db.flush()
        return campaign

