"""Offline calculation for the scoped v1 vectors, derived from docs/exchange-scoped.md.

This module takes decoded mappings and uses only the Python standard library. The
review inputs are synthetic, well-formed JSON objects, with named negative controls.
It is not a parser or validator for arbitrary network documents.
"""

from __future__ import annotations

import hashlib
import json
import operator
import sys
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

type Row = dict[str, Any]
BOOL = ("bool", "bool", 1)
COUNT = ("int", "1", 1)
LIMIT = 2**53 - 1
ROLES = ("assumption", "exception", "failure")
UNKNOWN, CONFLICT = "unknown", "contradictory"
FUNCTIONS: dict[str, Callable[..., Any]] = {
    "add": operator.add,
    "sub": operator.sub,
    "mul": operator.mul,
    "lt": operator.lt,
    "le": operator.le,
    "eq": operator.eq,
    "gt": operator.gt,
    "ge": operator.ge,
    "not": operator.not_,
    "implies": lambda p, q: not p or q,
    "iff": operator.eq,
    "and": lambda *args: all(args),
    "or": lambda *args: any(args),
}


def canonical(record: Any) -> bytes:
    return json.dumps(
        record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def pin(record: Any) -> str:
    return hashlib.sha256(canonical(record)).hexdigest()


class Refused(ValueError):
    """A control falls outside the supported profile."""


def require(valid: bool, code: str) -> None:
    if not valid:
        raise Refused(code)


def measure(node: Row) -> tuple[str, str, int]:
    return node["sort"], node["unit"], node["scale"]


def scalar(value: Any, sort: str) -> bool:
    if sort == "bool":
        return type(value) is bool
    return sort == "int" and type(value) is int and abs(value) <= LIMIT


def check_signature(node: Row, operands: list[Row]) -> None:
    op = node["op"]
    if op in ("input", "literal"):
        require(not operands, "arity")
        if op == "literal":
            require(scalar(node["value"], node["sort"]), "literal")
        return
    require(op in FUNCTIONS, "operation")
    args = [measure(n) for n in operands]
    if op in ("and", "or", "not", "iff", "implies"):
        sizes = range(2, 9) if op in ("and", "or") else (1,) if op == "not" else (2,)
        require(len(args) in sizes and all(a == BOOL for a in args), "operands")
        expected = BOOL
    else:
        require(len(args) == 2 and all(a[0] == "int" for a in args), "operands")
        left, right = args
        absolute = {"°C": "deltaC", "clock": "min"}
        if op == "mul":
            require(COUNT in args and not any(a[1] in absolute for a in args), "measure")
            expected = right if left == COUNT else left
        else:
            require(left == right, "measure")
            if op in ("add", "sub"):
                require(op == "sub" or left[1] not in absolute, "measure")
                expected = ("int", absolute.get(left[1], left[1]), left[2])
            else:
                expected = BOOL
    require(measure(node) == expected, "measure")


def normalize_claim(raw: Row, namespace: str) -> Row:
    require(raw["schema_version"] == f"{namespace}.claim.v1", "version")
    claim = {"origin": None, **raw}
    roots = [claim["conclusion"]]
    for role in ROLES:
        key = role + "s"
        claim[key] = [{"evidence": None, **gate} for gate in raw.get(key, ())]
        roots.extend(gate["node"] for gate in claim[key])
    prior: dict[str, Row] = {}
    depth: dict[str, int] = {}
    size: dict[str, int] = {}
    for item in raw["nodes"]:
        node = {"args": [], "scale": 1, "value": None, **item}
        name = node["id"]
        if node.get("concept") is None:
            node.pop("concept", None)
        require(name not in prior and all(k in prior for k in node["args"]), "order")
        require(0 < node["scale"] <= LIMIT, "scale")
        require(measure(node) == BOOL or node["sort"] == "int", "measure")
        check_signature(node, [prior[k] for k in node["args"]])
        depth[name] = 1 + max((depth[k] for k in node["args"]), default=0)
        size[name] = 1 + sum(size[k] for k in node["args"])
        prior[name] = node
    inputs = sum(n["op"] == "input" for n in prior.values())
    require(len(prior) <= 256 and inputs <= 64 and len(roots) <= 97, "limit")
    require(max(depth.values()) <= 32, "depth")
    require(all(measure(prior[k]) == BOOL for k in roots), "condition")
    require(inputs + sum(2 + size[k] for k in roots) <= 4096, "expansion")
    claim["nodes"] = list(prior.values())
    return claim


def calculate(claim: Row, raw: Row, namespace: str) -> tuple[Row, Row]:
    require(raw["schema_version"] == f"{namespace}.mapping.v1", "version")
    require(raw["claim"] == pin(claim), "claim_pin")
    inputs = {n["id"]: n for n in claim["nodes"] if n["op"] == "input"}
    observations = [{"scale": 1, **o} for o in raw["observations"]]
    mapping = {"context": None, **raw, "observations": observations}
    readings: dict[str, set[int | bool]] = defaultdict(set)
    for observation in observations:
        name = observation["node"]
        slot = inputs[name]
        require(
            (slot["unit"], slot["scale"]) == (observation["unit"], observation["scale"]),
            "binding_measure",
        )
        value = observation["value"]
        require(scalar(value, slot["sort"]), "binding_measure")
        readings[name].add(value)
    missing = [key for key in inputs if not readings[key]]
    conflicts = sorted(key for key in inputs if len(readings[key]) > 1)
    overflow = []
    known: dict[str, Any] = {}
    for node in claim["nodes"]:
        name, op = node["id"], node["op"]
        args = [known[dep] for dep in node["args"]]
        if op == "input":
            result = CONFLICT if name in conflicts else next(iter(readings[name]), UNKNOWN)
        elif op == "literal":
            result = node["value"]
        elif CONFLICT in args:
            result = CONFLICT
        elif UNKNOWN in args:
            result = UNKNOWN
        else:
            result = FUNCTIONS[op](*args)
            if type(result) is int and result.bit_length() > 256:
                overflow.append(name)
                result = UNKNOWN
        known[name] = result

    def label(value: Any) -> str:
        return str(value).lower()

    conditions = [
        {"role": role, "id": row["id"], "value": label(known[row["node"]])}
        for role in ROLES
        for row in claim[role + "s"]
    ]
    gates = [c for c in conditions if c["role"] != "failure"]
    failures = [c for c in conditions if c["role"] == "failure"]
    triggered = [c["id"] for c in failures if c["value"] == "true"]
    excluded = any(g["value"] == ("false" if g["role"] == "assumption" else "true") for g in gates)
    if conflicts:
        scope = conclusion = CONFLICT
    elif excluded:
        scope = conclusion = "inapplicable"
    elif any(g["value"] == UNKNOWN for g in gates):
        scope = conclusion = UNKNOWN
    else:
        scope = "applicable"
        conclusion = label(known[claim["conclusion"]])
        if triggered:
            conclusion = "false"
        elif conclusion == "true" and any(f["value"] == UNKNOWN for f in failures):
            conclusion = UNKNOWN
    return mapping, dict(
        schema_version=f"{namespace}.evaluation.v1",
        claim=pin(claim),
        mapping=pin(mapping),
        conditions=conditions,
        applicability=scope,
        conclusion=conclusion,
        failures=triggered if scope == "applicable" else [],
        unresolved=missing + overflow + conflicts,
        overflow=overflow,
        conflicts=conflicts,
        effectiveness="unmeasured",
        benefit="unmeasured",
        authorized=False,
    )


def reference(request: Row) -> Row:
    namespace = request["namespace"]
    try:
        claim = normalize_claim(request["claim"], namespace)
        mapping, evaluation = calculate(claim, request["mapping"], namespace)
    except Refused as exc:
        return {"refused": str(exc)}
    docs = {"claim": claim, "mapping": mapping, "evaluation": evaluation}
    return {**docs, "ids": {name: pin(doc) for name, doc in docs.items()}}


if __name__ == "__main__":
    # JSON input is a map from vector name to namespace, claim and mapping.
    inputs = json.loads(Path(sys.argv[1]).read_bytes())
    print(
        json.dumps({k: reference(v) for k, v in inputs.items()}, ensure_ascii=False, sort_keys=True)
    )
