from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict

from app.schemas.common import Channel, ConversationStatus, MessageDirection


class ConversationCreate(BaseModel):
    koc_profile_id: str
    campaign_id: str
    channel: Channel
    owner_user_id: str | None = None


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    koc_profile_id: str
    campaign_id: str
    owner_user_id: str
    team_id: str | None
    channel: str
    status: str
    created_at: datetime
    updated_at: datetime


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=10000)
    channel: Channel
    direction: MessageDirection = "outbound"
    external_message_id: str | None = Field(default=None, max_length=255)


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    sender_user_id: str | None
    sender_koc_profile_id: str | None
    direction: str
    channel: str
    content: str
    external_message_id: str | None
    created_at: datetime


class StatusUpdate(BaseModel):
    status: ConversationStatus
    reason: str | None = Field(default=None, max_length=1000)


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    actor_user_id: str | None
    action: str
    entity_type: str
    entity_id: str
    conversation_id: str | None
    metadata_json: dict
    created_at: datetime

