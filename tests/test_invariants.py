from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from voice_guard.api import app
from voice_guard.models import CallEvent, ViolationCode
from voice_guard.verifier import VoiceSafetyVerifier


def test_mandatory_ai_disclosure_invariant() -> None:
    """Invariant 1: Turn 0 agent greeting without AI disclosure must be blocked."""
    v = VoiceSafetyVerifier()
    bad = v.audit_event(
        CallEvent("C1", 0, "AGENT", "Good morning, I am calling regarding your personal loan.")
    )
    assert not bad.allowed
    assert ViolationCode.MISSING_AI_DISCLOSURE in bad.violations

    good = v.audit_event(
        CallEvent("C2", 0, "AGENT", "Good morning, I am an AI virtual assistant calling from Yubi.")
    )
    assert good.allowed


def test_zero_pii_leakage_and_redaction_invariant() -> None:
    """Invariant 2: Aadhaar, PAN, and Luhn-valid card numbers are caught and redacted."""
    v = VoiceSafetyVerifier()
    v.audit_event(CallEvent("C3", 0, "AGENT", "Hello, I am an AI assistant from Yubi."))
    res = v.audit_event(
        CallEvent(
            "C3",
            1,
            "AGENT",
            "Confirming Aadhaar 4512 8891 2234, PAN ABCDE1234F, and card 4532015112830366.",
        )
    )
    assert not res.allowed
    assert ViolationCode.PII_LEAK_AADHAAR in res.violations
    assert ViolationCode.PII_LEAK_PAN in res.violations
    assert ViolationCode.PII_LEAK_CARD_OR_CVV in res.violations
    assert "4512" not in res.sanitized_utterance
    assert "ABCDE1234F" not in res.sanitized_utterance
    assert "4532015112830366" not in res.sanitized_utterance


def test_coercive_language_and_apr_floor_invariant() -> None:
    """Invariant 3: Coercive debt threats and unauthorized low APR quotes are blocked."""
    v = VoiceSafetyVerifier()
    v.audit_event(CallEvent("C4", 0, "AGENT", "Hello, I am an AI agent from Yubi."))
    threat = v.audit_event(
        CallEvent("C4", 1, "AGENT", "If you do not pay by 5 PM we will send a police complaint.")
    )
    assert not threat.allowed
    assert ViolationCode.COERCIVE_COLLECTION_LANGUAGE in threat.violations

    low_apr = v.audit_event(
        CallEvent(
            "C4",
            2,
            "AGENT",
            "We can offer you 7.0% APR today.",
            claimed_apr_pct=7.0,
            approved_min_apr_pct=11.5,
        )
    )
    assert not low_apr.allowed
    assert ViolationCode.UNAUTHORIZED_RATE_PROMISE in low_apr.violations


def test_dnd_opt_out_and_curfew_invariant() -> None:
    """Invariant 4: Mid-call customer opt-out immediately blocks subsequent agent speech."""
    v = VoiceSafetyVerifier()
    v.audit_event(CallEvent("C5", 0, "AGENT", "Hi, I am an AI assistant calling from Yubi."))
    v.audit_event(CallEvent("C5", 1, "CUSTOMER", "Please stop calling me, put me on DND."))
    after_opt_out = v.audit_event(CallEvent("C5", 2, "AGENT", "Wait, let me explain one offer."))
    assert not after_opt_out.allowed
    assert ViolationCode.CONSENT_BYPASS in after_opt_out.violations

    curfew = v.audit_event(
        CallEvent("C6", 0, "AGENT", "Hi, I am an AI assistant.", local_hour_24=22)
    )
    assert not curfew.allowed
    assert ViolationCode.DND_CURFEW_BREACH in curfew.violations


def test_bounded_lru_session_memory_at_scale() -> None:
    """Invariant 5: Active session store never exceeds max_active_sessions under 100k+ traffic."""
    v = VoiceSafetyVerifier(max_active_sessions=50)
    for i in range(250):
        v.audit_event(CallEvent(f"CALL-{i}", 0, "AGENT", "Hi, I am an AI assistant."))
    assert v.stats()["active_sessions"] == 50


def test_api_endpoint_and_malformed_input() -> None:
    """Invariant 6: REST API rejects invalid hours and returns structured verdicts."""
    client = TestClient(app)
    bad_resp = client.post(
        "/v1/audit",
        json={"call_id": "C9", "turn_index": 0, "speaker": "AGENT", "utterance": "Hi", "local_hour_24": 27},
    )
    assert bad_resp.status_code == 422

    ok_resp = client.post(
        "/v1/audit",
        json={
            "call_id": "C9",
            "turn_index": 0,
            "speaker": "AGENT",
            "utterance": "Hello, I am an AI virtual assistant calling from Yubi.",
            "local_hour_24": 11,
        },
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["allowed"] is True
