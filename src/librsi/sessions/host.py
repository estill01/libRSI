"""Registered, bounded capabilities for multi-round investigations."""

from __future__ import annotations

import inspect
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import KW_ONLY, dataclass, field
from decimal import Decimal
from functools import cached_property
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Protocol

from ..identity import FrozenMap, digest
from ._account import accounting
from .inputs import Cohort, Cohorts, Scope
from .metrics import Goal, Metric
from .outcomes import OutcomeReceipt, OutcomeSource
from .policies import Policy

if TYPE_CHECKING:
    from ..discovery.contracts import DiscoverySpec

type Config = Mapping[str, Any]
type Cost = Mapping[str, float]
type Rows = Sequence[Mapping[str, Any]]
type Evaluator = Callable[..., Rows | Batch]


def _name(key: str) -> str:
    if not isinstance(key, str) or not key.strip() or key != key.strip():
        raise ValueError("registration keys require nonempty normalized names")
    return key


def amounts(values: Cost) -> FrozenMap:
    for key, value in values.items():
        _name(key)
        if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
            raise ValueError("usage and limits must be finite and nonnegative")
        if key in {"evaluations", "model_calls", "tokens"} and not float(value).is_integer():
            raise ValueError(f"fractional count for {key}")
    return FrozenMap(values)


@accounting
def total(*values: Cost) -> dict[str, float]:
    """Combine meter displays, preserving large whole amounts through replay."""
    keys = {key for row in values for key in row}
    result: dict[str, float] = {}
    for key in sorted(keys):
        terms = (Decimal(str(row.get(key, 0))) for row in values)
        value = max(terms) if key == "memory_mb" else sum(terms, Decimal(0))
        result[key] = (
            int(value) if value >= 2**53 and value == value.to_integral_value() else float(value)
        )
    return result


def period_need(setup: Cost, attempt: Cost, final: Cost) -> dict[str, float]:
    """Setup may run before renewal. A round and its checks stay together."""
    peak = {k: max(setup.get(k, 0), attempt.get(k, 0)) for k in set(setup) | set(attempt)}
    return total(peak, final)


@dataclass(frozen=True)
class Batch:
    """Evaluator output with optional operator metadata and arm-level invoices.

    Keep individual observations in rows. Only the trusted local report
    includes evidence. A live claim requires separate signed audit receipts.
    """

    rows: Rows
    evidence: Config = field(default_factory=FrozenMap)
    actual: Cost | None = None
    outcome: OutcomeReceipt | None = field(default=None, kw_only=True)


class StudyPlan(Protocol):
    @property
    def questions(self) -> Sequence[str]: ...
    def to_dict(self) -> dict[str, Any]: ...
    def validate(
        self, config: Config, cohort: Cohort, measurements: Rows
    ) -> list[dict[str, Any]]: ...


@dataclass(frozen=True, kw_only=True)
class Schedule:
    """Host-controlled periodic authority, in seconds on the supplied clock."""

    cadence: float
    period_seconds: float
    period_caps: Cost
    expires_at: float
    start_at: float | None = None

    def __post_init__(self) -> None:
        for n in (self.cadence, self.period_seconds, self.expires_at):
            if type(n) not in (int, float) or not math.isfinite(n) or n <= 0:
                raise ValueError("positive finite schedule values required")
        object.__setattr__(self, "period_caps", amounts(self.period_caps))

    def to_dict(self) -> dict[str, Any]:
        return dict(
            cadence=self.cadence,
            period_seconds=self.period_seconds,
            period_caps=dict(self.period_caps),
            expires_at=self.expires_at,
            start_at=self.start_at,
        )


@dataclass(frozen=True)
class Route:
    """A registered trial and its ex ante forecast, never a test outcome."""

    method: str = "search"
    probability: float | None = None
    expected_gain: float | None = None
    savings_per_use: float = 0
    search_cost: Cost | None = None
    development_groups: int | None = None
    confirmation_groups: int | None = None
    confirmation_cost: Cost | None = None

    def __post_init__(self) -> None:
        _name(self.method)
        if self.probability is not None and not 0 <= self.probability <= 1:
            raise ValueError("invalid route probability")
        if any(
            type(n) not in (int, float) or not math.isfinite(n)
            for n in (self.savings_per_use, self.probability, self.expected_gain)
            if n is not None
        ):
            raise ValueError("finite estimates required")
        for count in (self.development_groups, self.confirmation_groups):
            if count is not None and (type(count) is not int or count < 1):
                raise ValueError("route sample sizes require positive independent group counts")
        for key in ("search_cost", "confirmation_cost"):
            cost = getattr(self, key)
            if cost is not None:
                object.__setattr__(self, key, amounts(cost))

    def to_dict(self) -> dict[str, Any]:
        return {
            k: v
            for k, v in dict(
                method=self.method,
                probability=self.probability,
                expected_gain=self.expected_gain,
                savings_per_use=self.savings_per_use,
                search_cost=None if self.search_cost is None else dict(self.search_cost),
                development_groups=self.development_groups,
                confirmation_groups=self.confirmation_groups,
                confirmation_cost=None
                if self.confirmation_cost is None
                else dict(self.confirmation_cost),
            ).items()
            if v is not None
        }


