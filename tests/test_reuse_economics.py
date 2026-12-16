"""Price-only diagnostics must preserve the registered reuse decision."""

from dataclasses import replace

import pytest

from tests.test_reuse_decision import decide, pilot
from tests.test_reuse_direct import _direct


def test_price_limit_keeps_every_cost_and_does_not_approve_a_decline():
    rows = [
        replace(
            row, other_cost=2, stress_cost=1, violations=("a",) if row.stream == "north" else ()
        )
        if row.arm == "recursive"
        else row
        for row in pilot()
    ] + _direct(other_cost=0.5, stress_cost=0.5)
    terms = dict(direct_controls=("index",), settings=2)
    original = decide(rows, **terms)
    detailed = decide(rows[::-1], include_accounting=True, **terms)
    data = detailed.to_dict()
    account = data.pop("accounting")
    assert data == original.to_dict()
    assert original.evidence_root == detailed.evidence_root and original.accounting is None
    assert account["total_jobs"] == 6
    assert account["arms"]["recursive"] == dict(
        evaluations=24,
        setup=12,
        gross=10,
        other_cost=1,
        cost=2,
        stress_cost=2.5,
        net=8,
        stress_net=7.5,
    )
    assert account["arms"]["index"] == dict(
        evaluations=12,
        setup=6,
        gross=9,
        other_cost=0.25,
        cost=0.75,
        stress_cost=1,
        net=8.25,
        stress_net=8,
    )
    assert account["zero_cost"]["upper"]["index"] == 2
    assert account["zero_cost"]["upper"]["unchanged"] == 10
    assert account["zero_cost"]["blockers"] == []
    assert (
        "protected-loss" in detailed.reasons and "insufficient-net-gain/index" in detailed.reasons
    )
    assert not detailed.supports(detailed.scope, jobs=2)
    account["arms"]["index"]["net"] = 1000
    assert detailed.accounting["arms"]["index"]["net"] == 8.25


def test_even_free_recursion_must_beat_the_minimum_after_stressed_direct_fees():
    def assess(gain):
        return decide(
            pilot() + _direct(gain=gain, setup=0, counts=(0, 0), stress_cost=0.6),
            direct_controls=("index",),
            minimum_net=0.1,
            include_accounting=True,
        )

    equal = assess(10.2)
    assert equal.accounting["zero_cost"]["upper"]["index"] == 0.1
    assert equal.accounting["zero_cost"]["blockers"] == ("index",)
    assert assess(10.20000001).accounting["zero_cost"]["blockers"] == ("index",)
    assert not assess(10.19999999).accounting["zero_cost"]["blockers"]
    assert equal.reasons and not equal.supports(equal.scope, jobs=2)
    with pytest.raises(ValueError, match="boolean"):
        decide(pilot(), include_accounting="yes")


def test_single_unit_above_binary_precision_is_retained_in_cost_limit():
    gain = 2**53 + 1
    rows = [replace(row, changes=dict.fromkeys(row.changes, gain)) for row in pilot()]
    rows += _direct(gain=gain + 1, setup=0, counts=(0, 0))
    assessment = decide(rows, direct_controls=("index",), include_accounting=True)
    assert assessment.accounting["zero_cost"]["upper"]["index"] == -1
    assert assessment.accounting["zero_cost"]["blockers"] == ("index",)
    assert assessment.accounting["arms"]["recursive"]["gross"] == gain
    assert assessment.accounting["arms"]["recursive"]["net"] == gain - 1
    assert assessment.reasons
