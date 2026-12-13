"""Portable procedural knowledge as versioned native observations."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..identity import FrozenMap, canonical_json, digest
from ..records import Observation, RecordRef

DISCOVERY = "discovery.v1"


def label(text: str) -> str:
    if not isinstance(text, str) or not text or text.strip() != text:
        raise ValueError("discovery identifiers require normalized nonempty text")
    return text


def labels(values: Sequence[str]) -> tuple[str, ...]:
    if isinstance(values, str) or not isinstance(values, Sequence):
        raise TypeError("provide a sequence of identifiers")
    result = tuple(sorted(label(value) for value in values))
    if len(set(result)) != len(result):
        raise ValueError("duplicate discovery identifier")
    return result


def number(value: float, *, positive: bool = False) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or (positive and value < 0):
        raise ValueError("invalid discovery measurement")
    return float(value)


def subset(required: Mapping[str, Any], observed: Mapping[str, Any]) -> bool:
    return all(
        key in observed and canonical_json(observed[key]) == canonical_json(value)
        for key, value in required.items()
    )


@dataclass(frozen=True, kw_only=True)
class Discovery:
    """One observation about a versioned procedure. Positive gain favors reuse."""

    context: str
    kind: str
    family: str
    run_id: str
    procedure: FrozenMap
    gain: float | None
    features: FrozenMap = field(default_factory=FrozenMap)
    requirements: FrozenMap = field(default_factory=FrozenMap)
    dependencies: FrozenMap = field(default_factory=FrozenMap)
    limitations: tuple[str, ...] = ()
    description: str = ""
    failure: str | None = None
    cost: float | None = None
    uncertainty: float | None = None
    share_with: tuple[str, ...] = ()
    evidence: tuple[RecordRef, ...] = ()
    parent: RecordRef | None = None
    record: Observation = field(init=False, repr=False)

    def __post_init__(self) -> None:
        for text in (self.context, self.kind, self.family, self.run_id):
            label(text)
        if self.failure is not None:
            label(self.failure)
        if not isinstance(self.description, str):
            raise TypeError("discovery description must be text")
        for key in ("procedure", "features", "requirements", "dependencies"):
            values = getattr(self, key)
            if not isinstance(values, Mapping):
                raise TypeError("discovery data requires mappings")
            object.__setattr__(self, key, FrozenMap(values))
        if not self.procedure or not subset(self.requirements, self.features):
            raise ValueError("a discovery needs a procedure and satisfied requirements")
        for name, version in self.dependencies.items():
            label(name)
            label(version)
        if self.parent is not None and self.parent.record_type != "observation":
            raise ValueError("replication must cite a discovery observation")
        if self.gain is not None:
            object.__setattr__(self, "gain", number(self.gain))
        for key in ("uncertainty", "cost"):
            value = getattr(self, key)
            if value is not None:
                object.__setattr__(self, key, number(value, positive=True))
        object.__setattr__(self, "share_with", labels(self.share_with))
        object.__setattr__(self, "limitations", labels(self.limitations))
        object.__setattr__(self, "evidence", tuple(self.evidence))
        record = Observation(
            kind=DISCOVERY,
            value={
                "context": self.context,
                "kind": self.kind,
                "family": self.family,
                "run_id": self.run_id,
                "procedure": self.procedure,
                "gain": self.gain,
                "features": self.features,
                "requirements": self.requirements,
                "dependencies": self.dependencies,
                "limitations": self.limitations,
                "description": self.description,
                "failure": self.failure,
                "cost": self.cost,
                "uncertainty": self.uncertainty,
                "share_with": self.share_with,
            },
            source_refs=self.evidence,
            lineage=() if self.parent is None else (self.parent,),
        )
        object.__setattr__(self, "record", record)

    @property
    def root(self) -> str:
        return self.record.root

    @property
    def procedure_id(self) -> str:
        return digest((self.kind, self.procedure))

    @property
    def promising(self) -> bool:
        return (
            self.failure is None and self.gain is not None and self.gain > (self.uncertainty or 0)
        )

    @classmethod
    def from_record(cls, record: Observation) -> Discovery:
        if not isinstance(record, Observation) or record.kind != DISCOVERY or record.metadata:
            raise ValueError("expected an exact discovery record")
        entry = cls(
            **record.value,
            evidence=record.source_refs,
            parent=record.lineage[0] if record.lineage else None,
        )
        if entry.root != record.root:
            raise ValueError("discovery record has an incompatible shape")
        return entry
