"""Bounded, data-dependent proposals over trusted finite application settings."""

from __future__ import annotations

import inspect
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import islice
from types import MappingProxyType
from typing import Any, Literal

from ..identity import FrozenMap, digest
from ..search import Real, Space
from ._binding import Binding, Fn, _shape, signature
from ._cases import Roster

__all__ = ["Route"]

_LIMIT = (1 << 53) - 1
_LENGTHS = (bytes, str, tuple, list, dict)


@dataclass(frozen=True, slots=True)
class Route:
    """Try a setting only inside a range of observed sizes or integer values.

    Supply the name of one ordinary input. With no cutoffs, use up to eight
    supported development values. The default upper endpoint is the largest
    development value. Qualification and impact data never generate cutoffs.
    """

    argument: str
    cutoffs: tuple[int, ...] = ()
    maximum: int | None = None
    kind: Literal["length", "integer"] = "length"

    def __post_init__(self) -> None:
        if type(self.argument) is not str or not self.argument.isidentifier():
            raise ValueError("name one ordinary input argument")
        if self.kind not in ("integer", "length"):
            raise ValueError("route by length or integer")
        if type(self.cutoffs) not in (list, tuple) or len(self.cutoffs) > 32:
            raise ValueError("supply at most 32 distinct cutoffs")
        cuts = tuple(self.cutoffs)
        low = 0 if self.kind == "length" else -_LIMIT
        for v in (*cuts, *((self.maximum,) if self.maximum is not None else ())):
            if type(v) is not int or not low <= v <= _LIMIT:
                raise ValueError("use bounded integer endpoints")
        if len(set(cuts)) != len(cuts) or (
            self.maximum is not None and max(cuts, default=low) > self.maximum
        ):
            raise ValueError("cutoffs must be distinct and within the maximum")
        object.__setattr__(self, "cutoffs", tuple(sorted(cuts)))


def _size(value: Any) -> int:
    # Callers have already established the exact builtin type.
    return int(value) if type(value) is int else len(value)


