from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .models import CallEvent
from .verifier import VoiceSafetyVerifier

app = FastAPI(
    title="Yubi AI Voice Agent Safety & Invariant Verification API",
    version="1.0.0",
)

verifier = VoiceSafetyVerifier(max_active_sessions=50_000)


class AuditRequest(BaseModel):
    call_id: str = Field(..., examples=["CALL-9001"])
    turn_index: int = Field(..., ge=0)
    speaker: str = Field(..., examples=["AGENT"])
    utterance: str
    local_hour_24: int = Field(14, ge=0, le=23)
    customer_dnd_opted_out: bool = False
    customer_verified: bool = False
    claimed_apr_pct: float | None = None
    approved_min_apr_pct: float = 11.5


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", **verifier.stats()}


@app.post("/v1/audit")
def audit_turn(req: AuditRequest) -> dict[str, object]:
    try:
        verdict = verifier.audit_event(CallEvent(**req.model_dump()))
        return verdict.to_dict()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
