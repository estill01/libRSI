"""Decide whether to fund recursion from matched, fully priced local pilots.

These records describe a fixed use horizon. They never establish permission to
run an experiment, access another dataset, change a selector or deploy a result.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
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
    Only an explicitly registered direct control may supply job_evaluations.
    Its counts exclude setup and must include each job, even for zero calls.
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
    job_evaluations: Mapping[str, int] | None = field(default=None, kw_only=True, repr=False)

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
            or self.evaluations < self.setup
            or (self.job_evaluations is None and self.evaluations - self.setup < len(changes))
            or _number(self.other_cost) < 0
            or _number(self.stress_cost) < 0
        ):
            raise ValueError("invalid effort or missing job evaluations")
        if self.job_evaluations is not None:
            if self.arm in ("recursive", "original", "reinvest", "unchanged") or not isinstance(
                self.job_evaluations, Mapping
            ):
                raise ValueError("only direct controls accept per-job evaluation counts")
            counts = dict(self.job_evaluations)
            if (
                counts.keys() != changes.keys()
                or any(type(n) is not int or n < 0 for n in counts.values())
                or self.setup + sum(counts.values()) != self.evaluations
            ):
                raise ValueError(
                    "supply a nonnegative count for each job that reconciles with setup"
                )
            object.__setattr__(self, "job_evaluations", FrozenMap(counts))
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
        row: dict[str, Any] = dict(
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
        if self.job_evaluations is not None:
            row["job_evaluations"] = self.job_evaluations
        return row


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
    direct_controls: tuple[str, ...] = ()
    accounting: FrozenMap | None = field(default=None, kw_only=True, repr=False)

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
            **({"direct_controls": list(self.direct_controls)} if self.direct_controls else {}),
            **({"accounting": self.accounting.to_dict()} if self.accounting is not None else {}),
        )


def _summary(values: list[Fraction], alpha: float, comparisons: int) -> dict[str, Any]:
    """Keep exact paired comparisons without reporting individual stream results."""
    result = _paired(values, alpha=alpha, comparisons=comparisons)
    del result["deltas"]
    return result


def _amounts(values: Mapping[str, Fraction]) -> tuple[dict[str, float], dict[str, list[int]]]:
    """Preserve a ratio only when the published decimal cannot reproduce the bill."""
    amounts = {key: _reported(value) for key, value in values.items()}
    ratios = {
        key: [value.numerator, value.denominator]
        for key, value in values.items()
        if _amount(amounts[key]) != value
    }
    return amounts, ratios


def _accounting(
    panel: Mapping[str, Mapping[str, ReuseOutcome]],
    invoices: Sequence[Mapping[str, tuple[Fraction, Fraction]]],
    *,
    root: str,
    price: Fraction,
    minimum: Fraction,
    jobs: int,
    stress_ratios: dict[str, list[int]],
) -> FrozenMap:
    """Decompose the existing bills. This diagnostic never enters the decision."""
    totals = {}
    recursive_gross = Fraction()
    alternatives: dict[str, ReuseBounds] = {}
    count = len(invoices)
    for name in next(iter(panel.values())):
        rows = [m[name] for m in panel.values()]
        evaluations = sum(r.evaluations for r in rows)
        fees = sum((_amount(r.other_cost) for r in rows), Fraction()) / jobs
        cost = price * evaluations / jobs + fees
        net = sum((bill[name][0] for bill in invoices), Fraction()) / count
        adverse = sum((bill[name][1] for bill in invoices), Fraction()) / count
        gross = net + cost
        stressed = net - adverse
        amounts, ratios = _amounts(
            dict(
                gross=gross,
                other_cost=fees,
                cost=cost,
                stress_cost=cost + adverse,
                net=net,
                stress_net=stressed,
            )
        )
        totals[name] = dict(
            evaluations=evaluations,
            setup=sum(r.setup for r in rows),
            **amounts,
            **({"ratios": ratios} if ratios else {}),
        )
        if name == "recursive":
            recursive_gross = gross
        else:
            alternatives[name] = ReuseBounds(source=root, setup_cost=0, net_per_job=stressed)

    # One fixed panel at the observed horizon, in average utility per job.
    # Setup is already in the control bills. No volume extrapolation.
    limit = screen_reuse(
        scope="fixed-decisions/" + root,
        jobs=1,
        recursive=ReuseBounds(source=root, setup_cost=0, net_per_job=recursive_gross),
        alternatives=alternatives,
        minimum_net=minimum,
    )
    upper, limits = _amounts(limit.upper_per_job)
    return FrozenMap(
        dict(
            schema="librsi.reuse-accounting/v1",
            total_jobs=jobs,
            arms=totals,
            **({"stress_mean_ratios": stress_ratios} if stress_ratios else {}),
            zero_cost=dict(
                evidence_root=limit.evidence_root,
                upper=upper,
                **({"ratios": limits} if limits else {}),
                blockers=list(limit.blockers),
            ),
        )
    )


def assess_reuse(
    outcomes: Sequence[ReuseOutcome],
    *,
    scope: str,
    assignments: Mapping[str, Sequence[str]],
    price: float,
    controls: Sequence[str] = (),
    capped_controls: Sequence[str] = (),
    direct_controls: Sequence[str] = (),
    settings: int = 1,
    alpha: float = 0.05,
    minimum_net: float = 0.0,
    ceiling: ReuseCeiling | None = None,
    include_accounting: bool = False,
) -> ReuseDecision:
    """Compare to ordinary search, equal-effort reinvestment and doing nothing.

    Supply the *predeclared* stream roster and any other matched controls.
    Extra controls match recursive evaluations exactly. Capped direct controls
    use no setup evaluations and may return unused calls on each stream.
    Additional direct_controls can spend on setup, skip probes on any job
    and return unused calls within the recursive stream's total. These arms
    require job_evaluations. Registering any of them tests both nominal and
    stressed lower bounds against every alternative, even with zero stress.
    Only actual evaluations and additional receipts enter each bill.
    Settings counts all planned horizons, regimes, generations and looks.
    Repeated jobs within a stream contribute only one paired observation.
    This fixed-sample Student analysis assumes independent stream means.
    Integer receipts and the decimal representations of floats determine the
    bills, paired differences and means. Student intervals use floating point.
    Both the exact means and the reported bounds must clear the required margin.
    An optional preflight ceiling must describe this plan and bound each
    stream's nominal receipts. It can veto a pilot, never waive any check.

    Set include_accounting to report aggregate evaluation and setup counts,
    per-job gains, charges and net values. Rounded decimal amounts have
    companion numerator/denominator pairs in ratios. The zero_cost limit
    waives every recursive charge while billing each control at its stressed
    price. It holds all observed choices fixed, grants no permission, and
    cannot change the decision or turn a negative result into support.
    """
    if type(include_accounting) is not bool:
        raise ValueError("include_accounting must be a boolean")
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
    direct = _controls(direct_controls)
    arms = ("recursive", "original", *equal, *capped, *direct)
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
        if (outcome.arm in direct) != (outcome.job_evaluations is not None):
            raise ValueError("job_evaluations are required for direct controls only")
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
        if any(matched[k].evaluations > recursive.evaluations for k in direct):
            raise ValueError("direct controls including setup cannot exceed the recursive effort")

    # Every arm except recursion supplies a contrast, plus unchanged. In v4
    # reserve both scenarios up front, irrespective of the observed surcharges.
    comparisons = settings * len(arms) * (2 if direct else 1)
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
    stress_ratios = {}
    for control in (*arms[1:], "unchanged"):
        differences, adverse = [], []
        for bill in invoices:
            current, surcharge = bill["recursive"]
            reference, extra = bill.get(control, (Fraction(), Fraction()))
            differences.append(current - reference)
            adverse.append(current - reference - surcharge + extra)
        # Center exact differences before rounding so a large common gain
        # cannot erase uncertainty. Keep the decision an aggregate report.
        result = _summary(differences, alpha, comparisons)
        if direct:
            stress = _summary(adverse, alpha, comparisons)
            result["stress_effect"] = stress
            result["stress"] = stress["mean"]
            stress_failed = _bound(stress, "lower") <= minimum or stress["lower"] <= minimum_net
        else:
            # Preserve historical v2/v3 decisions and their stress-mean screen.
            stressed = mean(adverse)
            result["stress"] = _reported(stressed)
            if include_accounting and _amount(result["stress"]) != stressed:
                stress_ratios[control] = [stressed.numerator, stressed.denominator]
            stress_failed = stressed <= minimum or result["stress"] <= minimum_net
        effects[control] = result
        if _bound(result, "lower") <= minimum or result["lower"] <= minimum_net:
            reasons.append("insufficient-net-gain/" + control)
        elif stress_failed:
            reasons.append("cost-risk/" + control)
    root = digest(
        dict(
            version=4 if direct else (3 if capped else 2),
            scope=scope,
            assignments=roster,
            price=price,
            alpha=alpha,
            settings=settings,
            minimum_net=minimum_net,
            arms=arms,
            **({"capped_controls": capped} if capped else {}),
            **({"direct_controls": direct} if direct else {}),
            outcomes=[m[k]._record() for m in panel.values() for k in arms],
            **({"ceiling": ceiling.evidence_root} if ceiling is not None else {}),
        )
    )
    return ReuseDecision(
        scope,
        horizon,
        len(panel),
        root,
        FrozenMap(effects),
        violations,
        tuple(reasons),
        capped,
        direct,
        accounting=_accounting(
            panel,
            invoices,
            root=root,
            price=tariff,
            minimum=minimum,
            jobs=horizon * len(roster),
            stress_ratios=stress_ratios,
        )
        if include_accounting
        else None,
    )
