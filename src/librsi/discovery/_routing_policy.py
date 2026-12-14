"""Portable experts and cost-sensitive decision stumps learned from paired development traces."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any, Self, cast

from ..identity import FrozenMap, digest
from ._journal import context
from .records import label, labels, number
from .tracing import Trace as ExecutionTrace

type Row = Mapping[str, Any]
type Feature = int | float | bool | str
_KINDS = {
    "cache",
    "deterministic",
    "model",
    "algorithm",
    "tool",
    "clarification",
    "human",
    "abstain",
}
_PRIVATE = {
    "outcome",
    "correct",
    "score",
    "label",
    "result",
    "answer",
    "reward",
    "target",
    "residual",
    "gain",
    "latency",
    "cost",
    "confidence_after",
    "ground_truth",
}
_METERS = {
    "evaluations",
    "model_calls",
    "tokens",
    "cost_usd",
    "compute_units",
    "memory_mb",
    "human_seconds",
}


def _invoice(cost: Row) -> FrozenMap:
    if not isinstance(cost, Mapping) or not cost.keys() <= _METERS:
        raise ValueError("supply supported effort meters")
    for key, value in cost.items():
        number(value, positive=True)
        if key in {"evaluations", "model_calls", "tokens"} and type(value) is not int:
            raise ValueError("effort counts are integers")
    return FrozenMap(cost)


def _feature(value: Any) -> str:
    if type(value) is bool:
        return "boolean"
    if type(value) is str:
        return "category"
    number(value)
    return "number"


def _times(features: Row, decision_time: float) -> FrozenMap:
    latest = number(decision_time, positive=True)
    for name, available in features.items():
        normalized = label(name).casefold().replace("-", "_").replace(".", "_")
        if (
            any(normalized == k or normalized.startswith(k + "_") for k in _PRIVATE)
            or number(available, positive=True) > latest
        ):
            raise ValueError("use features observed before dispatch, excluding outcome signals")
    return context(features)


def _confidence(value: float | None) -> None:
    if value is not None and not 0 <= number(value) <= 1:
        raise ValueError("invalid confidence")


def _unit() -> FrozenMap:
    return FrozenMap({"compute_units": 1})


@dataclass(frozen=True, slots=True)
class Expert:
    """One immutable, versioned provider specification. The host owns the binding."""

    name: str
    kind: str = "algorithm"
    revision: str = "1"
    invoice: Mapping[str, float] = field(default_factory=_unit)
    checks: tuple[str, ...] = ()
    retries: int = 0
    effort: int = 1
    ttl: float | None = None

    def __post_init__(self) -> None:
        label(self.name)
        label(self.revision)
        if self.kind not in _KINDS:
            raise ValueError("unknown expert kind")
        if (
            type(self.retries) is not int
            or not 0 <= self.retries <= 8
            or type(self.effort) is not int
            or self.effort < 1
        ):
            raise ValueError("specify a bounded retry count and positive effort")
        object.__setattr__(self, "invoice", _invoice(self.invoice))
        object.__setattr__(self, "checks", labels(self.checks))
        if (self.kind == "cache") != (self.ttl is not None):
            raise ValueError("only caches require a freshness limit")
        if self.ttl is not None:
            number(self.ttl, positive=True)
        if self.kind == "human" and not self.invoice.get("human_seconds"):
            raise ValueError("declare human effort")
        if self.kind == "model" and not self.invoice.get("model_calls"):
            raise ValueError("declare model calls")
        if not any(self.invoice.values()):
            raise ValueError("every attempt needs a receipt")

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap({k: getattr(self, k) for k in self.__slots__}).to_dict()

    @property
    def root(self) -> str:
        return digest(self.to_dict())


@dataclass(frozen=True, slots=True)
class Rule:
    feature: str
    op: str
    value: Feature
    route: str
    confidence: float | None = None

    def __post_init__(self) -> None:
        label(self.feature)
        label(self.route)
        value_type = _feature(self.value)
        if self.op not in ("eq", "le") or self.op == "le" and value_type != "number":
            raise ValueError("use equality or a numeric threshold")
        _confidence(self.confidence)

    def matches(self, value: Feature) -> bool:
        if self.op == "le":
            return cast(int | float, value) <= cast(int | float, self.value)
        return value == self.value


@dataclass(frozen=True, slots=True)
class Router:
    """First match wins. Missing or unsupported branch inputs use the explicit fallback."""

    routes: tuple[Expert, ...]
    rules: tuple[Rule, ...]
    default: str
    fallback: str
    features: Mapping[str, float] = field(default_factory=FrozenMap)
    decision_time: float = 0
    mandatory: tuple[str, ...] = ()
    dispatch: Mapping[str, float] = field(default_factory=_unit)
    domains: Row = field(default_factory=FrozenMap)
    confidence: float | None = None
    training: Row = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        object.__setattr__(self, "routes", tuple(self.routes))
        object.__setattr__(self, "rules", tuple(self.rules))
        names = labels(tuple(e.name for e in self.routes))
        if (
            not {self.fallback, self.default} <= set(names)
            or len(names) > 128
            or len(self.rules) > 128
        ):
            raise ValueError("expected bounded registered routes, default and fallback")
        object.__setattr__(self, "features", _times(self.features, self.decision_time))
        object.__setattr__(self, "domains", FrozenMap(self.domains))
        object.__setattr__(self, "mandatory", labels(self.mandatory))
        object.__setattr__(self, "dispatch", _invoice(self.dispatch))
        if not self.dispatch.get("compute_units") or "human_seconds" in self.dispatch:
            raise ValueError("include a measured compute cost for automated dispatch")
        object.__setattr__(self, "training", FrozenMap(self.training))
        _confidence(self.confidence)
        tags: dict[str, str] = {}
        for rule in self.rules:
            name = rule.feature
            if name not in self.features or rule.route not in names:
                raise ValueError("unavailable feature or unregistered route")
            if tags.setdefault(name, _feature(rule.value)) != _feature(rule.value):
                raise ValueError("inconsistent decision feature types")
        for name, values in self.domains.items():
            if (
                not isinstance(values, tuple)
                or not values
                or name not in tags
                or any(_feature(x) != tags[name] for x in values)
            ):
                raise ValueError("decision domain does not match the branch type")

    def expert(self, name: str) -> Expert:
        return next(e for e in self.routes if e.name == name)

    def select(self, features: Row) -> tuple[str, float | None, bool]:
        for rule in self.rules:
            value = features.get(rule.feature)
            try:
                supported = _feature(value) == _feature(rule.value)
            except ValueError:
                supported = False
            if (
                value is None
                or not supported
                or rule.feature in self.domains
                and value not in self.domains[rule.feature]
            ):
                return self.fallback, None, True
            if rule.matches(value):
                return rule.route, rule.confidence, False
        return self.default, self.confidence, False

    def choose(self, features: Row) -> str:
        return self.select(features)[0]

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap(
            dict(
                schema=1,
                routes=[e.to_dict() for e in self.routes],
                rules=[asdict(r) for r in self.rules],
                default=self.default,
                fallback=self.fallback,
                features=self.features,
                decision_time=self.decision_time,
                mandatory=self.mandatory,
                dispatch=self.dispatch,
                domains=self.domains,
                confidence=self.confidence,
                training=self.training,
            )
        ).to_dict()

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    @classmethod
    def from_dict(cls, data: Row) -> Self:
        values = dict(data)
        values.pop("schema", None)
        values["routes"] = tuple(Expert(**e) for e in values["routes"])
        values["rules"] = tuple(Rule(**r) for r in values["rules"])
        policy = cls(**values)
        if digest(data) != policy.root:
            raise ValueError("unknown router version or noncanonical rules")
        return policy


@dataclass(frozen=True, slots=True)
class Observation:
    value: float
    cost: float
    correct: bool | None = None

    def __post_init__(self) -> None:
        number(self.value)
        number(self.cost, positive=True)
        if self.correct is not None and type(self.correct) is not bool:
            raise ValueError("expected a binary correctness observation")


@dataclass(frozen=True, slots=True)
class Trace:
    case: str
    features: Row
    results: Mapping[str, Observation]
    group: str = "unknown"
    cluster: str | None = None
    source: str = "development"
    available_at: Mapping[str, float] = field(default_factory=FrozenMap)

    def __post_init__(self) -> None:
        from types import MappingProxyType

        label(self.case)
        label(self.group)
        if self.cluster is not None:
            label(self.cluster)
        if (
            self.source != "development"
            or not self.results
            or not all(isinstance(x, Observation) for x in self.results.values())
        ):
            raise ValueError("expected development traces with measured alternatives")
        object.__setattr__(self, "features", FrozenMap(self.features))
        object.__setattr__(self, "results", MappingProxyType(dict(self.results)))
        object.__setattr__(self, "available_at", FrozenMap(self.available_at))
        if not self.available_at.keys() <= self.features.keys():
            raise ValueError("unexpected feature availability time")

    @classmethod
    def from_execution(
        cls,
        case: str,
        execution: ExecutionTrace,
        *,
        span_id: str,
        results: Mapping[str, Observation],
        group: str = "unknown",
        cluster: str | None = None,
    ) -> Self:
        """Project public, already available inputs from a measured development span."""
        data = execution.to_dict()
        if data["role"] != "development" or not data["complete"]:
            raise ValueError("expected complete development spans")
        selected = next((s for s in data["spans"] if s["span_id"] == span_id), None)
        if selected is None:
            raise ValueError("unknown decision span")
        return cls(
            case,
            selected["features"],
            results,
            group,
            cluster,
            available_at=selected["available_at"],
        )

    def to_dict(self) -> dict[str, Any]:
        return FrozenMap(
            dict(
                case=self.case,
                features=self.features,
                group=self.group,
                cluster=self.cluster,
                source=self.source,
                available_at=self.available_at,
                results={k: asdict(v) for k, v in self.results.items()},
            )
        ).to_dict()


def learn_router(
    traces: Sequence[Trace],
    *,
    features: Mapping[str, float],
    routes: Sequence[Expert],
    fallback: str,
    cost_weight: float = 0,
    decision_time: float = 0,
    split_cost: float = 0,
    mandatory: Sequence[str] = (),
    dispatch: Mapping[str, float] | None = None,
    min_support: int = 1,
) -> Router:
    """Maximize development utility less measured cost. Ties prefer low cost and no split.

    Each feature receives a single numeric threshold or categorical equality test.
    Every request contributes to the score, including missing values handled by fallback.
    """
    times = _times(features, decision_time)
    names = labels(tuple(route.name for route in routes))
    if not traces or fallback not in names or type(min_support) is not int or min_support < 1:
        raise ValueError("supply development support and a registered fallback")
    labels(tuple(t.case for t in traces))
    if any(t.results.keys() != set(names) or not t.features.keys() <= times.keys() for t in traces):
        raise ValueError("supply all measured alternatives and only authorized features")
    if any(
        number(t, positive=True) > times[k] for row in traces for k, t in row.available_at.items()
    ):
        raise ValueError("a measured feature was not available at the registered time")
    price = Decimal(str(number(cost_weight, positive=True)))
    penalty = Decimal(str(number(split_cost, positive=True))) * len(traces)

    # Maintain sums for the prefix of numeric bins. This examines all cut points
    # without rescanning the data for every threshold.
    type Totals = dict[str, tuple[Decimal, Decimal]]

    def total(rows: Sequence[Trace]) -> Totals:
        sums = {}
        for name in names:
            cost = sum((Decimal(str(row.results[name].cost)) for row in rows), Decimal(0))
            value = sum((Decimal(str(row.results[name].value)) for row in rows), Decimal(0))
            sums[name] = (value - price * cost, -cost)
        return sums

    def combine(a: Totals, b: Totals, sign: int) -> Totals:
        return {k: (a[k][0] + sign * b[k][0], a[k][1] + sign * b[k][1]) for k in names}

    def best(sums: Totals) -> str:
        return max(names, key=sums.__getitem__)

    rows = sorted(traces, key=lambda t: t.case)
    overall = total(rows)
    static = default = best(overall)
    best_value = overall[static][0]
    chosen: Rule | None = None
    domains: dict[str, Any] = {}
    for feature in times:
        bins: dict[Feature, list[Trace]] = defaultdict(list)
        missing = []
        tags = set()
        for row in rows:
            value = row.features.get(feature)
            if value is None:
                missing.append(row)
            else:
                tags.add(_feature(value))
                bins[value].append(row)
        if len(tags) > 1:
            raise ValueError("mixed feature types")
        if len(bins) < 2:
            continue
        numeric = tags == {"number"}
        fixed = total(missing)
        available = combine(overall, fixed, -1)
        left, count = total([]), 0
        keys = sorted(bins)
        for i, key in enumerate(keys):
            if numeric:
                if i == len(keys) - 1:
                    break
                left = combine(left, total(bins[key]), 1)
                count += len(bins[key])
                low, high = cast(int | float, key), cast(int | float, keys[i + 1])
                midpoint = low / 2 + high / 2
                cut: Feature = midpoint if low <= midpoint < high else low
            else:
                left = total(bins[key])
                count = len(bins[key])
                cut = key
            if min(count, len(rows) - len(missing) - count) < min_support:
                continue
            right = combine(available, left, -1)
            a, b = best(left), best(right)
            score = left[a][0] + right[b][0] + fixed[fallback][0] - penalty
            if a != b and score > best_value:
                chosen = Rule(feature, "le" if numeric else "eq", cut, a)
                default, best_value = b, score
                domains = {} if numeric else {feature: keys}

    def confidence(group: Sequence[Trace], name: str) -> float | None:
        flags = [row.results[name].correct for row in group]
        return None if None in flags else sum(x is True for x in flags) / len(flags)

    rules: tuple[Rule, ...] = ()
    right_rows = rows
    if chosen:
        left_rows: list[Trace] = []
        right_rows = []
        for row in rows:
            point = row.features.get(chosen.feature)
            if point is not None:
                (left_rows if chosen.matches(point) else right_rows).append(row)
        rules = (
            Rule(
                chosen.feature,
                chosen.op,
                chosen.value,
                chosen.route,
                confidence(left_rows, chosen.route),
            ),
        )
    return Router(
        tuple(routes),
        rules,
        default,
        fallback,
        times,
        decision_time,
        tuple(mandatory),
        _unit() if dispatch is None else dispatch,
        domains,
        confidence(right_rows, default),
        dict(
            source="development",
            cases=[t.case for t in rows],
            clusters=sorted({t.cluster or t.case for t in rows}),
            groups=dict(Counter(t.group for t in rows)),
            root=digest([t.to_dict() for t in rows]),
            static=static,
            static_utility=float(overall[static][0] / len(rows)),
            utility=float(best_value / len(rows)),
            cost_weight=cost_weight,
            split_cost=split_cost,
            min_support=min_support,
        ),
    )