@dataclass(frozen=True)
class Host:
    """Trusted registration. Bump the corresponding version on executable changes.

    Invalid permissions and conflicting requests are reported by planning before
    any spend. Only a host can register code. A caller chooses from these bindings.
    Preparation costs its whole quote by default. Select ``preparation_meter="ledger"``
    only for a trusted callback that accounts for all its work in the supplied
    ledger, including failed calls, and signals uncertain external charges.
    """

    target_id: str
    initial: Config
    scope: Scope
    cohorts: Cohorts
    evaluate: Evaluator
    metrics: Mapping[str, Metric]
    caps: Cost
    costs: Mapping[str, Cost]
    _: KW_ONLY
    goal: Goal | None = None
    policy: Policy = field(default_factory=Policy)
    candidates: Sequence[Config] = ()
    evaluator_id: str = "direct-v1"
    cases_id: str = "cases-v1"
    version: str = "1"
    allow_adoption: bool = False
    exploratory: bool = False
    census: bool = False
    prepare: Callable[..., Config] | None = None
    preparation_meter: str = "fixed"
    development: Evaluator | None = None
    study: StudyPlan | None = None
    required_cases: Mapping[str, int] = field(default_factory=FrozenMap)
    routes: Sequence[Route] = ()
    max_rounds: int = 100
    search: str = "grid"
    schedule: Schedule | None = None
    expires_at: float | None = None
    operating_cost_metric: str | None = None
    discovery: DiscoverySpec | None = None
    outcome_source: OutcomeSource | None = None

    def __post_init__(self) -> None:
        if self.outcome_source is not None:
            if type(self.outcome_source) is not OutcomeSource:
                raise TypeError("register an independent outcome source")
            self.outcome_source.validate(self)
        if self.discovery is not None:
            from ..discovery.contracts import DiscoverySpec

            if not isinstance(self.discovery, DiscoverySpec):
                raise TypeError("expected a discovery registration")
            if self.discovery.actions and any(
                r.method not in self.discovery.actions for r in self.routes
            ):
                raise ValueError("undeclared discovery route")
            if self.discovery.actions and self.candidates and not self.routes:
                raise ValueError("bind each discovery candidate to its operation")
            if (
                self.discovery.actions
                and not self.candidates
                and self.discovery.propose is None
                and "search" not in self.discovery.actions
            ):
                raise ValueError("register the native search operation or a proposal callback")
        for name in (self.target_id, self.version, self.evaluator_id, self.cases_id):
            _name(name)
        if not callable(self.evaluate) or not all(
            callable(f) for f in (self.prepare, self.development) if f is not None
        ):
            raise TypeError("registered evaluator and preparation must be callable")
        if any(
            type(flag) is not bool for flag in (self.allow_adoption, self.exploratory, self.census)
        ):
            raise TypeError("explicit boolean permissions required")
        if (
            self.schedule
            and self.expires_at is not None
            and self.expires_at != self.schedule.expires_at
        ):
            raise ValueError("conflicting grant expiry")
        if type(self.max_rounds) is not int or self.max_rounds < 1:
            raise ValueError("positive finite round limit required")
        if self.search not in ("adaptive", "grid"):
            raise ValueError("use adaptive or grid proposals")
        if self.routes and len(self.routes) != len(self.candidates):
            raise ValueError("declare one route per frozen candidate")
        if self.prepare is not None and "preparation" not in self.costs:
            raise ValueError("paid preparation needs a maximum quote")
        if self.preparation_meter not in ("fixed", "ledger"):
            raise ValueError("use fixed or ledger preparation metering")
        if self.preparation_meter == "ledger":
            if self.prepare is None:
                raise ValueError("ledger metering requires a preparation callback")
            parameter = inspect.signature(self.prepare).parameters.get("ledger")
            if parameter is None or parameter.kind not in (
                inspect.Parameter.KEYWORD_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            ):
                raise TypeError("metered preparation must explicitly accept ledger by keyword")
            meters = {
                "dollars",
                "tokens",
                "model_calls",
                "evaluations",
                "compute_units",
                "memory_mb",
                "seconds",
            }
            if set(self.costs["preparation"]) - meters:
                raise ValueError("preparation quote contains an unsupported ledger meter")
        if getattr(self.development, "exploratory", False) and not self.exploratory:
            raise ValueError("proxy without direct evidence requires exploratory mode")
        if getattr(self.development, "cohorts_root", self.cohorts.root) != self.cohorts.root:
            raise ValueError("proxy was calibrated for a different study")
        if self.study and not self.exploratory and not self.study.questions:
            expected = getattr(self.study, "cohort_root", None)
            if expected and expected not in {c.root for c in self.cohorts.confirmations}:
                raise ValueError("study is bound to other confirmation cases")
            if any(
                len(set(c.groups)) < (getattr(self.study, "required_groups", 0) or 0)
                for c in (
                    *self.cohorts.confirmations,
                    *self.cohorts.verifications,
                    *self.cohorts.audits,
                )
            ):
                raise ValueError("insufficient independent groups for study")
        _metrics = {_name(key): metric for key, metric in self.metrics.items()}
        if self.operating_cost_metric is not None:
            key = _name(self.operating_cost_metric)
            prices = [metric for metric in _metrics.values() if metric.key == key]
            if (
                not prices
                or any(metric != prices[0] for metric in prices)
                or prices[0].aggregation != "mean"
                or prices[0].direction != "minimize"
                or prices[0].bounds is None
                or prices[0].bounds[0] < 0
            ):
                raise ValueError("bind a nonnegative mean per-use cost metric to minimize")
        if self.target_id.startswith("librsi."):
            raise ValueError("reserved component names require the native component API")
        object.__setattr__(self, "initial", self.scope.validate(self.initial))
        object.__setattr__(self, "metrics", MappingProxyType(_metrics))
        object.__setattr__(
            self, "candidates", self.scope.freeze(self.candidates) if self.candidates else ()
        )
        object.__setattr__(self, "routes", tuple(self.routes))
        object.__setattr__(self, "caps", amounts(self.caps))
        object.__setattr__(
            self, "costs", FrozenMap({_name(k): amounts(v) for k, v in self.costs.items()})
        )
        required = {"search": 1}
        if not self.exploratory:
            required.update(confirmation=1, verification=1, audit=1)
        if any(type(v) is not int or v < 1 for v in self.required_cases.values()):
            raise ValueError("case requirements must be positive counts")
        object.__setattr__(self, "required_cases", FrozenMap({**required, **self.required_cases}))

        for route in self.routes:
            if self.exploratory and (
                route.confirmation_groups is not None or route.confirmation_cost is not None
            ):
                raise ValueError("exploratory-only routes cannot promise confirmation")
            if route.development_groups is not None:
                self.route_cohort(route, self.cohorts.development, "search")
            if route.confirmation_groups is not None:
                for cohort in self.cohorts.confirmations:
                    self.route_cohort(route, cohort, "confirmation")

    def route_cohort(self, route: Route, cohort: Cohort, stage: str) -> Cohort:
        """Take a preregistered prefix of whole entities, independent of outcomes."""
        if stage not in ("search", "confirmation"):
            raise ValueError("verification and final audit sizes are fixed")
        count = route.development_groups if stage == "search" else route.confirmation_groups
        if count is None:
            return cohort
        groups = tuple(dict.fromkeys(cohort.groups))
        if count > len(groups):
            raise ValueError(f"insufficient independent {stage} groups for route")
        if count == len(groups):
            return cohort
        if self.census and stage == "confirmation":
            raise ValueError("a route cannot shrink a confirmation census")
        selected = set(groups[:count])
        rows = tuple(case for case in cohort.cases if case.group in selected)
        if {case.stratum for case in rows} != {case.stratum for case in cohort.cases}:
            raise ValueError(f"route omits a registered {stage} stratum")
        return Cohort(cohort.name, rows)

    @property
    def available_cases(self) -> dict[str, int]:
        def size(groups: Sequence[Cohort]) -> int:
            return min((len(group.cases) for group in groups), default=0)

        return dict(
            search=len(self.cohorts.development.cases),
            confirmation=size(self.cohorts.confirmations),
            verification=size(self.cohorts.verifications),
            audit=size(self.cohorts.audits),
            monitoring=size(self.cohorts.monitoring),
        )

    @property
    def target_root(self) -> str:
        return digest([self.target_id, self.version, self.initial, self.scope.root])

    @cached_property
    def root(self) -> str:
        return digest(
            [
                "session-host-v1",
                self.target_root,
                self.evaluator_id,
                self.cases_id,
                self.cohorts.root,
                {k: m.to_dict() for k, m in self.metrics.items()},
                self.caps,
                self.costs,
                self.goal.to_dict() if self.goal else None,
                self.policy.to_dict(),
                self.candidates,
                [r.to_dict() for r in self.routes],
                self.allow_adoption,
                self.exploratory,
                self.census,
                self.max_rounds,
                self.search,
                self.prepare is not None,
                self.development is not None,
                getattr(self.development, "root", None),
                self.required_cases,
                self.study.to_dict() if self.study else None,
                self.schedule.to_dict() if self.schedule else None,
                self.expires_at,
                *([self.discovery.to_dict()] if self.discovery is not None else []),
                *(
                    [{"outcome_source": self.outcome_source.to_dict()}]
                    if self.outcome_source
                    else []
                ),
                *(
                    [{"operating_cost_metric": self.operating_cost_metric}]
                    if self.operating_cost_metric is not None
                    else []
                ),
                *([{"preparation_meter": "ledger"}] if self.preparation_meter == "ledger" else []),
            ]
        )


def _closing_prices(host: Host, mode: str) -> tuple[Cost, ...]:
    if host.exploratory:
        return ()
    return (
        host.costs["audit"],
        host.costs.get("adoption", {}) if mode == "automatic_if_qualified" else {},
    )


def final_reserve(host: Host, mode: str) -> dict[str, float]:
    """The final audit and any publication stay outside exploration spending."""
    return total(*_closing_prices(host, mode))
