"""Reserve a second, prespecified screen in the same comparison horizon."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ...identity import digest
from ...sessions.host import Host
from ..contracts import Record, Row, fingerprint, symbol
from ..scoring import Profile
from .choices import Alternative, Candidate, Policy


@dataclass(frozen=True, slots=True, kw_only=True)
class FollowUp(Record):
    """An optional second graph per candidate in the same order as the first slate."""

    study_id: str
    knowledge_roots: tuple[str, ...]

    def __post_init__(self) -> None:
        symbol(self.study_id)
        roots = self.knowledge_roots
        if not isinstance(roots, (tuple, list)) or not 1 <= len(roots) <= 10_000:
            raise ValueError("pin the follow-up knowledge for each candidate")
        for root in roots:
            fingerprint(root)
        object.__setattr__(self, "knowledge_roots", tuple(roots))


@dataclass(frozen=True, slots=True)
class Schedule:
    scope: str
    policy: Policy
    study_id: str
    count: int
    binding: str
    reservation: dict[str, str] | None

    def check(self, screens: dict[str, Row], now: int) -> None:
        """Count completed comparisons plus all unused slots, including the new request."""
        if self.study_id in screens:
            if screens[self.study_id].get("followup") != self.reservation:
                raise ValueError("conflicting follow-up reservation")
            return
        following = self.reservation["study_id"] if self.reservation else None
        if following is not None and following in screens:
            raise ValueError("follow-up study ID already used")
        total = self.count * (2 if following else 1)
        for row in screens.values():
            held = row.get("followup")
            if held:
                if held["study_id"] == following:
                    raise ValueError("follow-up study ID already reserved")
                if held["study_id"] == self.study_id and (
                    self.binding != held["binding"] or following is not None
                ):
                    raise ValueError("follow-up must match the reserved slate")
            if row["scope"] != self.scope:
                continue
            if now < row["decision"]["screened_at"]:
                raise ValueError("screen clock regressed")
            if now >= row["policy"]["expires_at"]:
                continue
            if digest(row["policy"]) != digest(self.policy.to_dict()):
                raise ValueError("prespecify one policy per active screening horizon")
            size = len(row["decision"]["options"]) - 1
            total += size
            if held and held["study_id"] not in screens and held["study_id"] != self.study_id:
                total += size
        if total > self.policy.max_screens:
            raise ValueError("screen limit exhausted for this horizon")


def schedule(
    host: Host,
    profile: Profile,
    study_id: str,
    candidates: Sequence[Candidate],
    alternatives: Sequence[Alternative],
    policy: Policy,
    followup: FollowUp | None,
) -> Schedule:
    scope = digest(
        [host.target_id, profile.stage, profile.workload.family, profile.workload.metric]
    )

    def bind(roots: tuple[str, ...] | None) -> str:
        return digest(
            [
                "exchange.recipient.followup.v1",
                host.root,
                profile.to_dict(),
                policy.to_dict(),
                [
                    [
                        c.package,
                        roots[i] if roots else c.expected_root,
                        roots[i] if roots else c.knowledge.root,
                        c.facts,
                        c.success_probability,
                        c.setup_usd,
                        c.access_usd,
                        c.registered,
                    ]
                    for i, c in enumerate(candidates)
                ],
                [a.to_dict() for a in alternatives],
            ]
        )

    reservation = None
    if followup is not None:
        if (
            not isinstance(followup, FollowUp)
            or followup.study_id == study_id
            or len(followup.knowledge_roots) != len(candidates)
        ):
            raise ValueError("use a distinct study ID and pin each follow-up graph")
        reservation = {"study_id": followup.study_id, "binding": bind(followup.knowledge_roots)}
    return Schedule(
        scope, policy, study_id, len(candidates) + len(alternatives), bind(None), reservation
    )
