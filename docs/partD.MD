# Part D - Refactoring Task

## Mục tiêu

Refactor đoạn code ở Part C từ một Express handler đơn giản thành thiết kế production-ready cho Chat CRM booking KOC/KOL.

Yêu cầu chính:

- Tách controller / service / repository.
- Lấy user từ auth context, không lấy `bookerId` từ request body.
- Validate request body.
- Check permission theo conversation owner/team.
- Dùng transaction khi create message + risk flag + audit log.
- Deduplicate webhook message bằng `external_message_id`.
- Normalize channel enum.
- Audit log immutable.
- Error code rõ ràng.
- Unit/integration tests cho permission, duplicate, risk flag, transaction rollback.

## Vấn đề của code cũ

Code cũ:

```js
app.post('/api/messages', async (req, res) => {
  const { conversationId, bookerId, content, channel } = req.body;

  const conversation = await db.conversations.findFirst({
    where: { id: conversationId }
  });

  if (!conversation) {
    return res.status(404).json({ message: 'Conversation not found' });
  }

  const message = await db.messages.create({
    data: {
      conversationId,
      senderId: bookerId,
      channel,
      content,
      createdAt: new Date()
    }
  });

  if (content.includes('commission') || content.includes('payment')) {
    await db.riskFlags.create({
      data: {
        conversationId,
        type: 'MONEY_DISCUSSION',
        messageId: message.id
      }
    });
  }

  return res.json(message);
});
```

Các lỗi chính:

- Trust `bookerId` từ client.
- Không check Booker có quyền ghi vào conversation hay không.
- Message và risk flag không nằm trong transaction.
- Không có audit log.
- Không validate channel/content.
- Không có dedupe cho webhook.
- Risk detection hard-code trong controller.
- Không có schema riêng cho inbound webhook message.

## Kiến trúc sau refactor

Trong project hiện tại, refactor được triển khai theo cấu trúc:

```text
app/
  api/              # Controller / route layer
  services/         # Business logic, transaction, permission orchestration
  repositories/     # DB query helpers
  schemas/          # Request/response validation
  security/         # JWT, auth dependency, password hashing
  risk/             # Fraud/risk rule engine
  models/           # SQLAlchemy models
tests/              # Permission, webhook, risk, rollback tests
```

Mapping cụ thể:

- `app/api/conversations.py`: route cho conversation/message/status/audit/risk.
- `app/services/conversations.py`: service xử lý permission, transaction, audit, risk flag.
- `app/repositories/conversations.py`: query conversation/message/dedupe.
- `app/api/webhooks.py`: route mock webhook WhatsApp/Telegram.
- `app/services/webhooks.py`: verify signature, raw event log, dedupe, map sender, create inbound message.
- `app/risk/rules.py`: rule engine phát hiện fraud/risk.
- `app/security/dependencies.py`: lấy current user từ JWT.

## Refactor 1 - Controller chỉ điều phối request/response

Controller không còn chứa logic permission/risk/transaction.

Ví dụ endpoint add message:

```py
@router.post("/{conversation_id}/messages", response_model=MessageResponse, status_code=201)
def add_message(
    conversation_id: str,
    payload: MessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    return ConversationService(db).add_message(
        conversation_id=conversation_id,
        current_user=current_user,
        content=payload.content,
        channel=payload.channel,
        direction=payload.direction,
        external_message_id=payload.external_message_id,
    )
```

Điểm quan trọng:

- `current_user` được lấy từ JWT.
- Body không có `bookerId`.
- Body đã được validate bằng Pydantic schema `MessageCreate`.
- Controller gọi service và return DTO.

## Refactor 2 - Không lấy `bookerId` từ body

Trước refactor:

```js
const { conversationId, bookerId, content, channel } = req.body;
```

Sau refactor:

```py
current_user: User = Depends(get_current_user)
```

Trong service:

```py
message = Message(
    conversation_id=conversation.id,
    sender_user_id=current_user.id,
    direction=direction,
    channel=channel,
    content=content,
    external_message_id=external_message_id,
)
```

Như vậy caller không thể giả mạo sender bằng cách sửa request body.

## Refactor 3 - Validate request body

Schema hiện tại:

```py
class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=10000)
    channel: Channel
    direction: MessageDirection = "outbound"
    external_message_id: str | None = Field(default=None, max_length=255)
```

Validation đảm bảo:

- `content` không rỗng.
- `content` không vượt giới hạn.
- `channel` thuộc enum hỗ trợ.
- `direction` thuộc enum hợp lệ.
- `external_message_id` có giới hạn độ dài.

Channel enum:

```py
Channel = Literal[
    "whatsapp",
    "telegram",
    "viber",
    "zalo",
    "instagram",
    "tiktok",
    "extension",
]
```

## Refactor 4 - Check permission theo owner/team

Permission được tách vào `app/services/permissions.py`.

Logic chính:

```py
def can_view_conversation(user: User, conversation: Conversation) -> bool:
    role = user.role.name
    if role == "admin":
        return True
    if role in MANAGER_ROLES:
        return conversation.team_id == user.team_id
    return conversation.owner_user_id == user.id
```

```py
def can_write_conversation(user: User, conversation: Conversation) -> bool:
    role = user.role.name
    if role == "admin":
        return True
    return conversation.owner_user_id == user.id
```

Áp dụng trong service:

```py
conversation = self.get_authorized(conversation_id, current_user, write=True)
```

Kết quả:

- Booker chỉ write conversation của mình.
- Manager view được team-wide.
- Admin có quyền toàn hệ thống.
- Không có chuyện biết `conversationId` là ghi được message.

## Refactor 5 - Transaction cho message + risk flag + audit log

Trong `ConversationService.add_message`, các thao tác nằm trong cùng một transaction:

