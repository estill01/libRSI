"""Acceptance paths for registered, independently measured improvement sessions."""

from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from statistics import fmean

import pytest

from benchmarks import session_policies as study
from examples import session_math, session_support
from librsi import application_command_from_action, record_from_dict, serialize_record
from librsi.identity import canonical_json, digest
from librsi.lifecycle import Lifecycle
from librsi.sessions import Cohort, Request, Sessions
from librsi.symbolic import Expression, verify

ROOT = Path(__file__).resolve().parents[1]


def _interrupted_adoption(tmp_path, monkeypatch):
    host = session_support.registration(allow_adoption=True, monitor_drift=True)

    def panel(cohort):
        # Exhaustive eight-customer fixture to keep the native proof bounded.
        # Include baseline successes, newly resolvable tickets and a slow request.
        return Cohort(cohort.name, [cohort.cases[i] for i in (1, 8, 9, 10, 11, 12, 13, 14)])

    groups = host.cohorts
    host = replace(
        host,
        cohorts=replace(
            groups,
            development=panel(groups.development),
            confirmations=[panel(c) for c in groups.confirmations],
            verifications=[panel(c) for c in groups.verifications],
            audits=[panel(c) for c in groups.audits],
            monitoring=[panel(c) for c in groups.monitoring],
        ),
    )
    request = Request(session_support.SUPPORT, mode="automatic_if_qualified")
    published = []
    real_adopt = Lifecycle.adopt

    def after_publication(lifecycle, *args, **kwargs):
        published.append(real_adopt(lifecycle, *args, **kwargs))
        raise KeyboardInterrupt("lost response after publication")

    monkeypatch.setattr(Lifecycle, "adopt", after_publication)
    with Sessions(tmp_path, host) as sessions:
        with pytest.raises(KeyboardInterrupt, match="lost response"):
            sessions.start("support", request)
        pending = sessions.status("support")
        assert pending["reserved"]["dollars"] == 3
    with Sessions(tmp_path, host) as recovered:
        result = recovered.start("support", request)
        assert len(published) == 1
        assert result["publication"]["status"] == "adopted"
        assert result["publication"]["proof"]
        assert result["active"] == result["recommended"] == {"dictionary_depth": 1}
        assert result["spent"]["dollars"] == 20
        assert [r["stage"] for r in result["receipts"]].count("adoption") == 1

        real_monitor = Lifecycle.monitor

        def after_rollback(lifecycle, *args, **kwargs):
            real_monitor(lifecycle, *args, **kwargs)
            raise KeyboardInterrupt("lost rollback acknowledgement")

        with monkeypatch.context() as crash:
            crash.setattr(Lifecycle, "monitor", after_rollback)
            with pytest.raises(KeyboardInterrupt, match="lost rollback"):
                recovered.monitor("support")
    with Sessions(tmp_path, host) as reopened:
        rolled = reopened.monitor("support")
        assert rolled["active"] == result["baseline"]
        assert len(rolled["monitoring"]) == 1
        event = rolled["monitoring"][0]
        assert event["action"] == "deactivate"
        assert event["report"]["metrics"]["latency"]["hard_failed"]
        assert rolled["spent"]["dollars"] == 23
        assert rolled["reserved"]["dollars"] == 0
        assert reopened.start("support", request) == rolled


@pytest.mark.parametrize(
    "scenario", ["win", "tail", "missing", pytest.param("interruption", marks=pytest.mark.slow)]
)
def test_ext_029_support_agent(scenario, tmp_path, monkeypatch):
    if scenario == "interruption":
        _interrupted_adoption(tmp_path, monkeypatch)
        return
    host = session_support.registration(surveys=scenario != "missing", slow_tail=scenario == "tail")
    request = Request(session_support.SUPPORT)
    with Sessions(tmp_path, host) as sessions:
        preview = sessions.plan(request)
        report = sessions.start("support", request)
        if scenario == "missing":
            assert report == preview and preview["status"] == "needs-information"
            assert any("satisfaction" in q for q in preview["questions"])
            with pytest.raises(KeyError):
                sessions.status("support")
            return
        assert report["plan_root"] == preview["root"]
        assert report["active"] == report["baseline"] == {"dictionary_depth": 0}
        assert report["caps"] == {"dollars": 100}
        assert all(
            preview["sources"][k]["origin"] == "delegated" for k in ("target", "cases", "evaluator")
        )
        assert sessions.start("support", request) == report
        if scenario == "tail":
            direct = report["rounds"][0]["search"]
            assert direct["metrics"]["latency"]["candidate"] == 289
            assert direct["metrics"]["latency"]["hard_failed"]
            assert direct["metrics"]["satisfaction"]["gain"] > 0
            assert report["recommended"] is None and report["spent"]["dollars"] == 4
            means = [
                fmean(r["latency"] for r in host.evaluate(c, host.cohorts.development).rows)
                for c in (host.initial, host.candidates[0])
            ]
            assert means[1] < means[0]
            return
        assert report["spent"] == {"dollars": 13} and report["remaining"] == {"dollars": 87}
        assert report["recommended"] == {"dictionary_depth": 1} and report["target_met"]
        assert report["publication"] is None
        assert (
            len(
                {
                    report["rounds"][0][s]["cohort"]
                    for s in ("search", "confirmation", "verification")
                }
                | {report["audit"]["cohort"]}
            )
            == 4
        )
        survey = report["audit"]["metrics"]["satisfaction"]
        latency = report["audit"]["metrics"]["latency"]
        assert (survey["baseline_numerator"], survey["numerator"], survey["denominator"]) == (
            7,
            16,
            20,
        )
        assert (latency["baseline"], latency["candidate"]) == (204, 169)
        assert report["audit"]["evidence"]["new_simulated_surveys"] == 20
        assert report["audit"]["evidence"]["live_claim"] is False
        assert "history-0" not in json.dumps(report)


