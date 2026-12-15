"""Data-only observations. Native evaluators, policies and ledgers retain authority."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

type Document = dict[str, Any]
type Costs = Mapping[str, int | float]
KINDS = frozenset(
    ("plan", "stage", "experiment", "finding", "decision", "network", "routing", "checkpoint")
)
# This guard prevents common accidental disclosures. Hosts must still project
# only approved aggregates. Free text cannot be reliably classified here.
PRIVATE_FIELDS = {
    "apikey",
    "accesstoken",
    "authorization",
    "bearer",
    "cookie",
    "credential",
    "credentials",
    "password",
    "privatekey",
    "rawprompt",
    "refreshtoken",
    "secret",
    "token",
    "environment",
    "rawinput",
    "headers",
}


def require(ok: object, message: str) -> None:
    if not ok:
        raise ValueError(message)


def canonical(data: object) -> bytes:
    return json.dumps(
        data, allow_nan=False, separators=(",", ":"), sort_keys=True, ensure_ascii=False
    ).encode("utf-8")


def digest(data: object) -> str:
    return hashlib.sha256(canonical(data)).hexdigest()


def label(value: str, *, maximum: int = 4096, required: bool = False) -> str:
    require(
        type(value) is str and len(value) <= maximum and (not required or value.strip()),
        "Expected bounded text",
    )
    require(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", value), "Invalid text")
    return value


def _value(value: object, depth: int = 0) -> Any:
    require(depth <= 12, "Observation too deeply nested")
    if isinstance(value, Mapping):
        require(len(value) <= 256, "Too many fields")
        result = {}
        for k, v in value.items():
            require(type(k) is str, "Evidence keys must be text")
            label(k, maximum=256, required=True)
            normalized = re.sub("[^a-z0-9]", "", k.lower())
            require(normalized not in PRIVATE_FIELDS, "Omit private fields from observations")
            result[k] = _value(v, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        require(len(value) <= 512, "Too many entries")
        return [_value(v, depth + 1) for v in value]
    if type(value) is str:
        return label(value, maximum=8192)
    if value is None or type(value) is bool:
        return value
    require(
        (type(value) is int or type(value) is float) and abs(value) <= 1e300,
        "Use finite JSON quantities",
    )
    return value


def evidence_map(data: Mapping[str, Any] | None) -> Document:
    if data is None:
        return {}
    require(isinstance(data, Mapping), "Expected evidence object")
    public: Document = _value(data)
    require(len(canonical(public)) <= 16384, "Observation exceeds 16 KiB")
    return public


def amounts(data: Costs | None) -> Document:
    if data is None:
        return {}
    result = evidence_map(data)
    for key, value in result.items():
        require(re.fullmatch("[a-z][a-z0-9_]{0,63}", key), "Use simple resource identifiers")
        require(
            type(value) in (int, float) and value >= 0 and math.isfinite(value),
            "Invalid resource quantity",
        )
    return result


def _point(data: Mapping[str, Any] | None) -> Document | None:
    if data is None:
        return None
    p = evidence_map(data)
    require(
        set(p) == {"label", "metric", "value", "direction", "phase", "unit"},
        "Incomplete measurement",
    )
    for k in ("label", "metric", "unit"):
        label(p[k], maximum=256, required=k != "unit")
    require(
        p["direction"] in ("min", "max")
        and p["phase"] in ("baseline", "candidate", "qualification", "monitor"),
        "Unknown measurement scale or phase",
    )
    require(type(p["value"]) in (int, float), "Invalid measured value")
    return p


@dataclass(frozen=True, slots=True)
class Outcome:
    """The host's decision. A recommendation must never be interpreted as consent."""

    title: str
    summary: str
    decision: str
    limitation: str
    next_step: str
    baseline: str = ""
    observed: str = ""
    verified: str = ""
    approved: str = ""
    active: str = ""
    usage: Costs = field(default_factory=dict)
    evidence: Mapping[str, Any] = field(default_factory=dict)
    source: str = ""

    def to_dict(self) -> Document:
        fields = (
            "title",
            "summary",
            "decision",
            "limitation",
            "next_step",
            "baseline",
            "observed",
            "verified",
            "approved",
            "active",
            "source",
        )
        return {
            **{k: label(getattr(self, k), required=k in fields[:5]) for k in fields},
            "usage": amounts(self.usage),
            "evidence": evidence_map(self.evidence),
        }


@dataclass(frozen=True, slots=True)
class Context:
    """Per-operation stream. Emit only public aggregate data and safe references."""

    run_id: str
    workdir: Path
    _publish: Callable[[Document], None]
    _boundary: Callable[[], None]

    def checkpoint(self) -> None:
        """Check for a host-requested pause or cancellation before the next call."""
        self._boundary()

    def emit(
        self,
        kind: str,
        title: str,
        detail: str = "",
        *,
        source: str = "",
        actor: str = "",
        evidence: Mapping[str, Any] | None = None,
        usage: Costs | None = None,
        sample: Mapping[str, Any] | None = None,
        disposition: str = "",
        limitation: str = "",
        next_step: str = "",
    ) -> None:
        require(kind in KINDS, "Unknown observation type")
        self._publish(
            dict(
                kind=kind,
                title=label(title, required=True, maximum=512),
                detail=label(detail),
                source=label(source),
                actor=label(actor, maximum=160),
                evidence=evidence_map(evidence),
                usage=amounts(usage),
                sample=_point(sample),
                disposition=label(disposition, maximum=160),
                limitation=label(limitation),
                next_step=label(next_step),
            )
        )
        self.checkpoint()


@dataclass(frozen=True, slots=True)
class Investigation:
    """A trusted, bounded runner. No callbacks are invoked by a metadata read."""

    key: str
    title: str
    summary: str
    capability: str
    objective: str
    method: str
    constraints: tuple[str, ...]
    limits: Costs
    workload: str
    run: Callable[[Context], Outcome]
    requires: tuple[str, ...] = ()

    def describe(self) -> Document:
        require(re.fullmatch("[a-z][a-z0-9_-]{0,95}", self.key), "Invalid investigation key")
        missing = [k for k in self.requires if importlib.util.find_spec(k) is None]
        return dict(
            key=self.key,
            title=label(self.title, required=True),
            summary=label(self.summary),
            capability=label(self.capability),
            objective=label(self.objective, required=True),
            method=label(self.method),
            constraints=[label(item) for item in self.constraints],
            limits=amounts(self.limits),
            workload=label(self.workload),
            requires=list(self.requires),
            available=not missing,
            setup=(
                f"Missing {', '.join(missing)}. Install the server extra from your checkout with python -m pip install '.[server]'."
                if set(missing) & {"fastapi", "uvicorn"}
                else f"Ask the host to install {', '.join(missing)}."
                if missing
                else ""
            ),
            missing=missing,
        )


# Historical demos and ordinary hosted work share one supervision contract.
Demo = Investigation
