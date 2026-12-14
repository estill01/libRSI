"""Digest-only provenance for authorized discovery sessions.

Case ancestry, payload and entity identifiers share one namespace inside a
session directory. Splits are registered before any provider call, separately
from one-use exposure claims at dispatch. These records are private.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, digest

if TYPE_CHECKING:
    from ..sessions.inputs import Case, Cohort, Cohorts

_RESEARCH = "discovery.research.id.v1:"


def research_key(name: str) -> str:
    """Compare a host-declared opaque identity with its private cohort commitment."""
    if name.startswith(_RESEARCH) and re.fullmatch("[0-9a-f]{64}", name[len(_RESEARCH) :]):
        return name
    return _RESEARCH + digest(name)


def source_fingerprints(key: str) -> tuple[str, str]:
    """A journal may retain just the digest of a raw ID or of its opaque mark."""
    return key.removeprefix(_RESEARCH), digest(key)


def research_marks(cohort: Cohort) -> frozenset[str]:
    """Track a panel's actual members across renames without retaining inputs.

    Raw case, group and ancestor aliases share a namespace. A host can also
    cite a versioned case root or the digest of a payload in a task lineage.
    Keep the original panel commitment for older research records.
    """
    marks = {cohort.root}
    for case in cohort.cases:
        names = (case.case_id, case.group, *case.ancestors, case.root, digest(case.payload))
        marks.update(research_key(name) for name in names)
    return frozenset(marks)


def session_marks(groups: Cohorts) -> tuple[set[str], set[str]]:
    """Return opaque current and inherited exclusions for a profile's exchange.

    A transformed input retains its original identity. Earlier exclusions are
    unavailable for a new trial, but carrying an exclusion forward does not
    constitute fresh use of that case by this session.
    """
    current = {research_key(k) for batch in groups.all for k in research_marks(batch)}
    current.update(research_key(k) for k in groups.provenance.get("originals", ()))
    prior, families = exclusions(
        set(groups._prior.get("marks", ())), set(groups._prior.get("families", ()))
    )
    # The private manifest already contains digests of entity and case IDs.
    # A payload is cited by its digest as an identifier in research_marks.
    inherited = {research_key(_RESEARCH + key) for key in families}
    inherited.update(
        research_key(k.removeprefix("payload:")) for k in prior if k.startswith("payload:")
    )
    return current, inherited


def aliases(case: Case) -> set[str]:
    """Unify case, entity and ancestor identifiers, including legacy role keys."""
    return {digest(name) for name in (case.case_id, case.group, *case.ancestors)}


def exclusions(marks: set[str], families: set[str]) -> tuple[set[str], set[str]]:
    """Protect prior case/entity aliases in both directions across split refreshes."""
    ids = families | {m.removeprefix("id:") for m in marks if m.startswith("id:")}
    return marks | {"id:" + key for key in ids}, ids


def identifiers(cohort: Cohort) -> set[str]:
    marks: set[str] = set()
    owners: dict[str, str] = {}
    for case in cohort.cases:
        marks.add("payload:" + digest(case.payload))
        for key in aliases(case):
            if owners.setdefault(key, case.group) != case.group:
                raise ValueError("shared lineage across independent entities")
            # A previous registration may have stored just one of the two
            # namespaces. Check both when admitting a new use of that identity.
            marks.update(("id:" + key, "group:" + key))
    return {digest(["discovery.case.v1", mark]) for mark in marks}


def partitions(groups: Cohorts) -> dict[str, bool]:
    """Prevent an unexamined holdout becoming development on another branch."""
    result: dict[str, bool] = {}
    old, families = exclusions(
        set(groups._prior.get("marks", ())), set(groups._prior.get("families", ()))
    )
    for batch in groups.all:
        private = batch is not groups.development and batch not in groups.stress
        if families and any(aliases(c) & families or c._marks() & old for c in batch.cases):
            raise ValueError("lineage aliases prior exposure")
        for mark in identifiers(batch):
            if mark in result and (private or result[mark]):
                raise ValueError("lineage overlaps a protected family")
            result[mark] = private
    return result


def development_root(row: Mapping[str, Any]) -> str:
    return digest(
        [
            "discovery.development.v2",
            row["intent"]["id"],
            row["method"],
            row["gain"],
            row["uncertainty"],
            row["search_action"],
            row["config"],
            row["search"],
            row["distribution"],
            row["development_cost"],
        ]
    )


def projection_root(state: Mapping[str, Any]) -> str:
    """Bind every input to the generator, independently of private outcomes."""
    return digest(
        [
            "discovery.projection.v1",
            state["registration"],
            state["baseline"],
            [r["development_root"] for r in state["rounds"]],
            state.get("diagnosis", {}),
        ]
    )


def development(row: Mapping[str, Any]) -> FrozenMap:
    """Check source, sealed evidence identity and permitted fields at each read."""
    raw = row["search"]
    if row.get("development_root") != development_root(row):
        raise PermissionError("development evidence was replaced")
    if "error" in raw:
        # Do not propagate arbitrary exception messages or unvalidated evidence.
        report = {"error": raw["error"]}
    else:
        if (
            raw.get("source") != "development"
            or raw.get("look") is not None
            or raw.get("cohort") != row["distribution"]
            or not raw.get("exposure")
        ):
            raise PermissionError("expected unmodified development evidence")
        # A seal includes the host identity, which also pins independent data.
        # A development-only consumer should not observe even a changed seal.
        report = {k: v for k, v in raw.items() if k not in ("seal", "exposure", "look")}
    return FrozenMap(
        dict(
            method=row["method"],
            config=row["config"],
            search=report,
            cost=row["development_cost"],
            gain=row["gain"],
            uncertainty=row["uncertainty"],
        )
    )
