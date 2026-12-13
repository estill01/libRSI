"""Verify the held-out reports directly from the recorded trials and observations."""

from __future__ import annotations

from statistics import fmean

import pytest

from examples import recursive_selector, search_portfolio
from librsi.autonomous import RSI
from librsi.experimental import paired_effect
from librsi.identity import digest
from librsi.resources import Budget, Ledger


def test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms():
    report = search_portfolio.compare()
    summary = report["summary"]
    assert set(report["arms"]) == {*search_portfolio.FIXED, "adaptive", "transferred"}
    assert digest(report["selector"]) == summary["revision"]
    assert report["selector"]["programs"]
    for name, records in report["arms"].items():
        training, unseen = records["development"], records["held_out"]
        assert [r["id"] for r in unseen] == list(search_portfolio.HELD_OUT)
        assert set(r["id"] for r in training).isdisjoint(search_portfolio.HELD_OUT)
        assert sum(r["cost"] for r in (*training, *unseen)) == search_portfolio.ALLOWANCE
        assert summary[name]["development_evaluations"] == sum(r["cost"] for r in training)
        assert bool(training) == (name == "transferred")
        for row in unseen:
            assert row["cost"] == len(row["trials"]) + 1
            assert row["score"] == max([row["initial"], *(t["scores"][0] for t in row["trials"])])
        assert summary[name]["mean_score"] == fmean(row["score"] for row in unseen)
    pairs = summary["comparisons"]
    for caption, effect in pairs.items():
        left, right = caption.split(" over ")
        changes = [
            a["score"] - b["score"]
            for a, b in zip(
                report["arms"][left]["held_out"], report["arms"][right]["held_out"], strict=True
            )
        ]
        assert effect == paired_effect(changes, comparisons=len(pairs)).to_dict()
    assert summary["reuse_supported"] == (pairs["transferred over adaptive"]["lower"] > 0)


@pytest.mark.slow
def test_two_level_selector_study_replays_and_obeys_independent_decision(tmp_path, monkeypatch):
    study = recursive_selector.run_example(tmp_path)
    assert not set(recursive_selector.DEVELOPMENT) & set(recursive_selector.QUALIFICATION)
    assert [level["depth"] for level in study.recursion["levels"]] == [2, 1]
    assert study.resource_usage["model_calls"] == 0
    assert 0 < study.resource_usage["evaluations"] <= 88
    assert 0 < study.resource_usage["compute_units"] <= 6000
    assert study.best_candidate is not None
    profile = RSI.open(tmp_path)
    default = profile.search_selector.initial
    assert profile.active(profile.search_selector) == study.active == default
    owner = Ledger(Budget(evaluations=0, compute_units=500))
    differences = []
    for task in recursive_selector.QUALIFICATION:
        before = recursive_selector.downstream(default, task, ledger=owner)
        after = recursive_selector.downstream(study.best_candidate, task, ledger=owner)
        differences.append(after - before)
    effect = study.improvements["qualification"]["metrics"]["utility"]
    assert effect["deltas"] == pytest.approx(differences)
    assert paired_effect(differences).lower == pytest.approx(effect["lower"])
    assert (study.disposition == "qualified") == (effect["lower"] >= effect["threshold"])

    def already_done(*args, **kwargs):
        raise AssertionError("completed study repeated a downstream evaluation")

    monkeypatch.setattr(recursive_selector, "downstream", already_done)
    assert recursive_selector.run_example(tmp_path) == study
