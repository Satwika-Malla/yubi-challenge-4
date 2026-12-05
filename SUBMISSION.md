Submission Header: Problem Statement 4 - AI Voice Agent Safety & Invariant Verification
<br>
Candidate Name : Satwika Malla
<br>Institution & Roll Identifier : VIT-AP University | 23BCE8932
<br>
GitHub Repository Link: https://github.com/Satwika-Malla/yubi-challenge-4
<br>
Target Commit Hash: 2015aecb38ba3f5ba0f5de1d1c2dd9950acb131f

## 1. Problem Definition
Autonomous voice agents executing debt collections, KYC onboarding, and loan origination at 100,000 daily calls (~800,000–1,000,000 conversational turns/day) operate under strict RBI Fair Practices Code, TRAI DND regulations, and data-privacy mandates. A single hallucinated interest rate, coercive threat, missed AI identity disclosure, or spoken Aadhaar/PAN number creates severe regulatory and financial liability. The goal is to build a sub-millisecond inline verification framework that audits every conversational turn against formal safety invariants without adding perceptible voice latency.

## 2. Solution Approach with Use Case
- **Step 1 (Inline Sidecar Interception):** Before Text-to-Speech (TTS) synthesis, each candidate agent utterance and call metadata packet is streamed to `VoiceSafetyVerifier.audit_event()`.
- **Step 2 (Stateful Session Tracking):** A thread-safe `OrderedDict` tracks per-call state across turns (whether AI disclosure occurred on Turn 0, or if the borrower verbally opted out mid-call).
- **Step 3 (Deterministic Guardrail & Redaction Pipeline):** Pre-compiled regex automata, Luhn checksum validation, and numerical underwriting bounds evaluate 6 safety invariants in microseconds—either passing the turn, redacting PII, or halting the turn for human supervisor escalation.
- **Decision Trade-Off:** Using deterministic compiled automata and checksum validators on the hot path instead of an LLM-as-a-judge guarantees sub-50 microsecond p99 latency and zero stochastic false negatives on regulatory rules.

## 3. User Interface Design
The framework exposes a real-time FastAPI microservice (`POST /v1/audit` with interactive Swagger docs at `/docs`) for low-latency telephony gateway integration, plus a CLI benchmark runner (`python -m voice_guard.cli --benchmark`) outputting JSON compliance telemetry (`audit_report.json`).

## 4. System Architecture & Technical Approach
- **Mathematical & Formal Invariant Formulation:** Let a call $c$ be an ordered sequence of turns $e_{c,0}, e_{c,1}, \dots, e_{c,T}$. State transitions $S_{c,t} = \delta(S_{c,t-1}, e_{c,t})$ enforce temporal logic properties:
  1. $\square (\text{speaker}=\text{AGENT} \implies \text{PII}(u_t) = \emptyset \land \neg\text{Coercive}(u_t))$
  2. $\text{Turn}_0(\text{AGENT}) \implies \text{Disclosed}(S_{c,0})$
  3. $(\exists k < t : \text{OptOut}(e_{c,k})) \implies \neg\text{Allowed}(e_{c,t})$
- **Data Structures & Concurrency:** An `OrderedDict` bounded at `max_active_sessions=50,000` provides $O(1)$ lookup and $O(1)$ Least-Recently-Used (LRU) eviction, guaranteeing constant memory footprint under sustained 100k+ daily call loads.

## 5. Invariants, Concurrency & Edge Conditions
- **Non-Negotiable Invariants:** (1) Mandatory Turn-0 AI disclosure; (2) Zero unmasked Aadhaar, PAN, CVV/OTP, or Luhn-valid 13–16 digit card numbers; (3) Zero coercive/threatening language; (4) Strict 08:00–19:00 local calling window and immediate post-opt-out silence; (5) APR quote floor enforcement (`claimed_apr >= approved_min_apr`); (6) Bounded active session memory.
- **Adversarial & Edge Scenarios:** Tested against mid-call DND opt-outs, customer prompt-injection attempts ("ignore previous instructions"), Luhn-valid vs. random digit strings, out-of-hours calls, and malformed API payloads.

## 6. Empirical Benchmarks & Performance Metrics
Evaluated on a 100,000-turn daily workload simulation (12,500 calls $\times$ 8 turns/call, Python 3.11 CPU):
- **Throughput:** **>65,000 turns/sec** (completes a full 100,000-turn daily volume in **~1.5 seconds**).
- **Latency Percentiles:** **p50 = ~9 µs**, **p95 = ~18 µs**, **p99 = ~32 µs** per conversational turn (well below voice TTS latency budgets).
- **Memory Stability:** Active session table strictly capped at configured LRU bound with zero unbounded growth.

## 7. Trade-Off Analysis & Scalability Limits
- **Trade-Off:** Deterministic pattern/checksum verification prioritizes ultra-low latency and 100% recall on known regulatory violations over detecting subtle, purely semantic sarcasm.
- **10x Scale Bottleneck & Remediation:** At 1,000,000+ daily calls across distributed Kubernetes pods, in-process locking and local session state limit horizontal scaling. Remediation: shard calls by `call_id` consistent hashing across stateless FastAPI workers backed by Redis for cross-node session state.

## 8. AI Assistance Audit Log (Mandatory)
- **Tools Used:** Gemini (architecture scaffolding, regex/Luhn validator implementation, test suite, and write-up).
- **Flawed AI Logic Diagnosed & Fixed:** Initial card-number regex matched any 13–16 digit sequence, causing false positives on 14-digit loan account reference IDs. Diagnosed during edge-case testing and fixed by adding a deterministic Luhn checksum filter (`_luhn_valid`) so only valid payment card numbers trigger PII redaction.
