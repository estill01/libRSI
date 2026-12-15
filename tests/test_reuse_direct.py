"""Direct investment may replace some or all per-job searches."""

import json
from dataclasses import replace

import pytest

from librsi.reuse import ReuseBounds, ReuseOutcome, screen_reuse
from tests.test_reuse_decision import ASSIGNMENTS, SCOPE, decide, pilot


def _direct(name="index", *, gain=9, setup=2, counts=(0, 2), **fees):
    return [
        ReuseOutcome(
            SCOPE,
            stream,
            name,
            dict.fromkeys(jobs, gain),
            setup + sum(counts),
            setup=setup,
            job_evaluations=dict(zip(jobs, counts, strict=True)),
            **fees,
        )
        for stream, jobs in ASSIGNMENTS.items()
    ]


def test_zero_call_rule_can_reverse_the_decision_after_charging_acquisition_and_operations():
    rows = pilot() + _direct(other_cost=0.5, stress_cost=0.5)
    registered = {"direct_controls": ("index",)}
    first = decide(rows, **registered)
    assert first.supports(SCOPE, jobs=2)
    # Recursion nets 9. The index nets 9 - (4 * 0.25 + 0.5) / 2 = 8.25.
    assert first.effects["index"]["mean"] == 0.75
    assert first.effects["index"]["stress_effect"]["lower"] == 1
    fixed = _direct("fixed", gain=9.25, setup=0, counts=(0, 0))
    decision = decide(rows + fixed, direct_controls=("index", "fixed"))
    assert not decision.supports(SCOPE, jobs=2)
    assert decision.reasons == ("insufficient-net-gain/fixed",)
    assert decision.effects["fixed"]["mean"] == -0.25
    assert decision.effects["fixed"]["losses"] == len(ASSIGNMENTS)
    # Four historical evaluations make the same rule less competitive.
    acquired = _direct("fixed", gain=9.25, setup=4, counts=(0, 0))
    paid = decide(rows + acquired, direct_controls=("index", "fixed"))
    assert paid.effects["fixed"]["mean"] == 0.25
    assert paid.evidence_root != decision.evidence_root


def test_both_scenarios_are_reserved_even_with_zero_stress_and_mixed_controls():
    extras = [
        replace(r, arm="memory", setup=1) if r.arm == "reinvest" else replace(r, arm="cheap")
        for r in pilot()
        if r.arm != "recursive"
    ]
    rows = pilot() + extras + _direct()
    terms = dict(
        controls=("memory",), capped_controls=("cheap",), direct_controls=("index",), settings=2
    )
    result = decide(rows, **terms)
    assert result.supports(SCOPE, jobs=2)
    assert set(result.effects) == {"memory", "cheap", "index", "original", "reinvest", "unchanged"}
    for effect in result.effects.values():
        stress = effect["stress_effect"]
        assert stress["alpha"] == effect["alpha"] == pytest.approx(0.05 / (6 * 2 * 2))
        assert stress["n"] == effect["n"] == len(ASSIGNMENTS)
        assert stress["lower"] == effect["lower"]
    # Every stressed mean is favorable. The dispersion still vetoes support.
    rows[0] = replace(rows[0], stress_cost=2)
    rows[-1] = replace(rows[-1], stress_cost=6)
    adverse = decide(rows, **terms)
    assert all(row["stress"] > 0 for row in adverse.effects.values())
    assert not adverse.supports(SCOPE, jobs=2)
    assert adverse.effects["index"]["stress_effect"]["lower"] < 0
    assert "cost-risk/index" in adverse.reasons
    for name in ("reinvest", "memory", "cheap", "original"):
        assert "cost-risk/" + name in adverse.reasons
    # A larger surcharge also fails against doing nothing.
    rows[0] = replace(rows[0], stress_cost=8, violations=("a",))
    vetoed = decide(rows, **terms)
    assert set(vetoed.reasons) == {"protected-loss", *("cost-risk/" + k for k in result.effects)}


def test_decimal_stress_tie_blocks_direct_control_comparison():
    rows = [replace(r, stress_cost=0.4) if r.arm == "recursive" else r for r in pilot()]
    fixed = _direct("fixed", gain=8.9, setup=0, counts=(0, 0), other_cost=0.2)
    decision = decide(rows + fixed, direct_controls=("fixed",))
    assert decision.effects["fixed"]["lower"] == 0.2
    assert decision.effects["fixed"]["stress_effect"]["lower"] == 0
    assert decision.reasons == ("cost-risk/fixed",)
    cheaper = _direct("fixed", gain=8.8, setup=0, counts=(0, 0), other_cost=0.2)
    margin = decide(rows + cheaper, direct_controls=("fixed",), minimum_net=0.1)
    assert margin.effects["fixed"]["stress_effect"]["lower"] == 0.1
    assert margin.reasons == ("cost-risk/fixed",)


def test_mixed_direct_receipts_are_frozen_and_only_aggregate_results_leave_the_decision():
    rows = pilot() + _direct()
    receipt = {"a": 0, "b": 2}
    rows[-3] = replace(rows[-3], job_evaluations=receipt)
    names = ["index"]
    decision = decide(rows, direct_controls=names)
    names.clear()
    receipt.update(a=1, b=1)
    # SHA-256 of the independently serialized v4 roster, terms and sorted receipts.
    assert (
        decision.evidence_root == "a8e1f5511e4f0a0ffcbb8fc74fac7dc7717867f6c3b64a59f140349bc800c3de"
    )
    assert rows[-3].job_evaluations == {"a": 0, "b": 2}
    assert decision == decide(rows[::-1], direct_controls=("index",))
    swapped = [*rows[:-3], replace(rows[-3], job_evaluations=receipt), *rows[-2:]]
    other = decide(swapped, direct_controls=("index",))
    assert other.effects == decision.effects and other.evidence_root != decision.evidence_root
    report = json.loads(json.dumps(decision.to_dict(), allow_nan=False))
    assert report["direct_controls"] == ["index"]
    for key in ("north", "south", "west", "a", "b", "deltas", "job_evaluations", "changes"):
        assert json.dumps(key) not in json.dumps(report)
    report["direct_controls"].clear()
    report["effects"]["index"]["stress_effect"].clear()
    assert decision.direct_controls == ("index",)
    assert decision.effects["index"]["stress_effect"]["lower"] == 0.5


