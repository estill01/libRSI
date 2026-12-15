"""Replay the actual, sealed follow-up without access to the original application."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Literal

import pytest

from librsi.autonomous import ImpactPolicy, Result
from librsi.identity import digest
from librsi.tuning import Case, Route, prepare, verify_followup


def _cases(base):
    return [Case(i, i, group=f"buyer-{i // 2}") for i in range(base, base + 8)]


def _trial(calls, *, priced=True, shift=False):
    def lookup(x, *, strategy: Literal[10, 8, 1] = 10):
        calls.append(strategy)
        return x + int(shift and strategy == 1 and x == 44)

    return prepare(
        lookup,
        _cases(0),
        qualification=_cases(8),
        objective="minimize reads",
        measure=lambda value, case: {"reads": 2 if value < 0 else calls[-1]},
        impact=ImpactPolicy(
            uses=100,
            value_per_unit=1,
            compute_unit_cost=0.5,
            setup_cost=2,
            controls={"directory": {"strategy": 8}},
        )
        if priced
        else None,
        verification=_cases(16) if priced else None,
    )


@pytest.fixture(scope="module")
def paid():
    calls: list[int] = []
    trial = _trial(calls)
    prior = trial.run()
    check = trial.prepare_followup(
        {"ordinary": _cases(32), "changed": _cases(40)},
        mode="batch",
        extra_cost=4,
        retain_measurements=True,
    )
    return prior.result, check.plan, check.run(), calls


def _seal(row):
    row.pop("root")
    row["root"] = digest(row)


def _rebind(plan, report):
    """Recompute the envelopes too, to exercise the semantic checks."""
    evidence = report["evidence"]
    body = {k: v for k, v in plan.items() if k not in ("root", "evidence_root")}
    family = {**plan["controls"], "candidate": plan["candidate"]}
    evidence["seals"]["followup"] = [
        digest(body),
        *sorted(digest([k, v]) for k, v in family.items()),
    ]
    initial = dict(evidence, exposures=[])
    _seal(initial)
    _seal(evidence)
    plan["evidence_root"] = digest(initial)
    _seal(plan)
    report["plan_root"] = plan["root"]
    report["observed_root"] = digest([plan["root"], report["measurements"]])
    _seal(report)


def test_verify_paid_followup_json_offline_with_separate_root(paid):
    source, plan, report, calls = paid
    before = list(calls)
    assert report["accepted"] and not report["deployment_authorized"]
    assert report["costs"]["total"] == len(calls) / 2 + 2 + 4
    assert report["lookups"] == 8 and report["resource_usage"]["compute_units"] == 48
    assert report["panels"]["ordinary"]["directory"]["comparison"]["metrics"]["reads"]["n"] == 4
    saved = json.dumps([source.to_dict(), plan.to_dict(), report.to_dict()])
    prior, design, receipt = json.loads(saved)
    verify_followup(Result.from_dict(prior), design, receipt, expected_root=report["root"])
    assert calls == before and source.active == {"strategy": 10}
    # Timing is a host observation. Internal arithmetic alone cannot detect a
    # complete replacement of the record when this clock isn't priced.
    receipt["advice_ns"] += 1
    _seal(receipt)
    verify_followup(source, plan, receipt)
    with pytest.raises(ValueError, match="trusted report root"):
        verify_followup(source, plan, receipt, expected_root=report["root"])
    with pytest.raises(ValueError, match="source"):
        verify_followup(replace(source, run_id="another"), plan, report)


def _independent(x):
    return -x


def test_equal_rounded_large_means_preserve_exact_matched_gain():
    attempts = []

    def query(x, *, blocks: Literal[16, 1] = 16):
        attempts.append(blocks)
        return x

    trial = prepare(
        query,
        _cases(0),
        qualification=_cases(8),
        objective="minimize work",
        measure=lambda value, case: {"work": 2**60 + attempts[-1] + value % 2},
    )
    source = trial.run().result
    metric = source.improvements["qualification"]["metrics"]["work"]
    assert metric["baseline"] == metric["candidate"] and metric["lower"] == 15
    check = trial.prepare_followup(
        _cases(24),
        retain_measurements=True,
        impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=1),
    )
    report = check.run()
    assert report["accepted"]
    verify_followup(source, check.plan, report)


def test_reprice_unpriced_source_and_replay_hold_including_fractional_debits():
    calls: list[int] = []
    trial = _trial(calls, priced=False, shift=True)
    source = trial.run().result
    policy = ImpactPolicy(
        uses=100, value_per_unit=1, compute_unit_cost=1e-22, cost_per_second=1, setup_cost=2
    )
    study = trial.prepare_followup(
        _cases(40),
        impact=policy,
        controls={"fixed": {"strategy": 8}, "direct": _independent},
        retain_measurements=True,
        extra_cost=1,
        host_seconds=10,
    )
    report = study.run()
    assert study.plan["prior_cost"] == 11 and study.plan["prior_ratio"]
    assert (
        not report["accepted"] and report["measurements"]["candidate"][4]["matches_reference"] == 0
    )
    assert {r["reason"] for r in report["reasons"]} >= {"constraint"}
    assert report["panels"]["all"]["direct"]["control_violations"] == ("matches_reference",)
    verify_followup(source, study.plan, report)
    plan, receipt = study.plan.to_dict(), report.to_dict()
    plan["prior_ratio"][0] += 1
    _rebind(plan, receipt)
    with pytest.raises(ValueError, match="prior invoice"):
        verify_followup(source, plan, receipt)
    for field, forged in (("accepted", True), ("cost_ratios", {}), ("reasons", [])):
        changed = dict(report.to_dict(), **{field: forged})
        _seal(changed)
        with pytest.raises(ValueError):
            verify_followup(source, study.plan, changed)


def test_named_route_replays_both_served_branches_and_adverse_direct_comparison():
    work = []

    def fetch(region, count, *, method: Literal["single", "bulk"] = "single"):
        work.append(20 if method == "single" else (40 if count < 5 else 2))
        return region

    def requests(first, sizes=(2, 10)):
        return [
            Case.call((site, n), expected=site, group=f"site-{site}")
            for site in range(first, first + 4)
            for n in sizes
        ]

    trial = prepare(
        fetch,
        requests(0),
        qualification=requests(4),
        verification=requests(8),
        route=Route("count", kind="integer"),
        impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=1),
        objective="minimize work",
        measure=lambda value, case: {"work": work[-1]},
    )
    source = trial.run().result
    check = trial.prepare_followup(
        {"routine": requests(12), "burst": requests(16, (10, 30))},
        mode="batch",
        controls={"direct": {"method": "bulk"}},
        retain_measurements=True,
    )
    report = check.run()
    assert not report["accepted"] and report["costs"]["total"] == len(work)
    assert report["settings"] == {digest({"method": k}): 8 for k in ("single", "bulk")}
    assert {reason["panel"] for reason in report["reasons"]} == {"burst"}
    burst = report["panels"]["burst"]["direct"]["comparison"]["metrics"]["work"]
    assert burst["upper"] == -9
    verify_followup(source, check.plan, report, expected_root=report["root"])
    changed = report.to_dict()
    changed["panels"].pop("burst")
    _seal(changed)
    with pytest.raises(ValueError):
        verify_followup(source, check.plan, changed)


def test_followup_verifier_requires_completed_and_retained(paid):
    source, plan, report, _ = paid
    for field, value in (("state", "aborted"), ("deployment_authorized", True)):
        receipt = dict(report.to_dict(), **{field: value})
        _seal(receipt)
        with pytest.raises(ValueError):
            verify_followup(source, plan, receipt)
    trial = _trial([])
    original = trial.run()
    check = trial.prepare_followup(_cases(24))
    with pytest.raises(ValueError, match="retained"):
        verify_followup(original.result, check.plan, check.run())
    with pytest.raises(ValueError, match="retained"):
        verify_followup(source, plan, {k: v for k, v in report.items() if k != "measurements"})


@pytest.mark.parametrize(
    "change",
    [
        "observations",
        "projection",
        "exposure",
        "meter",
        "lookups",
        "settings",
        "regressions",
        "baseline",
        "invoice",
        "constraint",
    ],
)
def test_rejects_changed_report_even_with_recomputed_hashes(paid, change):
    source, plan, report, _ = paid
    row = report.to_dict()
    if change == "observations":
        row["measurements"]["candidate"][0]["reads"] = 25.0
        row["observed_root"] = digest([plan["root"], row["measurements"]])
    elif change == "projection":
        row["panels"]["changed"]["directory"]["projection"]["lower"] += 1
    elif change == "exposure":
        row["evidence"]["exposures"][0]["recipient"] = "someone-else"
        _seal(row["evidence"])
    elif change == "meter":
        row["resource_usage"]["compute_units"] -= 1
    elif change == "lookups":
        row["lookups"] -= 1
    elif change == "settings":
        row["settings"] = {digest({"strategy": 8}): 16}
    elif change == "regressions":
        row["regressions"]["candidate"] = False
    elif change == "baseline":
        row["active"] = source.best_candidate
    elif change == "invoice":
        row["costs"]["prior"] -= 2
        row["costs"]["total"] -= 2
    else:
        row["measurements"]["candidate"][0]["matches_reference"] = 0.0
        row["observed_root"] = digest([plan["root"], row["measurements"]])
    _seal(row)
    with pytest.raises(ValueError):
        verify_followup(source, plan, row)


@pytest.mark.parametrize(
    "change", ["prices", "policy_control", "prior", "groups", "earlier", "dependent"]
)
def test_rejects_resealed_followup_that_conflicts_with_source_or_panel_design(paid, change):
    source, original, receipt, _ = paid
    plan, report = original.to_dict(), receipt.to_dict()
    groups = report["evidence"]["splits"]["followup"]["families"]
    if change == "prices":
        plan["policy"]["compute_unit_cost"] = 0
    elif change == "policy_control":
        plan["controls"]["directory"]["setting"] = {"strategy": 1}
    elif change == "prior":
        plan["prior_cost"] -= 1
    elif change == "groups":
        plan["groups"] += 1
    elif change == "earlier":
        earlier = source.evidence["splits"]["development"]["families"][0]
        groups[:2] = [earlier, earlier]
    else:
        groups[0], groups[8] = groups[8], groups[0]
    _rebind(plan, report)
    with pytest.raises(ValueError):
        verify_followup(source, plan, report)
