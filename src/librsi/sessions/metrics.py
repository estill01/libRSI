"""Executable measurement contracts and one decision rule for improvement sessions.

Rows are aligned by case. The host supplies individual observations from the
bound evaluator and owns the independence and completeness declarations.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from typing import Any

from ..experimental.evidence import _name
from ..experimental.statistics import _number
from ..identity import FrozenMap, digest
from ._estimation import Estimate, Estimator, difference, fraction

type Row = Mapping[str, Any]
type Rows = Sequence[Row]


@dataclass(frozen=True, slots=True)
class Metric:
    """One registered event measurement and its executable aggregation rule."""

    key: str
    unit: str
    direction: str
    formula: str
    population: str
    evaluator: str
    reference: str
    aggregation: str = "mean"
    missing: str = "reject"
    bounds: tuple[float, float] | None = None
    version: str = "1"

    def __post_init__(self) -> None:
        for label in (
            self.key,
            self.unit,
            self.formula,
            self.population,
            self.evaluator,
            self.reference,
            self.version,
        ):
            _name(label)
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", self.key):
            raise ValueError("invalid measurement key")
        if self.direction not in ("maximize", "minimize"):
            raise ValueError("choose maximize or minimize")
        if self.aggregation not in ("mean", "rate", "p95") or self.missing not in (
            "reject",
            "zero",
        ):
            raise ValueError("unknown aggregation or missing-data rule")
        if self.aggregation == "rate" and self.bounds is None:
            object.__setattr__(self, "bounds", (0.0, 1.0))
        if self.bounds is not None:
            low, high = map(_number, self.bounds)
            if not low < high or not math.isfinite(high - low):
                raise ValueError("declare finite increasing physical bounds")
            if self.aggregation == "rate" and (low, high) != (0.0, 1.0):
                raise ValueError("binary rates use the fraction scale [0, 1]")
            object.__setattr__(self, "bounds", (low, high))

    @property
    def sign(self) -> int:
        return 1 if self.direction == "maximize" else -1

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "bounds": None if self.bounds is None else list(self.bounds)}

    @classmethod
    def from_dict(cls, data: Row) -> Metric:
        return cls(**data)

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def _read(self, row: Row, binding: str) -> float:
        if self.key not in row:
            raise ValueError(f"missing measurement {self.key}")
        for tag, expected in (("_units", self.unit), ("_bindings", binding)):
            if tag in row and (
                not isinstance(row[tag], Mapping) or row[tag].get(self.key) != expected
            ):
                raise ValueError(f"incompatible {tag} for {self.key}")
        raw = row[self.key]
        if raw is None and self.missing == "zero":
            raw = 0.0
        if self.aggregation == "rate" and isinstance(raw, bool):
            raw = int(raw)
        value = _number(raw)
        if self.aggregation == "rate" and value not in (0, 1):
            raise ValueError("rate observations must be binary")
        if self.bounds is not None and not self.bounds[0] <= value <= self.bounds[1]:
            raise ValueError(f"{self.key} outside its declared bounds")
        return value

    def _values(self, rows: Rows) -> tuple[float, ...]:
        if not rows:
            raise ValueError("measurement needs observations")
        binding = self.root
        return tuple(self._read(row, binding) for row in rows)

    def measure(self, rows: Rows) -> dict[str, Any]:
        """Return the declared statistic with counts for binary rates."""
        values = self._values(rows)
        return {
            "metric": self.root,
            "unit": self.unit,
            "value": Estimator.point(self.aggregation, values),
            "count": len(values),
            "numerator": int(sum(values)) if self.aggregation == "rate" else None,
            "denominator": len(values) if self.aggregation == "rate" else None,
        }


@dataclass(frozen=True, slots=True)
class Criterion:
    """Bind a target or hard gate, optionally on a specified subpopulation."""

    metric: Metric
    role: str = "objective"
    kind: str = "absolute"
    target: float | None = None
    tolerance: float | None = None
    scope: str = "aggregate"
    subgroup: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.metric, Metric):
            raise TypeError("bind each criterion to a Metric")
        if self.role not in ("objective", "constraint") or self.kind not in (
            "absolute",
            "relative",
            "level",
        ):
            raise ValueError("invalid metric role or target kind")
        if self.scope not in ("aggregate", "case", "subgroup") or (
            self.scope == "case" and self.role != "constraint"
        ):
            raise ValueError("per-case rules must be hard constraints")
        if self.scope == "subgroup":
            if self.subgroup is None:
                raise ValueError("a subgroup rule needs a declared group")
            _name(self.subgroup)
        elif self.subgroup is not None:
            raise ValueError("subgroup requires subgroup scope")
        if self.target is None:
            if self.kind != "absolute":
                raise ValueError("a relative or level criterion needs a target")
            if self.role == "constraint" and self.tolerance is None:
                object.__setattr__(self, "tolerance", 0.0)
        else:
            value = _number(self.target)
            if self.kind != "level" and value < 0:
                raise ValueError("declare a nonnegative improvement in the chosen direction")
            object.__setattr__(self, "target", value)
        if self.tolerance is not None:
            if _number(self.tolerance) < 0:
                raise ValueError("nonnegative regression tolerance required")
            object.__setattr__(self, "tolerance", float(self.tolerance))

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "metric": self.metric.to_dict()}

    @classmethod
    def from_dict(cls, data: Row) -> Criterion:
        return cls(**{**data, "metric": Metric.from_dict(data["metric"])})

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def threshold(self, baseline: float) -> float:
        """Use decimal input precision so 0.8 with +10% requires exactly 0.88."""
        return _number(float(self._required(Fraction(str(_number(baseline))))))

    def _required(self, base: Fraction) -> Fraction:
        step = Fraction(str(self.target if self.target is not None else -(self.tolerance or 0.0)))
        if self.kind == "level":
            return step
        if self.kind == "relative":
            if base <= 0:
                raise ValueError("unstable relative baseline, specify an absolute target")
            step *= base
        return base + self.metric.sign * step


@dataclass(frozen=True, slots=True)
class Goal:
    """A frozen vector with at most one authorized preference rule."""

    criteria: tuple[Criterion, ...]
    priorities: tuple[str, ...] = ()
    weights: Mapping[str, float] = field(default_factory=FrozenMap)
    optimize: str | None = None
    alpha: float = 0.05

    def __post_init__(self) -> None:
        criteria = tuple(self.criteria)
        if not all(isinstance(c, Criterion) for c in criteria):
            raise TypeError("supply bound criteria")
        if len({c.metric.key for c in criteria}) != len(criteria):
            raise ValueError("duplicate metric key")
        objectives = {c.metric.key: c.metric for c in criteria if c.role == "objective"}
        if not objectives or not 0 < _number(self.alpha) < 1:
            raise ValueError("supply at least one objective and an alpha in (0,1)")
        if sum((bool(self.priorities), bool(self.weights), self.optimize is not None)) > 1:
            raise ValueError("authorize only one preference rule")
        if self.optimize is not None and self.optimize not in objectives:
            raise ValueError("optimize must name an objective")
        if isinstance(self.priorities, str) or (
            self.priorities and sorted(self.priorities) != sorted(objectives)
        ):
            raise ValueError("priorities must order each objective exactly once")
        if not isinstance(self.weights, Mapping):
            raise TypeError("supply a weight mapping")
        weights = {k: _number(v) for k, v in self.weights.items()}
        if weights and (
            set(weights) != objectives.keys()
            or min(weights.values()) <= 0
            or not math.isfinite(sum(weights.values()))
            or any(m.bounds is None for m in objectives.values())
        ):
            raise ValueError(
                "normalized utility requires bounds and positive weights on each objective"
            )
        object.__setattr__(self, "criteria", criteria)
        object.__setattr__(self, "priorities", tuple(self.priorities))
        object.__setattr__(self, "weights", FrozenMap(weights))

    @property
    def metrics(self) -> tuple[Metric, ...]:
        return tuple(c.metric for c in self.criteria)

    @property
    def objectives(self) -> tuple[Metric, ...]:
        return tuple(c.metric for c in self.criteria if c.role == "objective")

    @property
    def primary(self) -> Metric:
        name = self.optimize or (self.priorities[0] if self.priorities else self.objectives[0].key)
        return next(m for m in self.metrics if m.key == name)

    def utility(self, row: Row) -> float:
        """Project a single event onto the authorized utility axis without adjudicating it."""
        if not self.weights:
            raise ValueError("utility requires explicit weights")
        _validate_rows([row], self.root)
        values = {m.key: m.measure([row]) for m in self.objectives}
        return _scores(self, values, "value")[0]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": 1,
            "criteria": [c.to_dict() for c in self.criteria],
            "priorities": list(self.priorities),
            "weights": dict(self.weights),
            "optimize": self.optimize,
            "alpha": self.alpha,
        }

    @classmethod
    def from_dict(cls, data: Row) -> Goal:
        settings = dict(data)
        schema = settings.pop("schema", 1)
        if type(schema) is not int or schema != 1:
            raise ValueError("unknown decision contract version")
        settings["criteria"] = tuple(Criterion.from_dict(c) for c in settings["criteria"])
        return cls(**settings)

    @property
    def root(self) -> str:
        return digest(self.to_dict())


def look_alpha(alpha: float, look: int) -> float:
    """Allocate one new candidate/cohort decision from a lifetime error budget."""
    if not 0 < _number(alpha) < 1 or type(look) is not int or look < 1:
        raise ValueError("use an alpha in (0,1) and a one-based assessment index")
    return alpha / (look * (look + 1))


def _subset(criterion: Criterion, rows: Rows) -> Rows:
    if criterion.scope != "subgroup":
        return rows
    if any(row.get("_group") is None for row in rows):
        raise ValueError("missing protected subgroup assignment")
    result = [row for row in rows if row["_group"] == criterion.subgroup]
    if not result:
        raise ValueError("missing protected subgroup observations")
    return result


def _validate_rows(rows: Rows, root: str) -> None:
    if not rows or any(not isinstance(row, Mapping) for row in rows):
        raise ValueError("expected a nonempty cohort of measurement mappings")
    if any(row.get("_contract", root) != root for row in rows):
        raise ValueError("measurement contract changed")
    for key in ("_id", "_cluster"):
        if any(key in row for row in rows):
            if any(row.get(key) is None for row in rows):
                raise ValueError("incomplete case or cluster identities")
            if key == "_id" and len({digest(row[key]) for row in rows}) != len(rows):
                raise ValueError("duplicate case identities")


def _pairing(rows: Rows) -> tuple[str, ...]:
    """Use the same canonical identities as deduplication and cluster estimation."""
    return tuple(
        digest([row.get(key) for row in rows]) if any(key in row for row in rows) else ""
        for key in ("_id", "_cluster", "_group")
    )


def measure(goal: Goal, rows: Rows) -> dict[str, float]:
    """Compute development estimates, without making a decision or a claim."""
    _validate_rows(rows, goal.root)
    return {c.metric.key: c.metric.measure(_subset(c, rows))["value"] for c in goal.criteria}


def thresholds(goal: Goal, baseline: Mapping[str, float]) -> dict[str, float]:
    """Check feasibility against a frozen reference before funding a search."""
    result = {}
    for criterion in goal.criteria:
        metric = criterion.metric
        if metric.key not in baseline:
            raise ValueError(f"missing baseline for {metric.key}")
        base = _number(baseline[metric.key])
        threshold = criterion.threshold(base)
        if metric.bounds is not None:
            low, high = metric.bounds
            if not low <= base <= high:
                raise ValueError("baseline outside metric bounds")
            if (metric.sign > 0 and threshold > high) or (metric.sign < 0 and threshold < low):
                raise ValueError(f"impossible target for {metric.key} under declared bounds")
        result[metric.key] = threshold
    return result


def _target_effect(
    rule: Criterion, estimator: Estimator, base: Estimate, proposed: Estimate, gain: Estimate
) -> Estimate:
    """Compare to the original reference, retaining its joint sampling error."""
    sign = rule.metric.sign
    if rule.kind == "relative" and (not base.meets() or base.lower == 0):
        return Estimate(0, None, None)
    if base.exact is not None and proposed.exact is not None:
        # A census of 10/11 increasing to 11/11 meets a +10% target exactly.
        # Rounding each rate before the contrast would reject the boundary.
        return Estimate.census(sign * (proposed.exact - rule._required(base.exact)))
    if rule.target is not None:
        if rule.kind == "relative":
            factor = difference(1, rule.target, -sign)
            return estimator.contrast(proposed, base, sign, factor)
        if rule.kind == "level":
            level = Estimate(rule.target, rule.target, rule.target)
            return estimator.contrast(proposed, level, sign)
    offset = rule.target if rule.target is not None else -(rule.tolerance or 0.0)
    return Estimate(
        difference(gain.value, offset),
        None if gain.lower is None else difference(gain.lower, offset),
        None if gain.upper is None else difference(gain.upper, offset),
    )


def _case_check(
    rule: Criterion, base: Sequence[float], candidate: Sequence[float], active: Sequence[float]
) -> int:
    failed = 0
    sign = rule.metric.sign
    for original, trial, incumbent in zip(base, candidate, active, strict=True):
        target_ok = sign * difference(trial, rule.threshold(original)) >= 0
        margin_ok = (
            rule.tolerance is None
            or min(sign * difference(trial, original), sign * difference(trial, incumbent))
            >= -rule.tolerance
        )
        failed += int(not target_ok or not margin_ok)
    return failed


def _binding(rule: Criterion) -> dict[str, Any]:
    return {
        "metric": rule.metric.root,
        "unit": rule.metric.unit,
        "aggregation": rule.metric.aggregation,
        "direction": rule.metric.direction,
        "role": rule.role,
        "scope": rule.scope,
        "subgroup": rule.subgroup,
        "kind": rule.kind,
        "target": rule.target,
        "tolerance": rule.tolerance,
    }


def _metric_report(
    rule: Criterion, baseline: Rows, candidate: Rows, incumbent: Rows, alpha: float, census: bool
) -> dict[str, Any]:
    metric = rule.metric
    rows = _subset(rule, baseline)
    original = metric._values(rows)
    trial = metric._values(_subset(rule, candidate))
    active = metric._values(_subset(rule, incumbent))
    counts = (
        tuple(Counter(digest(row["_cluster"]) for row in rows).values())
        if "_cluster" in rows[0]
        else (1,) * len(rows)
    )
    estimator = Estimator(metric.aggregation, metric.bounds, alpha, counts, census)
    base, proposed, current = map(estimator.estimate, (original, trial, active))
    gain = estimator.contrast(proposed, base, metric.sign)
    increment = estimator.contrast(proposed, current, metric.sign)
    target = _target_effect(rule, estimator, base, proposed, gain)
    stable = base.lower is not None and base.lower > 0
    target_met = target.meets()
    target_failed = target.excludes()
    failed_cases = 0
    if rule.scope == "case":
        failed_cases = _case_check(rule, original, trial, active)
        feasible = target_met = failed_cases == 0
        hard_failed = target_failed = not feasible
    else:
        feasible = rule.role != "constraint" or target_met
        hard_failed = rule.role == "constraint" and target_failed
        if rule.tolerance is not None:
            floor = -rule.tolerance
            feasible &= gain.meets(floor) and increment.meets(floor)
            hard_failed |= gain.excludes(floor) or increment.excludes(floor)
    threshold = None
    if rule.kind != "relative" or base.value > 0:
        threshold = (
            float(rule._required(base.exact))
            if base.exact is not None
            else rule.threshold(base.value)
        )
    relative = fraction(gain.value, base.value) if base.value > 0 else None
    ratio = None
    if base.exact is not None and base.exact > 0 and gain.exact is not None:
        relative = _number(float(gain.exact / base.exact))
        ratio = [relative, relative]
    elif stable and gain.lower is not None and gain.upper is not None:
        assert base.lower is not None and base.upper is not None
        extremes = [
            fraction(d, b) for d in (gain.lower, gain.upper) for b in (base.lower, base.upper)
        ]
        ratio = [min(extremes), max(extremes)]
    return {
        **_binding(rule),
        "method": estimator.method,
        "n": len(counts),
        "count": len(rows),
        "effective_n": estimator.effective_n,
        "alpha": alpha,
        "numerator": int(sum(trial)) if metric.aggregation == "rate" else None,
        "baseline_numerator": int(sum(original)) if metric.aggregation == "rate" else None,
        "denominator": len(rows) if metric.aggregation == "rate" else None,
        "baseline": base.value,
        "baseline_interval": base.interval(),
        "candidate": proposed.value,
        "candidate_interval": proposed.interval(),
        "incumbent": current.value,
        "incumbent_interval": current.interval(),
        "increment": increment.value,
        "increment_lower": increment.lower,
        "increment_upper": increment.upper,
        "gain": gain.value,
        "lower": gain.lower,
        "upper": gain.upper,
        "relative": relative,
        "relative_interval": ratio,
        "threshold": threshold,
        "contrast": target.value if rule.kind != "relative" or stable else None,
        "contrast_lower": target.lower,
        "contrast_upper": target.upper,
        "unstable_baseline": rule.kind == "relative" and not stable,
        "target_met": target_met,
        "target_failed": target_failed,
        "failed_cases": failed_cases,
        "feasible": feasible,
        "hard_failed": hard_failed,
    }


def _coordinate(metric: Metric, item: Row, field: str) -> Fraction:
    value = _number(item[field])
    if metric.aggregation == "rate":
        # A success count or a change in count is exact even if its fraction
        # (for example, 1/3) cannot be stored as an exact float. Interval
        # endpoints still retain their full statistical uncertainty.
        count = item["denominator"]
        if type(count) is not int or count <= 0:
            raise ValueError("invalid measurement denominator")
        if field in ("candidate", "value"):
            successes = item["numerator"]
            if (
                type(successes) is not int
                or not 0 <= successes <= count
                or successes / count != value
            ):
                raise ValueError("rate disagrees with its numerator and denominator")
            return Fraction(successes, count)
        point = "increment" if field.startswith("increment") else "gain"
        if value == item[point]:
            return Fraction(round(value * count), count)
    return Fraction(str(value))


def _utility(goal: Goal, reports: Row, field: str) -> tuple[Fraction, Fraction]:
    """Return normalized utility and the rounding resolution of stored means."""
    weighted = total = resolution = Fraction()
    for metric in goal.objectives:
        assert metric.bounds is not None
        low, high = (Fraction(str(x)) for x in metric.bounds)
        item = reports[metric.key]
        value = _coordinate(metric, item, field)
        weight = Fraction(str(goal.weights[metric.key]))
        scale = weight / (high - low)
        if metric.aggregation == "mean" and item["count"] > 1:
            # Unlike a rate, a serialized mean has no exact numerator.
            # Allow half an ulp for rounding to float and half for the
            # shortest decimal representation when comparing saved results.
            resolution += scale * Fraction(math.ulp(float(value)))
        if field in ("candidate", "value"):
            value = value - low if metric.sign > 0 else high - value
        weighted += scale * value
        total += weight
    return weighted / total, resolution / total


def _scores(goal: Goal, reports: Row, field: str = "candidate") -> tuple[float, ...]:
    gains = field not in ("candidate", "value")
    if goal.weights:
        value, resolution = _utility(goal, reports, field)
        return (0.0 if gains and abs(value) <= resolution else float(value),)
    names = (
        (goal.optimize,)
        if goal.optimize
        else goal.priorities or tuple(m.key for m in goal.objectives)
    )
    signs = {m.key: m.sign for m in goal.objectives}
    return tuple(_number(reports[k][field]) * (1 if gains else signs[k]) for k in names)


def progress(goal: Goal, report: Row, field: str = "gain") -> float | None:
    """Project a signed change or simultaneous bound onto the spending axis.

    Weighted goals use normalized utility. Other policies track the primary
    metric in native units. This projection never adjudicates a hard gate.
    """
    if field not in ("gain", "lower", "upper", "increment", "increment_lower", "increment_upper"):
        raise ValueError("use a signed gain, increment or corresponding interval endpoint")
    if report.get("contract") != goal.root:
        raise ValueError("cannot measure progress under different decision contracts")
    metrics = report["metrics"]
    if not goal.weights:
        value = metrics[goal.primary.key][field]
        return None if value is None else _number(value)
    if any(metrics[m.key][field] is None for m in goal.objectives):
        return None
    return _scores(goal, metrics, field)[0]


def _better(goal: Goal, reports: Row, field: str) -> bool | None:
    """The authorized preference is coordinatewise monotone on signed gains."""
    values = {m.key: reports[m.key][field] for m in goal.objectives}
    if goal.optimize:
        values = {goal.optimize: values[goal.optimize]}
    if any(v is None for v in values.values()):
        return None
    scores = _scores(goal, reports, field)
    if goal.priorities or goal.optimize or goal.weights:
        return scores > (0.0,) * len(scores)
    return min(scores) >= 0 and max(scores) > 0


def assess(
    goal: Goal,
    baseline: Rows,
    candidate: Rows,
    *,
    incumbent: Rows | None = None,
    alpha: float,
    census: bool = False,
) -> dict[str, Any]:
    """Apply one frozen policy at any gate to paired, direct observations.

    Supply a fresh allocation from look_alpha for each independent decision.
    Six simultaneous intervals per metric cover three levels, gains versus
    both versions and the relative target contrast. Subsequent comparisons
    and preferences use only this simultaneous region.
    """
    if type(census) is not bool or not 0 < _number(alpha) <= goal.alpha:
        raise ValueError("declare census status and a positive look alpha within the goal budget")
    active = baseline if incumbent is None else incumbent
    root = goal.root
    _validate_rows(baseline, root)
    pairing = _pairing(baseline)
    for cohort in (candidate, active):
        if cohort is baseline:
            continue
        _validate_rows(cohort, root)
        if len(cohort) != len(baseline) or _pairing(cohort) != pairing:
            raise ValueError(
                "measurements require identical paired cohorts and cluster assignments"
            )
    adjusted = alpha / (6 * len(goal.criteria))
    if adjusted == 0:
        raise ValueError("error allocation exhausted")
    reports = {
        c.metric.key: _metric_report(c, baseline, candidate, active, adjusted, census)
        for c in goal.criteria
    }
    primary = reports[goal.primary.key]
    feasible = all(r["feasible"] for r in reports.values())
    violated = any(r["hard_failed"] for r in reports.values())
    qualified = feasible and all(
        _better(goal, reports, bound) is True for bound in ("lower", "increment_lower")
    )
    rejected = violated or any(
        _better(goal, reports, bound) is False for bound in ("upper", "increment_upper")
    )
    targets = [r for r in reports.values() if r["role"] == "objective" and r["target"] is not None]
    target_met = qualified and all(r["target_met"] for r in targets)
    target_failed = any(r["target_failed"] for r in targets)
    if violated:
        status = "infeasible"
    elif target_met:
        status = "qualified"
    elif rejected:
        status = "rejected"
    elif qualified and target_failed:
        status = "improved"
    else:
        status = "inconclusive"
    return {
        "contract": root,
        "alpha": alpha,
        "census": census,
        "status": status,
        "feasible": feasible,
        "qualified": qualified,
        "target_met": target_met,
        "inconclusive": status == "inconclusive",
        "primary": goal.primary.key,
        "baseline": primary["baseline"],
        "candidate": primary["candidate"],
        "incumbent": primary["incumbent"],
        "gain": primary["gain"],
        "increment": primary["increment"],
        "metrics": reports,
        "scores": list(_scores(goal, reports)),
    }


def select(goal: Goal, reports: Mapping[str, Row]) -> dict[str, Any]:
    """Rank feasible candidates only. Publication requires independent qualification."""
    root = goal.root
    expected = {rule.metric.key: _binding(rule) for rule in goal.criteria}
    feasible = {}
    for key, report in reports.items():
        _name(key)
        if report.get("contract") != root:
            raise ValueError("cannot pool different decision contracts")
        metrics = report.get("metrics")
        if not isinstance(metrics, Mapping) or set(metrics) != set(expected):
            raise ValueError("selection requires a complete assessment of every bound metric")
        for rule in goal.criteria:
            name = rule.metric.key
            item = metrics[name]
            if (
                not isinstance(item, Mapping)
                or any(k not in item or item[k] != value for k, value in expected[name].items())
                or type(item.get("feasible")) is not bool
                or type(item.get("hard_failed")) is not bool
                or (item["feasible"] and item["hard_failed"])
                or "candidate" not in item
            ):
                raise ValueError(f"inconsistent assessment for {name}")
            value = _number(item["candidate"])
            bounds = rule.metric.bounds
            if bounds is not None and not bounds[0] <= value <= bounds[1]:
                raise ValueError(f"candidate outside declared bounds for {name}")
            if item["feasible"] and (
                (rule.role == "constraint" and item.get("target_met") is not True)
                or (rule.scope == "case" and item.get("failed_cases") != 0)
                or (
                    rule.scope != "case"
                    and rule.tolerance is not None
                    and any(
                        k not in item or _number(item[k]) < -rule.tolerance
                        for k in ("lower", "increment_lower")
                    )
                )
            ):
                raise ValueError(f"unsupported protection for {name}")
        if report.get("feasible") is not all(item["feasible"] for item in metrics.values()):
            raise ValueError("assessment disagrees with individual metric protections")
        if report["feasible"]:
            feasible[key] = {
                metric.key: _number(metrics[metric.key]["candidate"]) for metric in goal.objectives
            }

    def dominates(left: str, right: str) -> bool:
        differences = [
            m.sign * (feasible[left][m.key] - feasible[right][m.key]) for m in goal.objectives
        ]
        return min(differences) >= 0 and max(differences) > 0

    frontier = sorted(key for key in feasible if not any(dominates(k, key) for k in feasible))
    if not frontier:
        return {"frontier": [], "winner": None, "status": "no-feasible-candidate"}
    if goal.weights:
        estimates = {key: _utility(goal, reports[key]["metrics"], "candidate") for key in frontier}
        floor = max(value - resolution for value, resolution in estimates.values())
        choices = [
            key for key, (value, resolution) in estimates.items() if value + resolution >= floor
        ]
    elif goal.priorities or goal.optimize:
        scores = {key: _scores(goal, reports[key]["metrics"]) for key in frontier}
        best = max(scores.values())
        choices = [k for k in frontier if scores[k] == best]
    else:
        choices = frontier
    # Identical outcomes are interchangeable. Never break a real trade-off by id.
    winner = choices[0] if all(feasible[k] == feasible[choices[0]] for k in choices) else None
    return {
        "frontier": frontier,
        "winner": winner,
        "status": "selected" if winner is not None else "review",
    }
