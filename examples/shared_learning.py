"""Three private libRSI applications sharing and testing a packing heuristic.

Run python -I examples/shared_learning.py or add --http to exercise four
separate clients through a temporary loopback server with the server extra.
Every invocation uses an isolated temporary directory. The problems and the USD price schedule are
synthetic. Scores come from executing both heuristics and an exact solver.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import tempfile
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any

from librsi.discovery import Action, DiscoveryClient, DiscoverySpec
from librsi.discovery.knowledge import Catalog
from librsi.exchange import (
    Access,
    Client,
    Contribution,
    Evidence,
    Observation,
    Profile,
    Recipient,
    Registry,
    Workload,
    assess,
    interval,
    requirements,
    shortlist,
)
from librsi.resources import Budget, Ledger
from librsi.sessions import (
    Case,
    Cohort,
    Cohorts,
    Criterion,
    Goal,
    Host,
    Metric,
    Policy,
    Request,
    Route,
    Scope,
)

GROUPS = 512
COST = 0.005
METRIC = Metric(
    "quality",
    "fraction",
    "maximize",
    "packed value / optimal value",
    "integer packing",
    "exact-v1",
    "dynamic programming",
    bounds=(0, 1),
)
TASK = Workload.from_metric(
    METRIC,
    family="packing",
    baseline="value",
    features={"capacity": 24},
    dependencies={"solver": "1"},
)
SETTINGS = Profile(
    workload=TASK,
    stage="generation",
    methods=("density",),
    publishers=("origin",),
    terms=("internal",),
    uses=2000,
    value_per_unit=0.2,
    trial_cost=GROUPS * 2 * COST,
    min_groups=100,
    max_latency_ms=10,
    bases=("generated",),
)


def panel(name: str, *, count: int = GROUPS, skew: bool = False) -> Cohort:
    def problem(index: int) -> Case:
        group = f"{name}-{index}"
        randomizer = random.Random(group)
        if skew:
            # One high-value item fills the entire capacity. A cheap but
            # dense item can displace it. The public context misses this.
            items = [(24, randomizer.randint(80, 100)), (1, randomizer.randint(5, 10))]
            items.extend((24, randomizer.randint(1, 30)) for _ in range(22))
        else:
            items = [(randomizer.randint(1, 24), randomizer.randint(1, 100)) for _ in range(24)]
        return Case(group, items)

    return Cohort(name, tuple(problem(i) for i in range(count)))


def optimum(items: tuple[tuple[int, int], ...]) -> int:
    best = [0] * 25
    for weight, value in items:
        for capacity in range(24, weight - 1, -1):
            best[capacity] = max(best[capacity], best[capacity - weight] + value)
    return best[-1]


def observe(config: Mapping[str, Any], case: Case) -> Observation:
    items = case.payload
    start = time.perf_counter_ns()
    if config["rule"] == "value":
        ordered = sorted(items, key=lambda pair: -pair[1])
    elif config["rule"] == "density":
        ordered = sorted(items, key=lambda pair: -pair[1] / pair[0])
    else:
        ordered = items
    total, available = 0, 24
    for weight, value in ordered:
        if weight <= available:
            available -= weight
            total += value
    elapsed = (time.perf_counter_ns() - start) / 1_000_000
    return Observation(total / optimum(items), COST, elapsed, available < 0)


def execute(config: Mapping[str, Any], batch: Cohort) -> list[dict[str, float]]:
    return [{"quality": observe(config, case).value} for case in batch.cases]


def contribute(catalog: Catalog, writer: Access | Client, now: int) -> Contribution:
    audience = writer.identity().registry.destination
    contract = requirements(TASK, stage="generation")
    roots, delay = [], []
    for case in panel("origin").cases:
        baseline = observe({"rule": "value"}, case)
        candidate = observe({"rule": "density"}, case)
        delay.append(candidate.latency_ms - baseline.latency_ms)
        grant = catalog.capture(
            kind="algorithm",
            family="packing",
            method="density",
            operations=("order", "pack"),
            features={**TASK.features, **contract},
            requirements=contract,
            dependencies=TASK.dependencies,
            run_id=case.group,
            cost=baseline.cost_usd + candidate.cost_usd,
            gain=candidate.value - baseline.value,
            share_with=(audience,),
            expires_at=now + 86400,
        )
        roots.append(grant.root)
    return Contribution.prepare(
        catalog,
        roots,
        destination=audience,
        name="value-density",
        version=1,
        title="Pack by value per unit weight",
        summary="Order items by decreasing value divided by weight before packing.",
        limitations="Results depend on item sizes. A dense item can displace a more valuable one.",
        terms="internal",
        method="density",
        stage="generation",
        workload=TASK,
        measured_at=now,
        basis="generated",
        extra_cost=0,
        latency_ms=statistics.mean(delay),
        breaches=0,
        expires_at=now + 86400,
    )


def register(path: Path, owner: str) -> Host:
    def split(phase: str) -> Cohort:
        return panel(owner + "-" + phase, count=12)

    policy = DiscoverySpec(
        "local",
        owner,
        profile=owner,
        family=TASK.family,
        features=TASK.features,
        dependencies=TASK.dependencies,
        catalog=Catalog(path, profile=owner),
        actions={"value": Action("search"), "density": Action("search")},
    )
    return Host(
        owner,
        {"rule": "input"},
        Scope({"rule": ["input", "value", "density"]}),
        Cohorts(
            split("development"),
            (split("confirmation"),),
            (split("verification"),),
            (split("audit"),),
        ),
        execute,
        {"quality": METRIC},
        {"dollars": 4},
        {stage: {"dollars": 1} for stage in ("search", "confirmation", "verification", "audit")},
        goal=Goal((Criterion(METRIC, kind="absolute", target=0.1),)),
        census=True,
        policy=Policy(on_target="stop"),
        max_rounds=1,
        discovery=policy,
        routes=(Route("value", expected_gain=0.25), Route("density", expected_gain=0.2)),
        candidates=({"rule": "value"}, {"rule": "density"}),
    )


def run(path: Path, host: Host) -> dict[str, Any]:
    client = DiscoveryClient(path, {"packing": host})
    plan = client.preview("packing", Request())
    result = client.run("packing", Request(), plan_root=plan["root"], request_id="demo")
    journal = client.replay("packing", "demo")
    return dict(
        first=result["rounds"][0]["method"],
        spent=result["spent"],
        audited_quality=result["audit"]["candidate"],
        recommendation=result["recommended"],
        exchange_attribution=any(
            (decision.get("policy") or {}).get("source") == "exchange"
            for decision in journal["decisions"]
        ),
    )


def compare_recommendations(
    ordinary: Mapping[str, Any], approved: Mapping[str, Any]
) -> dict[str, Any]:
    """Compare the two frozen choices on common cases outside both applications.

    These observations are final evaluation only. The second population tests
    what *would* happen if a recipient ignored the warning from the east.
    """
    panels = (("uniform", False), ("one_large_item", True))
    arms = (ordinary["recommendation"], approved["recommendation"])
    if not all(isinstance(config, Mapping) for config in arms):
        raise ValueError("both searches must produce a recommendation")
    results: dict[str, Any] = {}
    for population, skew in panels:
        batch = panel("paired-final-" + population, skew=skew)
        # Balance positions independently of the item generators. The
        # measurement includes heuristic execution and excludes oracle time.
        order = [i % 2 for i in range(GROUPS)]
        random.Random("order-" + population).shuffle(order)
        pairs, price, latency = [], [], []
        breaches, wins, losses = 0, 0, 0
        for index, case in zip(order, batch.cases, strict=True):
            reads = {arm: observe(arms[arm], case) for arm in (index, 1 - index)}
            a, b = reads[0], reads[1]
            pairs.append((case.group, a.value, b.value))
            price.append(a.cost_usd + b.cost_usd)
            latency.append(b.latency_ms - a.latency_ms)
            breaches += int(a.breach or b.breach)
            wins += int(b.value > a.value)
            losses += int(b.value < a.value)
        study = Evidence.from_pairs(
            TASK,
            pairs,
            basis="generated",
            measured_at=int(time.time()),
            cost=math.fsum(price),
            extra_cost=0,
            latency_ms=statistics.mean(latency),
            failures=0,
            breaches=breaches,
        )
        lower, upper = interval(study, TASK.span, comparisons=len(panels))
        results[population] = dict(
            groups=study.groups,
            gain=study.gain,
            lower=lower,
            upper=upper,
            wins=wins,
            ties=GROUPS - wins - losses,
            losses=losses,
            breaches=study.breaches,
            comparison_cost_usd=study.cost,
            cohort=study.cohort,
        )
    return results


def investigate(
    directory: Path,
    writer: Access | Client,
    reviewer: Access | Client,
    consumer: Access | Client,
    observer: Access | Client,
) -> dict[str, Any]:
    """The controller grants publication, moderation and local use separately."""
    now = int(time.time())
    with Catalog(profile="origin") as catalog:
        contribution = contribute(catalog, writer, now)
        root = contribution.submit(catalog, writer, disclose=True).root
        assert consumer.browse().total == 0
        reviewer.review(root, approve=True, reason="Permission and matched study checked")
        recommendation = shortlist(consumer, SETTINGS)[0]
        assert recommendation.root == root and recommendation.decision == "trial"

        path = directory / "north.db"
        host = register(path, "north")
        recipient = Recipient(path, profile="north")
        local = recipient.trial(
            consumer,
            root,
            host,
            SETTINGS,
            trial_id="local",
            panel=panel("north-trial"),
            measure=observe,
            basis="generated",
            ledger=Ledger(Budget(evaluations=2 * GROUPS, max_cost_usd=SETTINGS.trial_cost)),
        )
        # Upload is a separate decision. This same report cannot corroborate itself locally.
        consumer.replicate(root, local, disclose=True)
        verdict = recipient.review(consumer, host, SETTINGS, trial_id="local")
        assert verdict.decision == "eligible"
        recipient.approve(consumer, host, SETTINGS, trial_id="local", expires_at=now + 3600)
        approved = recipient.bind(consumer, host, SETTINGS, trial_id="local")
        improved = run(directory / "approved", approved)
        assert improved["first"] == "density" and improved["exchange_attribution"]

        east = directory / "east.db"
        other = Recipient(east, profile="east")
        shifted = register(east, "east")
        failed = other.trial(
            observer,
            root,
            shifted,
            SETTINGS,
            trial_id="counterexample",
            panel=panel("east-trial", skew=True),
            measure=observe,
            basis="generated",
            ledger=Ledger(Budget(evaluations=2 * GROUPS, max_cost_usd=SETTINGS.trial_cost)),
        )
        assert (
            other.review(observer, shifted, SETTINGS, trial_id="counterexample").decision == "hold"
        )
        observer.replicate(root, failed, disclose=True)
        caution = assess(consumer.get(root), SETTINGS)
        assert caution.decision == "hold"
        refreshed = recipient.bind(consumer, host, SETTINGS, trial_id="local")
        assert refreshed.discovery and refreshed.discovery.advice
        assert not refreshed.discovery.advice.permitted()
        # A fresh, ordinary registration gets its own audit panels.
        ordinary = run(directory / "unassisted", register(directory / "sibling.db", "sibling"))
        assert ordinary["first"] == "value" and not ordinary["exchange_attribution"]
        catalog.revoke(contribution.roots[0], destination=contribution.package.destination)
        retired = contribution.reconcile(catalog, writer, root=root)
        assert retired and retired.state == "withdrawn"
        comparison = compare_recommendations(ordinary, improved)
        return {
            "scope": "Synthetic packing instances and simulated prices. Exact local scores.",
            "groups_per_study": GROUPS,
            "publisher_gain": contribution.package.evidence.gain,
            "north_gain": local.gain,
            "east_gain": failed.gain,
            "net_scenario_usd": verdict.conservative_net,
            "ordinary_run": ordinary,
            "approved_run": improved,
            "paired_final": comparison,
            "study_costs_usd": {
                "publisher": contribution.package.evidence.cost,
                "north": local.cost,
                "east": failed.cost,
                "paired_final": sum(row["comparison_cost_usd"] for row in comparison.values()),
            },
            "after_disagreement": caution.decision,
            "internal_reports": caution.internal_reports,
            "external_reports": caution.external_reports,
            "reasons": list(caution.reasons),
            "publisher_revoked": retired.state,
            "remaining": consumer.browse().total,
        }


@contextmanager
def _loopback(registry: Registry) -> Iterator[str]:
    """Serve only this temporary example and keep the ephemeral port reserved."""
    import socket
    import threading

    import uvicorn

    from librsi.exchange.api import create_app

    server = uvicorn.Server(
        uvicorn.Config(
            create_app(registry),
            host="127.0.0.1",
            port=0,
            access_log=False,
            ws="none",
            log_level="warning",
            proxy_headers=False,
            loop="asyncio",
        )
    )
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        worker = threading.Thread(target=server.run, args=([listener],), daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not worker.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("The example registry did not start")
                time.sleep(0.01)
            yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            server.should_exit = True
            worker.join(timeout=10)
            if worker.is_alive():
                raise RuntimeError("The example registry did not stop")


def demonstrate(directory: Path, *, http: bool = False) -> dict[str, Any]:
    registry = Registry.create(directory / "private.db", name="Packing lab")
    with _loopback(registry) if http else nullcontext(None) as origin:

        def member(actor: str, role: str = "contributor") -> Access | Client:
            key = registry.grant(actor, organization="packing-lab", role=role)
            if origin:
                return Client(origin, token=key, destination=registry.info.destination)
            return registry.connect(key)

        result = investigate(
            directory,
            member("origin"),
            member("editor", "curator"),
            member("north"),
            member("east"),
        )
        registry.verify_log()
        return {"transport": "loopback" if http else "embedded", **result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http", action="store_true", help="Exercise the optional local web API")
    with tempfile.TemporaryDirectory() as storage:
        print(json.dumps(demonstrate(Path(storage), http=parser.parse_args().http), indent=2))
