"""Host-controlled independent tests, explicit approval and drift retirement."""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from dataclasses import KW_ONLY, dataclass

from ..identity import FrozenMap, digest
from ..resources import Ledger
from ._comparison import compare, preflight
from ._journal import Data, Journal, Row, context, pins
from ._policy import _STAGES, Episode, ResearchPolicy, _count, _options
from .lineage import research_key
from .records import label, labels, number


@dataclass(frozen=True)
class ResearchTask:
    """A fresh problem, an ex ante menu and control decisions fixed by the evaluator."""

    task_id: str
    family: str
    stage: str
    features: Data
    alternatives: Mapping[str, float]
    fixed: str
    adaptive: str
    transfer: str
    budget: float
    _: KW_ONLY
    lineage: tuple[str, ...] = ()
    horizon: int = 1

    def __post_init__(self) -> None:
        label(self.task_id)
        label(self.family)
        _count(self.horizon, 1)
        object.__setattr__(self, "features", context(self.features))
        object.__setattr__(self, "lineage", labels(self.lineage))
        object.__setattr__(self, "alternatives", _options(self.alternatives))
        number(self.budget, positive=True)
        if self.stage not in _STAGES or any(
            k not in self.alternatives or self.alternatives[k] > self.budget
            for k in (self.fixed, self.adaptive, self.transfer)
        ):
            raise ValueError("independent controls require available, funded actions")

    def choice(self, policy: ResearchPolicy) -> str:
        return policy.choose(
            stage=self.stage,
            features=self.features,
            alternatives=self.alternatives,
            fallback=self.fixed,
            budget=self.budget,
            horizon=self.horizon,
        ).choice


def _credentials(policy: ResearchPolicy) -> Row:
    return dict(scope=policy.scope, dependencies=dict(policy.dependencies))


def _unexercised(
    policy: ResearchPolicy, stages: Sequence[str], decisions: Sequence[Mapping[str, str]]
) -> list[str]:
    """A learned stage must actually depart from its default on a fresh task."""
    learned = {e.stage for e in policy.episodes if e.reward is not None}
    exercised = {
        stage
        for stage, row in zip(stages, decisions, strict=True)
        if row["candidate"] != row["fixed"]
    }
    return sorted(learned - exercised)


def _freeze(
    policy: ResearchPolicy, tasks: Sequence[ResearchTask], prior: ResearchPolicy | None
) -> tuple[tuple[dict[str, str], ...], tuple[dict[str, float], ...]]:
    decisions = []
    costs = []
    for task in tasks:
        methods = dict(
            fixed=task.fixed,
            adaptive=task.adaptive,
            transfer=task.transfer,
            candidate=task.choice(policy),
        )
        if prior is not None:
            methods["incumbent"] = task.choice(prior)
        decisions.append(methods)
        costs.append({k: task.alternatives[v] for k, v in methods.items()})
    return tuple(decisions), tuple(costs)