@dataclass(frozen=True, slots=True)
class Projection:
    argument: str
    index: int | None
    expected: type
    maximum: int
    cutoffs: tuple[int, ...]
    initial: FrozenMap
    default: Any = field(repr=False)

    def value(self, args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> int | None:
        """Never request the length of a custom object, iterator or other type."""
        if self.index is not None and self.index < len(args):
            if self.argument in kwargs:
                return None
            x = args[self.index]
        else:
            x = kwargs.get(self.argument, self.default)
        return _size(x) if type(x) is self.expected else None

    def accepts(self, args: tuple[Any, ...], kwargs: Mapping[str, Any], start: int) -> bool:
        n = self.value(args, kwargs)
        return n is not None and start <= n <= self.maximum

    def record(self) -> FrozenMap:
        return FrozenMap(
            dict(
                schema="librsi.tuning.route/v1",
                argument=self.argument,
                kind="integer" if self.expected is int else "length",
                input_type=self.expected.__name__,
                cutoffs=self.cutoffs,
                maximum=self.maximum,
                fallback=self.initial,
            )
        )

    def choice(
        self, config: FrozenMap, args: tuple[Any, ...], kwargs: Mapping[str, Any]
    ) -> FrozenMap:
        rule = config["route"]
        if rule["minimum"] is not None and self.accepts(args, kwargs, rule["minimum"]):
            return FrozenMap(rule["setting"])
        return self.initial


def _form(
    args: tuple[Any, ...], kwargs: Mapping[str, Any], ordered: bool
) -> tuple[int, tuple[str, ...]]:
    return len(args), tuple(kwargs if ordered else sorted(kwargs))


@dataclass(frozen=True, slots=True)
class Resolution:
    """Prebind both sides of an advisory choice, including optional arguments."""

    call: inspect.Signature
    controls: tuple[str, ...]
    substitutes: Mapping[str, inspect.Signature]
    matching: frozenset[str]
    ordered: bool
    observed: Mapping[tuple[int, tuple[str, ...]], int]
    initial: FrozenMap
    projection: Projection | None

    @classmethod
    def prepare(cls, binding: Binding, projection: Projection | None, roster: Roster) -> Resolution:
        call = signature(binding.function)
        substitutes = {key: signature(fn) for key, fn in binding.options.items()}
        ordered = any(
            p.kind == p.VAR_KEYWORD for sig in substitutes.values() for p in sig.parameters.values()
        )
        matching = set()
        observed: dict[tuple[int, tuple[str, ...]], int] = {}
        if substitutes:
            shape = _shape(call)
            matching = {key for key, sig in substitutes.items() if _shape(sig) == shape}
            if len(matching) < len(substitutes):
                # Do not infer the meaning of previously unseen call forms.
                # A successful bind can still swap positional values or
                # silently apply a different default.
                for token in roster.development:
                    args, kwargs = roster.cases[token["case_id"]].arguments()
                    key = _form(args, kwargs, ordered)
                    if projection is None:
                        observed[key] = 0
                    else:
                        value = projection.value(args, kwargs)
                        if value is not None and value <= projection.maximum:
                            observed[key] = max(value, observed.get(key, value))
                # All measured settings must have the same behavior at
                # verification and lookup. No held-out form can extend
                # the permitted development menu, even for a single cut.
                for later in (*roster.qualification, *roster.verification):
                    args, kwargs = roster.cases[later["case_id"]].arguments()
                    upper = observed.get(_form(args, kwargs, ordered))
                    if projection is None:
                        unsupported = upper is None
                    else:
                        unsupported = any(
                            (upper is None or upper < cut) and projection.accepts(args, kwargs, cut)
                            for cut in projection.cutoffs
                        )
                    if unsupported:
                        raise ValueError(
                            "substitute needs a matching signature or observed development call form"
                        )
        return cls(
            call,
            () if binding.options else tuple(binding.domain),
            MappingProxyType(substitutes),
            frozenset(matching),
            ordered,
            MappingProxyType(observed),
            binding.initial,
            projection,
        )

    def choice(
        self, config: FrozenMap, args: tuple[Any, ...], kwargs: Mapping[str, Any]
    ) -> FrozenMap:
        minimum = 0
        if self.projection is not None:
            minimum = config["route"]["minimum"]
            config = self.projection.choice(config, args, kwargs)
        try:
            if self.substitutes:
                # The observed call shapes can be only a subset of the
                # legitimate calls accepted by the incumbent.
                self.call.bind(*args, **kwargs)
                name = config["method"]
                self.substitutes[name].bind(*args, **kwargs)
                if name not in self.matching:
                    upper = self.observed.get(_form(args, kwargs, self.ordered))
                    if upper is None or minimum is None or upper < minimum:
                        return self.initial
            else:
                supplied = self.call.bind_partial(*args, **kwargs)
                if any(key in supplied.arguments for key in self.controls):
                    return self.initial
                self.call.bind(*args, **kwargs, **config)
        except TypeError:
            return self.initial
        return config


@dataclass(frozen=True, slots=True)
class _Routed(Binding):
    raw: Binding
    projection: Projection

    def select(self, config: Mapping[str, Any]) -> tuple[Fn, dict[str, Any]]:
        rule = self.domain.validate(config)["route"]
        fallback, original = self.raw.select(self.raw.initial)
        start = rule["minimum"]
        if start is None:
            return fallback, original
        fn, active = self.raw.select(rule["setting"])
        accepts = self.projection.accepts

        def dispatch(*args: Any, **kwargs: Any) -> Any:
            if accepts(args, kwargs, start):
                return fn(*args, **kwargs, **active)
            return fallback(*args, **kwargs, **original)

        return dispatch, {}


def _settings(binding: Binding) -> list[FrozenMap]:
    if any(isinstance(d, Real) for d in binding.domain.values()):
        raise ValueError("routing requires finite settings")
    points = list(islice(binding.domain.grid(), 33))
    if len(points) > 32:
        raise ValueError("routing supports at most 32 settings, including the incumbent")
    options = []
    for point in points:
        config = binding.domain.validate(point)
        if any(type(x) not in (bool, int, float, str, type(None)) for x in config.values()):
            raise ValueError("route only scalar settings or named alternatives")
        if digest(config) != digest(binding.initial):
            options.append(config)
    if not options:
        raise ValueError("routing needs a distinct challenger")
    return options


def _extract(
    roster: Roster,
    tokens: Sequence[FrozenMap],
    index: int | None,
    name: str,
    expected: type,
    default: Any,
) -> list[tuple[int, str]]:
    values = []
    for token in tokens:
        args, kwargs = roster.cases[token["case_id"]].arguments()
        value = (
            args[index] if index is not None and index < len(args) else kwargs.get(name, default)
        )
        if type(value) is not expected:
            raise ValueError(
                "supply the routing argument with one consistent type, including defaults"
            )
        number = _size(value)
        if abs(number) > _LIMIT:
            raise ValueError("route values must fit the safe integer range")
        values.append((number, token["group"]))
    return values


def _supported(rows: list[tuple[int, str]], maximum: int) -> tuple[int, int]:
    """First and last integer cuts giving each branch two groups, in O(n log n)."""
    always = {key for n, key in rows if n > maximum}
    lower: dict[str, int] = {}
    upper: dict[str, int] = {}
    for n, key in rows:
        if n <= maximum:
            if key not in always:
                lower[key] = min(n, lower.get(key, n))
            upper[key] = max(n, upper.get(key, n))
    if len(upper) < 2:
        raise ValueError("each side of a route needs two independent groups in every phase")
    lo = -_LIMIT if len(always) >= 2 else sorted(lower.values())[1 - len(always)] + 1
    return lo, sorted(upper.values())[-2]


def _discover(rows: list[tuple[int, str]], maximum: int) -> tuple[int, ...]:
    lo, hi = _supported(rows, maximum)
    values = sorted({n for n, _ in rows if lo <= n <= hi})
    if len(values) <= 8:
        return tuple(values)
    return tuple(values[(len(values) - 1) * i // 7] for i in range(8))


def bind_route(spec: Route, binding: Binding, roster: Roster) -> _Routed:
    if not isinstance(spec, Route):
        raise TypeError("supply a Route specification")
    call = signature(binding.function)
    params = call.parameters
    name = spec.argument
    if name not in params or (not binding.options and name in binding.domain):
        raise ValueError("route on a named input other than the tuning parameters")
    param = params[name]
    if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
        raise ValueError("route on an ordinary argument")
    index = None if param.kind == inspect.Parameter.KEYWORD_ONLY else list(params).index(name)
    sample = roster.cases[roster.development[0]["case_id"]]
    args, kwargs = sample.arguments()
    example = (
        args[index] if index is not None and index < len(args) else kwargs.get(name, param.default)
    )
    expected = type(example)
    if (spec.kind == "integer" and expected is not int) or (
        spec.kind == "length" and expected not in _LENGTHS
    ):
        raise ValueError("route on an integer or a built-in collection of the declared kind")
    dev = _extract(roster, roster.development, index, name, expected, param.default)
    seen = {n for n, _ in dev}
    maximum = spec.maximum if spec.maximum is not None else max(seen)
    cuts = spec.cutoffs or _discover(dev, maximum)
    if not cuts or maximum not in seen or not seen.issuperset(cuts):
        raise ValueError(
            "route endpoints require observed development values and support on both sides"
        )
    for rows in (
        dev,
        _extract(roster, roster.qualification, index, name, expected, param.default),
        _extract(roster, roster.verification, index, name, expected, param.default),
    ):
        if rows:
            lo, hi = _supported(rows, maximum)
            if min(cuts) < lo or max(cuts) > hi:
                raise ValueError("each side of a route needs two independent groups in every phase")
    projection = Projection(name, index, expected, maximum, cuts, binding.initial, param.default)
    choices = _settings(binding)
    if len(choices) * len(cuts) > 128:
        raise ValueError("supply at most 128 combinations of setting and cutoff")
    initial = FrozenMap(dict(route=dict(setting=binding.initial, minimum=None)))
    # Interleave all settings at a given cutoff before moving to the next one.
    domain = Space(
        {"route": [initial["route"], *(dict(setting=o, minimum=n) for n in cuts for o in choices)]}
    )
    root = digest([binding.implementation_root, projection.record(), domain.to_dict()])
    return _Routed(
        binding.function,
        binding.options,
        domain,
        initial,
        binding.revision,
        root,
        binding.live,
        binding,
        projection,
    )
