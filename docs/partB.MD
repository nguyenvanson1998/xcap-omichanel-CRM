# Part B - AI Agent Coding Task Implementation Note

## Summary

Part B đã được implement trong backend FastAPI hiện tại, tập trung vào 3 task:

- Task 1: Conversation Inbox + Message Log.
- Task 2: Channel Webhook Ingestion.
- Task 3: Fraud Detection Rules.

Source code chính:

- `app/api/conversations.py`
- `app/api/webhooks.py`
- `app/api/risk.py`
- `app/api/demo.py`
- `app/services/conversations.py`
- `app/services/webhooks.py`
- `app/risk/rules.py`
- `app/models/entities.py`
- `app/static/demo.html`
- `app/static/demo.css`
- `app/static/demo.js`

Tests:

- `tests/test_conversations.py`
- `tests/test_webhooks.py`
- `tests/test_risk_rules.py`

Kết quả test:

```text
18 passed
```

## UI Demo

UI demo cho giám khảo:

```text
http://127.0.0.1:8000/demo
```

Demo screen gồm:

- Login nhanh bằng Booker/Manager/Admin seed account.
- Conversation inbox.
- Create conversation với KOC + campaign + channel.
- Message timeline và composer.
- Status update.
- Webhook simulator cho WhatsApp/Telegram.
- Risk evaluation panel.
- Audit log panel.

UI gọi API thật của backend, không mock dữ liệu phía frontend.

## Task 1 - Conversation Inbox + Message Log

Implemented APIs:

- `POST /conversations`: create conversation.
- `GET /conversations`: list conversations theo quyền user.
- `GET /conversations/{conversation_id}/messages`: list messages.
- `POST /conversations/{conversation_id}/messages`: add message.
- `PATCH /conversations/{conversation_id}/status`: mark status.
- `GET /conversations/{conversation_id}/audit-logs`: audit trail.
- `GET /conversations/{conversation_id}/risk-flags`: risk evidence.

Behavior:

- Conversation bắt buộc gắn với `koc_profile_id` và `campaign_id`.
- Message sender lấy từ JWT current user, không lấy `bookerId` từ body.
- Booker chỉ xem/ghi conversation của mình.
- Manager xem được conversation trong team.
- Add message tạo audit log immutable.
- Status change tạo pipeline status log và audit log.

Relevant tests:

- Booker chỉ list được conversation của mình.
- Manager list được conversation team.
- Booker không add message vào conversation không thuộc quyền.
- Add message tạo audit log.
- Conversation thiếu campaign bị reject.
- Status change tạo audit log.
- Transaction rollback nếu audit log fail.

## Task 2 - Channel Webhook Ingestion

Implemented APIs:

- `POST /webhooks/whatsapp`
- `POST /webhooks/telegram`

Webhook header:

```text
X-XCAP-Signature: xcap-webhook-secret
```

Webhook payload:

```json
{
  "external_event_id": "evt-100",
  "external_message_id": "wa-msg-100",
  "external_sender_id": "wa-koc-100",
  "sender_display_name": "Demo KOC",
  "content": "Can we do commission riêng?",
  "campaign_id": null
}
```

Behavior:

- Verify mock secret.
- Reject webhook sai secret.
- Store raw payload vào `integration_webhook_events`.
- Dedupe bằng `channel + external_message_id`.
- Map `external_sender_id` sang `channel_accounts`.
- Sender mới tạo placeholder `koc_profiles`.
- Tạo hoặc reuse active conversation cho KOC + channel.
- Save inbound message.
- Create risk flag nếu message có keyword nhạy cảm.

Relevant tests:

- Webhook sai secret bị reject và vẫn log event.
- Duplicate `external_message_id` không tạo message lần hai.
- Sender mới tạo KOC/contact placeholder.
- Message có `commission riêng` tạo risk flag.
- Raw event được lưu để audit/debug.

## Task 3 - Fraud Detection Rules

