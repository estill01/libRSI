from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import pytest

from librsi.exchange.contracts import (
    Evidence,
    Package,
    Release,
    Replication,
    Workload,
    decode,
)
from librsi.exchange.scoring import Profile, assess, interval
from librsi.identity import canonical_json

from .exchange_fixtures import NOW, evidence, metric, package, profile, release, workload


def test_wire_roundtrip_typed_features_and_uncertain_results() -> None:
    item = package()
    numeric = package(workload=workload(features={"size": 1.0}))
    assert numeric.root("north") == package(workload=workload(features={"size": 1})).root("north")
    assert numeric.root("north") != package(workload=workload(features={"size": True})).root(
        "north"
    )
    assert Package.from_dict(decode(canonical_json(item.to_dict()).encode())) == item
    assert Profile.from_dict(profile().to_dict()) == profile()
    assert Release.from_dict(release().to_dict()) == release()
    with pytest.raises(ValueError, match="fingerprint"):
        release(package=replace(item, title="Changed"))
    for body in (b'{"a":1,"a":2}', b'{"a":NaN}', b"[]", b"\xff", b"[" * 2000):
        with pytest.raises(ValueError):
            decode(body)
    change: dict[str, Any]
    for change in (
        {"evidence": {}},
        {"extra": "no"},
        {"schema": True},
        {"version": 0},
        {"stage": "execute"},
        {"destination": "all"},
        {"title": "a\nb"},
        {"method": "/run"},
        {"name": "space here"},
        {"terms": "invalid"},
        {"expires_at": NOW},
        {"summary": "a" * 769},
        {"expires_at": True},
        {"evidence": evidence(gain=1.1).to_dict()},
        {"destination": "exchange.public." + "a" * 64, "terms": "internal"},
    ):
        with pytest.raises(ValueError):
            Package.from_dict({**item.to_dict(), **change})
    for change in (
        {"definition": "x"},
        {"minimum": 2},
        {"features": {"labels": "protected"}},
        {"features": {"n": {"x": 4}}},
        {"features": {"private": "no"}},
        {"features": {"batch": math.nan}},
        {"dependencies": {}},
        {"features": {"k": "a b"}},
        {"dependencies": {"tool": False}},
    ):
        with pytest.raises(ValueError):
            workload(**change)
    for change in (
        {"groups": 0},
        {"groups": True},
        {"failures": -1},
        {"breaches": 6000},
        {"extra_cost": math.inf},
        {"cost": -2},
        {"uncertainty": math.nan},
        {"latency_ms": "1"},
    ):
        with pytest.raises(ValueError):
            evidence(**change)
    with pytest.raises(ValueError):
        Workload.from_metric(
            replace(metric(), aggregation="p95"),
            family="x",
            baseline="y",
            features={},
            dependencies={},
        )


def test_grouped_estimates_are_local_directional_and_non_executable() -> None:
    options = dict(
        measured_at=NOW,
        basis="generated",
        cost=1,
        extra_cost=0,
        latency_ms=0,
        failures=0,
        breaches=0,
    )
    pairs = [("private-group", 0.9, 0.8), ("private-id", 0.8, 0.5)]
    result = Evidence.from_pairs(workload(direction="minimize"), pairs, **options)
    opposite = Evidence.from_pairs(workload(), reversed(pairs), **options)
    assert result.gain == pytest.approx(0.2)
    assert result.cohort == opposite.cohort and result.gain == -opposite.gain
    assert "private" not in canonical_json(result.to_dict())
    for invalid in (pairs * 2, [], [("group", -0.5, 0.5)], [("case", 1, True)]):
        with pytest.raises(ValueError):
            Evidence.from_pairs(workload(), invalid, **options)
    assert interval(evidence(groups=0, gain=0, failures=1), 1) == (-1, 1)
    assert interval(evidence(groups=4), 1) == (-1, 1)
    assert interval(evidence(), 1)[0] == pytest.approx(0.12 - math.sqrt(2 * math.log(40) / 4096))
    assert interval(evidence(uncertainty=0.02), 1)[0] < interval(evidence(), 1, 2)[0]


