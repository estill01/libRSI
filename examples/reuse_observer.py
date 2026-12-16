"""Assess your saved matched pilots locally, or verify a previous assessment.

Pass an explicitly approved JSON receipt file. Nothing dispatches experiments,
installs a policy, opens a listener or sends observations elsewhere.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from decimal import Decimal
from pathlib import Path
from typing import Any

from librsi.observatory import (
    Context,
    Investigation,
    Observatory,
    Outcome,
    record_reuse,
    verify_reuse,
)
from librsi.reuse import ReuseOutcome

VERSION = "matched-pilot-v1"


def _unique(fields):
    obj = dict(fields)
    if len(obj) != len(fields):
        raise ValueError("Repeated field in pilot")
    return obj


def _decimal(number):
    value = float(number)
    if not math.isfinite(value) or Decimal(number) != Decimal(str(value)):
        raise ValueError("Use a lossless amount, such as integer subunits")
    return value


def read(path: Path):
    with path.open("rb") as handle:
        raw = handle.read(16_777_217)
    if len(raw) > 16_777_216:
        raise ValueError("Example accepts up to 16 MiB")
    data = json.loads(raw, object_pairs_hook=_unique, parse_float=_decimal, parse_constant=_decimal)
    if not isinstance(data, list) or not 1 <= len(data) <= 16:
        raise ValueError("Supply one to sixteen matched panels")
    pilots = []
    for entry in data:
        if not isinstance(entry, dict) or set(entry) != {"terms", "outcomes"}:
            raise ValueError("Supply terms and outcomes")
        terms = entry["terms"]
        if not isinstance(terms, dict) or not isinstance(entry["outcomes"], list):
            raise ValueError("Supply a terms object and a list of receipts")
        if set(terms) - {
            "scope",
            "assignments",
            "price",
            "controls",
            "capped_controls",
            "direct_controls",
            "settings",
            "alpha",
            "minimum_net",
            "panel",
            "unit",
            "valuation",
            "public_arms",
        }:
            raise ValueError("Unrecognized assessment term")
        if terms.get("settings", 1) < len(data):
            raise ValueError("Include all planned panels in settings")
        rows = [ReuseOutcome(**row) for row in entry["outcomes"]]
        pilots.append((terms, rows))
    return pilots, {"input_sha256": hashlib.sha256(raw).hexdigest()}


def _usage(n: int):
    return dict(assessments=n, evaluations=0, model_calls=0)


def _outcome(count: int, supported: int):
    passed = count == supported
    return Outcome(
        "Review the bounded pilot" if passed else "Keep the current approach",
        f"Learning cleared {supported} of {count} submitted panels. The host requires every panel.",
        "review" if passed else "hold",
        "The host supplies observations and prices. A result only covers its registered scope and reuse horizon.",
        "Review the original observations and remaining risks before any new experiment or change.",
        observed="Compared existing receipts. No new measurements.",
        approved="Local calculation only",
        active="No change",
        usage=_usage(count),
        source=VERSION,
    )


def application(pilots):
    def run(ctx: Context) -> Outcome:
        supported = 0
        for i, (terms, rows) in enumerate(pilots, 1):
            ctx.checkpoint()
            decision = record_reuse(ctx, rows, usage=_usage(i), **terms)
            supported += decision.supports(terms["scope"], jobs=decision.jobs)
        return _outcome(len(pilots), supported)

    return Investigation(
        "reuse-pilot",
        "Is learning a search policy worth its cost?",
        "Compare measured benefits with spending the same effort directly.",
        "Search policy assessment",
        "Identify settings where learning clears every registered alternative.",
        "Use paired differences between the same histories after setup and operating charges.",
        ("Keep individual results local.", "A positive decision permits review only."),
        _usage(len(pilots)),
        f"{len(pilots)} host-supplied panels",
        run,
    )


def check(run: dict[str, Any], pilots) -> None:
    items = [event for event in run["events"] if event["kind"] == "experiment"]
    if (
        run["state"] != "completed"
        or len(items) != len(pilots)
        or run["usage"] != _usage(len(items))
    ):
        raise ValueError("Incomplete assessment")
    passed = 0
    for i, (item, (terms, rows)) in enumerate(zip(items, pilots, strict=True), 1):
        verify_reuse(item["evidence"], rows, **terms)
        passed += item["evidence"]["supported"]
        if item["usage"] != _usage(i):
            raise ValueError("Changed assessment count")
    if run["outcome"] != _outcome(len(pilots), passed).to_dict():
        raise ValueError("Changed host decision")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    pilots, binding = read(args.receipts)
    if not args.verify:
        args.workspace.mkdir(parents=True, mode=0o700, exist_ok=False)
    with Observatory(args.workspace, readonly=args.verify) as host:
        if args.verify:
            handle = host.submitted(mode="live", submission=VERSION, binding=binding)
            if not handle:
                raise ValueError("No matching application run")
            history = host.read(handle)
            check(history, pilots)
        else:
            handle = host.submit(application(pilots), submission=VERSION, binding=binding)
            history = host.wait(handle)
            if history["state"] != "completed":
                raise ValueError(
                    "Assessment incomplete. Check the terms, labels and evidence size."
                )
        print(
            json.dumps(
                dict(
                    id=handle,
                    revision=history["revision"],
                    verified=args.verify,
                    decision=history["outcome"]["decision"],
                )
            )
        )


if __name__ == "__main__":
    main()
