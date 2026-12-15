"""Replay costs and decisions from the synthetic freight records. Standard library only."""

from __future__ import annotations

import argparse
import gzip
import json
from fractions import Fraction
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median
from typing import Any

type Row = dict[str, Any]
HERE = Path(__file__).resolve().parent
SAVED = HERE / "observations.json.gz"
ARMS = ("baseline", "direct", "static", "batch")
SCHEMA = "librsi.freight/v1"
STAGES = (
    "start",
    "fixtures",
    "profile",
    "collect",
    "oracle",
    "prepare",
    "with_history",
    "without_history",
    "dispatch",
    "review",
    "service",
)
OPTIONS = (
    ("run:summarize", {"method": "scan"}, {"method": "index"}),
    ("run:top_charge", {"chooser": "sort"}, {"chooser": "single"}),
)
NS = 10**9


def require(ok: object, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def encode(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def root(value: Row) -> str:
    return sha256(encode(value)).hexdigest()


def sealed(record: Row) -> None:
    body = dict(record)
    key = body.pop("root", None)
    require(key == root(body), "mismatched observation digest")


def clock(n: object) -> bool:
    return type(n) is int and n > 0


def pricing(row: Row, key: str, old: list[Row]) -> tuple[bool, int, int]:
    decision = row[key]
    name = row["component"]
    sealed(decision)
    trial = decision["trials"][name]
    p = trial["pricing"]
    q = p["timing"]
    require(
        decision["unit"] == "elapsed_ns"
        and decision["available"] == 2 * NS
        and not decision["deployment_authorized"]
        and trial["plan"] == root(row["plan"])
        and decision["policy"]["initial_fraction"] == 0.1
        and decision["policy"]["periods"] * 12 == row["uses"] == trial["future_uses"]
        and trial["maximum_calls"] == 132
        and p["observed_calls"] == 12,
        "unexpected screen",
    )
    same = [t for t in old if t["shape"] == q["shape"]]
    near = [t for t in same if (t["runtime"], t["startup"]) == (q["runtime"], q["startup"])]
    full = [t for t in near if t["maximum_calls"] == t["calls"] == 132]
    floor = max((max(t["ledger_ns"], t["elapsed_ns"]) for t in full), default=0)
    callback = ceil(Fraction(p["observed_ns"], 12)) * 132
    billed = max(callback, floor) + 132
    require(
        q["matched"] == sorted(t["root"] for t in full)
        and q["floor_ns"] == floor
        and q["incomplete"] == len(near) - len(full)
        and q["different_plan"] == len(old) - len(same)
        and q["different_runtime"] == len(same) - len(near)
        and p["callback_ns"] == callback
        and p["execution_ns"] == billed - 132
        and p["total_ns"] == billed == trial["next_cost"],
        "unearned investigation cost",
    )
    forecast = Fraction(trial["observed"]["elapsed_ns"] * row["uses"], 120) - billed
    action = "unfunded" if billed > 2 * NS else ("selected" if forecast > 0 else "low-value")
    picked = action == "selected"
    require(
        trial["decision"] == action and decision["selected"] == (name if picked else None),
        "forecast decision changed",
    )
    return picked, billed, len(full)


def receipt(row: Row, clock_ns: int, direct: Row) -> bool:
    result = row["result"]
    sample = row["timing"]
    sealed(sample)
    q = row["reference"]["trials"][row["component"]]["pricing"]["timing"]
    spent = result["resource_usage"]
    require(
        sample["schema"] == "librsi.trial-timing/v1"
        and sample["decision"] == row["reference"]["root"]
        and sample["runtime"] == q["runtime"]
        and sample["shape"] == q["shape"]
        and sample["startup"] == q["startup"]
        and sample["maximum_calls"] == 132
        and clock(sample["elapsed_ns"])
        and sample["elapsed_ns"] <= row["stages_ns"]["dispatch"]
        and sample["ledger_ns"] == ceil(Fraction(str(spent["seconds"])) * NS)
        and sample["calls"] == spent["compute_units"]
        and 0 < sample["calls"] <= 132
        and not spent["cost_usd"]
        and not spent["model_calls"]
        and not spent["tokens"],
        "invalid measurement bill",
    )
    review = row["review"]
    if review is None:
        require(
            result["disposition"] not in ("qualified", "verified") and sample["calls"] < 132,
            "missing full review",
        )
        return False
    sealed(review)
    original = result["verification"]
    sealed(original)
    require(
        sample["calls"] == 132
        and review["uses"] == row["uses"]
        and review["host_seconds"] == clock_ns / NS
        and round(review["total_cost"] * NS) == clock_ns + 132
        and review["source_root"] == original["root"]
        and review["candidate"] == direct
        and not review["deployment_authorized"],
        "changed impact review",
    )
    metric = review["panels"]["all"]["baseline"]["comparison"]["metrics"]["elapsed_ns"]
    require(
        metric["n"] == len(metric["deltas"]) == 10
        and metric == original["panels"]["all"]["baseline"]["comparison"]["metrics"]["elapsed_ns"],
        "expected ten independent checks",
    )
    ratios = metric.get("ratios", {})
    lower = Fraction(*ratios["lower"]) if "lower" in ratios else Fraction(str(metric["lower"]))
    first = (clock_ns + 132) // lower + 1 if lower > 0 else None
    passes = first is not None and first <= row["uses"]
    decision = passes and original["accepted"]
    require(
        review["first_passing_use"] == first
        and review["clears_net"] == passes
        and review["accepted"] == decision
        and (result["disposition"] == "qualified") == original["accepted"],
        "incorrect payback check",
    )
    return bool(decision)


def assess(row: Row, index: int, old: list[Row], residual: int) -> Row:
    name, initial, direct = OPTIONS[index]
    stages = row["stages_ns"]
    plan = row["plan"]
    require(
        row["component"] == plan["component"] == name
        and plan["answer_rule"] == "tuning-v2"
        and plan["initial"] == initial
        and plan["maximum_calls"] == 132
        and plan["repeats"] == 3
        and plan["groups"] == 22
        and plan["group_argument"] == "consignment"
        and plan["splits"] == dict(development=8, qualification=4, validation=0, verification=10)
        and plan["impact"]["uses"] == row["uses"]
        and plan["impact"]["cost_per_second"] == 1
        and plan["impact"]["value_per_unit"] == plan["impact"]["compute_unit_cost"] == 1e-9
        and set(row["counts"]) == {s[0] for s in OPTIONS}
        and all(
            r["accepted"] == r["retained"] == 12 and not r["dropped"]
            for r in row["counts"].values()
        )
        and set(stages) == set(STAGES)
        and all(map(clock, stages.values())),
        "unexpected workflow",
    )
    reference, raw, _ = pricing(row, "reference", [])
    take, adjusted, matches = pricing(row, "learned", old)
    require(not take or reference, "learning authorized extra work")
    timing = row["timing"]
    through = sum(stages[k] for k in STAGES[:-2])
    if reference:
        approved = receipt(row, through, direct)
        if take:
            old.append(timing)
    else:
        require(
            timing is None and row["review"] is None and row["result"] is None, "unfunded execution"
        )
        approved = False
    require(row["static"] == (direct if approved else initial), "changed advice")
    groups = row["service"]["groups"]
    require(
        len(groups) == 8
        and row["service"]["checked"] == 8 * 24 * 4
        and all(set(block) == set(ARMS) and all(map(clock, block.values())) for block in groups),
        "incomplete service comparison",
    )
    sums = {arm: sum(block[arm] for block in groups) for arm in ARMS}
    require(sum(sums.values()) <= stages["service"], "service work exceeds its clock")
    calls = timing["calls"] if timing else 0
    setup = residual + sum(stages[k] for k in STAGES[:6])
    exercise = sum(stages[k] for k in STAGES[-3:]) + calls
    ref = setup + stages["without_history"] + (exercise if reference else 0)
    new = setup + stages["with_history"] + (exercise if take else 0)
    # Emit the modeled net change in ns. A hold leaves the baseline unchanged.
    differences = {arm: Fraction(sums["baseline"] - sums[arm], 192) for arm in ARMS}
    record: Row = dict(
        operation=name.split(":")[-1],
        uses=row["uses"],
        matched=bool(matches),
        startup=timing["startup"] if timing else "none",
        calls=calls,
        reference=reference,
        take=take,
        approved=approved,
        raw_ns=raw,
        adjusted_ns=adjusted,
        dispatch_ns=stages["dispatch"] + calls,
        through_ns=through + calls,
        reference_ns=ref,
        learning_ns=new,
        overhead_ns=residual,
        net_direct=differences["direct"] * row["uses"],
        savings_ns={arm: round(float(value), 2) for arm, value in differences.items()},
    )
    for arm in ("static", "batch"):
        gross = differences[arm] * row["uses"] if approved else 0
        record["reference_" + arm] = gross - ref
        record["learning_" + arm] = (gross if take else 0) - new
    return record


def reconcile(data: Row, preview: bool = False) -> list[Row]:
    records = []
    roots: set[str] = set()
    tasks = range(4, 6) if preview else range(4)
    versions = ("3.12.14",) if preview else ("3.12.14", "3.13.5", "3.14.10")
    workers = data["workers"]
    require(
        data.get("schema") == SCHEMA and len(workers) == len(tasks) * len(versions),
        "missing or extra worker",
    )
    expected = [(v, t) for v in versions for t in tasks]
    require([(p["python"], p["task"]) for p in workers] == expected, "unexpected worker order")
    for v in versions:
        old: list[Row] = []
        for session in workers:
            if session["python"] != v:
                continue
            task = session["task"]
            rows = session["rows"]
            residual = session["residual_ns"]
            require(
                session["source"]
                == sha256((HERE.parents[3] / "examples/freight/run.py").read_bytes()).hexdigest()
                and session["collector"] == sha256((HERE / "collect.py").read_bytes()).hexdigest(),
                "changed collector or example",
            )
            require(
                len(rows) == 4
                and clock(residual)
                and session["total_ns"]
                == residual + sum(sum(r["stages_ns"].values()) for r in rows),
                "unsettled worker clock",
            )
            for slot, row in enumerate(rows):
                first = 10_000_000 + int(v.split(".")[1]) * 1_000_000 + task * 10_000 + slot * 1000
                ident = row["plan"]["workload_root"]
                require(
                    row["first"] == first
                    and row["uses"] == (2400 if slot < 3 else 240000)
                    and ident not in roots,
                    "reused workload or changed horizon",
                )
                roots.add(ident)
                outcome = assess(row, (0, 1, 1, 0)[task % 4], old, residual if slot == 0 else 0)
                records.append(dict(outcome, version=v, worker=task, slot=slot))
    return records


def summarize(records: list[Row]) -> Row:
    def count(field: str) -> int:
        return sum(r[field] for r in records)

    def amount(field: str) -> float:
        return round(float(count(field) / NS), 6)

    matched = [r for r in records if r["matched"] and r["reference"]]

    def error(key: str) -> float | None:
        if not matched:
            return None
        return round(median(abs(r[key] - r["dispatch_ns"]) for r in matched) / 10**6, 3)

    def middle(key: str) -> float:
        return round(median(r[key] for r in records) / 10**6, 3)

    return dict(
        n=len(records),
        matched=len(matched),
        calls=count("calls"),
        reference=count("reference"),
        learned=count("take"),
        approved=count("approved"),
        retained_approvals=sum(r["take"] and r["approved"] for r in records),
        improved_quotes=sum(
            abs(r["adjusted_ns"] - r["dispatch_ns"]) < abs(r["raw_ns"] - r["dispatch_ns"])
            for r in matched
        ),
        median_dispatch_ms=middle("dispatch_ns"),
        median_through_ms=middle("through_ns"),
        median_quoted_ms=middle("raw_ns"),
        median_revised_ms=middle("adjusted_ns"),
        matched_abs_error_ms=[error("raw_ns"), error("adjusted_ns")],
        total_investigation_seconds=[amount("reference_ns"), amount("learning_ns")],
        net_seconds={
            k: amount(k)
            for k in (
                "net_direct",
                "reference_static",
                "learning_static",
                "reference_batch",
                "learning_batch",
            )
        },
        batch_wins=sum(r["learning_batch"] > 0 for r in records),
        static_wins=sum(r["learning_static"] > 0 for r in records),
        beats_direct=sum(r["learning_batch"] > r["net_direct"] for r in records),
    )


def summary(data: Row, preview: bool = False) -> Row:
    records = reconcile(data, preview)
    return dict(
        all=summarize(records),
        observed_worker_seconds=sum(p["total_ns"] for p in data["workers"]) / NS,
        answers=len(records) * 192 * 4,
        cells={
            f"{op}-{uses}": summarize(
                [r for r in records if r["operation"] == op and r["uses"] == uses]
            )
            for op in ("summarize", "top_charge")
            for uses in (2400, 240000)
        },
    )


def load() -> Row:
    return json.loads(gzip.decompress(SAVED.read_bytes()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    if args.folder:
        items = sorted(args.folder.glob("cpython-*/*.json"))
        data = dict(schema=SCHEMA, workers=[json.loads(p.read_bytes()) for p in items])
    else:
        data = load()
    report = summary(data, args.preview)
    if args.save:
        if args.preview or not args.folder:
            parser.error("save only a complete new observation")
        with args.save.open("xb") as stream:
            stream.write(gzip.compress(encode(data), mtime=0))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
