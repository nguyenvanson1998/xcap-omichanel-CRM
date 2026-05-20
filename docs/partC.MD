# Part C - Code Review Task

## Code được review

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

## Review Summary

Đoạn code này chưa an toàn để đưa vào Chat CRM thật vì đang tin dữ liệu từ client, thiếu kiểm tra quyền theo conversation, thiếu transaction, thiếu audit log, và risk detection quá đơn giản. Với hệ thống booking KOC/KOL, message là bằng chứng approval và audit, nên write path phải được thiết kế như luồng nghiệp vụ nhạy cảm chứ không chỉ là insert DB thông thường.

## Findings

### 1. Không được tin `bookerId` từ request body

`bookerId` là identity của actor, không phải input nghiệp vụ. Nếu API nhận `bookerId` từ body, Booker có thể giả mạo người khác bằng cách gửi:

```json
{
  "conversationId": "conversation-cua-nguoi-khac",
  "bookerId": "manager-id",
  "content": "Approved payment",
  "channel": "whatsapp"
}
```

Hướng đúng:

- Lấy user từ auth context, ví dụ `req.user` sau khi verify JWT/session.
- Không cho client truyền `senderId` hoặc `bookerId` cho message outbound.
- Với webhook inbound, sender phải được map từ `external_sender_id`, không phải từ user input.

### 2. Thiếu permission check trên conversation

Code chỉ kiểm tra conversation có tồn tại hay không:

```js
where: { id: conversationId }
```

Như vậy Booker có thể ghi message vào conversation của Booker khác nếu biết ID. Đây là lỗi nghiêm trọng vì có thể làm sai lệch bằng chứng hội thoại, approval evidence và audit trail.

Cần kiểm tra:

- Booker chỉ được write conversation do mình sở hữu.
- Senior Booker có thể được quyền theo team hoặc theo assignment policy.
- Manager chỉ được view/audit team-wide, không mặc định được gửi message thay Booker.
- Admin cần quyền đặc biệt, vẫn phải audit.

Ví dụ query an toàn hơn:

```js
const conversation = await db.conversations.findFirst({
  where: {
    id: conversationId,
    ownerUserId: req.user.id
  }
});
```

Với Manager/team scope thì nên đưa logic này vào permission service thay vì nhét hết vào controller.

### 3. Booker có thể ghi message vào conversation của người khác

Có. Vì code không ràng buộc `conversation.ownerUserId`, `teamId`, `assignedBookerId`, hoặc participant của conversation với authenticated user.

Impact:

- Làm giả lịch sử deal.
- Gài keyword/risk vào conversation của người khác.
- Tạo bằng chứng giả cho approval.
- Che dấu việc Booker thật không có chat evidence.

Severity: high.

### 4. Cần transaction giữa message, risk flag và audit log

Hiện tại message được tạo trước, risk flag tạo sau. Nếu tạo risk flag lỗi, hệ thống vẫn lưu message nhưng thiếu risk flag. Nếu sau này thêm audit log mà audit lỗi, message cũng có thể bị lưu mà không có audit.

Hướng đúng:

```js
await db.$transaction(async (tx) => {
  const message = await tx.messages.create(...);
  const riskFlags = await riskService.detectMessageRisk(message);
  await tx.riskFlags.createMany(...);
  await tx.auditLogs.create(...);
});
```

Các thao tác nên atomic:

- Create message.
- Create risk flag nếu có.
- Create immutable audit log.
- Update conversation last activity/status nếu cần.

### 5. Keyword detection hiện tại không đủ

Code hiện tại:

```js
content.includes('commission') || content.includes('payment')
```

Vấn đề:

- Case-sensitive, bỏ sót `Commission`, `PAYMENT`.
- Bỏ sót tiếng Việt: `hoa hồng`, `ngoài hệ thống`, `bank riêng`, `bonus riêng`, `tiền riêng`.
- Không normalize dấu, spacing, punctuation.
- Không có severity/risk score.
- Không tránh false positive.
- Không phát hiện ngữ cảnh như commit trước approval hoặc giá cao bất thường.

Nên tách thành rule engine:

- Normalize text.
- Check sensitive keywords.
- Check price evidence.
- Check benchmark.
- Check approval state.
- Trả về typed risk flags như `SENSITIVE_MONEY_KEYWORD`, `COMMITMENT_BEFORE_APPROVAL`, `PRICE_CHANGED_WITHOUT_CHAT_EVIDENCE`.

### 6. Thiếu audit log immutable

Message trong hệ thống này là bằng chứng nghiệp vụ. Mỗi mutation quan trọng phải có audit log append-only.

Cần audit:

- Message created.
- Message received from webhook.
- Message edited/deleted.
- Risk flag created/resolved.
- Conversation status changed.
- Conversation owner changed.
- Deal price updated.
- Approval requested/approved/rejected.
- Export chat log.

Audit log nên có:

- `actorUserId`
- `action`
- `entityType`
- `entityId`
- `conversationId`
- `metadata`
- `createdAt`

Không nên expose endpoint update/delete audit log.

### 7. Cần validate request body

Controller hiện tại không validate:

- `conversationId` có đúng format không.
- `content` rỗng hoặc quá dài.
- `channel` có thuộc enum được hỗ trợ không.
- `channel` có match với conversation không.
- `content` có chứa dữ liệu không hợp lệ không.
- Attachment/media có metadata hợp lệ không.

