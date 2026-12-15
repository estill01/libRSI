"""Packaged demonstrations use the same jobs in the terminal and the browser."""

from __future__ import annotations

from functools import cache
from importlib import import_module

from .contracts import Demo

# Explicit registration keeps untrusted paths out of the import boundary.
MODULES = (
    "_archive_demo",
    "goals",
    "_context_demo",
    "_economics_demo",
    "_network_demo",
    "_recursion_demo",
    "_recovery_demo",
    "_routing_demo",
    "_reuse_demo",
    "_adaptive_demo",
    "_invention_demo",
    "_matching_demo",
)


@cache
def demos() -> tuple[Demo, ...]:
    catalog = tuple(import_module("." + name, __package__).DEMO for name in MODULES)
    if len({d.key for d in catalog}) != len(catalog):
        raise RuntimeError("Duplicate demo identifier")
    return catalog


def demo(key: str) -> Demo:
    for item in demos():
        if item.key == key:
            return item
    raise KeyError("Unknown demonstration")
