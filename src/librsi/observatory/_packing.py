"""Reusable synthetic packing workload for two independent Exchange examples.

Prices are scenario assumptions. The metric uses an exact dynamic programming
optimum for each generated instance. Neither optional web package is imported
until the loopback registry is requested.
"""

from __future__ import annotations

import random
import statistics
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ..discovery import Action, DiscoverySpec
from ..discovery.knowledge import Catalog
from ..exchange import (
    Access,
    Client,
    Contribution,
    Observation,
    Profile,
    Registry,
    Workload,
    requirements,
)
from ..exchange.bridge import Measure
from ..sessions import Case, Cohort, Cohorts, Criterion, Goal, Host, Metric, Policy, Route, Scope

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


def contribute(
    catalog: Catalog, writer: Access | Client, now: int, *, measure: Measure = observe
) -> Contribution:
    audience = writer.identity().registry.destination
    contract = requirements(TASK, stage="generation")
    roots, delay = [], []
    breaches = 0
    for case in panel("origin").cases:
        baseline = measure({"rule": "value"}, case)
        candidate = measure({"rule": "density"}, case)
        breaches += int(baseline.breach or candidate.breach)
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
        breaches=breaches,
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


@contextmanager
def _loopback(registry: Registry) -> Iterator[str]:
    """Serve only this temporary example and keep the ephemeral port reserved."""
    import socket
    import threading

    import uvicorn

    from ..exchange.api import create_app

    server = uvicorn.Server(
        uvicorn.Config(
            create_app(registry),
            host="127.0.0.1",
            port=0,
            # Leave the embedding server’s logger configuration untouched.
            ws="none",
            log_config=None,
            timeout_graceful_shutdown=2,
            proxy_headers=False,
            loop="asyncio",
        )
    )
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        worker = threading.Thread(
            target=server.run, args=([listener],), daemon=True, name="librsi-exchange-demo"
        )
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
