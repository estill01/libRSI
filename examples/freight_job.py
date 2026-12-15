"""Check one setting for a whole invoice job using a fresh panel of shipments."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from time import perf_counter_ns
from typing import Any, Literal

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from examples.freight import run as application
from librsi.autonomous import Budget, ImpactPolicy
from librsi.tuning import RedundantControl, scout, verify_followup

type Alternative = Literal["baseline", "setting", "function"]


def highest(consignment: int, charges: list[int]) -> int:
    """A direct operation maintained independently of the configurable one."""
    return max(charges)


def run(first: int, alternative: Alternative) -> dict[str, Any]:
    """Authorize one synthetic job. The application retains its original setting."""
    if alternative not in ("baseline", "setting", "function"):
        raise ValueError("unknown control")
    start = perf_counter_ns()
    initial = application.shipments(first, 12)
    ranking = scout(
        Path(application.__file__).resolve().parent,
        lambda: application.workflow(initial),
        modules=[application],
        inline_generators=True,
    )
    found = [op.component for op in ranking.opportunities]
    result: dict[str, Any] = dict(
        first=first,
        alternative=alternative,
        opportunities=found,
        active={"chooser": "sort"},
        deployment_authorized=False,
    )
    operation = "run:top_charge"
    if operation not in found:
        return dict(result, state="no-measured-opportunity", skipped=ranking.skipped.to_dict())

    sample = application.shipments(first + 100, 12)
    window = ranking.capture(component=operation, capacity=12, group="consignment")
    count = window.collect(lambda: application.workflow(sample))
    if count["accepted"] != 12:
        return dict(result, state="incomplete-collection", counts=count.to_dict())

    # The host selects this operation, supplies independent answers and prices the trial.
    trial = window.prepare(
        verification=application.witnesses(application.shipments(first + 200, 10))[1],
        impact=ImpactPolicy(
            uses=240_000, value_per_unit=1e-9, compute_unit_cost=1e-9, cost_per_second=1
        ),
        budget=Budget(compute_units=132, seconds=15),
        repeats=3,
    )
    source = trial.run()
    earlier = perf_counter_ns() - start
    check = source.reprice_impact(host_seconds=earlier / 1e9)
    result.update(
        source=source.result.to_dict(),
        original_ns=earlier,
        plan=trial.plan.to_dict(),
        impact=check.to_dict() if check else None,
    )
    if not source.config or not check or not check["accepted"]:
        return dict(result, state="original-hold")

    # Each configuration is reviewed on its own independent job. Use a single
    # comparison family. Never omit a known control to obtain a different decision.
    cases = application.witnesses(application.shipments(first + 300, 24))[1]
    known: dict[str, Any] = {}
    if alternative == "setting":
        known["direct"] = {"chooser": "single"}
    elif alternative == "function":
        known["direct"] = highest
    try:
        follow = trial.prepare_followup(
            cases,
            controls=known or None,
            mode="fixed",
            retain_measurements=True,
            host_seconds=earlier / 1e9,
            budget=Budget(evaluations=3, compute_units=216, seconds=15),
        )
    except RedundantControl:
        if trial.followup_record() is not None:
            raise ValueError("redundant setting consumed evidence") from None
        return dict(result, state="already-available")

    measured = follow.run()
    verify_followup(source.result, follow.plan, measured, expected_root=measured["root"])
    later = perf_counter_ns() - start - earlier
    priced = follow.account(followup_seconds=later / 1e9)
    return dict(
        result,
        state="checked",
        later_ns=later,
        follow=follow.plan.to_dict(),
        measurements=measured.to_dict(),
        account=priced.report.to_dict(),
        setting=priced.fixed_setting().to_dict(),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    choices = ("baseline", "setting", "function")
    parser.add_argument("--control", choices=choices, default="baseline")
    args = parser.parse_args()
    data = run(90_000_000 + choices.index(args.control) * 1000, args.control)
    print(
        json.dumps(
            {
                "operations": data["opportunities"],
                "control": data["alternative"],
                "state": data["state"],
                "active": data["active"],
                "reviewed": data.get("setting"),
                "accepted": data.get("account", {}).get("accepted", False),
                "followup_calls": data.get("follow", {}).get("maximum_calls", 0),
                "deployment_authorized": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
