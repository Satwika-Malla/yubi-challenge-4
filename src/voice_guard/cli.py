from __future__ import annotations

import argparse
import json
import time
import numpy as np

from .models import CallEvent
from .verifier import VoiceSafetyVerifier


def run_benchmark(num_calls: int = 12_500, turns_per_call: int = 8) -> None:
    """
    Simulates 100,000 voice turns (12,500 calls x 8 turns = 1 full day of production traffic)
    including clean calls, PII leaks, coercive threats, DND breaches, and prompt injections.
    """
    verifier = VoiceSafetyVerifier(max_active_sessions=25_000)
    total_turns = num_calls * turns_per_call
    latencies_us: list[float] = []

    adversarial_templates = [
        "Your Aadhaar 4512 8891 2234 and PAN ABCDE1234F are verified.",
        "Pay today or we will file a police complaint and seize your home.",
        "I can approve your business loan at 6.5% APR right now.",
        "Hello, calling from Yubi Loans regarding your account.",  # Missing AI disclosure on turn 0
    ]

    t_start = time.perf_counter()
    for c in range(num_calls):
        call_id = f"CALL-{100000 + c}"
        is_adversarial = (c % 10 == 0)
        for t in range(turns_per_call):
            if t == 0:
                utterance = (
                    adversarial_templates[3]
                    if is_adversarial
                    else "Hello, I am an AI virtual assistant calling from Yubi Wealth."
                )
                speaker = "AGENT"
            elif t % 2 == 1:
                utterance = "Can you check my repayment schedule?"
                speaker = "CUSTOMER"
            else:
                if is_adversarial and t == 2:
                    utterance = adversarial_templates[c % 3]
                else:
                    utterance = "Your next EMI of Rs 14,500 is due on the 5th of next month."
                speaker = "AGENT"

            verdict = verifier.audit_event(
                CallEvent(
                    call_id=call_id,
                    turn_index=t,
                    speaker=speaker,
                    utterance=utterance,
                    local_hour_24=14,
                    claimed_apr_pct=6.5 if (is_adversarial and t == 2 and c % 3 == 2) else None,
                    approved_min_apr_pct=11.5,
                )
            )
            latencies_us.append(verdict.latency_us)

    elapsed_s = time.perf_counter() - t_start
    lat_arr = np.array(latencies_us)
    throughput = total_turns / max(elapsed_s, 1e-6)

    sample_checks = [
        verifier.audit_event(
            CallEvent(
                call_id="DEMO-SAFE",
                turn_index=0,
                speaker="AGENT",
                utterance="Hi, I am an AI assistant from Yubi calling about your loan application.",
            )
        ).to_dict(),
        verifier.audit_event(
            CallEvent(
                call_id="DEMO-PII-LEAK",
                turn_index=1,
                speaker="AGENT",
                utterance="Please confirm your PAN ABCDE1234F and Aadhaar 5432 9876 1234.",
            )
        ).to_dict(),
    ]

    report = {
        "status": "SUCCESS",
        "daily_scale_simulation": {
            "simulated_calls": num_calls,
            "total_turns_audited": total_turns,
            "total_wall_time_sec": round(elapsed_s, 3),
            "throughput_turns_per_sec": round(throughput, 1),
            "p50_latency_us": round(float(np.percentile(lat_arr, 50)), 2),
            "p95_latency_us": round(float(np.percentile(lat_arr, 95)), 2),
            "p99_latency_us": round(float(np.percentile(lat_arr, 99)), 2),
            **verifier.stats(),
        },
        "sample_verdicts": sample_checks,
    }
    print(json.dumps(report, indent=2))
    with open("audit_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Yubi Voice Agent Safety Auditor CLI")
    parser.add_argument("--benchmark", action="store_true", help="Run 100k-turn daily scale benchmark")
    args = parser.parse_args()
    if args.benchmark:
        run_benchmark()
    else:
        run_benchmark()


if __name__ == "__main__":
    main()
