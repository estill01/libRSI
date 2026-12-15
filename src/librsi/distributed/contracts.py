"""Immutable work envelopes exchanged with local and remote experiment workers."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from typing import Any, Protocol

from ..application import APPLICATION_ACTION_KINDS
from ..identity import FrozenMap, digest
from ..resources import Budget, Ledger


class LostLease(RuntimeError):
    """Only a current, unexpired lease can contribute a result."""


def _name(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("distributed identities must be nonempty strings")
    return value


def _positive(value: int) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError("expected a positive count")
    return value


def _resources(values: Mapping[str, float]) -> FrozenMap:
    for key, value in values.items():
        _name(key)
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("resources must be finite and nonnegative")
    return FrozenMap(values)


@dataclass(frozen=True)
class Worker:
    """One versioned execution environment and its available capacity."""

    worker_id: str
    environment: str
    capabilities: tuple[str, ...]
    slots: int = 1
    capacity: Mapping[str, float] = field(default_factory=FrozenMap)
    investigations: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        _name(self.worker_id)
        _name(self.environment)
        if isinstance(self.capabilities, str) or not self.capabilities:
            raise ValueError("worker requires one or more capabilities")
        object.__setattr__(
            self, "capabilities", tuple(sorted({_name(c) for c in self.capabilities}))
        )
        if self.investigations is not None:
            if isinstance(self.investigations, str):
                raise ValueError("scope must be a sequence of investigation ids")
            object.__setattr__(
                self, "investigations", tuple(sorted({_name(c) for c in self.investigations}))
            )
        _positive(self.slots)
        object.__setattr__(self, "capacity", _resources(self.capacity))

    def _accepts(self, job: Experiment, available: Mapping[str, Fraction] | None = None) -> bool:
        """Check an assignment against this binding, including its resource limits."""
        return (
            job.environment == self.environment
            and job.capability in self.capabilities
            and (self.investigations is None or job.investigation in self.investigations)
            and all(
                Fraction(str(amount))
                <= (
                    available.get(key, Fraction(0))
                    if available is not None
                    else Fraction(str(self.capacity.get(key, 0)))
                )
                for key, amount in job.requirements.items()
            )
        )

    def to_dict(self) -> dict[str, Any]:
        return dict(
            worker_id=self.worker_id,
            environment=self.environment,
            capabilities=list(self.capabilities),
            slots=self.slots,
            capacity=dict(self.capacity),
            investigations=None if self.investigations is None else list(self.investigations),
        )


@dataclass(frozen=True)
class Experiment:
    """An isolated, replay-safe experiment. Adoption is excluded from this contract."""

    investigation: str
    task_id: str
    capability: str
    environment: str
    inputs: Mapping[str, Any]
    budget: Budget = Budget(evaluations=1)
    requirements: Mapping[str, float] = field(default_factory=FrozenMap)
    priority: int = 0
    max_attempts: int = 2

    def __post_init__(self) -> None:
        for name in (self.investigation, self.task_id, self.capability, self.environment):
            _name(name)
        if self.capability in APPLICATION_ACTION_KINDS:
            raise ValueError("workers cannot dispatch application actions")
        if not isinstance(self.inputs, Mapping) or not isinstance(self.budget, Budget):
            raise TypeError("an experiment requires a JSON object and a budget")
        _positive(self.max_attempts)
        _positive(self.budget.evaluations)
        if type(self.priority) is not int:
            raise ValueError("priority must be an integer")
        object.__setattr__(self, "inputs", FrozenMap(self.inputs))
        object.__setattr__(self, "requirements", _resources(self.requirements))

    def to_dict(self) -> dict[str, Any]:
        return dict(
            investigation=self.investigation,
            task_id=self.task_id,
            capability=self.capability,
            environment=self.environment,
            inputs=FrozenMap(self.inputs).to_dict(),
            budget=asdict(self.budget),
            requirements=dict(self.requirements),
            priority=self.priority,
            max_attempts=self.max_attempts,
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Experiment:
        return cls(**{**data, "budget": Budget(**data["budget"])})

    @property
    def root(self) -> str:
        """Stable idempotency key across all retries and workers."""
        return digest(self.to_dict())


@dataclass(frozen=True)
class Lease:
    experiment: Experiment
    worker: Worker
    attempt: int
    token: str
    expires_at: float

    def __post_init__(self) -> None:
        if _positive(self.attempt) > self.experiment.max_attempts:
            raise ValueError("attempt exceeds the experiment limit")
        _name(self.token)
        if type(self.expires_at) not in (int, float) or not math.isfinite(self.expires_at):
            raise ValueError("lease expiry must be a finite timestamp")

    def to_dict(self) -> dict[str, Any]:
        return dict(
            experiment=self.experiment.to_dict(),
            worker=self.worker.to_dict(),
            attempt=self.attempt,
            token=self.token,
            expires_at=self.expires_at,
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Lease:
        return cls(
            Experiment.from_dict(data["experiment"]),
            Worker(**data["worker"]),
            data["attempt"],
            data["token"],
            data["expires_at"],
        )


class Coordinator(Protocol):
    """Worker access only. Registration, cancellation and adoption stay with the owner."""

    def claim(self, worker: Worker) -> Lease | None: ...

    def renew(self, lease: Lease) -> float: ...

    def finish(
        self,
        lease: Lease,
        *,
        usage: Mapping[str, float],
        output: Mapping[str, Any] | None = None,
        error: str | None = None,
        retryable: bool = False,
    ) -> None: ...


class Evaluator(Protocol):
    """Caller-supplied pure or idempotent implementation, keyed by experiment.root."""

    def __call__(self, experiment: Experiment, ledger: Ledger, /) -> Mapping[str, Any]: ...
