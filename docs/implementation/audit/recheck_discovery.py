"""Independently reconcile the two historical discovery archives offline.

Run with --check to compare the output with evidence/discovery.json.
This reads original observations. It never loads an optimizer, contacts a
provider, trains a model, executes a candidate or imports the benchmark code.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import fmean, median, stdev
from typing import Any

from scipy.stats import t  # type: ignore[import-untyped]

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE / "evidence" / "discovery.json"
ARCHIVES = {
    "benchmarks/discovery": "3090b8853a4042e9250e6371e56eee3de9aed065df00e1a19a5465ba1483d45d",
    "implementation/discovery-regression": "56d7e627f33a2d87e0f882e69b9dde466c2c2f319c9f1e0ffea271ea5a975ad7",
}
PROTOCOL = "3f2ca9992514aa9f3b76b42bef794beabb09b90fdf83ea3a0d1052d4ecd582a6"
DOMAINS = {"math", "ml", "llm", "software", "retrieval", "operations", "self"}
PHASES = ("qualification", "replication")
ALPHA = 0.05 / 18
SECONDARY = ALPHA / (13 * 8)
PRICE = 0.01
type Row = dict[str, Any]
type Key = tuple[str, int]
type Scores = dict[Key, float]
type Arm = dict[Key, Row]


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def same(a: float, b: float) -> None:
    require(math.isclose(a, b, abs_tol=1e-10, rel_tol=1e-10), f"Expected {a!r}, found {b!r}")


def digest(record: Any) -> str:
    data = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


def omit(row: Row, *keys: str) -> Row:
    return {k: v for k, v in row.items() if k not in keys}


def read(path: Path) -> Row:
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def schedule(details: Row, job: Row) -> float:
    """Rebuild chronological job and machine timelines independently of row order."""
    jobs: dict[int, list[tuple[int, int, int]]] = defaultdict(list)
    machines: dict[int, list[tuple[int, int, int]]] = defaultdict(list)
    for i, m, start, end in details["schedule"]:
        require(all(type(x) is int and x >= 0 for x in (i, m, start, end)), "Invalid operation")
        require(start < end, "Nonpositive duration")
        jobs[i].append((start, end, m))
        machines[m].append((start, end, i))
    require(set(jobs) == set(range(len(job["machines_matrix"]))), "Missing job")
    for i, work in jobs.items():
        ordered = sorted(work)
        require([m for _, _, m in ordered] == job["machines_matrix"][i], "Incorrect route")
        require([b - a for a, b, _ in ordered] == job["duration_matrix"][i], "Wrong duration")
    for resource in [*jobs.values(), *machines.values()]:
        intervals = sorted((step[0], step[1]) for step in resource)
        require(
            all(a[1] <= b[0] for a, b in zip(intervals, intervals[1:], strict=False)), "Overlap"
        )
    end = max(b for workday in machines.values() for _, b, _ in workday)
    bound = job["metadata"]["lower_bound"]
    require(end == details["objective"] and 0 < bound == details["lower_bound"] <= end, "Bad bound")
    require(0 < details["solution_ns"] <= 250_000_000, "Deadline exceeded")
    same(end / bound - 1, details["relative_gap"])
    return bound / end


def score(row: Row, domain: str, jobs: Row) -> float:
    """Use primitive outcomes or timing samples. Retain unsuccessful attempts at zero."""
    if row["status"] != "ok":
        require(row["status"] in {"failed", "invalid", "timeout"}, "Unknown outcome")
        return 0
    m = row["details"]
    if domain == "operations":
        return schedule(m, jobs[row["entity"]])
    if domain in {"math", "software"}:
        times = m["samples_ns"]
        require(len(times) >= 5 and min(times) > 0, "Invalid repeated timings")
        if domain == "math":
            require(
                0 <= m["ulp"] <= m["tolerance"] and m["scalar_operations"] == 128, "Invalid kernel"
            )
            return 5000 / (5000 + median(times))
        same(1e9 / median(times), m["throughput"])
        require(m["peak_python_bytes"] >= 0, "Bad memory measurement")
        return 300 / (300 + median(times))
    if domain == "llm":
        require(
            m["provider"] == "local-fit" and m["tokens"] > 0 and m["latency_ns"] > 0,
            "Missing local inference",
        )
        require(m["calls"] == 1 + int(m["escalated"]), "Incomplete call count")
        return int(m["predicted"] == m["expected"] and not m["tool_failure"])
    if domain == "ml":
        ps, y = m["probabilities"], m["actual"]
        same(sum(ps), 1)
        require(min(ps) >= 0 and 0 <= y < len(ps), "Invalid class probabilities")
        require(
            max(ps) == m["confidence"] and (ps.index(max(ps)) == y) == m["correct"],
            "Prediction mismatch",
        )
        return 1 - sum((int(i == y) - p) ** 2 for i, p in enumerate(ps)) / 2
    if domain == "retrieval":
        truth = set(m["judgments"])
        ranking = m["ranking"][:10]
        require(
            len(set(ranking)) == len(ranking) and row["entity"] not in ranking, "Invalid ranking"
        )
        hits = [i for i, item in enumerate(ranking) if item in truth]
        same(len(hits) / len(truth), m["recall"])
        require(m["no_hit"] == (not hits), "Missing no-hit query")
        ideal = sum(1 / math.log2(i + 2) for i in range(min(10, len(truth))))
        return sum(1 / math.log2(i + 2) for i in hits) / ideal
    require(domain == "self", "Unknown domain")
    generations = m["generations"]
    require(len(generations) == 3, "Missing generation")
    for item in generations:
        require(
            item["verified_target"] == bool(item["passed"] and item["quality"]), "Invalid milestone"
        )
        expected = item["proposed"] if item["passed"] else "identity"
        require(
            item["retained"] == expected and 0 < item["gate_ns"] <= item["ns"], "Invalid retention"
        )
    return fmean(item["quality"] for item in generations)


def effect(deltas: Scores, expected: Row, groups: int, margin: float, alpha: float) -> Row:
    by_id: dict[str, list[float]] = defaultdict(list)
    for (entity, _), delta in deltas.items():
        by_id[entity].append(delta)
    values = [fmean(observations) for observations in by_id.values()]
    require(len(values) == groups == expected["n"], "Correlated seeds counted as groups")
    mean = fmean(values)
    radius = float(t.ppf(1 - alpha / 2, groups - 1)) * stdev(values) / math.sqrt(groups)
    lower, upper = mean - radius, mean + radius
    outcome = "insufficient evidence"
    if lower < upper:
        if lower > margin:
            outcome = "benefit"
        elif upper < -margin:
            outcome = "harm"
        elif -margin < lower and upper < margin:
            outcome = "practical equivalence"
    result = dict(mean=mean, lower=lower, upper=upper)
    for name, value in dict(
        **result,
        alpha=alpha,
        margin=margin,
        wins=sum(v > 0 for v in values),
        ties=values.count(0),
        losses=sum(v < 0 for v in values),
    ).items():
        same(value, expected[name])
    require(outcome == expected["outcome"], "Effect classification differs")
    return {**result, "outcome": outcome}


def hit(row: Row, threshold: float) -> int:
    if row["status"] != "ok" or row["score"] < threshold:
        return 0
    generations = row["details"].get("generations")
    return int(not generations or fmean(g["verified_target"] for g in generations) >= threshold)


def check_arm(rows: Arm, table: Row, setup: float, threshold: float) -> None:
    n = len(rows)
    hits = sum(hit(r, threshold) for r in rows.values())
    duration = sum(r["ns"] for r in rows.values()) * 1e-9
    quality = fmean(r["score"] for r in rows.values())
    same(quality, table["quality"])
    same(setup, table["setup_seconds"])
    same(duration, table["serving_seconds"])
    same(hits / n, table["target_success"])
    require(hits == table["hit_count"] == n - table["censored"], "Incorrect censoring")
    require(sum(r["status"] != "ok" for r in rows.values()) == table["failed"], "Dropped failure")
    if hits:
        same((duration + setup) / hits, table["seconds_per_hit"])
        successful = [r["ns"] for r in rows.values() if hit(r, threshold)]
        same(setup + 1e-9 * fmean(successful), table["mean_hit_seconds"])
    else:
        require(table["seconds_per_hit"] is None and table["mean_hit_seconds"] is None, "No hits")
    for horizon in (1, 32, 512):
        same(quality - PRICE * (setup / horizon + duration / n), table["net"][str(horizon)])
    timings = sorted(r["ns"] for r in rows.values())
    same(timings[math.ceil(n * 0.95) - 1], table["measures"]["latency_p95_ns"])
    timeouts = sum(r["status"] == "timeout" for r in rows.values())
    require(timeouts == table["measures"]["timeouts"], "Incorrect timeout count")


def contrast(left: Arm, right: Arm, report: Row, delta: float, design: Row, primary: bool) -> Row:
    require(left.keys() == right.keys(), "Unmatched observation")
    groups, threshold = design["groups"], design["target"]
    quality = {k: r["score"] - right[k]["score"] for k, r in left.items()}
    target = {k: float(hit(r, threshold) - hit(right[k], threshold)) for k, r in left.items()}
    marginal = {k: q - PRICE * (left[k]["ns"] - right[k]["ns"]) * 1e-9 for k, q in quality.items()}
    require(
        list(target.values()).count(1) == report["new_hits"]
        and list(target.values()).count(-1) == report["lost_hits"],
        "Target counts differ",
    )
    regressions = sum(r["status"] != "ok" and right[k]["status"] == "ok" for k, r in left.items())
    require(regressions == report["protected_failures"], "Regression count differs")
    measured = effect(
        quality, report["effect"], groups, design["margin"], ALPHA if primary else SECONDARY
    )
    effect(target, report["target_effect"], groups, 0, SECONDARY)
    variable = effect(marginal, report["marginal_net"], groups, 0, SECONDARY)
    same(delta, report["setup_delta_seconds"])
    for key, net in report["net"].items():
        for field in ("mean", "lower", "upper"):
            same(variable[field] - PRICE * delta / int(key), net[field])
    lo, hi = variable["lower"], variable["upper"]
    horizon = max(1, math.floor(PRICE * delta / lo) + 1) if 0 < lo < hi else None
    require(horizon == report["supported_crossover"], "Break-even horizon differs")
    if design["domain"] == "self":
        for stage, index in (("early", 0), ("late", -1)):

            def generation(row: Row, i: int = index) -> float:
                return row["details"]["generations"][i]["quality"] if row["status"] == "ok" else 0

            changes = {k: generation(left[k]) - generation(right[k]) for k in left}
            effect(changes, report[stage], groups, design["margin"], SECONDARY)
    return {**measured, "supported_crossover": horizon}


def reconcile_domain(
    path: Path, domain: str, summary: Row, plan: Row, jobs: Row, counts: Counter[str]
) -> Row:
    raw = read(path / f"{domain}.json.gz")
    retained = summary["domains"][domain]
    design = plan["domain"]
    locks = read(path / f"{domain}.lock.json")
    root = digest(omit(plan, "root", "power", "low_power", "exploratory"))
    require(raw["study"] == retained["study"] == plan["root"] == root, "Changed study identity")
    require(
        raw["execution"] == summary["execution"] and raw["domain"] == domain,
        "Substituted execution",
    )
    require(
        set(raw["arms"]) == set(plan["arms"]) == set(retained["invoices"]) == set(locks),
        "Incomplete arms",
    )
    require(raw["locked"] == digest(locks), "Altered selection lock")
    target, control = ("learner", "adaptive") if domain == "self" else ("discovery", "expert")
    panels: dict[tuple[str, str], dict[str, Arm]] = defaultdict(lambda: defaultdict(dict))
    setup: dict[str, float] = {}
    charge: dict[str, int] = {}
    for name, actor in raw["arms"].items():
        selection = actor["selection"]
        require(
            locks[name] == selection["root"] == digest(omit(selection, "root")), "Invalid selection"
        )
        require(selection["prepared"] == digest(actor["preparation"]), "Missing setup")
        attempts = actor["attempts"]
        charge[name] = sum(r["ns"] for r in attempts)
        history = actor["preparation"].get("history", [])
        require(actor["limits"] == plan["caps"], "Changed limits")
        require(
            actor["calls"] == len(attempts)
            and len(attempts) + len(history) <= plan["caps"]["calls"],
            "Call mismatch",
        )
        require(charge[name] == actor["ns"] <= plan["caps"]["seconds"] * 1e9, "Timing mismatch")
        setup[name] = sum(r["ns"] for r in attempts if r["phase"] not in PHASES) * 1e-9
        invoice = retained["invoices"][name]
        same(charge[name] * 1e-9, invoice["total_seconds"])
        same(sum(r["usage"]["elapsed_ns"] for r in history) * 1e-9, invoice["historical_seconds"])
        require(
            invoice["technical_failures"] == sum(r["status"] != "ok" for r in attempts),
            "Dropped failure",
        )
        rejected = sum(
            not r["qualified"] for r in selection.get("rounds", []) if r["method"] != "probe"
        )
        require(
            invoice["qualification_failures"] == rejected
            and invoice["declined"] == selection["declined"],
            "Changed qualification",
        )
        counts["arms"] += 1
        counts["attempts"] += len(attempts)
        ids: dict[str, list[Key]] = defaultdict(list)
        for row in attempts:
            require(
                row["receipt"] == digest(omit(row, "receipt"))
                and row["arm"] == name
                and row["ns"] > 0,
                "Bad receipt",
            )
            phase = row["phase"]
            if phase in {"setup", "selection", "teardown"}:
                continue
            same(score(row, domain, jobs), row["score"])
            if phase not in PHASES:
                continue
            key = (row["entity"], row["seed"])
            ids[phase].append(key)
            sample = panels[(phase, row["details"].get("regime", "all"))][name]
            require(
                row["method"] == actor["selected"] and key not in sample,
                "Changed method or duplicate work",
            )
            sample[key] = row
            counts["held_out"] += 1
            counts["held_out_failures"] += int(row["status"] != "ok")
        seen: set[str] = set()
        for phase in PHASES:
            entities = list(dict.fromkeys(k for k, _ in ids[phase]))
            require(
                digest(entities) == plan["panels"][phase]["sha256"]
                and not seen.intersection(entities),
                "Changed or reused cohort",
            )
            seen.update(entities)
            require(
                [(e, s) for e in entities for s in design["seeds"]] == ids[phase],
                "Incomplete seed assignment",
            )
    output: Row = {}
    for (phase, regime), arms in panels.items():
        panel = retained["panels"][phase][regime]
        require(
            arms.keys() == locks.keys() and panel["comparisons"].keys() == arms.keys() - {target},
            "Unmatched contrasts",
        )
        for name, rows in arms.items():
            require(len(rows) == design["groups"] * len(design["seeds"]), "Panel size mismatch")
            check_arm(rows, panel["arms"][name], setup[name], design["target"])
            counts["arm_panels"] += 1
            if name == target:
                continue
            counts["contrasts"] += 1
            report = panel["comparisons"][name]
            observed = contrast(
                arms[target], rows, report, setup[target] - setup[name], design, name == control
            )
            if name == control:
                require(panel["primary"] == report["effect"], "Primary comparison differs")
                counts["primary"] += 1
                output[f"{phase}/{regime}"] = {
                    k: round(v, 9) if isinstance(v, float) else v for k, v in observed.items()
                }
        if domain == "retrieval":
            interaction = {
                k: arms[target][k]["score"]
                - arms["without_diagnosis"][k]["score"]
                - arms["without_invention"][k]["score"]
                + arms["without_diagnosis_invention"][k]["score"]
                for k in arms[target]
            }
            effect(interaction, panel["interaction"], design["groups"], design["margin"], SECONDARY)
    return dict(
        target=target,
        comparator=control,
        retained={k: v["selected"] for k, v in raw["arms"].items()},
        declined=raw["arms"][target]["selection"]["declined"],
        billed_nanoseconds=charge,
        primary=output,
    )


def recheck() -> Row:
    result: Row = {}
    for folder, expected in ARCHIVES.items():
        path = HERE.parents[1] / folder
        require(
            sha256((path / "manifest.json").read_bytes()).hexdigest() == expected,
            "Unrecognized archive",
        )
        manifest = read(path / "manifest.json")
        actual = {
            p.relative_to(path).as_posix(): sha256(p.read_bytes()).hexdigest()
            for p in path.rglob("*")
            if p.is_file() and p != path / "manifest.json"
        }
        require(manifest == actual, "Archive members differ")
        summary, protocol, frozen = (
            read(path / name) for name in ("summary.json", "protocol.json", "frozen.json")
        )
        require(
            digest(omit(protocol, "root"))
            == protocol["root"]
            == summary["protocol"]
            == frozen["protocol"]
            == PROTOCOL,
            "Changed design",
        )
        require(
            digest(omit(frozen, "root")) == frozen["root"] == summary["execution"],
            "Execution differs",
        )
        require(
            digest(frozen["sources"]) == frozen["release"] == summary["release"],
            "Different release",
        )
        require(set(summary["domains"]) == set(protocol["studies"]) == DOMAINS, "Missing workload")
        require(
            summary["field"] == "not-run" and not frozen["unavailable"],
            "Unrecognized evidence scope",
        )
        jobs = read(path / "inputs/jobshop.json.gz")
        counts: Counter[str] = Counter()
        domains = {
            name: reconcile_domain(path, name, summary, plan, jobs, counts)
            for name, plan in protocol["studies"].items()
        }
        require(counts["primary"] == 18, "Expected all 18 primary comparisons")
        result[folder] = dict(
            manifest_sha256=expected,
            source_root=frozen["release"],
            scope=frozen["scope"],
            counts=dict(counts),
            domains=domains,
        )
    return dict(
        protocol=PROTOCOL,
        method="Paired differences by entity after averaging seeds. Two-sided Student intervals use family alpha 0.05 across 18 primary comparisons. Displayed values are rounded to nine decimal places.",
        limits="These are historical local workloads. The regression archive reuses the registered panels. Reconciliation checks records and arithmetic. It cannot attest to external execution, field effects or performance of the current release.",
        interpretation="Operations retained the incumbent against beam search. Software selected the same cache as adaptive search. All retrieval ablations kept the base. The declined learner matched adaptive search in each regime.",
        archives=result,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare with retained audit output")
    args = parser.parse_args()
    result = recheck()
    if args.check:
        require(read(EVIDENCE) == result, "Audit output differs")
        for folder, archive in result["archives"].items():
            totals = archive["counts"]
            print(
                f"Verified {totals['attempts']} attempts and {totals['contrasts']} paired comparisons in {folder}"
            )
    else:
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
