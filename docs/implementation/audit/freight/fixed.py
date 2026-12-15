"""Exercise the fixed-job consumer on three new cohorts and replay retained receipts."""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))

from examples import freight_job
from librsi.autonomous import Result
from librsi.identity import digest
from librsi.tuning import account_followup

type Row = dict[str, Any]
OPTIONS: tuple[freight_job.Alternative, ...] = ("baseline", "setting", "function")
VERSIONS = ("3.12.14", "3.13.5", "3.14.10")
SAVED = Path(__file__).with_name("jobs.json.gz")


def require(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def panel(version: str, position: int, preview: bool) -> tuple[int, freight_job.Alternative]:
    index = VERSIONS.index(version)
    return (
        60_000_000 + index * 100_000 + position * 1000 + int(preview) * 10_000,
        OPTIONS[(index + position) % 3],
    )


def collect(preview: bool) -> Row:
    clock = perf_counter_ns()
    version = sys.version.split()[0]
    rows = []
    for i in range(3):
        first, control = panel(version, i, preview)
        started = perf_counter_ns()
        outcome = freight_job.run(first, control)
        outcome["elapsed_ns"] = perf_counter_ns() - started
        rows.append(outcome)
    return dict(python=version, preview=preview, rows=rows, total_ns=perf_counter_ns() - clock)


def verify(record: Row, preview: bool = False) -> list[Row]:
    require(record["preview"] is preview and len(record["rows"]) == 3, "incomplete job stream")
    version = record["python"]
    require(
        sum(item["elapsed_ns"] for item in record["rows"]) <= record["total_ns"],
        "missing elapsed work",
    )
    result = []
    for i, item in enumerate(record["rows"]):
        first, alt = panel(version, i, preview)
        require(
            item["first"] == first
            and item["alternative"] == alt
            and item["active"] == {"chooser": "sort"}
            and item["deployment_authorized"] is False,
            "different job or deployment",
        )
        view: Row = dict(
            python=version,
            alternative=alt,
            state=item["state"],
            elapsed_ns=item["elapsed_ns"],
            calls=0,
        )
        result.append(view)
        if "source" not in item:
            require(
                item["state"] in ("no-measured-opportunity", "incomplete-collection"),
                "unexplained hold",
            )
            continue
        source = Result.from_dict(item["source"])
        calls = source.resource_usage["compute_units"]
        before = item["original_ns"] / 1e9
        prior = source.reprice_impact(host_seconds=before)
        require(
            item["plan"]["maximum_calls"] == 132
            and 0 < calls <= 132
            and item["original_ns"] < item["elapsed_ns"]
            and digest(prior) == digest(item["impact"])
            and source.active == item["active"]
            and not source.adopted,
            "invalid precursor",
        )
        view["calls"] = int(calls)
        if not prior or not prior["accepted"]:
            require(item["state"] == "original-hold" and "follow" not in item, "overridden hold")
            continue
        require(source.best_candidate == {"chooser": "single"}, "unexpected setting")
        if alt == "setting":
            require(
                item["state"] == "already-available" and "follow" not in item,
                "charged identical control",
            )
            continue
        plan, report = item["follow"], item["measurements"]
        expected = {"baseline", "direct"} if alt == "function" else {"baseline"}
        require(
            item["state"] == "checked"
            and plan["mode"] == "fixed"
            and set(plan["controls"]) == expected
            and plan["source_plan"] == digest(item["plan"])
            and plan["host_seconds"] == before
            and plan["requests"] == plan["groups"] == 24
            and report["lookups"] == 0
            and plan["maximum_calls"] == 72 * (1 + len(expected))
            and item["original_ns"] + item["later_ns"] <= item["elapsed_ns"],
            "changed confirmation",
        )
        account = account_followup(source, plan, report, followup_seconds=item["later_ns"] / 1e9)
        recommended = source.best_candidate if account["accepted"] else source.active
        require(
            digest(account) == digest(item["account"]) and recommended == item["setting"],
            "changed handoff",
        )
        total = int(calls) + plan["maximum_calls"]
        require(
            round(account["total_cost"] * 1e9) == item["original_ns"] + item["later_ns"] + total,
            "different fixed-job invoice",
        )
        # Include even the time for final pricing, freshness checks and handoff.
        all_in = account_followup(
            source, plan, report, followup_seconds=(item["elapsed_ns"] - item["original_ns"]) / 1e9
        )
        view.update(
            calls=total,
            accepted=all_in["accepted"],
            billed_ns=round(all_in["total_cost"] * 1e9),
            worst=all_in["worst"].to_dict(),
            setting=item["setting"],
        )
    return result


def replay(data: list[Row]) -> list[Row]:
    require(tuple(p["python"] for p in data) == VERSIONS, "different interpreter order")
    return [row for part in data for row in verify(part)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", type=Path)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    if args.collect:
        part = collect(args.preview)
        with args.collect.open("x", encoding="utf8") as f:
            json.dump(part, f)
        rows = verify(part, args.preview)
    elif args.pack:
        stream = [json.loads((args.pack / (v + ".json")).read_bytes()) for v in VERSIONS]
        rows = replay(stream)
        raw = json.dumps(stream, sort_keys=True, separators=(",", ":")).encode()
        with (args.pack / SAVED.name).open("xb") as out:
            out.write(gzip.compress(raw, mtime=0))
        print("Payload digest", sha256(raw).hexdigest())
    else:
        rows = replay(json.loads(gzip.decompress(SAVED.read_bytes())))
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
