# Part A - System Design Note

## Slide 1 - MVP Goal

Build MVP backend cho Omni-channel Chat CRM phục vụ đội Booking KOC/KOL.

Mục tiêu chính:

- Quản lý KOC CRM database.
- Quản lý Booker, Manager, Admin và team ownership.
- Gom hội thoại đa kênh vào một workspace nội bộ.
- Lưu message, file/media metadata, deal terms, approval evidence.
- Theo dõi lifecycle từ contact đến negotiation, approval, close.
- Detect risk/fraud liên quan đến giá, commission, payment, deal terms.
- Cung cấp audit trail đủ để Manager review.

Non-goals cho MVP:

- Không build full real-time chat UI.
- Không tích hợp production API thật của WhatsApp/Meta/Zalo/TikTok.
- Không build microservices sớm khi domain còn thay đổi.

## Slide 2 - Architecture Choice

Chọn modular monolith cho MVP.

Lý do:

- Domain còn đang hình thành, modular monolith giúp iterate nhanh.
- Transaction giữa message, risk flag, audit log rất quan trọng, monolith xử lý đơn giản hơn.
- Dễ test end-to-end cho permission, webhook dedupe, audit trail.
- Tránh over-engineer queue/microservices khi traffic MVP chưa rõ.

Các module backend chính:

- Auth/RBAC module.
- KOC CRM module.
- Conversation inbox module.
- Message ingestion module.
- Channel connector layer.
- Deal/pipeline module.
- Risk detection module.
- Audit log module.
- Webhook event log module.

Architecture sketch:

```mermaid
flowchart LR
  Booker["Booker / Manager"] --> API["FastAPI Backend"]
  Channel["WhatsApp / Telegram / Extension Webhook"] --> Webhook["Webhook Receiver"]
  Webhook --> API
  API --> Auth["Auth + RBAC"]
  API --> CRM["KOC CRM + Conversation Service"]
  API --> Risk["Risk Rule Engine"]
  API --> Audit["Audit Log Service"]
  CRM --> DB[("PostgreSQL")]
  Risk --> DB
  Audit --> DB
  API --> Storage["Object Storage for Media"]
```

Scale-ready decisions:

- Channel connector layer tách khỏi business service.
- Webhook raw events lưu riêng để replay/debug.
- `external_message_id` dedupe chuẩn bị cho at-least-once delivery.
- Risk engine tách module để sau này chuyển sang background worker.
- Media storage tách object storage, DB chỉ lưu metadata.

## Slide 3 - Data Storage, Queue, Search

Database:

- PostgreSQL cho core transactional data.
- Strong constraints cho external IDs, ownership, message relation.
- JSON column cho webhook raw payload và audit metadata.

Event queue/background worker:

- MVP có thể xử lý sync trong request với transaction.
- Nên thiết kế sẵn interface để sau này chuyển các task nặng sang worker:
  - Media download/transcode.
  - Webhook replay.
  - AI/risk enrichment.
  - Search indexing.
  - Follow-up reminder dispatch.

File/media storage:

- Object storage như S3/GCS/MinIO.
- DB lưu `storage_url`, `content_type`, `checksum`, `size_bytes`.
- File upload/download phải qua signed URL hoặc backend proxy có permission check.

Audit log:

- MVP lưu trong PostgreSQL bảng `audit_logs`.
- Append-only ở application layer.
- Không expose update/delete endpoint.
- Production có thể stream sang warehouse/SIEM.

Search conversation:

- MVP dùng PostgreSQL index/full text search.
- Khi message volume lớn, chuyển sang OpenSearch/Elasticsearch.
- Source of truth vẫn là PostgreSQL; search engine chỉ là projection.

## Slide 4 - Channel Integration Strategy

Không yêu cầu nhân viên nhập password tài khoản cá nhân vào hệ thống nội bộ.

Hướng đúng:

- Official API.
- OAuth/QR/session token được mã hóa.
- Company-owned accounts.
- Managed provider.
- Browser extension được quản lý bảo mật cho fallback.

