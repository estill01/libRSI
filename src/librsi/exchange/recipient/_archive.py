"""Recover group commitments from a frozen screen without renewing any authority."""

from __future__ import annotations

from collections.abc import Sequence

from ...identity import digest
from ..contracts import Release, Row, fingerprint
from ..scoring import Profile
from .choices import Alternative, Decision, Policy, _slate_root


def scope(owner: str, study_id: str, screen: Row, cohorts: Sequence[str]) -> str:
    return digest(["exchange.cohorts.v1", owner, study_id, screen, list(cohorts)])


def check_archive(
    owner: str,
    study_id: str,
    screen: Row,
    profile: Profile,
    alternatives: Sequence[Alternative],
    releases: Sequence[Release],
) -> tuple[tuple[Alternative, ...], tuple[Release, ...]]:
    """Return detached inputs only after matching both tiers of historical commitments."""
    if "cohorts" in screen:
        raise ValueError("screen already records its cohorts")
    if not isinstance(profile, Profile) or digest(profile.to_dict()) != screen["profile"]:
        raise ValueError("supply the exact historical profile")
    decision = Decision.from_dict(screen["decision"])
    policy = Policy.from_dict(screen["policy"])
    options = [o for o in decision.options if o.kind == "trial"]
    if len(alternatives) != sum(o.kind == "local" for o in decision.options) or len(releases) > len(
        options
    ):
        raise ValueError("supply the complete historical slate")
    if any(not isinstance(a, Alternative) for a in alternatives) or any(
        not isinstance(r, Release) for r in releases
    ):
        raise TypeError("supply archived Alternative and Release records")

    # The candidate commitments are already present in package order.
    # Recompute the request without private facts, callbacks or registry reads.
    local = tuple(
        sorted((Alternative.from_dict(a.to_dict()) for a in alternatives), key=lambda a: a.method)
    )
    pins = [fingerprint(o.candidate or "") for o in options]
    binding = digest([owner, screen["host"], study_id])
    if _slate_root(binding, policy, profile, local, pins) != decision.request:
        raise ValueError("alternatives differ from the historical request")

    # A package root alone cannot identify the replications seen at screening.
    expected = {}
    for option in options:
        package = fingerprint(option.package or "")
        if option.release is None:
            if option.reasons != ("unavailable",):
                raise ValueError("missing historical release commitment")
            continue
        expected[package] = fingerprint(option.release)
    archived = tuple(Release.from_dict(r.to_dict()) for r in releases)
    actual = {r.root: digest(r.to_dict()) for r in archived}
    if len(archived) != len(actual) or actual != expected:
        raise ValueError("supply the exact screened release snapshots")
    return local, archived


def verify_supplement(owner: str, study_id: str, screen: Row, record: Row) -> list[str]:
    """Use a verified append-only supplement solely as an exclusion list."""
    cohorts = record.get("cohorts")
    if (
        "cohorts" in screen
        or not isinstance(cohorts, list)
        or record.get("scope") != scope(owner, study_id, screen, cohorts)
        or sorted({fingerprint(c) for c in cohorts}) != cohorts
    ):
        raise ValueError("invalid screen cohort supplement")
    return cohorts
