"""Use a shared regression panel to find a possible local implementation swap.

This is an eligibility test only. Every known regression is still charged
and checked against the chosen implementations inside the comparison.
"""

from __future__ import annotations

import hashlib
import marshal
from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from ..discovery.understand import Example, _scan
from ._binding import Binding, Fn, _shape, signature
from ._cases import Case, _canonical, _safe
from ._regressions import normalize
from .project import Project


def _key(value: Any) -> bytes:
    # Fixed marshalling format preserves scalar types, container types, signed
    # zero and mapping order. Values are restricted to bounded built-in literals.
    return hashlib.sha256(marshal.dumps(value, 2)).digest()


def _panel(fn: Fn, examples: Mapping[str, Example]) -> bytes | None:
    """Require two distinct answers and exactly the same observed contract."""
    if len(examples) < 2:
        return None
    sig = signature(fn)
    panel = {}
    aliases = set()
    allowance = [64 * 1024 * 1024]
    for args, kwargs, value in examples.values():
        call = sig.bind(*args, **kwargs)
        call.apply_defaults()
        _safe((call.arguments, value), allowance)
        # The freshness check in _cases.bind treats these as the same exposure.
        # Don't let repeated literals under different defaults buy extra evidence.
        identity = _key(_canonical(call.arguments))
        if identity in aliases:
            return None
        aliases.add(identity)
        panel[_key(tuple(call.arguments.items()))] = _key(value)
    if len(set(panel.values())) < 2:
        return None
    return _key((_shape(sig), tuple(sorted(panel.items()))))


def match(
    project: Project, allowed: Mapping[str, Fn], controls: Mapping[str, Binding]
) -> tuple[dict[str, tuple[str, ...]], set[str]]:
    """Compare approved names only, in one snapshot. Never publish values or their hashes."""
    app, cases = _scan(project.directory, project.exclude)
    if app.root != project.application.root:
        raise ValueError("application map changed while comparing local examples")
    incompatible = set(cases.conflicts).intersection(controls)
    for name, binding in controls.items():
        examples = tuple(
            Case.call(args, kwargs, expected=answer)
            for args, kwargs, answer in cases.examples.get(name, {}).values()
        )
        try:
            normalize(binding, examples)
        except ValueError:
            incompatible.add(name)
    groups: dict[bytes, list[str]] = defaultdict(list)
    for name, fn in allowed.items():
        if name not in cases.conflicts and (key := _panel(fn, cases.examples.get(name, {}))):
            groups[key].append(name)
    return {
        name: tuple(other for other in sorted(group) if other != name)
        for group in groups.values()
        if len(group) > 1
        for name in group
    }, incompatible
