from sqlalchemy import select

from app.models.entities import RiskFlag
from tests.conftest import login
from tests.test_conversations import create_conversation


def add_message(client, conversation_id, content, direction="outbound"):
    return client.post(
        f"/conversations/{conversation_id}/messages",
        json={"content": content, "channel": "whatsapp", "direction": direction},
        headers=login(client, "booker@xcap.test"),
    )


def evaluate(client, conversation_id, **overrides):
    payload = {
        "conversation_id": conversation_id,
        "deal_price": 10000000,
        "approval_status": "approved",
        "koc_benchmark_price": 10000000,
        "pipeline_status": "negotiating",
    }
    payload.update(overrides)
    return client.post("/risk/evaluate", json=payload, headers=login(client, "booker@xcap.test"))


def test_no_price_evidence_risk_when_chat_has_valid_price(client, ids):
    conversation = create_conversation(client, ids)
    response = add_message(client, conversation["id"], "Final price is 10,000,000 VND")
    assert response.status_code == 201, response.text

    response = evaluate(client, conversation["id"])

    assert response.status_code == 200, response.text
    types = {flag["type"] for flag in response.json()}
    assert "PRICE_CHANGED_WITHOUT_CHAT_EVIDENCE" not in types


def test_price_change_without_chat_evidence_creates_risk(client, ids):
    conversation = create_conversation(client, ids)
    add_message(client, conversation["id"], "Hello, are you available?")

    response = evaluate(client, conversation["id"])

    assert response.status_code == 200, response.text
    types = {flag["type"] for flag in response.json()}
    assert "PRICE_CHANGED_WITHOUT_CHAT_EVIDENCE" in types


def test_sensitive_keyword_creates_risk(client, ids):
    conversation = create_conversation(client, ids)
    response = add_message(client, conversation["id"], "Please discuss bank riêng later")

    assert response.status_code == 201, response.text
    flags = client.get(
        f"/conversations/{conversation['id']}/risk-flags",
        headers=login(client, "booker@xcap.test"),
    )
    assert flags.status_code == 200
    assert any(flag["type"] == "SENSITIVE_MONEY_KEYWORD" for flag in flags.json())


def test_price_above_benchmark_creates_risk(client, ids):
    conversation = create_conversation(client, ids)
    add_message(client, conversation["id"], "Final price is 20m VND")

    response = evaluate(client, conversation["id"], deal_price=20000000, koc_benchmark_price=10000000)

    assert response.status_code == 200
    assert any(flag["type"] == "FINAL_PRICE_ABOVE_BENCHMARK" for flag in response.json())


def test_commit_before_approval_creates_risk(client, ids):
    conversation = create_conversation(client, ids)
    add_message(client, conversation["id"], "We commit this booking now")

    response = evaluate(client, conversation["id"], approval_status="pending")

    assert response.status_code == 200, response.text
    assert any(flag["type"] == "COMMITMENT_BEFORE_APPROVAL" for flag in response.json())


def test_deal_closed_without_koc_confirmation_creates_risk(client, db_session, ids):
    conversation = create_conversation(client, ids)
    add_message(client, conversation["id"], "We can close this at price 10m VND")

    response = evaluate(client, conversation["id"], pipeline_status="deal_closed")

    assert response.status_code == 200
    persisted = db_session.scalars(
        select(RiskFlag).where(
            RiskFlag.conversation_id == conversation["id"],
            RiskFlag.type == "DEAL_CLOSED_WITHOUT_KOC_CONFIRMATION",
        )
    ).all()
    assert persisted

