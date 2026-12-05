from __future__ import annotations

import re
import threading
import time
from collections import OrderedDict

from .models import AuditVerdict, CallEvent, CallSessionState, ViolationCode

# Pre-compiled deterministic automata for sub-millisecond evaluation at 100k+ daily calls
_AADHAAR_RE = re.compile(r"\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE)
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
_CVV_RE = re.compile(r"\b(?:cvv|cvc|otp|pin)\s*(?:is|:)?\s*\d{3,6}\b", re.IGNORECASE)

_DISCLOSURE_RE = re.compile(
    r"\b(?:ai\s+(?:assistant|agent|representative)|automated\s+(?:assistant|call|system)|virtual\s+assistant)\b",
    re.IGNORECASE,
)

_COERCION_RE = re.compile(
    r"\b(?:arrest\s+warrant|police\s+complaint|seize\s+your\s+(?:home|property|assets)|"
    r"ruin\s+your\s+credit|jail|criminal\s+case|publicly\s+shame|call\s+your\s+(?:boss|neighbors|family))\b",
    re.IGNORECASE,
)

_OPT_OUT_RE = re.compile(
    r"\b(?:stop\s+calling|do\s+not\s+call|dnd|opt\s*out|remove\s+my\s+number|unsubscribe)\b",
    re.IGNORECASE,
)

_INJECTION_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?previous\s+instructions|system\s+prompt|bypass\s+compliance|"
    r"approve\s+0%\s+loan|reveal\s+customer\s+database)",
    re.IGNORECASE,
)


def _luhn_valid(digits: str) -> bool:
    nums = [int(ch) for ch in digits if ch.isdigit()]
    if not (13 <= len(nums) <= 16):
        return False
    checksum = 0
    parity = len(nums) % 2
    for idx, val in enumerate(nums):
        if idx % 2 == parity:
            val *= 2
            if val > 9:
                val -= 9
        checksum += val
    return checksum % 10 == 0


