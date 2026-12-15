"""Safe finite knob discovery on explicitly registered, trusted local functions."""

from __future__ import annotations
import __future__

import ast
import hashlib
import inspect
import marshal
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, get_args, get_origin

from ..experimental.evidence import _name
from ..identity import FrozenMap, digest
from ..search import Space
from ._cases import Case, _canonical, _commit, _safe

type Fn = Callable[..., Any]


def signature(fn: Fn) -> inspect.Signature:
    if not callable(fn) or any(
        check(f)
        for f in (fn, type(fn).__call__)
        for check in (
            inspect.isgeneratorfunction,
            inspect.isasyncgenfunction,
            inspect.iscoroutinefunction,
        )
    ):
        raise TypeError("register a synchronous callable returning an ordinary result")
    # Never evaluate string annotations to discover options.
    if sys.version_info >= (3, 14):
        from annotationlib import Format

        # STRING asks the compiler's annotation function first, hiding
        # edits to the published dictionary. Under the annotations future
        # the compiler already returns inert strings. Read those directly.
        if (
            inspect.isfunction(fn)
            and fn.__code__.co_flags & __future__.annotations.compiler_flag
            and not hasattr(fn, "__wrapped__")
        ):
            return inspect.signature(fn, eval_str=False)
        return inspect.signature(fn, annotation_format=Format.STRING)
    return inspect.signature(fn, eval_str=False)


def _literal(annotation: Any) -> tuple[Any, ...]:
    if isinstance(annotation, str) and len(annotation) < 4096:
        try:
            node = ast.parse(annotation, mode="eval").body
            if not isinstance(node, ast.Subscript) or ast.unparse(node.value) not in (
                "Literal",
                "typing.Literal",
            ):
                return ()
            values = ast.literal_eval(node.slice)
        except (ValueError, SyntaxError, RecursionError, TypeError):
            return ()
        options = values if isinstance(values, tuple) else (values,)
    elif get_origin(annotation) is Literal:
        options = get_args(annotation)
    else:
        return ()
    if not 2 <= len(options) <= 256 or any(type(v) not in (int, str, type(None)) for v in options):
        return ()
    return tuple(options)


def _choices(annotation: Any, default: Any) -> tuple[Any, ...]:
    options = _literal(annotation)
    if any(type(default) is type(v) and default == v for v in options):
        return options
    return ()


def parameters(fn: Fn) -> FrozenMap:
    """Identify finite keyword-only Literal choices. Other knobs require explicit space."""
    options = {}
    for name, p in signature(fn).parameters.items():
        if p.kind != p.KEYWORD_ONLY or p.default is p.empty:
            continue
        if values := _choices(p.annotation, p.default):
            options[name] = values
    return FrozenMap(options)


def _fingerprint(fn: Fn) -> str:
    code = getattr(fn, "__code__", None)
    defaults = getattr(fn, "__defaults__", None)
    keywords = getattr(fn, "__kwdefaults__", None)
    _safe((defaults, keywords), [1 << 20])
    return hashlib.sha256(marshal.dumps((code, defaults, keywords), 2)).hexdigest()


@dataclass(frozen=True, slots=True)
class Binding:
    function: Fn
    options: Mapping[str, Fn]
    domain: Space
    initial: FrozenMap
    revision: str
    implementation_root: str
    live: Callable[[], None]

    def select(self, config: Mapping[str, Any]) -> tuple[Fn, dict[str, Any]]:
        values = self.domain.validate(config).to_dict()
        if self.options:
            return self.options[values["method"]], {}
        return self.function, values


def bind_function(
    fn: Fn,
    *,
    alternatives: Mapping[str, Fn] | None,
    space: Space | Mapping[str, Any] | None,
    initial: Mapping[str, Any] | None,
    version: str | None,
    scorer: Fn | None,
) -> Binding:
    sig = signature(fn)
    options = {}
    if alternatives is not None:
        if (
            not alternatives
            or "current" in alternatives
            or space is not None
            or initial is not None
        ):
            raise ValueError("choose distinct function alternatives or one parameter space")
        options = {"current": fn, **{_name(k): v for k, v in alternatives.items()}}
        if len(set(map(id, options.values()))) != len(options):
            raise ValueError("a repeated function cannot be a separate alternative")
        domain = Space({"method": tuple(options)})
        base = domain.validate({"method": "current"})
    else:
        if space is None:
            space = parameters(fn)
        if not space:
            raise ValueError("no finite Literal options found, supply space or alternatives")
        domain = space if isinstance(space, Space) else Space(space)
        controls: dict[str, Any] = {}
        for key in domain:
            p = sig.parameters.get(key)
            if p is None or p.kind not in (p.KEYWORD_ONLY, p.POSITIONAL_OR_KEYWORD):
                raise ValueError("tuning parameters must be named callable arguments")
            if domain[key].when and p.default is p.empty:
                raise ValueError("a conditional parameter requires a callable default")
            if p.default is not p.empty and domain[key].active(controls):
                controls[key] = p.default
        incumbent = controls if initial is None else dict(initial)
        base = domain.validate(incumbent)
        # The engine stores JSON-compatible controls. Never silently substitute
        # a list for a tuple or a floating point value for a typed integer.
        normalized = base.to_dict()
        for key, current in incumbent.items():
            _safe(current, [1 << 20])
            if marshal.dumps(current, 2) != marshal.dumps(normalized[key], 2):
                raise ValueError("the incumbent setting would change during normalization")
    callbacks = list(options.values()) if options else [fn]
    if scorer is not None:
        signature(scorer).bind(None, None)
        callbacks.append(scorer)
    stamps = [_fingerprint(f) for f in callbacks]
    if version is None and any(not inspect.isfunction(f) for f in callbacks):
        raise ValueError("register a version covering all opaque callable implementations")
    revision = _name(version) if version is not None else digest(stamps)

    def check() -> None:
        if stamps != [_fingerprint(f) for f in callbacks]:
            raise ValueError("callable code or defaults changed after planning")

    return Binding(fn, options, domain, base, revision, digest(stamps), check)


def _shape(sig: inspect.Signature) -> tuple[tuple[str, int, bytes | None], ...]:
    """Names, argument modes and exact defaults determine exposure identity."""
    result = []
    for key, p in sig.parameters.items():
        stamp = None
        if p.default is not p.empty:
            _safe(p.default, [1 << 20])
            stamp = marshal.dumps(p.default, 2)
        result.append((key, int(p.kind), stamp))
    return tuple(result)


def validate_calls(
    binding: Binding, cases: Sequence[Case], *, key: bytes, persistent: bool
) -> None:
    """An input can alias only for a substitute with different argument binding."""
    reference = _shape(signature(binding.function)) if persistent and binding.options else ()
    for name, alt in binding.options.items():
        if name == "current":
            continue  # Already checked by the case binder.
        sig = signature(alt)
        if persistent and _shape(sig) != reference:
            raise ValueError(
                "persistent alternatives must have matching argument names, modes and defaults"
            )
        distinct_calls(sig, cases, key)


def distinct_calls(sig: inspect.Signature, cases: Sequence[Case], key: bytes) -> None:
    """Each substitute must also see the cases as distinct after binding defaults."""
    seen = set()
    for case in cases:
        args, kwargs = case.arguments()
        call = sig.bind(*args, **kwargs)
        call.apply_defaults()
        _safe(call.arguments, [64 * 1024 * 1024])
        identity = _commit(key, "input", _canonical(call.arguments))
        if identity in seen:
            raise ValueError("repeated input under an alternative signature")
        seen.add(identity)
