# Part D - Refactoring Explanation

The implementation refactors the Part C snippet into a production-oriented FastAPI structure:

- Controllers live in `app/api`.
- Services live in `app/services`.
- Repositories live in `app/repositories`.
- SQLAlchemy models live in `app/models`.
- Pydantic schemas live in `app/schemas`.
- Fraud rules live in `app/risk`.
- Auth/JWT helpers live in `app/security`.

## Key Refactoring Decisions

1. Actor identity comes from JWT.
   `POST /conversations/{id}/messages` does not accept `bookerId`. The current user is loaded from `Authorization: Bearer <token>`.

2. Permission is checked before mutation.
   Booker can write only to owned conversations. Manager can view team conversations. Admin can access all conversations.

3. Message creation is transactional.
   `ConversationService.add_message` creates the message, optional risk flag, and audit log before a single commit. Any failure rolls back the whole operation.

4. Channel is normalized and constrained.
   Allowed channels are `whatsapp`, `telegram`, `viber`, `zalo`, `instagram`, `tiktok`, and `extension`.

5. Webhook ingestion has a different write path.
   Webhook endpoints verify `X-XCAP-Signature`, store raw payloads, dedupe by `channel + external_message_id`, map external sender to KOC/contact, and create inbound messages without trusting user-supplied Booker IDs.

6. Audit logs are append-only.
   The API exposes read endpoints for audit logs but no update/delete endpoint. Service code writes audit records for conversation creation, message creation, webhook receive, risk evaluation, and status change.

7. Risk detection is a separate rule engine.
   Rules detect sensitive money keywords, missing price evidence, deal close without KOC confirmation, final price over benchmark, and commitment before approval.

8. Tests cover the refactor boundary.
   Tests verify permission denial, duplicate webhook handling, raw event logging, risk flag creation, and rollback when audit creation fails.

## Error Codes

- `401`: missing/invalid auth token or webhook signature.
- `403`: authenticated user does not have permission for the conversation.
- `404`: conversation, campaign, owner, or KOC not found.
- `409`: duplicate external message ID.
- `422`: invalid request body or required business reason missing.

