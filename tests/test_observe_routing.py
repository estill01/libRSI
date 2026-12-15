"""Verify the observation stream against independent checks and native routing state."""

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from librsi.discovery import routing
from librsi.identity import digest
from librsi.observatory import Context
from librsi.observatory import _routing_demo as demo
from librsi.observatory.contracts import Document


def _event(events: list[Document], source: str) -> Document:
    (event,) = [e for e in events if e["source"] == "discovery.routing." + source]
    return event["evidence"]


def test_fresh_paired_routes_and_independent_receipt_totals(tmp_path, monkeypatch):
    dispatch = routing.Runtime.run
    events: list[Document] = []
    seen = []
    policy_roots = {}

    def record(runtime, policy, request):
        if request.case.startswith("qualification-"):
            assert _event(events, "Router")  # frozen before the first outcome
        decision = dispatch(runtime, policy, request)
        policy_roots[policy.root] = policy
        seen.append((request, decision))
        return decision

    monkeypatch.setattr(routing.Runtime, "run", record)
    report = demo.DEMO.run(Context("test", tmp_path, events.append, lambda: None)).to_dict()
    frozen = _event(events, "Router")
    cohort: dict[str, dict[str, str]] = {}
    texts: dict[str, str] = {}
    measured: Counter[str] = Counter()
    controls = {root: name for name, root in frozen["policies"].items()}
    assert len(controls) == 5
    for request, decision in seen:
        assert set(request.payload) == {"text"}
        text = request.payload["text"]
        assert request.features == {
            "lines": len(text.splitlines()),
            "total_marker": "TOTAL" in text,
        }
        assert texts.setdefault(request.case, text) == text
        if request.case.startswith("qualification-"):
            window = cohort.setdefault(request.case, {})
            assert decision.policy not in window
            window[decision.policy] = request.root
            amounts = [int(a.replace(".", "")) for a in re.findall(r"\d+\.\d\d", text)]
            expected = sum(amounts[:2]) if text.startswith("Items") else amounts[0]
            measured[controls[decision.policy]] += decision.output["cents"] == expected
    assert len(seen) == 96
    assert len(texts) == len(set(texts.values())) == 40
    public = json.dumps([events, report], allow_nan=False)
    assert all(
        case not in public and text.splitlines()[0] not in public for case, text in texts.items()
    )
    assert len(cohort) == frozen["cases"] == 8
    assert all(
        row.keys() == controls.keys() and len(set(row.values())) == 1 for row in cohort.values()
    )
    assert digest(list(cohort)) == frozen["cohort"] == _event(events, "qualify")["cohort"]
    assert digest([next(iter(v.values())) for v in cohort.values()]) == frozen["inputs"]
    assert measured == {"candidate": 8, "incumbent": 8, "static": 8, "simple": 8, "parser": 4}
    (rejected,) = [e for e in events if e["disposition"] == "infeasible"]
    assert rejected["evidence"]["metrics"]["accuracy"]["failed_cases"] == 4
    learned = policy_roots[frozen["policies"]["candidate"]]
    assert learned.training["static"] == "reader"
    assert learned.choose({"lines": 1}) == "parser"
    assert learned.choose({"lines": 2}) == "reader"
    assert learned.select({}) == ("careful", None, True)
    assert _event(events, "learn_router")["policy"] == learned.root


def test_all_invoices_include_dispatch_check_and_learning(tmp_path: Path):
    events: list[Document] = []
    report = demo.DEMO.run(Context("test", tmp_path, events.append, lambda: None))
    prices = {"parser": (1, 0), "reader": (8, 24), "careful": (15, 48)}
    expected = dict.fromkeys(demo.DEMO.limits, 0)
    for event in events:
        info = event["evidence"]
        if event["kind"] == "experiment":
            dispatch = info["dispatch_units"] / info["count"]
            assert dispatch in {1, 2}
            assert sum(a["count"] for a in info["attempts"]) == info["count"] == 8
            assert sum(a["correct"] for a in info["attempts"]) == info["correct"]
            for attempt in info["attempts"]:
                identity = attempt["reported"]
                assert identity == attempt["requested"]
                units, tokens = prices[identity["model"]]
                count = attempt["count"]
                if tokens:
                    assert identity["provider"] == "offline-fixture"
                    assert identity["revision"] == "receipt-v1"
                    assert identity["effort"] == tokens // 24
                    expected["fixture_calls"] += count
                    expected["fixture_tokens"] += tokens * count
                assert attempt["units"] == (dispatch + units + 1) * count
                expected["compute_units"] += attempt["units"]
                expected["evaluations"] += count
            assert sum(a["units"] for a in info["attempts"]) == info["units"]
        if event["source"] == "discovery.routing.learn_router":
            assert info["trial_units"] == 8 * (3 + 10 + 17)
            assert info["fitting_units"] == 3 * 8
            expected["compute_units"] += info["fitting_units"]
        assert event["usage"] == expected
        assert all(value <= demo.DEMO.limits[key] for key, value in expected.items())
    assert (
        report.usage
        == expected
        == {
            "evaluations": 96,
            "compute_units": 1022,
            "fixture_calls": 66,
            "fixture_tokens": 2352,
            "model_calls": 0,
            "tokens": 0,
            "cost_usd": 0,
        }
    )
    points = [e["sample"] for e in events if e["sample"]]
    assert [(p["phase"], p["value"]) for p in points] == [
        ("baseline", 17),
        ("candidate", 10),
        ("candidate", 9.25),
        ("qualification", 7.5),
        ("monitor", 17),
    ]
    finding = _event(events, "qualify")
    assert finding["census"] is True
    assert {key: row["gain"] for key, row in finding["comparisons"].items()} == {
        "incumbent": 9.5,
        "static": 2.5,
        "simple": 1.75,
    }
    assert finding["closest"] == "simple"
    assert finding["spent_units"] == 854 == 488 * 1.75
    assert finding["forecast_receipts_to_exceed_spend"] == 489


