"""A direct policy can beat recursion by returning unused evaluation calls."""

import json
from dataclasses import replace
from fractions import Fraction

import pytest

from librsi.reuse import ReuseBounds, ReuseOutcome, assess_reuse, screen_reuse
from tests.test_reuse_decision import ASSIGNMENTS, SCOPE, decide, pilot


def _direct(**changes):
    return [
        ReuseOutcome(SCOPE, stream, "cheap", dict.fromkeys(jobs, 9.5), 2, **changes)
        for stream, jobs in ASSIGNMENTS.items()
    ]


def _equal():
    return [replace(row, arm="memory") for row in pilot() if row.arm == "reinvest"]


def test_returned_calls_reverse_the_decision_and_count_in_the_comparison_family():
    rows = pilot() + [replace(row, setup=1) for row in _equal()]
    assert decide(rows, controls=("memory",), settings=3).supports(SCOPE, jobs=2)
    result = decide(rows + _direct(), controls=("memory",), capped_controls=["cheap"], settings=3)
    assert result.reasons == ("insufficient-net-gain/cheap",)
    assert not result.supports(SCOPE, jobs=2)
    assert set(result.effects) == {"original", "reinvest", "memory", "cheap", "unchanged"}
    assert all(effect["alpha"] == pytest.approx(0.05 / 15) for effect in result.effects.values())
    # Two jobs. Recursion nets 10 - 8 * .25 / 2 and the direct rule 9.5 - 2 * .25 / 2.
    assert result.effects["cheap"]["mean"] == -0.25
    assert result.effects["cheap"]["losses"] == result.streams == 3
    assert result.effects["unchanged"]["mean"] == 9


def test_real_fees_stress_and_protected_losses_still_apply():
    extra = _direct(other_cost=1, stress_cost=0.5)
    charged = decide(pilot() + extra, capped_controls=("cheap",))
    assert charged.effects["cheap"]["mean"] == 0.25
    assert charged.effects["cheap"]["stress"] == 0.5
    assert charged.supports(SCOPE, jobs=2)
    rows = [replace(r, stress_cost=1) if r.arm == "recursive" else r for r in pilot()]
    tie = decide(rows + extra, capped_controls=("cheap",))
    assert tie.effects["cheap"]["stress"] == 0
    assert tie.reasons == ("cost-risk/cheap",)
    assert charged.evidence_root != tie.evidence_root
    impaired = [replace(rows[0], violations=("a",)), *rows[1:], *extra]
    assert "protected-loss" in decide(impaired, capped_controls=("cheap",)).reasons


def test_budget_declaration_binds_even_at_full_spend_and_old_roots_survive():
    # Roots from the original v2 pilot and equal-effort extra control.
    assert decide(pilot(), settings=2, capped_controls=[]).evidence_root == (
        "6508bb700c27e11ad0ccd35b5c75973cc8ed7468272bf8273f07f1c9d017b64e"
    )
    rows = pilot() + _equal()
    exact = decide(rows, controls=("memory",))
    assert exact.evidence_root == "96705f7afb9a8efb042d72e10fde6014ea7f36c5cdcbd8ba5d0b47242dbb61af"
    names = ["memory"]
    capped = decide(rows, capped_controls=names)
    names.clear()
    assert exact.effects == capped.effects and exact.evidence_root != capped.evidence_root
    assert capped == decide(rows[::-1], capped_controls=("memory",))
    report = json.loads(json.dumps(capped.to_dict(), allow_nan=False))
    assert report["evidence_root"] == capped.evidence_root
    assert report["capped_controls"] == ["memory"]
    report["capped_controls"].clear()
    assert capped.capped_controls == ("memory",) and exact.capped_controls == ()


def test_each_stream_pays_its_own_bill_and_each_cap_is_bound_in_v3():
    rows = (
        pilot()
        + _equal()
        + [replace(row, evaluations=count) for row, count in zip(_direct(), (2, 4, 8), strict=True)]
    )
    one = decide(rows, controls=("memory",), capped_controls=("cheap",))
    two = decide(rows, capped_controls=("memory", "cheap"))
    # Same ordered arms, receipts and tests. Only the agreed cap on memory changed.
    assert one.effects == two.effects and one.evidence_root != two.evidence_root
    effect = two.effects["cheap"]
    assert effect["wins"] == effect["ties"] == effect["losses"] == 1
    assert effect["mean"] == pytest.approx((-0.25 + 0 + 0.5) / 3)
    assert "insufficient-net-gain/cheap" in two.reasons


