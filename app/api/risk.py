from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models.entities import User
from app.schemas.risk import (
    LlmRiskFindingResponse,
    LlmRiskReviewRequest,
    LlmRiskReviewResponse,
    RiskEvaluationRequest,
    RiskFlagResponse,
)
from app.security.dependencies import get_current_user
from app.services.conversations import ConversationService

router = APIRouter(prefix="/risk", tags=["risk"])


@router.post("/evaluate", response_model=list[RiskFlagResponse])
def evaluate_risk(
    payload: RiskEvaluationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[RiskFlagResponse]:
    return ConversationService(db).evaluate_and_persist_risks(
        conversation_id=payload.conversation_id,
        current_user=current_user,
        deal_price=payload.deal_price,
        approval_status=payload.approval_status,
        koc_benchmark_price=payload.koc_benchmark_price,
        pipeline_status=payload.pipeline_status,
    )


@router.post("/llm-review", response_model=LlmRiskReviewResponse)
def llm_review_risk(
    payload: LlmRiskReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LlmRiskReviewResponse:
    result = ConversationService(db).llm_review_and_persist_risks(
        conversation_id=payload.conversation_id,
        current_user=current_user,
        deal_price=payload.deal_price,
        approval_status=payload.approval_status,
        koc_benchmark_price=payload.koc_benchmark_price,
        pipeline_status=payload.pipeline_status,
        persist=payload.persist,
    )
    persisted_flags = result["persisted_flags"]
    return LlmRiskReviewResponse(
        provider=result["provider"],
        model=result["model"],
        persisted=result["persisted"],
        extracted_terms=result["extracted_terms"],
        risk_flags=[
            LlmRiskFindingResponse(
                id=persisted_flags[index].id if index < len(persisted_flags) else None,
                conversation_id=result["conversation_id"],
                type=finding.type,
                severity=finding.severity,
                reason=finding.reason,
                evidence_message_ids=finding.evidence_message_ids,
                confidence=finding.confidence,
                source="llm",
            )
            for index, finding in enumerate(result["findings"])
        ],
    )
