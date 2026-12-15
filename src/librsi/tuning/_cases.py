"""Bind trusted in-memory examples to non-disclosing native case identities."""

from __future__ import annotations

import hmac
import inspect
import math
from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from ..experimental.evidence import _name
from ..identity import FrozenMap


class _Omitted:
    def __deepcopy__(self, memo: Any) -> _Omitted:
        return self


_MISSING = _Omitted()


@dataclass(frozen=True, slots=True)
class _Call:
    args: tuple[Any, ...]
    kwargs: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class Case:
    """One local input, optional independent answer and independent sampling group.

    Pass one argument as value. For several arguments use Case.call. A group
    identifies all observations that must stay on one side of a split.
    """

    value: Any = field(repr=False)
    expected: Any = field(default=_MISSING, repr=False)
    group: str | None = field(default=None, repr=False, kw_only=True)

    def __post_init__(self) -> None:
        if self.group is not None:
            _name(self.group)

    @classmethod
    def call(
        cls,
        args: Sequence[Any],
        kwargs: Mapping[str, Any] | None = None,
        *,
        expected: Any = _MISSING,
        group: str | None = None,
    ) -> Case:
        if (
            isinstance(args, (str, bytes))
            or not isinstance(args, Sequence)
            or (kwargs is not None and not isinstance(kwargs, Mapping))
        ):
            raise TypeError("supply positional arguments and named arguments separately")
        return cls(_Call(tuple(args), dict(kwargs or {})), expected, group=group)

    @property
    def labeled(self) -> bool:
        return self.expected is not _MISSING

    def arguments(self) -> tuple[tuple[Any, ...], dict[str, Any]]:
        if isinstance(self.value, _Call):
            return self.value.args, dict(self.value.kwargs)
        return (self.value,), {}


def _safe(value: Any, limit: list[int], depth: int = 0) -> None:
    # Avoid executing arbitrary serialization or copy hooks. Bounded built-in
    # literals can be copied independently for every candidate and scorer.
    if depth > 32 or limit[0] <= 0:
        raise ValueError("case exceeds local depth or size limits")
    limit[0] -= 1
    kind = type(value)
    if value is None or kind is bool:
        return
    if kind in (str, bytes):
        limit[0] -= len(value)
    elif kind is int and value.bit_length() <= 1024 or kind is float and math.isfinite(value):
        return
    elif kind in (list, tuple):
        for item in value:
            _safe(item, limit, depth + 1)
    elif kind is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("case mappings require string keys")
            _safe(key, limit, depth + 1)
            _safe(item, limit, depth + 1)
    else:
        raise TypeError("cases must use finite built-in literals or bytes")
    if limit[0] < 0:
        raise ValueError("case exceeds local size limit")


def _canonical(value: Any) -> Any:
    # Refuse to count reordered keys or list/tuple coercion as independent evidence.
    if isinstance(value, dict):
        return ("map", tuple((k, _canonical(value[k])) for k in sorted(value)))
    if isinstance(value, (tuple, list)):
        return ("items", tuple(_canonical(x) for x in value))
    if type(value) is float:
        return value.as_integer_ratio()
    if type(value) is int or type(value) is bool:
        return (int(value), 1)
    return value


def _commit(key: bytes, role: str, value: Any) -> str:
    return hmac.digest(key, repr((role, value)).encode("utf8", "surrogatepass"), "sha256").hex()


@dataclass(frozen=True, slots=True)
class Roster:
    development: tuple[FrozenMap, ...] = field(repr=False)
    qualification: tuple[FrozenMap, ...] = field(repr=False)
    cases: Mapping[str, Case] = field(repr=False)
    labeled: bool
    groups: int

    def copy(self, token: Mapping[str, Any]) -> Case:
        return deepcopy(self.cases[token["case_id"]])


def bind(
    cases: Sequence[Case],
    qualification: Sequence[Case] | None,
    *,
    signature: inspect.Signature,
    knobs: Mapping[str, Any],
    names: Sequence[str],
    key: bytes,
) -> Roster:
    """Validate aliases, freeze arguments and assign whole families to final review."""
    if (
        not isinstance(cases, Sequence)
        or qualification is not None
        and not isinstance(qualification, Sequence)
    ):
        raise TypeError("supply finite sequences of cases")
    count = len(cases) + (len(qualification) if qualification is not None else 0)
    if not 4 <= count <= 4096:
        raise ValueError("supply 4 to 4096 cases and at least four independent groups")
    values: dict[str, Case] = {}
    rows = []
    seen = set()
    allowance = [64 * 1024 * 1024]
    for row in (*cases, *(qualification or ())):
        if type(row) is not Case:
            raise TypeError("use Case(value, expected) or Case.call")
        args, kwargs = row.arguments()
        _safe((args, kwargs), allowance)
        if row.labeled:
            _safe(row.expected, allowance)
        supplied = signature.bind_partial(*args, **kwargs)
        if set(names).intersection(supplied.arguments):
            raise ValueError("case cannot also select a tuning parameter")
        supplied = signature.bind(*args, **kwargs, **knobs)
        supplied.apply_defaults()
        data = {k: v for k, v in supplied.arguments.items() if k not in names}
        _safe(data, [64 * 1024 * 1024])
        identity = _commit(key, "input", _canonical(data))
        if identity in seen:
            raise ValueError("repeated input cannot be independent")
        seen.add(identity)
        group = identity if row.group is None else _commit(key, "group", row.group)
        # Changes to syntax or expected value invalidate cached measurements.
        # The input fence itself remains independent of those values and group labels.
        stamp = _commit(
            key, "request", (args, kwargs, row.labeled, row.expected if row.labeled else None)
        )
        values[identity] = deepcopy(row)
        rows.append(FrozenMap(dict(case_id=identity, payload=identity, group=group, stamp=stamp)))
    labeled = {case.labeled for case in values.values()}
    if len(labeled) != 1:
        raise ValueError("provide reference answers for all cases or none")
    groups = list(dict.fromkeys(r["group"] for r in rows))
    if len(groups) < 4:
        raise ValueError("need at least four independent groups")
    if qualification is None:
        # Order is host-specified, including for chronological out-of-time checks.
        held = set(groups[-max(2, len(groups) // 3) :])
        dev = tuple(r for r in rows if r["group"] not in held)
        final = tuple(r for r in rows if r["group"] in held)
    else:
        dev = tuple(rows[: len(cases)])
        final = tuple(rows[len(cases) :])
    first = {r["group"] for r in dev}
    last = {r["group"] for r in final}
    if first & last or min(len(first), len(last)) < 2:
        raise ValueError("each split needs two disjoint independent groups")
    return Roster(dev, final, values, labeled.pop(), len(groups))
