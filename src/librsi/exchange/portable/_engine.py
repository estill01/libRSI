"""Deterministic local evaluation. The optional cache never accepts remote values."""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass

from ...identity import digest
from ..contracts import Data, Release, nested, symbol, timestamp
from ._language import OPS, Kind, Operation, Scalar, compile_graph, scalar
from ._records import Claim, Fact, Finding, Knowledge, Receipt

_SCOPE = ("assumption", "exception")


@dataclass(frozen=True, slots=True)
class _Term:
    root: str
    value: Scalar | None
    inputs: frozenset[str]
    forecast: bool
    status: str
    issue: str | None = None


def _release(
    knowledge: Knowledge, release: Release | None, now: int
) -> tuple[str | None, tuple[str, ...]]:
    if release is None and knowledge.package is None:
        return None, ()
    if release is None or release.root != knowledge.package:
        raise ValueError("supply the exact release referenced by the screen")
    issues: list[str] = []
    if release.state != "published":
        issues.append("unpublished")
    if release.retracted:
        issues.append("retracted")
    if release.submitted_at > now or any(r.submitted_at > now for r in release.replications):
        issues.append("future")
    if release.package.expires_at <= now or any(
        r.expires_at is not None and r.expires_at <= now for r in release.replications
    ):
        issues.append("expired")
    studies = [release.package.evidence, *(r.evidence for r in release.replications)]
    if any(e.failures or e.breaches or e.gain <= 0 for e in studies):
        issues.append("adverse")
    return digest(["librsi.exchange.portable.release.v1", release.to_dict()]), tuple(issues)


def _input(name: str, expected: Data, fact: Fact | None, now: int) -> _Term:
    reason = None
    status = "clear"
    if fact is None:
        reason = "missing"
    elif fact.expires_at is not None and fact.expires_at <= now:
        reason = "expired"
        status = "stale"
    elif fact.status in ("disputed", "unknown"):
        reason = fact.status
    elif fact.unit != expected["unit"] or fact.definition != expected["definition"]:
        reason = "contract"
        status = "inapplicable"
    elif type(fact.value) is not (int if expected["type"] == "int" else bool):
        reason = "type"
        status = "inapplicable"
    if reason is not None and status == "clear":
        status = "unresolved"
    root = digest(["input.v1", name, expected, fact.to_dict() if fact else None, reason])
    value = fact.value if fact and status == "clear" else None
    return _Term(
        root, value, frozenset([name]), bool(fact and fact.status == "forecast"), status, reason
    )


def _status(statuses: set[str]) -> str:
    for status in ("stale", "inapplicable", "violated", "unresolved"):
        if status in statuses:
            return status
    return "clear"


def _compute(root: str, call: Operation, terms: Mapping[str, _Term]) -> _Term:
    op, *args = call
    assert isinstance(op, str)
    parents = [terms[k] for k in args if isinstance(k, str)]
    inputs = frozenset(k for term in parents for k in term.inputs)
    forecast = any(term.forecast for term in parents)
    status = _status({term.status for term in parents})
    if status != "clear":
        return _Term(root, None, inputs, forecast, status)
    values: list[Scalar] = []
    for arg in args:
        value = terms[arg].value if isinstance(arg, str) else arg
        assert value is not None
        values.append(value)
    try:
        result = scalar(OPS[op](*values))
    except ValueError:
        return _Term(root, None, inputs, forecast, "unresolved", "overflow")
    return _Term(root, result, inputs, forecast, "clear")


def _verdict(claim: Claim, term: _Term) -> str:
    if term.status != "clear":
        return term.status
    if claim.kind == "effect":
        return "computed"
    if claim.kind in _SCOPE:
        return "satisfied" if term.value is (claim.kind == "assumption") else "inapplicable"
    return "satisfied" if term.value is True else "violated"


