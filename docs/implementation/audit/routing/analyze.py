"""Reconstruct the frozen installation, decision and 135 serving contrasts with stdlib."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter
from datetime import datetime
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from docs.implementation.audit.application_costs import even_critical, exact, first, root
from docs.implementation.audit.routing import assemble as pack
from docs.implementation.audit.routing.assemble import require, sha

type Row = dict[str, Any]
HERE = Path(__file__).resolve().parent
RAW = HERE.parent / "evidence/routing-deea5f9.json"
PIN = "64e559fa015f1e926d189f6dd6b4052758cecb5be5a1ff11a855b53155a45365"
BUILD = "ea4b65a6569d594989fc14a3c161e5933dd6fa72b90320b98d73b478dc1e8612"
MIXES = {
    "mix": (1, 8, 72),
    "small": (1,),
    "medium": (8,),
    "bulk": (72,),
    "changed": (1, 5, 16, 96),
}
CONTROLS = ("scan", "index", "hand")
PATHS = ("fixed", "batch", "each")
HORIZON = 50_000
NANO = 10**9
CONTRASTS = len(MIXES) * len(CONTROLS) * len(PATHS) * len(pack.VERSIONS)


def digest(x: Any) -> str:
    return sha(json.dumps(x, separators=(",", ":"), sort_keys=True, allow_nan=False).encode())


def read() -> Row:
    raw = RAW.read_bytes()
    require(sha(raw) == PIN, "unreviewed collection")
    return json.loads(raw, object_pairs_hook=pack.unique)


def distribution() -> None:
    data = (HERE.parent / "evidence/build-deea5f9.json").read_bytes()
    require(sha(data) == BUILD, "changed build receipt")
    build = json.loads(data)
    require(
        build["revision"] == pack.COMMIT
        and build["archive"] == pack.SOURCE
        and build["artifacts"]["librsi-0.3.0-py3-none-any.whl"] == pack.WHEEL,
        "wrong distribution",
    )


def installation(row: Row, tag: str, sources: Row) -> None:
    version = pack.VERSIONS[tag]
    require(
        row["hashes"] == {k: sha(raw) for k, raw in pack.files(row).items()},
        "changed collection file",
    )
    base, check, orders = row["base"], row["check"], row["orders"]
    require(
        base["machine"] == orders["machine"] == "x86_64"
        and base["system"] == orders["system"] == "Linux"
        and base["python"] == orders["python"] == version
        and base["wheel"] == orders["wheel"] == pack.WHEEL
        and orders["collector"] == sources[pack.COLLECTOR]
        and orders["program"] == sources[pack.PROGRAM]
        and orders["imported"] == 229
        and base["members"] == check["verified_members"] == 371,
        "different interpreter, source or installation",
    )
    require(
        len(base["packages"]) == 100
        and base["packages"]["libRSI"] == "0.3.0"
        and len(check["backend_versions"]) == 10
        and check["backend_versions"].items() <= base["packages"].items()
        and check["recommendation"] == "qualified"
        and check["import_seconds"] > 0
        and check["exchange"] == "private, 3 web assets, embedded",
        "incomplete installation",
    )
    require(
        row["history"]
        == dict(
            development=8,
            terminal=50,
            evaluations=212,
            order=["ready-fraction", "ready-tail"],
            root="ccddbe33a5b2e0c4200ea433b5536089523ebc0ac8cdbd3863973f7d22af28c0",
        ),
        "different direct history",
    )
    wall = datetime.fromisoformat(row["finish"]) - datetime.fromisoformat(row["start"])
    # Collector clock excludes interpreter startup. The outer timestamps have second precision.
    require(wall.total_seconds() + 1 >= orders["elapsed_ns"] / NANO > 0, "invalid pilot clock")


def paired(xs: list[Fraction], alpha: float) -> Row:
    n = len(xs)
    mean = sum(xs, Fraction()) / n
    se = math.sqrt(sum((x - mean) ** 2 for x in xs) / (n * (n - 1)))
    radius = even_critical(n, alpha) * se
    return dict(
        n=n,
        mean=float(mean),
        lower=float(mean) - radius,
        upper=float(mean) + radius,
        wins=sum(x > 0 for x in xs),
        losses=sum(x < 0 for x in xs),
        ties=xs.count(Fraction()),
    )


def recover(ns: float, size: int) -> Fraction:
    # Each store's three medians are integer nanoseconds, not three independent groups.
    require(type(ns) in (float, int) and math.isfinite(ns), "missing time")
    result = Fraction(round(ns * size), size)
    require(float(result) == ns, "not an average of the recorded number of requests")
    return result


def group_check(comparison: Row, n: int) -> Row:
    m = comparison["metrics"]["elapsed_ns"]
    xs = [recover(x, 3) for x in m["deltas"]]
    require(
        len(xs) == m["n"] == n
        and m["alpha"] == 0.05
        and m["method"] == "student"
        and m["threshold"] == 1e-9
        and comparison["metrics"].keys() == {"elapsed_ns"},
        "changed confidence design",
    )
    stats = paired(xs, 0.05)
    mean = sum(xs, Fraction()) / n
    require(
        exact(m, "mean") == mean == recover(m["baseline"], 3 * n) - recover(m["candidate"], 3 * n)
        and min(m["candidate"], m["baseline"]) > 0
        and all(
            math.isclose(float(exact(m, k)), stats[k], rel_tol=1e-8) for k in ("lower", "upper")
        )
        and exact(m, "lower") + exact(m, "upper") == 2 * mean
        and all(m[k] == stats[k] for k in ("wins", "ties", "losses")),
        "changed independent store contrast",
    )
    mix = comparison["request_mix"]
    traffic = mix["metrics"]["elapsed_ns"]
    require(
        mix["requests"] == mix["distinct"] == 3 * n
        and Fraction(*traffic["ratio"]) == mean
        and all(traffic[k] == m[k] for k in ("mean", "baseline", "candidate", "threshold"))
        and traffic["accepted"] is mix["accepted"] is (mean >= Fraction(1, NANO))
        and not comparison["violations"]
        and comparison["accepted"] is (stats["lower"] >= 1e-9 and mix["accepted"]),
        "changed request mix or protected decision",
    )
    return m


def native(study: Row, pilot: int) -> Row:
    clock = study["elapsed_ns"]
    require(
        all(type(x) is int and x > 0 for x in clock.values())
        and clock["preparation"] + clock["trial"] == clock["total"] < pilot,
        "changed study clock",
    )
    impact = study["impact"]
    require(
        impact["schema"] == "librsi.impact-result/v1" and root(impact) == impact["root"],
        "changed decision receipt",
    )
    chosen = dict(route=dict(setting=dict(method="index"), minimum=8))
    prior = dict(route=dict(setting=dict(method="scan"), minimum=None))
    require(
        impact["candidate"] == chosen
        and impact["baseline"] == study["active"] == prior
        and study["component"] == "run:availability"
        and study["profile_calls"] == 18
        and study["replay_examples"] == 36
        and study["routing"]
        == dict(
            argument="wanted",
            kind="length",
            maximum=72,
            cutoffs=[8, 72],
            fallback={"method": "scan"},
            input_type="list",
            schema="librsi.tuning.route/v1",
        )
        and impact["configurations"] == 2
        and impact["direction"] == -1
        and impact["metric"] == "elapsed_ns"
        and impact["panels"].keys() == {"mixed"}
        and impact["panels"]["mixed"].keys() == {"baseline"},
        "changed application or active setting",
    )
    require(
        impact["policy"]
        == dict(
            schema="librsi.impact/v1",
            uses=HORIZON,
            value_per_unit=1e-9,
            cost_per_second=1,
            controls={},
            compute_unit_cost=0,
            setup_cost=0,
            per_use_cost=0,
            minimum_net=0,
            max_case_loss=None,
            panels=[["mixed", 24]],
        ),
        "changed prices or deployment horizon",
    )
    usage = impact["charged_through_measurement"]
    seconds = usage["seconds"]
    # Three development arms, two qualification arms and two verification arms.
    calls = 3 * (3 * 24 + 2 * 12 + 2 * 24)
    require(
        study["calls"] == study["maximum_calls"] == usage["compute_units"] == calls
        and usage["evaluations"] == 7
        and usage["tokens"] == usage["model_calls"] == usage["cost_usd"] == usage["memory_mb"] == 0
        and 0 < seconds <= clock["trial"] / NANO
        and impact["total_cost"] == seconds
        and not impact.get("cost_ratios")
        and impact["costs"] == dict(elapsed=seconds, reported=0, compute=0, other=0),
        "unreconciled investigation",
    )
    group_check(study["qualification"], 4)
    pair = impact["panels"]["mixed"]["baseline"]
    m = group_check(pair["comparison"], 8)
    # Only the reported per-request minimum is available. The group deltas put an upper bound on it.
    require(
        not pair["control_violations"]
        and int(pair["worst_gain"]) == pair["worst_gain"] <= min(m["deltas"]),
        "inconsistent request loss",
    )
    paid = Fraction(str(seconds)) * NANO
    lower = exact(m, "lower")
    projected = {
        k: float((HORIZON * exact(m, b) - paid) / NANO)
        for k, b in [("net", "mean"), ("lower", "lower"), ("upper", "upper")]
    }
    positive = HORIZON * lower > paid
    require(
        pair["projection"]
        == dict(
            uses=HORIZON, first_passing_use=first(paid, lower), clears_net=positive, **projected
        ),
        "invalid net or strict repayment horizon",
    )
    accepted = study["qualification"]["accepted"] and pair["comparison"]["accepted"] and positive
    require(
        accepted
        and impact["accepted"] is accepted
        and not impact["reasons"]
        and study["suggested"] == chosen
        and study["decision"] == "qualified",
        "inconsistent in-trial decision",
    )
    return dict(
        lower_ns=float(lower),
        mean_ns=m["mean"],
        worst_ns=pair["worst_gain"],
        first_billed=first(paid, lower),
        billed_s=seconds,
        host_s=clock["total"] / NANO,
        pilot_s=pilot / NANO,
        minimum=chosen["route"]["minimum"],
    )


@cache
def commitments(start: int, sizes: tuple[int, ...]) -> tuple[str, str]:
    """Generate the orders again. An independent signed tally replaces the SQL witness."""
    requests = []
    answers = []
    for i in range(12):
        source = start + i
        stream = random.Random(source)
        stock = [(stream.randrange(100), stream.randrange(-7, 13)) for _ in range(480)]
        extension = random.Random(20000 + source)
        keys = [stream.randrange(108) for _ in range(72)] + [
            extension.randrange(108) for _ in range(24)
        ]
        wanted = keys[: sizes[i % len(sizes)]]
        requests.append((source, stock, wanted))
        totals: Counter[int] = Counter()
        for item, delta in stock:
            totals[item] += delta
        answers.append([totals[k] for k in wanted])
    return digest(requests), digest(answers)


def block(
    entry: Row, start: int, sizes: tuple[int, ...], minimum: int
) -> tuple[dict[str, Fraction], int]:
    arms = [*CONTROLS, *PATHS]
    random.Random(start).shuffle(arms)
    require(
        entry["first"] == start
        and entry["order"] == arms
        and (entry["inputs"], entry["answers"]) == commitments(start, sizes),
        "wrong panel order, inputs or answers",
    )
    lengths = sizes * (12 // len(sizes))
    route = "".join("i" if minimum <= v <= 72 else "s" for v in lengths)
    expected = {
        "scan": "s" * 12,
        "index": "i" * 12,
        "hand": "".join("i" if v >= 5 else "s" for v in lengths),
        **dict.fromkeys(PATHS, route),
    }
    require(
        entry["methods"] == expected and set(entry["ns"]) == set(arms),
        "inconsistent serving methods",
    )
    medians = {}
    total = 0
    for arm, ns in entry["ns"].items():
        require(
            len(ns) == 6 and all(type(x) is int and x > 0 for x in ns), "missing arm or duration"
        )
        medians[arm] = Fraction(sum(sorted(ns)[2:4]), 24)
        total += sum(ns)
    return medians, total


def prices(lower: Fraction, clock: dict[str, int]) -> Row:
    return {
        label: dict(
            first_use=first(Fraction(amount), lower),
            net_lower_s=float((HORIZON * lower - amount) / NANO),
            clears=HORIZON * lower > amount,
        )
        for label, amount in clock.items()
    }


def panel(blocks: list[Row], name: str, offset: int, minimum: int, clock: dict[str, int]) -> Row:
    require(len(blocks) == 12, "incomplete panel")
    medians = []
    time = 0
    for i, entry in enumerate(blocks):
        arms, ns = block(entry, 6000 + 12 * (12 * offset + i), MIXES[name], minimum)
        medians.append(arms)
        time += ns
    times = {key: float(sum(record[key] for record in medians) / 12) for key in (*CONTROLS, *PATHS)}
    comparisons = {}
    for path in PATHS:
        estimates = {}
        for baseline in CONTROLS:
            xs = [record[baseline] - record[path] for record in medians]
            summary = paired(xs, 0.05 / CONTRASTS)
            estimates[baseline] = {
                **summary,
                "cost": prices(Fraction(str(summary["lower"])), clock),
            }
        gates = {
            key: all(row["cost"][key]["clears"] for row in estimates.values()) for key in clock
        }
        comparisons[path] = dict(against=estimates, clears_all=gates)
    return dict(timed_ns=time, per_request_ns=times, decisions=comparisons)


def verify(doc: Row | None = None) -> Row:
    distribution()
    if doc is None:
        doc = read()
    require(
        doc["schema"] == "librsi.study.serving/v1"
        and doc["revision"] == pack.COMMIT
        and doc["source"] == pack.SOURCE
        and doc["wheel"] == pack.WHEEL
        and doc["scripts"]
        == {p: sha((pack.ROOT / p).read_bytes()) for p in (*pack.SCRIPTS, pack.DRIVER)},
        "different protocol or build",
    )
    require(doc["runs"].keys() == pack.VERSIONS.keys(), "incomplete platform set")
    results = {}
    previous = None
    for tag, version in pack.VERSIONS.items():
        run = doc["runs"][tag]
        installation(run, tag, doc["scripts"])
        require(previous is None or previous <= run["start"], "overlapping trials")
        previous = run["finish"]
        orders = run["orders"]
        pilot = orders["elapsed_ns"]
        study = orders["study"]
        decision = native(study, pilot)
        host = study["elapsed_ns"]["total"]
        require(orders["panels"].keys() == MIXES.keys(), "different serving panels")
        clock = dict(operating=0, host=host, pilot=pilot)
        reports = {
            name: panel(orders["panels"][name], name, pos, decision["minimum"], clock)
            for pos, name in enumerate(MIXES)
        }
        require(
            host + sum(p["timed_ns"] for p in reports.values()) < pilot,
            "serving work exceeds pilot clock",
        )
        results[version] = dict(native=decision, panels=reports)
    return results


def table(results: Row) -> str:
    """Round display values only after the strict repayment test."""
    labels = ("operating", "host", "pilot")
    lines = [
        "python,mix,path,direct,n,wins,ties,losses,mean_ns,lower_ns,upper_ns,"
        + ",".join(f"{k}_first_use,{k}_net_lower_s" for k in labels)
    ]
    for version, report in results.items():
        for mix, p in report["panels"].items():
            for path, c in p["decisions"].items():
                for direct, r in c["against"].items():
                    row = [
                        version,
                        mix,
                        path,
                        direct,
                        *(str(r[k]) for k in ("n", "wins", "ties", "losses")),
                        *(f"{r[k]:.3f}" for k in ("mean", "lower", "upper")),
                    ]
                    for label in labels:
                        effect = r["cost"][label]
                        row.extend([str(effect["first_use"] or ""), f"{effect['net_lower_s']:.6f}"])
                    lines.append(",".join(row))
    require(len(lines) == 1 + CONTRASTS, "missing contrast")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--table", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = cli.parse_args()
    report = verify()
    if args.table:
        print(table(report), end="")
    elif args.check:
        require(table(report).encode() == (HERE / "results.csv").read_bytes(), "changed table")
        print(f"Verified {CONTRASTS} serving comparisons on {len(report)} installations")
    else:
        print(json.dumps(report, indent=2, allow_nan=False))
