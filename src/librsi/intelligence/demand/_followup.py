"""Absolute measurements for one recipient. Economic realization is a separate check."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from typing import ClassVar

from ...discovery.economics import _amount
from ...discovery.learning import Episode
from ...discovery.records import number
from ...identity import digest
from ...objectives import _units
from ..contracts import _Message, _name, _pin
from ..opportunities import _timestamp
from ..selection import Offer, Selection
from ._leads import Check, Permit, _allowed
from ._menu import Alternative, _menu
from ._needs import Demand


def _integer(value: int) -> int:
    if type(value) is not int or abs(value) >= 2**53:
        raise ValueError("supply a bounded integer reading")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class Window(_Message):
    """One prospective observation period. Values are integers divided by scale."""

    schema: ClassVar[str] = "librsi.followup-window/v1"
    demand: str
    selection: str
    intervention: str
    start: int
    end: int
    scale: int
    estimate: int | None

    def __post_init__(self) -> None:
        for key in (self.demand, self.selection, self.intervention):
            _pin(key)
        _timestamp(self.start)
        _timestamp(self.end)
        if self.start >= self.end or _integer(self.scale) < 1:
            raise ValueError("empty period or invalid scale")
        if self.estimate is not None:
            _integer(self.estimate)


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome(_Message):
    """Measured primary mean, without a causal or monetary claim."""

    schema: ClassVar[str] = "librsi.followup-outcome/v1"
    window: str
    evidence: str
    status: str
    samples: int
    actual: int | None

    def __post_init__(self) -> None:
        _pin(self.window)
        _pin(self.evidence)
        if _integer(self.samples) < 0:
            raise ValueError("negative sample count")
        if self.status in ("withdrawn", "unknown"):
            if self.samples or self.actual is not None:
                raise ValueError("no numbers for unavailable observations")
        elif self.status in ("observed", "adverse") and self.samples and self.actual is not None:
            _integer(self.actual)
        else:
            raise ValueError("supply samples and an actual reading or an unavailable status")


def followup(
    demand: Demand,
    alternatives: Sequence[Alternative],
    decision: Selection,
    window: Window,
    outcome: Outcome,
    *,
    expected_window: str,
    expected_outcome: str,
    now: int,
) -> dict[str, object]:
    """Verify host-pinned records and reconcile an absolute primary mean.

    Preserve the host's adverse label even if the primary target is met.
    Unknown and withdrawn reports never become zero gains or training data.
    """
    _timestamp(now)
    if (
        type(window) is not Window
        or type(outcome) is not Outcome
        or type(decision) is not Selection
        or window.root != _pin(expected_window)
        or outcome.root != _pin(expected_outcome)
        or outcome.window != window.root
        or window.demand != demand.root
        or window.selection != decision.root
        or decision.choice is None
    ):
        raise ValueError("wrong observation, registration, demand or intervention decision")
    menu, binding = _menu(demand, alternatives)
    if (
        decision.binding != binding
        or decision.context.get("scope") != demand.target.root
        or set(decision.estimates) != {item.offer.name for item in menu}
    ):
        raise ValueError("different comparison")
    decision.validate()
    # Selection also supports arbitrary caller bindings. Verify the quoted
    # terms themselves, allowing only additional eligibility holds at review.
    for item in menu:
        original = item.offer
        reviewed = Offer(**decision.estimates[original.name]["offer"])
        if (
            not set(original.blocked).issubset(reviewed.blocked)
            or replace(reviewed, blocked=original.blocked).root != original.root
        ):
            raise ValueError("different offer in registered comparison")
    if now < window.end and outcome.status != "withdrawn":
        raise ValueError("observation window not complete")
    metric = demand.target.objective.priorities[0]
    met = error = None
    if outcome.actual is not None:
        direction = demand.target.objective.direction(metric)
        met = (
            direction * (Fraction(outcome.actual, window.scale) - _units(demand.target.desired))
            >= 0
        )
        if window.estimate is not None:
            error = direction * (outcome.actual - window.estimate)
    return dict(
        window=window.root,
        outcome=outcome.root,
        metric=metric,
        unit=demand.target.unit,
        baseline=demand.target.baseline,
        intervention=window.intervention,
        scale=window.scale,
        estimate=window.estimate,
        actual=outcome.actual,
        samples=outcome.samples,
        status=outcome.status,
        primary_met=met,
        signed_error=error,
        investigate=outcome.status == "adverse" or met is False,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Realization:
    """Owner-attested matched utility in the planning currency, before expenses."""

    window: str
    outcome: str
    family: str
    evidence: str
    before: float
    after: float
    cost: float
    uncertainty: float
    role: str
    elapsed: float | None = None

    def __post_init__(self) -> None:
        for pin in (self.window, self.outcome, self.evidence):
            _pin(pin)
        _name(self.family)
        if self.role != "development":
            raise PermissionError("only development comparisons may inform learning")
        number(self.before)
        number(self.after)
        _amount(self.cost)
        _amount(self.uncertainty)
        if self.elapsed is not None:
            _amount(self.elapsed)

    @property
    def root(self) -> str:
        return digest(["librsi.realization/v1", asdict(self)])


def episode(
    demand: Demand,
    alternatives: Sequence[Alternative],
    decision: Selection,
    window: Window,
    outcome: Outcome,
    value: Realization,
    *,
    permit: Permit,
    now: int,
) -> Episode:
    """Project one permitted development pair onto the native acquisition policy.

    The owner attests the registration, executed assignment, measurement,
    control, conversion, expenses and lineage together. No forecast, target
    miss or absolute reading is automatically converted into money.
    """
    if type(value) is not Realization:
        raise TypeError("supply an explicit matched comparison")
    check = Check(demand.root, "learn-outcome", value.root)
    if not _allowed(permit, check):
        raise PermissionError("development use is not authorized")
    followup(
        demand,
        alternatives,
        decision,
        window,
        outcome,
        expected_window=value.window,
        expected_outcome=value.outcome,
        now=now,
    )
    if outcome.actual is None:
        raise ValueError("unavailable observation cannot train a policy")
    if outcome.status == "adverse" and value.after > value.before:
        raise ValueError("adverse outcome cannot earn positive credit")
    lineage = (value.family, outcome.evidence, value.evidence, outcome.root, value.root)
    projected = decision.episode(
        run_id=window.root,
        before=value.before,
        after=value.after,
        cost=value.cost,
        uncertainty=value.uncertainty,
        role=value.role,
        elapsed=value.elapsed,
        lineage=tuple(dict.fromkeys(lineage)),
    )
    if not _allowed(permit, check):
        raise PermissionError("development use is no longer authorized")
    return projected
