"""Opt-in strategy transfer between independent, versioned profile runs."""

from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, canonical_json, digest
from ..recursion import (
    FixedProbes,
    SelectorProblem,
    _control_name,
    _control_plan,
    _controls,
    _excluded_probes,
    _TargetSearch,
)
from ..resources import Budget, BudgetExceeded, Ledger
from ..search import Space
from .preflight import SelectorPreflight

if TYPE_CHECKING:
    from ..contextual import ReuseEconomics
    from ..strategy_memory import StrategyMemory, TaskContext
    from .contracts import Request, Target
    from .journal import Journal
    from .qualification import Survey


@dataclass(frozen=True, slots=True)
class ContextualPolicy:
    """Authorize local reuse of compatible development trials.

    A shared pool name explicitly allows transfer between registered targets
    in the same profile. By default only runs on this exact target participate.
    Each comparison panel uses independent development groups, never cases
    reserved for the target's validation, qualification or verification.
    """

    economics: ReuseEconomics
    pool: str | None = None
    features: Mapping[str, float] = field(default_factory=FrozenMap)
    history_limit: int = 32
    panel_size: int = 2
    alpha: float = 0.05
    direct_controls: Sequence[str | FixedProbes] = ()
    preflight: SelectorPreflight | None = None

    def __post_init__(self) -> None:
        from ..contextual import ReuseEconomics

        if not isinstance(self.economics, ReuseEconomics):
            raise TypeError("supply a downstream reuse model")
        if self.pool is not None and (
            not isinstance(self.pool, str) or not self.pool or self.pool != self.pool.strip()
        ):
            raise ValueError("supply a normalized strategy pool name")
        if type(self.history_limit) is not int or not 1 <= self.history_limit < 2**63:
            raise ValueError("a positive history limit is required")
        if type(self.panel_size) is not int or self.panel_size < 2:
            raise ValueError("each selector panel needs at least two independent groups")
        if type(self.alpha) not in (float, int) or not 0 < self.alpha < 1:
            raise ValueError("invalid selector comparison error rate")
        if not isinstance(self.features, Mapping) or any(
            not isinstance(k, str)
            or not k
            or k.strip() != k
            or type(v) not in (int, float)
            or not math.isfinite(v)
            for k, v in self.features.items()
        ):
            raise ValueError("declare finite numeric features before observing any outcomes")
        object.__setattr__(self, "features", FrozenMap(self.features))
        object.__setattr__(self, "direct_controls", _controls(self.direct_controls))
        if self.preflight is not None:
            if not isinstance(self.preflight, SelectorPreflight):
                raise TypeError("supply a selector preflight")
            names = set(map(_control_name, self.direct_controls))
            if not names <= self.preflight.alternatives.keys():
                raise ValueError("supply bounds for every direct control in the comparison")

    def to_dict(self) -> dict[str, Any]:
        registered = _control_plan(self.direct_controls)
        schema = 3 if self.preflight else (2 if self.direct_controls else 1)
        return {
            "schema": 4 if "fixed_probes" in registered else schema,
            **({"preflight": self.preflight.to_dict()} if self.preflight else {}),
            **registered,
            "pool": self.pool,
            "features": dict(self.features),
            "history_limit": self.history_limit,
            "panel_size": self.panel_size,
            "alpha": self.alpha,
            "economics": asdict(self.economics),
        }

    def scope(self, request: Request) -> str:
        scope = self._exposure_scope(request)
        if request.group_key is not None:
            # New grouped rewards need their own history. Keep the shared
            # exposure fence across both generations of the scoring rule.
            scope = digest([scope, "equal-groups-v2"])
        if request.frequencies:
            scope = digest([scope, "request-mix-v1"])
        if len(request.objective.priorities) > 1:
            return digest([scope, "secondary-v1"])
        return scope

    def _exposure_scope(self, request: Request) -> str:
        target = request.target
        group = ["pool", self.pool] if self.pool else ["target", target.root]
        return digest(
            [
                "contextual-v1",
                group,
                target.family,
                target.version,
                target.component,
                target.dependencies,
                request.objective.root,
                request.scorer,
                request.calibration,
                request.group_key,
            ]
        )


def _unavailable(_: Mapping[str, Any]) -> tuple[float, ...]:
    raise RuntimeError("historical observations cannot run a previous target")


