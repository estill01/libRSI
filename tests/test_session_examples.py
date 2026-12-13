"""Controls for evidence attribution and decision summaries in the offline examples."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import replace

import pytest

from benchmarks import session_policies
from examples import session_math, session_support
from librsi.representations import Procedure
from librsi.sessions import Batch, Request, Sessions
from librsi.symbolic import Expression


def test_joint_survey_routing_and_latency_report(tmp_path):
    result = session_support.demonstrate(tmp_path, combined=True)
    full = result["report"]
    decision = session_support.summary(result)["report"]
    assert result["request"] == f"{session_support.SUPPORT} {session_support.ACCURACY}"
    assert decision["status"] == "paused" and decision["target_met"]
    assert decision["primary_metric"] == "satisfaction"
    assert decision["first_hit_cost"] == 10 and decision["spent"] == {"dollars": 83}
    assert decision["remaining"] == {"dollars": 17}
    costs = {row["price"]: row for row in decision["options"]}
    assert costs[0]["total_to_authorize"] == 0
    assert costs[10]["total_to_authorize"] == 13 and costs[10]["funded"]
    assert costs[25]["total_to_authorize"] == 28 and not costs[25]["funded"]
    assert full["forecast"]["bound"] == 0.28 and full["forecast"]["ceiling"] is None
    assert decision["recommended"] == {"dictionary_depth": 2}
    assert decision["active"] == {"dictionary_depth": 0}
    assert decision["audit_supported"]
    assert {
        key: (row["baseline"], row["candidate"], row["n"]) for key, row in decision["audit"].items()
    } == {
        "satisfaction": (0.72, 0.82, 50),
        "accuracy": (0.8, 0.9, 50),
        "latency": (204, 169, 50),
    }
    assert full["audit"]["evidence"]["new_simulated_surveys"] == 50
    assert full["audit"]["evidence"]["live_claim"] is False
    assert '"_survey":' not in json.dumps(full)


@pytest.mark.parametrize("mismatch", ["arm", "panel", "label", "missing"])
def test_stale_or_altered_surveys_cannot_qualify(tmp_path, mismatch):
    host = session_support.registration(combined=True)
    challenge = host.candidates[0]
    confirmation = host.cohorts.confirmations[0]
    evaluate = host.evaluate

    def corrupt(config, cohort):
        if config != challenge or cohort != confirmation:
            return evaluate(config, cohort)
        if mismatch == "arm":
            return evaluate(host.initial, cohort)
        if mismatch == "panel":
            return evaluate(config, host.cohorts.verifications[0])
        batch = evaluate(config, cohort)
        assert isinstance(batch, Batch)
        rows = [dict(row) for row in batch.rows]
        rows[0]["satisfaction"] = None if mismatch == "missing" else 1 - rows[0]["satisfaction"]
        return replace(batch, rows=rows)

    broken = replace(host, evaluate=corrupt, candidates=(challenge,))
    with Sessions(tmp_path, broken) as sessions:
        report = sessions.start("stale", Request(session_support.COMBINED))
    assert report["recommended"] is None and report["active"] == host.initial
    assert report["spent"] == {"dollars": 7}
    assert [(r["stage"], r["status"]) for r in report["receipts"]] == [
        ("search", "settled"),
        ("confirmation", "failed"),
    ]


def test_summary_preserves_refusal_and_regression(tmp_path):
    blocked = tmp_path / "missing"
    result = session_support.summary(session_support.demonstrate(blocked, surveys=False))
    assert result["report"]["status"] == "needs-information"
    assert any("satisfaction" in q for q in result["report"]["questions"])
    assert not blocked.exists()
    result = session_support.summary(session_support.demonstrate(tmp_path / "tail", slow_tail=True))
    report = result["report"]
    assert report["spent"] == {"dollars": 4}
    assert report["recommended"] is None and "audit" not in report
    latency = report["development"]["latency"]
    assert latency["candidate"] == 289 and latency["hard_failed"]
    assert latency["lower"] == latency["upper"] == -85


def test_support_rejects_a_survey_reused_for_the_next_ticket(tmp_path, monkeypatch):
    survey = session_support._survey
    first = None

    def archived(*args):
        nonlocal first
        if first is None:
            first = survey(*args)
        return first

    monkeypatch.setattr(session_support, "_survey", archived)
    report = session_support.demonstrate(tmp_path)["report"]
    assert report["recommended"] is None and not report["target_met"]
    assert report["spent"] == {"dollars": 4}
    assert report["receipts"][0]["status"] == "failed"


def test_audit_runs_both_executables_at_every_new_input(tmp_path, monkeypatch):
    actual = Procedure.run
    checks: dict[int, list[str]] = defaultdict(list)

    def observe(self, inputs, **kwargs):
        result = actual(self, inputs, **kwargs)
        if inputs["x"] >= 11:
            checks[inputs["x"]].append(self.root)
        return result

    monkeypatch.setattr(Procedure, "run", observe)
    summary = session_math.summary(session_math.demonstrate(tmp_path))
    audit = summary["audit"]
    assert audit["solver"] == "Z3" and audit["assumptions"] == []
    assert audit["dependencies"]["arithmetic"] == "real-rational-v1"
    original = Expression(session_math.ORIGINAL).procedure().root
    assert audit["procedure"] != original
    assert checks == {x: [original, audit["procedure"]] for x in range(11, 75)}


def test_training_only_summary_retains_the_counterexample(tmp_path):
    report = session_math.summary(session_math.demonstrate(tmp_path, negative_control=True))
    assert report["recommended"] is None and "audit" not in report
    evidence = report["development"]
    assert evidence["status"] == "counterexample" and evidence["counterexample"]
    assert evidence["matched"] == evidence["checked"] == 9
    assert evidence["procedure"] is None


def test_final_audit_is_independent_of_policy_choices():
    """A fresh paired seed outside the archive tests isolation in both directions."""
    study = session_policies

    class ShiftedAudit(study.Problem):
        def direct(self, *args, final=False, **kwargs):
            data = super().direct(*args, final=final, **kwargs)
            if final:
                for field in ("gain", "lower", "upper"):
                    data[field] -= 1
            return data

    problem = study.Problem("saturating", study.SEEDS + 1)
    budget = study.trial(problem, "budget")
    target = study.trial(problem, "target")
    shifted = study.trial(ShiftedAudit(problem.family, problem.seed), "target")
    assert budget["attempts"][: len(target["attempts"])] == target["attempts"]
    assert len(budget["attempts"]) > len(target["attempts"])
    assert target["audited_target"] and not shifted["audited_target"]
    for key in ("attempts", "cost", "remaining", "first", "stop"):
        assert target[key] == shifted[key]
