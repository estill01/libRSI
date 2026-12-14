"""Closed, version-pinned integer and Boolean claims with recipient-local observations.

This wire profile is independent of Knowledge and its registry. It checks a
particular mapping and cannot authorize any action or establish source truth.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping as Object
from dataclasses import MISSING, InitVar, dataclass, field, fields
from typing import Self

from ...identity import canonical_json, digest
from ..contracts import FINGERPRINT, Data, Record, Row, decode, nested
from ._language import OPS, Scalar

DEFAULT_NAMESPACE = "librsi"
MAX_BYTES = 1 << 20
MAX_INTEGER = (1 << 53) - 1
_MAX_BITS = 256
_MAX_EXPANSION = 4096
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9._-]{0,79}")
_UNIT = re.compile(r"1|%|°C|[A-Za-z][A-Za-z0-9_./%-]{0,47}")
_NAMESPACE = re.compile(r"[a-z][a-z0-9_-]{0,62}")
_INTERVAL = {"clock": "min", "°C": "deltaC"}
_BOOL = ("bool", "bool", 1)
_ONE = ("int", "1", 1)
_COMPARISONS = ("eq", "lt", "le", "gt", "ge")
_BOOLEAN = ("and", "or", "not", "implies", "iff")
type Measure = tuple[str, str, int]


class Refusal(ValueError):
    """A safe reason code. No received text or private values appear in the message."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"scoped claim refused ({code})")


def _check(ok: bool, code: str) -> None:
    if not ok:
        raise Refusal(code)


def _name(value: str) -> None:
    _check(isinstance(value, str) and bool(_NAME.fullmatch(value)), "name")


def _pin(value: str) -> None:
    _check(isinstance(value, str) and bool(re.fullmatch(FINGERPRINT, value)), "fingerprint")


def _version(value: str, namespace: str, kind: str) -> None:
    _check(
        isinstance(namespace, str)
        and bool(_NAMESPACE.fullmatch(namespace))
        and value == f"{namespace}.{kind}.v1",
        "version",
    )


def _scalar(value: Scalar | None, sort: str) -> None:
    if sort == "bool":
        _check(type(value) is bool, "boolean")
    else:
        _check(type(value) is int and abs(value) <= MAX_INTEGER, "integer")


def _measure(sort: str, unit: str, scale: int) -> None:
    _check(sort in ("int", "bool"), "sort")
    _check(isinstance(unit, str) and bool(_UNIT.fullmatch(unit)), "unit")
    _check(type(scale) is int and 1 <= scale <= MAX_INTEGER, "scale")
    if sort == "bool":
        _check(unit == "bool" and scale == 1, "boolean_measure")
    else:
        _check(unit != "bool", "integer_measure")


def _items[T: Record](kind: type[T], rows: tuple[T, ...], maximum: int) -> tuple[T, ...]:
    _check(isinstance(rows, (tuple, list)) and len(rows) <= maximum, "count")
    try:
        return tuple(nested(kind, row) for row in rows)
    except Refusal:
        raise
    except (TypeError, ValueError):
        raise Refusal("fields") from None


def _read(raw: bytes | str) -> Row:
    _check(isinstance(raw, (str, bytes)) and len(raw) <= MAX_BYTES, "size")
    try:
        encoded = raw.encode("utf-8") if isinstance(raw, str) else raw
        _check(len(encoded) <= MAX_BYTES, "size")
        return decode(encoded)
    except Refusal:
        raise
    except ValueError:
        raise Refusal("json") from None


class _Wire(Record):
    __slots__ = ()

    @property
    def id(self) -> str:
        return digest(self.to_dict())

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict()).encode("utf-8")


class _Document(_Wire):
    __slots__ = ()
    schema_version: str

    @property
    def namespace(self) -> str:
        # The constructor already checked this value against the caller's pin.
        return self.schema_version.split(".", 1)[0]

    @classmethod
    def from_json(cls, raw: bytes | str, *, namespace: str = DEFAULT_NAMESPACE) -> Self:
        return cls.from_dict(_read(raw), namespace=namespace)

    @classmethod
    def from_dict(cls, data: Data, *, namespace: str = DEFAULT_NAMESPACE) -> Self:
        shape = {f.name: f for f in fields(cls)}
        _check(
            isinstance(data, Object)
            and data.keys() <= shape.keys()
            and all(k in data or f.default is not MISSING for k, f in shape.items()),
            "fields",
        )
        return cls(**{**data, "expected_namespace": namespace})


