"""B48. Independent customer journeys through the public host and session stack."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from examples.discovery_support import exercise, investigate
from librsi.discovery import DiscoveryClient, DiscoverySpec
from librsi.discovery.handoff import open_handoff
from librsi.errors import RSICapabilityError
from librsi.sessions import Batch, Request
from tests.dsc_learning_scenario import test_dsc_080_learning as test_dsc_080_learning
from tests.dsc_math import exercise as exercise_math
from tests.dsc_project import exercise as exercise_project
from tests.test_dsc_onboarding import _require_runner
from tests.test_goal_contracts import SECRET, session_host


@pytest.mark.slow
def test_dsc_077_support(tmp_path: Path) -> None:
    _require_runner()
    r = exercise(tmp_path / "index", activate=True)
    (tmp_path / "support.json").write_text(
        json.dumps(r, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    assert "simulation" in r["evidence_class"]
    assert r["reason"] == "diminishing_returns" and r["status"] == "paused"
    assert r["active"] == r["original"] and r["recommended"] != r["active"]
    assert r["recommended"]["probe"] == "off"
    assert r["restored"] and r["decline"] == "cancelled"
    assert r["milestone"] == dict(accuracy=0.88, round=8, cost=18, method="build-index-test")
    assert [trial["gain"] for trial in r["attempts"][:2]] == [0, 0]
    before, after = r["verified"], r["audit"]
    for panel in before, after:
        assert panel["accuracy"]["baseline"] == 0.80
        assert panel["accuracy"]["threshold"] == 0.88
        assert panel["accuracy"]["candidate"] == 0.90
        for metric, value in (("behavior", 1), ("operating_cost", 0.01), ("p95_latency", 23)):
            assert panel[metric]["baseline"] == panel[metric]["candidate"] == value
    probes = r["analysis"]["diagnosis"]["probes"]
    assert (probes["index-test"]["fixed"], probes["index-test"]["broken"]) == (9, 1)
    assert (probes["combine"]["fixed"], probes["combine"]["broken"]) == (11, 1)
    assert probes["ideal"]["diagnostic_only"] and probes["irrelevant"]["gain"] == 0
    rejected = next(row for row in r["controls"] if row["method"] == "premium")
    assert set(rejected["protected_failures"]) == {"operating_cost", "p95_latency"}
    premium = next(row for row in r["attempts"] if row["method"] == "premium")
    assert premium["gain"] == 0.20 and not premium["qualified"]
    assert len(r["attempts"]) > r["milestone"]["round"]
    bill = r["invoice"]
    assert bill["complete"] and not bill["unknown"]
    assert bill["spent"]["dollars"] == sum(attempt["cost"] for attempt in r["attempts"]) + 1 == 67
    assert bill["spent"]["dollars"] == sum(value["dollars"] for value in bill["by_stage"].values())
    assert r["increment"] == 5
    assert r["continuation"] == dict(
        status="paused",
        reason="approval_exhausted",
        spent={"dollars": 72},
        rounds=len(r["attempts"]) + 1,
    )
    assert r["analysis"]["application"] is None
    options = {row["name"]: row for row in r["analysis"]["next"]}
    assert options["refine"]["funded"] and not options["refine"]["authorized"]
    assert options["consult"]["cost"]["dollars"] == 15 and not options["consult"]["funded"]
    assert set(r["analysis"]["ceilings"]["limits"]) == {
        "search",
        "implementation",
        "information",
        "measurement",
        "economic",
        "theoretical",
    }
    assert r["publication"]["verified"]["status"] == "verified"
    assert r["publication"]["withdrawn"]["status"] == "rolled_back"
    assert r["publication"]["after_activation"] == {"dollars": 70}
    assert r["publication"]["after_regression"] == {"dollars": 72}

    # Same project, operators, chooser and proposal grammar. Only the hidden
    # composition of the population changes.
    _, _, alternate = investigate(tmp_path / "reason", cause="reason")
    first = alternate["rounds"][alternate["first_hit_round"] - 1]
    assert first["method"] == "build-context-test" and first["verification"]["candidate"] == 0.89
    changed = alternate["discovery"]["diagnosis"]["probes"]
    assert changed["index-test"]["gain"] < changed["context-test"]["gain"]
    assert alternate["audit_supported"] and alternate["active"] == alternate["baseline"]
    owner, _, exhausted = investigate(tmp_path / "exhausted", cause="exhausted")
    assert exhausted["discovery"]["diagnosis"]["recommended"] is None
    assert exhausted["reason"] == "low_value" and exhausted["spent"]["dollars"] == 14
    assert exhausted["active"] == exhausted["baseline"] and exhausted["recommended"] is None
    assert owner.export("support", "case")["status"] == "no-change"
    controls = {
        cause: {
            key: rpt[key]
            for key in (
                "plan_root",
                "outcome_root",
                "baseline",
                "active",
                "recommended",
                "reason",
                "status",
                "spent",
                "first_hit_round",
                "first_hit_cost",
                "audit_supported",
                "discovery",
            )
        }
        for cause, rpt in (("reason", alternate), ("exhausted", exhausted))
    }
    controls["reason"]["first_hit_method"] = first["method"]
    (tmp_path / "paired.json").write_text(
        json.dumps(controls, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )


def test_dsc_078_project(tmp_path: Path) -> None:
    exercise_project(tmp_path)


def test_dsc_079_math(tmp_path: Path) -> None:
    exercise_math(tmp_path)


def test_dsc_081_negative(tmp_path: Path) -> None:
    original = session_host()
    spec = DiscoverySpec("pinned", "owner")
    for fault in ("lost", "private", "underdetermined", "baseline", "lying", "overrun", "ok"):
        path = tmp_path / fault

        def evaluate(point, cohort, fault=fault):
            if fault == "lost":
                raise TimeoutError(SECRET)
            if fault == "baseline" and not point["depth"]:
                raise ValueError(SECRET)
            batch = original.evaluate(point, cohort)
            if fault == "overrun":
                assert isinstance(batch, Batch)
                return replace(batch, actual={"dollars": 10})
            if fault == "lying" and cohort.name == "audit" and point["depth"]:
                return [{"accuracy": 0} for _ in cohort.cases]
            return batch

        host = replace(
            original, discovery=spec, census=fault != "underdetermined", evaluate=evaluate
        )
        d = DiscoveryClient(path, {"target": host})
        intent = Request(caps={"dollars": 2}) if fault == "private" else Request()
        plan = d.preview("target", intent)
        if fault == "private":
            assert not plan["ready"] and plan["questions"] and not path.exists()
            continue
        with pytest.raises(ValueError, match="stale"):
            d.run("target", intent, request_id="pending", plan_root="wrong")
        result = d.run("target", intent, request_id="pending", plan_root=plan["root"])
        assert result["active"] == result["baseline"] and not result["publication"]
        assert SECRET not in json.dumps(result)
        recovered = DiscoveryClient(path, {"target": host})
        assert d.replay("target", "pending") == recovered.replay("target", "pending")
        bundle = recovered.export("target", "pending")
        if fault == "ok":
            assert bundle["status"] == "qualified"
            with pytest.raises(ValueError):
                open_handoff(
                    {**bundle, "configuration": {"depth": 2}}, expected_root=bundle["root"]
                )
            continue
        assert bundle["status"] == "no-change" and bundle["blockers"]
        assert "artifact" not in bundle and not bundle["applied"]
        if fault == "lying":
            assert result["target_met"] and not result["audit_supported"]
        elif fault == "underdetermined":
            assert result["reason"] == "inadequate_evidence"
        elif fault == "overrun":
            assert result["status"] == "cancelled" and result["spent"]["dollars"] >= 10
        elif fault == "lost":
            (receipt,) = result["receipts"]
            action = receipt["action_id"]
            assert (
                receipt["status"] == "dispatched"
                and not d.replay("target", "pending")["invoice"]["complete"]
            )
            actual: dict[str, Any] = {"dollars": 1}
            for _ in range(2):
                recovered.reconcile("target", "pending", action_id=action, actual=actual)
            with pytest.raises(RSICapabilityError):
                recovered.reconcile("target", "pending", action_id=action, actual={"dollars": 2})
            assert recovered.replay("target", "pending")["invoice"]["spent"] == actual


def test_deferred_concurrent_refusal(tmp_path: Path) -> None:
    """A provider bill can outlive permission. A retry cannot renew it."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from tests.test_dsc_information import _adapter, _inquiry

    sent: list[Any] = []
    seen: list[Any] = []
    source = _inquiry(handler=sent.append, operational=True, expires_at=4102444800)
    targets = {"app": _adapter(source, seen)}
    client = DiscoveryClient(tmp_path, targets)
    intent = Request()
    plan = client.preview("app", intent)
    pending = client.run("app", intent, request_id="request", plan_root=plan["root"])
    (question,) = pending["review"]["outstanding"]
    assert question["id"] == sent[0]["id"] and pending["reserved"]["dollars"] == 3
    args: dict[str, Any] = dict(
        question_id=question["id"],
        source=source.source,
        version=source.version,
        respondent=source.respondent,
        actual={"dollars": 2},
    )
    client.answer("app", "request", **args, reference=None, disposition="disputed")
    resumed = DiscoveryClient(tmp_path, targets)
    restarted = resumed.report("app", "request")
    assert restarted["review"]["outstanding"][0]["status"] == "disputed"
    resumed.cancel("app", "request")
    ready = Barrier(2, timeout=10)

    def submit(_):
        worker = DiscoveryClient(tmp_path, targets)
        ready.wait()
        try:
            return worker.answer("app", "request", **args, reference="unavailable")
        except RSICapabilityError:
            # Concurrent controllers can reject a busy target. A retry
            # after the target lock is released must recover its invoice.
            return None

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(submit, range(2)))
    assert any(results)
    final = DiscoveryClient(tmp_path, targets)
    settled = final.answer("app", "request", **args, reference="unavailable")
    assert settled["status"] == "cancelled"
    assert settled["spent"] == {"dollars": 2, "model_calls": 0}
    assert all(r is None or r["spent"] == settled["spent"] for r in results)
    assert settled["active"] == settled["baseline"] and settled["recommended"] is None
    assert not seen and len(sent) == 1 and not settled["review"]["outstanding"]
    assert final.export("app", "request")["status"] == "no-change"
    (receipt,) = settled["receipts"]
    assert receipt["status"] == "failed"
    assert final.replay("app", "request")["invoice"]["complete"]
    assert final.replay("app", "request") == client.replay("app", "request")
    with pytest.raises(RSICapabilityError):
        final.answer("app", "request", **args, reference="different")
