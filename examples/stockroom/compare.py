"""Compare an inventory lookup rule against a scan, an index and a cheap switch.

From the repository root, run python -B -m examples.stockroom.compare.
This is one generated, local study. See the registered design and its limits
in docs/implementation/operations/applications/protocol.md.
"""

from __future__ import annotations

import hashlib
import json
import platform
import sqlite3
from dataclasses import asdict, dataclass
from time import perf_counter_ns
from typing import Any

from librsi.autonomous import Budget, ImpactPolicy
from librsi.identity import digest
from librsi.resources import AllocationPolicy
from librsi.tuning import (
    Activity,
    Case,
    Recommendation,
    Trial,
    TrialEstimate,
    prepare_operation,
    prioritize,
)

from .run import Request, availability, witness, workload

_OPERATION = "stockroom.availability"
_CUTOFFS = (0, 1, 2, 3, 4, 8, 72)
_MIXED = (1, 2, 3, 4, 8, 72)
_SMALL = (1, 1, 1, 2, 3, 8)
_MAXIMUM = 2700
_PRICE_NS = 10_000_000_000


@dataclass
class Work:
    calls: int = 0
    scans: int = 0
    indexes: int = 0
    protected: int = 0
    protected_indexes: int = 0
    errors: int = 0
    lookup_ns: int = 0


class Inventory:
    """The application data stays on the host. Only request keys cross the adapter."""

    def __init__(self) -> None:
        self.version = "inventory-v1"
        self.requests: dict[tuple[int, int], Request] = {}
        self.expected: dict[tuple[int, int], list[int]] = {}
        self.phases: dict[int, str] = {}
        self.work: dict[tuple[str, int], Work] = {}

    def panel(
        self, phase: str, first: int, count: int, sizes: tuple[int, ...] = _MIXED
    ) -> list[Case]:
        cases = []
        for store, rows, keys in workload(first, count):
            if store in self.phases:
                raise ValueError("independent panels require different stores")
            self.phases[store] = phase
            singles = iter(dict.fromkeys(keys))
            for order, size in enumerate(sizes):
                wanted = [next(singles)] if size == 1 else keys[:size]
                key = (store, order)
                request = (store, rows, wanted)
                self.requests[key] = request
                answer = witness(request).expected
                self.expected[key] = answer
                cases.append(Case([store, order], answer, group=str(store)))
        return cases

    def invoke(self, encoded: bytes) -> bytes:
        """Execute one registered query. The scorer also checks the returned wire result."""
        msg = json.loads(encoded)
        if (
            msg["schema"] != "librsi.operation/v1"
            or msg["operation"] != _OPERATION
            or msg["version"] != self.version
            or set(msg["config"]) != {"cutoff"}
            or type(msg["config"]["cutoff"]) is not int
            or msg["config"]["cutoff"] not in _CUTOFFS
        ):
            raise ValueError("unregistered inventory query")
        cutoff = msg["config"]["cutoff"]
        store, order = msg["input"]
        request = self.requests[store, order]
        size = len(request[2])
        indexed = 0 < cutoff <= size
        before = perf_counter_ns()
        result = availability(*request, method="index" if indexed else "scan")
        elapsed = perf_counter_ns() - before
        # Instrumentation only. The lookup never receives the answer or split.
        item = self.work.setdefault((self.phases[store], cutoff), Work())
        item.calls += 1
        item.lookup_ns += elapsed
        item.indexes += indexed
        item.scans += not indexed
        item.protected += size == 1
        item.protected_indexes += indexed and size == 1
        item.errors += result != self.expected[store, order]
        return json.dumps(
            dict(
                schema="librsi.operation.result/v1",
                request_sha256=hashlib.sha256(encoded).hexdigest(),
                output=result,
            )
        ).encode()

    def observe(self, cases: list[Case]) -> Activity:
        measured = Activity()
        for case in cases:
            with measured.observe(_OPERATION):
                request = json.dumps(
                    dict(
                        operation=_OPERATION,
                        schema="librsi.operation/v1",
                        version=self.version,
                        input=case.value,
                        config={"cutoff": 0},
                    ),
                    separators=(",", ":"),
                    sort_keys=True,
                ).encode()
                result = json.loads(self.invoke(request))
                if result["output"] != case.expected:
                    raise ValueError("unexpected incumbent response")
        return measured

    def plan(
        self,
        development: list[Case],
        qualification: list[Case],
        verification: dict[str, list[Case]],
    ) -> Trial:
        return prepare_operation(
            _OPERATION,
            development,
            qualification=qualification,
            verification=verification,
            invoke=self.invoke,
            version=self.version,
            current_version=lambda: self.version,
            initial={"cutoff": 0},
            space={"cutoff": list(_CUTOFFS)},
            search="grid",
            objective="minimize elapsed_ns",
            trials=6,
            repeats=3,
            budget=Budget(
                evaluations=13, compute_units=_MAXIMUM, model_calls=0, tokens=0, max_cost_usd=0
            ),
            impact=ImpactPolicy(
                uses=100_000,
                value_per_unit=1e-9,
                compute_unit_cost=0,
                cost_per_second=1,
                controls={"always_index": {"cutoff": 1}, "fixed_three": {"cutoff": 3}},
            ),
        )


