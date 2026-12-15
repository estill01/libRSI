"""Portable development evidence for the native search selector."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from .identity import FrozenMap, digest
from .objectives import _reported, _units
from .recursion import SelectorProblem, _finite, _put
from .search import Choice, Hybrid, Integer, Real, Trial, characterize
from .search.history import _value
from .search.portfolio import _prior, reward
from .search.records import scores

type Data = Mapping[str, Any]


def name(value: str) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError("provide a normalized nonempty identity")
    return value


def finite(value: float) -> float:
    if not _finite(value):
        raise ValueError("expected finite evidence and costs")
    return value if abs(value) >= 2**53 else float(value)


def checked_ratios(ratios: Data, **values: float) -> None:
    """Only accept reduced fractions matching their displayed fields."""
    if not isinstance(ratios, Mapping) or not ratios or not ratios.keys() <= values.keys():
        raise ValueError("invalid historical ratios")
    for key, pair in ratios.items():
        if (
            not isinstance(pair, tuple)
            or len(pair) != 2
            or any(type(x) is not int for x in pair)
            or pair[1] <= 0
        ):
            raise ValueError("invalid historical ratio")
        exact = Fraction(*pair)
        if (
            exact.as_integer_ratio() != pair
            or _reported(exact) != values[key]
            or _units(values[key]) == exact
        ):
            raise ValueError("inconsistent historical ratio")


def _endpoint(value: float) -> float:
    # A change of numeric type alone cannot buy another independent task.
    return float(value) if value == float(value) else value


def envelope(kind: str, body: Data) -> dict[str, Any]:
    row = FrozenMap({"schema": 1, "kind": kind, **body}).to_dict()
    return {**row, "root": digest(row)}


def unpack(data: Data, kind: str) -> dict[str, Any]:
    body = FrozenMap(data).to_dict()
    root = body.pop("root", None)
    if (
        root != digest(body)
        or body.get("kind") != kind
        or type(body.get("schema")) is not int
        or body["schema"] != 1
    ):
        raise ValueError(f"invalid {kind} version or content digest")
    del body["schema"], body["kind"]
    return body


def checked_selector(data: Data | None) -> FrozenMap:
    """Validate native knobs and the only portable program language."""
    config = _prior(data)
    for key, spec in config["programs"].items():
        hybrid = Hybrid(tuple(spec["parents"]), spec["expression"])
        if key != hybrid.name or digest(spec) != digest(hybrid.to_dict()):
            raise ValueError("invalid search program identity")
    return FrozenMap(config)


def _sizes(problem: SelectorProblem) -> tuple[int, ...]:
    sizes = []
    for dim in problem.space.values():
        if isinstance(dim, Choice):
            sizes.append(("choice", len(dim.values)))
        elif isinstance(dim, Integer):
            sizes.append(("integer", dim.high - dim.low + 1))
        elif isinstance(dim, Real):
            sizes.append(("real", dim.points))
        else:
            raise ValueError("unknown search dimension")
    return tuple(size for _, size in sorted(sizes))


@dataclass(frozen=True, slots=True)
class TaskContext:
    """Public, pre-evaluation metadata. Neither labels nor observed scores are features."""

    task_id: str
    family: str
    version: str
    features: FrozenMap
    shape: FrozenMap
    sizes: tuple[int, ...]
    trials: int
    seed: int
    width: int
    gain_index: int
    cost_weight: float
    children: tuple[str, ...]
    hierarchy: str

    def __post_init__(self) -> None:
        for key in (self.task_id, self.family, self.version, self.hierarchy, *self.children):
            name(key)
        for key in ("features", "shape"):
            object.__setattr__(self, key, FrozenMap(getattr(self, key)))
        object.__setattr__(self, "sizes", tuple(self.sizes))
        object.__setattr__(self, "children", tuple(self.children))
        if (
            len(set(self.ids)) != len(self.ids)
            or not self.sizes
            or any(type(n) is not int or n < 1 for n in (*self.sizes, self.trials, self.width))
            or type(self.seed) is not int
            or type(self.gain_index) is not int
            or not 0 <= self.gain_index < self.width
            or finite(self.cost_weight) < 0
        ):
            raise ValueError("invalid task description")

    @property
    def ids(self) -> tuple[str, ...]:
        return (self.task_id, *self.children)

    @classmethod
    def from_problem(
        cls,
        problem: SelectorProblem,
        *,
        family: str = "general",
        version: str = "1",
        features: Data | None = None,
    ) -> TaskContext:
        if not isinstance(problem, SelectorProblem):
            raise TypeError("supply a versioned selector problem")
        children = []
        hierarchy = []
        child = problem.child
        while child is not None:
            children.append(child.name)
            hierarchy.append(
                (
                    characterize(child.space),
                    _sizes(child),
                    child.trials,
                    len(child.baseline),
                    child.gain_index,
                    child.cost_weight,
                )
            )
            child = child.child
        return cls(
            problem.name,
            family,
            version,
            FrozenMap(features),
            FrozenMap(characterize(problem.space)),
            _sizes(problem),
            problem.trials,
            problem.seed,
            len(problem.baseline),
            problem.gain_index,
            finite(problem.cost_weight),
            tuple(children),
            digest(hierarchy),
        )

    def relatedness(self, other: TaskContext) -> float:
        """Reject semantic mismatches and discount differences in scale."""
        if (
            self.family != other.family
            or self.version != other.version
            or digest(self.features) != digest(other.features)
            or self.shape != other.shape
            or self.width != other.width
            or self.gain_index != other.gain_index
            or self.cost_weight != other.cost_weight
            or self.hierarchy != other.hierarchy
            or len(self.sizes) != len(other.sizes)
        ):
            return 0.0
        differences = []
        for left, right in zip(
            (*self.sizes, self.trials), (*other.sizes, other.trials), strict=True
        ):
            if max(left, right) > 4 * min(left, right):
                return 0.0
            differences.append(abs(math.log2(left) - math.log2(right)))
        return 1 / (1 + sum(differences) / len(differences))

    def to_dict(self) -> dict[str, Any]:
        return envelope("selector-context", {key: getattr(self, key) for key in self.__slots__})

    @classmethod
    def from_dict(cls, data: Data) -> TaskContext:
        return cls(**unpack(data, "selector-context"))

    @property
    def root(self) -> str:
        return self.to_dict()["root"]


@dataclass(frozen=True, slots=True)
class Observation:
    """One task counts once. Only the reduced, development-only trajectory is retained."""

    context: TaskContext
    fingerprint: str
    evidence_ids: tuple[str, ...]
    cost: float
    failed: bool
    samples: tuple[FrozenMap, ...]
    programs: FrozenMap

    @property
    def ids(self) -> frozenset[str]:
        return frozenset((*self.context.ids, *self.evidence_ids))

    def to_dict(self) -> dict[str, Any]:
        return envelope(
            "selector-observation",
            dict(
                context=self.context.to_dict(),
                fingerprint=self.fingerprint,
                evidence_ids=self.evidence_ids,
                cost=self.cost,
                failed=self.failed,
                samples=self.samples,
                programs=self.programs,
            ),
        )

    @classmethod
    def from_dict(cls, data: Data) -> Observation:
        row = unpack(data, "selector-observation")
        row["context"] = TaskContext.from_dict(row["context"])
        row["evidence_ids"] = tuple(row["evidence_ids"])
        row["samples"] = tuple(FrozenMap(item) for item in row["samples"])
        row["programs"] = checked_selector({"programs": row["programs"]})["programs"]
        result = cls(**row)
        if (
            type(result.failed) is not bool
            or finite(result.cost) < max(1, len(result.samples))
            or len(result.samples) > result.context.trials
            or not result.failed
            and not result.samples
            or not name(result.fingerprint)
            or any(
                not name(item["strategy"])
                or not 0 <= finite(item["reward"]) <= 1
                or finite(item["gain"]) < 0
                or (result.failed and (item["gain"] or item["reward"]))
                for item in result.samples
            )
        ):
            raise ValueError("invalid historical strategy observation")
        for item in result.samples:
            if "ratios" in item:
                checked_ratios(item["ratios"], gain=item["gain"])
        return result


def observe(
    problem: SelectorProblem,
    context: TaskContext,
    trials: Sequence[Trial | Data],
    *,
    selector: Data | None,
    cost: float | None,
    failed: bool,
    failed_strategy: str | None,
    evidence_ids: Sequence[str],
    native_family: str,
) -> Observation:
    if (
        type(failed) is not bool
        or not failed
        and (not trials or failed_strategy is not None)
        or len(trials) > problem.trials
        or isinstance(evidence_ids, str | bytes)
    ):
        raise ValueError("invalid or incomplete development trajectory")
    ids = tuple(sorted(name(item) for item in evidence_ids))
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate source evidence")
    # A provider can fail before emitting any usable Trial. Count the attempt
    # even if the caller has no method attribution for that failure.
    invoice = finite(cost) if cost is not None else float(max(1, len(trials)))
    if invoice < max(1, len(trials)):
        raise ValueError("account for all attempted development evaluations")
    programs = checked_selector(selector)["programs"]
    seen: set[str] = set()
    samples = []
    trajectory = []
    observed_programs = {}
    index = context.gain_index
    baseline = problem.baseline[index]
    best = baseline
    allowed = {digest([context.shape, key]) for key in ("", context.family, native_family)}
    for trial in trials:
        row = trial.to_dict() if isinstance(trial, Trial) else trial
        check_stage(row)
        check_stage(row.get("provenance", {}))
        check_stage(row.get("forecast", {}))
        if row.get("forecast", {}).get("context") not in (None, *allowed):
            raise ValueError("trial belongs to another search context")
        if row.get("dimensions"):
            raise ValueError("rebind changed dimensions before learning selector priors")
        config = digest(problem.space.validate(row["config"]))
        if config in seen:
            raise ValueError("duplicate configuration in one development search")
        seen.add(config)
        method = name(row["strategy"])
        values = scores(row["scores"])
        if len(values) != context.width or type(row["seed"]) is not int:
            raise ValueError("development score or seed does not match the task")
        if method in programs:
            observed_programs[method] = programs[method]
        trajectory.append((method, row["seed"], config, tuple(map(_endpoint, values))))
        # Derive credit from measured scores, never a provider's self-reported
        # reward. A prior transfer is billed, but cannot win credit as a method.
        value = values[index]
        eligible = not failed and method != "transfer" and all(x >= 0 for x in values[:index])
        improvement = reward((value,), (best,)) if eligible else 0.0
        if eligible:
            best = max(best, value)
        sample: dict[str, Any] = dict(strategy=method, reward=improvement)
        if eligible and max(abs(value), abs(baseline), abs(value - baseline)) >= 2**53:
            _put(sample, "gain", max(Fraction(), _value(value) - _value(baseline)))
        else:
            sample["gain"] = finite(max(0.0, value - baseline)) if eligible else 0.0
        samples.append(FrozenMap(sample))
    if not samples and failed_strategy is not None:
        samples.append(FrozenMap(dict(strategy=name(failed_strategy), gain=0.0, reward=0.0)))
    source = trajectory if trajectory else [context.task_id, failed_strategy]
    # Individual ticket seeds are part of the trace. Changing only the task
    # name or declared seed cannot turn copied measurements into new support.
    fingerprint = digest([problem.space.root, tuple(map(_endpoint, problem.baseline)), source, ids])
    return Observation(
        context, fingerprint, ids, invoice, failed, tuple(samples), FrozenMap(observed_programs)
    )


def check_stage(row: Data) -> None:
    if not isinstance(row, Mapping) or any(
        row.get(key, "development") != "development" for key in ("stage", "split")
    ):
        raise ValueError("only development observations may inform strategy memory")