def test_budget_classes_are_disjoint_and_all_streams_must_match():
    rows = pilot() + _direct()
    for names in (
        "cheap",
        {"cheap"},
        ("cheap", "cheap"),
        (" cheap",),
        ("recursive",),
        ("original",),
        ("reinvest",),
        ("unchanged",),
    ):
        with pytest.raises(ValueError):
            decide(rows, capped_controls=names)
    with pytest.raises(ValueError, match="duplicate"):
        decide(rows, controls=("cheap",), capped_controls=("cheap",))
    with pytest.raises(ValueError, match="match measured effort"):
        decide(rows, controls=("cheap",))
    for invalid in (
        rows[:-1],
        rows + rows[-1:],
        rows[1:],
        [*rows[:-1], replace(rows[-1], changes={"e": 9})],
    ):
        with pytest.raises(ValueError):
            decide(invalid, capped_controls=("cheap",))
    # A large unused allowance in two streams cannot cover another stream's excess.
    for update in (dict(evaluations=9), dict(evaluations=8, setup=1)):
        with pytest.raises(ValueError, match="capped controls"):
            decide([*rows[:-1], replace(rows[-1], **update)], capped_controls=("cheap",))
    for index in (1, 2):
        altered = rows.copy()
        altered[index] = replace(rows[index], evaluations=3)
        with pytest.raises(ValueError, match="match measured effort"):
            decide(altered, capped_controls=("cheap",))


def test_bad_direct_telemetry_cannot_supply_a_receipt():
    row = _direct()[0]
    for update in (
        dict(evaluations=1),
        dict(evaluations=True),
        dict(evaluations=2.5),
        dict(other_cost=-0.5),
        dict(stress_cost=float("inf")),
        dict(changes={"a": float("nan"), "b": 1}),
        dict(violations=("c",)),
    ):
        with pytest.raises(ValueError):
            replace(row, **update)


def test_ceiling_checks_the_direct_option_at_actual_spend():
    def option(cost, gain):
        return ReuseBounds(source="contract/v1", setup_cost=cost, net_per_job=gain)

    direct = {"original": option(0, 5.5), "reinvest": option(0, 7)}
    rows = pilot() + _direct()

    def check():
        bound = screen_reuse(scope=SCOPE, jobs=2, recursive=option(1, 9.5), alternatives=direct)
        return decide(rows, capped_controls=("cheap",), ceiling=bound)

    with pytest.raises(ValueError, match="ceiling"):
        check()
    direct["cheap"] = option(0, 9.25)
    assert check().reasons == ("ceiling/cheap", "insufficient-net-gain/cheap")
    direct["cheap"] = option(0, 8.5)
    assert check().reasons == ("outside-bounds/cheap", "insufficient-net-gain/cheap")


def _gains(values, margin):
    rows = [
        ReuseOutcome(SCOPE, stream, arm, dict.fromkeys(jobs, gain if arm == "recursive" else 0), 2)
        for (stream, jobs), gain in zip(ASSIGNMENTS.items(), values, strict=True)
        for arm in ("original", "reinvest", "recursive", "cheap")
    ]
    return assess_reuse(
        rows,
        scope=SCOPE,
        assignments=ASSIGNMENTS,
        price=0,
        minimum_net=margin,
        capped_controls=("cheap",),
    )


def test_large_common_gain_cannot_hide_stream_variation():
    base = 10**16
    ordinary = _gains([3, 4, 5], 2)
    shifted = _gains([base + 3, base + 4, base + 5], base + 2)
    assert shifted.reasons == ordinary.reasons
    assert "insufficient-net-gain/cheap" in shifted.reasons
    effect = shifted.effects["cheap"]
    assert effect["wins"] == 3 and effect["lower"] < base + 2
    assert float(Fraction(*effect["ratios"]["lower"]) - base) == pytest.approx(
        ordinary.effects["cheap"]["lower"]
    )


def test_finite_mean_despite_overflowing_sum_and_reject_unreportable_bounds():
    result = _gains([9e307] * 3, 0)
    assert result.supports(SCOPE, jobs=2)
    assert float(result.effects["unchanged"]["mean"]) == 9e307
    json.dumps(result.to_dict(), allow_nan=False)
    with pytest.raises(ValueError, match="finite"):
        _gains([-9e307, 0, 9e307], 0)
    with pytest.raises(ValueError, match="finite"):
        replace(_direct()[0], evaluations=10).value(9e307)
