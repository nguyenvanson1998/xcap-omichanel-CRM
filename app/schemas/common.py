from typing import Literal

Channel = Literal["whatsapp", "telegram", "viber", "zalo", "instagram", "tiktok", "extension"]
ConversationStatus = Literal[
    "new_lead",
    "assigned",
    "contacted",
    "waiting_reply",
    "replied",
    "qualified",
    "negotiating",
    "approval_pending",
    "approved",
    "deal_closed",
    "payment_pending",
    "lost",
    "rebook_later",
]
MessageDirection = Literal["inbound", "outbound", "manual"]


BOOKER_ROLES = {"booker", "senior_booker"}
MANAGER_ROLES = {"manager", "admin"}


def normalize_channel(channel: str) -> str:
    normalized = channel.strip().lower()
    allowed = {"whatsapp", "telegram", "viber", "zalo", "instagram", "tiktok", "extension"}
    if normalized not in allowed:
        raise ValueError(f"Unsupported channel: {channel}")
    return normalized

