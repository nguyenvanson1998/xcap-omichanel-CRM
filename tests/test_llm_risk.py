from sqlalchemy import select

from app.models.entities import AuditLog, RiskFlag
from tests.conftest import login
from tests.test_conversations import create_conversation


def add_message(client, conversation_id, content, direction="outbound"):
    response = client.post(
        f"/conversations/{conversation_id}/messages",
        json={"content": content, "channel": "whatsapp", "direction": direction},
        headers=login(client, "booker@xcap.test"),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_llm_review_detects_off_system_payment_intent(client, db_session, ids):
    conversation = create_conversation(client, ids)
    evidence = add_message(
        client,
        conversation["id"],
        "Đừng ghi trong hệ thống, mình chuyển riêng qua bank riêng nhé.",
        direction="outbound",
    )

    response = client.post(
        "/risk/llm-review",
        json={
            "conversation_id": conversation["id"],
            "deal_price": 10000000,
            "approval_status": "pending",
            "koc_benchmark_price": 10000000,
            "pipeline_status": "negotiating",
            "persist": True,
        },
        headers=login(client, "booker@xcap.test"),
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "heuristic-llm-fallback"
    assert any(flag["type"] == "OFF_SYSTEM_PAYMENT_INTENT" for flag in body["risk_flags"])
    assert any(evidence["id"] in flag["evidence_message_ids"] for flag in body["risk_flags"])

    persisted = db_session.scalar(
        select(RiskFlag).where(
            RiskFlag.conversation_id == conversation["id"],
            RiskFlag.type == "LLM_OFF_SYSTEM_PAYMENT_INTENT",
        )
    )
    assert persisted is not None
    assert persisted.message_id == evidence["id"]


def test_llm_review_can_run_without_persisting_flags(client, db_session, ids):
    conversation = create_conversation(client, ids)
    add_message(client, conversation["id"], "Can we discuss commission outside the approval flow?")

    response = client.post(
        "/risk/llm-review",
        json={
            "conversation_id": conversation["id"],
            "deal_price": 10000000,
            "approval_status": "pending",
            "koc_benchmark_price": 10000000,
            "pipeline_status": "negotiating",
            "persist": False,
        },
        headers=login(client, "booker@xcap.test"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["persisted"] is False
    assert db_session.scalar(
        select(RiskFlag).where(
            RiskFlag.conversation_id == conversation["id"],
            RiskFlag.type.like("LLM_%"),
        )
    ) is None
    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.conversation_id == conversation["id"],
            AuditLog.action == "risk.llm_reviewed",
        )
    )
    assert audit is not None
    assert audit.metadata_json["persisted"] is False