def test_drift_restores_only_the_prequalified_fallback_after_restart(tmp_path: Path):
    events: list[Document] = []
    report = demo.DEMO.run(Context("test", tmp_path, events.append, lambda: None))
    arms = [e["evidence"] for e in events if e["kind"] == "experiment"]
    monitor = routing.RouteMonitor(tmp_path / "routing.sqlite")
    state = monitor.latest
    (fallback,) = [e["evidence"] for e in events if "calibration" in e["evidence"]]
    assert fallback["accuracy"] == 1 and fallback["control"] == 0.5
    assert (
        state["fallback_evidence"]
        == fallback["calibration"]
        == report.evidence["fallback_evidence"]
    )
    assert (
        state["evidence"]
        == _event(events, "qualify")["qualification"]
        == report.evidence["qualification"]
    )
    assert (
        state["reference"]["traces"]
        == arms[-3]["traces"]
        == _event(events, "RouteMonitor.register")["reference"]
    )
    assert state["reference"]["accuracy"] == 1
    assert (
        state["summary"]["traces"]
        == arms[-2]["traces"]
        == _event(events, "RouteMonitor.observe")["traces"]
    )
    assert state["summary"]["accuracy"] == state["summary"]["drift"] == 0.5
    assert state["suspended"] and state["reasons"] == ("accuracy", "route-drift")
    assert state["root"] == report.evidence["observation"]
    assert report.decision == "withdrawn"
    assert report.evidence["withdrawn"] == arms[-2]["policy"] == arms[-3]["policy"]
    assert (
        report.evidence["selected"]
        == monitor.current.root
        == arms[1]["policy"]
        == arms[-1]["policy"]
    )
    assert monitor.current.default == "careful"
    assert arms[-1]["correct"] == arms[-1]["count"] == 8
    assert report.evidence["recovered"] == arms[-1]


@pytest.mark.parametrize("stop", ["cancel", "budget", "wrong-revision"])
def test_partial_arm_retains_charges_and_cannot_qualify(tmp_path, monkeypatch, stop):
    class Cancelled(BaseException):
        pass

    invoke = demo._read
    calls = []
    events: list[Document] = []

    def read(expert, payload, ledger):
        calls.append(expert.name)
        reply = invoke(expert, payload, ledger)
        if stop == "wrong-revision":
            identity = {**reply.value["reported"], "revision": "other"}
            return routing.Reply({**reply.value, "reported": identity})
        return reply

    def checkpoint():
        if stop == "cancel" and len(calls) >= 3:
            raise Cancelled

    monkeypatch.setattr(demo, "_read", read)
    if stop == "budget":
        monkeypatch.setitem(demo._LIMITS, "fixture_calls", 2)
    with pytest.raises(Cancelled if stop == "cancel" else RuntimeError):
        demo.DEMO.run(Context("test", tmp_path, events.append, checkpoint))
    assert [e["kind"] for e in events] == ["plan", "checkpoint"]
    assert events[-1]["disposition"] == "incomplete"
    usage = events[-1]["usage"]
    count = {"cancel": 3, "budget": 2, "wrong-revision": 1}[stop]
    assert calls == ["reader"] * count
    assert usage["evaluations"] == usage["fixture_calls"] == count
    # Even the budget-refused dispatch has already spent its selection unit.
    assert usage["compute_units"] == 10 * count + (stop == "budget")
    assert usage["model_calls"] == usage["cost_usd"] == 0
    assert not (tmp_path / "routing.sqlite").exists()