class Governance(Journal):
    """A host owns the direct evaluator, workload, scope, authorization and price."""

    def _eligible(
        self, db: sqlite3.Connection | None, policy: ResearchPolicy, report: Data
    ) -> bool:
        """Apply current eligibility checks without rewriting earlier assessments."""
        if not report["qualified"] or report["root"] != policy.root:
            return False
        claim = self._rows(db, "protected")["test:" + report["evaluation_id"]]
        consumed = {research_key(k) for k in claim["ids"]}
        return (
            research_key(policy.root) not in consumed
            and all(consumed.isdisjoint(map(research_key, e.evidence_ids)) for e in policy.episodes)
            and not _unexercised(policy, report["stages"], report["choices"])
        )

    def _current(
        self, db: sqlite3.Connection | None, *, scope: str, dependencies: Mapping[str, str]
    ) -> Row | None:
        required = pins(dependencies)
        now = self._now()
        withdrawn = {
            row["approval"] for row in self._rows(db, "monitor").values() if row["retired"]
        }
        for key, decision in reversed(self._rows(db, "approvals").items()):
            if decision["scope"] != scope:
                continue
            if decision["dependencies"] != required:
                # Do not silently reactivate an older contract on dependency drift.
                return None
            if key not in withdrawn and now < decision["expires_at"]:
                evidence = self._rows(db, "assessment")[decision["evaluation_id"]]
                policy = ResearchPolicy.from_dict(decision["policy"])
                if not self._eligible(db, policy, evidence["report"]):
                    return None
                return decision
        return None

    def active(
        self, *, scope: str, dependencies: Mapping[str, str], expected: str | None = None
    ) -> ResearchPolicy | None:
        """Only an approved, unexpired revision under the exact host binding."""
        with self._db() as db:
            entry = self._current(db, scope=label(scope), dependencies=dependencies)
            if entry is None or (expected is not None and entry["root"] != expected):
                return None
            policy = ResearchPolicy.from_dict(entry["policy"])
            if policy.root != entry["root"]:
                raise ValueError("approved policy digest mismatch")
            return policy

    def _protect(
        self, db: sqlite3.Connection | None, key: str, ids: Sequence[str], request: str
    ) -> int:
        claims = self._rows(db, "protected")
        if len(ids) != len({research_key(k) for k in ids}) or self._overlaps(db, ids):
            raise ValueError(
                "independent tasks cannot reuse development data, prior tests or descendants"
            )
        self._append(db, "protected", key, dict(ids=sorted(ids), request=request))
        return 1 + sum(k.startswith("test:") for k in claims)

    def qualify(
        self,
        policy: ResearchPolicy,
        tasks: Sequence[ResearchTask],
        *,
        evaluation_id: str,
        evaluate: Callable[[ResearchTask, str, Ledger], float],
        ledger: Ledger,
        horizon: int = 1,
        minimum_gain: float = 0,
        alpha: float = 0.05,
        setup_cost: float = 0,
        max_depth: int = 4,
    ) -> Row:
        """Freeze the decision set before exposing any fresh independent outcome.

        Reusing an interrupted test never reopens its tasks. A new comparison
        must use a new evaluation ID and a fresh panel. Approval is separate.
        """
        label(evaluation_id)
        if type(max_depth) is not int or not 1 <= max_depth <= 16:
            raise ValueError("supply a bounded research depth")
        policy = ResearchPolicy.from_dict(policy.to_dict())
        panel = tuple(tasks)
        stages = {e.stage for e in policy.episodes if e.reward is not None}
        if not stages or not stages <= {task.stage for task in panel}:
            raise ValueError("every learned research stage requires an independent test")
        ids = [k for task in panel for k in (task.task_id, *task.lineage)]
        commitment = digest(
            [
                policy.root,
                [vars(t) for t in panel],
                minimum_gain,
                horizon,
                alpha,
                setup_cost,
                max_depth,
            ]
        )
        with self._db(write=True) as db:
            claims = self._rows(db, "protected")
            if (claim := claims.get("test:" + evaluation_id)) is not None:
                if claim["request"] != commitment:
                    raise ValueError("conflicting independent evaluation")
                if evaluation_id in self._rows(db, "reconciled"):
                    raise ValueError("assessment already reconciled without an outcome")
                result = self._rows(db, "assessment").get(evaluation_id)
                if result is None:
                    raise ValueError("outstanding assessment requires reconciliation")
                return result["report"]
            if self._outstanding(db):
                raise ValueError("reconcile interrupted research assessments first")
            if research_key(policy.root) in self._claimed(db) or research_key(policy.root) in map(
                research_key, ids
            ):
                raise ValueError("independent tasks cannot derive from the evaluated policy")
            corpus = self._rows(db, "development")
            if any(
                e.key not in corpus or Episode(**corpus[e.key]).root != e.root
                for e in policy.episodes
            ):
                raise ValueError("all training decisions must be in this profile")
            parent = self._current(db, **_credentials(policy))
            lineage = [*parent["lineage"], parent["root"]] if parent else []
            if policy.root in lineage or len(lineage) >= max_depth:
                raise ValueError("circular or over-depth research revision")
            incumbent = ResearchPolicy.from_dict(parent["policy"]) if parent else None
            decisions, quotes = _freeze(policy, panel, incumbent)
            preflight(
                ledger,
                quotes,
                setup_cost,
                alpha=alpha,
                horizon=horizon,
                price=policy.price,
                margin=minimum_gain,
            )
            attempt = self._protect(db, "test:" + evaluation_id, ids, commitment)
            prior = self._account(db, policy)
            self._append(
                db,
                "research_intents",
                evaluation_id,
                dict(
                    root=policy.root,
                    fitting=policy.setup_cost,
                    maximum=math.fsum(
                        [setup_cost, *(q for costs in quotes for q in costs.values())]
                    ),
                ),
            )
            head = self._head_checked(db)
        report = compare(
            "research:" + evaluation_id,
            ledger,
            quotes,
            lambda i, arm, account: evaluate(panel[i], decisions[i][arm], account),
            setup=setup_cost,
            prior_cost=prior["known_total"],
            alpha=alpha / (attempt * (attempt + 1)),
            price=policy.price,
            horizon=horizon,
            margin=minimum_gain,
        )
        # A favorable pooled average cannot excuse a harmed stage. Comparing
        # identical decisions cannot establish a benefit of a research change.
        measured_stages = [task.stage for task in panel]
        report["unexercised_stages"] = _unexercised(policy, measured_stages, decisions)
        if report["unexercised_stages"]:
            report["qualified"] = False
        report["stage_effects"] = {}
        if report["valid"]:
            for stage in sorted({task.stage for task in panel}):
                for arm in report["effects"]:
                    effects = [
                        scores["candidate"]
                        - scores[arm]
                        - policy.price * (costs["candidate"] - costs[arm])
                        for task, scores, costs in zip(panel, report["scores"], quotes, strict=True)
                        if task.stage == stage
                    ]
                    report["stage_effects"].setdefault(stage, {})[arm] = math.fsum(effects) / len(
                        effects
                    )
                    if math.fsum(effects) < 0 or all(
                        row["candidate"] == row[arm] for row in decisions
                    ):
                        report["qualified"] = False
        report.update(
            evaluation_id=evaluation_id,
            root=policy.root,
            commitment=commitment,
            parent=parent["root"] if parent else None,
            lineage=lineage,
            choices=decisions,
            families=[task.family for task in panel],
            stages=measured_stages,
            training_cost=policy.training_cost,
            history_cost=prior,
            attempt=attempt,
        )
        with self._db(write=True) as db:
            if evaluation_id in self._rows(db, "reconciled"):
                raise ValueError("assessment already reconciled without an outcome")
            self._append(
                db,
                "assessment",
                evaluation_id,
                dict(report=report, policy=policy.to_dict(), head=head),
            )
        return FrozenMap(report).to_dict()

    def _head_checked(self, db: sqlite3.Connection | None) -> str:
        assert db is not None
        return digest([self._head(db, k) for k in ("approvals", "monitor")])

    def approve(self, evaluation_id: str, *, approval_id: str, expires_at: float) -> ResearchPolicy:
        """Activate exactly the tested candidate under an authenticated host decision."""
        label(approval_id)
        label(evaluation_id)
        number(expires_at, positive=True)
        with self._db(write=True) as db:
            previous = self._rows(db, "approvals")
            if approval_id in previous:
                prior = previous[approval_id]
                if prior["evaluation_id"] != evaluation_id or prior["expires_at"] != expires_at:
                    raise ValueError("conflicting approval")
                return ResearchPolicy.from_dict(prior["policy"])
            evidence = self._rows(db, "assessment")[evaluation_id]
            policy = ResearchPolicy.from_dict(evidence["policy"])
            report = evidence["report"]
            now = self._now()
            current = self._current(db, **_credentials(policy))
            if not self._eligible(db, policy, report):
                raise PermissionError("no independent support for this research revision")
            if (
                self._head_checked(db) != evidence["head"]
                or now >= expires_at
                or report["parent"] != (current["root"] if current else None)
            ):
                raise ValueError("stale or expired research approval")
            self._append(
                db,
                "approvals",
                approval_id,
                dict(
                    **_credentials(policy),
                    approval=approval_id,
                    evaluation_id=evaluation_id,
                    root=policy.root,
                    lineage=report["lineage"],
                    policy=policy.to_dict(),
                    parent=report["parent"],
                    approved_at=now,
                    expires_at=expires_at,
                    investment=report["cost"] + policy.setup_cost,
                ),
            )
            return policy

    def monitor(
        self,
        *,
        scope: str,
        dependencies: Mapping[str, str],
        expected: str,
        task_id: str,
        gain: float | None,
        cost: float,
        lineage: tuple[str, ...] = (),
        tolerance: float = 0,
    ) -> Row:
        """Record a direct independent signed contrast to the authorized fallback."""
        label(scope)
        label(expected)
        key = label(task_id)
        number(cost, positive=True)
        number(tolerance, positive=True)
        if gain is not None:
            number(gain)
        event = dict(
            scope=scope,
            dependencies=pins(dependencies),
            expected=expected,
            task_id=key,
            gain=gain,
            cost=cost,
            lineage=labels(lineage),
            tolerance=tolerance,
        )
        request = digest(event)
        with self._db(write=True) as db:
            if (prior := self._rows(db, "monitor").get(key)) is not None:
                if prior["request"] != request:
                    raise ValueError("conflicting monitoring invoice")
                return prior
            current = self._current(db, scope=scope, dependencies=dependencies)
            if current is None or current["root"] != expected:
                raise ValueError("stale monitoring subject")
            self._protect(db, "monitor:" + key, (key, *lineage), request)
            retired = gain is not None and gain < -tolerance
            event.update(
                approval=current["approval"],
                request=request,
                retired=retired,
                lost_investment=current["investment"] if retired else 0,
                forgetting=max(0.0, -gain) if gain is not None else None,
            )
            self._append(db, "monitor", key, event)
        return FrozenMap(event).to_dict()

    def _outstanding(self, db: sqlite3.Connection | None) -> list[str]:
        done = set(self._rows(db, "assessment")) | set(self._rows(db, "reconciled"))
        return [k for k in self._rows(db, "research_intents") if k not in done]

    def reconcile(self, evaluation_id: str, *, cost: float) -> None:
        """Close a lost assessment as a billed failure. Never expose its panel again."""
        with self._db(write=True) as db:
            bound = self._rows(db, "research_intents")[evaluation_id]["maximum"]
            if number(cost, positive=True) > bound:
                raise ValueError("the local test bill exceeds its authorized maximum")
            if evaluation_id in self._rows(db, "assessment"):
                raise ValueError("assessment already settled")
            self._append(db, "reconciled", evaluation_id, dict(cost=cost))

    def _account(
        self, db: sqlite3.Connection | None, candidate: ResearchPolicy | None = None
    ) -> Row:
        """One profile is one lifetime cost account in a declared common unit."""
        assessed = self._rows(db, "assessment")
        intents = self._rows(db, "research_intents")
        fitted = {r["root"]: r["fitting"] for r in intents.values()}
        if candidate is not None:
            fitted[candidate.root] = candidate.setup_cost
        buckets = dict(
            development=math.fsum(r["cost"] for r in self._rows(db, "development").values()),
            fitting=math.fsum(fitted.values()),
            qualification=math.fsum(r["report"]["cost"] for r in assessed.values()),
            interrupted=math.fsum(r["cost"] for r in self._rows(db, "reconciled").values()),
            monitoring=math.fsum(r["cost"] for r in self._rows(db, "monitor").values()),
        )
        return {
            **buckets,
            "known_total": math.fsum(buckets.values()),
            "reserved": math.fsum(intents[k]["maximum"] for k in self._outstanding(db)),
        }

    def history(self) -> Row:
        """Operator-only assessment history, never passed to the learner."""
        with self._db() as db:
            return dict(
                accounting=self._account(db),
                outstanding=self._outstanding(db),
                assessments=[r["report"] for r in self._rows(db, "assessment").values()],
                approvals=[
                    {k: v for k, v in row.items() if k != "policy"}
                    for row in self._rows(db, "approvals").values()
                ],
                monitoring=list(self._rows(db, "monitor").values()),
            )
