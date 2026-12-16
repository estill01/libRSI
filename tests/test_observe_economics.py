"""A host should know when direct search wins without disclosing a case roster."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction

import pytest

from librsi.observatory import Context, record_reuse, verify_reuse
from librsi.observatory._report_evidence import event
from librsi.observatory.contracts import digest
from librsi.reuse import ReuseOutcome, assess_reuse
from tests import test_reuse_ceiling as ceilings
from tests.test_reuse_decision import ASSIGNMENTS, SCOPE, decide, pilot
from tests.test_reuse_direct import _direct

BASE = dict(
    panel="Next batch",
    unit="points",
    valuation="1 per match, 0.25 per evaluation.",
    scope=SCOPE,
    assignments=ASSIGNMENTS,
    price=0.25,
)
EXTRA = "index/private/archive"


def _record(tmp_path, rows, **terms):
    events = []
    ctx = Context("live", tmp_path, events.append, lambda: None)
    actual = record_reuse(ctx, rows, **terms)
    assert len(events) == 1
    item = events[0]
    assert item["usage"] == terms.pop("usage", {})
    data = json.loads(json.dumps(item["evidence"]))
    verify_reuse(data, rows[::-1], **terms)
    return actual, data, "\n".join(event(dict(plan=dict(key="host"), mode="live"), item))


def _large_panel(learned: int, control: int) -> list[ReuseOutcome]:
    return [
        ReuseOutcome(SCOPE, stream, arm, dict.fromkeys(jobs, gross), 2)
        for stream, jobs in ASSIGNMENTS.items()
        for arm, gross in (("recursive", learned), ("original", control), ("reinvest", control))
    ]


def test_rounded_bills_recover_the_full_unit_advantage_and_verify_old_receipts(tmp_path):
    terms = {
        **BASE,
        "price": 0.125,
        "valuation": "Measured batches. One eighth of a point per evaluation.",
    }
    base = 2**53
    rows = _large_panel(base + 1, base)
    detailed, data, text = _record(tmp_path, rows, **terms)
    original = assess_reuse(rows, scope=SCOPE, assignments=ASSIGNMENTS, price=0.125)
    public = detailed.to_dict()
    account = public.pop("accounting")
    assert original.to_dict() == public
    assert account["arms"]["recursive"]["ratios"]["net"] == [base * 8 + 7, 8]
    assert data["supported"] and data["stress_applied"] is False
    assert data["schema"] == "librsi.reuse-comparison/v2"
    assert not data["stress_intervals"] and "No surcharges were supplied" in text
    learned, baseline, direct, unchanged = data["arms"]
    assert learned["bill"]["net"] == baseline["bill"]["net"] == direct["bill"]["net"] == base
    for field in ("net", "stress_net"):
        actual = Fraction(*map(int, learned["bill"]["ratios"][field]))
        assert actual == base + Fraction(7, 8)
        for other in (baseline, direct):
            reference = Fraction(*map(int, other["bill"]["ratios"][field]))
            assert actual - reference == other["estimate"]["mean"] == 1
    assert unchanged["ratios"]["stress_mean"] == unchanged["estimate"]["ratios"]["mean"]
    for field in ("net", "mean", "lower", "upper", "stress mean"):
        assert f"Rounded {field}  Exact ratio {base * 8 + 7}/8" in text
    assert f"Rounded stress net  Exact ratio {base * 8 - 1}/8" in text
    changed = deepcopy(data)
    del changed["arms"][0]["bill"]["ratios"]["net"]
    with pytest.raises(ValueError, match="differs"):
        verify_reuse(changed, rows, **terms)

    # Fingerprint from the original projection at 0a9adfe. It already
    # contained interval ratios, but no companion bills or surcharge flag.
    prior = deepcopy(data)
    del prior["stress_applied"]
    for arm in prior["arms"]:
        arm.get("bill", {}).pop("ratios", None)
        arm.pop("ratios", None)
    item = dict(kind="experiment", source="librsi.reuse.assess_reuse", evidence=prior)
    run = dict(mode="live", plan=dict(key="host"))
    assert "Incomplete reuse assessment" in "\n".join(event(run, item))
    with pytest.raises(ValueError, match="differs"):
        verify_reuse(prior, rows, **terms)
    prior["schema"] = "librsi.reuse-comparison/v1"
    assert digest(prior) == "d3180f91ecb9e82e28f3bcd477c508b5cb3a38b52921cb80381678b99bbbe797"
    verify_reuse(prior, rows, **terms)
    assert "Older receipt" in "\n".join(event(run, item))
    assert not event(run, dict(item, source="other"))
    prior["arms"][0]["bill"]["net"] = base - 1
    with pytest.raises(ValueError, match="differs"):
        verify_reuse(prior, rows, **terms)


def test_free_limits_can_round_to_the_same_margin_on_opposite_sides(tmp_path):
    margin = 2**53
    rows = _large_panel(margin, 0) + _direct(EXTRA, gain=1, setup=0, counts=(0, 0), other_cost=1.75)
    terms = dict(
        BASE,
        price=0.125,
        valuation="Measured batches. One eighth of a point per evaluation.",
        minimum_net=margin,
        direct_controls=(EXTRA,),
        public_arms={EXTRA: "Fixed"},
    )
    decision, data, text = _record(tmp_path, rows, **terms)
    assert data["stress_intervals"] and not data["stress_applied"] and data["comparisons"] == 8
    assert not data["supported"]
    _, baseline, _, fixed, unchanged = data["arms"]
    assert (
        baseline["upper_if_free"] == fixed["upper_if_free"] == unchanged["upper_if_free"] == margin
    )
    assert not baseline["price_blocker"] and fixed["price_blocker"] and unchanged["price_blocker"]
    for arm, direction in ((baseline, 1), (fixed, -1)):
        numerator = 8 * margin + direction
        assert arm["ratios"]["upper_if_free"] == [str(numerator), "8"]
        assert f"Rounded upper if free  Exact ratio {numerator}/8" in text
    assert decision.accounting["zero_cost"]["ratios"][EXTRA] == (8 * margin - 1, 8)
    assert "ratios" not in unchanged
    assert fixed["stress_estimate"]["ratios"]["mean"] == [str(4 * margin - 1), "4"]
    assert EXTRA not in text + json.dumps(data)
    fixed["ratios"]["upper_if_free"] = baseline["ratios"]["upper_if_free"]
    with pytest.raises(ValueError, match="differs"):
        verify_reuse(data, rows, **terms)


def test_matched_charges_and_exact_held_controls_are_public_but_identities_stay_local(tmp_path):
    rows = pilot() + _direct(EXTRA, gain=11, other_cost=0.5, stress_cost=0.5)
    terms = dict(**BASE, public_arms={EXTRA: "Local table"}, direct_controls=(EXTRA,), settings=3)
    decision, data, text = _record(tmp_path, rows, usage={"reads": 1}, **terms)
    assert (
        decision.evidence_root == decide(rows, direct_controls=(EXTRA,), settings=3).evidence_root
    )
    assert not data["supported"] and data["total_jobs"] == 6 and data["comparisons"] == 24
    assert data["stress_applied"] is True
    assert text.count("No surcharges for this comparison") == 3
    recursive, original, reinvest, direct, unchanged = data["arms"]
    assert original["same_charges"] and reinvest["same_charges"] and unchanged["same_charges"]
    assert "same_charges" not in direct
    assert recursive["bill"]["net"] == 10 - 24 * 0.25 / 6
    assert original["estimate"]["mean"] == 3.5 and reinvest["estimate"]["wins"] == 3
    assert direct["zero_call_jobs"] == 3 and direct["bill"]["setup"] == 6
    assert direct["bill"]["cost"] == (12 * 0.25 + 3 * 0.5) / 6
    assert direct["bill"]["stress_cost"] == 1
    assert direct["estimate"]["lower"] == direct["estimate"]["upper"] == 9 - (11 - 0.75)
    assert direct["stress_estimate"]["alpha"] == pytest.approx(0.05 / 24)
    assert direct["stress_estimate"]["mean"] == -1
    assert direct["upper_if_free"] == 0 and direct["price_blocker"]
    assert direct["holds"] == ["insufficient-net-gain"]
    assert unchanged["estimate"]["mean"] == 9 and "bill" not in unchanged
    assert "zero call jobs 3" in text and "Held by  insufficient-net-gain" in text
    assert data["evidence_root"] in text and data["price_root"] in text
    for word in (SCOPE, EXTRA, *ASSIGNMENTS, '"a"', '"b"', "job_evaluations", "deltas"):
        assert word not in json.dumps(data) + text

    changed = deepcopy(data)
    changed["arms"][3]["estimate"]["mean"] = 77
    with pytest.raises(ValueError, match="differs"):
        verify_reuse(changed, rows, **terms)
    for change in (
        dict(price=0.26),
        dict(panel="Renamed"),
        dict(public_arms={EXTRA: "Reinterpreted"}),
        dict(unit="ms"),
        dict(settings=2),
        dict(minimum_net=0.1),
    ):
        with pytest.raises(ValueError, match="differs"):
            verify_reuse(data, rows, **{**terms, **change})
    with pytest.raises(ValueError, match="differs"):
        verify_reuse(data, [replace(rows[0], setup=4, other_cost=1), *rows[1:]], **terms)
    with pytest.raises(ValueError, match="differs"):
        verify_reuse(data, [replace(x, scope="other") for x in rows], **{**terms, "scope": "other"})


def test_hold_and_support_are_specific_to_the_policy_version_and_protected_cases(tmp_path):
    rows = pilot()
    decision, data, _ = _record(tmp_path, rows, **BASE)
    assert data["supported"] and decision.supports(SCOPE, jobs=2)
    assert data["comparisons"] == 3 and not data["stress_intervals"]
    assert all("stress_estimate" not in a for a in data["arms"])
    _, held, text = _record(tmp_path, [replace(rows[0], violations=("a",)), *rows[1:]], **BASE)
    assert not held["supported"] and held["violations"] == held["arms"][0]["violations"] == 1
    assert "violations 1" in text and '"a"' not in json.dumps(held)
    stress = [replace(x, stress_cost=4) if x.arm == "recursive" else x for x in rows]
    _, held, _ = _record(tmp_path, stress, **BASE)
    assert held["arms"][2]["holds"] == ["cost-risk"] and held["arms"][2]["stress_mean"] == 0
    extra = [replace(x, arm=EXTRA, evaluations=2) for x in rows if x.arm == "original"]
    _, capped, _ = _record(
        tmp_path, rows + extra, **BASE, capped_controls=(EXTRA,), public_arms={EXTRA: "Prior"}
    )
    assert (
        capped["arms"][3]["role"] == "capped"
        and capped["comparisons"] == 4
        and not capped["stress_intervals"]
    )


def test_planning_ceiling_is_distinct_from_the_exploratory_price_check(tmp_path):
    ceiling = ceilings._screen(recursive=ceilings.option(4, 9))
    terms = {**BASE, "scope": ceilings.SCOPE, "assignments": ceilings.ROSTER, "ceiling": ceiling}
    _, data, text = _record(tmp_path, ceilings._pilot(), **terms)
    assert not data["supported"] and data["ceiling_root"] == ceiling.evidence_root
    assert data["arms"][0]["holds"] == ["outside-bounds"]
    assert "ceiling" in data["arms"][2]["holds"] and not data["arms"][2]["price_blocker"]
    assert ceiling.evidence_root in text and "planning-receipt" not in text


def test_reject_partial_approval_and_oversized_atomic_event(tmp_path):
    ctx = Context("live", tmp_path, lambda _: pytest.fail("published"), lambda: None)
    rows = pilot() + _direct(EXTRA)
    for labels in (
        {},
        {EXTRA: " "},
        {EXTRA: "original  SEARCH"},
        {EXTRA: "table", "other": "more"},
    ):
        with pytest.raises(ValueError):
            record_reuse(ctx, rows, **BASE, direct_controls=(EXTRA,), public_arms=labels)

    extra = {f"extra-{n}": f"alternative {n}" for n in range(45)}
    with pytest.raises(ValueError, match="16 KiB"):
        record_reuse(
            ctx,
            pilot() + [x for name in extra for x in _direct(name)],
            **BASE,
            direct_controls=tuple(extra),
            public_arms=extra,
        )


def test_generated_packets_preserve_the_pilots_after_restart_and_in_prefixes(tmp_path):
    from docs.implementation.operations.recursion import packet_pilot
    from examples import reuse_observer
    from librsi.observatory import Observatory
    from librsi.observatory.reports import report

    path = tmp_path / "packets.json"
    sample = packet_pilot.sample()
    path.write_text(json.dumps(sample))
    panels, binding = reuse_observer.read(path)
    root = tmp_path / "journal"
    with Observatory(root) as station:
        run_id = station.submit(
            reuse_observer.application(panels), submission="packets", binding=binding
        )
        run = station.wait(run_id, timeout=10)
    reuse_observer.check(run, panels)
    assert run["outcome"]["decision"] == "hold" and run["usage"] == {
        "assessments": 2,
        "evaluations": 0,
        "model_calls": 0,
    }
    first, second = [e for e in run["events"] if e["kind"] == "experiment"]
    assert first["evidence"]["violations"] == 0 and second["evidence"]["violations"] == 48
    assert second["evidence"]["arms"][-1]["price_blocker"]
    assert "channel-" not in json.dumps(run) and "device-" not in report(run)
    for raw, item in zip(sample, (first, second), strict=True):
        # All arms draw from the same 48 future packets. Calculate each bill
        # directly from the raw archive without assess_reuse or its helpers.
        expected = []
        for name in ("recursive", "original", "reinvest", packet_pilot.FIXED):
            records = [r for r in raw["outcomes"] if r["arm"] == name]
            gain = sum(sum(r["changes"].values()) for r in records) / 48
            work = sum(r["evaluations"] for r in records) / 48
            expected.append((gain - 2 * work, gain - 6 * work))
        trial = item["evidence"]["arms"]
        assert trial[0]["bill"]["evaluations"] == 96 and trial[0]["bill"]["setup"] == 48
        for i, (net, adverse) in enumerate(expected):
            assert trial[i]["bill"]["net"] == pytest.approx(net)
            assert trial[i]["bill"]["stress_net"] == pytest.approx(adverse)
            if i:
                assert trial[i]["estimate"]["mean"] == pytest.approx(expected[0][0] - net)
                assert trial[i]["stress_mean"] == pytest.approx(expected[0][1] - adverse)
    with Observatory(root, readonly=True) as reader:
        earlier = reader.read(run_id, through=first["seq"])
        assert earlier["outcome"] is None and earlier["usage"]["assessments"] == 1
        assert first["evidence"]["evidence_root"] in report(earlier)
        for text in ("Uncorrelated bytes", second["evidence"]["evidence_root"]):
            assert text not in report(earlier) and text not in json.dumps(earlier)
        reuse_observer.check(reader.read(run_id), panels)
    altered = deepcopy(run)
    altered["outcome"]["decision"] = "review"
    with pytest.raises(ValueError, match="host decision"):
        reuse_observer.check(altered, panels)


def test_host_file_refuses_changed_precision_and_unbudgeted_looks(tmp_path):
    from examples.reuse_observer import read

    path = tmp_path / "terms.json"
    for bad in (
        '[{"price": 0, "price": 7}]',
        "[0.1000000000000000001]",
        "[NaN]",
        "[Infinity]",
        '[{"terms": {"usage":{}}, "outcomes":[]}]',
        json.dumps([{"terms": BASE, "outcomes": []}] * 2),
    ):
        path.write_text(bad)
        with pytest.raises(ValueError):
            read(path)
