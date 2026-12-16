"""Evaluate frozen rankings on actual guide links in an ordinary host investigation.

Use an installed Python. Run --workspace once in a fresh directory. A separate
process can verify a downloaded JSON file with --check and the same public Git
history without a stored workspace, network connection or model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Mapping
from fractions import Fraction
from pathlib import Path
from typing import Any

from librsi.observatory import (
    Context,
    Investigation,
    Observatory,
    Outcome,
    record_comparison,
    verify_comparison,
    verify_export,
)
from librsi.observatory.contracts import canonical
from librsi.sessions import Criterion, Goal, Metric

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from docs.implementation.operations.retrieval import build, guide_inputs, rerank

HERE = Path(__file__).resolve().parent
VERSION = "guide-search-v1"
LIMITS = {"rankings": 1400, "model_calls": 0}
LABELS = {
    "baseline": "Term counts",
    "fixed_bm25": "BM25 with title bonus",
    "post_meta": "Later formula (diagnostic)",
    "ordinary": "First selected formula",
}
GOAL = Goal(
    (
        Criterion(
            Metric(
                "rr",
                "points",
                "maximize",
                "1 / rank if rank <= 5 else 0",
                "guide links",
                VERSION,
                "tf",
                bounds=(0.0, 1.0),
            ),
            target=0.01,
        ),
        Criterion(
            Metric(
                "first",
                "fraction",
                "maximize",
                "rank == 1",
                "guide links",
                VERSION,
                "tf",
                aggregation="rate",
            ),
            role="constraint",
            tolerance=0,
        ),
    )
)
METRICS = {"rr": "Mean reciprocal rank in the first five", "first": "Intended guide ranked first"}
type Record = dict[str, Any]
type Reports = dict[str, list[Record]]


def require(valid: object, message: str) -> None:
    if not valid:
        raise ValueError(message)


def grades(answers: Mapping[str, str], ranked: rerank.Rankings) -> dict[str, list[int]]:
    """Store ranks, using zero only for misses. Match every query explicitly."""
    require(ranked.keys() == LABELS.keys(), "Changed rule set")
    ranks = {}
    for arm, rows in ranked.items():
        require(list(rows) == list(answers), "Different query panel")
        values = []
        for q, docs in rows.items():
            require(len(set(docs)) == len(docs) == 5, "Missing or repeated results")
            values.append(docs.index(answers[q]) + 1 if answers[q] in docs else 0)
        ranks[arm] = values
    return ranks


def aggregates(answers: Mapping[str, str], ranked: rerank.Rankings) -> Record:
    ranks = grades(answers, ranked)
    credit = {k: [Fraction(1, n) if n else Fraction(0) for n in rows] for k, rows in ranks.items()}
    sums = {k: sum(scores, Fraction(0)) for k, scores in credit.items()}
    size = len(answers)
    info = {}
    for arm, raw in ranks.items():
        stats: Record = dict(
            ranks_then_misses=[raw.count(n) for n in (1, 2, 3, 4, 5, 0)],
            mean=str(sums[arm] / size),
            top_five_sha256=guide_inputs.digest(ranked[arm]),
        )
        if arm in ("ordinary", "post_meta"):
            tests = []
            for control in ("baseline", "fixed_bm25"):
                differences = [x - y for x, y in zip(credit[arm], credit[control], strict=True)]
                delta = (sums[arm] - sums[control]) / size
                first = raw.count(1) - ranks[control].count(1)
                gain = delta >= Fraction(1, 100) if control == "baseline" else delta > 0
                tests.append(
                    dict(
                        control=control,
                        mean_change=str(delta),
                        first_change=first,
                        wins=sum(x > 0 for x in differences),
                        ties=differences.count(Fraction(0)),
                        losses=sum(x < 0 for x in differences),
                        cleared=gain and first >= 0,
                    )
                )
            stats.update(comparisons=tests, passed=all(r["cleared"] for r in tests))
        info[arm] = stats
    return info


def metrics(answers: Mapping[str, str], ranked: rerank.Rankings) -> Reports:
    return {
        arm: [
            dict(_id=str(i), rr=1 / n if n else 0.0, first=int(n == 1))
            for i, n in enumerate(series, 1)
        ]
        for arm, series in grades(answers, ranked).items()
    }


def options(panel: str, arm: str, rows: Reports) -> Record:
    return dict(
        panel=panel,
        stage="qualification",
        reference=LABELS["baseline"],
        challenger=LABELS[arm],
        incumbent=rows["fixed_bm25"],
        active=LABELS["fixed_bm25"],
        census=True,
        alpha=GOAL.alpha / 4,
        public_metrics=METRICS,
    )


def conclusion(results: Record) -> Outcome:
    tests = [results[p]["ordinary"] for p in guide_inputs.PANELS]
    passed = all(t["passed"] for t in tests)
    comparisons = [t["comparisons"][1] for t in tests]
    changes = [float(Fraction(c["mean_change"])) for c in comparisons]
    # Compare each length separately. A different challenger remains diagnostic.
    return Outcome(
        "Investigate further" if passed else "Keep the title-aware control",
        f"The first formula changed mean reciprocal rank by {changes[0]:+.3f} on short labels and {changes[1]:+.3f} on longer labels against BM25 with a title bonus. "
        f"It passed {sum(int(t['passed']) for t in tests)} of two panels.",
        "review" if passed else "hold",
        "One revision of the guides. A link identifies an intended page. It cannot represent all useful answers or future users.",
        "Measure independent reader queries before considering a change.",
        baseline="Raw term counts. The study uses BM25 with title bonus as the incumbent.",
        observed="Four frozen rules. No new model calls. Both challengers share each panel's control rankings.",
        verified="Complete finite panels. Compare the saved rankings with the separate scalar checker.",
        approved="Measurement only",
        active="No deployment",
        source=VERSION,
        usage=LIMITS,
        evidence={"primary": "ordinary", "diagnostic": "post_meta", "results": results},
    )


def terms() -> Record:
    publication = build.compile_archive()
    formulas = {s["id"]: s["formula"] for s in publication["systems"]}
    require(formulas == rerank.FORMULAS, "Changed benchmark rules")
    return dict(
        formulas=formulas,
        contract=GOAL.root,
        inputs=guide_inputs.digest(json.loads(guide_inputs.PIN.read_bytes())),
        plan_sha256=hashlib.sha256((HERE / "guide-plan.md").read_bytes()).hexdigest(),
    )


def assess(ctx: Context) -> Outcome:
    ctx.emit(
        "stage",
        "Freeze the document and rule identities",
        "Exclude ambiguous links. Use the earlier model formulas unchanged. The later formula cannot change the decision.",
        evidence=terms(),
        source=VERSION,
    )
    # Import only the existing public example in the producer process.
    examples = guide_inputs.ROOT / "examples"
    sys.path.insert(0, str(examples))
    try:
        from llm_search import FormulaIndex
    finally:
        sys.path.pop(0)
    pages, panels = guide_inputs.frozen()
    index = FormulaIndex([dict(path=key, text=value) for key, value in pages.items()])
    results = {}
    for panel, answers in panels.items():
        ranked: rerank.Rankings = {}
        for arm, label in LABELS.items():
            ctx.checkpoint()
            batch: dict[str, list[str]] = {}
            try:
                for query in answers:
                    ctx.checkpoint()
                    require(index.ranked_queries < LIMITS["rankings"], "Ranking budget exhausted")
                    batch[query] = index.search({"formula": rerank.FORMULAS[arm]}, query)
            finally:
                ctx.emit(
                    "stage",
                    label,
                    f"{panel} · {len(batch)} of {len(answers)} queries ranked.",
                    evidence={
                        "rule": rerank.FORMULAS[arm],
                        "top_five_sha256": guide_inputs.digest(batch),
                    },
                    usage={"rankings": index.ranked_queries},
                    source=VERSION,
                )
            ranked[arm] = batch
        rows = metrics(answers, ranked)
        stats = aggregates(answers, ranked)
        for arm in ("post_meta", "ordinary"):
            report = record_comparison(
                ctx,
                GOAL,
                rows["baseline"],
                rows[arm],
                usage={"rankings": index.ranked_queries},
                **options(panel, arm, rows),
            )
            require(
                report["target_met"] == stats[arm]["passed"],
                "Decision differs from exact arithmetic",
            )
        results[panel] = stats
    require(index.ranked_queries == LIMITS["rankings"], "Incomplete task set")
    return conclusion(results)


JOB = Investigation(
    "guide-retrieval",
    "Find the intended guide",
    "Test two model-written rules from scientific retrieval on an index of developer documentation.",
    "Transfer assessment",
    "Find the guide that a link phrase was written to describe.",
    "Rank 114 pages for 350 different phrases. Two rules come from the November SciFact study. "
    "The current run uses only their arithmetic. It shares term-count and title-aware controls. "
    "A hit in position k earns 1/k, with no credit beyond fifth place.",
    (
        "The first selected formula must pass both length panels. The later rule is diagnostic.",
        "Gain at least 0.01 over term counts and beat the title-aware control.",
        "Protect first-place frequency against both controls. No deployment.",
    ),
    LIMITS,
    "193 short link labels and 157 longer ones at 7638323",
    assess,
)


def check(raw: bytes) -> str:
    """Independently rebuild all rankings and then invoke the native panel verifier."""
    verify_export(raw)
    value = json.loads(raw)
    require(
        value["mode"] == "live"
        and value["state"] == "completed"
        and value["plan"] == JOB.describe()
        and value["usage"] == LIMITS,
        "Expected the complete application check",
    )
    pages, panels = guide_inputs.frozen()
    events = value["events"][2:-1]
    require(len(events) == 13 and events[0]["evidence"] == terms(), "Changed enrollment")
    index = 1
    used = 0
    results: Record = {}
    for panel, answers in panels.items():
        query_map = {q: q for q in answers}
        ranks = rerank.rank(pages, query_map)
        for arm, name in LABELS.items():
            event = events[index]
            used += len(answers)
            index += 1
            require(
                event["kind"] == "stage"
                and event["title"] == name
                and event["source"] == VERSION
                and event["usage"] == {"rankings": used}
                and event["evidence"]
                == dict(rule=rerank.FORMULAS[arm], top_five_sha256=guide_inputs.digest(ranks[arm])),
                f"Changed retrieval at {panel}, {name}",
            )
        rows = metrics(answers, ranks)
        stats = aggregates(answers, ranks)
        for arm in ("post_meta", "ordinary"):
            event = events[index]
            index += 1
            require(
                event["kind"] == "experiment"
                and event["usage"] == {"rankings": used}
                and event["evidence"]["target_met"] is stats[arm]["passed"],
                "Wrong charge or decision",
            )
            verify_comparison(
                event["evidence"], GOAL, rows["baseline"], rows[arm], **options(panel, arm, rows)
            )
        results[panel] = stats
    expected = conclusion(results).to_dict()
    require(
        used == LIMITS["rankings"] and canonical(expected) == canonical(value["outcome"]),
        "Outcome or source comparisons changed",
    )
    return str(expected["decision"])


def execute(workspace: Path) -> bytes:
    """Retain a first attempt even if the host or independent checker disagrees."""
    request = terms()
    workspace.mkdir(mode=0o700)
    with Observatory(workspace) as service:
        run_id = service.submit(JOB, mode="live", submission=VERSION, binding=request)
        run = service.wait(run_id, timeout=90)
        data = canonical(run)
        with (workspace / "report.json").open("xb") as output:
            output.write(data)
        require(run["state"] == "completed", "Inspect the retained job before proceeding")
        verify_export(data, source=service)
        return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--workspace", type=Path, help="New application workspace. Also retains report.json"
    )
    mode.add_argument("--check", type=Path, help="Reconstruct a downloaded full report separately")
    args = parser.parse_args()
    start = time.perf_counter_ns(), time.process_time_ns()
    if args.check:
        raw = args.check.read_bytes()
        outcome = check(raw)
        operation = "scalar verification"
    else:
        raw = execute(args.workspace)
        outcome = json.loads(raw)["outcome"]["decision"]
        operation = "application assessment"
    print(
        json.dumps(
            dict(
                operation=operation,
                decision=outcome,
                wall_ns=time.perf_counter_ns() - start[0],
                cpu_ns=time.process_time_ns() - start[1],
                sha256=hashlib.sha256(raw).hexdigest(),
                rankings=LIMITS["rankings"],
                model_calls=0,
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
