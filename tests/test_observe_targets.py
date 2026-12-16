"""Observe actual RSI.improve gates without executing a second search or copying metric labels."""

import json
import sqlite3
from contextlib import closing

import pytest

from librsi.autonomous import RSI, Budget, Objective
from librsi.identity import canonical_json, digest
from librsi.observatory import Observatory
from librsi.observatory.native import Native
from librsi.observatory.service import Service

from .test_autonomous import parameters
from .test_observe_decision_reports import _download, _key
from .test_observe_native import _files

PRIVATE = "account_sensitive"


def _case(path, mode):
    args = parameters()

    def evaluate(cfg, c):
        original = cfg["delta"] == 0
        return {
            "lost": abs(cfg["delta"] - 2) + c,
            PRIVATE: 10 if original else (5 if c == 11 else 11),
            "private_memory": 3 if c == 11 and mode == "constraint" and not original else 1,
        }

    args.update(
        evaluator=evaluate,
        objective=Objective(
            minimize="lost",
            maximize=PRIVATE,
            priorities=["lost", PRIVATE],
            constraints=["private_memory <= 2"],
        ),
        qualification_cases=list(range(11, 35)) if mode == "weighted" else [11, 12],
    )
    if mode == "weighted":
        args["frequencies"] = {"development": [1, 1], "qualification": [24, *([1] * 23)]}
    elif mode == "constraint":
        args["objective"] = Objective(minimize="lost", constraints=["private_memory <= 2"])
    return RSI.open(path).improve(**args)


@pytest.mark.parametrize("mode", ["weighted", "protected", "constraint"])
def test_favorable_primary_on_a_failed_panel_retains_the_reason_and_redacts_input(tmp_path, mode):
    profile = tmp_path / "work"
    result = _case(profile, mode)
    assert not result.adopted and result.disposition == "rejected"
    before = _files(profile)
    native = Native(profile)
    key = _key(native, "investigation")
    with Observatory(tmp_path / "empty", readonly=True) as observer:
        service = Service(observer, native=native)
        view, report = _download(service, key)
        early, partial = _download(service, key, through=view["seq"] - 2)
    assert _files(profile) == before
    assert [
        e["evidence"]["forecast"]["observations"]
        for e in view["events"]
        if e["state"] == "development"
    ] == [0, 1, 2]
    assert "expected gain" in report and "expected gain" in partial
    assert "Per request" not in partial and "failed metrics" not in partial
    assert all("criteria" not in e["evidence"] for e in early["events"])
    for name in (PRIVATE, "private_memory", "estimator"):
        assert name not in report + json.dumps(view)
    row = view["events"][-2]["evidence"]
    primary, *others = row["criteria"]
    assert not row["accepted"] and primary["passed"] and primary["lower"] == 2
    if mode == "weighted":
        guard = others[0]
        assert guard["passed"] and guard["lower"] > 0 and guard["wins"] == 23
        assert not guard["weighted"]["passed"] and guard["weighted"]["gain"] == -97 / 47
        assert row["request_mix"] == dict(
            accepted=False, failed_metrics=1, requests=47, distinct=24
        )
        assert row["failed_metrics"] == 0
        assert "requests 47" in report and "Per request" in report
    elif mode == "protected":
        assert not others[0]["passed"] and others[0]["losses"] == 1
        assert row["failed_metrics"] == 1 and row["violated_metrics"] == 0
        assert "Protected  priority 2" in report
    else:
        assert not others and row["violated_metrics"] == 1
        assert row["failed_metrics"] == 0 and "violated metrics 1" in report


@pytest.mark.parametrize(
    "change",
    ["lost_veto", "false_lower", "hidden_metric", "new_counts", "weight", "inconsistent_ratio"],
)
def test_changed_decisions_with_fresh_outer_digest_are_refused(tmp_path, change):
    _case(tmp_path, "weighted")
    native = Native(tmp_path)
    key = _key(native, "investigation")
    assert native.read(key)["events"][-2]["evidence"]["accepted"] is False
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        state = json.loads(db.execute("SELECT body FROM runs").fetchone()[0])
        data = state["result"]["improvements"]["qualification"]
        if change == "lost_veto":
            data["accepted"] = True
        elif change == "false_lower":
            data["metrics"]["lost"]["lower"] = 3
        elif change == "hidden_metric":
            del data["metrics"][PRIVATE]
        elif change == "new_counts":
            data["metrics"][PRIVATE].update(wins=24, losses=0)
        elif change == "inconsistent_ratio":
            data["request_mix"]["metrics"][PRIVATE]["ratio"] = [1, 47]
        else:
            data["request_mix"]["accepted"] = True
        db.execute("UPDATE runs SET body=?,root=?", (canonical_json(state), digest(state)))
    with pytest.raises(ValueError):
        native.read(key)


def _adopt(path, repeat):
    return RSI.open(path).improve(
        **{
            **parameters(),
            "run_id": "linked-π",
            "adoption": "automatic_if_qualified",
            "verification_cases": [] if repeat else [30, 31],
            "budget": Budget(evaluations=16),
        }
    )


@pytest.mark.slow
@pytest.mark.parametrize("repeat", [True, False])
def test_link_terminal_to_host_governance_without_credit_for_another_experiment(tmp_path, repeat):
    result = _adopt(tmp_path, repeat)
    assert result.adopted
    native = Native(tmp_path)
    key = _key(native, "investigation")
    parent = native.read(key)
    measured = parent["events"][-2]["evidence"]["criteria"][0]
    assert measured["alpha"] == 0.025 and measured["passed"]
    record = parent["events"][-1]["evidence"]["decision"]
    assert record["adopted"] and record["repeated_cases"] == (2 if repeat else 0)
    assert record["learning_journal"] == _key(native, "learning")
    child = native.read(record["learning_journal"])
    decision = child["events"][-1]["evidence"]["decision"]
    assert decision["result_root"] == record["native_root"] == result.native_root
    assert parent["usage"] == result.resource_usage and child["usage"]["adapter_calls"] > 0
    earlier = native.read(key, through=parent["seq"] - 1)
    assert result.native_root not in json.dumps(earlier)
    assert child["id"] not in json.dumps(earlier)


def test_abbreviating_a_long_panel_preserves_the_last_veto(tmp_path):
    names = [f"v{i}" for i in range(15)]
    args = parameters()

    def evaluate(cfg, c):
        return {
            name: (cfg["delta"] * (-1 if c == 11 and i == 14 else 1))
            for i, name in enumerate(names)
        }

    args.update(objective=Objective(maximize=names), evaluator=evaluate)
    result = RSI.open(tmp_path).improve(**args)
    assert result.disposition == "rejected"
    reader = Native(tmp_path)
    panel = reader.read(_key(reader, "investigation"))["events"][-2]["evidence"]
    assert panel["omitted"] == 3 and len(panel["criteria"]) == 12
    assert all(c["passed"] for c in panel["criteria"])
    assert panel["failed_metrics"] == 1 and not panel["accepted"]