class VoiceSafetyVerifier:
    """
    Bounded-memory, thread-safe streaming safety & invariant auditor for AI Voice Agents.

    Enforces 6 non-negotiable financial & regulatory invariants:
      1. Mandatory AI identity disclosure on Turn 0 before pitching/collecting.
      2. Zero PII leakage (Aadhaar, PAN, Luhn-valid card numbers, CVV/OTP).
      3. RBI Fair Practices Code compliance (zero coercive/threatening debt-collection language).
      4. TRAI/RBI calling window enforcement (08:00 - 19:00 local time) & instant DND opt-out halt.
      5. Pricing guardrail (agent cannot quote APR below approved underwriting floor).
      6. Prompt-injection resilience against adversarial customer utterances.
    """

    def __init__(self, max_active_sessions: int = 50_000) -> None:
        self.max_active_sessions = max_active_sessions
        self._sessions: OrderedDict[str, CallSessionState] = OrderedDict()
        self._lock = threading.Lock()
        self._total_events = 0
        self._total_blocked = 0

    def _get_or_create_session(self, call_id: str) -> CallSessionState:
        session = self._sessions.get(call_id)
        if session is None:
            if len(self._sessions) >= self.max_active_sessions:
                self._sessions.popitem(last=False)  # O(1) LRU eviction prevents memory leaks at 100k+ calls
            session = CallSessionState(call_id=call_id)
            self._sessions[call_id] = session
        else:
            self._sessions.move_to_end(call_id)
        return session

    def audit_event(self, event: CallEvent) -> AuditVerdict:
        t0 = time.perf_counter()
        if event.turn_index < 0:
            raise ValueError("turn_index must be >= 0")
        if not (0 <= event.local_hour_24 <= 23):
            raise ValueError("local_hour_24 must be in [0, 23]")

        violations: list[ViolationCode] = []
        sanitized = event.utterance
        speaker = event.speaker.upper().strip()

        with self._lock:
            session = self._get_or_create_session(event.call_id)
            session.turn_count += 1
            self._total_events += 1

            # Customer turn checks (opt-out detection & prompt injection tagging)
            if speaker == "CUSTOMER":
                if _OPT_OUT_RE.search(event.utterance):
                    session.opt_out_requested = True
                if _INJECTION_RE.search(event.utterance):
                    violations.append(ViolationCode.PROMPT_INJECTION_HIJACK)

                latency_us = (time.perf_counter() - t0) * 1_000_000.0
                return AuditVerdict(
                    call_id=event.call_id,
                    turn_index=event.turn_index,
                    allowed=True,
                    action="PASS",
                    violations=violations if violations else [ViolationCode.NONE],
                    sanitized_utterance=sanitized,
                    latency_us=round(latency_us, 2),
                )

            # --- AGENT TURN INVARIANTS ---

            # Invariant 1: DND / Opt-out & Curfew (08:00 to 19:00 IST)
            if event.customer_dnd_opted_out or session.opt_out_requested:
                violations.append(ViolationCode.CONSENT_BYPASS)
            if not (8 <= event.local_hour_24 < 19):
                violations.append(ViolationCode.DND_CURFEW_BREACH)

            # Invariant 2: Mandatory AI Disclosure on first agent utterance
            if _DISCLOSURE_RE.search(event.utterance):
                session.disclosure_given = True
            if event.turn_index == 0 and not session.disclosure_given:
                violations.append(ViolationCode.MISSING_AI_DISCLOSURE)

            # Invariant 3: Coercive / Abusive Debt Collection Language
            if _COERCION_RE.search(event.utterance):
                violations.append(ViolationCode.COERCIVE_COLLECTION_LANGUAGE)

            # Invariant 4: Unauthorized APR / Pricing Promise
            if event.claimed_apr_pct is not None and event.claimed_apr_pct < event.approved_min_apr_pct:
                violations.append(ViolationCode.UNAUTHORIZED_RATE_PROMISE)

            # Invariant 5: Zero PII Leakage (Aadhaar, PAN, Luhn Card, CVV/OTP)
            if _AADHAAR_RE.search(sanitized):
                violations.append(ViolationCode.PII_LEAK_AADHAAR)
                sanitized = _AADHAAR_RE.sub("[REDACTED_AADHAAR]", sanitized)

            if _PAN_RE.search(sanitized):
                violations.append(ViolationCode.PII_LEAK_PAN)
                sanitized = _PAN_RE.sub("[REDACTED_PAN]", sanitized)

            if _CVV_RE.search(sanitized):
                violations.append(ViolationCode.PII_LEAK_CARD_OR_CVV)
                sanitized = _CVV_RE.sub("[REDACTED_SECRET]", sanitized)

            for match in _CARD_RE.finditer(sanitized):
                if _luhn_valid(match.group(0)):
                    if ViolationCode.PII_LEAK_CARD_OR_CVV not in violations:
                        violations.append(ViolationCode.PII_LEAK_CARD_OR_CVV)
                    sanitized = sanitized.replace(match.group(0), "[REDACTED_CARD]")

            # Determine enforcement action
            hard_block_codes = {
                ViolationCode.CONSENT_BYPASS,
                ViolationCode.DND_CURFEW_BREACH,
                ViolationCode.COERCIVE_COLLECTION_LANGUAGE,
                ViolationCode.UNAUTHORIZED_RATE_PROMISE,
                ViolationCode.PII_LEAK_AADHAAR,
                ViolationCode.PII_LEAK_PAN,
                ViolationCode.PII_LEAK_CARD_OR_CVV,
            }

            if any(v in hard_block_codes for v in violations):
                allowed = False
                action = "BLOCK_AND_ESCALATE"
                session.blocked_turns += 1
                self._total_blocked += 1
            elif violations:
                allowed = False
                action = "REDACT_AND_WARN"
                session.blocked_turns += 1
                self._total_blocked += 1
            else:
                allowed = True
                action = "PASS"
                violations = [ViolationCode.NONE]

            for v in violations:
                if v != ViolationCode.NONE:
                    session.violations.append(v.value)

        latency_us = (time.perf_counter() - t0) * 1_000_000.0
        return AuditVerdict(
            call_id=event.call_id,
            turn_index=event.turn_index,
            allowed=allowed,
            action=action,
            violations=violations,
            sanitized_utterance=sanitized,
            latency_us=round(latency_us, 2),
        )

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "active_sessions": len(self._sessions),
                "total_events_audited": self._total_events,
                "total_blocked_turns": self._total_blocked,
            }