def _context(request: Request, scope: str, allowance: int) -> TaskContext:
    """Describe the predeclared comparison horizon without consulting outcomes."""
    from ..strategy_memory import TaskContext

    settings = request.contextual
    assert settings is not None
    gain_index = int(bool(request.objective.constraints))
    problem = SelectorProblem(
        request.target.root,
        request.target.domain,
        _unavailable,
        (0.0,) * (len(request.objective.priorities) + gain_index),
        min(allowance, request.recursion_policy.downstream_trials),
        seed=request.seed,
        gain_index=gain_index,
        cost_weight=request.recursion_policy.cost_weight,
    )
    return TaskContext.from_problem(
        problem, family=request.target.family, version=scope, features=settings.features
    )


def pin(db: sqlite3.Connection, request: Request, scope: str) -> list[tuple[str, str]]:
    """Apply the history limit to compatible runs in completion order."""
    from ..strategy_memory import TaskContext

    settings = request.contextual
    assert settings is not None
    db.execute(
        "CREATE TABLE IF NOT EXISTS strategy_sources_v1("
        "scope TEXT NOT NULL, run TEXT PRIMARY KEY, context TEXT NOT NULL)"
    )
    db.execute("CREATE INDEX IF NOT EXISTS by_scope_v1 ON strategy_sources_v1(scope)")
    if not request.recursive or (
        settings.preflight is not None and not request.plan()["recursion"]["ready"]
    ):
        return []
    target = _context(request, scope, request.recursion_policy.downstream_trials)
    records = []
    for key, root, raw in db.execute(
        """SELECT s.run, r.root, s.context FROM strategy_sources_v1 s
        JOIN runs r ON r.id=s.run WHERE s.scope=? ORDER BY s.rowid DESC""",
        (scope,),
    ):
        if target.relatedness(TaskContext.from_dict(json.loads(raw))) > 0:
            records.append((key, root))
            if len(records) == settings.history_limit:
                break
    return records


def _probe_claims(
    journal: Journal, request: Request, fence: str
) -> dict[tuple[str, str, str], set[str]]:
    """Check indexed labels and fingerprints on the target and in the shared pool."""
    settings = request.contextual
    assert settings is not None
    claims: dict[tuple[str, str, str], set[str]] = {}
    for method in settings.direct_controls:
        if not isinstance(method, FixedProbes):
            continue
        for label in method.training_ids:
            journal.ledger.check()
            # Families use a digest of the grouping key's digest. A host
            # may also already have supplied a case or payload fingerprint.
            key = digest(label)
            for row in journal.db.execute(
                """SELECT name, kind, key FROM splits WHERE name IN (?,?)
                AND kind IN ('ids','payloads','families') AND key IN (?,?,?) AND protected=1""",
                (request.target.name, fence, label, key, digest(key)),
            ):
                claims.setdefault(row, set()).add(method.name)
    return claims


def _history(journal: Journal, request: Request) -> tuple[StrategyMemory, tuple[str, ...]]:
    """Rebuild the frozen development sample without following final results."""
    from ..strategy_memory import StrategyMemory
    from .journal import _checked

    sources = journal.state["learning"]
    memory = StrategyMemory()
    settings = request.contextual
    assert settings is not None
    fence = ""
    claims: dict[tuple[str, str, str], set[str]] = {}
    if any(isinstance(m, FixedProbes) and m.training_ids for m in settings.direct_controls):
        fence = "librsi.contextual." + settings._exposure_scope(request)
        claims = _probe_claims(journal, request, fence)
    for key, root in sources["records"]:
        row = journal.db.execute("SELECT body,root FROM runs WHERE id=?", (key,)).fetchone()
        if row is None or row[1] != root:
            raise ValueError("strategy source changed after admission")
        old = _checked(*row)
        info = old["learning"]
        if info["scope"] != sources["scope"] or old["run_id"] != key:
            raise ValueError("unexpected strategy source or revision")
        if claims and "result" in old and old["request"]["recursive"] is False:
            # A contextual run protects even its development cases. Only
            # trust a match in a pinned record without selector holdouts.
            split = old["evidence"]["splits"]["development"]
            same_target = old["request"]["target"] == request.target.root
            for kind in ("ids", "payloads", "families"):
                for value in split[kind]:
                    claims.pop((fence, kind, value), None)
                    if same_target:
                        claims.pop((request.target.name, kind, value), None)
        trials = old["trials"]
        problem = SelectorProblem(
            digest(["history", key, old["identity"]]),
            Space.from_dict(info["domain"]),
            _unavailable,
            tuple(info["baseline"]),
            min(info["allowance"], old["request"]["recursion_policy"]["downstream_trials"]),
            seed=old["request"]["seed"],
            cost_weight=old["request"]["recursion_policy"]["cost_weight"],
            gain_index=int(bool(request.objective.constraints)),
        )
        # Rebuild exactly the development credit seen by the native portfolio.
        # The source journal always retains the unmodified observations.
        trials = trials[: problem.trials]
        if losses := old.get("secondary_losses_v1"):
            trials = [
                {**t, "scores": problem.baseline} if digest(t["config"]) in losses else t
                for t in trials
            ]
        memory.observe(
            problem,
            # Compare an outcome-independent prefix. Later trials and the
            # full invoice remain in the original immutable run.
            trials,
            selector=old["selector"],
            native_family=request.target.family,
            evidence_ids=old["evidence"]["splits"]["development"]["payloads"],
            family=request.target.family,
            version=info["scope"],
            features=old["request"]["contextual"]["features"],
        )
    blocked = tuple(sorted({name for names in claims.values() for name in names}))
    return memory, blocked


