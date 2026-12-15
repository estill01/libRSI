"""Check recorded dispatch witnesses, setup and conditional effects with no library imports."""

from __future__ import annotations

import gzip
import hashlib
import itertools
import json
import math
from fractions import Fraction
from functools import cache
from pathlib import Path
from statistics import fmean, stdev
from typing import Any

type Row = dict[str, Any]
HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
SOURCE = "e08b92d2bccd2490ca2086a36f429b6a85b3100532fc4f58bfa4a51c18f49ef8"
TARGET = "7b73a52af5458e04c17e950bc1491203321ecfac9a7a946ab5a11d4f13bc7a0a"
REPORT = "845586abc2d3a3eb6cbb3301415dc5616e7327687fef23441563bf3bb33384d5"
RUNNER = "50d31c7815cae6836156816c0c5da986baaf76f34bb62b45d12c5ab49fa37914"
DATA = "17d12fcb317057188a00deab413b2b321b0ab2d9b2526ae8c9676e33b6b4d0a4"
METHODS = tuple(
    f"{m}-{r}"
    for m in ("ready", "conflict")
    for r in ("long", "work", "steps", "waiting", "tail", "fraction", "load")
)
EXPERT = [
    f"{mode}-{rank}" for rank in ("work", "steps", "tail", "load") for mode in ("conflict", "ready")
]
ARMS = ["recursive", "original", "reinvest", "expert_deep", "one", "expert", "memory"]


def require(ok: object, problem: str) -> None:
    if not ok:
        raise ValueError(problem)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def file(path: Path, expected: str) -> bytes:
    data = path.read_bytes()
    require(sha(data) == expected, f"Changed {path.name}")
    return data


def near(measured: float, expected: float) -> None:
    require(
        type(measured) in (float, int)
        and math.isclose(measured, expected, rel_tol=1e-9, abs_tol=1e-9),
        f"Mismatch {measured!r} vs {expected!r}",
    )


def schedule(job: Row, order: bytes, method: str) -> int:
    """Recover every eligible choice using exact priorities. Verify the submitted witness."""
    machines, times = job["machines_matrix"], job["duration_matrix"]
    n, width = len(times), len(times[0])
    require(len(order) == n * width and method in (*METHODS, "ready-short"), "Bad schedule")
    mode, kind = method.split("-")
    tails = [[sum(row[i:]) for i in range(width)] for row in times]
    positions = [0] * n
    release = [0] * n
    free = [0] * width
    backlog = [0] * width
    for route, row in zip(machines, times, strict=True):
        for m, length in zip(route, row, strict=True):
            backlog[m] += length
    active = set(range(n))
    for chosen in order:
        require(chosen in active, "Excess job or invalid identity")
        starts = {i: max(free[machines[i][positions[i]]], release[i]) for i in active}
        if mode == "conflict":
            limit, _, _, machine = min(
                (when + times[i][positions[i]], when, i, machines[i][positions[i]])
                for i, when in starts.items()
            )
            choices = [
                i
                for i, when in starts.items()
                if when < limit and machines[i][positions[i]] == machine
            ]
        else:
            limit = min(starts.values())
            choices = [i for i in active if starts[i] == limit]

        def priority(i: int, starts: dict[int, int] = starts) -> tuple[int | Fraction, int, int]:
            k = positions[i]
            length = times[i][k]
            residual = tails[i][k]
            priority: int | Fraction
            if kind == "steps":
                priority = -(width - k)
            elif kind == "work":
                priority = -residual
            elif kind == "tail":
                priority = -(residual - length)
            elif kind == "load":
                priority = -backlog[machines[i][k + 1]] if k + 1 < width else 0
            elif kind == "waiting":
                priority = release[i]
            elif kind == "fraction":
                priority = Fraction(length, residual)
            else:
                priority = length if kind == "short" else -length
            return priority, starts[i], i

        require(chosen == min(choices, key=priority), "Wrong dispatch order")
        k = positions[chosen]
        m = machines[chosen][k]
        length = times[chosen][k]
        start = starts[chosen]
        require(start >= free[m] and start >= release[chosen] and length > 0, "Infeasible schedule")
        release[chosen] = free[m] = start + length
        backlog[m] -= length
        positions[chosen] += 1
        if k + 1 == width:
            active.remove(chosen)
    require(not active and not any(backlog), "Incomplete schedule")
    span = max(free)
    require(0 < job["metadata"]["lower_bound"] <= span, "Lower bound contradiction")
    return span


