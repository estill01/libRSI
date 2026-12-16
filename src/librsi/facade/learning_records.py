"""Small host-facing inputs for adaptive strategy composition."""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from ..identity import FrozenMap
from ..records import Metric, Observation, TargetSnapshot


@dataclass(frozen=True)
class LearningCase:
    case_id: str
    payload: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.case_id, str) or not self.case_id.strip():
            raise ValueError("learning case requires an id")
        if not isinstance(self.payload, Mapping):
            raise TypeError("case payload must be a JSON object")
        object.__setattr__(self, "payload", FrozenMap(self.payload))

    @property
    def record(self) -> Observation:
        return Observation(
            kind="learning.case",
            value={"case_id": self.case_id, "payload": self.payload},
        )


def _number(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("task measurement must be numeric")
    if not math.isfinite(value):
        raise ValueError("task measurement must be finite")
    return float(value)


def metric_binding(metric: Metric | tuple[Metric, ...]) -> dict[str, Any]:
    """Keep singular admission records unchanged and pin every vector component."""
    if isinstance(metric, Metric):
        return {"metric_id": metric.metric_id, "metric_root": metric.root}
    if (
        not isinstance(metric, tuple)
        or len(metric) < 2
        or not all(isinstance(m, Metric) for m in metric)
    ):
        raise TypeError("task admission requires a Metric or a tuple of metrics")
    roots = {m.metric_id: m.root for m in metric}
    if len(roots) != len(metric):
        raise ValueError("learning metric ids must be distinct")
    return {"metric_roots": roots}


@dataclass(frozen=True)
class TaskMeasurement:
    """Actual host output with a scalar score or a complete metric-ID mapping."""

    output: Mapping[str, Any]
    value: float | Mapping[str, float]

    def __post_init__(self) -> None:
        if not isinstance(self.output, Mapping):
            raise TypeError("task output must be a JSON object")
        if isinstance(self.value, Mapping):
            if not self.value or any(not isinstance(k, str) or not k.strip() for k in self.value):
                raise ValueError("provide nonempty metric ids")
            numbers = {key: _number(value) for key, value in self.value.items()}
            object.__setattr__(self, "value", FrozenMap(numbers))
        else:
            object.__setattr__(self, "value", _number(self.value))
        object.__setattr__(self, "output", FrozenMap(self.output))

    @property
    def scalar(self) -> float:
        """A single-objective adapter must not silently discard other axes."""
        if isinstance(self.value, Mapping):
            raise TypeError("expected a scalar task measurement")
        return self.value

    def scores(self, metric_ids: Collection[str]) -> Mapping[str, float]:
        if isinstance(self.value, Mapping):
            if len(metric_ids) > 1 and set(self.value) == set(metric_ids):
                return self.value
        elif len(metric_ids) == 1:
            return {next(iter(metric_ids)): self.value}
        raise ValueError("measurement must match every configured metric exactly")


STAGE_BINDING = "stage-v1"
_MEASUREMENT_STAGES = frozenset({"training", "historical", "forward-shadow", "verification"})


def binds_stage(inputs: Observation) -> bool:
    """An older pass keeps its original observation shape, including on resume."""
    if "measurement_binding" not in inputs.value:
        return False
    if inputs.value["measurement_binding"] != STAGE_BINDING:
        raise ValueError("unsupported learning measurement binding")
    return True


def stage_fields(inputs: Observation, stage: str) -> dict[str, str]:
    if stage not in _MEASUREMENT_STAGES:
        raise ValueError("unknown learning measurement stage")
    return {"stage": stage} if binds_stage(inputs) else {}


def bound_measurement(
    record: object,
    *,
    inputs: Observation,
    snapshot: TargetSnapshot,
    case: Observation,
    adapter_id: str,
    stage: str,
    source: str,
) -> Observation:
    """Use the same binding for retries, training history and watched gates."""
    expected = stage_fields(inputs, stage)
    if (
        not isinstance(record, Observation)
        or record.kind not in {"learning.measurement", "learning.measurement-failure"}
        or record.source_refs != (inputs.ref, snapshot.ref, case.ref)
        or record.target_snapshot != snapshot
        or record.value.get("adapter_id") != adapter_id
        or record.value.get("stage") != expected.get("stage")
    ):
        raise ValueError(f"{source} measurement does not match its exact inputs")
    return record


@runtime_checkable
class LearningAdapter(Protocol):
    """The consumer owns configuration semantics, actual work, and measurement.

    Change adapter_id whenever execution or scoring semantics change. Evaluation
    must keep candidates isolated from the consumer's authoritative live target.
    """

    adapter_id: str

    def validate_configuration(self, configuration: Mapping[str, Any]) -> None: ...

    def evaluate(self, configuration: Mapping[str, Any], case: LearningCase) -> TaskMeasurement: ...


@dataclass(frozen=True)
class LearningPolicy:
    """One bounded generation per pass; the host decides when to request a pass."""

    objective: str
    metric: Metric
    minimum_effect: float
    min_new_feedback: int = 2
    max_feedback: int = 8
    max_candidates: int = 2
    max_cases: int = 8
    history_limit: int = 2
    reflect_on_failure: bool = False
    max_followups: int = 1
    additional_objectives: tuple[tuple[Metric, float], ...] = ()
    guardrails: tuple[tuple[Metric, float], ...] = ()
    objective_priorities: tuple[str, ...] = ()
    paired: bool = False
    group_key: str | None = None
    change_class: str = "reasoner"
    alpha: float = 0.05

    def __post_init__(self) -> None:
        from ..rsi import SELF_CHANGE_CLASSES

        if self.change_class not in SELF_CHANGE_CLASSES or not 0 < _number(self.alpha) < 1:
            raise ValueError("invalid change class or paired significance level")
        if type(self.paired) is not bool:
            raise ValueError("paired must be boolean")
        if self.group_key is not None and (
            not isinstance(self.group_key, str) or not self.group_key.strip()
        ):
            raise ValueError("group_key must name a payload field")
        if not isinstance(self.objective, str) or not self.objective.strip():
            raise ValueError("learning requires a measurable objective")
        if (
            not isinstance(self.metric, Metric)
            or self.metric.role != "objective"
            or self.metric.direction not in {"increase", "decrease"}
        ):
            raise ValueError("learning requires one increasing or decreasing objective metric")
        if (
            isinstance(self.minimum_effect, bool)
            or not isinstance(self.minimum_effect, (int, float))
            or not math.isfinite(self.minimum_effect)
            or self.minimum_effect <= 0
        ):
            raise ValueError("minimum effect must be positive and finite")
        for name, role in [("additional_objectives", "objective"), ("guardrails", "guardrail")]:
            entries = []
            for metric, bound in getattr(self, name):
                if (
                    not isinstance(metric, Metric)
                    or metric.role != role
                    or metric.direction == "target"
                ):
                    raise ValueError(f"expected an increasing or decreasing {role} metric")
                if _number(bound) < 0:
                    raise ValueError("minimum effects and allowed regressions must be nonnegative")
                entries.append((metric, float(bound)))
            object.__setattr__(self, name, tuple(entries))
        ids = self.metric_ids
        if len(set(ids)) != len(ids):
            raise ValueError("learning metric ids must be distinct")
        priorities = self.objective_priorities
        if not isinstance(priorities, tuple) or (
            priorities
            and (
                len(priorities) != len(self.objectives)
                or set(priorities) != {m.metric_id for m, _ in self.objectives}
            )
        ):
            raise ValueError("objective priorities must order every objective exactly once")
        for name in ("min_new_feedback", "max_feedback", "max_candidates", "max_cases"):
            value = getattr(self, name)
            if type(value) is not int or value < 2:
                raise ValueError(f"{name} must be an integer of at least 2")
        if self.min_new_feedback > min(self.max_feedback, self.max_cases):
            raise ValueError("feedback and case allowances cannot be smaller than the trigger")
        for name in ("history_limit", "max_followups"):
            if type(getattr(self, name)) is not int or getattr(self, name) < 0:
                raise ValueError(f"{name} must be a nonnegative integer")
        if type(self.reflect_on_failure) is not bool:
            raise ValueError("reflect_on_failure must be boolean")

    @property
    def objectives(self) -> tuple[tuple[Metric, float], ...]:
        return ((self.metric, self.minimum_effect), *self.additional_objectives)

    @property
    def metrics(self) -> tuple[Metric, ...]:
        return tuple(m for m, _ in (*self.objectives, *self.guardrails))

    @property
    def metric_ids(self) -> tuple[str, ...]:
        return tuple(m.metric_id for m in self.metrics)

    @property
    def admission_metrics(self) -> Metric | tuple[Metric, ...]:
        return self.metrics if len(self.metrics) > 1 else self.metric

    def accepts(self, feedback: Observation) -> bool:
        binding = metric_binding(self.admission_metrics)
        if any(
            feedback.value.get(k) != binding.get(k)
            for k in ("metric_root", "metric_roots", "metric_id")
        ):
            return False
        TaskMeasurement(feedback.value["output"], feedback.value["value"]).scores(self.metric_ids)
        return True

    def scoring(self) -> dict[str, Any]:
        values: dict[str, Any] = {
            "objective": self.objective,
            "metric": self.metric.to_dict(),
            "minimum_effect": self.minimum_effect,
        }
        for name in ("additional_objectives", "guardrails"):
            if criteria := getattr(self, name):
                values[name] = [[m.to_dict(), bound] for m, bound in criteria]
        if self.objective_priorities:
            values["objective_priorities"] = list(self.objective_priorities)
        return values

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.scoring(),
            **({"paired": True} if self.paired else {}),
            **({"change_class": self.change_class} if self.change_class != "reasoner" else {}),
            **({"alpha": self.alpha} if self.alpha != 0.05 else {}),
            **({"group_key": self.group_key} if self.group_key is not None else {}),
            "min_new_feedback": self.min_new_feedback,
            "max_feedback": self.max_feedback,
            "max_candidates": self.max_candidates,
            "max_cases": self.max_cases,
            "history_limit": self.history_limit,
            "reflect_on_failure": self.reflect_on_failure,
            "max_followups": self.max_followups,
        }