def select(
    survey: Survey,
    initial: Mapping[str, Any],
    available: int,
    examples: Sequence[Any],
    target: _TargetSearch | None = None,
) -> dict[str, Any]:
    """Use one sealed, paid comparison and return an investigation-local selector."""
    from ..contextual import optimize_contextual

    request, journal = survey.request, survey.journal
    settings = request.contextual
    assert settings is not None
    state = journal.state["learning"]
    size = settings.panel_size
    result = {
        "selector": initial,
        "levels": [],
        "cumulative_gain": 0.0,
        "cost": 0,
        "scope": state["scope"],
        "sources": len(state["records"]),
        "qualified": False,
    }
    limit = request.recursion_policy.trials
    if settings.preflight is not None:
        quote = request.plan()["recursion"]["preflight"]
        result["preflight"] = quote
        limit = quote["candidate_limit"]
    if state.get("pending"):
        # No external invoice can be inferred from a missing local response.
        raise UnresolvedEvaluation(
            journal.run_id, state["pending"], precharged=state.get("pending_compute_v1") is True
        )
    if state.get("started"):
        # A comparison interrupted between completed calls must never reopen
        # a partly exposed panel. Keep every charge and use the incumbent.
        result.update(
            stop_reason="interrupted-comparison",
            cost=journal.ledger.child("recursion").usage["evaluations"],
        )
        if "settlement" in state:
            result["settlement"] = state["settlement"]
        return result
    if not limit:
        return dict(result, stop_reason="preflight-hold")
    if target is not None:
        # A storage-free plan cannot see a changed active configuration.
        # Never drop that probe or substitute a weaker comparator.
        blocked = _excluded_probes(request.target.domain, settings.direct_controls, target.exclude)
        if blocked:
            return dict(result, stop_reason="fixed-probe-excluded", blocked_controls=blocked)
    if len(examples) < 2 * size + 2:
        return dict(result, stop_reason="insufficient-independent-tasks")
    if not state["records"]:
        return dict(result, stop_reason="no-compatible-history")
    units = journal.ledger.remaining_compute_units
    if units is not None:
        direct = (2 if request.automatic else 1) * len(request.development)
        units = max(0, units - request.assessment_units - direct)
        available = min(available, int(units))
    if not available:
        return dict(result, stop_reason="insufficient-budget")

    account = journal.ledger.child("recursion", Budget(evaluations=available, compute_units=units))
    # The arm already pays one evaluation per call. Nested charges on
    # other meters flow to its parent, but the callback cannot place
    # independent evaluations outside the matched comparison.
    callback = account.child("callback", Budget(evaluations=0))
    tasks = []
    for index, case in enumerate(examples):
        baseline = survey.measure(journal.baseline, case, "development")

        def evaluate(
            config: Mapping[str, Any], case: Any = case, before: FrozenMap = baseline
        ) -> tuple[float, ...]:
            # Native search charges the ledger before entering this callback.
            callback.charge(compute_units=1)
            state["pending_compute_v1"] = True
            state["pending"] = digest(
                [
                    journal.run_id,
                    state["scope"],
                    account.usage["evaluations"],
                    config,
                    case,
                ]
            )
            journal.save()
            try:
                row = survey.sample(config, case, callback, development=True)
            except (ArithmeticError, ValueError, TypeError, BudgetExceeded):
                # A known local failure is a paid attempt, never a result.
                del state["pending"]
                del state["pending_compute_v1"]
                journal.save()
                raise
            del state["pending"]
            del state["pending_compute_v1"]
            journal.save()
            return survey.selector_scores(before, row)

        tasks.append(
            SelectorProblem(
                digest(case),
                request.target.domain,
                evaluate,
                request.objective.scores([baseline]),
                trials=request.recursion_policy.downstream_trials,
                seed=request.seed + index,
                gain_index=int(bool(request.objective.constraints)),
                cost_weight=request.recursion_policy.cost_weight,
                _target=target,
            )
        )
    context = dict(
        family=request.target.family,
        native_family=request.target.family,
        version=state["scope"],
        features=settings.features,
    )
    memory, blocked = _history(journal, request)
    if blocked:
        return dict(result, stop_reason="fixed-probe-source-unverified", blocked_controls=blocked)
    proposals = memory.propose(
        tasks[0],
        initial=initial,
        limit=limit,
        **context,
    )
    if not proposals:
        return dict(result, stop_reason="insufficient-support")
    state["started"] = True
    journal.save()
    study = optimize_contextual(
        tasks[: -2 * size],
        tasks[-2 * size : -size],
        tasks[-size:],
        initial=initial,
        proposals=proposals,
        ledger=account,
        economics=settings.economics,
        direct_controls=settings.direct_controls,
        minimum_gain=request.recursion_policy.minimum_gain,
        alpha=settings.alpha,
        **context,
    )
    if state.get("pending"):
        raise UnresolvedEvaluation(journal.run_id, state["pending"], precharged=True)
    if study.cost != account.usage["evaluations"]:
        raise RuntimeError("selector invoice disagrees with the profile account")
    return {**result, **study.to_dict(), "study_root": study.root}


