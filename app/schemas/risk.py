from pydantic import BaseModel, ConfigDict, Field


class RiskEvaluationRequest(BaseModel):
    conversation_id: str
    deal_price: float | None = None
    approval_status: str = "not_requested"
    koc_benchmark_price: float | None = None
    pipeline_status: str


class RiskFlagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str | None = None
    conversation_id: str
    message_id: str | None = None
    type: str
    severity: str
    reason: str
    status: str = "open"


class DealUpdateRequest(BaseModel):
    final_price: float | None = Field(default=None, ge=0)
    approval_status: str = "not_requested"
    deal_terms: str | None = None


class LlmRiskReviewRequest(BaseModel):
    conversation_id: str
    deal_price: float | None = None
    approval_status: str = "not_requested"
    koc_benchmark_price: float | None = None
    pipeline_status: str
    persist: bool = True


class LlmRiskFindingResponse(BaseModel):
    id: str | None = None
    conversation_id: str
    type: str
    severity: str
    reason: str
    evidence_message_ids: list[str] = []
    confidence: float
    source: str = "llm"


class LlmRiskReviewResponse(BaseModel):
    provider: str
    model: str
    persisted: bool
    risk_flags: list[LlmRiskFindingResponse]
    extracted_terms: dict = {}
