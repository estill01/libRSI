"""Host interpretation and future expectations, separate from checked observations."""

from __future__ import annotations

from dataclasses import dataclass

from ...exchange.contracts import Record, fingerprint, nested, number, one_of, text


def statements(values: tuple[str, ...], *, required: bool = False) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)) or len(values) > 32 or (required and not values):
        raise ValueError("supply a bounded sequence of statements")
    return tuple(text(value, 1024) for value in values)


@dataclass(frozen=True, slots=True, kw_only=True)
class Prediction(Record):
    """An owner's forecast for a stated context and horizon in its own units."""

    estimate: float
    uncertainty: float
    unit: str
    horizon: str
    assumptions: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "estimate", number(self.estimate))
        object.__setattr__(self, "uncertainty", number(self.uncertainty, 0))
        text(self.unit, 64)
        text(self.horizon, 256)
        object.__setattr__(self, "assumptions", statements(self.assumptions, required=True))


@dataclass(frozen=True, slots=True, kw_only=True)
class Explanation(Record):
    """Describe the method and motivation without embedding a runnable program."""

    hypothesis: str
    reasoning: tuple[str, ...]
    assumptions: tuple[str, ...]
    limitations: tuple[str, ...]
    verification: tuple[str, ...]
    kind: str = "procedure"
    steps: tuple[str, ...] = ()
    preconditions: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    applicability: tuple[str, ...] = ()
    unknowns: tuple[str, ...] = ()
    generalization: str | None = None
    prediction: Prediction | None = None
    eliminated_by: str | None = None
    artifact: str | None = None

    def __post_init__(self) -> None:
        text(self.hypothesis, 1024)
        one_of(
            self.kind,
            (
                "procedure",
                "algorithm",
                "research_strategy",
                "constraint",
                "relationship",
                "failure_condition",
                "hypothesis",
            ),
        )
        required = ("reasoning", "limitations", "verification")
        for name in (
            *required,
            "assumptions",
            "steps",
            "preconditions",
            "constraints",
            "applicability",
            "unknowns",
        ):
            object.__setattr__(
                self, name, statements(getattr(self, name), required=name in required)
            )
        if self.artifact is not None:
            fingerprint(self.artifact)
        if self.generalization is not None:
            text(self.generalization, 1024)
        if self.prediction is not None:
            object.__setattr__(self, "prediction", nested(Prediction, self.prediction))
        if self.eliminated_by is not None:
            text(self.eliminated_by, 128)
