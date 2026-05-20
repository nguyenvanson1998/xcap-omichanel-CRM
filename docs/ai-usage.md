# AI Usage Note

AI assistant used: Codex in the Codex desktop environment.

## Prompts Used

- User provided the full XCAP case study and requested implementation of Task 1, Task 2, Task 3, then Part C and Part D.
- A planning pass selected FastAPI + SQLAlchemy + PostgreSQL Docker, JWT auth, Markdown docs, and backend-only scope.
- Implementation prompt was the approved plan pasted back by the user.

## What AI Helped With

- Scaffolding project structure.
- Designing database entities and relationships.
- Implementing FastAPI controllers, service layer, repositories, JWT auth, webhook ingestion, audit logging, and risk rules.
- Writing tests for RBAC, webhook dedupe, raw event storage, risk flags, and rollback.
- Drafting code review and refactoring documentation.

## Corrections and Human-Style Review Applied

- Kept Booker identity out of request bodies and derived it from JWT context.
- Added transaction rollback coverage so message creation does not survive failed audit logging.
- Added webhook raw event storage even for rejected signatures.
- Normalized channel enums and sensitive keyword detection.
- Kept plaintext message storage for case-study simplicity while documenting production encryption/redaction requirements.

