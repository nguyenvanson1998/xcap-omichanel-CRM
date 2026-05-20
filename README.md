# XCAP Omni-channel Chat CRM Backend

FastAPI backend for the Senior Software Engineer case study: KOC/KOL booking CRM with conversation inbox, webhook ingestion, audit logs, RBAC, and fraud/risk detection.

## Stack

- FastAPI + Pydantic
- SQLAlchemy 2.x
- PostgreSQL via Docker Compose
- Alembic migrations
- JWT auth
- Pytest

## Quick Start

```bash
uv sync
docker compose up -d postgres
uv run alembic upgrade head
uv run python -m scripts.seed
uv run uvicorn app.main:app --reload
```

The bundled Compose file maps PostgreSQL to host port `55432` by default to avoid collisions with an existing local Postgres. Override with `POSTGRES_PORT=5432 docker compose up -d postgres` if needed.

If Docker is not available and you only need to demo the UI locally, you can use a disposable SQLite database:

```bash
DATABASE_URL=sqlite:///./demo.db uv run python - <<'PY'
from app.core.db import engine
from app.models.base import Base
from app.models import entities  # noqa: F401
Base.metadata.create_all(bind=engine)
PY
DATABASE_URL=sqlite:///./demo.db uv run python -m scripts.seed
DATABASE_URL=sqlite:///./demo.db uv run uvicorn app.main:app --reload
```

Open API docs at:

```text
http://127.0.0.1:8000/docs
```

Open the judge-friendly UI demo at:

```text
http://127.0.0.1:8000/demo
```

## UI Demo Screenshots

The demo UI shows the Part B flow end-to-end: Booker session, omni-channel inbox, webhook-created conversation, risk review, LLM-assisted risk flags, and immutable audit trail.

### Conversation Inbox + Message Log

Webhook ingestion created an inbound WhatsApp thread, then the Booker added an outbound commitment message. The conversation is tied to a KOC profile, campaign, channel, owner, and pipeline status.

![Conversation inbox and message log](docs/assets/demo-inbox-message-log.png)

### Risk Manager

The Risk Center displays deterministic rule findings plus LLM-assisted findings, including off-system payment intent, indirect commission discussion, commitment before approval, and price benchmark risk.

![Risk manager with rule and LLM flags](docs/assets/demo-risk-manager.png)

### Immutable Audit Log

The audit view shows append-only lifecycle events for the same conversation: webhook creation, message ingestion, manual message creation, status change, rule evaluation, and LLM review.

![Immutable audit trail](docs/assets/demo-audit-log.png)

### Webhook + RBAC Sandbox

The sandbox lets reviewers switch seeded identities, simulate WhatsApp/Telegram webhook payloads, and create manual negotiation threads without using external channel APIs.

![Webhook and RBAC sandbox](docs/assets/demo-webhook-sandbox.png)

## Demo Accounts

All seeded accounts use password `password123`.

| Role | Email |
| --- | --- |
| Booker | `booker@xcap.test` |
| Senior Booker | `senior@xcap.test` |
| Manager | `manager@xcap.test` |
| Other team Booker | `other-booker@xcap.test` |
| Admin | `admin@xcap.test` |

Login:

```bash
curl -X POST http://127.0.0.1:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"booker@xcap.test","password":"password123"}'
```

Use the returned token as:

```text
Authorization: Bearer <token>
```

## Key Endpoints

- `POST /auth/login`
- `GET /demo/bootstrap`
- `POST /conversations`
- `GET /conversations`
- `GET /conversations/{conversation_id}/messages`
- `POST /conversations/{conversation_id}/messages`
- `PATCH /conversations/{conversation_id}/status`
- `GET /conversations/{conversation_id}/risk-flags`
- `GET /conversations/{conversation_id}/audit-logs`
- `POST /webhooks/whatsapp`
- `POST /webhooks/telegram`
- `POST /risk/evaluate`
- `POST /risk/llm-review`

LLM risk review defaults to a local heuristic reviewer so the demo and tests run without network access. To use a real OpenAI-compatible API:

```bash
export LLM_PROVIDER=openai
export OPENAI_API_KEY=<your_api_key>
export LLM_MODEL=gpt-4o-mini
```

The LLM reviewer returns structured risk findings with evidence message IDs and persists them as `LLM_*` risk flags when `persist=true`.

Webhook mock secret header:

```text
X-XCAP-Signature: xcap-webhook-secret
```

Example webhook:

```bash
curl -X POST http://127.0.0.1:8000/webhooks/whatsapp \
  -H "Content-Type: application/json" \
  -H "X-XCAP-Signature: xcap-webhook-secret" \
  -d '{
    "external_event_id": "evt-100",
    "external_message_id": "wa-msg-100",
    "external_sender_id": "wa-koc-100",
    "sender_display_name": "Demo KOC",
    "content": "Can we do commission riêng?"
  }'
```

## Run Tests

```bash
uv run pytest
```

The app is configured for PostgreSQL in development. Tests use an isolated SQLAlchemy database fixture so they can validate service behavior quickly without mutating the local PostgreSQL instance.

## Notes

- Message and status mutations always derive actor identity from JWT auth context.
- Message creation, risk flag creation, and audit logging are committed as one transaction.
- Webhooks store immutable raw payloads in `integration_webhook_events`.
- Webhook message dedupe uses `channel + external_message_id`.
- Message content is plaintext for this case study. In production, sensitive content, access tokens, and session material should be encrypted or redacted according to data classification policy.

## Deliverables

- Part A system design note: `docs/partA.MD`.
- Part B coding implementation note: `docs/partB.MD`.
- Part C code review note: `docs/partC.MD`.
- Part D refactoring explanation: `docs/partD.MD`.
- Database ER diagram: `docs/database-diagram.MD`.
- Risk detection extension strategy: `docs/risk-detection-strategy.MD`.
- Source code for coding tasks: implemented in `app/api`, `app/services`, `app/risk`, and `tests`.
- AI usage note: `docs/ai-usage.md`.
