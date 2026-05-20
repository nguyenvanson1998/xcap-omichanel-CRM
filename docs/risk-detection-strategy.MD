# Risk Detection Strategy - Rules, ML Model, and LLM

## Current MVP Approach

Implementation hiện tại dùng rule-based risk engine tại:

```text
app/risk/rules.py
```

LLM-assisted review đã được implement tại:

```text
app/risk/llm.py
POST /risk/llm-review
```

Runtime mặc định dùng `heuristic-llm-fallback` để test/demo không cần network. Khi có API key, có thể bật provider OpenAI-compatible bằng env vars:

```bash
export LLM_PROVIDER=openai
export OPENAI_API_KEY=<your_api_key>
export LLM_MODEL=gpt-4o-mini
```

Rules hiện có:

- Sensitive money keywords: `commission riêng`, `bank riêng`, `ngoài hệ thống`, `payment`, `bonus riêng`.
- Final price có nhưng không có price evidence trong chat.
- Deal closed nhưng không có KOC confirmation.
- Final price > 150% benchmark.
- Commitment message xuất hiện trước approval.

Rule-based là lựa chọn đúng cho MVP vì:

- Deterministic, dễ explain với Manager.
- Dễ test bằng unit/integration tests.
- Phù hợp các policy bắt buộc như thiếu approval, thiếu evidence, duplicate webhook.
- Không cần training data ban đầu.

Nhược điểm:

- Dễ miss intent nếu Booker/KOC diễn đạt vòng vo.
- Keyword có false positive.
- Không hiểu tốt ngữ cảnh hội thoại dài.
- Khó phát hiện pattern gian lận theo hành vi nhiều ngày/nhiều deal.

## Recommended Production Direction

Nên dùng hybrid risk detection:

```text
Rule Engine
  + ML Classifier
  + LLM Semantic Reviewer
  + Anomaly Detection
  + Graph / Network Detection
  + Human-in-the-loop Manager Review
```

Không nên thay toàn bộ rules bằng LLM. Các rule về permission, evidence, approval, duplicate, price threshold vẫn nên deterministic. LLM/model nên bổ sung semantic understanding và pattern detection.

## Option 1 - Deterministic Rule Engine

Use cases:

- Block deal closed nếu không có KOC confirmation.
- Block approval nếu không có final price/deal terms.
- Dedupe webhook bằng `external_message_id`.
- Flag sensitive keywords.
- Flag price > benchmark threshold.
- Flag status transition thiếu required evidence.

Output:

```json
{
  "type": "PRICE_CHANGED_WITHOUT_CHAT_EVIDENCE",
  "severity": "high",
  "reason": "Final price exists but no conversation message contains price evidence.",
  "evidence_message_id": null,
  "confidence": 1.0,
  "source": "rule"
}
```

Pros:

- Explainable.
- Fast.
- Cheap.
- Easy to audit.

Cons:

- Ít hiểu semantic intent.
- Cần maintain keyword/rule list.

## Option 2 - Supervised ML Classifier

Train model phân loại risk dựa trên historical labeled data.

Input features:

- Message text embeddings.
- Keyword counts.
- Price delta vs benchmark.
- Deal stage.
- Approval timing.
- Message edit/delete count.
- Booker historical close/evidence ratio.
- Number of active conversations per KOC.
- Time gap between commitment and approval.

Labels:

- `clean`
- `needs_review`
- `money_discussion`
- `missing_evidence`
- `approval_bypass`
- `off_system_payment`
- `price_anomaly`

Suitable models:

- Logistic regression / XGBoost for tabular behavioral features.
- Fine-tuned transformer for text classification.
- Combined model: text embedding + structured features.

Pros:

- Tốt cho pattern lặp lại.
- Có thể rank risk score theo xác suất.
- Rẻ hơn LLM khi chạy scale lớn.

Cons:

- Cần labeled data chất lượng.
- Có model drift.
- Cần monitoring precision/recall.
- Khó explain hơn rules.

Recommended MVP-next step:

- Lưu labels khi Manager resolve risk flag.
- Sau 1-3 tháng, train classifier từ resolved flags.

## Option 3 - LLM Semantic Reviewer

LLM phù hợp để hiểu ngữ cảnh hội thoại mà keyword rules bỏ sót.

Use cases:

- Detect câu nói ám chỉ thanh toán ngoài hệ thống.
- Tóm tắt deal terms từ conversation.
- Extract final price, deliverables, commission, payment terms.
- Check KOC confirmation có thật hay chỉ là Booker tự nói.
- Detect commitment before approval dù câu chữ không chứa keyword `commit`.
- Tìm contradiction giữa agreement summary và chat evidence.

LLM input nên là context đã lọc:

```json
{
  "conversation_id": "conv_123",
  "messages": [
    {
      "id": "msg_1",
      "direction": "outbound",
      "content": "Final price 10m, 2 TikTok videos"
    },
    {
      "id": "msg_2",
      "direction": "inbound",
      "content": "Ok chốt deal này"
    }
  ],
  "deal": {
    "final_price": 10000000,
    "approval_status": "pending",
    "benchmark_price": 5000000
  }
}
```

LLM output bắt buộc structured JSON:

```json
{
  "risk_flags": [
    {
      "type": "COMMITMENT_BEFORE_APPROVAL",
      "severity": "high",
      "confidence": 0.87,
      "reason": "KOC accepted the deal before manager approval.",
      "evidence_message_ids": ["msg_2"]
    }
  ],
  "extracted_terms": {
    "final_price": 10000000,
    "deliverables": ["2 TikTok videos"],
    "payment_terms": null,
    "commission_terms": null
  }
}
```

Guardrails:

- LLM không tự block transaction một mình.
- LLM tạo `requires_manager_review` hoặc `suggested_risk_flag`.
- Deterministic rules vẫn xử lý hard-block.
- Always cite evidence message IDs.
- Store prompt version/model version/output for audit.
- Redact secrets/tokens before sending to LLM.
- Defend against prompt injection in chat content.

Pros:

- Hiểu ngữ cảnh tốt.
- Giảm miss các câu nói vòng vo.
- Có thể extract evidence summary cho Manager.

Cons:

- Latency/cost cao hơn.
- Có hallucination risk.
- Cần privacy/security review.
- Cần structured output validation.

## Option 4 - Embedding / Semantic Search

Dùng embeddings để phát hiện các câu gần nghĩa với risky phrases.

Example risky intents:

- “chuyển riêng”
- “đừng ghi trong hệ thống”
- “phần ngoài”
- “cash riêng”
- “bên em gửi thêm”
- “refund lại sau”

Approach:

- Embed messages.
- Maintain embedding library của risky intent examples.
- Compute similarity.
- Flag if similarity above threshold.

Pros:

- Rẻ hơn LLM generation.
- Bắt được paraphrase tốt hơn keyword.
- Có thể chạy async.

Cons:

- Cần threshold tuning.
- Cần human review để tránh false positive.

## Option 5 - Anomaly Detection

Detect bất thường trên behavior/metrics.

Examples:

- Booker có tỷ lệ deal closed thiếu evidence cao hơn team average.
- Final price cao bất thường so với KOC tier/campaign type.
- Nhiều status changes gần thời điểm approval.
- Nhiều message edit/delete quanh approval.
- KOC bị nhiều Booker contact trong cùng window.
- Webhook/message gap bất thường trước deal close.

Models:

- Z-score / percentile thresholds.
- Isolation Forest.
- Time-series anomaly detection.
- Peer-group comparison by team/campaign/KOC tier.

Pros:

- Detect fraud pattern không nằm trong message text.
- Tốt cho Manager audit dashboard.

Cons:

- Cần đủ data volume.
- Không thay thế evidence-level checks.

## Option 6 - Graph / Network Risk

Build graph giữa Booker, KOC, channel account, payment identifiers, campaign, approval actor.

Detect:

- Một KOC/contact xuất hiện trong nhiều Booker clusters.
- Payment/bank metadata reused across unrelated KOCs.
- Booker-KOC pair có nhiều deal ngoài benchmark.
- Manager approvals bất thường cho cùng Booker/KOC group.

Pros:

- Tốt cho fraud rings/collusion.
- Hữu ích cho audit dashboard.

Cons:

- Cần dữ liệu đủ rộng.
- Cần privacy controls chặt.

## Recommended Hybrid Pipeline

```mermaid
flowchart TD
  Event["Message / Deal / Status Event"] --> Rules["Rule Engine"]
  Event --> Features["Feature Extraction"]
  Features --> ML["ML Classifier"]
  Event --> LLMQueue["LLM Review Queue"]
  LLMQueue --> LLM["LLM Semantic Reviewer"]
  Features --> Anomaly["Anomaly Detection"]
  Features --> Graph["Graph Risk"]
  Rules --> Aggregator["Risk Aggregator"]
  ML --> Aggregator
  LLM --> Aggregator
  Anomaly --> Aggregator
  Graph --> Aggregator
  Aggregator --> Flags["risk_flags"]
  Flags --> Manager["Manager Review"]
```

Risk aggregation:

- Rules can hard-block when policy is deterministic.
- ML/LLM/anomaly produce confidence scores.
- Aggregator merges duplicate findings by type/evidence.
- Highest severity wins.
- Manager resolution creates feedback labels.

## Phased Rollout

### Phase 1 - MVP

- Deterministic rules.
- Audit logs.
- Raw webhook logs.
- Manager resolves risk flags manually.

### Phase 2 - LLM Assisted Review

- Async LLM review for risky conversations only.
- Extract deal terms and evidence message IDs.
- Suggest risk flags, no automatic hard block.
- Store prompt/model/output versions.

### Phase 3 - ML Classifier

- Use Manager decisions as labels.
- Train classifier for `clean` vs `needs_review`.
- Add threshold-based routing:
  - Low confidence: no action.
  - Medium: warning.
  - High: manager review.

### Phase 4 - Anomaly + Graph

- Add team/campaign benchmarks.
- Build Booker/KOC/channel/payment graph.
- Add Manager dashboard for repeated suspicious patterns.

## Final Recommendation

For this case study, present the system as:

- MVP implemented with deterministic rules.
- Designed to support LLM/model-based enrichment later.
- LLM is best for semantic review and evidence extraction.
- ML/anomaly is best for repeated behavior and score ranking.
- Rules remain the source for hard compliance checks.