| Channel | MVP Integration Approach | Risk / Limitation | Future Plan |
| --- | --- | --- | --- |
| WhatsApp | Business API / Cloud API / approved provider | Không lưu password cá nhân; phụ thuộc business account/provider | Full inbox sync, two-way messaging |
| Instagram | Instagram Messaging API cho professional account | Phụ thuộc Meta permission và account type | Two-way inbox với webhook sync |
| Telegram | Bot API hoặc managed bot/channel | Không tương đương personal DM đầy đủ | Bot-based flow, managed account routing |
| Viber | Viber Bot API | Chủ yếu bot/business inbox | Commercial inbox integration |
| Zalo | Zalo OA API/Webhook | Chủ yếu OA, không phải personal Zalo đầy đủ | OA inbox + contact mapping |
| TikTok | Business Messaging API nếu account đủ điều kiện | Phụ thuộc TikTok Business authorization | TikTok DM inbox khi approved |
| Extension | Browser extension capture/log | Rủi ro bảo mật/compliance nếu capture sai | Fallback có policy, encryption, allowlist, audit |

Connector design:

- Chuẩn hóa inbound event thành internal message command.
- Mỗi connector implement verify signature, normalize payload, map sender, dedupe.
- Raw payload luôn lưu vào `integration_webhook_events`.

## Slide 5 - Core Database Design

Core tables:

- `users`: Booker/Manager/Admin identity.
- `roles`: RBAC role.
- `teams`: scope cho Manager.
- `koc_profiles`: KOC CRM profile, tier, benchmark price.
- `campaigns`: campaign/deal context.
- `channel_accounts`: map KOC/user với external channel identity.
- `conversations`: owner, team, KOC, campaign, channel, pipeline status.
- `conversation_participants`: Booker/KOC participants.
- `messages`: chat messages, direction, channel, external IDs.
- `message_attachments`: file/media metadata.
- `booking_deals`: final price, terms, approval status.
- `pipeline_status_logs`: status transition history.
- `follow_up_tasks`: follow-up reminders.
- `approval_requests`: manager approval workflow.
- `risk_flags`: fraud/risk findings.
- `audit_logs`: immutable activity log.
- `integration_webhook_events`: raw webhook events.

Important constraints/indexes:

- `users.email` unique.
- `roles.name` unique.
- `channel_accounts(channel, external_sender_id)` unique.
- `messages(channel, external_message_id)` unique for webhook dedupe.
- Index `messages.conversation_id`.
- Index `messages.content` for MVP search.
- Index `conversations.owner_user_id`, `conversations.team_id`.
- Index `risk_flags.conversation_id`.

Mapping KOC with many channels:

- One `koc_profiles` row can have many `channel_accounts`.
- Each channel account maps a channel-specific external identity.

Avoid duplicate Booker contact:

- Conversation ownership by `owner_user_id`.
- KOC lock/unlock policy via active conversation.
- Manager override creates audit log.
- Future: unique active assignment per `koc_profile_id + campaign_id`.

Token/session safety:

- Never store plaintext password.
- Store OAuth/session tokens encrypted.
- Audit token refresh/connect events.
- Restrict token access to connector service.

## Slide 6 - Conversation & CRM Pipeline

Suggested pipeline:

```text
New Lead
-> Assigned
-> Contacted
-> Waiting Reply
-> Replied
-> Qualified
-> Negotiating
-> Approval Pending
-> Approved
-> Deal Closed
-> Payment Pending
-> Rebook Later
```

Terminal/side statuses:

- `Lost`
- `Rebook Later`

Permission model:

- Booker can move own conversation through working statuses.
- Manager approves deal and can unlock/reassign KOC.
- Admin can override with audit.
- Finance can view payment-related terms but should not approve deal terms.

Validation examples:

| Transition | Required Evidence |
| --- | --- |
| Negotiating -> Approval Pending | Final price, deal terms, message evidence |
| Approval Pending -> Approved | Manager approval, budget validation |
| Approved -> Deal Closed | Agreement summary and KOC confirmation |
| Deal Closed -> Payment Pending | KOC confirmation and payment terms |
| Any -> Lost | Lost reason required |

Auto follow-up:

- `Contacted -> Waiting Reply`: create reminder after SLA window.
- No inbound reply after last outbound message: create follow-up task.
- `Rebook Later`: create future follow-up.

Manager approval required:

- Final price above threshold or benchmark band.
- Sensitive money keyword appears.
- Deal terms changed after approval.
- Booker tries to close without evidence.

## Slide 7 - Fraud / Risk Detection

MVP risk engine approach:

- Rules produce typed `risk_flags`.
- Each flag has `type`, `severity`, `reason`, `message_id`, `status`.
- Risk can be warning, blocking validation, or manager review requirement.

Core rules:

| Rule | Trigger | Action |
| --- | --- | --- |
| Price changed without chat evidence | Final price exists but no message mentions price/fee/VND | Block approval or require manager review |
| Deal closed without KOC confirmation | Status `deal_closed` but no inbound confirmation | Block close |
| Sensitive money keyword | Message contains `commission riêng`, `bank riêng`, `ngoài hệ thống`, `payment`, `cash`, `refund` | Create high risk flag |
| Multi-Booker contact | Same KOC has active conversations with multiple Bookers | Manager review |
| Personal channel missing log | Deal updated without system message evidence | Audit flag |
| Price above benchmark | Final price > 150% benchmark | Manager approval |
| Approval after commitment | Commitment message before approval | High risk flag |
| Message edit/delete near approval | Edits/deletes around approval timestamp | Audit flag |
| Repeated close without evidence | Booker has many closed deals missing evidence | Manager dashboard alert |

Risk score:

- Low: informational mismatch.
- Medium: needs review.
- High: potential fraud, block or require approval.
- Score can be additive: keyword + price anomaly + missing evidence increases severity.

False positive reduction:

- Store evidence message IDs.
- Allow Manager resolve with reason.
- Use channel/context-specific keyword lists.
- Distinguish KOC inbound confirmation from Booker outbound claim.
- Tune benchmark by KOC tier/campaign type.

Production extension: hybrid risk detection.

| Method | Best For | Notes |
| --- | --- | --- |
| Deterministic rules | Policy checks, required evidence, duplicate webhook, price threshold | Fast, explainable, should remain hard-block layer |
| ML classifier | Ranking conversations by probability of fraud/review need | Needs labeled Manager decisions and drift monitoring |
| LLM semantic reviewer | Understanding context, extracting deal terms, detecting indirect off-system payment intent | Use async, structured JSON, evidence message IDs, no solo hard-block |
| Embeddings | Finding paraphrases of risky intents | Cheaper than LLM generation, needs threshold tuning |
| Anomaly detection | Booker/KOC behavior over time | Detects repeated missing evidence, price anomalies, edit/delete spikes |
| Graph detection | Collusion and repeated relationships | Useful for Booker-KOC-channel-payment networks |

Recommended rollout:

- Phase 1: rule engine + audit + manager review.
- Phase 2: LLM suggests risk flags and extracts evidence summaries.
- Phase 3: train ML classifier from Manager-resolved risk labels.
- Phase 4: add anomaly and graph risk dashboard.

LLM guardrails:

- Redact tokens/secrets before sending context.
- Require structured JSON output.
- Require evidence message IDs.
- Store model/prompt/output version for audit.
- Treat LLM as recommendation layer, not sole approval blocker.

## Slide 8 - RBAC, Audit, MVP vs Scale

RBAC matrix:

| Action | Booker | Senior Booker | Manager | Finance | Admin |
| --- | --- | --- | --- | --- | --- |
| Connect own channel | Yes | Yes | View | No | Yes |
| View own conversations | Yes | Yes | Yes, team-wide | Limited | Yes |
| View all financial terms | Limited | Limited | Yes | Yes | Yes |
| Approve deal | No | Limited | Yes | No | Yes |
| Unlock KOC | No | Limited | Yes | No | Yes |
| Export chat logs | No | No | Yes | Payment-related | Yes |
| Delete message | No | No | No | No | Restricted Admin only |

Audit events:

- Login/connect channel.
- Token refresh.
- Message send/receive.
- Message edit/delete.
- Conversation owner change.
- KOC lock/unlock.
- Deal price update.
- Approval decision.
- Export data.
- Risk flag created/resolved.

Why not over-engineer MVP:

- Modular monolith keeps development fast and transaction-safe.
- PostgreSQL is enough for CRM + message MVP.
- Worker/search can be added behind clear boundaries.
- Connector layer isolates channel-specific complexity.

Scale later:

- Add queue for webhook processing.
- Add search engine projection.
- Split connector service if webhook traffic grows.
- Add object storage scanning/transcoding worker.
- Add analytics warehouse for Manager audit dashboard.