Risk engine nằm ở:

```text
app/risk/rules.py
```

Implemented API:

```text
POST /risk/evaluate
POST /risk/llm-review
```

Input:

```json
{
  "conversation_id": "...",
  "deal_price": 20000000,
  "approval_status": "pending",
  "koc_benchmark_price": 10000000,
  "pipeline_status": "negotiating"
}
```

Output:

```json
[
  {
    "conversation_id": "...",
    "message_id": null,
    "type": "FINAL_PRICE_ABOVE_BENCHMARK",
    "severity": "medium",
    "reason": "Final price is greater than 150% of KOC benchmark price.",
    "status": "open"
  }
]
```

Rules implemented:

- `PRICE_CHANGED_WITHOUT_CHAT_EVIDENCE`
- `DEAL_CLOSED_WITHOUT_KOC_CONFIRMATION`
- `SENSITIVE_MONEY_KEYWORD`
- `FINAL_PRICE_ABOVE_BENCHMARK`
- `COMMITMENT_BEFORE_APPROVAL`

Current implementation is rule-based for MVP. Production extension options are documented in:

```text
docs/risk-detection-strategy.MD
```

Recommended future path:

- Keep deterministic rules for hard policy checks.
- Add LLM semantic reviewer for conversation understanding and evidence extraction.
- Add supervised ML classifier after Manager decisions create enough labels.
- Add anomaly/graph detection for repeated suspicious Booker/KOC behavior.

Implemented LLM review:

- Endpoint: `POST /risk/llm-review`.
- Runtime default: local heuristic LLM fallback for demo/tests without network.
- Real provider: set `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, and `LLM_MODEL`.
- Output: structured findings with `type`, `severity`, `confidence`, `reason`, `evidence_message_ids`.
- Persisted flags are stored as `LLM_<TYPE>` in `risk_flags`.
- Audit action: `risk.llm_reviewed`.

Sensitive keywords include:

- `cash`
- `payment`
- `commission`
- `commission riêng`
- `ngoài hệ thống`
- `bank riêng`
- `fee`
- `bonus`
- `bonus riêng`
- `discount`
- `refund`

Relevant tests:

- Không tạo risk nếu chat có price evidence hợp lệ.
- Tạo risk nếu final price đổi nhưng chat không nhắc giá.
- Tạo risk nếu có keyword nhạy cảm.
- Tạo risk nếu price vượt benchmark.
- Tạo risk nếu commit trước approval.
- Tạo risk nếu deal closed thiếu KOC confirmation.

## Demo Flow

1. Login:

```bash
curl -X POST http://127.0.0.1:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"booker@xcap.test","password":"password123"}'
```

2. Create conversation:

```bash
curl -X POST http://127.0.0.1:8000/conversations \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "koc_profile_id": "<koc_id>",
    "campaign_id": "<campaign_id>",
    "channel": "whatsapp"
  }'
```

3. Add message:

```bash
curl -X POST http://127.0.0.1:8000/conversations/<conversation_id>/messages \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"content":"Final price is 10m VND","channel":"whatsapp"}'
```

4. Ingest webhook:

```bash
curl -X POST http://127.0.0.1:8000/webhooks/whatsapp \
  -H "Content-Type: application/json" \
  -H "X-XCAP-Signature: xcap-webhook-secret" \
  -d '{
    "external_event_id": "evt-demo-1",
    "external_message_id": "msg-demo-1",
    "external_sender_id": "wa-demo-koc",
    "sender_display_name": "Demo KOC",
    "content": "Can we discuss commission riêng?"
  }'
```

5. Evaluate risk:

```bash
curl -X POST http://127.0.0.1:8000/risk/evaluate \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "conversation_id": "<conversation_id>",
    "deal_price": 20000000,
    "approval_status": "pending",
    "koc_benchmark_price": 10000000,
    "pipeline_status": "negotiating"
  }'
```
