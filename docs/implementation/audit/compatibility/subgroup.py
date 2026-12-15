"""Export the standalone subgroup-graph review or compare the frozen answers."""

from __future__ import annotations

import json
from functools import cache
from typing import Any

from .compare import HERE, ROOT, compare, unique
from .packet import bundle, decode, digest, run
from .reference import Row, canonical, pin

FIXTURES = HERE.parents[1] / "transfer/fixtures"
GRAPH = "d84b95038df7995807fe208da960fe2ffdca1e057638934b521030672a9030df"
INPUTS = "2d5cbd5a8ddfac37ecb57b16174c176e1cdae3cb4a48f277d4fcbb6d40294fc1"
ANSWERS = "9f91a7bce4720ed0adab0f1de506dd5c75aaacb3e31ae63a71def9fa562bc5fe"


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_bytes(), object_pairs_hook=unique)


def controls() -> tuple[Row, Row]:
    """Retain fact revisions verbatim, including the original named panel IDs."""
    graph = fixture("subgroup.json")
    if pin(graph) != GRAPH:
        raise ValueError("Unexpected subgroup graph")
    cases: Row = {}
    edits = fixture("contexts.json")
    for p in fixture("panels.json"):
        facts = {
            key: dict(
                value=p[key],
                unit=spec["unit"],
                definition=spec["definition"],
                revision=p["id"],
                status="observed",
            )
            for key, spec in graph["inputs"].items()
        }
        cases[p["id"]] = dict(now=1, previous=None, source=facts)
    initial = cases[edits["base"]]["source"]

    def revise(name: str, changes: Row) -> None:
        source = initial.copy()
        for field, patch in changes.items():
            if patch is None:
                source.pop(field)
            else:
                source[field] = {**initial.get(field, {}), **patch}
        cases[name] = dict(now=edits["now"], previous=initial, source=source)

    for edit in edits["mutations"]:
        revise(edit["id"], {edit["input"]: edit["patch"]})
    revise("measurement-as-flag", {"correct": {"value": True}})
    revise("unknown-required", {"urgent": {"status": "unknown", "value": None}})
    revise(
        "clock-precedence",
        {"correct": {"expires_at": 19}, "minimum": None, "urgent": {"definition": "Escalations"}},
    )
    revise("revised-denominator", {"total": {"value": 8, "revision": "revised"}})
    revise("renegotiated", {"minimum": {"value": 10, "revision": "stricter"}})
    revise("prospective-negative", {"correct": {"status": "forecast", "value": 95}})
    revise("expiry-tomorrow", {"minimum": {"expires_at": 21}})
    revise("zero-target", {"minimum": {"value": 0}})
    return graph, cases


def challenge() -> Row:
    graph, cases = controls()
    inputs = dict(graph=graph, cases={pin(row): row for row in cases.values()})
    if len(cases) != 23 or len(inputs["cases"]) != len(cases) or pin(inputs) != INPUTS:
        raise ValueError("Review changes to the subgroup inputs")
    return inputs


def packet() -> bytes:
    return bundle(
        {
            "README.md": (HERE / "subgroup-review.md").read_bytes(),
            "inputs.json": canonical(challenge()) + b"\n",
            "LICENSE": (ROOT / "LICENSE").read_bytes(),
        }
    )


