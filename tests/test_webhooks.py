from sqlalchemy import select

from app.models.entities import ChannelAccount, IntegrationWebhookEvent, KocProfile, Message, RiskFlag


def webhook_payload(**overrides):
    payload = {
        "external_event_id": "evt-1",
        "external_message_id": "msg-1",
        "external_sender_id": "wa-user-1",
        "sender_display_name": "New KOC",
        "content": "hello team",
    }
    payload.update(overrides)
    return payload


def test_webhook_wrong_secret_is_rejected_and_logged(client, db_session):
    response = client.post(
        "/webhooks/whatsapp",
        json=webhook_payload(),
        headers={"X-XCAP-Signature": "wrong"},
    )

    assert response.status_code == 401
    event = db_session.scalar(select(IntegrationWebhookEvent))
    assert event is not None
    assert event.status == "rejected"
    assert event.signature_valid is False


def test_duplicate_external_message_id_does_not_create_second_message(client, db_session):
    headers = {"X-XCAP-Signature": "xcap-webhook-secret"}
    first = client.post("/webhooks/whatsapp", json=webhook_payload(), headers=headers)
    second = client.post("/webhooks/whatsapp", json=webhook_payload(external_event_id="evt-2"), headers=headers)

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert second.json()["duplicate"] is True
    messages = db_session.scalars(select(Message).where(Message.external_message_id == "msg-1")).all()
    assert len(messages) == 1


def test_new_sender_creates_placeholder_koc_and_channel_account(client, db_session):
    response = client.post(
        "/webhooks/telegram",
        json=webhook_payload(external_message_id="tg-msg-1", external_sender_id="tg-user-1"),
        headers={"X-XCAP-Signature": "xcap-webhook-secret"},
    )

    assert response.status_code == 200, response.text
    koc = db_session.get(KocProfile, response.json()["koc_profile_id"])
    account = db_session.scalar(
        select(ChannelAccount).where(
            ChannelAccount.channel == "telegram",
            ChannelAccount.external_sender_id == "tg-user-1",
        )
    )
    assert koc is not None
    assert koc.placeholder is True
    assert account is not None


def test_sensitive_keyword_creates_risk_flag(client, db_session):
    response = client.post(
        "/webhooks/whatsapp",
        json=webhook_payload(external_message_id="msg-risk", content="Can we do commission riêng?"),
        headers={"X-XCAP-Signature": "xcap-webhook-secret"},
    )

    assert response.status_code == 200, response.text
    flag = db_session.scalar(select(RiskFlag).where(RiskFlag.type == "SENSITIVE_MONEY_KEYWORD"))
    assert flag is not None
    assert flag.message_id == response.json()["message_id"]


def test_raw_event_is_stored_for_debug(client, db_session):
    response = client.post(
        "/webhooks/whatsapp",
        json=webhook_payload(external_message_id="msg-raw", content="raw log please"),
        headers={"X-XCAP-Signature": "xcap-webhook-secret"},
    )

    assert response.status_code == 200
    event = db_session.scalar(
        select(IntegrationWebhookEvent).where(IntegrationWebhookEvent.external_message_id == "msg-raw")
    )
    assert event is not None
    assert event.raw_payload["content"] == "raw log please"

