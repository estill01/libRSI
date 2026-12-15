"""Preserve invariant project assertions that spell out a complete control menu."""

from __future__ import annotations

import hashlib
import marshal
from itertools import islice
from typing import Any

from ..identity import FrozenMap
from ..search import Choice, Integer
from ._binding import Binding, signature
from ._cases import Case, _safe


def _key(value: Any) -> bytes:
    return hashlib.sha256(marshal.dumps(value, 2)).digest()


def normalize(
    binding: Binding, examples: tuple[Case, ...]
) -> tuple[tuple[Case, ...], FrozenMap | None]:
    """Reduce complete, equal-answer test tables to one ordinary check per tested arm.

    Never generalize a lone assertion about a particular setting. The originals
    remain in the source snapshot. Fresh development and verification inputs
    still pass through the ordinary case binder with all controls prohibited.
    """
    if binding.options or not examples:
        return examples, None
    sig = signature(binding.function)
    domain = binding.domain
    named = set(domain)

    def selected(row: Case) -> bool:
        args, kwargs = row.arguments()
        return bool(named.intersection(sig.bind_partial(*args, **kwargs).arguments))

    if not any(selected(row) for row in examples):
        return examples, None
    if any(
        sig.parameters[name].kind != sig.parameters[name].KEYWORD_ONLY
        or type(dim) not in (Choice, Integer)
        or dim.when
        for name, dim in domain.items()
    ):
        raise ValueError(
            "control-specific project tests require independent finite keyword-only controls"
        )
    menu = list(islice(domain.grid(), 257))
    if len(menu) > 256 or any(
        type(item) not in (int, float, bool, str, type(None))
        for config in menu
        for item in config.values()
    ):
        raise ValueError("control-specific project tests support up to 256 scalar configurations")
    required = {_key(tuple((k, config[k]) for k in domain)) for config in menu}
    rows: dict[bytes, Case] = {}
    coverage: dict[bytes, set[bytes]] = {}
    answers: dict[bytes, bytes] = {}
    controlled: set[bytes] = set()
    implicit: set[bytes] = set()
    allowance = [64 * 1024 * 1024]
    for example in examples:
        args, kwargs = example.arguments()
        supplied = sig.bind(*args, **kwargs)
        explicit = named.intersection(supplied.arguments)
        supplied.apply_defaults()
        _safe((supplied.arguments, example.expected), allowance)
        plain = {k: v for k, v in supplied.arguments.items() if k not in named}
        key = _key(tuple(plain.items()))
        answer = _key(example.expected)
        if answers.setdefault(key, answer) != answer:
            raise ValueError(
                "project answers differ by control setting, supply an independent measurement"
            )
        if explicit:
            controlled.add(key)
        # A control omitted from an ordinary assertion denotes its actual
        # default, even when the host supplied a different incumbent.
        config = _key(tuple((k, supplied.arguments[k]) for k in domain))
        if explicit and config not in required:
            raise ValueError("project test selects a setting outside the declared control menu")
        cover = coverage.setdefault(key, set())
        if not explicit:
            if key in implicit:
                raise ValueError("repeated project regression under the same defaults")
            implicit.add(key)
        cover.add(config)
        rows.setdefault(
            key,
            Case.call(
                args, {k: v for k, v in kwargs.items() if k not in named}, expected=example.expected
            ),
        )
    if any(coverage[k] != required for k in controlled):
        raise ValueError("control-specific project tests require all settings for the same input")
    return tuple(rows.values()), FrozenMap(
        dict(
            assertions=len(examples),
            checks=len(rows),
            controlled_inputs=len(controlled),
            settings=len(required),
        )
    )