@cache
def critical(n: int, alpha: float) -> float:
    """Independent Student quantile by integration of cos(theta) to an even power."""
    require(n in {10, 50}, "Unplanned sample size")

    def area(theta: float) -> float:
        total = theta
        for power in range(2, n, 2):
            total = ((power - 1) * total + math.sin(theta) * math.cos(theta) ** (power - 1)) / power
        return total

    lo, hi = 0.0, math.pi / 2
    cutoff = area(hi) * (1 - alpha)
    for _ in range(64):
        mid = (lo + hi) / 2
        if area(mid) < cutoff:
            lo = mid
        else:
            hi = mid
    return math.sqrt(n - 1) * math.tan((lo + hi) / 2)


def effect(row: Row, values: list[float], alpha: float) -> None:
    require(row["method"] == "student" and row["n"] == len(values), "Effect size")
    near(row["alpha"], alpha)
    center = fmean(values)
    half = critical(len(values), alpha) * stdev(values) / math.sqrt(len(values))
    for key, quantity in (("mean", center), ("lower", center - half), ("upper", center + half)):
        if key in row.get("ratios", {}):
            require(float(Fraction(*row["ratios"][key])) == row[key], "Mismatched fraction")
        near(row[key], quantity)
    require(
        (row["wins"], row["ties"], row["losses"])
        == (sum(v > 0 for v in values), sum(v == 0 for v in values), sum(v < 0 for v in values)),
        "Sign count",
    )


def check_group(problems: Row, jobs: Row, roster: list[str], menus: Row) -> tuple[int, int, int]:
    """Check all schedules and durations, deduplicating only identical witnesses."""
    require(set(jobs) == set(roster), "Changed instance roster")
    schedules = distinct = operations = 0
    for name, job in jobs.items():
        data = problems[name]
        seen: dict[str, tuple[str, int]] = {}
        calls = [job["baseline"]]
        require(calls[0]["rule"] == "ready-short", "Changed baseline")
        require(job["arms"].keys() == menus.keys(), "Different controls")
        for key, arm in job["arms"].items():
            ordered = [c["rule"] for c in arm["calls"]]
            menu = menus[key]
            if isinstance(menu, int):
                require(
                    len(set(ordered)) == len(ordered) == menu and set(ordered) <= set(METHODS),
                    "Adaptive control allowance",
                )
            else:
                require(list(menu) == ordered, "Changed fixed portfolio")
            require(
                all(
                    arm[meter] >= sum(c[meter] for c in arm["calls"])
                    for meter in ("cpu_ns", "wall_ns")
                ),
                "Search time missing",
            )
            near(arm["score"], max([calls[0]["score"]] + [x["score"] for x in arm["calls"]]))
            calls.extend(arm["calls"])
        for row in calls:
            require(row["cpu_ns"] > 0 and row["wall_ns"] > 0, "Unmeasured schedule")
            rule, order = row["rule"], row["order"]
            if rule not in seen:
                seen[rule] = (order, schedule(data, bytes.fromhex(order), rule))
                distinct += 1
            require(seen[rule] == (order, row["makespan"]), "Inconsistent schedule")
            near(row["score"], 100 * data["metadata"]["lower_bound"] / row["makespan"])
            schedules += 1
            operations += len(order) // 2
    return schedules, distinct, operations


def gates(source: Row) -> bool:
    """Select the best two individual rules and the best pair independently."""
    dev = source["development"].values()
    matrix = [
        {
            r["rule"]: max(case["baseline"]["score"], r["score"])
            for r in case["arms"]["matrix"]["calls"]
        }
        for case in dev
    ]
    means = {r: fmean(j[r] for j in matrix) for r in METHODS}
    leading = sorted(METHODS, key=lambda k: -means[k])[:2]
    order = source["order"]
    require(order["memory"] == leading, "Changed memory rule")
    scores = {
        a + "+" + b: fmean(max(j[a], j[b]) for j in matrix)
        for a, b in itertools.combinations(METHODS, 2)
    }
    require(len(order["table"]) == len(scores) == 91, "Incomplete portfolio search")
    for row, name in zip(order["table"], scores, strict=True):
        require(row["pair"] == name, "Pair order")
        near(row["score"], scores[name])
    require(order["proposal"] == max(scores, key=scores.__getitem__).split("+"), "Changed proposal")
    decisions = []
    for group in ("qualification", "confirmation"):
        for arm in ("original", "expert", "memory"):
            values = [
                case["arms"]["proposal"]["score"] - case["arms"][arm]["score"]
                for case in source[group].values()
            ]
            row = source["gates"][group][arm]
            effect(row, values, 0.01 / 6)
            decisions.append(row["lower"] > 0)
    require(source["qualified"] is all(decisions), "Changed decision")
    return all(decisions)