```py
try:
    message = Message(...)
    self.db.add(message)
    self.db.flush()

    finding = message_keyword_risk(message)
    if finding:
        self.db.add(RiskFlag(...))

    create_audit_log(...)

    self.db.commit()
    self.db.refresh(message)
    return message
except Exception:
    self.db.rollback()
    raise
```

Ý nghĩa:

- Nếu tạo audit log lỗi, message bị rollback.
- Nếu tạo risk flag lỗi, message bị rollback.
- Không tạo dữ liệu nửa vời.
- Audit trail luôn đi kèm mutation.

## Refactor 6 - Risk detection tách khỏi controller

Risk rule không còn hard-code trong route.

Rule engine nằm ở:

```text
app/risk/rules.py
```

Các rule đã implement:

- Message chứa sensitive money keywords.
- Final price có nhưng không có price evidence trong chat.
- Deal closed nhưng không có KOC confirmation.
- Final price lớn hơn 150% benchmark.
- Có commitment message trước approval.

Ví dụ:

```py
def message_keyword_risk(message: Message) -> RiskFinding | None:
    keyword = find_sensitive_keyword(message.content)
    if not keyword:
        return None
    return RiskFinding(
        type="SENSITIVE_MONEY_KEYWORD",
        severity="high" if "riêng" in keyword or "ngoài" in keyword else "medium",
        reason=f"Message contains sensitive money keyword: {keyword}",
        message_id=message.id,
    )
```

## Refactor 7 - Webhook ingestion có flow riêng

Webhook không dùng chung flow với manual/outbound message vì schema và trust boundary khác nhau.

Endpoint:

```text
POST /webhooks/whatsapp
POST /webhooks/telegram
```

Webhook service xử lý:

1. Normalize channel.
2. Verify `X-XCAP-Signature`.
3. Store raw payload vào `integration_webhook_events`.
4. Dedupe bằng `channel + external_message_id`.
5. Map `external_sender_id` sang `channel_accounts`.
6. Tạo placeholder KOC nếu sender mới.
7. Tạo hoặc reuse conversation active.
8. Save inbound message.
9. Run keyword risk detection.
10. Create audit log.

Đoạn dedupe:

```py
existing = self.conversations.get_message_by_external_id(
    channel,
    payload.external_message_id,
)

if existing:
    self.events.create_event(
        channel=channel,
        raw_payload=raw_payload,
        signature_valid=True,
        status="duplicate",
        duplicate=True,
        external_message_id=payload.external_message_id,
        message_id=existing.id,
    )
    self.db.commit()
    return WebhookIngestResponse(status="duplicate", duplicate=True)
```

## Refactor 8 - Audit log immutable

Audit log được tạo qua helper:

```py
def create_audit_log(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str,
    actor_user_id: str | None = None,
    conversation_id: str | None = None,
    metadata: dict | None = None,
) -> AuditLog:
    audit = AuditLog(...)
    db.add(audit)
    db.flush()
    return audit
```

Các action đang audit:

- `conversation.created`
- `message.created`
- `conversation.status_changed`
- `conversation.created_from_webhook`
- `message.received_webhook`
- `risk.evaluated`

API chỉ có read audit logs:

```text
GET /conversations/{conversation_id}/audit-logs
```

Không có endpoint update/delete audit log.

## Refactor 9 - Error code rõ ràng

Các lỗi nghiệp vụ được map rõ:

- `401`: thiếu/sai JWT hoặc webhook signature.
- `403`: user không có quyền với conversation.
- `404`: không tìm thấy conversation/KOC/campaign/owner.
- `409`: duplicate external message ID.
- `422`: request body không hợp lệ hoặc thiếu lost reason.
- `500`: lỗi bất ngờ, transaction rollback.

Ví dụ:

```py
if not allowed:
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Conversation access denied",
    )
```

## Test coverage cho Part D

Tests nằm trong:

```text
tests/test_conversations.py
tests/test_webhooks.py
tests/test_risk_rules.py
```

Các case đã cover:

- Booker chỉ list conversation của mình.
- Manager list được conversation trong team.
- Booker không add message vào conversation không thuộc quyền.
- Add message tạo immutable audit log.
- Conversation bắt buộc có KOC và campaign.
- Status change tạo audit log.
- Transaction rollback nếu audit log fail.
- Webhook sai secret bị reject.
- Duplicate `external_message_id` không tạo message lần hai.
- Sender mới tạo KOC/contact placeholder.
- Message có `commission riêng` tạo risk flag.
- Raw webhook payload được lưu.
- Risk rules cho price evidence, sensitive keyword, benchmark, commit before approval.

Kết quả test gần nhất:

```text
18 passed
```

## Before / After

### Before

- Controller làm tất cả.
- Client truyền `bookerId`.
- Không permission check.
- Không transaction.
- Không audit.
- Risk detection hard-code.
- Không dedupe webhook.

### After

- Controller mỏng, service xử lý nghiệp vụ.
- User lấy từ JWT.
- Permission check tập trung.
- Message + risk flag + audit log atomic.
- Risk detection là module riêng.
- Webhook có schema, signature verification, raw event log và dedupe.
- Tests bảo vệ các behavior nhạy cảm.

## Kết luận

Refactor Part D biến endpoint message từ prototype handler thành luồng write an toàn hơn cho Chat CRM:

- Không thể giả mạo Booker bằng body.
- Không thể ghi message vào conversation không thuộc quyền.
- Không để message tồn tại nếu audit/risk transaction fail.
- Có dấu vết audit cho các mutation quan trọng.
- Webhook inbound có dedupe và raw event evidence.
- Risk detection có thể mở rộng thêm rule mới mà không sửa controller.

