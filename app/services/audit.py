from sqlalchemy.orm import Session

from app.models.entities import AuditLog


def create_audit_log(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str,
    actor_user_id: str | None = None,
    conversation_id: str | None = None,
    metadata: dict | None = None,
) -> AuditLog:
    audit = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        conversation_id=conversation_id,
        metadata_json=metadata or {},
    )
    db.add(audit)
    db.flush()
    return audit

