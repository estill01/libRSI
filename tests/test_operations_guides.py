"""Controls for a frozen formula, independent of the observed study outcome."""

import hashlib
import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest

from docs.implementation.operations.retrieval import guide_inputs, guides
from librsi.observatory import Observatory, record_comparison
from librsi.sessions.metrics import assess


def positions(*ranks):
    def put(n):
        docs = ["b", "c", "d", "e", "f"]
        if n:
            docs.insert(n - 1, "a")
        return docs[:5]

    return {str(i): put(n) for i, n in enumerate(ranks)}


def trial(primary):
    truth = {str(i): "a" for i in range(4)}
    rankings = dict(
        baseline=positions(0, 0, 0, 0),
        fixed_bm25=positions(1, 1, 0, 0),
        ordinary=positions(*primary),
        post_meta=positions(1, 1, 1, 1),
    )
    native = guides.metrics(truth, rankings)
    result = assess(
        guides.GOAL,
        native["baseline"],
        native["ordinary"],
        incumbent=native["fixed_bm25"],
        census=True,
        alpha=guides.GOAL.alpha / 4,
    )
    summary = guides.aggregates(truth, rankings)
    assert result["target_met"] is summary["ordinary"]["passed"]
    return result, summary, native


def test_higher_rank_credit_with_fewer_first_places_still_holds(tmp_path):
    passed, good, _ = trial([1, 1, 3, 4])
    assert passed["target_met"] and good["ordinary"]["passed"]
    held, bad, example = trial([1, 2, 2, 2])
    assert held["increment"] > 0 and held["status"] == "infeasible"
    assert bad["post_meta"]["passed"] and not bad["ordinary"]["passed"]
    assert bad["ordinary"]["comparisons"][1] == dict(
        control="fixed_bm25",
        mean_change="1/8",
        first_change=-1,
        wins=2,
        ties=1,
        losses=1,
        cleared=False,
    )
    assert not trial([1, 1, 0, 0])[0]["target_met"]
    left, right = guide_inputs.PANELS
    assert guides.conclusion({left: good, right: bad}).decision == "hold"
    assert guides.conclusion({left: bad, right: good}).decision == "hold"
    assert guides.conclusion({left: good, right: good}).decision == "review"

    def small(ctx):
        result = record_comparison(
            ctx,
            guides.GOAL,
            example["baseline"],
            example["ordinary"],
            **guides.options("Example only", "ordinary", example),
        )
        assert result["status"] == "infeasible"
        return guides.Outcome("Hold", "Fixture", "hold", "Finite only", "Recheck")

    with Observatory(tmp_path) as writer:
        job = replace(guides.JOB, run=small, title="Fixture")
        view = writer.wait(writer.submit(job, submission="fixture"))
        assert view["state"] == "completed"
        event = view["events"][-2]["evidence"]
        assert event["status"] == "infeasible" and event["criteria"][1]["hard_failed"]


def test_ordered_membership_and_five_different_hits_required():
    truth = {"x": "a", "y": "b"}
    ranks = {arm: {"x": list("abcde"), "y": list("fghij")} for arm in guides.LABELS}
    first = guides.aggregates(truth, ranks)
    assert first["ordinary"]["ranks_then_misses"] == [1, 0, 0, 0, 0, 1]
    assert first["ordinary"]["mean"] == "1/2"
    ranks["ordinary"] = dict(reversed(ranks["ordinary"].items()))
    with pytest.raises(ValueError, match="panel"):
        guides.aggregates(truth, ranks)
    ranks["ordinary"] = {"x": list("abcde"), "y": list("fghif")}
    with pytest.raises(ValueError, match="repeated"):
        guides.aggregates(truth, ranks)


def test_retained_guide_investigation_binds_both_comparators_and_counts_once():
    raw = (Path(guides.__file__).parent / "guide-results.json").read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "a00260740d09e0e780eb86cb4ec77080c30c6644428649de7975a0916c05ce04"
    )
    assert guides.verify_export(raw)["event_hashes"] == 16
    view = json.loads(raw)
    assert view["mode"] == "live" and view["outcome"]["decision"] == "hold"
    assert view["usage"] == {"rankings": 1400, "model_calls": 0}
    assert [e["usage"]["rankings"] for e in view["events"] if e["kind"] == "experiment"] == [
        772,
        772,
        1400,
        1400,
    ]
    for event in (view["events"][8], view["events"][14]):
        details = event["evidence"]
        objective, guard = details["criteria"]
        assert objective["target_met"] and objective["gain"] >= 0.01 and objective["increment"] < 0
        assert guard["hard_failed"] and guard["increment"] < 0 < guard["gain"]
        assert details["target_met"] is False and details["status"] == "infeasible"
    results = view["outcome"]["evidence"]["results"]
    for arm, first in zip(guides.LABELS, (63, 141, 125, 114), strict=True):
        hits = []
        for panel, n in zip(guide_inputs.PANELS, (193, 157), strict=True):
            row = results[panel][arm]
            counts = row["ranks_then_misses"]
            assert sum(counts) == n
            assert sum(Fraction(v, i) for i, v in enumerate(counts[:-1], 1)) / n == Fraction(
                row["mean"]
            )
            assert all(t["wins"] + t["ties"] + t["losses"] == n for t in row.get("comparisons", []))
            hits.append(counts[0])
        assert sum(hits) == first