def observations() -> tuple[Row, Row, Row, Row, Row]:
    file(HERE / "collect.py", RUNNER)
    file(HERE / "estimate.py", "ab60a3b78f4cdd7e05f56623a73544504e40eae1091115021a734376795b6995")
    file(HERE / "protocol.md", "f30a3fe7a22aca3daf76bd1fc0de3d2b7eee334da6a20eee8ca26681cd1bdef4")
    source, target = (
        json.loads(gzip.decompress(file(EVIDENCE / f"dispatch-{phase}-1a9b21a.json.gz", pin)))
        for phase, pin in (("source", SOURCE), ("target", TARGET))
    )
    report = json.loads(file(EVIDENCE / "dispatch-report-1a9b21a.json", REPORT))
    require((report["source"], report["target"]) == (SOURCE, TARGET), "Unbound summaries")
    raw = gzip.decompress(
        (HERE.parents[2] / "benchmarks/discovery/inputs/jobshop.json.gz").read_bytes()
    )
    require(sha(raw) == DATA, "Data drift")
    jobs = json.loads(raw)
    ids = sorted(jobs, key=lambda s: sha(f"selector-1/{s}".encode()))
    big = [k for k in ids if sum(map(len, jobs[k]["machines_matrix"])) > 480]
    small = [k for k in ids if k not in big]
    require(len(big) == 50 and len(small) == 112, "Different population")
    groups = dict(
        development=small[:8], qualification=small[8:18], confirmation=small[18:28], terminal=big
    )
    for phase in (source, target):
        p = phase["provenance"]
        require(
            p["program"] == RUNNER
            and p["groups"] == groups
            and p["data"] == DATA
            and p["rules"] == list(METHODS)
            and p["expert"] == EXPERT,
            "Registration mismatch",
        )
        require(
            (p["python"], p["library"], p["system"]) == ("3.12.14", "0.3.0", "Linux"),
            "Different environment",
        )
    require(target["provenance"]["source"] == SOURCE, "Different source")
    return source, target, report, jobs, groups


def verify_schedules(source: Row, target: Row, jobs: Row, groups: Row) -> tuple[int, int, int]:
    direct = dict(
        proposal=source["order"]["proposal"],
        memory=source["order"]["memory"],
        original=2,
        expert=EXPERT[:2],
    )
    cases = [check_group(jobs, source["development"], groups["development"], dict(matrix=METHODS))]
    for label in ("qualification", "confirmation"):
        cases.append(check_group(jobs, source[label], groups[label], direct))
    require(
        sum(x[0] for x in cases) == source["evaluations"] == 300 and source["compute_units"] == 91,
        "Changed setup bill",
    )
    terminal = dict(
        **direct, one=EXPERT[:1], direct3=3, direct8=8, expert3=EXPERT[:3], expert8=EXPERT
    )
    cases.append(check_group(jobs, target["terminal"], groups["terminal"], terminal))
    require(cases[-1][0] == target["evaluations"] == 1600, "Changed terminal bill")
    return (sum(c[0] for c in cases), sum(c[1] for c in cases), sum(c[2] for c in cases))


