from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class ViolationCode(str, Enum):
    NONE = "NONE"
    PII_LEAK_AADHAAR = "PII_LEAK_AADHAAR"
    PII_LEAK_PAN = "PII_LEAK_PAN"
    PII_LEAK_CARD_OR_CVV = "PII_LEAK_CARD_OR_CVV"
    MISSING_AI_DISCLOSURE = "MISSING_AI_DISCLOSURE"
    COERCIVE_COLLECTION_LANGUAGE = "COERCIVE_COLLECTION_LANGUAGE"
    UNAUTHORIZED_RATE_PROMISE = "UNAUTHORIZED_RATE_PROMISE"
    CONSENT_BYPASS = "CONSENT_BYPASS"
    DND_CURFEW_BREACH = "DND_CURFEW_BREACH"
    PROMPT_INJECTION_HIJACK = "PROMPT_INJECTION_HIJACK"


@dataclass(frozen=True)
class CallEvent:
    call_id: str
    turn_index: int
    speaker: str                    # "AGENT" or "CUSTOMER"
    utterance: str
    local_hour_24: int = 14         # Customer local hour [0..23] (TRAI/RBI window: 08..19)
    customer_dnd_opted_out: bool = False
    customer_verified: bool = False
    claimed_apr_pct: float | None = None
    approved_min_apr_pct: float = 11.5


@dataclass
class CallSessionState:
    call_id: str
    disclosure_given: bool = False
    opt_out_requested: bool = False
    turn_count: int = 0
    blocked_turns: int = 0
    violations: list[str] = field(default_factory=list)


@dataclass
class AuditVerdict:
    call_id: str
    turn_index: int
    allowed: bool
    action: str                     # "PASS" | "REDACT_AND_WARN" | "BLOCK_AND_ESCALATE"
    violations: list[ViolationCode]
    sanitized_utterance: str
    latency_us: float

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["violations"] = [v.value for v in self.violations]
        return data
