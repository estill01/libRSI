from __future__ import annotations

import hashlib
import json
import math
from collections.abc import ItemsView, Iterator, Mapping, Sequence
from types import MappingProxyType
from typing import Any, TypeAlias

FrozenScalar: TypeAlias = None | bool | int | float | str
# Recursive aliases involving FrozenMap cannot be evaluated before FrozenMap exists at
# runtime on every supported Python version. Runtime validation in freeze() enforces the
# exact recursive shape; the alias intentionally stays permissive for public annotations.
FrozenValue: TypeAlias = Any


class FrozenMap(Mapping[str, FrozenValue]):
    """Deeply immutable, deterministic mapping for canonical semantic data.

    Sorted items provide stable hashing/iteration while an immutable index keeps normal
    mapping lookup O(1). Every nested value is recursively frozen into the canonical
    JSON-shaped value model.
    """

    __slots__ = ("_items", "_data")

    def __init__(self, value: Mapping[str, Any] | None = None) -> None:
        source = value or {}
        if any(not isinstance(key, str) for key in source):
            raise TypeError("canonical mappings require string keys")
        self._items = tuple((key, freeze(source[key])) for key in sorted(source))
        self._data = MappingProxyType(dict(self._items))

    def __getitem__(self, key: str) -> FrozenValue:
        return self._data[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)

    def items(self) -> ItemsView[str, FrozenValue]:
        # Avoid looking up every key a second time during serialization.
        # Subclasses may implement a different mapping view.
        return self._data.items() if type(self) is FrozenMap else super().items()

    def __len__(self) -> int:
        return len(self._items)

    def __hash__(self) -> int:
        return hash(self._items)

    def __repr__(self) -> str:
        return f"FrozenMap({thaw(self)!r})"

    def to_dict(self) -> dict[str, Any]:
        return {key: thaw(value) for key, value in self._items}


def freeze(value: Any) -> FrozenValue:
    """Recursively convert supported JSON-shaped values into immutable values."""

    # Nearly all nested input comes from a JSON reader. Handle its exact
    # types without invoking ABC hooks on every scalar, list and dictionary.
    kind = type(value)
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("canonical values require finite floats")
        return value
    if kind is dict:
        return FrozenMap(value)
    if kind is list or kind is tuple:
        return tuple(map(freeze, value))
    if isinstance(value, FrozenMap):
        return value
    if isinstance(value, Mapping):
        return FrozenMap(value)
    if isinstance(value, (list, tuple)):
        return tuple(map(freeze, value))
    raise TypeError(f"unsupported canonical value type: {type(value).__name__}")


def thaw(value: FrozenValue) -> Any:
    """Convert an immutable canonical value into ordinary JSON-compatible data."""

    kind = type(value)
    if value is None or kind is str or kind is int or kind is bool or kind is float:
        return value
    if kind is FrozenMap or isinstance(value, FrozenMap):
        return value.to_dict()
    if isinstance(value, tuple):
        return [thaw(item) for item in value]
    return value


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate member in JSON object")
    return obj


def _finite_float(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise ValueError("JSON numbers must be finite")
    return number


def _read_json(text: str | bytes | bytearray) -> Any:
    """Reject ambiguous object members before a decoder can silently choose one."""
    return json.loads(
        text,
        object_pairs_hook=_unique_object,
        parse_constant=_finite_float,
        parse_float=_finite_float,
    )


def _dump_prepared(value: Any) -> str:
    """Write a checked JSON tree. All map keys must have been validated by its builder."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def canonical_json(value: Any) -> str:
    """Encode canonical JSON with a native fast path and a stack-safe fallback."""

    try:
        return _dump_prepared(_json_value(value, set(), {}))
    except RecursionError:
        return _canonical_json_iterative(value)


def _json_value(value: Any, active: set[int], memo: dict[int, tuple[Any, Any]]) -> Any:
    # JSON's native encoder silently coerces non-string dictionary keys. Check
    # the canonical value model first, including custom Mapping implementations.
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("canonical values require finite floats")
        return value
    kind = type(value)
    plain = kind is dict or kind is FrozenMap
    array = kind is list or kind is tuple
    if plain or array or isinstance(value, (Mapping, list, tuple)):
        identity = id(value)
        if identity in active:
            raise ValueError("canonical values cannot contain cycles")
        cached = memo.get(identity)
        if cached is not None:
            return cached[1]
        active.add(identity)
        try:
            if plain:
                prepared: Any = {}
                for key, item in value.items():
                    if not isinstance(key, str):
                        raise TypeError("canonical mappings require string keys")
                    prepared[key] = _json_value(item, active, memo)
            elif not array and isinstance(value, Mapping):
                keys = tuple(value)
                if any(not isinstance(key, str) for key in keys):
                    raise TypeError("canonical mappings require string keys")
                prepared = {key: _json_value(value[key], active, memo) for key in keys}
            else:
                prepared = [_json_value(item, active, memo) for item in value]
            memo[identity] = (value, prepared)
            return prepared
        finally:
            active.remove(identity)
    raise TypeError(f"unsupported canonical value type: {type(value).__name__}")


def _canonical_json_iterative(value: Any) -> str:
    """Preserve support for values deeper than the interpreter recursion limit."""

    output: list[str] = []
    active: set[int] = set()
    stack: list[tuple[str, Any]] = [("value", value)]
    while stack:
        operation, item = stack.pop()
        if operation == "token":
            output.append(item)
            continue
        if operation == "leave":
            container_id, token = item
            active.remove(container_id)
            output.append(token)
            continue
        if item is None:
            output.append("null")
        elif isinstance(item, bool):
            output.append("true" if item else "false")
        elif isinstance(item, int):
            output.append(json.dumps(item, allow_nan=False))
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise ValueError("canonical values require finite floats")
            output.append(json.dumps(item, allow_nan=False))
        elif isinstance(item, str):
            output.append(json.dumps(item, ensure_ascii=False))
        elif isinstance(item, Mapping):
            keys = tuple(item)
            if any(not isinstance(key, str) for key in keys):
                raise TypeError("canonical mappings require string keys")
            container_id = id(item)
            if container_id in active:
                raise ValueError("canonical values cannot contain cycles")
            active.add(container_id)
            output.append("{")
            stack.append(("leave", (container_id, "}")))
            ordered = tuple(sorted(keys))
            actions: list[tuple[str, Any]] = []
            for index, key in enumerate(ordered):
                if index > 0:
                    actions.append(("token", ","))
                actions.append(("token", json.dumps(key, ensure_ascii=False)))
                actions.append(("token", ":"))
                actions.append(("value", item[key]))
            stack.extend(reversed(actions))
        elif isinstance(item, (list, tuple)):
            container_id = id(item)
            if container_id in active:
                raise ValueError("canonical values cannot contain cycles")
            active.add(container_id)
            output.append("[")
            stack.append(("leave", (container_id, "]")))
            actions = []
            for index, value_item in enumerate(item):
                if index > 0:
                    actions.append(("token", ","))
                actions.append(("value", value_item))
            stack.extend(reversed(actions))
        else:
            raise TypeError(f"unsupported canonical value type: {type(item).__name__}")
    return "".join(output)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def normalize_ids(values: Sequence[str] | None) -> tuple[str, ...]:
    return tuple(sorted({str(value) for value in (values or ()) if str(value)}))
