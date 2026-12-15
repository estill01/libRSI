"""Bind trusted in-memory examples to non-disclosing native case identities."""

from __future__ import annotations

import hmac
import inspect
import math
from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, field, replace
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
    frequency: int | None = field(default=None, repr=False, kw_only=True)

    def __post_init__(self) -> None:
        if self.group is not None:
            _name(self.group)
        if self.frequency is not None and (
            type(self.frequency) is not int or not 0 < self.frequency < 2**63
        ):
            raise ValueError("each frequency must be a positive signed 64-bit integer")

    @classmethod
    def call(
        cls,
        args: Sequence[Any],
        kwargs: Mapping[str, Any] | None = None,
        *,
        expected: Any = _MISSING,
        group: str | None = None,
        frequency: int | None = None,
    ) -> Case:
        if (
            isinstance(args, (str, bytes))
            or not isinstance(args, Sequence)
            or (kwargs is not None and not isinstance(kwargs, Mapping))
        ):
            raise TypeError("supply positional arguments and named arguments separately")
        return cls(
            _Call(tuple(args), dict(kwargs or {})), expected, group=group, frequency=frequency
        )

    @property
    def labeled(self) -> bool:
        return self.expected is not _MISSING

    def arguments(self) -> tuple[tuple[Any, ...], dict[str, Any]]:
        if isinstance(self.value, _Call):
            return self.value.args, dict(self.value.kwargs)
        return (self.value,), {}


def _record_key(key: Any) -> bool:
    return type(key) is str or (type(key) is int and key.bit_length() <= 1024)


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
            if not _record_key(key):
                raise ValueError("case mappings require string or bounded integer keys")
            _safe(key, limit, depth + 1)
            _safe(item, limit, depth + 1)
    else:
        raise TypeError("cases must use finite built-in literals or bytes")
    if limit[0] < 0:
        raise ValueError("case exceeds local size limit")


def _canonical(value: Any) -> Any:
    # Refuse to count reordered keys or list/tuple coercion as independent evidence.
    if isinstance(value, dict):
        # Keep text-only commitments byte-for-byte compatible. Order mixed
        # keys by type first so numeric identifiers never become text.
        ordered = sorted(value, key=lambda k: (type(k) is str, k))
        return ("map", tuple((k, _canonical(value[k])) for k in ordered))
    if isinstance(value, (tuple, list)):
        return ("items", tuple(_canonical(x) for x in value))
    if type(value) is float:
        return value.as_integer_ratio()
    if type(value) is int or type(value) is bool:
        return (int(value), 1)
    return value


def _references(value: Any) -> tuple[tuple[int, int], ...]:
    """Track container sharing that a value-only repr would lose on replay.

    A stable traversal position identifies the first visit. Memory addresses
    never enter the persisted identity. Only use after the depth/size check.
    """
    first: dict[int, int] = {}
    aliases = []
    position = 0

    def visit(x: Any) -> None:
        nonlocal position
        if type(x) not in (dict, tuple, list):
            return
        position += 1
        prior = first.get(id(x))
        if prior is not None:
            aliases.append((position, prior))
            return
        first[id(x)] = position
        for item in x.values() if type(x) is dict else x:
            visit(item)

    visit(value)
    return tuple(aliases)


def _encoded(role: str, value: Any) -> bytes:
    return repr((role, value)).encode("utf8", "surrogatepass")


def _commit(key: bytes, role: str, value: Any) -> str:
    return hmac.digest(key, _encoded(role, value), "sha256").hex()


@dataclass(frozen=True, slots=True)
class Roster:
    development: tuple[FrozenMap, ...] = field(repr=False)
    qualification: tuple[FrozenMap, ...] = field(repr=False)
    verification: tuple[FrozenMap, ...] = field(repr=False)
    cases: Mapping[str, Case] = field(repr=False)
    labeled: bool
    groups: int
    regressions: tuple[Case, ...] = field(repr=False)

    def frequencies(self) -> dict[str, tuple[int, ...]] | None:
        if all(c.frequency is None for c in self.cases.values()):
            return None
        return {
            stage: tuple(self.cases[r["case_id"]].frequency or 1 for r in getattr(self, stage))
            for stage in ("development", "qualification", "verification")
            if getattr(self, stage)
        }

    def copy(self, token: Mapping[str, Any]) -> Case:
        return deepcopy(self.cases[token["case_id"]])


def group_argument(
    group: str | None, signature: inspect.Signature, knobs: Sequence[str] | frozenset[str]
) -> None:
    if group is not None and (
        type(group) is not str
        or group not in signature.parameters
        or group in knobs
        or signature.parameters[group].kind
        in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
    ):
        raise ValueError("group by a declared input argument outside the tuning space")