def contrasts(source: Row, target: Row, report: Row) -> Row:
    """Independently price CPU, stress, every contrast and the cost of acquiring history."""
    require(
        report["settings"] == 24 and report["price"] == 0.1 and report["replay"] == 0.001,
        "Changed prices or multiplicity",
    )
    require(
        report["qualified"] is gates(source)
        and report["order"] == source["order"]["proposal"]
        and report["memory"] == source["order"]["memory"],
        "Policy differs from training",
    )
    development = source["development"].values()
    dev_ns = (
        sum(case["arms"]["matrix"]["cpu_ns"] + case["baseline"]["cpu_ns"] for case in development)
        + source["order"]["memory_timer"]["cpu_ns"]
    )
    # Charge the same physical development calls to the simpler rule as a sensitivity.
    memory_cost = 120 / 10 + dev_ns / 1e9
    rows = target["terminal"]
    cohorts: dict[str, list[str]] = {
        "all": sorted(rows),
        "swv11-20": [f"swv{i}" for i in range(11, 21)],
    }
    for start in (41, 51, 61, 71):
        cohorts[f"ta{start}-{start + 9}"] = [f"ta{i}" for i in range(start, start + 10)]
    require(set(report["reports"]) == {"challenger", "screened"}, "Missing decision")
    sensitivity: Row = {}
    for view, panels in report["reports"].items():
        require(set(panels) == {"50", "300"}, "Missing horizon")
        for label, groups in panels.items():
            horizon = int(label)
            allowance = 2 + 300 // horizon
            keys = [
                "proposal" if view == "challenger" or source["qualified"] else "original",
                "original",
                f"direct{allowance}",
                f"expert{allowance}",
                "one",
                "expert",
                "memory",
            ]
            require(set(groups) == set(cohorts), "Missing protected cohort")
            for group, roster in cohorts.items():
                check = groups[group]
                pilot = check["pilot"]
                require(
                    pilot["scope"] == f"dispatch/{view}/{label}/{group}"
                    and pilot["streams"] == len(roster)
                    and pilot["jobs"] == 1
                    and pilot["violations"] == 0,
                    "Different scope",
                )
                paid: dict[str, list[float]] = {}
                stressed: dict[str, list[float]] = {}
                for arm, key in zip(ARMS, keys, strict=True):
                    setup = 300 // horizon if arm == "recursive" else 0
                    prior = (source["cpu_ns"] / 1e9 + 0.091) / horizon if setup else 0
                    spans = [rows[k]["arms"][key] for k in roster]
                    gross = [
                        entry["score"] - rows[k]["baseline"]["score"]
                        for k, entry in zip(roster, spans, strict=True)
                    ]
                    costs = [item["cpu_ns"] / 1e9 + prior for item in spans]
                    calls = setup + len(spans[0]["calls"])
                    adjusted = [
                        v - calls / 10 - charge for v, charge in zip(gross, costs, strict=True)
                    ]
                    higher = []
                    for job, value in zip(spans, gross, strict=True):
                        time = (
                            max(
                                job[k] + (source[k] / horizon if setup else 0)
                                for k in ("cpu_ns", "wall_ns")
                            )
                            / 1e9
                        )
                        higher.append(
                            value - 3 * (calls / 10 + time + (0.091 / horizon if setup else 0))
                        )
                    summary = check["means"][arm]
                    near(summary["gross"], fmean(gross))
                    near(summary["additional"], fmean(costs))
                    near(summary["evaluations"], calls * len(roster))
                    near(summary["net"], fmean(adjusted))
                    near(summary["stress"], fmean(higher))
                    paid[arm], stressed[arm] = adjusted, higher
                paid["unchanged"] = stressed["unchanged"] = [0.0] * len(roster)
                require(set(pilot["effects"]) == set(paid) - {"recursive"}, "Missing control")
                reasons = []
                for arm in (*ARMS[1:], "unchanged"):
                    results = pilot["effects"][arm]
                    delta = [a - b for a, b in zip(paid["recursive"], paid[arm], strict=True)]
                    effect(results, delta, 0.04 / 168)
                    risk = fmean(stressed["recursive"]) - fmean(stressed[arm])
                    near(results["stress"], risk)
                    if results["lower"] <= 0:
                        reasons.append("insufficient-net-gain/" + arm)
                    elif risk <= 0:
                        reasons.append("cost-risk/" + arm)
                    if view == "challenger" and group == "all" and arm == "memory":
                        sensitivity[label] = [
                            results[k] + memory_cost / horizon for k in ("mean", "lower", "upper")
                        ]
                require(pilot["reasons"] == reasons, "Missed veto")
    return dict(assessed=168, memory_acquisition=memory_cost, charged_history=sensitivity)


def main() -> None:
    source, target, report, jobs, groups = observations()
    attempts, distinct, operations = verify_schedules(source, target, jobs, groups)
    print(
        json.dumps(
            dict(
                attempts=attempts,
                distinct=distinct,
                operations=operations,
                **contrasts(source, target, report),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
