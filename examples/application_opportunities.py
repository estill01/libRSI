"""Price two local stream readers on measured demand, keeping controls and inputs private.

Run with an installed libRSI. Use --target uploads to limit the investigation to
the busiest current reader, or --deny to demonstrate a host withholding permission.
The traffic is generated. Read counts and digest comparisons come from actual calls.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import time
from typing import Literal

from librsi.autonomous import ImpactPolicy, Objective
from librsi.resources import AllocationPolicy
from librsi.tuning import Activity, Case, TrialDecision, TrialEstimate, prepare, prioritize


def checksum(payload: bytes, *, block: Literal[32, 128, 512] = 32) -> tuple[bytes, int]:
    stream = io.BytesIO(payload)
    signature = hashlib.sha256()
    reads = 1  # Include the final empty read.
    while chunk := stream.read(block):
        signature.update(chunk)
        reads += 1
    return signature.digest(), reads


def score(outcome: tuple[bytes, int], case: Case) -> dict[str, int]:
    signature, reads = outcome
    return {"work": reads, "errors": int(signature != hashlib.sha256(case.value).digest())}


def payload(sample: int) -> bytes:
    return f"{sample:06d}".encode() * 384


def traffic(offset: int, uploads: int) -> Activity:
    window = Activity()
    for name, count in (("uploads", uploads), ("exports", 12)):
        for _ in range(count):
            offset += 1
            data = payload(offset)
            before = time.perf_counter_ns()
            _, reads = checksum(data)
            window.record(name, elapsed_ns=time.perf_counter_ns() - before, work=reads)
    return window


def estimate(name: str, start: int, uses: int) -> TrialEstimate:
    cases = [Case(payload(i)) for i in range(start, start + 20)]
    trial = prepare(
        checksum,
        cases[:6],
        name=name,
        objective=Objective(minimize="work", constraints=("errors <= 0",)),
        measure=score,
        qualification=cases[6:12],
        verification=cases[12:],
        # Charge the baseline's maximum read count for every callback and
        # 40 extra reads for setup. These are conservative host assumptions.
        impact=ImpactPolicy(
            uses=uses,
            value_per_unit=1,
            compute_unit_cost=73,
            setup_cost=40,
            controls={"simple": {"block": 128}},
        ),
    )
    return TrialEstimate(trial, next_cost=40 + 73 * trial.plan["maximum_calls"])


def choose(*, target: str | None = None, deny: bool = False, start: int = 1000) -> TrialDecision:
    """Return a preview. The caller separately authorizes one local comparison."""
    return prioritize(
        traffic(start, 32),
        [estimate("uploads", start + 200, 250), estimate("exports", start + 300, 600)],
        reference=traffic(start + 100, 5),
        permitted=() if deny else ("uploads", "exports"),
        target=target,
        focus="work",
        available=4_000,
        unit="work",
        maximum_calls=54,
        policy=AllocationPolicy(periods=50, initial_fraction=0.5),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("uploads", "exports"))
    parser.add_argument("--deny", action="store_true")
    args = parser.parse_args()
    decision = choose(target=args.target, deny=args.deny)
    if decision.investigation:
        decision.run()
    print(json.dumps(decision.summary().to_dict(), indent=2))
