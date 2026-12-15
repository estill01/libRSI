"""Learn where to build a membership index, including where to leave it off."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .contracts import Context, Demo, Outcome

if TYPE_CHECKING:
    from librsi.exchange import Release


_CLOCK = 1_700_000_000  # Simulated timestamps in the synthetic package and local experiment.
_TRAIN = range(1000, 1128)
_CHECK = range(2000, 2128)


@dataclass(frozen=True)
class _Batch:
    root: str
    starts_low: bool
    queries: int
    scan: int
    binary: int
    index: int


def _measure(seed: int) -> _Batch:
    """One probe per checked list position, index insertion or membership test."""
    from librsi.identity import digest

    rng = random.Random(seed)
    # Balance low/high catalog ranges within each batch size before drawing IDs.
    start = 2000 if seed % 4 >= 2 else 0
    keys = sorted(rng.sample(range(start, start + 2000), 64))
    queries = [start + rng.randrange(2000) for _ in range(32 if seed % 2 else 1)]
    index = set(keys)
    checks = (keys[0], -1)
    if tuple(key in index for key in checks) != (True, False):
        raise RuntimeError("Index check failed.")
    scan = binary = 0
    for key in queries:
        for item in keys:
            scan += 1
            if item == key:
                break
        present = item == key
        low, high = 0, len(keys)
        while low < high:
            mid = (low + high) // 2
            binary += 1
            found = keys[mid]
            if found == key:
                break
            if found < key:
                low = mid + 1
            else:
                high = mid
        if present != (found == key) or present != (key in index):
            raise RuntimeError("Lookup methods disagree.")
    return _Batch(
        digest([keys, queries]),
        keys[0] < 2000,
        len(queries),
        scan,
        binary,
        len(index) + len(checks) + len(queries),
    )


def _release(source: list[_Batch]) -> Release:
    """Assemble a local fixture. Nothing is submitted to an Exchange."""
    from librsi.exchange import Evidence, Package, Release, Workload
    from librsi.identity import digest

    workload = Workload(
        family="membership",
        metric="probes",
        unit="probe",
        direction="minimize",
        definition=digest("Positions checked, index insertions and membership checks"),
        minimum=0,
        maximum=2048,
        baseline="linear",
        dependencies={"list": "sorted-64-v1"},
        features={"immutable": True},
    )
    evidence = Evidence.from_pairs(
        workload,
        ((b.root, b.scan, b.index) for b in source),
        measured_at=_CLOCK,
        basis="generated",
        cost=0,
        extra_cost=0,
        latency_ms=0,
        failures=0,
        breaches=0,
    )
    package = Package(
        destination="exchange.private." + digest("offline-example"),
        name="index",
        version=1,
        title="Build a membership index",
        summary="Index the IDs once per batch.",
        limitations="Synthetic lists only. This work model excludes elapsed time.",
        terms="internal",
        method="index",
        stage="experiment",
        workload=workload,
        evidence=evidence,
        expires_at=_CLOCK + 86400,
    )
    return Release(
        root=package.root("example"),
        publisher="example",
        organization="example",
        submitted_at=_CLOCK,
        state="published",
        package=package,
    )


def run(ctx: Context) -> Outcome:
    from librsi.exchange.conditions import (
        Feature,
        Local,
        Plan,
        fit,
        inspect_condition,
        replay_study,
    )
    from librsi.exchange.conditions import Outcome as Measurement
    from librsi.exchange.portable import Fact, Input, counterexample, evaluate
    from librsi.identity import digest
    from librsi.resources import Budget, Ledger

    ledger = Ledger(Budget(evaluations=272, model_calls=0, tokens=0, max_cost_usd=0))

    def usage() -> dict[str, float]:
        return {k: v for k, v in ledger.usage.items() if k in DEMO.limits}

    def batch(seed: int) -> _Batch:
        ctx.checkpoint()
        ledger.charge(evaluations=1)
        return _measure(seed)

    ctx.checkpoint()
    ctx.emit(
        "experiment",
        "Can we avoid scanning a list for each lookup?",
        "In each generated batch, compare a scan, binary search and a new index. Check every answer.",
        source="exchange.Evidence.from_pairs",
    )
    source = _release([batch(i) for i in range(16)])
    gain = source.package.evidence.gain
    ctx.emit(
        "finding",
        f"The index saved {gain:.2f} probes per batch against scanning",
        "Each position checked, ID inserted or membership test costs one probe. Binary search is another option.",
        source="exchange.Evidence",
        usage=usage(),
        disposition="observed",
        evidence={
            "synthetic_release": source.root,
            "batches": source.package.evidence.groups,
            "mean_vs_scan": gain,
        },
        limitation="The source average mixes short and long batches.",
        next_step="Find when building and checking the index beats local search.",
    )
    count = Input(type="int", unit="query", definition="Queries against 64 sorted distinct IDs")
    start = Input(type="bool", unit="bool", definition="Lowest ID is below 2000")

    def facts(n: int, small: bool) -> dict[str, Fact]:
        return {
            key: Fact(
                value=value,
                unit=spec.unit,
                definition=spec.definition,
                revision="list-1",
                status="observed",
            )
            for key, value, spec in (("queries", n, count), ("starts_low", small, start))
        }

    def family(seed: int) -> str:
        return digest(["generated-family", seed])

    plan = Plan(
        package=source.root,
        valuation=Input(type="int", unit="probe", definition="Net probes avoided per batch"),
        features=(
            Feature(name="queries", contract=count, values=(1, 32), cut=32),
            Feature(name="starts_low", contract=start, values=(False, True)),
        ),
        training=tuple(map(family, _TRAIN)),
        validation=tuple(map(family, _CHECK)),
        # At most seven binary probes per query. Indexing costs 64 insertions,
        # two checks and one probe per query. Absolute differences stay below 128.
        bound=128,
        min_families=32,
    )
    pin = plan.root
    ctx.emit(
        "experiment",
        "Which property predicts a useful index?",
        "Try the query count and catalog ID range. Reserve 128 separate batches for verification.",
        source="conditions.Plan",
        usage=usage(),
        evidence={
            "plan": pin,
            "training": len(plan.training),
            "reserved": len(plan.validation),
            "query_counts": [1, 32],
            "alpha": plan.alpha,
        },
    )

    def observe(seed: int, instant: int) -> Measurement:
        b = batch(seed)
        return Measurement(
            plan=pin,
            family=family(seed),
            lineage=(b.root,),
            facts=facts(b.queries, b.starts_low),
            started_at=instant,
            measured_at=instant + 1,
            benefit=b.scan - b.queries,
            cost=b.index - b.queries,
            alternatives=(Local(method="binary", feasible=True, net=b.scan - b.binary),),
        )

    training = [observe(seed, _CLOCK + 1) for seed in _TRAIN]
    trained = fit(plan, training)
    selected = trained.selected
    if selected is None:
        raise RuntimeError("No supported split. The reserved batches remain unopened.")
    if selected.feature != "queries" or not selected.upper:
        raise RuntimeError("Unexpected applicability rule for the index.")
    ctx.emit(
        "decision",
        "Freeze the rule before opening the reserved batches",
        "The query count separates gains from losses. Check the proposed 32-query rule on both batch sizes.",
        source="conditions.fit",
        usage=usage(),
        disposition="proposed",
        evidence={
            "training": trained.training.evidence,
            "feature": selected.feature,
            "upper": selected.upper,
            "margin": selected.margin,
            "alternatives": [
                {"feature": s.feature, "upper": s.upper, "reasons": s.reasons}
                for s in trained.training.splits
                if s != selected
            ],
        },
    )
    reserved = [observe(seed, _CLOCK + 3) for seed in _CHECK]
    report = trained.validate(reserved)
    replayed = replay_study(plan, training, reserved, expected_root=report.root)
    graph = replayed.compile()
    branch = inspect_condition(plan, graph)
    split = replayed.validation.splits[0]
    if branch.feature != selected.feature or branch.upper != selected.upper:
        raise RuntimeError("The compiled rule differs from the fitted rule.")
    for n, stats in ((32, split.inside), (1, split.outside)):
        if stats.mean is None:
            raise RuntimeError("Missing batch observations.")
        ctx.emit(
            "finding",
            f"{n} {'queries' if n > 1 else 'query'} per batch",
            f"Indexing used {abs(stats.mean):.2f} {'fewer' if stats.mean > 0 else 'more'} probes "
            "on average than the best local option. "
            f"It lost on {stats.negative} of {stats.families} reserved batches.",
            source="conditions.replay_study",
            usage=usage(),
            disposition="qualified" if stats.lower > 0 else "rejected",
            sample={
                "metric": "Index gain",
                "unit": "probes",
                "label": f"{n} {'lookups' if n > 1 else 'lookup'}",
                "value": stats.mean,
                "direction": "max",
                "phase": "qualification",
            },
            evidence={
                "report": replayed.root,
                "reserved": replayed.validation.evidence,
                "queries": n,
                **stats.to_dict(),
            },
            limitation="Exact generated lists and work model only.",
            next_step="Check the learned rule against new batch descriptions.",
        )
    screens = {}
    for n in (32, 1, 16):
        inputs = facts(n, True)
        receipt = evaluate(graph, inputs, release=source, now=_CLOCK + 5)
        screens[str(n)] = receipt.verdict
        proof: dict[str, object] = {"graph": graph.root, "receipt": receipt.root, "queries": n}
        if n == 1:
            failed = next(f for f in receipt.findings if f.verdict == "violated")
            witness = counterexample(
                graph, inputs, receipt, claim=failed.id, release=source, now=_CLOCK + 5
            )
            # Retain an opaque reference and the measured harm, never a fact payload.
            loss = next(
                r
                for r in reserved
                if witness
                and r.increment is not None
                and r.increment < 0
                and all(r.facts[k] == v.to_dict() for k, v in inputs.items())
            )
            proof.update(counterexample=loss.lineage[0], net_probes=loss.increment)
        ctx.emit(
            "decision",
            f"Checking a batch of {n}",
            {
                "clear": "The rule suggests checking the index locally.",
                "violated": "Keep local search. A measured loss confirms this counterexample.",
                "inapplicable": "This size was never studied. Keep local search and collect evidence.",
            }[receipt.verdict],
            source="portable.evaluate",
            usage=usage(),
            disposition=receipt.verdict,
            evidence=proof,
        )
    return Outcome(
        title="Indexing helped the tested 32-query batches",
        summary=f"On the reserved mix, following the rule saved {split.vs_local.mean:.2f} probes "
        f"per batch over local search and {split.vs_blanket.mean:.2f} over always indexing.",
        decision="qualified",
        limitation="Synthetic catalogs. No evidence for intermediate sizes, live latency or field transfer.",
        next_step="Measure a new size independently before widening the rule.",
        baseline="Best of scanning and binary search",
        observed=f"Saved {split.inside.mean:.2f} probes per 32-query batch. "
        f"Lost on {split.outside.negative} single-query batches.",
        verified=f"{replayed.validation.overall.families} reserved batches and an exact replay",
        approved="Screening only",
        active="No application change",
        usage=usage(),
        source="conditions.replay_study",
        evidence={
            "plan": pin,
            "report": replayed.root,
            "graph": graph.root,
            "feature": branch.feature,
            "screens": screens,
            "vs_local": split.vs_local.to_dict(),
            "vs_always_index": split.vs_blanket.to_dict(),
        },
    )


DEMO = Demo(
    key="context",
    title="When does an index help?",
    capability="Contextual adaptation",
    summary="Learn why an index that helps large batches can waste work on one lookup.",
    objective="Beat the best local lookup method after counting index construction and checks.",
    method="Fit one rule on 128 generated lists, then test it on 128 reserved lists.",
    constraints=("Every lookup must agree", "Only studied batch sizes", "Offline screening"),
    limits={"evaluations": 272, "model_calls": 0, "tokens": 0, "cost_usd": 0},
    workload="Synthetic sorted lists, simulated clock and measured probe counts",
    run=run,
)
