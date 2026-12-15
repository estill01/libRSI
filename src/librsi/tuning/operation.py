"""Explicit data-only adapters for a host-owned operation in any language."""

from __future__ import annotations

import hashlib
import inspect
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from ..autonomous import RSI, Budget, ImpactPolicy, Objective
from ..identity import FrozenMap, canonical_json, digest
from ..search import Choice, Integer, Real, Space, Strategy
from ._binding import _fingerprint, signature
from ._cases import Case
from .activity import _label
from .study import Measure, Trial, prepare
from .workspace import Workspace, _invalid_number, _pairs

_REQUEST = "librsi.operation/v1"
_RESPONSE = "librsi.operation.result/v1"
_LIMIT = 1024 * 1024
_SAFE = 2**53 - 1


def _validate(value: Any, remaining: int, depth: int = 0) -> int:
    """Check exact JSON types and bound traversal before encoding a Python value."""
    if depth > 32 or remaining < 1:
        raise ValueError("operation data exceeds the depth or size limit")
    remaining -= 1
    kind = type(value)
    if value is None or kind is bool:
        return remaining
    if kind is str:
        if len(value) > remaining:
            raise ValueError("operation string exceeds the size limit")
        value.encode("utf-8")
        return remaining - len(value)
    if kind is int or kind is float:
        if not -_SAFE <= value <= _SAFE or kind is float and not math.isfinite(value):
            raise ValueError("use finite operation numbers in the safe integer range")
        return remaining
    if kind is list:
        for item in value:
            remaining = _validate(item, remaining, depth + 1)
    elif kind is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise TypeError("operation objects require string keys")
            remaining = _validate(key, remaining, depth + 1)
            remaining = _validate(item, remaining, depth + 1)
    else:
        raise TypeError("supply one JSON value as the operation input")
    return remaining


def _encode(value: Any, limit: int = _LIMIT, *, depth: int = 0) -> bytes:
    _validate(value, limit, depth)
    data = canonical_json(value).encode("utf-8")
    if len(data) > limit:
        raise ValueError("operation data exceeds the UTF-8 byte limit")
    return data


def _output(raw: object, request: bytes) -> Any:
    if type(raw) is not bytes or len(raw) > _LIMIT:
        raise ValueError("return at most 1 MiB of UTF-8 JSON bytes")
    try:
        reply = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_invalid_number
        )
        _validate(reply, _LIMIT)
    except (ValueError, RecursionError):
        raise ValueError("invalid operation response JSON") from None
    if (
        type(reply) is not dict
        or set(reply) != {"schema", "request_sha256", "output"}
        or reply["schema"] != _RESPONSE
        or reply["request_sha256"] != hashlib.sha256(request).hexdigest()
    ):
        raise ValueError("operation response does not match the request")
    return reply["output"]


