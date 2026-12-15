"""Screen and independently measure contextual changes to the native search selector."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from fractions import Fraction
from typing import TYPE_CHECKING, Any

from ._strategy_evidence import checked_selector
from .comparison.paired import _student_multiplier
from .experimental import EvidenceLedger
from .experimental.evidence import _name
from .experimental.statistics import _number
from .identity import FrozenMap, digest
from .objectives import _bound, _units
from .recursion import (
    Configuration,
    FixedProbes,
    SelectorProblem,
    _Amount,
    _clears,
    _control_name,
    _control_plan,
    _controls,
    _delta,
    _display,
    _effect,
    _exact,
    _lower,
    _mean,
    _probe_limit,
    _put,
    _support,
    evaluate_direct,
    evaluate_selector,
)
from .resources import Budget, Cancelled, Ledger

if TYPE_CHECKING:
    from .strategy_memory import SelectorRevision


@dataclass(frozen=True, slots=True)
class ReuseEconomics:
    """One present-value unit for future downstream gains and today's experiment.

    A use is one future run of the downstream search. Historical acquisition
    expenditure is sunk. Include any prospective one-time costs in fixed_cost.
    The optional unconditional prior is an explicit host assumption.
    """

    uses_per_period: int
    periods: int
    value_per_unit: float
    cost_per_evaluation: float
    discount_rate: float = 0.0
    risk: float = 0.0
    fixed_cost: float = 0.0
    prior_gain: float | None = None

    def __post_init__(self) -> None:
        if (
            type(self.uses_per_period) is not int
            or self.uses_per_period < 0
            or type(self.periods) is not int
            or self.periods < 1
            or _number(self.value_per_unit) < 0
            or _number(self.cost_per_evaluation) <= 0
            or _number(self.discount_rate) < 0
            or not 0 <= _number(self.risk) <= 1
            or _number(self.fixed_cost) < 0
        ):
            raise ValueError("supply a finite horizon, reuse, risk and prospective unit costs")
        if self.prior_gain is not None:
            _number(self.prior_gain)
        _number(self.discounted_uses * self.value_per_unit)

    @property
    def discounted_uses(self) -> float:
        rate = self.discount_rate
        annuity = (
            self.periods if rate == 0 else -math.expm1(-self.periods * math.log1p(rate)) / rate
        )
        return float(self.uses_per_period * annuity)

    def benefit(self, gain: float) -> float:
        return _display(self._benefit(gain))

    def _benefit(self, gain: _Amount) -> _Amount:
        # Do not discount away adverse evidence through optimistic risk assumptions.
        if not isinstance(gain, Fraction) and abs(gain) < 2**53:
            value = self.discounted_uses * self.value_per_unit * gain
            if abs(value) < 2**53:
                return _number(value * (1 - self.risk) if value > 0 else value)
        uses = (
            _units(self.discounted_uses)
            if self.discount_rate
            else self.uses_per_period * self.periods
        )
        gross = _exact(gain) * uses * _units(self.value_per_unit)
        return gross * (1 - _units(self.risk)) if gross > 0 else gross

    def effort(self, evaluations: int) -> float:
        return _display(self._effort(evaluations, exact=True))

    def _effort(self, evaluations: int, *, exact: bool = False) -> _Amount:
        if not exact:
            cost = self.fixed_cost + self.cost_per_evaluation * evaluations
            if abs(cost) < 2**53:
                return _number(cost)
        return _units(self.fixed_cost) + _units(self.cost_per_evaluation) * evaluations


@dataclass(frozen=True, slots=True)
class ContextualStudy:
    """Portable recommendation. A qualified comparison never changes a serving pointer."""

    selector: FrozenMap
    stop_reason: str
    cost: int
    effort_cost: float
    plan: FrozenMap
    forecast: FrozenMap
    evidence: FrozenMap
    development: FrozenMap | None
    qualification: FrozenMap | None
    confirmation: FrozenMap | None
    revision: SelectorRevision | None
    failure: FrozenMap | None

    @property
    def qualified(self) -> bool:
        return self.stop_reason == "qualified"

    @property
    def cumulative_gain(self) -> float:
        # These stages measure the same intervention. Never add their effects.
        if self.qualified and self.confirmation is not None:
            return self.confirmation["effect"]["mean"]
        return 0.0

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap(
            {
                "schema": self.plan["schema"],
                "selector": self.selector,
                "qualified": self.qualified,
                "stop_reason": self.stop_reason,
                "cost": self.cost,
                "effort_cost": self.effort_cost,
                "cumulative_gain": self.cumulative_gain,
                "plan": self.plan,
                "forecast": self.forecast,
                "development": self.development,
                "qualification": self.qualification,
                "confirmation": self.confirmation,
                "revision": self.revision.to_dict() if self.revision else None,
                "failure": self.failure,
                "evidence": self.evidence,
            }
        ).to_dict()


def _tasks(tasks: Sequence[SelectorProblem]) -> tuple[list[str], list[dict[str, Any]]]:
    """A lifted problem cannot disguise its child as an independent measurement."""
    ids = []
    descriptors = []
    for problem in tasks:
        if not isinstance(problem, SelectorProblem):
            raise ValueError("supply registered SelectorProblem tasks")
        node: SelectorProblem | None = problem
        lineage = []
        while node is not None:
            ids.append(_name(node.name))
            lineage.append(
                [
                    node.name,
                    node.space.root,
                    node.seed,
                    node.trials,
                    node.baseline,
                    node.gain_index,
                    node.cost_weight,
                ]
            )
            if node._target is not None:
                # Seal the actual incumbent exclusion and portfolio alongside
                # the seeds and allowances of the matched downstream arms.
                lineage[-1].append(node._target.identity)
            node = node.child
        descriptors.append(
            {"id": problem.name, "root": digest(lineage), "maximum": problem.maximum}
        )
    return ids, descriptors


def _settle(economics: ReuseEconomics, evaluations: int, value: _Amount) -> tuple[_Amount, _Amount]:
    """Price the same lower limit that cleared the comparison."""
    effort = economics._effort(evaluations, exact=isinstance(value, Fraction))
    if isinstance(effort, Fraction):
        value = _exact(value)
        if not economics.discount_rate:
            return effort, value - effort
    # A floating discount estimate still needs the roundoff guard.
    # A few rounding units in a product such as 3 × 0.10 must never
    # turn a break-even comparison into authorization to spend.
    difference = value - effort
    tolerance = 4 * max(math.ulp(value), math.ulp(effort))
    return effort, 0.0 if -tolerance <= difference <= tolerance else difference


def _forecast(
    proposals: Sequence[SelectorRevision],
    economics: ReuseEconomics,
    *,
    development: int,
    protected: int,
    alpha: float,
    minimum_gain: float,
    direct_cost: int = 0,
) -> tuple[dict[str, Any], tuple[SelectorRevision, ...]]:
    """Require every funded candidate to cover the whole proposed comparison."""
    estimates: list[dict[str, Any]] = []
    supported: list[tuple[_Amount, SelectorRevision]] = []
    benefits: dict[str, _Amount] = {}
    for revision in proposals:
        # Repeated measurements of a single problem cannot buy more support.
        count = min(revision.sample_count, len(set(revision.training_ids)))
        estimate: dict[str, Any] = {
            "revision": revision.root,
            "support": count,
            "expected_gain": revision.expected_gain,
            "variance": revision.variance,
            "success_probability": revision.success_probability,
            "lower": None,
            "gain": None,
            "benefit": None,
        }
        if "forecast_ratios" in revision.evidence:
            estimate["ratios"] = revision.evidence["forecast_ratios"].to_dict()
        lower: _Amount | None = None
        settle = bool(direct_cost or revision.context.cost_weight)
        if count >= 3:
            scale = _student_multiplier(count - 1, alpha / len(proposals), 2)
            spread = _bound(estimate, "variance") if "ratios" in estimate else revision.variance
            radius = scale * math.sqrt(spread / count)
            if settle or "ratios" in estimate or max(abs(revision.expected_gain), radius) >= 2**53:
                center = (
                    _bound(estimate, "expected_gain")
                    if "ratios" in estimate
                    else _exact(revision.expected_gain)
                )
                lower = center - _units(radius)
            else:
                lower = revision.expected_gain - radius
            _put(estimate, "lower", lower)
        gain = lower if economics.prior_gain is None else economics.prior_gain
        if gain is not None:
            value = economics._benefit(_exact(gain) if settle else gain)
            _put(estimate, "gain", gain)
            _put(estimate, "benefit", value)
            benefits[revision.root] = value
            if _exact(gain) > _exact(minimum_gain):
                supported.append((value, revision))
        estimates.append(estimate)

    def quote(count: int) -> int:
        return (count + 1) * development + 2 * protected + direct_cost

    # Rank entirely from the frozen historical forecasts. A weak additional
    # arm must not make a smaller, worthwhile comparison unaffordable.
    eligible: list[SelectorRevision] = []
    for value, revision in sorted(supported, key=lambda row: (-row[0], row[1].root)):
        if _settle(economics, quote(len(eligible) + 1), value)[1] <= 0:
            break
        eligible.append(revision)
    required = quote(max(1, len(eligible)))
    # Development can pick any of the admitted revisions. Report the least
    # favorable forecast among them, or the best declined opportunity.
    eligible_roots = [revision.root for revision in eligible]
    benefit = min(
        (benefits[root] for root in eligible_roots),
        default=max(benefits.values(), default=None),
    )
    summary: dict[str, Any] = {
        "source": "history" if economics.prior_gain is None else "explicit-prior",
        "assumptions": asdict(economics),
        "estimates": estimates,
        "discounted_uses": economics.discounted_uses,
        "required_evaluations": required,
        "benefit": None,
        "expected_net": None,
        "eligible": eligible_roots,
    }
    effort, net = _settle(economics, required, benefit if benefit is not None else 0.0)
    _put(summary, "effort_cost", effort)
    if benefit is not None:
        _put(summary, "benefit", benefit)
        _put(summary, "expected_net", net)
    return summary, tuple(eligible)


def _contrasts(
    direct: Mapping[str, str], rows: Mapping[str, list[dict[str, Any]]], winner: str
) -> dict[str, list[_Amount]]:
    """Every control faces the same frozen finalist on the same tasks."""
    changes = {
        name: [_delta(a, b, settle=True) for a, b in zip(rows[winner], rows[root], strict=True)]
        for root, name in direct.items()
    }
    changes["unchanged"] = [_delta(a, settle=True) for a in rows[winner]]
    return changes


class _Comparison:
    """Each stage opens once. Every attempted downstream search keeps its bill."""

    def __init__(
        self,
        account: Ledger,
        registry: EvidenceLedger,
        plan: FrozenMap,
        initial: FrozenMap,
        controls: Sequence[str | FixedProbes],
    ):
        self.account, self.registry, self.plan, self.initial = account, registry, plan, initial
        self.controls = {
            m.root if isinstance(m, FixedProbes) else digest(["direct-search/v1", m]): m
            for m in controls
        }
        self.reports: dict[str, dict[str, Any]] = {}
        self.means: dict[str, _Amount] = {}
        self.direct_means: dict[str, _Amount] = {}
        self.failure: FrozenMap | None = None

    def measure(
        self,
        stage: str,
        tasks: Sequence[SelectorProblem],
        revisions: Sequence[SelectorRevision],
    ) -> bool:
        train = stage == "development"
        reservation = f"{stage}:{digest(self.plan)}"
        direct = {root: _control_name(m) for root, m in self.controls.items()}
        seal = self.registry.seal(
            reservation,
            candidates=[digest(self.initial), *(r.root for r in revisions), *direct],
            scorer=digest(self.plan),
        )
        self.registry.expose(
            reservation,
            "selector-screen" if train else "independent-comparison",
            purpose="development" if train else "assessment",
        )
        rows: dict[str, list[dict[str, Any]]] = {}
        report: dict[str, Any] = {
            "tasks": [p.name for p in tasks],
            "seal": seal,
            "cost": 0,
            "observations": rows,
        }
        if direct:
            report["direct"] = {k: v for v, k in direct.items()}
        self.reports[stage] = report
        owner = self.account.child(stage)
        arms = [(digest(self.initial), self.initial), *((r.root, r.selector) for r in revisions)]
        arms.extend((root, self.initial) for root in direct)
        for root, selector in arms:
            samples: list[dict[str, Any]] = []
            rows[root] = samples
            for problem in tasks:
                method = self.controls.get(root)
                maximum = _probe_limit(method, problem.maximum) if method else problem.maximum
                arm = owner.child(root).child(problem.name, Budget(evaluations=maximum))
                try:
                    if method is not None:
                        result = evaluate_direct(
                            method, problem, ledger=arm, family=self.plan["native_family"]
                        )
                    else:
                        result = evaluate_selector(
                            selector, problem, ledger=arm, family=self.plan["native_family"]
                        )
                    arm.check()
                    _number(result["utility"])
                except Cancelled:
                    raise
                except Exception as exc:
                    self.failure = FrozenMap(
                        {
                            "stage": stage,
                            "task": problem.name,
                            "arm": root,
                            "error": type(exc).__name__,
                            "cost": arm.usage["evaluations"],
                        }
                    )
                    report["cost"] = owner.usage["evaluations"]
                    return False
                samples.append(
                    {
                        "task": problem.name,
                        "seed": problem.seed,
                        "maximum": maximum,
                        **result,
                    }
                )
        report["cost"] = owner.usage["evaluations"]
        control = rows[digest(self.initial)]
        # The original unpriced protocol has no direct control. When
        # comparing paid searches or alternatives, the same decimal basis
        # must cover every arm, including the incumbent and doing nothing.
        settle = bool(direct) or any(task.cost_weight for task in tasks)
        deltas = {
            revision.root: [
                _delta(b, a, settle=settle)
                for a, b in zip(control, rows[revision.root], strict=True)
            ]
            for revision in revisions
        }
        report["deltas"] = {k: list(map(_display, values)) for k, values in deltas.items()}
        if train:
            self.means = {k: _mean(v) for k, v in deltas.items()}
            report["means"] = {k: _display(v) for k, v in self.means.items()}
            if direct:
                # The difference between two finalists is invariant to a
                # common comparator. Never use a protected row to pick one.
                winner = max(self.means, key=self.means.__getitem__)
                peers = _contrasts(direct, rows, winner)
                self.direct_means = {k: _mean(v) for k, v in peers.items()}
                report["direct_means"] = {k: _display(v) for k, v in self.direct_means.items()}
        else:
            finalist = revisions[0].root
            contrasts = {"incumbent": deltas[finalist]}
            if direct:
                contrasts.update(_contrasts(direct, rows, finalist))
            effects = {
                k: _effect(v, alpha=self.plan["alpha"], comparisons=2 * len(contrasts))
                for k, v in contrasts.items()
            }
            report["effect"] = effects["incumbent"]
            if direct:
                report["effects"] = effects
            report["accepted"] = all(
                _clears(e, self.plan["minimum_gain"]) for e in effects.values()
            )
        return True


def optimize_contextual(
    development: Sequence[SelectorProblem],
    qualification: Sequence[SelectorProblem],
    confirmation: Sequence[SelectorProblem],
    *,
    proposals: Sequence[SelectorRevision],
    ledger: Ledger,
    economics: ReuseEconomics | None = None,
    initial: Configuration | None = None,
    reserve_evaluations: int = 0,
    minimum_gain: float = 0.0,
    alpha: float = 0.05,
    family: str = "general",
    version: str = "1",
    features: Mapping[str, Any] | None = None,
    native_family: str = "",
    evidence: EvidenceLedger | None = None,
    direct_controls: Sequence[str | FixedProbes] = (),
) -> ContextualStudy:
    """Choose one finalist using development and require two downstream wins.

    Inputs are immutable public task descriptions with host-owned evaluators.
    Training, development, qualification and confirmation task identities must
    be disjoint, including the leaves of lifted problems. Retain the evidence
    ledger to prevent previously reserved workloads entering a later study.
    FixedProbes execute exactly their declared order and pay for each attempt.
    """
    from .strategy_memory import SelectorRevision

    ledger.check()
    if not 0 < _number(alpha) < 1 or _number(minimum_gain) < 0:
        raise ValueError("supply a positive error budget below one and nonnegative minimum gain")
    if type(reserve_evaluations) is not int or reserve_evaluations < 0:
        raise ValueError("reserve a nonnegative number of downstream evaluations")
    if economics is not None and not isinstance(economics, ReuseEconomics):
        raise ValueError("supply explicit reuse economics")
    if not isinstance(native_family, str) or native_family.strip() != native_family:
        raise ValueError("use a normalized native search family")
    _name(family)
    _name(version)
    incumbent = checked_selector(initial)
    groups = {
        "development": tuple(development),
        "qualification": tuple(qualification),
        "confirmation": tuple(confirmation),
    }
    workloads = {k: _tasks(v) for k, v in groups.items()}
    controls = _controls(direct_controls)
    direct_cost = 0
    if controls:
        for problems in groups.values():
            for problem in problems:
                if problem.child is not None:
                    raise ValueError("direct controls need point-level search problems")
                _support(
                    problem.space,
                    controls,
                    trials=problem.trials,
                    exclude=problem._target.exclude if problem._target else (),
                )
                direct_cost += sum(_probe_limit(m, problem.trials) for m in controls)
    ids = [task for keys, _ in workloads.values() for task in keys]
    if len(ids) != len(set(ids)):
        raise ValueError("downstream tasks must have unique disjoint identities across all splits")
    candidates = tuple(proposals)
    if not all(isinstance(r, SelectorRevision) for r in candidates):
        raise ValueError("supply versioned selector revisions")
    training = {key for r in candidates for key in r.training_ids}
    probe_sources: set[str] = set()
    for method in controls:
        if isinstance(method, FixedProbes):
            training.update(method.training_ids)
            probe_sources.update(method._references)
    task_keys = set(map(digest, ids))
    if (
        training.intersection(ids)
        or probe_sources.intersection(ids)
        or probe_sources.intersection(task_keys)
    ):
        raise ValueError("training identities overlap downstream tasks")
    protected_ids = set(workloads["qualification"][0]) | set(workloads["confirmation"][0])
    if any(protected_ids.intersection(r.context.ids) for r in candidates):
        raise ValueError("proposal generation cannot use independent qualification or confirmation")
    registry = EvidenceLedger() if evidence is None else evidence
    prior = registry.to_dict()["splits"]
    training_keys = {digest(key): key for key in training}
    for split in prior.values():
        recorded = {*split["ids"], *split["families"], *split["payloads"]}
        reused = recorded.intersection(training_keys)
        if recorded.intersection(task_keys) or (
            split["protected"] and (reused or recorded.intersection(probe_sources))
        ):
            raise ValueError("tasks overlap previously reserved independent evidence")
        for key in reused:
            del training_keys[key]
    registered = _control_plan(controls)
    plan = FrozenMap(
        {
            "schema": 3 if "fixed_probes" in registered else (2 if controls else 1),
            **registered,
            "initial": incumbent,
            "family": family,
            "version": version,
            "features": features,
            "native_family": native_family,
            "alpha": alpha,
            "minimum_gain": minimum_gain,
            "economics": asdict(economics) if economics is not None else None,
            "reserve_evaluations": reserve_evaluations,
            "training_ids": sorted(training),
            "tasks": {k: descriptors for k, (_, descriptors) in workloads.items()},
            "proposals": [r.root for r in candidates],
        }
    )
    forecast: dict[str, Any] = {}
    comparison: _Comparison | None = None
    selected: SelectorRevision | None = None

    def finish(reason: str) -> ContextualStudy:
        cost = int(comparison.account.usage["evaluations"]) if comparison else 0

        def report(key: str) -> FrozenMap | None:
            return (
                FrozenMap(comparison.reports[key])
                if comparison and key in comparison.reports
                else None
            )

        return ContextualStudy(
            selected.selector if selected and reason == "qualified" else incumbent,
            reason,
            cost,
            economics.effort(cost) if economics and comparison else 0.0,
            plan,
            FrozenMap(forecast),
            FrozenMap(registry.to_dict()),
            report("development"),
            report("qualification"),
            report("confirmation"),
            selected,
            comparison.failure if comparison else None,
        )

    if any(len(tasks) < 2 for tasks in groups.values()):
        return finish("insufficient-tasks")
    if any(r.initial_root != digest(incumbent) for r in candidates):
        return finish("stale-revision")
    unique: dict[str, SelectorRevision] = {}
    for r in candidates:
        key = digest(r.selector)
        if key != digest(incumbent):
            unique.setdefault(key, r)
    if not unique:
        return finish("no-proposals")
    if economics is None:
        return finish("missing-economics")
    if any(
        r.native_family != native_family
        or not r.compatible(task, family=family, version=version, features=features)
        for r in unique.values()
        for tasks in groups.values()
        for task in tasks
    ):
        return finish("incompatible-context")
    forecast, eligible = _forecast(
        tuple(unique.values()),
        economics,
        development=sum(p.maximum for p in groups["development"]),
        protected=sum(
            p.maximum for name in ("qualification", "confirmation") for p in groups[name]
        ),
        alpha=alpha,
        minimum_gain=minimum_gain,
        direct_cost=direct_cost,
    )
    if not eligible:
        return finish("insufficient-support" if forecast["benefit"] is None else "not-worthwhile")
    required = forecast["required_evaluations"]
    if ledger.remaining_evaluations < reserve_evaluations + required:
        return finish("insufficient-budget")
    # The reservation protects the caller's downstream allowance from every
    # child. Release it even when a nested evaluator fails or is cancelled.
    # Hosts that already supply a capped child can checkpoint between calls.
    hold = ledger.reserve(evaluations=reserve_evaluations) if reserve_evaluations else nullcontext()
    with hold as protected:
        try:
            label = digest(["contextual", plan, ledger.usage["evaluations"]])
            account = ledger.child(label, Budget(evaluations=required))
            # A training task stays ineligible as a future holdout even if a
            # later memory snapshot no longer contains its observation.
            if training_keys:
                history = sorted(training_keys.values())
                registry.reserve(
                    f"training:{digest(history)}", history, families=history, protected=False
                )
            for name, (keys, _) in workloads.items():
                registry.reserve(
                    f"{name}:{digest(plan)}", keys, families=keys, protected=name != "development"
                )
            comparison = _Comparison(account, registry, plan, incumbent, controls)
            if not comparison.measure("development", groups["development"], eligible):
                return finish("evaluation-failed")
            means = comparison.means
            selected = max(eligible, key=lambda r: means[r.root])
            if _exact(means[selected.root]) <= _exact(minimum_gain):
                return finish("no-development-gain")
            if any(_exact(v) <= _exact(minimum_gain) for v in comparison.direct_means.values()):
                return finish("direct-control")
            for stage in ("qualification", "confirmation"):
                if not comparison.measure(stage, groups[stage], (selected,)):
                    return finish("evaluation-failed")
                if not comparison.reports[stage]["accepted"]:
                    return finish(stage + "-failed")
            if controls:
                floor = min(
                    _exact(_lower(effect))
                    for stage in ("qualification", "confirmation")
                    for effect in comparison.reports[stage]["effects"].values()
                )
                benefit = economics._benefit(floor)
                cost, net = _settle(economics, int(account.usage["evaluations"]), benefit)
                payment: dict[str, Any] = {}
                _put(payment, "gain_lower", floor)
                _put(payment, "benefit", benefit)
                _put(payment, "effort", cost)
                _put(payment, "net", net)
                comparison.reports["confirmation"]["repayment"] = payment
                if net <= 0:
                    return finish("unrecovered-cost")
            return finish("qualified")
        finally:
            if protected is not None:
                protected.settle(evaluations=0)