def _findings(
    knowledge: Knowledge,
    terms: Mapping[str, _Term],
    kinds: Mapping[str, Kind],
    release: str | None,
    release_issues: tuple[str, ...],
) -> tuple[Finding, ...]:
    scope = [c for c in knowledge.claims if c.kind in _SCOPE]
    gate = _status({_verdict(c, terms[c.node]) for c in scope})
    scope_id = digest([[c.to_dict(), terms[c.node].root] for c in scope])
    stale = any(reason != "adverse" for reason in release_issues)
    findings = []
    for claim in knowledge.claims:
        term = terms[claim.node]
        scoped = claim.kind not in _SCOPE
        guards = [terms[c.node] for c in scope] if scoped else []
        inputs = term.inputs.union(*(t.inputs for t in guards))
        forecast = term.forecast or any(t.forecast for t in guards)
        status = _verdict(claim, term)
        blocked = stale or (scoped and gate != "clear")
        if blocked:
            status = "stale" if stale else gate
        value = None if blocked else term.value
        binding = digest(
            [
                "finding.v1",
                release,
                release_issues,
                claim.to_dict(),
                term.root,
                scope_id if scoped else None,
            ]
        )
        findings.append(
            Finding(
                id=claim.id,
                kind=claim.kind,
                node=claim.node,
                verdict=status,
                assurance="unresolved" if value is None else "forecast" if forecast else "computed",
                value=value,
                unit=kinds[claim.node].unit,
                inputs=tuple(sorted(inputs)),
                binding=binding,
            )
        )
    return tuple(findings)


def _facts(knowledge: Knowledge, facts: Data) -> dict[str, Fact]:
    if not isinstance(facts, Mapping) or not facts.keys() <= knowledge.inputs.keys():
        raise ValueError("supply only declared local facts")
    return {k: nested(Fact, v) for k, v in facts.items()}


class Evaluator:
    """Reuse unchanged subgraphs in one private, serial host session.

    The cache holds only the last evaluation. Do not share a session between
    owners. Receipt replay is always cold.
    """

    def __init__(self) -> None:
        self._cache: dict[str, _Term] = {}
        self.reused: tuple[str, ...] = ()

    def evaluate(
        self,
        knowledge: Knowledge,
        facts: Data,
        *,
        release: Release | None = None,
        now: int | None = None,
    ) -> Receipt:
        instant = timestamp(int(time.time()) if now is None else now)
        release_root, release_issues = _release(knowledge, release, instant)
        snapshot = _facts(knowledge, facts)
        kinds = compile_graph(knowledge.inputs, knowledge.nodes)
        terms: dict[str, _Term] = {}
        reused = []
        for key in kinds:
            if key in knowledge.inputs:
                terms[key] = _input(key, knowledge.inputs[key], snapshot.get(key), instant)
                continue
            call = knowledge.nodes[key]
            parents = [terms[k] for k in call[1:] if isinstance(k, str)]
            root = digest(["term.v1", key, call, [t.root for t in parents]])
            cached = self._cache.get(key)
            if cached and cached.root == root:
                term = cached
                reused.append(key)
            else:
                term = _compute(root, call, terms)
            terms[key] = term
        findings = _findings(knowledge, terms, kinds, release_root, release_issues)
        statuses = {item.verdict for item in findings}
        if "adverse" in release_issues:
            statuses.add("violated")
        receipt = Receipt(
            knowledge=knowledge.root,
            package=knowledge.package,
            release=release_root,
            verdict=_status(statuses),
            findings=findings,
            bindings={key: t.root for key, t in terms.items()},
            issues={key: t.issue for key, t in terms.items() if t.issue is not None},
            release_issues=release_issues,
        )
        self._cache = terms
        self.reused = tuple(sorted(reused))
        return receipt


def evaluate(
    knowledge: Knowledge,
    facts: Data,
    *,
    release: Release | None = None,
    now: int | None = None,
) -> Receipt:
    """Compute a conditional screen. Even a clear result grants no authority."""
    return Evaluator().evaluate(knowledge, facts, release=release, now=now)


def replay(
    knowledge: Knowledge,
    facts: Data,
    receipt: Receipt | Data,
    *,
    release: Release | None = None,
    now: int | None = None,
) -> bool:
    """Recompute with trusted current inputs. A matching failure is a valid replay."""
    try:
        actual = evaluate(knowledge, facts, release=release, now=now)
        return actual.root == nested(Receipt, receipt).root
    except ValueError:
        return False


def counterexample(
    knowledge: Knowledge,
    facts: Data,
    receipt: Receipt | Data,
    *,
    claim: str,
    release: Release | None = None,
    now: int | None = None,
) -> dict[str, Fact]:
    """Recover a failed gate's local inputs. Never disclose this private projection."""
    symbol(claim)
    snapshot = _facts(knowledge, facts)
    receipt = nested(Receipt, receipt)
    if not replay(knowledge, snapshot, receipt, release=release, now=now):
        raise ValueError("failed replay")
    for finding in receipt.findings:
        if (
            claim == finding.id
            and finding.verdict in ("inapplicable", "violated")
            and finding.value is not None
        ):
            return {k: snapshot[k] for k in finding.inputs}
    raise ValueError("no concrete counterexample for this claim")
