from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.schemas.webhooks import WebhookIngestResponse, WebhookMessagePayload
from app.services.webhooks import WebhookIngestionService

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/whatsapp", response_model=WebhookIngestResponse)
def whatsapp_webhook(
    payload: WebhookMessagePayload,
    x_xcap_signature: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> WebhookIngestResponse:
    return WebhookIngestionService(db).ingest(
        channel="whatsapp",
        payload=payload,
        signature=x_xcap_signature,
    )


@router.post("/telegram", response_model=WebhookIngestResponse)
def telegram_webhook(
    payload: WebhookMessagePayload,
    x_xcap_signature: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> WebhookIngestResponse:
    return WebhookIngestionService(db).ingest(
        channel="telegram",
        payload=payload,
        signature=x_xcap_signature,
    )

