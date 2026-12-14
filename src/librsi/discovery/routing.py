"""Development-only policy induction, bounded dispatch and independent monitoring."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..identity import FrozenMap, digest
from ._journal import Journal
from ._routing_evidence import Arm, Outcome, Qualification, _identities, _observations, qualify
from ._routing_policy import Expert, Observation, Router, Rule, Trace, learn_router
from ._routing_runtime import Decision, HumanBudget, Reply, Request, Runtime
from .records import label, number

__all__ = [
    "Arm",
    "Decision",
    "Expert",
    "HumanBudget",
    "Observation",
    "Outcome",
    "Qualification",
    "Reply",
    "Request",
    "RouteMonitor",
    "Router",
    "Rule",
    "Runtime",
    "Trace",
    "learn_router",
    "qualify",
]


def _drift(reference: FrozenMap, observed: dict[str, Any]) -> float:
    """Total variation in final route shares, including unavailable routes."""
    return (
        sum(
            abs(
                reference["routes"].get(k, {}).get("count", 0) / reference["count"]
                - observed["routes"].get(k, {}).get("count", 0) / observed["count"]
            )
            for k in reference["routes"].keys() | observed["routes"].keys()
        )
        / 2
    )


class RouteMonitor:
    """Host-local policy selection. All decisions and consumed groups survive reopen.

    One trusted journal per authority, scoped to a profile and target. The caller supplies an already
    qualified incumbent as fallback. This API has no publication capability.
    """

    def __init__(
        self, path: str | Path, *, profile: str = "default", target: str = "default"
    ) -> None:
        self.path = Path(path)
        self._journal = Journal(self.path, profile=profile)
        self._stream = "routing:" + digest(label(target))

    @contextmanager
    def _transaction(
        self, *, create: bool = False, read: bool = False
    ) -> Iterator[tuple[sqlite3.Connection, dict[str, Any]]]:
        with self._journal._db(write=not read) as db:
            events = self._journal._rows(db, self._stream)
            state = next(reversed(events.values()), {})
            if state and create:
                raise ValueError("policy already registered")
            if db is None or not state and not create:
                raise ValueError("no qualified policy")
            yield db, state

    def _append(
        self,
        db: sqlite3.Connection,
        state: dict[str, Any],
        cases: Sequence[str],
        clusters: Sequence[str],
    ) -> FrozenMap:
        ids = sorted(set(cases) | set(clusters))
        claimed = self._journal._claimed(db)
        if not claimed.isdisjoint(state["training"]):
            raise ValueError("protected evidence cannot train a router")
        if not claimed.isdisjoint(ids) or not self._journal._sources(db).isdisjoint(
            digest(k) for k in ids
        ):
            raise ValueError("requalification and monitoring require fresh independent groups")
        state["cohort"] = digest([cases, clusters])
        root = digest(state)
        self._journal._append(db, "routing-development", self._stream, {"ids": state["training"]})
        self._journal._append(
            db, "protected", "routing:" + state["cohort"], {"ids": ids, "request": root}
        )
        self._journal._append(db, self._stream, root, state)
        return FrozenMap({**state, "root": root})

    def register(
        self,
        evidence: Qualification,
        *,
        fallback_evidence: str,
        accuracy_floor: float,
        max_failure: float = 1,
        max_unsupported: float = 1,
        max_drift: float = 1,
        max_route_loss: float = 1,
        max_mean_cost_usd: float | None = None,
        spent_alpha: float = 0,
    ) -> FrozenMap:
        if not evidence.qualified or evidence.policy.root == evidence.incumbent.root:
            raise ValueError("supply a qualified challenger and a distinct qualified fallback")
        thresholds = dict(
            accuracy_floor=accuracy_floor,
            max_failure=max_failure,
            max_unsupported=max_unsupported,
            max_drift=max_drift,
            max_route_loss=max_route_loss,
        )
        if any(not 0 <= number(v) <= 1 for v in thresholds.values()):
            raise ValueError("declare monitored proportions in [0, 1]")
        if max_mean_cost_usd is not None:
            number(max_mean_cost_usd, positive=True)
        state = dict(
            schema=1,
            policy=evidence.policy.to_dict(),
            training=evidence.training,
            fallback=evidence.incumbent.to_dict(),
            fallback_evidence=label(fallback_evidence),
            controls=evidence.controls,
            goal=evidence.goal.root,
            census=evidence.census,
            reference=evidence.summaries["candidate"],
            thresholds={**thresholds, "max_mean_cost_usd": max_mean_cost_usd},
            spent_alpha=str(number(spent_alpha, positive=True)),
        )
        with self._transaction(create=True) as (db, _):
            return self._record(db, state, evidence)

    def _record(
        self, db: sqlite3.Connection, state: dict[str, Any], evidence: Qualification
    ) -> FrozenMap:
        if (
            state["goal"] != evidence.goal.root
            or state.get("census") is not evidence.census
            or tuple(state["training"]) != evidence.training
            or state["controls"] != evidence.controls
            or digest(state["policy"]) != evidence.policy.root
            or digest(state["fallback"]) != evidence.incumbent.root
        ):
            raise ValueError("changed policy, goal or controls require a new investigation")
        if (
            evidence._measurement_root != evidence.root
            or not 0 < number(evidence.alpha) <= evidence.goal.alpha
            or evidence.controls["incumbent"] != evidence.incumbent.root
            or evidence.comparisons.keys() != evidence.controls.keys()
            or any(
                comparison["contract"] != evidence.goal.root
                or comparison["census"] is not evidence.census
                or comparison["alpha"] != evidence.alpha / 3
                for comparison in evidence.comparisons.values()
            )
        ):
            raise ValueError("inconsistent qualification or error allocation")
        spent = Decimal(state["spent_alpha"]) + Decimal(str(evidence.alpha))
        if spent > Decimal(str(evidence.goal.alpha)):
            raise ValueError("look exceeds the remaining error budget")
        summary = evidence.summaries["candidate"].to_dict()
        reasons = self._reasons(state, summary)
        if not evidence.qualified:
            reasons.append("not-qualified")
        state.update(
            spent_alpha=str(spent),
            event="qualification",
            evidence=evidence.root,
            suspended=bool(reasons),
            reasons=reasons,
            summary=summary,
        )
        return self._append(db, state, evidence.cases, evidence.clusters)

    @property
    def latest(self) -> FrozenMap:
        with self._transaction(read=True) as (_, state):
            return FrozenMap({**state, "root": digest(state)})

    @property
    def current(self) -> Router:
        state = self.latest
        return Router.from_dict(state["fallback" if state["suspended"] else "policy"])

    @staticmethod
    def _reasons(state: dict[str, Any], summary: dict[str, Any]) -> list[str]:
        reference = FrozenMap(state["reference"])
        drift = _drift(reference, summary)
        summary["drift"] = drift
        limits = state["thresholds"]
        count = summary["count"]
        reasons = []
        if summary["missing"]:
            reasons.append("missing-feedback")
        else:
            if summary["accuracy"] < limits["accuracy_floor"]:
                reasons.append("accuracy")
            for route, value in summary["routes"].items():
                prior = reference["routes"].get(route)
                if prior and prior["accuracy"] - value["accuracy"] > limits["max_route_loss"]:
                    reasons.append("route-loss:" + route)
        if summary["failures"] / count > limits["max_failure"]:
            reasons.append("failure")
        if summary["unsupported"] / count > limits["max_unsupported"]:
            reasons.append("unsupported")
        if drift > limits["max_drift"]:
            reasons.append("route-drift")
        cap = limits["max_mean_cost_usd"]
        if cap is not None and summary["costs"]["cost_usd"] / count > cap:
            reasons.append("cost")
        return reasons

    def observe(self, eligible: Sequence[Request], outcomes: Sequence[Outcome]) -> FrozenMap:
        """Check a fresh window. Missing feedback suspends without claiming harm."""
        cases, clusters = _identities(eligible)
        with self._transaction() as (db, state):
            if state["suspended"]:
                raise ValueError("fresh independent qualification required to restore routing")
            arm = Arm(Router.from_dict(state["policy"]), outcomes)
            _, summary = _observations(eligible, arm)
            reasons = self._reasons(state, summary)
            state.update(
                event="monitoring", summary=summary, reasons=reasons, suspended=bool(reasons)
            )
            return self._append(db, state, cases, clusters)

    def requalify(self, evidence: Qualification) -> FrozenMap:
        with self._transaction() as (db, state):
            return self._record(db, state, evidence)