def test_counts_must_be_explicit_exact_and_reconcile_to_the_stream_invoice():
    row = _direct()[0]
    for invalid in (
        {"a": 2},
        {"a": 0, "other": 2},
        {"a": 0, "b": 2, "extra": 0},
        {"a": True, "b": 1},
        {"a": 0, "b": 2.0},
        {"a": -1, "b": 3},
        {"a": 0, "b": 4},
        [("a", 0), ("b", 2)],
    ):
        with pytest.raises(ValueError):
            replace(row, job_evaluations=invalid)
    with pytest.raises(ValueError):
        replace(row, setup=-1)
    with pytest.raises(ValueError):
        replace(row, evaluations=True)
    with pytest.raises(ValueError):
        replace(row, evaluations=2**53, setup=0, job_evaluations={"a": 2**53, "b": 1})


def test_setup_and_job_calls_share_one_lifetime_cap_without_borrowing_or_reclassification():
    base = pilot()
    rules = _direct(setup=0, counts=(0, 0))
    terms = {"direct_controls": ("index",)}
    full = replace(rules[0], setup=8, evaluations=8)
    # A full setup invoice is admissible. The two streams that paid nothing
    # tie recursion and cannot support a claim of a reliable gain.
    outcome = decide(base + [full, *rules[1:]], **terms)
    assert outcome.effects["index"]["wins"] == 1 and outcome.effects["index"]["ties"] == 2
    assert outcome.reasons == ("insufficient-net-gain/index",)
    for setup, count in ((9, 0), (8, 1), (0, 9)):
        over = replace(
            full, setup=setup, evaluations=setup + count, job_evaluations={"a": 0, "b": count}
        )
        with pytest.raises(ValueError, match="exceed"):
            decide(base + [over, *rules[1:]], **terms)
    for missing in (base + rules[:-1], base + rules + rules[:1], [*base[1:], *rules]):
        with pytest.raises(ValueError):
            decide(missing, **terms)
    for declaration in ("index", {"index"}, ("index", "index"), ("unchanged",), ("original",)):
        with pytest.raises(ValueError):
            decide(base + rules, direct_controls=declaration)
    for old_kind in ("controls", "capped_controls"):
        with pytest.raises(ValueError, match="duplicate"):
            decide(base + rules, **terms, **{old_kind: ("index",)})
        with pytest.raises(ValueError, match="job_evaluations"):
            decide(base + rules, **{old_kind: ("index",)})
    with pytest.raises(ValueError, match="job_evaluations"):
        decide(base + [replace(r, job_evaluations=None) for r in _direct()], **terms)
    for arm in ("recursive", "original", "reinvest"):
        with pytest.raises(ValueError, match="only direct"):
            replace(full, arm=arm)
    # An equal total cannot exempt the old arms from their setup rules.
    for index in (1, 2):
        altered = base.copy()
        altered[index] = replace(base[index], setup=1)
        with pytest.raises(ValueError, match="match measured effort"):
            decide(altered + rules, **terms)


def test_preflight_requires_every_new_control_and_checks_its_actual_setup_cost():
    def bounds(fixed, recurring):
        return ReuseBounds(source="invoice/v1", setup_cost=fixed, net_per_job=recurring)

    alternatives = {"original": bounds(0, 5.5), "reinvest": bounds(0, 7)}

    def run():
        ceiling = screen_reuse(
            scope=SCOPE, jobs=2, recursive=bounds(1, 9.5), alternatives=alternatives
        )
        return decide(pilot() + _direct(), direct_controls=("index",), ceiling=ceiling)

    with pytest.raises(ValueError, match="ceiling"):
        run()
    alternatives["index"] = bounds(0.5, 8.75)
    assert run().supports(SCOPE, jobs=2)
    # Same net value but the paid setup cannot be recast as an operating cost.
    alternatives["index"] = bounds(0, 8.5)
    assert run().reasons == ("outside-bounds/index",)
    alternatives["index"] = bounds(0.5, 9.25)
    assert "ceiling/index" in run().reasons


def test_v2_and_v3_keep_the_original_evidence_and_stress_mean_screen():
    plain = decide(pilot(), settings=2, direct_controls=[])
    assert plain.evidence_root == "6508bb700c27e11ad0ccd35b5c75973cc8ed7468272bf8273f07f1c9d017b64e"
    extra = [
        ReuseOutcome(SCOPE, s, "cheaper", dict.fromkeys(j, 9.5), 2) for s, j in ASSIGNMENTS.items()
    ]
    capped = decide(pilot() + extra, settings=2, capped_controls=("cheaper",))
    assert (
        capped.evidence_root == "51498e9434172988686e0c4687e8ad4287f72742048f810744bf91dddeb20000"
    )
    for result in (plain, capped):
        assert "direct_controls" not in result.to_dict()
        assert all("stress_effect" not in row for row in result.effects.values())
    old = pilot()
    old[0] = replace(old[0], stress_cost=2)
    assert decide(old).supports(SCOPE, jobs=2)