def grouped(case: Case, group: str, signature: inspect.Signature, knobs: Mapping[str, Any]) -> Case:
    """Derive one label for all spellings of a request, including implicit defaults."""
    if type(case) is not Case:
        raise TypeError("supply a Case record")
    args, kwargs = case.arguments()
    if knobs and knobs.keys() & signature.bind_partial(*args, **kwargs).arguments.keys():
        raise ValueError("case cannot also select a tuning parameter")
    call = signature.bind(*args, **kwargs, **knobs)
    call.apply_defaults()
    label = family(group, call.arguments)
    if case.group is not None and case.group != label:
        raise ValueError("case group differs from the declared or captured argument")
    return replace(case, group=label)


def bind(
    cases: Sequence[Case],
    qualification: Sequence[Case] | None,
    *,
    signature: inspect.Signature,
    knobs: Mapping[str, Any],
    names: Sequence[str],
    regressions: tuple[Case, ...],
    key: bytes,
    verification: Sequence[Case] = (),
    group: str | None = None,
) -> Roster:
    """Validate aliases, freeze arguments and assign whole families to final review."""
    if (
        not isinstance(cases, Sequence)
        or qualification is not None
        and not isinstance(qualification, Sequence)
    ):
        raise TypeError("supply finite sequences of cases")
    count = (
        len(cases) + (len(qualification) if qualification is not None else 0) + len(verification)
    )
    if not 4 <= count <= 4096:
        raise ValueError("supply 4 to 4096 cases and at least four independent groups")
    inputs = (*cases, *(qualification or ()), *verification)
    if group is not None:
        group_argument(group, signature, names)
        inputs = tuple(grouped(case, group, signature, knobs) for case in inputs)
        regressions = tuple(grouped(case, group, signature, knobs) for case in regressions)
    rows, values, labeled = freeze_calls(
        inputs,
        signature=signature,
        knobs=knobs,
        names=names,
        regressions=regressions,
        key=key,
    )
    split = len(rows) - len(verification)
    extra = tuple(rows[split:])
    rows = rows[:split]
    groups = list(dict.fromkeys(r["group"] for r in rows))
    if set(groups).intersection(r["group"] for r in extra):
        raise ValueError("verification needs fresh disjoint groups")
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
    return Roster(
        dev,
        final,
        extra,
        values,
        labeled,
        len(groups) + len({r["group"] for r in extra}),
        regressions,
    )


def freeze_calls(
    cases: Sequence[Case],
    *,
    signature: inspect.Signature,
    knobs: Mapping[str, Any],
    names: Sequence[str],
    regressions: tuple[Case, ...],
    key: bytes,
) -> tuple[list[FrozenMap], dict[str, Case], bool]:
    """Use identical private identities for every phase including later panels."""
    count = len(cases)
    values: dict[str, Case] = {}
    rows = []
    seen = set()
    reserved = {r.group for r in regressions if r.group is not None}
    allowance = [64 * 1024 * 1024]
    for index, row in enumerate((*cases, *regressions)):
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
            if index >= count:
                raise ValueError("a project regression cannot be reused as fresh evidence")
            raise ValueError("repeated input cannot be independent")
        seen.add(identity)
        if index >= count:
            continue
        if row.group is not None and row.group in reserved:
            raise ValueError("a project regression group cannot be reused as fresh evidence")
        group = identity if row.group is None else _commit(key, "group", row.group)
        # Changes to syntax or expected value invalidate cached measurements.
        # The input fence itself remains independent of those values and group labels.
        payload = (args, kwargs, row.labeled, row.expected if row.labeled else None)
        aliases = _references(payload)
        role = "request:call" if type(row.value) is _Call else "request"
        stamp = _commit(key, role, (payload, aliases) if aliases else payload)
        values[identity] = deepcopy(row)
        rows.append(FrozenMap(dict(case_id=identity, payload=identity, group=group, stamp=stamp)))
    labeled = {case.labeled for case in values.values()}
    if len(labeled) != 1:
        raise ValueError("provide reference answers for all cases or none")
    return rows, values, labeled.pop()


def family(group: str | None, arguments: Mapping[str, Any]) -> str | None:
    if group is None:
        return None
    value = arguments[group]
    if type(value) is int and value.bit_length() <= 1024:
        return str(value)
    if type(value) is str and value and value.strip() == value:
        return value
    raise ValueError("the group argument must be an integer or normalized text")
