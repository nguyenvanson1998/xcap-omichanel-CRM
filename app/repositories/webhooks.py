from sqlalchemy.orm import Session

from app.models.entities import IntegrationWebhookEvent


class WebhookRepository:
    def __init__(self, db: Session):
        self.db = db

    def create_event(
        self,
        *,
        channel: str,
        raw_payload: dict,
        signature_valid: bool,
        status: str,
        duplicate: bool = False,
        external_event_id: str | None = None,
        external_message_id: str | None = None,
        message_id: str | None = None,
    ) -> IntegrationWebhookEvent:
        event = IntegrationWebhookEvent(
            channel=channel,
            raw_payload=raw_payload,
            signature_valid=signature_valid,
            status=status,
            duplicate=duplicate,
            external_event_id=external_event_id,
            external_message_id=external_message_id,
            message_id=message_id,
        )
        self.db.add(event)
        self.db.flush()
        return event

