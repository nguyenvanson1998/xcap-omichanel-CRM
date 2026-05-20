from app.models.entities import Conversation, User
from app.schemas.common import MANAGER_ROLES


def role_name(user: User) -> str:
    return user.role.name


def can_view_conversation(user: User, conversation: Conversation) -> bool:
    role = role_name(user)
    if role == "admin":
        return True
    if role in MANAGER_ROLES:
        return conversation.team_id == user.team_id
    return conversation.owner_user_id == user.id


def can_write_conversation(user: User, conversation: Conversation) -> bool:
    role = role_name(user)
    if role == "admin":
        return True
    return conversation.owner_user_id == user.id


def can_update_status(user: User, conversation: Conversation) -> bool:
    role = role_name(user)
    if role == "admin":
        return True
    if role in MANAGER_ROLES:
        return conversation.team_id == user.team_id
    return conversation.owner_user_id == user.id

