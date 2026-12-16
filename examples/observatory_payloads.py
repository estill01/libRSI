"""Compare telemetry encodings in a private, disposable workspace.

python observatory_payloads.py --workspace /new/directory
librsi observe --workspace /new/directory --read-only
python observatory_payloads.py --workspace /new/directory --verify

This standalone application uses real UTF-8 sizes and round trips on generated
inputs. The host fixes two finite panels, three codecs and all permissions.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from librsi.observatory import (
    Context,
    Investigation,
    Observatory,
    Outcome,
    record_comparison,
    verify_comparison,
)
from librsi.sessions import Criterion, Goal, Metric
from librsi.sessions.metrics import look_alpha

VERSION = "telemetry-v1"
PANELS = ("Complete readings", "Readings with optional fields")
GOAL = Goal(
    (
        Criterion(
            Metric(
                "wire", "bytes", "minimize", "len(encoded)", "sensor batches", VERSION, "pretty"
            ),
            target=20,
        ),
        Criterion(
            Metric(
                "same",
                "fraction",
                "maximize",
                "decoded == input",
                "sensor batches",
                VERSION,
                "raw",
                aggregation="rate",
            ),
            role="constraint",
            kind="level",
            target=1,
            scope="case",
        ),
    )
)
METRICS = {"wire": "UTF-8 bytes per batch", "same": "Batches decoded without any change"}
LIMITS = {"round_trips": 72, "model_calls": 0}


def measure(panel: int, codec: str) -> list[dict[str, Any]]:
    rows = []
    for i in range(12):
        records = [
            {"station_id": i, "sample_time": 1000 * panel + j, "temperature": i + j, "note": None}
            for j in range(6 + i)
        ]
        if panel and i % 3 == 0:
            del records[-1]["note"]
        payload: Any = records
        if codec == "columns":
            fields = list(records[0])
            payload = [fields, [[row.get(k) for k in fields] for row in records]]
        if codec == "pretty":
            raw = json.dumps(payload, indent=2).encode()
        else:
            raw = json.dumps(payload, separators=(",", ":")).encode()
        decoded = json.loads(raw)
        if codec == "columns":
            keys, values = decoded
            decoded = [dict(zip(keys, row, strict=True)) for row in values]
        rows.append(dict(_id=f"batch-{panel}-{i}", wire=len(raw), same=decoded == records))
    return rows


def compare(ctx: Context) -> Outcome:
    """The example owns the inputs, the stopping rule and final decision."""
    calls = 0
    for i, panel in enumerate(PANELS):
        ctx.checkpoint()
        original, active, trial = [measure(i, k) for k in ("pretty", "compact", "columns")]
        calls += len(original) + len(active) + len(trial)
        ctx.emit("stage", "Measured three encodings", panel, usage={"round_trips": calls})
        result = record_comparison(
            ctx,
            GOAL,
            original,
            trial,
            panel=panel,
            stage="qualification" if i else "development",
            reference="Indented JSON",
            challenger="Column arrays",
            incumbent=active,
            active="Compact JSON",
            public_metrics=METRICS,
            alpha=look_alpha(GOAL.alpha, i + 1),
            census=True,
            usage={"round_trips": calls},
        )
        if not result["target_met"]:
            break
    size = result["metrics"]["wire"]
    misses = result["metrics"]["same"]["failed_cases"]
    passed = result["target_met"] and i == len(PANELS) - 1
    return Outcome(
        "Review the column format" if passed else "Keep compact JSON",
        f"{panel} used {size['increment']:g} fewer bytes per batch than compact JSON. "
        f"{misses} of {len(trial)} batches changed after decoding.",
        "review" if passed else "hold",
        "Generated sensor batches only. Encoding time and deployment costs were not measured.",
        "Inspect the decoded field sets and test any repair on new cases.",
        baseline="Indented JSON is the historical reference. Compact JSON is active.",
        observed=f"Tested column arrays on {i + 1} panels.",
        verified=f"Last panel · {len(trial) - misses} of {len(trial)} unchanged.",
        approved="Measurement only",
        active="Compact JSON",
        usage={"round_trips": calls, "model_calls": 0},
        source=VERSION,
    )


JOB = Investigation(
    "sensor-payloads",
    "Telemetry encoding",
    "Measure three local encodings.",
    "Host measurement",
    "Reduce payload size without changing any reading.",
    "Measure indented JSON, compact JSON and a column representation on the same batches. "
    "Run a second panel only if the first passes.",
    (
        "Save at least 20 bytes against indented JSON and beat the active format.",
        "Preserve every field. The supervisor cannot replace the active codec.",
    ),
    LIMITS,
    "Two fixed sets of 12 generated sensor batches",
    compare,
)


def check(run: dict[str, Any]) -> None:
    events = [e for e in run["events"] if e["kind"] == "experiment"]
    if run["state"] != "completed" or len(events) != 2 or run["usage"] != LIMITS:
        raise ValueError("Expected two complete panels with 72 round trips")
    for i, event in enumerate(events):
        verify_comparison(
            event["evidence"],
            GOAL,
            measure(i, "pretty"),
            measure(i, "columns"),
            panel=PANELS[i],
            stage="qualification" if i else "development",
            reference="Indented JSON",
            challenger="Column arrays",
            incumbent=measure(i, "compact"),
            active="Compact JSON",
            public_metrics=METRICS,
            alpha=look_alpha(GOAL.alpha, i + 1),
            census=True,
        )
        if event["usage"]["round_trips"] != 36 * (i + 1):
            raise ValueError("Unexpected usage checkpoint")
    if run["outcome"]["decision"] != "hold":
        raise ValueError("Expected the missing-field veto")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        args.workspace.mkdir(mode=0o700, parents=True, exist_ok=False)
    with Observatory(args.workspace, readonly=args.verify) as station:
        if args.verify:
            run_id = station.submitted(
                mode="live", submission=VERSION, binding={"contract": GOAL.root}
            )
            if not run_id:
                raise ValueError("No matching submission")
            run = station.read(run_id)
            check(run)
        else:
            run_id = station.submit(JOB, submission=VERSION, binding={"contract": GOAL.root})
            run = station.wait(run_id, timeout=15)
            if not run["outcome"]:
                raise RuntimeError(run["state"])
        print(
            json.dumps(
                dict(
                    id=run_id,
                    revision=run["revision"],
                    verified=args.verify,
                    outcome=run["outcome"],
                )
            )
        )


if __name__ == "__main__":
    main()
