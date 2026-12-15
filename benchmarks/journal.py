"""Compare persistent native checkpoint encoders on matched fresh profiles."""

from __future__ import annotations

import argparse
import json
import platform
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns
from typing import Any
from unittest.mock import patch

from librsi.autonomous import RSI, Budget, Target, journal
from librsi.identity import canonical_json, digest


def _sample(size: int, writer: str) -> dict[str, Any]:
    def cases(start: int) -> list[dict[str, Any]]:
        return [
            {"id": f"case-{i}", "group": f"sensor-{i}", "value": i}
            for i in range(start, start + size)
        ]

    calls = checkpoints = body_bytes = 0
    body = journal.Journal._body

    def score(config: Any, case: Any) -> dict[str, float]:
        nonlocal calls
        calls += 1
        prediction = case["value"] + config["offset"]
        return {"loss": abs(prediction - (case["value"] + 1))}

    def measured(run: journal.Journal) -> str:
        nonlocal checkpoints, body_bytes
        if writer == "uncached":
            run.state["evidence"] = run.evidence.to_dict()
            text = canonical_json(run.state)
        else:
            text = body(run)
        compact = writer == "compact" and "result" not in run.state
        if run.state["evidence"]["version"] != (2 if compact else 1):
            raise RuntimeError("unexpected checkpoint evidence version")
        checkpoints += 1
        body_bytes += len(text.encode("utf-8"))
        return text

    args: dict[str, Any] = dict(
        target=Target("sensor", {"offset": 0}, {"offset": [0, 1]}),
        evaluator=score,
        objective="minimize loss",
        development_cases=cases(0),
        qualification_cases=cases(size),
        group_key="group",
        search="grid",
        transfer=False,
        budget=Budget(
            evaluations=4, compute_units=4 * size, max_cost_usd=0, tokens=0, model_calls=0
        ),
        run_id="paired-trial",
    )
    with TemporaryDirectory() as directory:
        client = RSI.open(directory, compact_checkpoints=writer == "compact")
        with patch.object(journal.Journal, "_body", measured):
            started, cpu = perf_counter_ns(), process_time_ns()
            result = client.improve(**args)
            cpu_ns, wall_ns = process_time_ns() - cpu, perf_counter_ns() - started

        # Include replay and content checks in every sample, outside the timer.
        with closing(sqlite3.connect(Path(directory) / "investigations.sqlite")) as db:
            raw, root = db.execute("SELECT body,root FROM runs").fetchone()
            count = db.execute("SELECT count(*) FROM measurements").fetchone()[0]
        state = json.loads(raw)
        if (
            result.disposition != "qualified"
            or result.best_candidate != {"offset": 1}
            or result.resource_usage["evaluations"] != 4
            or RSI.open(directory).improve(**args) != result
            or not (calls == count == result.resource_usage["compute_units"] == 4 * size)
            or raw != canonical_json(state)
            or root != digest(state)
            or state["evidence"]["version"] != 1
        ):
            raise RuntimeError("unexpected comparison, invoice or replay")
        return dict(
            cases_per_split=size,
            writer=writer,
            cpu_ms=round(cpu_ns / 1e6, 3),
            wall_ms=round(wall_ns / 1e6, 3),
            callbacks=calls,
            checkpoints=checkpoints,
            logical_run_bytes=body_bytes,
            evidence_root=state["evidence"]["root"],
        )


def compare(size: int, pairs: int, *, compact: bool = False) -> list[dict[str, Any]]:
    """Use a fresh temporary profile for each writer and reverse order on alternate pairs."""
    if size < 2 or pairs < 1:
        raise ValueError("provide at least two cases per split and one pair")
    samples = []
    writers = ("current", "compact") if compact else ("uncached", "current")
    for pair in range(pairs):
        left, right = (
            _sample(size, name) for name in (writers if pair % 2 == 0 else writers[::-1])
        )
        if any(left[key] != right[key] for key in ("checkpoints", "evidence_root")):
            raise RuntimeError("comparison changed the checkpoint count or evidence")
        samples.extend([{**row, "pair": pair + 1} for row in (left, right)])
    return samples


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, nargs="+", default=[32, 128])
    parser.add_argument("--pairs", type=int, default=2)
    parser.add_argument(
        "--compact", action="store_true", help="pair default and compact checkpoints"
    )
    options = parser.parse_args()
    _sample(2, "current")
    print(
        json.dumps(
            dict(
                python=platform.python_version(),
                system=platform.system(),
                sqlite=sqlite3.sqlite_version,
                samples=[
                    row
                    for size in options.cases
                    for row in compare(size, options.pairs, compact=options.compact)
                ],
            ),
            indent=2,
        )
    )