def _space(space: Space | Mapping[str, Any]) -> Space:
    if not isinstance(space, Mapping) or not 1 <= len(space) <= 32:
        raise ValueError("supply 1 to 32 operation parameters")
    for dim in space.values():
        if type(dim) is Integer or type(dim) is Real:
            continue
        choices: Any = dim.values if type(dim) is Choice else dim
        if type(choices) not in (list, tuple) or not 1 <= len(choices) <= 256:
            raise ValueError("use Integer, Real or up to 256 choices per operation parameter")
        if type(dim) is not Choice:
            _validate(list(choices), _LIMIT // 4)
    domain = space if isinstance(space, Space) else Space(space)
    _encode(domain.to_dict(), _LIMIT // 4)
    return domain


def _stamp(fn: Callable[..., Any]) -> _Stamp:
    method = fn if inspect.isroutine(fn) else type(fn).__call__
    module = getattr(method, "__module__", None)
    name = getattr(method, "__qualname__", None)
    parts = (module, name, _fingerprint(method))
    # Retain only immutable, exact built-ins for direct comparison. Preserve
    # the canonical digest path for unusual or mutable callback metadata.
    ordinary = (type(module) is str or module is None) and (type(name) is str or name is None)
    return parts if ordinary else digest(parts)


def prepare_operation(
    name: str,
    cases: Sequence[Case],
    *,
    invoke: Callable[[bytes], bytes],
    version: str,
    current_version: Callable[[], str] | None = None,
    initial: Mapping[str, Any],
    space: Space | Mapping[str, Any],
    qualification: Sequence[Case] | None = None,
    verification: Mapping[str, Sequence[Case]] | Sequence[Case] | None = None,
    impact: ImpactPolicy | None = None,
    workspace: Workspace | None = None,
    objective: Objective | str | None = None,
    measure: Measure | None = None,
    trials: int = 8,
    budget: Budget | None = None,
    repeats: int | None = None,
    seed: int = 0,
    search: str | Sequence[str] | None = None,
    strategies: Mapping[str, Strategy] | None = None,
    profile: RSI | None = None,
    case_key: bytes | None = None,
    run_id: str | None = None,
) -> Trial:
    """Plan a comparison without invoking the operation or loading a project.

    The optional current_version getter reads a cheap, local deployment token
    during planning, execution and advice. It must match the declared version
    covering the implementation, transport, external dependencies and host rules.
    The synchronous invoke callback exchanges one UTF-8 JSON document each way.
    The host owns isolation, timeouts, trust and any effects of calling the operation.
    """
    _label(name)
    _label(version)
    if type(name) is not str or type(version) is not str:
        raise TypeError("use ordinary operation labels")
    signature(invoke).bind(b"")
    if current_version is not None:
        signature(current_version).bind()
    if workspace is not None and not any(t["id"] == name for t in workspace.targets):
        raise ValueError("use a target ID from the inspected workspace")
    root = workspace.root if workspace is not None else None
    if not isinstance(initial, Mapping):
        raise TypeError("supply an explicit operation baseline")
    domain = _space(space)
    sources = dict(strategies or {})
    spec = dict(schema=_REQUEST, operation=name, version=version)
    protocol = dict(**spec, response_schema=_RESPONSE, max_bytes=_LIMIT)

    # Bind visible callbacks in addition to the version for opaque dependencies.
    def callbacks() -> _Callbacks:
        transport = _stamp(invoke)
        score = _stamp(measure) if measure is not None else None
        try:
            proposals = {key: _stamp(source.propose) for key, source in sources.items()}
        except AttributeError:
            raise TypeError("a strategy needs a synchronous propose(context) method") from None
        guard = _stamp(current_version) if current_version is not None else None
        return transport, score, proposals, guard

    original = callbacks()
    stamp = _commit_callbacks(protocol, root, *original)

    def dispatch(value: Any, /, **config: Any) -> Any:
        request = _encode(dict(**spec, config=config, input=value))
        return _output(invoke(request), request)

    def current() -> None:
        if callbacks() != original:
            raise ValueError("operation implementation changed after planning")
        if current_version is not None:
            observed = current_version()
            if type(observed) is not str or observed != version:
                raise ValueError("operation version changed or unavailable")

    # Give the ordinary case binder explicit keyword controls without evaluating
    # any source. A positional-only input keeps the operation's names separate.
    argument = "_input"
    while argument in domain:
        argument += "_"
    param = inspect.Parameter
    parameters = [param(argument, param.POSITIONAL_ONLY)]
    parameters.extend(param(k, param.KEYWORD_ONLY, default=None) for k in domain)
    dispatch.__signature__ = inspect.Signature(parameters)  # type: ignore[attr-defined]
    trial = prepare(
        dispatch,
        cases,
        qualification=qualification,
        verification=verification,
        impact=impact,
        space=domain,
        initial=initial,
        name=name,
        version=stamp,
        objective=objective,
        measure=measure,
        trials=trials,
        budget=budget,
        repeats=repeats,
        seed=seed,
        search=search,
        strategies=sources,
        profile=profile,
        case_key=case_key,
        run_id=run_id,
    )
    panels = verification.values() if isinstance(verification, Mapping) else (verification or (),)
    for rows in (cases, qualification or (), *panels):
        for row in rows:
            _encode(row.value, _LIMIT // 2, depth=1)

    # Use the shared guard around proposals as well as every application call.
    # A source change during scoring must stop the next paid proposal.
    trial._attempt.validate_adapter = current
    fields = {**trial.plan, "operation": protocol, "project_root": root}
    if current_version is not None:
        current()
        fields["version_check"] = "local-version/v1"
    plan = FrozenMap(fields)

    def validate(row: Case) -> None:
        _encode(row.value, _LIMIT // 2, depth=1)

    return replace(trial, plan=plan, _source=replace(trial._source, validate=validate))


type _Stamp = tuple[str | None, str | None, str] | str
type _Callbacks = tuple[_Stamp, _Stamp | None, dict[str, _Stamp], _Stamp | None]


def _commit_callbacks(
    protocol: Mapping[str, Any],
    root: str | None,
    transport: _Stamp,
    score: _Stamp | None,
    proposals: dict[str, _Stamp],
    guard: _Stamp | None,
) -> str:
    """Retain the v1 operation identity without re-encoding it at each boundary."""

    def sealed(value: _Stamp | None) -> str | None:
        return digest(value) if isinstance(value, tuple) else value

    parts: list[Any] = [protocol, root, sealed(transport), sealed(score)]
    if proposals:
        parts.append({key: sealed(value) for key, value in proposals.items()})
    if guard is not None:
        parts.extend(("local-version/v1", sealed(guard)))
    return digest(parts)