Nên dùng schema validation, ví dụ Zod/Joi/class-validator, trước khi gọi service.

### 8. Cần sanitize/encrypt content tùy classification

Không nên tự ý strip/sanitize làm mất bằng chứng hội thoại, nhưng cần xử lý an toàn:

- Escape output ở UI để tránh XSS.
- Không log raw content vào application logs.
- Encrypt sensitive content at rest nếu policy yêu cầu.
- Redact token/password/bank info khi export cho role không đủ quyền.
- Có retention policy cho media/chat logs.

Với token/session của channel account, bắt buộc mã hóa, không lưu plaintext.

### 9. Thiếu attachment/media support

Case study yêu cầu lưu file, ảnh chụp, voice note, approval evidence. Schema message chỉ có `content`, chưa đủ.

Cần thêm bảng hoặc model:

- `message_attachments`
- `messageId`
- `fileName`
- `contentType`
- `storageUrl`
- `checksum`
- `sizeBytes`
- `createdAt`

Media nên lưu object storage, DB chỉ lưu metadata và URL/key.

### 10. Error handling chưa đủ

Hiện code chưa handle rõ:

- Validation error: `400` hoặc `422`.
- Unauthorized: `401`.
- Forbidden conversation access: `403`.
- Conversation not found: `404`.
- Duplicate external message: `409`.
- DB/risk/audit failure: rollback + `500`.

Không nên return raw DB error cho client. Nên có centralized error middleware.

### 11. Nếu message đến từ webhook bên ngoài thì schema khác

Webhook message không nên dùng cùng body với manual/outbound message.

Webhook cần thêm:

- `channel`
- `external_event_id`
- `external_message_id`
- `external_sender_id`
- `external_thread_id`
- `timestamp`
- `raw_payload`
- `signature`
- `direction = inbound`

Webhook flow:

1. Verify signature/secret.
2. Store raw webhook event.
3. Dedupe bằng `channel + external_message_id`.
4. Map external sender sang `channel_accounts`.
5. Tạo placeholder KOC nếu sender mới.
6. Tạo hoặc reuse conversation.
7. Save message.
8. Run risk detection.
9. Create audit log.

### 12. Cần immutable raw event log cho webhook

Có. Raw webhook payload là bằng chứng/debug source rất quan trọng.

Cần bảng `integration_webhook_events` lưu:

- `channel`
- `external_event_id`
- `external_message_id`
- `signature_valid`
- `duplicate`
- `status`
- `raw_payload`
- `message_id`
- `created_at`

Ngay cả webhook sai secret cũng nên log metadata tối thiểu để audit/security monitoring, nhưng tránh lưu secret raw.

## Refactor đề xuất

### Controller

Controller chỉ nên:

- Lấy `req.user` từ auth middleware.
- Validate body.
- Gọi service.
- Return response/error.

Không nên chứa permission logic, transaction logic, hoặc risk rule phức tạp.

### Service

`MessageService.createMessage` chịu trách nhiệm:

- Load conversation.
- Check permission.
- Normalize channel.
- Create message trong transaction.
- Run risk detection.
- Create risk flags.
- Create audit log.

### Repository

Repository chịu trách nhiệm DB query:

- `findConversationForWrite(user, conversationId)`
- `createMessage`
- `createRiskFlags`
- `createAuditLog`
- `findByExternalMessageId`

### Risk Service

Risk service trả về danh sách findings:

```ts
type RiskFinding = {
  type: string;
  severity: 'low' | 'medium' | 'high';
  reason: string;
  messageId?: string;
};
```

Không nên hard-code detection trong controller.

## Pseudo-code refactor

```ts
app.post('/api/messages', authRequired, validate(createMessageSchema), async (req, res, next) => {
  try {
    const message = await messageService.createOutboundMessage({
      actor: req.user,
      conversationId: req.body.conversationId,
      content: req.body.content,
      channel: req.body.channel,
      attachments: req.body.attachments ?? []
    });

    return res.status(201).json(message);
  } catch (error) {
    return next(error);
  }
});
```

```ts
async function createOutboundMessage(input) {
  return db.$transaction(async (tx) => {
    const conversation = await conversationRepo.findById(tx, input.conversationId);
    if (!conversation) throw new NotFoundError('Conversation not found');

    permissionService.assertCanWriteConversation(input.actor, conversation);

    const message = await messageRepo.create(tx, {
      conversationId: conversation.id,
      senderId: input.actor.id,
      direction: 'outbound',
      channel: normalizeChannel(input.channel),
      content: input.content
    });

    const findings = riskService.detectMessageRisks(message);
    await riskRepo.createMany(tx, findings);

    await auditRepo.create(tx, {
      actorUserId: input.actor.id,
      action: 'message.created',
      entityType: 'message',
      entityId: message.id,
      conversationId: conversation.id
    });

    return message;
  });
}
```

## Kết luận

Đoạn code hiện tại phù hợp cho prototype rất nhỏ, nhưng chưa đạt yêu cầu production cho Chat CRM có audit/fraud risk. Những lỗi cần sửa trước khi merge là:

- Không lấy `bookerId` từ body.
- Check permission theo owner/team/role.
- Dùng transaction cho message + risk flag + audit log.
- Tách risk detection khỏi controller.
- Thêm audit log immutable.
- Thiết kế webhook ingestion riêng với dedupe và raw event log.
- Validate request body và normalize channel.

