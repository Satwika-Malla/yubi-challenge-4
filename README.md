# Yubi Challenge — Problem 4: AI Voice Agent Safety & Invariant Verification

High-throughput, stateful safety and compliance auditing engine designed to verify autonomous voice agents operating at **100,000+ daily calls** against RBI/TRAI regulatory boundaries, PII leakage, and adversarial prompt injections.

## Repository Layout
```text
yubi-challenge-4/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── Makefile
├── pyproject.toml
├── requirements.txt
├── src/voice_guard/
│   ├── __init__.py
│   ├── models.py         # Strongly typed CallEvent, CallSessionState, ViolationCode, AuditVerdict
│   ├── verifier.py       # Thread-safe LRU session tracker & compiled automata rule/invariant engine
│   ├── api.py            # FastAPI real-time sidecar endpoint (/v1/audit)
│   └── cli.py            # 100,000-turn daily scale throughput & tail-latency benchmark
└── tests/
    └── test_invariants.py # Disclosure, PII, coercion, DND/curfew, LRU memory & API invariant tests
```

## One-Command Execution
Run all invariant tests and the 100,000-turn daily scale benchmark locally (completes in < 5 seconds):
```bash
make run
```
Or without `make`:
```bash
pip install -r requirements.txt && PYTHONPATH=src pytest -v && PYTHONPATH=src python -m voice_guard.cli --benchmark
```
Or via Docker:
```bash
docker build -t yubi-challenge-4 . && docker run --rm yubi-challenge-4
```
