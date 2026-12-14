"""Controlled lookup experiment with generated panels and no network or external data."""

from __future__ import annotations

import random
from dataclasses import dataclass

from librsi.exchange import Evidence, Package, Release, Workload
from librsi.exchange.conditions import (
    Feature,
    Local,
    Outcome,
    Plan,
    Report,
    capacity,
    fit,
    inspect_condition,
)
from librsi.exchange.portable import Fact, Input, evaluate
from librsi.identity import digest

EPOCH = 1_700_000_000
AXIS = Input(
    type="int", unit="query", definition="Lookups against one sorted list of 64 distinct IDs"
)


@dataclass(frozen=True)
class Counts:
    panel: str
    linear: int
    binary: int
    lookups: int
    build: int
    verification: int


def measure(seed: int, n: int) -> Counts:
    """One probe is one checked position, index insertion or index membership test."""
    rng = random.Random(seed)
    keys = sorted(rng.sample(range(2000), 64))
    queries = [rng.randrange(2000) for _ in range(n)]
    index = set(keys)
    sentinels = (keys[0], -1)
    if tuple(key in index for key in sentinels) != (True, False):
        raise AssertionError("index verification failed")
    linear = binary = 0
    for key in queries:
        for candidate in keys:
            linear += 1
            if candidate == key:
                found = True
                break
        else:
            found = False
        lo, hi = 0, len(keys)
        while lo < hi:
            mid = (lo + hi) // 2
            binary += 1
            value = keys[mid]
            if value == key:
                checked = True
                break
            if value < key:
                lo = mid + 1
            else:
                hi = mid
        else:
            checked = False
        if found != checked or found != (key in index):
            raise AssertionError("lookup algorithms disagree")
    return Counts(digest([keys, queries]), linear, binary, len(queries), len(index), len(sentinels))


def source_release() -> Release:
    """Separate source panels supply v1 evidence against the unchanged linear scan."""
    workload = Workload(
        family="membership",
        metric="probes",
        unit="probe",
        direction="minimize",
        definition=digest("Count each position checked, insertion or membership test once"),
        minimum=0,
        maximum=2048,
        baseline="linear",
        dependencies={"list": "sorted-64-v1"},
        features={"immutable": True},
    )
    panels = [measure(seed, 32 if seed % 2 else 1) for seed in range(16)]
    evidence = Evidence.from_pairs(
        workload,
        ((p.panel, p.linear, p.build + p.lookups) for p in panels),
        measured_at=EPOCH,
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
        summary="Index distinct IDs once per batch.",
        limitations="Generated sorted lists only. A probe is an abstract unit of work.",
        terms="internal",
        method="index",
        stage="experiment",
        workload=workload,
        evidence=evidence,
        expires_at=EPOCH + 86400,
    )
    return Release(
        root=package.root("source"),
        publisher="source",
        organization="example",
        submitted_at=EPOCH,
        state="published",
        package=package,
    )


def context(queries: int) -> dict[str, Fact]:
    return {
        "queries": Fact(
            value=queries,
            unit=AXIS.unit,
            definition=AXIS.definition,
            status="observed",
            revision="batch-1",
        )
    }


def family(seed: int) -> str:
    return digest(["generated-family", seed])


def experiment(release: Release) -> Report:
    train = range(1000, 1128)
    holdout = range(2000, 2128)
    plan = Plan(
        package=release.root,
        valuation=Input(type="int", unit="probe", definition="Net probes avoided per batch"),
        features=(Feature(name="queries", contract=AXIS, values=(1, 32), cut=32),),
        training=tuple(map(family, train)),
        validation=tuple(map(family, holdout)),
        # Binary search needs at most seven probes per query. The index costs
        # 64 insertions, one probe per query and two verification probes.
        bound=128,
        min_families=32,
    )
    # The fixed seed split assigns exactly half of each roster to 32 queries.
    if not capacity(
        plan, training_upper=len(train) // 2, validation_upper=len(holdout) // 2
    ).possible:
        raise ValueError("No possible result can qualify under this design")
    pin = plan.root

    def observe(seed: int, start: int) -> Outcome:
        n = 32 if seed % 2 else 1
        facts = context(n)
        counts = measure(seed, n)
        return Outcome(
            plan=pin,
            family=family(seed),
            lineage=(counts.panel,),
            facts=facts,
            started_at=start,
            measured_at=start + 1,
            benefit=counts.linear - counts.lookups,
            cost=counts.build + counts.verification,
            alternatives=(
                Local(method="binary", feasible=True, net=counts.linear - counts.binary),
            ),
        )

    trained = fit(plan, [observe(seed, EPOCH + 1) for seed in train])
    return trained.validate([observe(seed, EPOCH + 3) for seed in holdout])


def main() -> None:
    release = source_release()
    report = experiment(release)
    split = report.validation.splits[0]
    for label, stats in (("32 queries", split.inside), ("1 query", split.outside)):
        print(
            label,
            stats.families,
            "panels",
            stats.mean,
            "mean net probes",
            (stats.lower, stats.upper),
        )
    print("Per panel vs always local", split.vs_local.mean)
    print("Per panel vs blanket transfer", split.vs_blanket.mean)
    graph = report.compile()
    branch = inspect_condition(report.fit.plan, graph)
    print("Checked condition", branch.feature, "upper" if branch.upper else "lower")
    for n in (32, 1, 16):
        result = evaluate(graph, context(n), release=release, now=EPOCH + 5)
        print(n, "query" if n == 1 else "queries", result.verdict)


if __name__ == "__main__":
    main()
