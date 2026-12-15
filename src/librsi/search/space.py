"""Serializable conditional parameter spaces. A choice may be an entire structure."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from graphlib import CycleError, TopologicalSorter
from random import Random
from types import MappingProxyType
from typing import Any

from ..identity import FrozenMap, digest, freeze, thaw


@dataclass(frozen=True)
class Dimension(ABC):
    """A dimension is enabled when all declared parent values match exactly."""

    when: Mapping[str, Any] = field(default_factory=FrozenMap, kw_only=True)

    def __post_init__(self) -> None:
        object.__setattr__(self, "when", FrozenMap(self.when))

    def active(self, config: Mapping[str, Any]) -> bool:
        return all(k in config and digest(config[k]) == digest(v) for k, v in self.when.items())

    @abstractmethod
    def normalize(self, value: Any) -> Any:
        raise NotImplementedError

    @abstractmethod
    def draw(self, rng: Random) -> Any:
        raise NotImplementedError

    @abstractmethod
    def grid(self) -> Sequence[Any]:
        raise NotImplementedError

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        raise NotImplementedError


@dataclass(frozen=True)
class Real(Dimension):
    low: float
    high: float
    points: int = 5

    def __post_init__(self) -> None:
        super().__post_init__()
        if (
            any(type(x) not in (int, float) or not math.isfinite(x) for x in (self.low, self.high))
            or self.low >= self.high
            or not math.isfinite(self.high - self.low)
        ):
            raise ValueError("real bounds must specify a finite increasing interval")
        if type(self.points) is not int or not 2 <= self.points <= 100_000:
            raise ValueError("grid size must be between 2 and 100000")
        object.__setattr__(self, "low", float(self.low))
        object.__setattr__(self, "high", float(self.high))

    def normalize(self, value: Any) -> float:
        if type(value) not in (int, float) or not self.low <= value <= self.high:
            raise ValueError("value outside real interval")
        return float(value)

    def draw(self, rng: Random) -> float:
        return min(self.high, max(self.low, rng.uniform(self.low, self.high)))

    def grid(self) -> tuple[float, ...]:
        import numpy as np

        return tuple(map(float, np.linspace(self.low, self.high, self.points)))

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": "real",
            "low": self.low,
            "high": self.high,
            "points": self.points,
            "when": thaw(self.when),
        }


@dataclass(frozen=True)
class Integer(Dimension):
    low: int
    high: int

    def __post_init__(self) -> None:
        super().__post_init__()
        if type(self.low) is not int or type(self.high) is not int or self.low > self.high:
            raise ValueError("integer bounds must be ordered integers")

    def normalize(self, value: Any) -> int:
        if type(value) is not int or not self.low <= value <= self.high:
            raise ValueError("value outside integer interval")
        return value

    def draw(self, rng: Random) -> int:
        return rng.randint(self.low, self.high)

    def grid(self) -> range:
        return range(self.low, self.high + 1)

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "integer", "low": self.low, "high": self.high, "when": thaw(self.when)}


@dataclass(frozen=True)
class Choice(Dimension):
    values: Sequence[Any]

    def __post_init__(self) -> None:
        super().__post_init__()
        if (
            not isinstance(self.values, Sequence)
            or isinstance(self.values, str | bytes)
            or not self.values
        ):
            raise ValueError("choices require a nonempty sequence")
        values = tuple(freeze(item) for item in self.values)
        if len({digest(item) for item in values}) != len(values):
            raise ValueError("choice values must be distinct")
        object.__setattr__(self, "values", values)

    def normalize(self, value: Any) -> Any:
        key = digest(value)
        for option in self.values:
            if digest(option) == key:
                return option
        raise ValueError("value outside choices")

    def draw(self, rng: Random) -> Any:
        return rng.choice(self.values)

    def grid(self) -> Sequence[Any]:
        return self.values

    def to_dict(self) -> dict[str, Any]:
        return {"kind": "choice", "values": thaw(self.values), "when": thaw(self.when)}


def _decode_dimensions(value: Mapping[str, Any]) -> dict[str, Dimension]:
    """Decode additions before resolving their parents in the combined space."""
    if not isinstance(value, Mapping):
        raise ValueError("expected a mapping of search dimensions")
    dimensions: dict[str, Dimension] = {}
    for key, spec in value.items():
        options = dict(spec)
        kind = options.pop("kind", None)
        if kind == "real":
            dimensions[key] = Real(**options)
        elif kind == "integer":
            dimensions[key] = Integer(**options)
        elif kind == "choice":
            dimensions[key] = Choice(**options)
        else:
            raise ValueError("unrecognized search dimension")
    return dimensions


@dataclass(frozen=True, init=False, eq=False, slots=True)
class Space(Mapping[str, Dimension]):
    """An immutable search space with deterministic parent-before-child traversal."""

    _dimensions: Mapping[str, Dimension]

    def __init__(self, dimensions: Mapping[str, Dimension | Sequence[Any]]) -> None:
        if not dimensions or any(type(k) is not str or not k.strip() for k in dimensions):
            raise ValueError("space requires named dimensions")
        nodes = {k: d if isinstance(d, Dimension) else Choice(d) for k, d in dimensions.items()}
        if not any(d.when for d in nodes.values()):
            object.__setattr__(self, "_dimensions", MappingProxyType(dict(sorted(nodes.items()))))
            return
        # TopologicalSorter silently adds unknown predecessors. Reject them first,
        # and sort each ready generation to preserve the original grid and seed order.
        order: TopologicalSorter[str] = TopologicalSorter()
        for name, dim in nodes.items():
            if not dim.when.keys() <= nodes.keys():
                raise ValueError("conditional dimensions have a cycle or unknown parent")
            order.add(name, *dim.when)
        try:
            order.prepare()
        except CycleError as exc:
            raise ValueError("conditional dimensions have a cycle or unknown parent") from exc
        ordered: dict[str, Dimension] = {}
        while order.is_active():
            ready = sorted(order.get_ready())
            for k in ready:
                dimension = nodes[k]
                for key, value in dimension.when.items():
                    if digest(ordered[key].normalize(value)) != digest(value):
                        raise ValueError("condition must use the parent's canonical type")
                ordered[k] = dimension
            order.done(*ready)
        object.__setattr__(self, "_dimensions", MappingProxyType(ordered))

    def __iter__(self) -> Iterator[str]:
        return iter(self._dimensions)

    def __len__(self) -> int:
        return len(self._dimensions)

    def __getitem__(self, key: str) -> Dimension:
        return self._dimensions[key]

    def extend(self, dimensions: Mapping[str, Dimension]) -> Space:
        if self.keys() & dimensions.keys():
            raise ValueError("discovery may add dimensions but cannot redefine them")
        return Space({**self, **dimensions})

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {k: d.to_dict() for k, d in self.items()}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> Space:
        return cls(_decode_dimensions(value))

    def validate(self, config: Mapping[str, Any]) -> FrozenMap:
        normalized: dict[str, Any] = {}
        for key, dim in self.items():
            if dim.active(normalized):
                if key not in config:
                    raise ValueError(f"missing active dimension {key}")
                normalized[key] = dim.normalize(config[key])
        if config.keys() != normalized.keys():
            raise ValueError("unknown or inactive dimensions")
        return FrozenMap(normalized)

    def sample(self, seed: int) -> dict[str, Any]:
        rng = Random(seed)
        config: dict[str, Any] = {}
        for key, dim in self.items():
            if dim.active(config):
                config[key] = thaw(dim.draw(rng))
        return config

    def grid(self) -> Iterator[FrozenMap]:
        """Yield every active combination without materializing the product."""
        names = tuple(self)
        point: dict[str, Any] = {}

        def visit(index: int) -> Iterator[FrozenMap]:
            if index == len(names):
                yield FrozenMap(point)
                return
            name = names[index]
            dim = self[name]
            if dim.active(point):
                for value in dim.grid():
                    point[name] = value
                    yield from visit(index + 1)
                point.pop(name)
            else:
                yield from visit(index + 1)

        yield from visit(0)