def scenarios(result: Recommendation, host_ns: int) -> list[dict[str, Any]]:
    """Reprice the same evidence without opening any more cases."""
    if result.impact is None:
        return []
    prices = []
    for uses in (1_000, 100_000, 1_000_000):
        for extra in (0.0, 1e-6):
            review = result.reprice_impact(
                uses=uses, extra_per_use_cost=extra, host_seconds=host_ns / 1e9
            )
            assert review is not None
            prices.append(
                dict(
                    uses=uses,
                    extra_per_use_cost=extra,
                    total_cost=review["total_cost"],
                    accepted=review["accepted"],
                    first_passing_use=review["first_passing_use"],
                    worst=review["worst"].to_dict(),
                    panels={
                        panel: {name: row["projection"].to_dict() for name, row in controls.items()}
                        for panel, controls in review["panels"].items()
                    },
                )
            )
    return prices


def run() -> dict[str, Any]:
    start = perf_counter_ns()
    host = Inventory()
    past, current = host.panel("past", 72000, 6), host.panel("current", 72100, 6)
    development = host.panel("development", 72200, 6)
    qualification = host.panel("qualification", 72300, 6)
    verification = {
        "mixed": host.panel("mixed", 72400, 12),
        "small": host.panel("small", 72500, 12, _SMALL),
    }
    generated = perf_counter_ns()
    earlier = host.observe(past)
    observed = host.observe(current)
    sampled = perf_counter_ns()
    trial = host.plan(development, qualification, verification)
    decision = prioritize(
        observed,
        [TrialEstimate(trial, next_cost=_PRICE_NS)],
        reference=earlier,
        available=_PRICE_NS,
        permitted=(_OPERATION,),
        maximum_calls=_MAXIMUM,
        policy=AllocationPolicy(periods=10_000, initial_fraction=0.5),
    )
    prepared = perf_counter_ns()
    result = decision.run() if decision.investigation else None
    advice = trial.choice().to_dict() if result else None
    end = perf_counter_ns()
    work = [
        dict(phase=phase, cutoff=cutoff, **asdict(row))
        for (phase, cutoff), row in sorted(host.work.items())
    ]
    billable = sum(row["calls"] for row in work if row["phase"] not in {"current", "past"})
    charged = result.result.resource_usage["compute_units"] if result else 0
    if billable != charged or billable > _MAXIMUM:
        raise AssertionError("callback ledger disagrees with application")
    selected = result.result.best_candidate if result else None
    impact = result.impact if result else None
    body = dict(
        schema="librsi.stockroom-study/v1",
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        oracle_cases=len(host.expected),
        oracle_root=digest([[*key, value] for key, value in sorted(host.expected.items())]),
        host_ns=dict(
            generation_and_oracles=generated - start,
            observation=sampled - generated,
            planning=prepared - sampled,
            investigation_and_advice=end - prepared,
            total=end - start,
        ),
        decision=decision.summary().to_dict(),
        work=work,
        callbacks=billable,
        disposition=result.result.disposition if result else "no-selection",
        candidate=selected.to_dict() if selected else None,
        active=result.fallback.to_dict() if result else trial.plan["initial"].to_dict(),
        advice=advice,
        singleton_scan_preserved=selected["cutoff"] != 1 if selected else None,
        impact=impact.to_dict() if impact else None,
        scenarios=scenarios(result, end - start) if result else [],
        deployment_authorized=False,
    )
    return {**body, "root": digest(body)}


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
