"""A bounded, transport-independent request for advice and its associated invoice."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields
from typing import Any, ClassVar, Protocol, Self

from ..identity import FrozenMap, _read_json, canonical_json, digest
from ..reasoning import REASONING_KINDS, validate_reasoning_content
from ..resources.ledger import _amounts

STAGES = REASONING_KINDS | {
    "understanding",
    "opportunity",
    "retrieval",
    "adaptation",
    "representation",
    "verification",
    "causal-investigation",
    "strategy-selection",
    "recursive-improvement",
    "research",
    "replication",
    "contribution",
}
MAX_BYTES = 262144
_METERS = {"cost_usd", "tokens", "model_calls", "compute_units", "evaluations"}


def _pin(value: str) -> str:
    if type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("expected an owner-pinned SHA-256 identity")
    return value


def _name(value: str) -> str:
    if type(value) is not str or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,127}", value):
        raise ValueError("use a short public identifier")
    return value


def _names(value: tuple[str, ...]) -> tuple[str, ...]:
    if type(value) not in (list, tuple) or len(value) > 64:
        raise ValueError("expected a bounded sequence of identifiers")
    result = tuple(_name(name) for name in value)
    if len(set(result)) != len(result):
        raise ValueError("duplicate identifier")
    return result


def _expiry(value: int) -> None:
    if type(value) is not int or not 0 < value <= 2**53 - 1:
        raise ValueError("supply an exclusive UTC expiry in integer seconds")


def _meters(value: Mapping[str, Any]) -> FrozenMap:
    # Do not silently accept an absent bill as free. The host decides any
    # additional required units by specifying them in the ceiling.
    if not isinstance(value, Mapping) or "cost_usd" not in value or not value.keys() <= _METERS:
        raise ValueError("explicit cost and recognized resource meters required")
    try:
        _amounts(**value)
    except (OverflowError, TypeError) as error:
        raise ValueError("invalid usage") from error
    return FrozenMap(value)


def _payload(value: Mapping[str, Any]) -> FrozenMap:
    if not isinstance(value, Mapping):
        raise ValueError("expected an object")
    _names(tuple(value))
    # Bound recursion before freezing, including the directly constructed
    # form. The byte boundary separately limits size and parsing work.
    work: list[tuple[Any, int]] = [(value, 0)]
    remaining = 32768
    while work:
        item, depth = work.pop()
        if depth > 48 or remaining < 0:
            raise ValueError("payload exceeds structure limits")
        if isinstance(item, (Mapping, list, tuple)):
            remaining -= len(item)
            if remaining < 0:
                raise ValueError("payload exceeds structure limits")
            children = item.values() if isinstance(item, Mapping) else item
            work.extend((child, depth + 1) for child in children)
    try:
        return FrozenMap(value)
    except (RecursionError, TypeError) as error:
        raise ValueError("invalid nested payload") from error


@dataclass(frozen=True, slots=True)
class _Message:
    schema: ClassVar[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            **FrozenMap({f.name: getattr(self, f.name) for f in fields(self)}).to_dict(),
        }

    def encode(self) -> bytes:
        raw = canonical_json(self.to_dict()).encode()
        if len(raw) > MAX_BYTES:
            raise ValueError("intelligence message exceeds size limit")
        return raw

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    @classmethod
    def from_json(cls, raw: bytes) -> Self:
        if type(raw) is not bytes or len(raw) > MAX_BYTES:
            raise ValueError("supply bounded UTF-8 bytes")
        try:
            data = _read_json(raw.decode("utf-8"))
            if (
                type(data) is not dict
                or data.pop("schema", None) != cls.schema
                or data.keys() != {f.name for f in fields(cls)}
            ):
                raise ValueError("unexpected message shape or version")
            result = cls(**data)
            # Reject unpaired surrogates and documents larger after normalization.
            result.encode()
            return result
        except (TypeError, RecursionError, OverflowError, UnicodeError) as error:
            raise ValueError("invalid intelligence message") from error


@dataclass(frozen=True, slots=True, kw_only=True)
class Question(_Message):
    """A purpose-specific projection. No ledger, host data store or control token."""

    schema: ClassVar[str] = "librsi.intelligence.question/v1"
    operation: str
    stage: str
    contract: str
    sources: tuple[str, ...]
    terms: str
    fields: Mapping[str, Any]
    maximum: Mapping[str, int | float]
    expires_at: int

    def __post_init__(self) -> None:
        _pin(self.operation)
        _pin(self.terms)
        _name(self.contract)
        _expiry(self.expires_at)
        if _name(self.stage) not in STAGES or not self.sources:
            raise ValueError("unsupported stage or missing source")
        object.__setattr__(self, "sources", _names(self.sources))
        object.__setattr__(self, "maximum", _meters(self.maximum))
        object.__setattr__(self, "fields", _payload(self.fields))


@dataclass(frozen=True, slots=True, kw_only=True)
class Reply(_Message):
    """A source's report. Admission, verification and settlement remain with the caller."""

    schema: ClassVar[str] = "librsi.intelligence.reply/v1"
    request_root: str
    status: str
    actual: Mapping[str, int | float]
    content: Mapping[str, Any]
    expires_at: int

    def __post_init__(self) -> None:
        _pin(self.request_root)
        _expiry(self.expires_at)
        if self.status not in ("answered", "abstained", "denied", "unavailable"):
            raise ValueError("unknown reply status")
        object.__setattr__(self, "actual", _meters(self.actual))
        object.__setattr__(self, "content", _payload(self.content))
        if (self.status == "answered") != bool(self.content):
            raise ValueError("only an answer can include content")

    def bind(self, request: Question) -> None:
        """Bind a bill before validating a proposal so rejected work remains payable."""
        if request.root != self.request_root:
            raise ValueError("reply belongs to another question")
        if self.actual.keys() != request.maximum.keys():
            raise ValueError("incomplete or unexpected invoice meters")

    def validate(
        self, request: Question, *, check: Callable[[Mapping[str, Any]], bool] | None = None
    ) -> None:
        self.bind(request)
        if self.expires_at > request.expires_at:
            raise ValueError("a reply cannot extend the request lifetime")
        if self.status != "answered":
            return
        if request.stage in REASONING_KINDS:
            validate_reasoning_content(request.stage, self.content)
        elif check is None:
            raise ValueError("a local validator is required for this content contract")
        if check is not None and check(self.content) is not True:
            raise ValueError("answer failed local validation")


class Transport(Protocol):
    """Trusted host binding to one source. The source receives only these bytes."""

    def __call__(self, request: bytes, /) -> bytes: ...


def adapter(handle: Callable[[Question], Reply]) -> Transport:
    """Expose a host function through the same byte boundary as an independent process."""

    def send(data: bytes) -> bytes:
        request = Question.from_json(data)
        response = handle(request)
        if type(response) is not Reply:
            raise TypeError("handler must return a Reply")
        response.bind(request)
        return response.encode()

    return send
