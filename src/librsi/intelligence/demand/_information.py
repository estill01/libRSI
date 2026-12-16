"""Value a possible answer without observing the hidden situation or taking action."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from ...identity import FrozenMap, digest
from ..contracts import _name, _names, _pin
from ._needs import Demand


@dataclass(frozen=True, slots=True, kw_only=True)
class Scenario:
    """One weighted possibility. Different situations can yield the same visible answer.

    Net values are signed, whole owner ticks over the target horizon, relative to
    doing nothing. Include downstream costs. Exclude the cost of obtaining the
    answer itself. An unavailable estimate is distinct from a known loss.
    """

    case: str
    answer: str
    weight: int
    net: Mapping[str, int | None]

    def __post_init__(self) -> None:
        _name(self.case)
        _name(self.answer)
        if type(self.weight) is not int or not 0 < self.weight < 2**53:
            raise ValueError("supply a positive integer weight")
        if not isinstance(self.net, Mapping):
            raise TypeError("supply a named action menu")
        values = dict(self.net)
        if not _names(tuple(values)) or "stop" in values:
            raise ValueError("supply actions other than the implicit stop")
        for value in values.values():
            if value is not None and (type(value) is not int or abs(value) >= 2**53):
                raise ValueError("use bounded signed integer ticks or an unknown value")
        object.__setattr__(self, "net", FrozenMap(values))


@dataclass(frozen=True, slots=True)
class Information:
    """A private forecast before the price, delay and uncertainty of the check."""

    demand: str
    basis: str
    scenarios: str
    fixed_action: str | None
    responses: tuple[tuple[str, str], ...]
    fixed: Fraction | None
    informed: Fraction | None
    perfect: Fraction | None
    missing: tuple[tuple[str, str], ...]

    @property
    def gain(self) -> Fraction | None:
        if self.informed is None or self.fixed is None:
            return None
        return self.informed - self.fixed

    @property
    def root(self) -> str:
        return digest(
            [
                "librsi.information/v1",
                self.demand,
                self.basis,
                self.scenarios,
                self.fixed_action,
                self.responses,
                [
                    v.as_integer_ratio() if v is not None else None
                    for v in (self.fixed, self.informed, self.perfect)
                ],
                self.missing,
            ]
        )


def _best(totals: dict[str, int]) -> tuple[str, int]:
    # Prefer stopping on a zero tie, then the lexically first positive winner.
    name = min(totals, key=lambda name: (-totals[name], name))
    return (name, totals[name]) if totals[name] > 0 else ("stop", 0)


def information(demand: Demand, scenarios: Sequence[Scenario], *, basis: str) -> Information:
    """Compare a fixed act with acting on the actual answer and with perfect information.

    The owner supplies a private commitment to the question, population, feasible
    actions, payoff model and units. Probabilities come only from relative weights.
    The same actions must be feasible throughout. This calculation grants no access,
    estimates no probabilities and does not refresh any downstream offer.
    """
    if type(demand) is not Demand:
        raise TypeError("supply a private demand")
    _pin(basis)
    cases = tuple(scenarios)
    if not cases or any(type(row) is not Scenario for row in cases):
        raise ValueError("supply scenarios")
    rows = sorted(cases, key=lambda row: row.case)
    if len({row.case for row in rows}) != len(rows):
        raise ValueError("duplicate scenario")
    if any(row.net.keys() != rows[0].net.keys() for row in rows):
        raise ValueError("compare the same actions throughout")
    commitment = digest([[r.case, r.answer, r.weight, dict(r.net)] for r in rows])
    actions = sorted(rows[0].net)
    missing = tuple((row.case, key) for row in rows for key in actions if row.net[key] is None)
    if missing:
        return Information(demand.root, basis, commitment, None, (), None, None, None, missing)

    total = dict.fromkeys(actions, 0)
    groups: dict[str, dict[str, int]] = {}
    perfect = 0
    weight = 0
    for row in rows:
        weight += row.weight
        group = groups.setdefault(row.answer, dict.fromkeys(actions, 0))
        best = 0
        for key in actions:
            value = row.net[key]
            assert value is not None  # All unknowns were retained above.
            total[key] += value * row.weight
            group[key] += value * row.weight
            best = max(best, value)
        perfect += best * row.weight
    choice, fixed = _best(total)
    responses = []
    informed = 0
    for answer in sorted(groups):
        action, value = _best(groups[answer])
        responses.append((answer, action))
        informed += value
    return Information(
        demand.root,
        basis,
        commitment,
        choice,
        tuple(responses),
        Fraction(fixed, weight),
        Fraction(informed, weight),
        Fraction(perfect, weight),
        (),
    )