def test_accuracy_target_is_a_milestone_before_review(tmp_path):
    host = session_support.registration(accuracy=True)
    request = Request(session_support.ACCURACY)
    with Sessions(tmp_path, host) as session:
        report = session.start("accuracy", request)
        assert report["status"] == "paused" and report["reason"] == "diminishing_returns"
        assert report["first_hit_cost"] == 10 and report["first_hit_round"] == 1
        assert report["spent"]["dollars"] == 83 and report["remaining"]["dollars"] == 17
        assert report["rounds"][0]["verification"]["candidate"] == 0.88
        assert report["audit"]["candidate"] == 0.90 and report["audit"]["baseline"] == 0.8
        assert report["audit"]["metrics"]["accuracy"]["relative"] == 0.125
        assert report["recommended"] == {"dictionary_depth": 2}
        assert report["forecast"]["ceiling"] is None and report["forecast"]["bound"] == 0.2
        checks = report["decision"]["plateau"]["checks"]
        assert len(checks) == 2 and all(c["upper"] < 0.003 for c in checks)
        assert not report["options"][-1]["funded"]
    with Sessions(tmp_path, host) as again:
        assert again.start("accuracy", request) == report
        args = ("accuracy", report["checkpoint"], "one-round", 13)
        continued = again.resume(*args)
        assert continued["spent"]["dollars"] == 96
        assert continued["looks"] > report["looks"]
        assert continued["round_count"] == report["round_count"] + 1
        assert continued["baseline"] == report["baseline"] == continued["active"]
        assert continued["recommended"] == report["recommended"]
        assert continued["audit"]["cohort"] != report["audit"]["cohort"]
        assert again.resume(*args) == continued


@pytest.mark.parametrize("outcome", ["verified", "training-only", "unknown", "timeout"])
def test_ext_030_math(tmp_path, monkeypatch, outcome):
    if outcome in ("timeout", "unknown"):

        def unavailable(*args, **kwargs):
            if outcome == "timeout":
                raise TimeoutError("solver budget")
            return replace(verify(*args, **kwargs), status="unknown")

        monkeypatch.setattr(session_math, "verify", unavailable)
    if outcome == "verified":
        report = session_math.demonstrate(tmp_path)
        assert session_math.demonstrate(tmp_path) == report
    else:
        host = session_math.registration(negative_control=outcome == "training-only")
        with Sessions(tmp_path, host) as sessions:
            report = sessions.start("quadratic", Request(session_math.GOAL))
    first = report["rounds"][0]["search"]
    evidence = first["evidence"]
    assert evidence["matched"] == evidence["checked"] == 9
    assert report["baseline"] == report["active"] == {"method": "original"}
    spent = report["spent"]["compute_units"]
    assert spent == sum(r["actual"]["compute_units"] for r in report["receipts"])
    assert 0 < spent <= report["caps"]["compute_units"]
    original = Expression(session_math.ORIGINAL)
    proposed = Expression(evidence["expression"])
    if outcome != "verified":
        assert report["recommended"] is None and not report["target_met"]
        assert not first["feasible"] and evidence["procedure"] is None
        if outcome == "training-only":
            assert evidence["status"] == "counterexample" and evidence["counterexample"]
            assert original.evaluate({"x": 5}) != proposed.evaluate({"x": 5})
        else:
            assert evidence["status"] == outcome
            assert evidence["operations"] == [4, 2]
        return
    assert report["recommended"] == {"method": "quadratic-fit"}
    assert report["target_met"]
    audit = report["audit"]["evidence"]
    assert audit["status"] == "verified" and audit["domain"] == "all exact reals"
    assert audit["expression"] == "(x + 1)**2" and audit["operations"] == [4, 2]
    assert audit["checked"] == audit["matched"] == 64
    proof = verify(original, proposed)
    assert proof.record.root == audit["certificate"]
    assert proof.replacement().root == audit["procedure"]
    for x in range(11, 75):
        assert original.evaluate({"x": x}) == proposed.evaluate({"x": x})
    assert audit["binary64"] == {
        "near_cancellation_matches": False,
        "nonfinite_both_rejected": True,
        "overflow_both_rejected": True,
    }


