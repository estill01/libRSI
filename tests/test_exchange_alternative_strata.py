"""A local comparator and its protected strata must describe one possible study."""

from __future__ import annotations

from dataclasses import replace

import pytest

from librsi.exchange.contracts import Evidence
from librsi.exchange.recipient import Alternative, Policy, Protection, compare

from .exchange_fixtures import DESTINATION, NOW, evidence, profile, workload


def _offer(total: Evidence, *strata: Evidence) -> Alternative:
    return Alternative(
        method="reuse",
        workload=workload(),
        evidence=total,
        strata=tuple(zip(("ordinary", "priority")[: len(strata)], strata, strict=True)),
    )


def test_repeating_a_successful_local_subset_cannot_clear_two_protections() -> None:
    total = evidence("all", gain=0.25)
    positive = evidence("same-groups", groups=2048, gain=0.25)
    with pytest.raises(ValueError, match="cohort"):
        _offer(total, positive, positive)
    with pytest.raises(ValueError, match="cohort"):
        _offer(total, replace(total, groups=2048))
    with pytest.raises(ValueError, match="cohort"):
        _offer(total, evidence("different", gain=0.25))
    assert _offer(total, total).strata[0][1] == total


def test_complete_local_partition_must_reproduce_weighted_signed_means() -> None:
    total = evidence("all", gain=0.25)
    part1 = evidence("one", groups=2048, gain=0.9)
    part2 = evidence("two", groups=2048, gain=-0.4)
    for mismatch in (
        replace(part2, gain=0.9),
        replace(part2, extra_cost=0),
        replace(part2, latency_ms=0),
    ):
        with pytest.raises(ValueError, match="mean"):
            _offer(total, part1, mismatch)
    # A real loss in one group is consistent with the aggregate. Its own
    # guard must still block selection even when the aggregate looks attractive.
    alt = _offer(total, part1, part2)
    p = Policy(
        destination=DESTINATION,
        expires_at=NOW + 60,
        max_cost_usd=10,
        protections=(Protection(stratum="priority", min_groups=2048, floor=0),),
    )
    d = compare(profile(), candidates=[], releases=[], alternatives=[alt], policy=p, now=NOW)
    assert d.action == "unchanged" and d.options[1].reasons == ("stratum:priority",)
    good = replace(part1, gain=0.6)
    other = replace(part2, gain=0.2)
    accepted = _offer(replace(total, gain=0.4), good, other)
    chosen = compare(
        profile(), candidates=[], releases=[], alternatives=[accepted], policy=p, now=NOW
    )
    assert chosen.action == "local" and chosen.method == "reuse"


def test_unreported_groups_must_be_able_to_supply_the_missing_metric_gain() -> None:
    # The remaining 1,024 groups can each lose at most one unit.
    earlier = evidence("first", groups=3072, gain=0.9)
    with pytest.raises(ValueError, match="mean"):
        _offer(evidence("all", gain=0.25), earlier)
    at_limit = evidence("all", gain=(3072 * 0.9 - 1024) / 4096)
    assert _offer(at_limit, earlier).evidence == at_limit
    with pytest.raises(ValueError, match="mean"):
        _offer(replace(at_limit, gain=at_limit.gain - 1e-10), earlier)
    with pytest.raises(ValueError, match="mean"):
        _offer(evidence("all", gain=0.25), replace(earlier, gain=-0.9))


def test_failure_and_breach_counts_must_fit_inside_the_remaining_attempts() -> None:
    failed = evidence("part", groups=6, failures=1, breaches=1)
    total = evidence("all", groups=10, failures=2, breaches=6)
    assert _offer(total, failed).strata[0][1] == failed
    for contradictory in (
        replace(total, failures=0, breaches=1),
        replace(total, breaches=0),
        replace(total, breaches=7),
    ):
        with pytest.raises(ValueError, match="count"):
            _offer(contradictory, failed)


def test_separately_reduced_means_survive_cancellation_and_unequal_sizes() -> None:
    def study(pairs: list[tuple[str, float, float]]) -> Evidence:
        return Evidence.from_pairs(
            workload(),
            pairs,
            measured_at=NOW,
            basis="recorded",
            cost=1.0,
            extra_cost=0,
            latency_ms=0,
            failures=0,
            breaches=0,
        )

    a = [(f"a-{i}", 0.0, 0.1) for i in range(39)]
    b = [(f"b-{i}", 0.3, 0.0) for i in range(13)]
    complete, ordinary, priority = study(a + b), study(a), study(b)
    alt = _offer(complete, ordinary, priority)
    assert Alternative.from_dict(alt.to_dict()) == alt
    assert abs(alt.evidence.gain) < 1e-15