def test_only_compatible_conservative_cases_can_enter_an_explicit_trial() -> None:
    assessment = assess(release(), profile(), now=NOW)
    assert assessment.decision == "trial" and not assessment.reasons
    expected = 2 * assessment.lower + 0.01
    assert assessment.conservative_net == pytest.approx(expected * 10_000 - 20)
    assert assessment.break_even_uses == math.ceil(20 / expected)
    change: dict[str, Any]
    for change in (
        {"features": {"batch": 1}},
        {"dependencies": {"ranker": "v2"}},
        {"maximum": 2},
        {"family": "wrong"},
        {"unit": "points"},
        {"direction": "minimize"},
        {"baseline": "other"},
    ):
        test = assess(release(), profile(workload=workload(**change)), now=NOW)
        assert test.decision == "incompatible" and test.conservative_net is None
        assert tuple(change) == test.reasons
    for change in ({"methods": ()}, {"terms": ()}, {"publishers": ()}, {"stage": "experiment"}):
        assert assess(release(), profile(**change), now=NOW).decision == "incompatible"
    for field, constraint in (
        ("net_value", {"trial_cost": 10_000}),
        ("replications", {"min_replications": 1}),
        ("latency", {"max_latency_ms": -10}),
        ("operating_cost", {"max_extra_cost": -0.1}),
        ("gain_bound", {"min_gain": 0.1}),
        ("groups", {"min_groups": 5000}),
    ):
        trial = assess(release(), profile(**constraint), now=NOW)
        assert trial.decision == "hold" and field in trial.reasons
    assert "expired" in assess(release(), profile(), now=NOW + 30 * 86400).reasons
    assert "unpublished" in assess(release(state="pending"), profile(), now=NOW).reasons
    assert "future_submission" in assess(release(), profile(), now=NOW - 1).reasons
    assert "age" in assess(release(), profile(max_age_days=1), now=NOW + 86401).reasons


def test_contrary_replications_and_repeated_local_evidence_cannot_be_outvoted() -> None:
    positive = Replication(
        actor="west", organization="one", evidence=evidence("fresh"), submitted_at=NOW
    )
    negative = Replication(
        actor="east",
        organization="two",
        evidence=evidence("different", gain=-0.03, breaches=2, failures=1),
        submitted_at=NOW,
    )
    with pytest.raises(ValueError):
        release(replications=(positive, positive))
    support = release(replications=(positive,))
    assert (
        assess(support, profile(min_replications=1), local=evidence("local"), now=NOW).decision
        == "eligible"
    )
    for study, reason in (
        (positive.evidence, "reused_cohort"),
        (evidence("old", measured_at=NOW - 1), "prior_local_result"),
        (evidence("costly", cost=21), "trial_overrun"),
    ):
        assert reason in assess(support, profile(), local=study, now=NOW).reasons
    verdict = assess(
        release(replications=(positive, negative)), profile(), local=evidence("local"), now=NOW
    )
    assert {"breaches", "failures", "nonpositive_gain", "gain_bound", "net_value"} == set(
        verdict.reasons
    )
    assert (
        len(verdict.estimates) == 4
        and verdict.decision == "hold"
        and verdict.break_even_uses is None
    )


def test_exact_limits_are_not_rejected_after_float_averaging() -> None:
    task = workload(maximum=0.1)
    result = Evidence.from_pairs(
        task,
        ((str(i), 0, 0.1) for i in range(96)),
        measured_at=NOW,
        basis="generated",
        cost=1,
        extra_cost=0,
        latency_ms=0,
        failures=0,
        breaches=0,
    )
    assert result.gain == 0.1
    with pytest.raises(ValueError):
        interval(evidence(gain=2), 1)
    with pytest.raises(ValueError, match="baseline"):
        package(method="current")


def test_each_study_declares_the_source_of_the_measured_gain() -> None:
    illustrative = replace(package(), evidence=evidence(basis="simulated"))
    current = release(root=illustrative.root("north"), package=illustrative)
    expected = assess(current, profile(), now=NOW)
    assert expected.decision == "hold" and expected.reasons == ("basis",)
    assert expected.estimates[0].basis == "simulated"
    assert expected.method == illustrative.method and expected.name == illustrative.name
    allowed = profile(bases=("simulated",))
    assert assess(current, allowed, now=NOW).decision == "trial"
    local = evidence("host", basis="generated")
    assert assess(current, allowed, now=NOW, local=local).reasons == ("basis",)
    assert (
        assess(
            current, replace(allowed, bases=("simulated", "generated")), now=NOW, local=local
        ).decision
        == "eligible"
    )
    for bad in ("unknown", "public", ""):
        with pytest.raises(ValueError):
            profile(bases=(bad,))
        with pytest.raises(ValueError):
            evidence(basis=bad)
