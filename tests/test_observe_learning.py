"""Check the observable decisions against the bounded local experiments."""

from pathlib import Path
from typing import Any

import pytest

from librsi.observatory._context_demo import DEMO as context
from librsi.observatory._economics_demo import DEMO as economics
from librsi.observatory.contracts import Context, Demo, Outcome


def run_once(demo: Demo, path: Path) -> tuple[Outcome, list[dict[str, Any]]]:
    events: list[dict[str, Any]] = []
    assert demo.describe()["available"]
    outcome = demo.run(Context("demo-1", path, events.append, lambda: None))
    previous: dict[str, float] = {}
    for event in events:
        for key, used in event["usage"].items():
            assert previous.get(key, 0) <= used <= demo.limits[key]
            previous[key] = used
    assert previous == outcome.to_dict()["usage"]
    assert previous["cost_usd"] == previous["model_calls"] == 0
    return outcome, events


def test_pricing_and_fresh_direct_comparison(tmp_path: Path) -> None:
    outcome, events = run_once(economics, tmp_path)
    first, short, fixed = [e for e in events if e["kind"] == "finding"]
    assert first["usage"] == short["usage"]  # Repricing invokes no new host work.
    assert first["usage"]["compute_units"] == 48
    assert first["evidence"]["mean_reads_saved"] == 6
    assert first["evidence"]["verified_cases"] == 8
    assert first["evidence"]["projection"]["first_passing_use"] == 5
    assert [e["sample"]["value"] for e in (first, short, fixed)] == [600 - 24, 6 - 24, -36]
    assert not short["evidence"]["accepted"]
    fresh = fixed["evidence"]
    assert fresh["vs_original"]["lower"] == 600 - 36
    assert fresh["fixed_reads"] == fresh["advised_reads"] == 2
    assert fresh["ties"] == 8 and fresh["fallback"] == {"page": 1}
    assert fresh["receipt"] == outcome.evidence["followup"]
    assert outcome.evidence["calls"] == 72 and outcome.usage == economics.limits
    assert events[-1]["evidence"]["expected_net"] == -24
    assert outcome.decision == "hold" and outcome.evidence["retry"] == "low-value"


def test_cancel_before_fresh_verification(tmp_path: Path) -> None:
    class Stopped(BaseException):
        pass

    events: list[dict[str, Any]] = []

    def checkpoint() -> None:
        if events and events[-1]["source"] == "Trial.prepare_followup":
            raise Stopped

    with pytest.raises(Stopped):
        economics.run(Context("stop", tmp_path, events.append, checkpoint))
    assert [e["source"] for e in events if e["kind"] == "finding"] == [
        "ImpactPolicy",
        "Recommendation.reprice_impact",
    ]
    assert not any(e["kind"] == "decision" for e in events)


def test_contextual_rule_preserves_harm_and_abstains_outside_scope(tmp_path: Path) -> None:
    outcome, events = run_once(context, tmp_path)
    frozen = next(e for e in events if e["source"] == "conditions.fit")
    assert frozen["usage"]["evaluations"] == 16 + 128
    assert frozen["evidence"]["feature"] == "queries" and frozen["evidence"]["upper"]
    alternatives = frozen["evidence"]["alternatives"]
    assert len(alternatives) == 3 and all(a["reasons"] for a in alternatives)
    supported, rejected = [e for e in events if e["sample"]]
    for event in (supported, rejected):
        evidence = event["evidence"]
        assert evidence["report"] == outcome.evidence["report"]
        assert evidence["reserved"] != frozen["evidence"]["training"]
        assert evidence["families"] == 64 and not evidence["unmeasured"]
        assert evidence["cost"] == 64 * (64 + 2)  # Build and sentinel checks per batch.
        assert event["sample"]["value"] == evidence["signed_total"] / 64
    assert supported["evidence"]["lower"] > 0 > rejected["evidence"]["upper"]
    assert rejected["evidence"]["negative"] == 64
    assert outcome.evidence["vs_local"]["total"] == supported["evidence"]["signed_total"]
    assert outcome.evidence["vs_always_index"]["total"] == -rejected["evidence"]["signed_total"]
    assert outcome.evidence["screens"] == {"1": "violated", "32": "clear", "16": "inapplicable"}
    negative = next(e["evidence"] for e in events if e["disposition"] == "violated")
    assert len(negative["counterexample"]) == 64 and negative["net_probes"] < 0
    assert negative["graph"] == outcome.evidence["graph"]
    assert outcome.usage == context.limits
    repeated, _ = run_once(context, tmp_path)
    assert repeated.evidence == outcome.evidence