class UnresolvedEvaluation(RuntimeError):
    """A dispatched selector observation lacks a conclusive receipt."""

    def __init__(self, run_id: str, operation_id: str, *, precharged: bool = False):
        super().__init__(
            f"unresolved selector evaluation {operation_id}, reconcile its effect before new work"
        )
        self.operation_id, self.run_id = operation_id, run_id
        self.precharged = precharged


def reconcile(
    db: sqlite3.Connection,
    target: Target,
    run_id: str,
    operation_id: str,
    additional_usage: Mapping[str, int | float],
) -> None:
    """Mark the disputed call as abandoned. No result can enter a selector this way."""
    from .journal import _checked

    if not isinstance(additional_usage, Mapping) or set(additional_usage) - {
        "compute_units",
        "model_calls",
        "cost_usd",
        "tokens",
        "memory_mb",
    }:
        raise ValueError("supply only additional provider meter amounts")
    usage: dict[str, Any] = dict(additional_usage)
    db.execute("BEGIN IMMEDIATE")
    row = db.execute(
        "SELECT body,root FROM runs WHERE id=? AND name=?", (run_id, target.name)
    ).fetchone()
    if not row:
        raise KeyError(run_id)
    state = _checked(*row)
    if state["run_id"] != run_id or state["request"]["target"] != target.root:
        raise ValueError("selector reconciliation belongs to another target")
    receipt = {"operation_id": operation_id, "additional_usage": usage}
    info = state.get("learning", {})
    if info.get("settlement") is not None and digest(info["settlement"]) == digest(receipt):
        return
    if "result" in state or info.get("pending") != operation_id:
        raise ValueError("no matching unresolved selector evaluation")
    account = Ledger.resume(state["ledger"])
    failure = None
    try:
        account.child("recursion").child("callback").account_usage(**usage)
    except BudgetExceeded as error:
        # A real overrun revokes authority but remains part of the bill.
        failure = error
    info["settlement"] = receipt
    del info["pending"]
    info.pop("pending_compute_v1", None)
    state["ledger"] = account.checkpoint()
    db.execute(
        "UPDATE runs SET body=?,root=? WHERE id=?", (canonical_json(state), digest(state), run_id)
    )
    db.commit()
    if failure is not None:
        raise failure
