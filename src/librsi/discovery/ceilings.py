"""Six independent tests of what limits further improvement in a declared scope."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import KW_ONLY, asdict, dataclass, replace
from decimal import Decimal
from statistics import fmean, pstdev
from typing import TYPE_CHECKING

from ..experimental.evidence import _name
from ..experimental.statistics import _number
from ..identity import FrozenMap, digest
from .bounds import CheckedBound
from .economics import History, Option, Report, Vector, _amount, _fraction, rank

if TYPE_CHECKING:
    from ..sessions.policies import Policy

_TESTS = {
    "search": "Try another strategy on the same architecture and budget.",
    "implementation": "Test an executable substitution on matched cases and spend.",
    "information": "Add an admissible input while holding evaluation fixed.",
    "measurement": "Independently rescore the frozen predictions on fresh cases.",
    "economic": "Compare prices and forecast traffic with the break-even volume.",
    "theoretical": "Check a bound and an optimal witness in the registered domain.",
}
_EMPTY = FrozenMap()


@dataclass(frozen=True, slots=True)
class Contrast:
    """A matched development effect against the existing method in one context."""

    kind: str
    gain: float
    cost: float
    _: KW_ONLY
    interval: tuple[float | None, float | None] | None = None
    scope: str = "registered"
    coverage: float | None = None
    controlled: bool = True
    idealized: bool = False
    resolution: float = 0
    method: str = "paired"
    role: str = "development"

    def __post_init__(self) -> None:
        if self.kind not in _TESTS or self.kind in ("economic", "theoretical"):
            raise ValueError(
                "use a measured search, implementation, information or measurement contrast"
            )
        if self.role != "development":
            raise PermissionError("private assessments cannot inform a limit diagnosis")
        _name(self.scope)
        _name(self.method)
        _number(self.gain)
        _amount(self.cost)
        _amount(self.resolution)
        if type(self.controlled) is not bool or type(self.idealized) is not bool:
            raise ValueError("declare matching and feasibility explicitly")
        if self.coverage is not None:
            _fraction(self.coverage)
        if self.interval is not None:
            low, high = self.interval
            if (low is not None and _number(low) > self.gain) or (
                high is not None and _number(high) < self.gain
            ):
                raise ValueError("contrast falls outside its declared interval")
            object.__setattr__(self, "interval", (low, high))

    @classmethod
    def from_diagnosis(
        cls,
        report: Report,
        name: str,
        *,
        kind: str,
        scope: str = "registered",
        coverage: float | None = None,
    ) -> Contrast:
        """Use a measured paired probe. Label-assisted substitutions remain diagnostic."""
        item = report["probes"][name]
        return cls(
            kind,
            item["gain"],
            item["cost"],
            interval=tuple(item["intervals"][report["primary"]]),
            scope=scope,
            coverage=coverage,
            method=name,
            controlled=not report["confounded"] and item["protected_failures"] == 0,
            idealized=item["diagnostic_only"] and not (item["kind"] == kind == "measurement"),
        )

    def to_dict(self) -> Report:
        document = FrozenMap(asdict(self)).to_dict()
        if abs(self.gain) < self.resolution:
            document.update(gain=None, below_resolution=True)
        return document

    def supports(self, minimum: float) -> bool:
        lo = self.interval[0] if self.interval else None
        if self.kind == "measurement" and self.gain < 0 and self.interval:
            # A reference error can either exaggerate or hide true performance.
            high = self.interval[1]
            lo = None if high is None else -high
        return bool(
            self.controlled
            and not self.idealized
            and lo is not None
            and lo > 0
            and lo >= max(self.resolution, minimum)
        )


@dataclass(frozen=True, slots=True)
class Adjudication:
    """A frozen prediction and its controlled alternative on the same case."""

    case: str
    group: str
    original: str
    enriched: str
    reference: str
    adjudicated: str
    role: str = "development"

    def __post_init__(self) -> None:
        if self.role != "development":
            raise PermissionError("use only independent development adjudications")
        for key in (
            self.case,
            self.group,
            self.original,
            self.enriched,
            self.reference,
            self.adjudicated,
        ):
            _name(key)


def resolution(
    rows: Sequence[Adjudication],
    *,
    useful: float,
    information_cost: float,
    measurement_cost: float,
    census: bool = False,
    controlled: bool = True,
    scope: str = "registered",
    alpha: float = 0.05,
    power: float = 0.8,
) -> Report:
    """Separate input benefit under common labels from a reference correction.

    The non-census analysis weights independent groups equally. A bounded
    two-sided Hoeffding interval covers each difference in [-1,1], allocating
    half of alpha to each contrast. Power uses a one-sided tail allowance.
    """
    if not rows or len({r.case for r in rows}) != len(rows):
        raise ValueError("distinct matched cases are required")
    if (
        type(census) is not bool
        or not 0 < _fraction(alpha) < 1
        or not 0 < _fraction(power) < 1
        or not 0 < _amount(useful) <= 1
    ):
        raise ValueError("invalid confidence, power or useful gain")
    differences: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
    for r in rows:
        corrected = int(r.original == r.adjudicated)
        differences[r.group].append(
            (
                int(r.enriched == r.adjudicated) - corrected,
                corrected - int(r.original == r.reference),
                int(r.reference != r.adjudicated),
            )
        )
    n = len(differences)
    radius = 0.0 if census else math.sqrt(2 * math.log(4 / alpha) / n)
    minimum = radius + (0.0 if census else math.sqrt(-2 * math.log1p(-power) / n))
    required = n if census else math.ceil(n * (minimum / useful) ** 2)
    axis = [[fmean(row[i] for row in panel) for panel in differences.values()] for i in range(3)]
    contrasts = []
    for values, kind, cost in zip(
        axis[:2], ("information", "measurement"), (information_cost, measurement_cost), strict=True
    ):
        gain = fmean(values)
        contrasts.append(
            Contrast(
                kind,
                gain,
                cost,
                interval=(max(-1, gain - radius), min(1, gain + radius)),
                scope=scope,
                controlled=controlled,
                resolution=radius,
                method="finite census" if census else "group Hoeffding",
            )
        )
    attainable = 1.0 if census else 1 - math.exp(-n * max(0.0, useful - radius) ** 2 / 2)
    return dict(
        groups=n,
        cases=len(rows),
        disagreement=fmean(axis[2]),
        noise=pstdev(axis[1]),
        resolution=radius,
        detectable=minimum,
        required_groups=required,
        additional_groups=max(0, required - n),
        power_lower=attainable,
        target_power=power,
        useful=useful,
        contrasts=tuple(contrasts),
        assumptions="Fixed matched groups with independent blind adjudication"
        if controlled
        else "Confounded labels and inputs",
    )


def _development(history: History) -> list[Report]:
    """Project only permitted fields. Forget old baselines at a change of condition."""
    rows: list[Report] = []
    prior = None
    for row in history:
        search = row.get("search", {})
        if (
            row.get("role", "development") != "development"
            or search.get("source", "development") != "development"
            or search.get("look") is not None
        ):
            raise PermissionError("private assessments are outside the forecast")
        condition = tuple(
            row.get(k, "default") for k in ("objective", "environment", "distribution")
        )
        if condition != prior:
            rows = []
            prior = condition
        point = {
            k: row[k]
            for k in (
                "gain",
                "cost",
                "uncertainty",
                "method",
                "objective",
                "distribution",
                "environment",
                "cluster",
                "failed",
                "proxy",
            )
            if k in row
        }
        _number(point["gain"])
        # In a full journal, "successful" describes independent qualification.
        # Prefer the development result. A development-only trajectory instead
        # supplies its own success flag without any private evidence.
        success = search.get("feasible", row.get("successful", True))
        if any(
            type(flag) is not bool
            for flag in (success, point.get("failed", False), point.get("proxy", False))
        ):
            raise ValueError("use boolean development outcome and proxy flags")
        if "error" in search or not success or point.get("failed"):
            # Keep the invoice in the curve. An unsuccessful attempt cannot
            # produce an improvement or reset the previously retained winner.
            point.update(failed=True, gain=rows[-1]["gain"] if rows else 0.0)
        rows.append(point)
    return rows


def _forecast(rows: list[Report], policy: Policy, price: float | None) -> Report:
    from ..sessions.forecast import forecast

    if not price:
        return dict(
            status="unavailable",
            reason="unpriced_horizon",
            gain=None,
            ceiling=None,
            increment=None,
            ceiling_message="No reliable ceiling estimate",
            backtests=[],
        )

    def fit(end: int) -> Report:
        return forecast(
            rows[:end],
            increment=price,
            min_observations=policy.min_observations,
            bound=policy.bound,
            material_gain=policy.min_gain,
        )

    result = fit(len(rows))
    checks: list[Report] = []
    # Retain up to six chronological, disjoint validation windows. Refit
    # using only the prefix before each window. Never rescale observed gains.
    end = len(rows)
    if result["status"] == "estimated":
        start = end
        while start > policy.min_observations and len(checks) < 6:
            spent = Decimal(0)
            while start > policy.min_observations and spent < Decimal(str(price)):
                start -= 1
                spent += Decimal(str(rows[start]["cost"]))
            if spent == Decimal(str(price)):
                prior = fit(start)
                if prior["status"] == "estimated":
                    value = rows[end - 1]["gain"] - rows[start - 1]["gain"]
                    checks.append(
                        dict(
                            start=start,
                            end=end,
                            actual=value,
                            lower=prior["lower"],
                            upper=prior["upper"],
                            covered=prior["lower"] <= value <= prior["upper"],
                        )
                    )
            end = start
    if len(checks) < 3 or any(not c["covered"] for c in checks):
        result.update(ceiling=None, ceiling_message="No reliable ceiling estimate")
    result.update(
        backtests=checks[::-1],
        coverage=fmean(c["covered"] for c in checks) if checks else None,
        interval_method="Range across local and saturation models plus temporal error and measurement widths",
    )
    return result


def _economics(
    options: Sequence[Option], available: Vector, prices: Vector, policy: Policy
) -> tuple[Report, bool]:
    """Separate the next price, per-use benefit and horizon from sunk spend."""
    # Ask for valuations even when the current spending policy is fixed.
    quote = replace(
        policy, economic=False, least_cost=False, exploration=None, increment=None, min_gain=None
    )
    rows = rank(options, available=available, prices=prices, policy=quote)["estimates"]
    per_use = rank(
        options,
        available=available,
        prices=prices,
        policy=replace(quote, uses_per_period=1, periods=1),
    )["estimates"]
    routes = {}
    nets = []
    for key, item in rows.items():
        price = Decimal(str(item["cost"].get("dollars", 0)))
        unit = per_use[key]["benefit"]
        threshold = None
        if unit is not None and unit > 0:
            threshold = (price + Decimal(str(policy.margin))) / Decimal(str(unit))
        routes[key] = dict(
            price=float(price),
            cost=item["cost"],
            eligible=item["eligible"],
            reasons=item["reasons"],
            gain=item["gains"],
            uncertainty=item["uncertainty"],
            evidence=item["quality"],
            net=item["net"],
            uses=item["uses"],
            benefit_per_use=unit,
            periods=policy.periods,
            break_even=float(threshold) if threshold is not None else None,
            minimum_uses=math.floor(threshold) + 1 if threshold is not None else None,
        )
        if item["eligible"]:
            nets.append(item["net"])
    return routes, bool(nets and all(n is not None and n <= policy.margin for n in nets))


def analyze(
    history: History,
    *,
    policy: Policy | None = None,
    options: Sequence[Option] = (),
    available: Vector | None = None,
    prices: Vector = _EMPTY,
    evidence: Sequence[Contrast] = (),
    qualified_best: float | None = None,
    observed_best: float | None = None,
    proof: CheckedBound | None = None,
    scope: str = "registered",
    minimum_coverage: float = 0.8,
) -> Report:
    """Evaluate competing explanations without treating a local plateau as proof."""
    from ..sessions.policies import Policy

    _name(scope)
    _fraction(minimum_coverage)
    if any(row.scope != scope for row in evidence):
        raise ValueError("cannot combine contrasts from different scopes")
    policy = policy or Policy()
    rows = _development(history)
    observed = (
        max((row["gain"] for row in rows if not row.get("failed")), default=None)
        if observed_best is None
        else _number(observed_best)
    )
    qualified = None if qualified_best is None else _number(qualified_best)
    routes, economic = _economics(options, available or {}, prices, policy)
    horizon = policy.increment or min(
        (r["price"] for r in routes.values() if r["eligible"] and r["price"] > 0), default=None
    )
    prediction = _forecast(rows, policy, horizon)
    if any(row.get("proxy") for row in rows):
        # A descriptive proxy trajectory can still be useful for search.
        # No conversion to an asymptote on the actual outcome is justified.
        prediction.update(
            proxy=True,
            ceiling=None,
            ceiling_message="Proxy measurements cannot establish a performance ceiling",
        )
    limits: Report = {}
    minimum = policy.min_gain or 0.0
    tested = [c for c in evidence if c.kind == "search" and c.controlled and not c.idealized]
    for kind, question in _TESTS.items():
        matching = [c for c in evidence if c.kind == kind]
        supported = []
        for item in matching:
            if not item.supports(minimum):
                continue
            if kind == "implementation" and not any(
                alt.cost == item.cost
                and alt.coverage is not None
                and alt.coverage >= minimum_coverage
                and alt.interval
                and alt.interval[1] is not None
                and (alt.interval[1] <= 0 or alt.interval[1] < minimum)
                for alt in tested
            ):
                continue
            supported.append(item)
        limits[kind] = dict(
            status="supported" if supported else "unresolved",
            scope=scope,
            evidence_class="matched development" if matching else "missing",
            contrasts=[item.to_dict() for item in matching],
            confidence="conditional" if supported else "insufficient",
            next_test=question,
            price=min((c.cost for c in matching), default=None),
            assumptions="Same objective, conditions and matched comparisons",
            competing=[name for name in _TESTS if name != kind],
            unresolved=[] if supported else [question],
        )
    if routes:
        limits["economic"].update(
            evidence_class="priced scenarios",
            assumptions="Declared effects, traffic, horizon, prices and risk",
            status="supported" if economic else "unresolved",
            confidence="conditional" if economic else "insufficient",
            unresolved=[] if economic else [_TESTS["economic"]],
        )
    if proof is not None:
        if not isinstance(proof, CheckedBound):
            raise ValueError("a proof claim requires independent verification")
        record = proof.to_dict()
        if record["scope"]["domain"] != scope:
            raise ValueError("proof is restricted to a different domain")
        optimum = record["status"] == "optimal"
        limits["theoretical"].update(
            evidence_class=record["method"],
            assumptions=record["scope"]["assumptions"],
            proof=record,
            confidence="verified" if record["verified"] else "insufficient",
            status="supported" if optimum else "unresolved",
            unresolved=[] if optimum else [_TESTS["theoretical"]],
        )
    supported_kinds = [k for k, v in limits.items() if v["status"] == "supported"]
    unresolved = [k for k, v in limits.items() if v["status"] == "unresolved"]
    candidates = [k for k in unresolved if limits[k]["price"] is not None]
    next_kind = min(candidates, key=lambda k: (limits[k]["price"], k), default=None)
    if next_kind is None and unresolved:
        next_kind = "search" if "search" in unresolved else unresolved[0]
    if "theoretical" in supported_kinds:
        next_kind = None
    return dict(
        scope=scope,
        observed_best=observed,
        qualified_best=qualified,
        forecast=prediction,
        limits=limits,
        supported=supported_kinds,
        unresolved=unresolved,
        routes=routes,
        status="mixed"
        if len(supported_kinds) > 1
        else "supported"
        if supported_kinds
        else "insufficient_evidence",
        next_test=limits[next_kind]["next_test"] if next_kind else None,
        next_price=limits[next_kind]["price"] if next_kind else None,
        evidence_root=digest([scope, rows, [asdict(item) for item in evidence]]),
    )
