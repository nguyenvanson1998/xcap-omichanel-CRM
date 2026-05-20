from sqlalchemy import select

from app.models.entities import AuditLog, Conversation, Message
from tests.conftest import login


def create_conversation(client, ids, email="booker@xcap.test", owner_user_id=None):
    payload = {
        "koc_profile_id": ids["koc"],
        "campaign_id": ids["campaign"],
        "channel": "whatsapp",
    }
    if owner_user_id:
        payload["owner_user_id"] = owner_user_id
    response = client.post("/conversations", json=payload, headers=login(client, email))
    assert response.status_code == 201, response.text
    return response.json()


def test_booker_only_lists_own_conversations(client, ids):
    own = create_conversation(client, ids)
    other = create_conversation(client, ids, email="manager@xcap.test", owner_user_id=ids["other"])

    response = client.get("/conversations", headers=login(client, "booker@xcap.test"))

    assert response.status_code == 200
    returned_ids = {item["id"] for item in response.json()}
    assert own["id"] in returned_ids
    assert other["id"] not in returned_ids


def test_manager_lists_team_conversations(client, ids):
    own = create_conversation(client, ids)
    create_conversation(client, ids, email="manager@xcap.test", owner_user_id=ids["other"])

    response = client.get("/conversations", headers=login(client, "manager@xcap.test"))

    assert response.status_code == 200
    returned_ids = {item["id"] for item in response.json()}
    assert own["id"] in returned_ids


def test_booker_cannot_add_message_to_other_conversation(client, ids):
    other = create_conversation(client, ids, email="manager@xcap.test", owner_user_id=ids["other"])

    response = client.post(
        f"/conversations/{other['id']}/messages",
        json={"content": "Hello", "channel": "whatsapp"},
        headers=login(client, "booker@xcap.test"),
    )

    assert response.status_code == 403


def test_add_message_creates_immutable_audit_log(client, db_session, ids):
    conversation = create_conversation(client, ids)

    response = client.post(
        f"/conversations/{conversation['id']}/messages",
        json={"content": "Final price is 10m VND", "channel": "whatsapp"},
        headers=login(client, "booker@xcap.test"),
    )

    assert response.status_code == 201, response.text
    message_id = response.json()["id"]
    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "message.created",
            AuditLog.entity_id == message_id,
        )
    )
    assert audit is not None
    assert audit.conversation_id == conversation["id"]


def test_conversation_requires_koc_and_campaign(client, ids):
    response = client.post(
        "/conversations",
        json={"koc_profile_id": ids["koc"], "channel": "whatsapp"},
        headers=login(client, "booker@xcap.test"),
    )

    assert response.status_code == 422


def test_status_change_creates_audit_log(client, db_session, ids):
    conversation = create_conversation(client, ids)

    response = client.patch(
        f"/conversations/{conversation['id']}/status",
        json={"status": "negotiating"},
        headers=login(client, "booker@xcap.test"),
    )

    assert response.status_code == 200, response.text
    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "conversation.status_changed",
            AuditLog.conversation_id == conversation["id"],
        )
    )
    assert audit is not None


def test_transaction_rolls_back_message_when_audit_fails(client, db_session, ids, monkeypatch):
    conversation = create_conversation(client, ids)

    def fail_audit(*args, **kwargs):
        raise RuntimeError("audit failed")

    monkeypatch.setattr("app.services.conversations.create_audit_log", fail_audit)
    response = client.post(
        f"/conversations/{conversation['id']}/messages",
        json={"content": "This should roll back", "channel": "whatsapp"},
        headers=login(client, "booker@xcap.test"),
    )

    assert response.status_code == 500
    assert db_session.scalar(select(Message).where(Message.content == "This should roll back")) is None
    assert db_session.get(Conversation, conversation["id"]) is not None