@dataclass(frozen=True, slots=True, kw_only=True)
class Node(Record):
    id: str
    op: str
    sort: str
    unit: str
    scale: int = 1
    args: tuple[str, ...] = ()
    value: Scalar | None = None
    concept: str | None = None

    def __post_init__(self) -> None:
        _name(self.id)
        _measure(self.sort, self.unit, self.scale)
        _check(
            self.op in ("input", "literal", "add", "sub", "mul", *_COMPARISONS, *_BOOLEAN),
            "operation",
        )
        _check(isinstance(self.args, (tuple, list)) and len(self.args) <= 8, "arity")
        for arg in self.args:
            _name(arg)
        object.__setattr__(self, "args", tuple(self.args))
        if self.op in ("input", "literal"):
            _check(not self.args, "arity")
        elif self.op in ("and", "or"):
            _check(len(self.args) >= 2, "arity")
        else:
            _check(len(self.args) == (1 if self.op == "not" else 2), "arity")
        if self.op == "literal":
            _scalar(self.value, self.sort)
        else:
            _check(self.value is None, "literal")
        if self.concept is not None:
            _check(self.op == "input", "concept")
            _pin(self.concept)

    @property
    def measure(self) -> Measure:
        return self.sort, self.unit, self.scale

    def to_dict(self) -> Row:
        row = Record.to_dict(self)
        if self.concept is None:
            del row["concept"]
        return row


@dataclass(frozen=True, slots=True, kw_only=True)
class Condition(Record):
    id: str
    node: str
    evidence: str | None = None

    def __post_init__(self) -> None:
        _name(self.id)
        _name(self.node)
        if self.evidence is not None:
            _pin(self.evidence)


def _result_type(op: str, args: tuple[Measure, ...]) -> Measure:
    if op in _BOOLEAN:
        _check(all(a == _BOOL for a in args), "boolean_operands")
        return _BOOL
    a, b = args
    _check(a[0] == b[0] == "int", "integer_operands")
    if op == "mul":
        _check(a[1] not in _INTERVAL and b[1] not in _INTERVAL, "absolute")
        _check(_ONE in args, "product")
        return b if a == _ONE else a
    _check(a == b, "measure_mismatch")
    if op in _COMPARISONS:
        return _BOOL
    if a[1] in _INTERVAL:
        _check(op == "sub", "absolute")
        return "int", _INTERVAL[a[1]], a[2]
    return a


def _graph(nodes: tuple[Node, ...], roots: list[str]) -> None:
    """Bound the unfolded tree without ever constructing it."""
    measures: dict[str, Measure] = {}
    depths: dict[str, int] = {}
    sizes: dict[str, int] = {}
    used = set(roots)
    inputs = 0
    for node in nodes:
        key = node.id
        _check(key not in measures, "duplicate_node")
        _check(all(a in measures for a in node.args), "reference")
        if node.args:
            expected = _result_type(node.op, tuple(measures[a] for a in node.args))
            _check(node.measure == expected, "result_measure")
        measures[key] = node.measure
        used.update(node.args)
        inputs += node.op == "input"
        depths[key] = 1 + max((depths[a] for a in node.args), default=0)
        sizes[key] = 1 + sum(sizes[a] for a in node.args)
        _check(depths[key] <= 32, "depth")
        _check(sizes[key] <= _MAX_EXPANSION, "expansion")
    _check(inputs <= 64, "inputs")
    _check(all(measures.get(k) == _BOOL for k in roots), "boolean_root")
    _check(used == measures.keys(), "unused")
    _check(inputs + sum(sizes[k] + 2 for k in roots) <= _MAX_EXPANSION, "expansion")


@dataclass(frozen=True, slots=True, kw_only=True)
class Claim(_Document):
    schema_version: str
    interpretation: str
    nodes: tuple[Node, ...]
    conclusion: str
    assumptions: tuple[Condition, ...] = ()
    exceptions: tuple[Condition, ...] = ()
    failures: tuple[Condition, ...] = ()
    origin: str | None = None
    expected_namespace: InitVar[str] = DEFAULT_NAMESPACE

    def __post_init__(self, expected_namespace: str) -> None:
        _version(self.schema_version, expected_namespace, "claim")
        _check(
            isinstance(self.interpretation, str)
            and 1 <= len(self.interpretation) <= 4096
            and bool(self.interpretation.strip())
            and not re.search(r"[\ud800-\udfff]", self.interpretation),
            "interpretation",
        )
        if self.origin is not None:
            _pin(self.origin)
        _name(self.conclusion)
        object.__setattr__(self, "nodes", _items(Node, self.nodes, 256))
        _check(bool(self.nodes), "count")
        for key in ("assumptions", "exceptions", "failures"):
            object.__setattr__(self, key, _items(Condition, getattr(self, key), 96))
        conditions = (*self.assumptions, *self.exceptions, *self.failures)
        _check(len(conditions) <= 96, "conditions")
        _check(len({c.id for c in conditions}) == len(conditions), "duplicate_condition")
        _graph(self.nodes, [self.conclusion, *(item.node for item in conditions)])
        _check(len(self.to_bytes()) <= MAX_BYTES, "size")


