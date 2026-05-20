# Part C - Code Review Note

Reviewed snippet:

```js
app.post('/api/messages', async (req, res) => {
  const { conversationId, bookerId, content, channel } = req.body;
  const conversation = await db.conversations.findFirst({ where: { id: conversationId } });
  // ...
});
```

## Findings

1. Do not trust `bookerId` from request body.
   The caller can impersonate another Booker by sending a different `bookerId`. The API must derive the actor from authenticated context, for example JWT/session middleware.

2. Missing conversation permission check.
   The code loads a conversation by ID only, then writes into it. A Booker could add messages to another Booker's conversation if they know or guess the ID.

3. Missing team/role-aware authorization.
   Booker, Senior Booker, Manager, Finance, and Admin need different read/write permissions. The write path should validate owner/team access before inserting a message.

4. Message creation and risk flag creation are not transactional.
   If message insert succeeds and risk flag insert fails, the system keeps an unaudited risky message. Message, risk flags, and audit log should commit or roll back together.

5. Keyword detection is too shallow.
   `content.includes('commission')` is case-sensitive, English-only, and misses Vietnamese sensitive phrases such as `commission riêng`, `ngoài hệ thống`, `bank riêng`, `bonus riêng`. Detection should normalize text and use a rule engine that returns severity and evidence.

6. Missing immutable audit log.
   Every message send/receive, status change, price update, owner change, approval decision, and export should create an append-only audit entry.

7. Missing validation and normalization.
   The route does not validate required fields, content length, allowed channel enum, direction, or whether channel matches the conversation.

8. Missing webhook-specific dedupe and raw event log.
   External messages need `external_message_id`, channel, signature verification, dedupe constraint, and raw payload storage in an immutable webhook event table.

9. Missing attachment/media model.
   Chat CRM needs files, screenshots, images, and voice notes. Message content alone is not enough for approval evidence.

10. Sensitive data handling is not addressed.
    Production systems should encrypt or redact tokens, sessions, and classified message content. At minimum, avoid logging raw secrets and define retention/export controls.

11. Error handling is too generic.
    The route has no clear handling for validation errors, DB constraint failures, transaction rollback, or permission denial.

## Refactor Direction

- Controller: parse request and return response only.
- Service: enforce auth, permission, transaction, risk detection, and audit.
- Repository: centralize DB queries and dedupe lookups.
- Risk engine: normalize keywords and return typed findings.
- Webhook ingestion: verify signature, save raw event, dedupe by `channel + external_message_id`, map sender to KOC, then create inbound message.