@pytest.mark.parametrize("retained", [True, pytest.param(False, marks=pytest.mark.slow)])
def test_ext_031_benchmark(tmp_path, retained):
    if retained:
        summary = study.check(ROOT / study.DEFAULT_PATH)
        assert summary["runs"] == len(study.ARMS) * len(study.FAMILIES) * study.SEEDS
        assert set(summary["aggregate"]) == set(study.ARMS)
        assert len(summary["differences"]) == len(study.BASELINES) * 6
        for result in summary["aggregate"].values():
            assert result["cost"] <= study.CAP
            assert result["censored_runs"] and result["failed_spend"] and result["failures"]
            assert result["forecast_count"] + result["abstentions"] == result["attempts"]
        assert summary["families"]["late"]["plateau"]["premature"] > 0
        assert summary["families"]["null"]["budget"]["attained"] == 0
        return
    trial = study.run(repeats=2)
    study.write(trial, tmp_path)
    assert study.check(tmp_path, replay=True) == study.summarize(trial)
    scheduled = next(
        row for row in trial["runs"] if row["arm"] == "continuous" and row["family"] == "shift"
    )
    assert {step["distribution"] for step in scheduled["attempts"]} == {"0", "1"}
    assert all(step["start"] == n * study.CADENCE for n, step in enumerate(scheduled["attempts"]))
    trial["runs"][0]["audit"]["gain"] += 1
    with pytest.raises(ValueError, match="drift"):
        study.summarize(trial, replay=True)
    trial["runs"][0]["cost"] += 1
    with pytest.raises(ValueError, match="invoice"):
        study.summarize(trial)
    trial["runs"].pop()
    with pytest.raises(ValueError, match="missing"):
        study.summarize(trial)
    (tmp_path / "runs.json.gz").write_bytes(b"altered")
    with pytest.raises(ValueError, match="digest"):
        study.check(tmp_path)


def test_ext_032_compatibility():
    """Validate the expanded graph and keep the incoming register and trials intact."""
    directory = ROOT / "docs" / "implementation"
    subprocess.run([sys.executable, str(directory / "render.py"), "--check"], cwd=ROOT, check=True)
    program = json.loads((directory / "program.json").read_bytes())
    assert program["schema"] == 2
    assert program["baseline"] == "993129b2a8d4509939cfa59d1d2c75cb25275ce8"
    assert program["reconciled"] == "cf8dbc39ed5357da5a6d63a6efbf27300df05a38"
    assert (
        digest(program["tasks"][:220])
        == "6fdb92b720bff5492ef038746e73af05dc2f531824e52825ebc4ed9485db9c46"
    )
    assert [t["id"] for t in program["tasks"][220:252]] == [f"EXT-{n:03d}" for n in range(1, 33)]
    historical = ROOT / "docs" / "benchmarks" / "qualification"
    assert (
        hashlib.sha256((historical / "trials.json.gz").read_bytes()).hexdigest()
        == "83194e9e2bcf7bf3158654d1b78822732716f95b8abcbce5e38b1ddfc8a19645"
    )
    assert (
        hashlib.sha256((historical / "summary.json").read_bytes()).hexdigest()
        == "35ef6cf3d4b2ed654d99a0a4d53a9db73c6d4bd1b2f644a1a3716007e7220e7e"
    )

    # Decode historical requests after importing the new session contracts.
    raw = ROOT / "tests" / "fixtures" / "application_actions.json.gz"
    originals = json.loads(gzip.decompress(raw.read_bytes()))
    assert set(originals) == {"993129b", "cf8dbc3"}
    for document in originals.values():
        action = record_from_dict(document)
        assert serialize_record(action) == canonical_json(document)
        assert application_command_from_action(action).request.record_type == "application_request"
