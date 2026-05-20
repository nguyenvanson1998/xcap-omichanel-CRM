# Database Diagram

Mermaid ER diagram dưới đây phản ánh schema hiện tại trong `app/models/entities.py`.

```mermaid
erDiagram
    roles ||--o{ users : grants
    teams ||--o{ users : includes
    teams ||--o{ conversations : scopes
    users ||--o{ koc_profiles : creates
    users ||--o{ channel_accounts : connects
    koc_profiles ||--o{ channel_accounts : maps_to
    koc_profiles ||--o{ conversations : owns_profile
    campaigns ||--o{ conversations : runs
    users ||--o{ conversations : owns
    conversations ||--o{ conversation_participants : has
    users ||--o{ conversation_participants : joins
    koc_profiles ||--o{ conversation_participants : joins
    conversations ||--o{ messages : contains
    users ||--o{ messages : sends
    koc_profiles ||--o{ messages : sends
    messages ||--o{ message_attachments : has
    conversations ||--o| booking_deals : has
    conversations ||--o{ pipeline_status_logs : status_history
    users ||--o{ pipeline_status_logs : changes
    conversations ||--o{ follow_up_tasks : schedules
    users ||--o{ follow_up_tasks : assigned
    conversations ||--o{ approval_requests : requests
    users ||--o{ approval_requests : requests
    users ||--o{ approval_requests : decides
    messages ||--o{ approval_requests : evidence
    conversations ||--o{ risk_flags : flagged
    messages ||--o{ risk_flags : evidence
    users ||--o{ audit_logs : acts
    conversations ||--o{ audit_logs : audited
    messages ||--o{ integration_webhook_events : materialized_from

    roles {
        string id PK
        string name UK
    }

    teams {
        string id PK
        string name UK
    }

    users {
        string id PK
        string email UK
        string full_name
        string password_hash
        string role_id FK
        string team_id FK
        boolean is_active
        datetime created_at
    }

    koc_profiles {
        string id PK
        string display_name
        string tier
        numeric benchmark_price
        boolean placeholder
        string locked_by_conversation_id
        string created_by_user_id FK
        datetime created_at
    }

    campaigns {
        string id PK
        string name UK
        numeric budget
        datetime created_at
    }

    channel_accounts {
        string id PK
        string koc_profile_id FK
        string user_id FK
        string channel
        string external_sender_id
        string display_name
        text access_token_encrypted
        datetime token_last_refreshed_at
        datetime created_at
    }

    conversations {
        string id PK
        string koc_profile_id FK
        string campaign_id FK
        string owner_user_id FK
        string team_id FK
        string channel
        string status
        string external_thread_id
        datetime created_at
        datetime updated_at
    }

    conversation_participants {
        string id PK
        string conversation_id FK
        string participant_type
        string user_id FK
        string koc_profile_id FK
        datetime created_at
    }

    messages {
        string id PK
        string conversation_id FK
        string sender_user_id FK
        string sender_koc_profile_id FK
        string direction
        string channel
        text content
        string external_message_id
        datetime created_at
        datetime edited_at
        datetime deleted_at
    }

    message_attachments {
        string id PK
        string message_id FK
        string file_name
        string content_type
        text storage_url
        integer size_bytes
        datetime created_at
    }

    booking_deals {
        string id PK
        string conversation_id FK UK
        numeric final_price
        string approval_status
        text deal_terms
        datetime price_updated_at
        datetime created_at
        datetime updated_at
    }

    pipeline_status_logs {
        string id PK
        string conversation_id FK
        string from_status
        string to_status
        string changed_by_user_id FK
        text reason
        datetime created_at
    }

    follow_up_tasks {
        string id PK
        string conversation_id FK
        string assigned_to_user_id FK
        datetime due_at
        string status
        text note
        datetime created_at
    }

    approval_requests {
        string id PK
        string conversation_id FK
        string requested_by_user_id FK
        string decided_by_user_id FK
        string status
        string evidence_message_id FK
        text decision_reason
        datetime created_at
        datetime decided_at
    }

    risk_flags {
        string id PK
        string conversation_id FK
        string message_id FK
        string type
        string severity
        text reason
        string status
        datetime created_at
        datetime resolved_at
    }

    audit_logs {
        string id PK
        string actor_user_id FK
        string action
        string entity_type
        string entity_id
        string conversation_id FK
        json metadata_json
        datetime created_at
    }

    integration_webhook_events {
        string id PK
        string channel
        string external_event_id
        string external_message_id
        boolean signature_valid
        boolean duplicate
        string status
        json raw_payload
        string message_id FK
        datetime created_at
    }
```

## Important Constraints And Indexes

- `roles.name` unique: role name không bị trùng.
- `teams.name` unique: team name không bị trùng.
- `users.email` unique + indexed: login và lookup user nhanh.
- `campaigns.name` unique: tránh campaign trùng tên trong demo.
- `channel_accounts(channel, external_sender_id)` unique: một external contact chỉ map một lần trên mỗi channel.
- `messages(channel, external_message_id)` unique: dedupe webhook message.
- `booking_deals.conversation_id` unique: mỗi conversation có tối đa một deal record.
- `conversations.owner_user_id` indexed: list inbox theo Booker.
- `conversations.team_id` indexed: Manager list team-wide.
- `conversations(koc_profile_id, campaign_id)` indexed: lookup lifecycle KOC theo campaign.
- `messages.conversation_id` indexed: load message log nhanh.
- `messages.content` indexed: search keyword cơ bản trong MVP.
- `risk_flags.conversation_id` indexed: audit risk theo conversation.
- `audit_logs.conversation_id` indexed: audit lifecycle theo conversation.
- `integration_webhook_events(channel, external_message_id)` indexed: debug/dedupe webhook event.

## Design Notes

- `koc_profiles` là entity trung tâm cho một KOC; một KOC có thể có nhiều `channel_accounts` trên WhatsApp, Telegram, Zalo, Instagram, TikTok.
- `conversations` luôn gắn với `koc_profile_id`, `campaign_id`, `owner_user_id`, và optional `team_id` để enforce RBAC.
- `messages` hỗ trợ cả outbound manual message và inbound webhook message bằng `direction`, `channel`, `sender_user_id`, `sender_koc_profile_id`.
- `integration_webhook_events` lưu raw payload immutable để audit/debug kể cả khi event duplicate hoặc signature invalid.
- `audit_logs` được append-only ở service layer; app không expose update/delete endpoint cho audit log.
- `risk_flags` có thể đến từ rule engine hoặc LLM-assisted review; LLM flags dùng type dạng `LLM_*`.
