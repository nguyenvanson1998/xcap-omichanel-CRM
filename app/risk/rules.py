import re
from dataclasses import dataclass
from decimal import Decimal

from app.models.entities import Message

SENSITIVE_KEYWORDS = [
    "cash",
    "payment",
    "commission",
    "commission riêng",
    "ngoài hệ thống",
    "riêng",
    "bank riêng",
    "bank",
    "fee",
    "bonus",
    "bonus riêng",
    "discount",
    "refund",
]

PRICE_EVIDENCE_RE = re.compile(
    r"(\bprice\b|\bfee\b|\bbudget\b|giá|gia|vnd|vnđ|đồng|dong|triệu|trieu|\d[\d.,]*\s*(k|m|vnd|vnđ|đ)?)",
    re.IGNORECASE,
)
CONFIRMATION_RE = re.compile(
    r"(confirm|confirmed|agree|agreed|ok deal|chốt|chot|đồng ý|dong y|xác nhận|xac nhan)",
    re.IGNORECASE,
)
COMMITMENT_RE = re.compile(
    r"(commit|committed|booked|deal done|chốt deal|chot deal|xác nhận booking|xac nhan booking)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RiskFinding:
    type: str
    severity: str
    reason: str
    message_id: str | None = None


def find_sensitive_keyword(content: str) -> str | None:
    lowered = content.lower()
    for keyword in SENSITIVE_KEYWORDS:
        if keyword in lowered:
            return keyword
    return None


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


def has_price_evidence(messages: list[Message]) -> bool:
    return any(PRICE_EVIDENCE_RE.search(message.content or "") for message in messages)


def has_koc_confirmation(messages: list[Message]) -> bool:
    return any(
        message.direction == "inbound" and CONFIRMATION_RE.search(message.content or "")
        for message in messages
    )


def has_commitment(messages: list[Message]) -> tuple[bool, str | None]:
    for message in messages:
        if COMMITMENT_RE.search(message.content or ""):
            return True, message.id
    return False, None


def evaluate_conversation_risks(
    *,
    conversation_id: str,
    messages: list[Message],
    deal_price: float | Decimal | None,
    approval_status: str,
    koc_benchmark_price: float | Decimal | None,
    pipeline_status: str,
) -> list[RiskFinding]:
    findings: list[RiskFinding] = []

    for message in messages:
        keyword_finding = message_keyword_risk(message)
        if keyword_finding:
            findings.append(keyword_finding)

    if deal_price is not None and not has_price_evidence(messages):
        findings.append(
            RiskFinding(
                type="PRICE_CHANGED_WITHOUT_CHAT_EVIDENCE",
                severity="high",
                reason="Final price exists but no conversation message contains price evidence.",
            )
        )

    if pipeline_status in {"deal_closed", "payment_pending"} and not has_koc_confirmation(messages):
        findings.append(
            RiskFinding(
                type="DEAL_CLOSED_WITHOUT_KOC_CONFIRMATION",
                severity="high",
                reason="Conversation was closed without an inbound KOC confirmation message.",
            )
        )

    if deal_price is not None and koc_benchmark_price:
        price = Decimal(str(deal_price))
        benchmark = Decimal(str(koc_benchmark_price))
        if benchmark > 0 and price > benchmark * Decimal("1.5"):
            findings.append(
                RiskFinding(
                    type="FINAL_PRICE_ABOVE_BENCHMARK",
                    severity="medium",
                    reason="Final price is greater than 150% of KOC benchmark price.",
                )
            )

    committed, message_id = has_commitment(messages)
    if committed and approval_status not in {"approved"}:
        findings.append(
            RiskFinding(
                type="COMMITMENT_BEFORE_APPROVAL",
                severity="high",
                reason="A commitment message exists before manager approval.",
                message_id=message_id,
            )
        )

    return findings

