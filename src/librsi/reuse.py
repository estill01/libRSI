"""Decide whether to fund recursion from matched, fully priced local pilots.

These records describe a fixed use horizon. They never establish permission to
run an experiment, access another dataset, change a selector or deploy a result.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from statistics import mean
from typing import Any

from ._reuse_ceiling import ReuseBounds as ReuseBounds
from ._reuse_ceiling import ReuseCeiling as ReuseCeiling
from ._reuse_ceiling import screen_reuse as screen_reuse
from .experimental.evidence import _name
from .identity import FrozenMap, digest
from .objectives import _bound, _number, _paired, _reported


def _amount(value: float) -> Fraction:
    """Read validated charges and gains as their published decimal amounts."""
    return Fraction(str(value))


def _controls(names: Sequence[str]) -> tuple[str, ...]:
    if isinstance(names, (str, bytes)) or not isinstance(names, Sequence):
        raise ValueError("supply an ordered sequence of controls")
    return tuple(_name(name) for name in names)


@dataclass(frozen=True, slots=True)
class ReuseOutcome:
    """One arm on one independent stream. All values use the same utility unit.

    Changes are realized gains over no change, including zeros for declines and
    any losses before rollback. Evaluations include setup, failures and checks.
    Other cost is incremental to the evaluation tariff. Stress cost is an
    additional adverse price scenario, for example observed CPU consumption.
    """

    scope: str
    stream: str
    arm: str
    changes: Mapping[str, float]
    evaluations: int
    setup: int = 0
    other_cost: float = 0.0
    stress_cost: float = 0.0
    violations: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for value in (self.scope, self.stream, self.arm):
            _name(value)
        if not isinstance(self.changes, Mapping) or not self.changes:
            raise ValueError("expected realized changes for every job")
        # Validate amounts without rounding large integer receipts to binary floats.
        changes = {}
        for job, change in self.changes.items():
            _number(change)
            changes[_name(job)] = change
        if (
            type(self.evaluations) is not int
            or type(self.setup) is not int
            or self.setup < 0
            or self.evaluations - self.setup < len(changes)
            or _number(self.other_cost) < 0
            or _number(self.stress_cost) < 0
        ):
            raise ValueError("invalid effort or missing job evaluations")
        if isinstance(self.violations, str):
            raise ValueError("identify each protected failure by job")
        bad = tuple(_name(k) for k in self.violations)
        if len(set(bad)) != len(bad) or not set(bad) <= changes.keys():
            raise ValueError("invalid protected failures")
        object.__setattr__(self, "changes", FrozenMap(changes))
        object.__setattr__(self, "violations", tuple(sorted(bad)))

    def _net(self, price: Fraction) -> Fraction:
        gross = sum(map(_amount, self.changes.values()), Fraction())
        return (gross - price * self.evaluations - _amount(self.other_cost)) / len(self.changes)

    def _stress(self) -> Fraction:
        return _amount(self.stress_cost) / len(self.changes)

    def value(self, price: float, *, stress: bool = False) -> float:
        """Settle the decimal invoice before rounding the per-job result to float."""
        if _number(price) < 0:
            raise ValueError("negative evaluation price")
        net = self._net(_amount(price))
        return float(_reported(net - self._stress() if stress else net))

    def _record(self) -> dict[str, Any]:
        return dict(
            scope=self.scope,
            stream=self.stream,
            arm=self.arm,
            changes=self.changes,
            violations=self.violations,
            evaluations=self.evaluations,
            setup=self.setup,
            other_cost=self.other_cost,
            stress_cost=self.stress_cost,
        )


@dataclass(frozen=True, slots=True)
class ReuseDecision:
    """A recommendation at a specific measured horizon, separate from authorization."""

    scope: str
    jobs: int
    streams: int
    evidence_root: str
    effects: FrozenMap
    violations: int
    reasons: tuple[str, ...]
    capped_controls: tuple[str, ...] = ()

    def supports(self, scope: str, *, jobs: int) -> bool:
        return type(jobs) is int and self.scope == scope and self.jobs == jobs and not self.reasons

    def to_dict(self) -> dict[str, Any]:
        """Export the aggregate recommendation. Keep the original receipts for replay."""
        return dict(
            scope=self.scope,
            jobs=self.jobs,
            streams=self.streams,
            evidence_root=self.evidence_root,
            effects=self.effects.to_dict(),
            violations=self.violations,
            reasons=list(self.reasons),
            capped_controls=list(self.capped_controls),
        )


def assess_reuse(
    outcomes: Sequence[ReuseOutcome],
    *,
    scope: str,
    assignments: Mapping[str, Sequence[str]],
    price: float,
    controls: Sequence[str] = (),
    capped_controls: Sequence[str] = (),
    settings: int = 1,
    alpha: float = 0.05,
    minimum_net: float = 0.0,
    ceiling: ReuseCeiling | None = None,
) -> ReuseDecision:
    """Compare to ordinary search, equal-effort reinvestment and doing nothing.

    Supply the *predeclared* stream roster and any other matched controls.
    Extra controls match recursive evaluations exactly. Capped direct controls
    use no setup evaluations and may return unused calls on each stream.
    Only actual evaluations and additional receipts enter each bill.
    Settings counts all planned horizons, regimes, generations and looks.
    Repeated jobs within a stream contribute only one paired observation.
    This fixed-sample Student analysis assumes independent stream means.
    Integer receipts and the decimal representations of floats determine the
    bills, paired differences and means. Student intervals use floating point.
    Both the exact means and the reported bounds must clear the required margin.
    An optional preflight ceiling must describe this plan and bound each
    stream's nominal receipts. It can veto a pilot, never waive any check.
    """
    _name(scope)
    if (
        _number(price) < 0
        or _number(minimum_net) < 0
        or not 0 < _number(alpha) < 1
        or type(settings) is not int
        or settings < 1
    ):
        raise ValueError("invalid price, minimum or testing plan")
    equal = ("reinvest", *_controls(controls))
    capped = _controls(capped_controls)
    arms = ("recursive", "original", *equal, *capped)
    if len(set(arms)) != len(arms) or "unchanged" in arms:
        raise ValueError("duplicate or reserved control")
    if not isinstance(assignments, Mapping) or len(assignments) < 2:
        raise ValueError("need at least two independent streams")
    roster: dict[str, tuple[str, ...]] = {}
    seen: set[str] = set()
    for key, jobs in assignments.items():
        if isinstance(jobs, str) or not jobs:
            raise ValueError("supply job identities per stream")
        row = tuple(sorted(_name(job) for job in jobs))
        if len(row) != len(set(row)) or seen.intersection(row):
            raise ValueError("repeated job identity")
        seen.update(row)
        roster[_name(key)] = row
    horizons = {len(jobs) for jobs in roster.values()}
    if len(horizons) != 1:
        raise ValueError("a decision requires one common use horizon")
    horizon = horizons.pop()
    if ceiling is not None:
        if not isinstance(ceiling, ReuseCeiling) or set(ceiling.alternatives) != set(arms[1:]):
            raise ValueError("ceiling must cover the same direct controls as the pilot")
        checked = screen_reuse(
            scope=scope,
            jobs=horizon,
            recursive=ceiling.recursive,
            alternatives=ceiling.alternatives,
            minimum_net=minimum_net,
        )
        if ceiling != checked:
            raise ValueError("changed ceiling or mismatched pilot scope, horizon or minimum")
        ceiling = checked

    panel: dict[str, dict[str, ReuseOutcome]] = {s: {} for s in sorted(roster)}
    for outcome in outcomes:
        if (
            not isinstance(outcome, ReuseOutcome)
            or outcome.scope != scope
            or (
                outcome.stream not in panel
                or outcome.arm not in arms
                or outcome.arm in panel[outcome.stream]
                or tuple(outcome.changes) != roster[outcome.stream]
            )
        ):
            raise ValueError("unregistered, duplicate or unmatched observation")
        panel[outcome.stream][outcome.arm] = outcome
    for matched in panel.values():
        if matched.keys() != set(arms):
            raise ValueError("incomplete control or assignment")
        recursive = matched["recursive"]
        if (
            matched["original"].evaluations != recursive.evaluations - recursive.setup
            or matched["original"].setup != 0
            or matched["reinvest"].setup != 0
            or any(matched[k].evaluations != recursive.evaluations for k in equal)
        ):
            raise ValueError("original and reinvesting controls must match measured effort")
        if any(matched[k].setup or matched[k].evaluations > recursive.evaluations for k in capped):
            raise ValueError("capped controls require zero setup and at most the recursive effort")

    comparisons = settings * len(arms)
    effects = {}
    reasons = []
    violations = sum(len(m["recursive"].violations) for m in panel.values())
    if violations:
        reasons.append("protected-loss")
    tariff, minimum = _amount(price), _amount(minimum_net)
    invoices = [
        {k: (row._net(tariff), row._stress()) for k, row in matched.items()}
        for matched in panel.values()
    ]
    if ceiling is not None:
        reasons.extend("ceiling/" + k for k in ceiling.blockers)
        for k, bounds in {"recursive": ceiling.recursive, **ceiling.alternatives}.items():
            for matched, bill in zip(panel.values(), invoices, strict=True):
                receipt = matched[k]
                if not bounds._fits(
                    horizon, bill[k][0], tariff * receipt.setup, _amount(receipt.other_cost)
                ):
                    reasons.append("outside-bounds/" + k)
                    break
    for control in (*arms[1:], "unchanged"):
        differences, adverse = [], []
        for bill in invoices:
            current, surcharge = bill["recursive"]
            reference, extra = bill.get(control, (Fraction(), Fraction()))
            differences.append(current - reference)
            adverse.append(current - reference - surcharge + extra)
        # Center exact differences before rounding so a large common gain
        # cannot erase uncertainty. Keep the decision an aggregate report.
        result = _paired(differences, alpha=alpha, comparisons=comparisons)
        del result["deltas"]
        stressed = mean(adverse)
        result["stress"] = _reported(stressed)
        effects[control] = result
        if _bound(result, "lower") <= minimum or result["lower"] <= minimum_net:
            reasons.append("insufficient-net-gain/" + control)
        elif stressed <= minimum or result["stress"] <= minimum_net:
            reasons.append("cost-risk/" + control)
    root = digest(
        dict(
            version=3 if capped else 2,
            scope=scope,
            assignments=roster,
            price=price,
            alpha=alpha,
            settings=settings,
            minimum_net=minimum_net,
            arms=arms,
            **({"capped_controls": capped} if capped else {}),
            outcomes=[m[k]._record() for m in panel.values() for k in arms],
            **({"ceiling": ceiling.evidence_root} if ceiling is not None else {}),
        )
    )
    return ReuseDecision(
        scope, horizon, len(panel), root, FrozenMap(effects), violations, tuple(reasons), capped
    )
