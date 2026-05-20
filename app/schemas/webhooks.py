from pydantic import BaseModel, Field


class WebhookMessagePayload(BaseModel):
    external_event_id: str | None = None
    external_message_id: str = Field(min_length=1, max_length=255)
    external_sender_id: str = Field(min_length=1, max_length=255)
    sender_display_name: str | None = None
    content: str = Field(min_length=1, max_length=10000)
    campaign_id: str | None = None
    occurred_at: str | None = None


class WebhookIngestResponse(BaseModel):
    status: str
    duplicate: bool
    message_id: str | None = None
    conversation_id: str | None = None
    koc_profile_id: str | None = None