@dataclass(frozen=True, slots=True, kw_only=True)
class Observation(Record):
    node: str
    unit: str
    value: Scalar
    evidence: str
    scale: int = 1

    def __post_init__(self) -> None:
        _name(self.node)
        _pin(self.evidence)
        sort = "bool" if type(self.value) is bool else "int"
        _scalar(self.value, sort)
        _measure(sort, self.unit, self.scale)


@dataclass(frozen=True, slots=True, kw_only=True)
class Mapping(_Document):
    schema_version: str
    claim: str
    observations: tuple[Observation, ...]
    context: str | None = None
    expected_namespace: InitVar[str] = DEFAULT_NAMESPACE

    def __post_init__(self, expected_namespace: str) -> None:
        _version(self.schema_version, expected_namespace, "mapping")
        _pin(self.claim)
        if self.context is not None:
            _pin(self.context)
        rows = _items(Observation, self.observations, 256)
        _check(len({(r.node, r.evidence) for r in rows}) == len(rows), "duplicate_evidence")
        object.__setattr__(self, "observations", rows)
        _check(len(self.to_bytes()) <= MAX_BYTES, "size")


@dataclass(frozen=True, slots=True)
class Trace(Record):
    """Local calculation. Includes evidence and exact values. Keep it private."""

    node: Node
    state: str
    value: Scalar | None
    observations: tuple[Observation, ...] = ()
    blocked_by: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return self.node.id

    def to_dict(self) -> Row:
        row = Record.to_dict(self)
        if type(self.value) is int and abs(self.value) > MAX_INTEGER:
            row["value"] = str(self.value)
        return row


@dataclass(frozen=True, slots=True)
class ConditionValue(Record):
    id: str
    role: str
    value: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Evaluation(_Wire):
    """The identity covers the wire projection, excluding the local trace."""

    schema_version: str
    claim: str
    mapping: str
    conditions: tuple[ConditionValue, ...]
    applicability: str
    conclusion: str
    failures: tuple[str, ...]
    unresolved: tuple[str, ...]
    conflicts: tuple[str, ...]
    overflow: tuple[str, ...]
    trace: tuple[Trace, ...] = field(repr=False)
    effectiveness: str = field(default="unmeasured", init=False)
    benefit: str = field(default="unmeasured", init=False)
    authorized: bool = field(default=False, init=False)

    def to_dict(self) -> Row:
        return dict(
            schema_version=self.schema_version,
            claim=self.claim,
            mapping=self.mapping,
            conditions=[c.to_dict() for c in self.conditions],
            applicability=self.applicability,
            conclusion=self.conclusion,
            failures=list(self.failures),
            unresolved=list(self.unresolved),
            conflicts=list(self.conflicts),
            overflow=list(self.overflow),
            effectiveness=self.effectiveness,
            benefit=self.benefit,
            authorized=self.authorized,
        )

    @property
    def missing(self) -> tuple[str, ...]:
        return tuple(t.id for t in self.trace if t.state == "missing")

    @property
    def conflicting(self) -> tuple[str, ...]:
        return self.conflicts

    @property
    def triggered_failures(self) -> tuple[str, ...]:
        return self.failures


def _step(node: Node, terms: dict[str, Trace], observations: tuple[Observation, ...]) -> Trace:
    if node.op == "input":
        if not observations:
            return Trace(node, "missing", None)
        first = observations[0].value
        if any(item.value != first for item in observations):
            return Trace(node, "contradictory", None, observations)
        return Trace(node, "known", first, observations)
    if node.op == "literal":
        return Trace(node, "known", node.value)
    blocked = tuple(k for k in node.args if terms[k].state != "known")
    if blocked:
        conflict = any(terms[k].state == "contradictory" for k in blocked)
        return Trace(node, "contradictory" if conflict else "unknown", None, blocked_by=blocked)
    values: list[Scalar] = []
    for key in node.args:
        value = terms[key].value
        assert value is not None
        values.append(value)
    result: Scalar
    if node.op == "and":
        result = all(values)
    elif node.op == "or":
        result = any(values)
    elif node.op == "implies":
        result = not values[0] or bool(values[1])
    elif node.op == "iff":
        result = values[0] == values[1]
    else:
        result = OPS[node.op](*values)
    if type(result) is int and result.bit_length() > _MAX_BITS:
        return Trace(node, "overflow", None)
    return Trace(node, "known", result)


