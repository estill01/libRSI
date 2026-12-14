"""A closed, first-order graph over bounded integers and Boolean values."""

from __future__ import annotations

import operator
import re
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter

from ..contracts import Data, integer, one_of, symbol

LIMIT = 10**15
type Scalar = int | bool
type Operand = str | Scalar
type Operation = tuple[Operand, ...]
type Program = Mapping[str, Operation]

# No dynamic dispatch to an attribute, parser, module or caller-defined procedure.
OPS: dict[str, Callable[..., Scalar]] = {
    "add": operator.add,
    "sub": operator.sub,
    "mul": operator.mul,
    "lt": operator.lt,
    "le": operator.le,
    "eq": operator.eq,
    "gt": operator.gt,
    "ge": operator.ge,
    "if": lambda cond, yes, no: yes if cond else no,
    "not": operator.not_,
    "and": operator.and_,
    "or": operator.or_,
}
_UNIT = r"[A-Za-z][A-Za-z0-9._+-]{0,31}"


def scalar(value: Scalar) -> Scalar:
    if type(value) is bool:
        return value
    return integer(value, -LIMIT, LIMIT)


def operation(value: Operation) -> Operation:
    if not isinstance(value, (tuple, list)) or not 2 <= len(value) <= 4:
        raise ValueError("an operation needs one to three operands")
    name = value[0]
    if (
        not isinstance(name, str)
        or name not in OPS
        or len(value) != {"not": 2, "if": 4}.get(name, 3)
    ):
        raise ValueError("unknown operation or wrong arity")
    for operand in value[1:]:
        if isinstance(operand, str):
            symbol(operand)
        else:
            scalar(operand)
    return tuple(value)


@dataclass(frozen=True, slots=True)
class Kind:
    boolean: bool
    powers: tuple[tuple[str, int], ...] = ()

    @property
    def unit(self) -> str:
        if self.boolean:
            return "bool"
        numerator = "*".join(k for k, p in self.powers for _ in range(p)) or "1"
        return numerator + "".join(("/" + k) * -p for k, p in self.powers)

    def times(self, other: Kind) -> Kind:
        powers = Counter(dict(self.powers))
        powers.update(dict(other.powers))
        # Even unit metadata must stay bounded under repeated squaring.
        if sum(map(abs, powers.values())) > 8:
            raise ValueError("compound unit too large")
        return Kind(False, tuple(sorted((k, n) for k, n in powers.items() if n)))


BOOL = Kind(True)


def kind(t: str, unit: str) -> Kind:
    one_of(t, ("bool", "int"))
    if t == "bool":
        one_of(unit, ("1", "bool"))
        return BOOL
    if not isinstance(unit, str) or not re.fullmatch(rf"(?:1|{_UNIT})(?:/{_UNIT})?", unit):
        raise ValueError("use an integer unit label, ratio or 1")
    num, _, den = unit.partition("/")
    if num == den or "bool" in (num, den):
        raise ValueError("invalid integer unit")
    terms = [(num, 1), (den, -1)]
    return Kind(False, tuple(sorted((k, n) for k, n in terms if k and k != "1")))


def _infer(call: Operation, known: Mapping[str, Kind]) -> Kind:
    op, *args = call
    types = [known[a] if isinstance(a, str) else Kind(type(a) is bool) for a in args]
    if op in ("not", "and", "or"):
        if not all(t.boolean for t in types):
            raise ValueError("logical operation requires booleans")
        return BOOL
    if op == "if":
        if not types[0].boolean:
            raise ValueError("if requires a Boolean condition")
        args, types = args[1:], types[1:]
    a, b = types
    if a.boolean or b.boolean:
        if op in ("eq", "if") and a == b:
            return BOOL
        raise ValueError("arithmetic and ordering require integers")
    if op == "mul":
        return a.times(b)
    # Bare integer thresholds inherit the other operand's unit. A named
    # dimensionless observation, in contrast, has a concrete unit of 1.
    if type(args[0]) is int:
        a = b
    if type(args[1]) is int:
        b = a
    if a != b:
        raise ValueError("operands must have matching units")
    return a if op in ("add", "sub", "if") else BOOL


def compile_graph(inputs: Data, nodes: Program) -> dict[str, Kind]:
    """Return topologically ordered kinds, independent of wire field order."""
    if inputs.keys() & nodes.keys():
        raise ValueError("input and node names must be distinct")
    graph = {
        name: sorted({arg for arg in expr[1:] if isinstance(arg, str)})
        for name, expr in sorted(nodes.items())
    }
    if any(dep not in inputs and dep not in nodes for deps in graph.values() for dep in deps):
        raise ValueError("undeclared operand")
    try:
        order = tuple(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        raise ValueError("cyclic expression") from exc
    result = {key: kind(row["type"], row["unit"]) for key, row in sorted(inputs.items())}
    for key in order:
        if key in nodes:
            result[key] = _infer(nodes[key], result)
    return result