def receipt(graph: Row, source: Row, now: int) -> Row:
    """Resolve this one aggregate question by enumeration rather than graph execution."""
    if pin(graph) != GRAPH:
        raise ValueError("Only the single published subgroup graph is supported")
    bindings: dict[str, str] = {}
    issues = {}
    counts = {}
    forecast = False
    for name, spec in graph["inputs"].items():
        fact = {"expires_at": None, **source[name]} if name in source else None
        if fact is None:
            issues[name] = "missing"
        elif fact["expires_at"] is not None and fact["expires_at"] <= now:
            issues[name] = "expired"
        elif fact["status"] in ("disputed", "unknown"):
            issues[name] = fact["status"]
        elif any(fact[key] != spec[key] for key in ("unit", "definition")):
            issues[name] = "contract"
        elif type(fact["value"]) is not int:
            issues[name] = "type"
        else:
            counts[name] = fact["value"]
            forecast |= fact["status"] == "forecast"
        bindings[name] = pin(["input.v1", name, spec, fact, issues.get(name)])

    @cache
    def binding(name: str) -> str:
        if name in bindings:
            return bindings[name]
        tokens = graph["nodes"][name]
        upstream = [binding(x) for x in tokens[1:] if isinstance(x, str)]
        bindings[name] = pin(["term.v1", name, tokens, upstream])
        return bindings[name]

    for name in graph["nodes"]:
        binding(name)
    failed = set(issues.values())
    valid = guarantee = floor = None
    if "expired" in failed:
        verdict = "stale"
    elif failed & {"contract", "type"}:
        verdict = "inapplicable"
    elif failed:
        verdict = "unresolved"
    else:
        n, c, u, m = (counts[k] for k in ("total", "correct", "urgent", "minimum"))
        valid = 0 <= c <= n and 0 < m <= u <= n
        if not valid:
            verdict = "inapplicable"
        else:
            if n > 1000:
                raise ValueError("Enumeration is limited to the fixed small panels")
            feasible = [i for i in range(u + 1) if 0 <= c - i <= n - u]
            floor = min(feasible)
            guarantee = all(i >= m for i in feasible)
            verdict = "clear" if guarantee else "violated"
    claims = graph["claims"]
    scope = pin([[claims[0], bindings[claims[0]["node"]]]])
    judgments = (
        "satisfied" if valid else verdict,
        "satisfied" if guarantee else verdict,
        "computed" if floor is not None else verdict,
    )
    findings = []
    for claim, value, status in zip(claims, (valid, guarantee, floor), judgments, strict=True):
        guard = None if claim["kind"] == "assumption" else scope
        findings.append(
            dict(
                id=claim["id"],
                kind=claim["kind"],
                node=claim["node"],
                verdict=status,
                assurance="unresolved" if value is None else "forecast" if forecast else "computed",
                value=value,
                unit="case" if claim["kind"] == "effect" else "bool",
                inputs=sorted(graph["inputs"]),
                binding=pin(["finding.v1", None, [], claim, bindings[claim["node"]], guard]),
            )
        )
    return dict(
        knowledge=pin(["librsi.exchange.portable.v1", graph]),
        package=None,
        release=None,
        release_issues=[],
        verdict=verdict,
        findings=findings,
        issues=issues,
        bindings=bindings,
    )


def answer(graph: Row, case: Row) -> Row:
    result = receipt(graph, case["source"], case["now"])
    reply = dict(
        receipt=result,
        receipt_id=pin(["librsi.exchange.portable.receipt.v1", result]),
        has_forecast=any(f["assurance"] == "forecast" for f in result["findings"]),
        replays_previous=None,
        changed=None,
        changed_findings=None,
    )
    if case["previous"] is not None:
        old = receipt(graph, case["previous"], case["now"])
        reply.update(
            replays_previous=canonical(old) == canonical(result),
            changed=sorted(k for k, v in old["bindings"].items() if result["bindings"][k] != v),
            changed_findings=sorted(
                b["id"]
                for a, b in zip(old["findings"], result["findings"], strict=True)
                if a["binding"] != b["binding"]
            ),
        )
    return reply


def reference() -> Row:
    inputs = challenge()
    expected = {k: answer(inputs["graph"], v) for k, v in inputs["cases"].items()}
    if pin(expected) != ANSWERS:
        raise ValueError("Review changes to the enumerated subgroup answers")
    return expected


def review(raw: bytes) -> Row:
    current = digest(packet())
    reply = decode(raw, current)
    return dict(
        criterion="T-14",
        status="external",
        scope=[],
        packet_sha256=current,
        inputs_sha256=INPUTS,
        submission_sha256=digest(raw),
        comparison=compare(reference(), reply["answers"]),
    )


if __name__ == "__main__":
    run(__doc__, packet, review)
