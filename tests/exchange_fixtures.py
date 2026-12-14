"""Controlled development fixtures for the shared evidence tests."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from librsi.exchange.contracts import Evidence, Package, Release, Workload
from librsi.exchange.registry import Registry
from librsi.exchange.scoring import Profile
from librsi.identity import digest
from librsi.sessions.metrics import Metric

NOW = 1_800_000_000
DESTINATION = "exchange.private." + "a" * 64


def metric() -> Metric:
    return Metric(
        "quality",
        "fraction",
        "maximize",
        "correct",
        "requests",
        "judge-v1",
        "target",
        aggregation="rate",
    )


def workload(**kw: Any) -> Workload:
    return replace(
        Workload.from_metric(
            metric(),
            family="routing",
            baseline="current",
            dependencies={"ranker": "v1"},
            features={"batch": True},
        ),
        **kw,
    )


def evidence(cohort: str = "publisher", **kw: Any) -> Evidence:
    return replace(
        Evidence(
            cohort=digest(cohort),
            basis="recorded",
            measured_at=NOW,
            groups=4096,
            gain=0.12,
            cost=17.0,
            extra_cost=-0.01,
            latency_ms=-5.0,
            failures=0,
            breaches=0,
        ),
        **kw,
    )


def package(destination: str = DESTINATION, **kw: Any) -> Package:
    return replace(
        Package(
            destination=destination,
            name="shortlist",
            version=1,
            title="Reuse a shortlist",
            summary="Check the strongest options first.",
            limitations="Measured on batch requests only.",
            terms="CC-BY-4.0",
            method="reuse",
            stage="generation",
            workload=workload(),
            evidence=evidence(),
            expires_at=NOW + 30 * 86400,
        ),
        **kw,
    )


def profile(**kw: Any) -> Profile:
    return replace(
        Profile(
            workload=workload(),
            publishers=("north",),
            terms=("CC-BY-4.0",),
            methods=("reuse",),
            stage="generation",
            uses=10_000,
            value_per_unit=2,
            trial_cost=20,
        ),
        **kw,
    )


def release(**kw: Any) -> Release:
    item = package()
    return replace(
        Release(
            root=item.root("north"),
            package=item,
            publisher="north",
            organization="upland",
            submitted_at=NOW,
            state="published",
        ),
        **kw,
    )


class Network:
    def __init__(self, path: Path, *, public: bool = False) -> None:
        self.now = NOW
        self.db = Registry.create(
            path / "exchange.db", name="Shared example", public_read=public, clock=lambda: self.now
        )
        self.publisher = self.db.grant("north", organization="upland", role="contributor")
        self.peer = self.db.grant("south", organization="valley", role="contributor")
        self.curator = self.db.grant("editors", organization="editors", role="curator")
        self.reader = self.db.grant("reviewer", organization="valley", role="reader")
        self.author = self.db.connect(self.publisher)
        self.editor = self.db.connect(self.curator)
        self.other = self.db.connect(self.peer)
        self.item = package(self.db.info.destination)
        self.root = self.item.root("north")

    def publish(self, item: Package | None = None) -> str:
        receipt = self.author.submit(item or self.item, disclose=True)
        self.editor.review(receipt.root, approve=True, reason="Scope and terms verified")
        return receipt.root
