from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Conversation, Message, User
from app.schemas.common import MANAGER_ROLES


class ConversationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, conversation_id: str) -> Conversation | None:
        return self.db.get(Conversation, conversation_id)

    def list_for_user(self, user: User) -> list[Conversation]:
        role = user.role.name
        stmt = select(Conversation).order_by(Conversation.updated_at.desc())
        if role in MANAGER_ROLES:
            if role == "admin":
                return list(self.db.scalars(stmt).all())
            stmt = stmt.where(Conversation.team_id == user.team_id)
            return list(self.db.scalars(stmt).all())
        stmt = stmt.where(Conversation.owner_user_id == user.id)
        return list(self.db.scalars(stmt).all())

    def list_messages(self, conversation_id: str) -> list[Message]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def get_message_by_external_id(self, channel: str, external_message_id: str) -> Message | None:
        stmt = select(Message).where(
            Message.channel == channel,
            Message.external_message_id == external_message_id,
        )
        return self.db.scalar(stmt)