def _truth(term: Trace) -> str:
    if term.state == "contradictory":
        return "contradictory"
    if term.value is None:
        return "unknown"
    return "true" if term.value else "false"


def evaluate(claim: Claim, mapping: Mapping) -> Evaluation:
    """Compute one bounded instance without invoking a verifier or external service."""
    _check(isinstance(claim, Claim) and isinstance(mapping, Mapping), "record")
    _check(claim.namespace == mapping.namespace, "version")
    _check(mapping.claim == claim.id, "claim_pin")
    inputs = {n.id: n for n in claim.nodes if n.op == "input"}
    grouped: dict[str, list[Observation]] = defaultdict(list)
    for row in mapping.observations:
        _check(row.node in inputs, "input_reference")
        slot = inputs[row.node]
        _check(slot.unit == row.unit and slot.scale == row.scale, "binding_measure")
        grouped[row.node].append(row)
    terms: dict[str, Trace] = {}
    for node in claim.nodes:
        terms[node.id] = _step(node, terms, tuple(grouped.get(node.id, ())))
    trace = tuple(terms.values())
    conflicts = tuple(sorted(key for key in inputs if terms[key].state == "contradictory"))
    missing = tuple(key for key in inputs if terms[key].state == "missing")
    overflow = tuple(t.id for t in trace if t.state == "overflow")
    conditions = tuple(
        ConditionValue(c.id, role, _truth(terms[c.node]))
        for role, group in (
            ("assumption", claim.assumptions),
            ("exception", claim.exceptions),
            ("failure", claim.failures),
        )
        for c in group
    )
    scope = tuple(c for c in conditions if c.role != "failure")
    if conflicts:
        applicability = "contradictory"
    elif any(c.value == ("false" if c.role == "assumption" else "true") for c in scope):
        applicability = "inapplicable"
    elif any(c.value == "unknown" for c in scope):
        applicability = "unknown"
    else:
        applicability = "applicable"
    failures: tuple[str, ...] = ()
    conclusion = applicability
    if applicability == "applicable":
        checks = tuple(c for c in conditions if c.role == "failure")
        failures = tuple(c.id for c in checks if c.value == "true")
        conclusion = _truth(terms[claim.conclusion])
        if failures:
            conclusion = "false"
        elif conclusion == "true" and any(c.value == "unknown" for c in checks):
            conclusion = "unknown"
    return Evaluation(
        schema_version=f"{claim.namespace}.evaluation.v1",
        claim=claim.id,
        mapping=mapping.id,
        conditions=conditions,
        applicability=applicability,
        conclusion=conclusion,
        failures=failures,
        unresolved=missing + overflow + conflicts,
        conflicts=conflicts,
        overflow=overflow,
        trace=trace,
    )


def _same(expected: object, actual: object) -> bool:
    # Walk only the expected bounded shape. Preserve the Boolean/integer distinction.
    if isinstance(expected, dict):
        return (
            isinstance(actual, Object)
            and expected.keys() == actual.keys()
            and all(_same(v, actual[k]) for k, v in expected.items())
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(expected) == len(actual)
            and all(_same(a, b) for a, b in zip(expected, actual, strict=True))
        )
    return type(expected) is type(actual) and expected == actual


def replay(claim: Claim, mapping: Mapping, result: Evaluation | Data | str | bytes) -> bool:
    """Recompute the complete public projection. Any verdict can replay successfully."""
    try:
        if isinstance(result, (str, bytes)):
            result = _read(result)
        expected = evaluate(claim, mapping)
    except Refusal:
        return False
    return _same(expected.to_dict(), result.to_dict() if isinstance(result, Evaluation) else result)


__all__ = [
    "Claim",
    "Condition",
    "ConditionValue",
    "Evaluation",
    "Mapping",
    "Node",
    "Observation",
    "Refusal",
    "Trace",
    "evaluate",
    "replay",
]
