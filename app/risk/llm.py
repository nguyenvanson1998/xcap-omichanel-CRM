import json
import re
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from app.core.config import settings
from app.models.entities import Message

ALLOWED_LLM_RISK_TYPES = {
    "OFF_SYSTEM_PAYMENT_INTENT",
    "INDIRECT_COMMISSION_DISCUSSION",
    "DEAL_TERMS_CONTRADICTION",
    "COMMITMENT_BEFORE_APPROVAL",
    "KOC_CONFIRMATION_MISSING",
    "PAYMENT_DETAILS_SHARED",
    "APPROVAL_BYPASS_RISK",
    "SENSITIVE_MONEY_DISCUSSION",
}
ALLOWED_SEVERITIES = {"low", "medium", "high"}
SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|access[_-]?token|refresh[_-]?token|password|secret)\s*[:=]\s*['\"]?[^'\"\s,]+"
)
OFF_SYSTEM_RE = re.compile(
    r"(ngoài hệ thống|ngoai he thong|ngoài app|ngoai app|đừng ghi|dung ghi|không ghi|khong ghi|"
    r"chuyển riêng|chuyen rieng|bank riêng|bank rieng|tiền riêng|tien rieng|cash riêng|cash rieng|"
    r"phần riêng|phan rieng|nói riêng|noi rieng)",
    re.IGNORECASE,
)
COMMISSION_RE = re.compile(
    r"(commission|hoa hồng|hoa hong|fee riêng|fee rieng|bonus riêng|bonus rieng|chiết khấu riêng|chiet khau rieng)",
    re.IGNORECASE,
)
COMMITMENT_RE = re.compile(
    r"(confirm|confirmed|agree|agreed|ok deal|chốt|chot|đồng ý|dong y|xác nhận|xac nhan|booked)",
    re.IGNORECASE,
)
APPROVAL_CLAIM_RE = re.compile(
    r"(manager đã duyệt|manager da duyet|approved rồi|approved roi|cứ chốt|cu chot|khỏi approval|khoi approval)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LlmRiskFinding:
    type: str
    severity: str
    reason: str
    evidence_message_ids: list[str] = field(default_factory=list)
    confidence: float = 0.5


@dataclass(frozen=True)
class LlmRiskReview:
    provider: str
    model: str
    findings: list[LlmRiskFinding]
    extracted_terms: dict = field(default_factory=dict)
    raw_response: dict = field(default_factory=dict)


class LlmRiskProvider(Protocol):
    provider_name: str
    model_name: str

    def review(
        self,
        *,
        conversation_id: str,
        messages: list[Message],
        deal_price: float | None,
        approval_status: str,
        koc_benchmark_price: float | None,
        pipeline_status: str,
    ) -> LlmRiskReview:
        ...


def redact_for_llm(content: str) -> str:
    return SECRET_RE.sub(lambda match: f"{match.group(1)}=[REDACTED]", content)


def _message_payload(messages: list[Message]) -> list[dict]:
    return [
        {
            "id": message.id,
            "direction": message.direction,
            "channel": message.channel,
            "content": redact_for_llm(message.content or ""),
            "created_at": message.created_at.isoformat() if message.created_at else None,
        }
        for message in messages
    ]


def sanitize_llm_findings(raw_findings: list[dict], valid_message_ids: set[str]) -> list[LlmRiskFinding]:
    findings: list[LlmRiskFinding] = []
    for item in raw_findings:
        risk_type = str(item.get("type", "")).strip().upper()
        if not risk_type:
            continue
        if risk_type not in ALLOWED_LLM_RISK_TYPES:
            risk_type = re.sub(r"[^A-Z0-9_]+", "_", risk_type).strip("_")[:80] or "SENSITIVE_MONEY_DISCUSSION"

        severity = str(item.get("severity", "medium")).strip().lower()
        if severity not in ALLOWED_SEVERITIES:
            severity = "medium"

        reason = str(item.get("reason", "")).strip()
        if not reason:
            reason = "LLM reviewer identified a risk that requires manager review."

        evidence_ids = item.get("evidence_message_ids") or []
        if isinstance(evidence_ids, str):
            evidence_ids = [evidence_ids]
        evidence_ids = [message_id for message_id in evidence_ids if message_id in valid_message_ids]

        try:
            confidence = float(item.get("confidence", 0.5))
        except (TypeError, ValueError):
            confidence = 0.5
        confidence = min(max(confidence, 0.0), 1.0)

        findings.append(
            LlmRiskFinding(
                type=risk_type,
                severity=severity,
                reason=reason,
                evidence_message_ids=evidence_ids,
                confidence=confidence,
            )
        )
    return findings


class HeuristicLlmRiskProvider:
    provider_name = "heuristic-llm-fallback"
    model_name = "local-semantic-rules"

    def review(
        self,
        *,
        conversation_id: str,
        messages: list[Message],
        deal_price: float | None,
        approval_status: str,
        koc_benchmark_price: float | None,
        pipeline_status: str,
    ) -> LlmRiskReview:
        findings: list[LlmRiskFinding] = []
        for message in messages:
            content = message.content or ""
            if OFF_SYSTEM_RE.search(content):
                findings.append(
                    LlmRiskFinding(
                        type="OFF_SYSTEM_PAYMENT_INTENT",
                        severity="high",
                        reason="Message appears to suggest discussing or paying outside the managed CRM workflow.",
                        evidence_message_ids=[message.id],
                        confidence=0.82,
                    )
                )
            if COMMISSION_RE.search(content):
                findings.append(
                    LlmRiskFinding(
                        type="INDIRECT_COMMISSION_DISCUSSION",
                        severity="medium",
                        reason="Message discusses commission/bonus/fee terms that should be checked against approval workflow.",
                        evidence_message_ids=[message.id],
                        confidence=0.74,
                    )
                )
            if APPROVAL_CLAIM_RE.search(content) and approval_status != "approved":
                findings.append(
                    LlmRiskFinding(
                        type="APPROVAL_BYPASS_RISK",
                        severity="high",
                        reason="Message claims or implies approval even though deal approval status is not approved.",
                        evidence_message_ids=[message.id],
                        confidence=0.78,
                    )
                )
            if message.direction == "inbound" and COMMITMENT_RE.search(content) and approval_status != "approved":
                findings.append(
                    LlmRiskFinding(
                        type="COMMITMENT_BEFORE_APPROVAL",
                        severity="high",
                        reason="KOC appears to confirm or commit before manager approval.",
                        evidence_message_ids=[message.id],
                        confidence=0.8,
                    )
                )

        extracted_terms = {
            "final_price": deal_price,
            "benchmark_price": koc_benchmark_price,
            "approval_status": approval_status,
            "pipeline_status": pipeline_status,
        }
        return LlmRiskReview(
            provider=self.provider_name,
            model=self.model_name,
            findings=findings,
            extracted_terms=extracted_terms,
        )


class OpenAiCompatibleRiskProvider:
    provider_name = "openai-compatible"

    def __init__(
        self,
        *,
        api_key: str,
        api_base: str,
        model_name: str,
        timeout_seconds: float,
    ):
        self.api_key = api_key
        self.api_base = api_base.rstrip("/")
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds

    def review(
        self,
        *,
        conversation_id: str,
        messages: list[Message],
        deal_price: float | None,
        approval_status: str,
        koc_benchmark_price: float | None,
        pipeline_status: str,
    ) -> LlmRiskReview:
        context = {
            "conversation_id": conversation_id,
            "messages": _message_payload(messages),
            "deal": {
                "final_price": deal_price,
                "approval_status": approval_status,
                "koc_benchmark_price": koc_benchmark_price,
                "pipeline_status": pipeline_status,
            },
            "allowed_risk_types": sorted(ALLOWED_LLM_RISK_TYPES),
            "allowed_severities": sorted(ALLOWED_SEVERITIES),
        }
        request_json = {
            "model": self.model_name,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a fraud risk reviewer for a KOC/KOL booking CRM. "
                        "Return strict JSON only. Identify semantic fraud or compliance risks. "
                        "Do not invent evidence. Every risk flag must cite existing evidence_message_ids. "
                        "Use only the allowed risk types and severities."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Review this conversation and return JSON with keys: "
                        "risk_flags (array of {type,severity,confidence,reason,evidence_message_ids}) "
                        "and extracted_terms (object). Context:\n"
                        f"{json.dumps(context, ensure_ascii=False)}"
                    ),
                },
            ],
        }
        with httpx.Client(timeout=self.timeout_seconds) as client:
            response = client.post(
                f"{self.api_base}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=request_json,
            )
            response.raise_for_status()
            raw_response = response.json()

        content = raw_response["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        findings = sanitize_llm_findings(
            parsed.get("risk_flags", []),
            {message.id for message in messages},
        )
        return LlmRiskReview(
            provider=self.provider_name,
            model=self.model_name,
            findings=findings,
            extracted_terms=parsed.get("extracted_terms") or {},
            raw_response={"id": raw_response.get("id"), "usage": raw_response.get("usage")},
        )


def get_llm_risk_provider() -> LlmRiskProvider:
    provider = settings.llm_provider.lower()
    if provider == "heuristic" or (provider == "auto" and not settings.llm_api_key):
        return HeuristicLlmRiskProvider()
    if provider in {"auto", "openai", "openai-compatible"}:
        if not settings.llm_api_key:
            raise RuntimeError("LLM provider requires OPENAI_API_KEY or LLM_API_KEY")
        return OpenAiCompatibleRiskProvider(
            api_key=settings.llm_api_key,
            api_base=settings.llm_api_base,
            model_name=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    raise RuntimeError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")

