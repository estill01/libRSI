"""Exercise a host-owned proposer against an independent operation/v1 peer."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.autonomous import RSI, Budget, ImpactPolicy
from librsi.reasoning.inference import Messages, Model, Reply, search_prompt
from librsi.resources import BudgetExceeded, Cancelled
from librsi.search import Proposal, SearchContext
from librsi.tuning import Activity, Case, Trial, prepare, prepare_operation, select

LIMITS = Budget(evaluations=4, compute_units=12, model_calls=1, tokens=4, max_cost_usd=0.002)


class Sensor:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []

    def invoke(self, raw: bytes) -> bytes:
        request = json.loads(raw)
        self.requests.append(request)
        assert set(request) == {"schema", "operation", "version", "input", "config"}
        assert request["schema"] == "librsi.operation/v1"
        return json.dumps(
            {
                "schema": "librsi.operation.result/v1",
                "request_sha256": hashlib.sha256(raw).hexdigest(),
                "output": request["input"] + request["config"]["setting"],
            }
        ).encode()


class Advisor:
    def __init__(self) -> None:
        self.messages: list[Messages] = []
        self.model = Model("offline-v1", self.suggest, max_tokens=4, max_cost_usd=0.002)

    def suggest(self, messages: Messages) -> Reply:
        self.messages.append(messages)
        return Reply('{"setting":2}', tokens=2, cost_usd=0.001)

    def propose(self, context: SearchContext) -> Proposal:
        prompt = [{"role": "user", "content": search_prompt(context)}]
        reply = self.model.complete(prompt, context.ledger)
        return Proposal(json.loads(reply.text), provenance={"model": self.model.model_id})


def _correct(reading: int, *, setting: int = 1) -> int:
    return reading + setting


def _score(value: int, case: Case) -> dict[str, int]:
    return {"loss": abs(value - (case.value + 2))}


def _trial(sensor: Sensor | None, advisor: Advisor | None, **overrides: Any) -> Trial:
    rows = [Case(i, group=f"sensor-{i}") for i in range(6)]
    options: dict[str, Any] = dict(
        name="calibrate",
        version="sensor-v1",
        cases=rows[:4],
        qualification=rows[4:],
        initial={"setting": 1},
        space={"setting": [1, 2]},
        objective="minimize loss",
        measure=_score,
        trials=1,
    )
    if advisor is not None:
        options.update(strategies={"advisor": advisor}, search="advisor", budget=LIMITS)
    options.update(overrides)
    if sensor is None:
        return prepare(_correct, **options)
    return prepare_operation(invoke=sensor.invoke, **options)


def test_same_proposer_and_host_qualification_across_operation_and_callable() -> None:
    peer, advisor = Sensor(), Advisor()
    trial = _trial(peer, advisor)
    activity = Activity()
    activity.record_total("calibrate", calls=10, elapsed_ns=150)
    assert trial.plan["strategy_names"] == ("advisor",)
    assert select(activity, [trial], maximum_calls=11) is None
    selected = select(activity, [trial], maximum_calls=12)
    assert selected is not None and not peer.requests and not advisor.messages
    decision = selected.run()
    ((message,),) = advisor.messages
    prompt = json.loads(message["content"])
    assert prompt["excluded"] == [{"setting": 1}] and prompt["history"] == []
    assert "sensor-" not in message["content"] and "qualification" not in message["content"]
    assert len(peer.requests) == 12
    assert [d["input"] for d in peer.requests[-4:]] == [4, 5, 4, 5]
    (row,) = decision.result.experiments
    assert row["strategy"] == "advisor" and row["provenance"] == {"model": "offline-v1"}
    assert not decision.result.adopted and decision.fallback == {"setting": 1}
    native = _trial(None, Advisor()).run()
    assert native.config == decision.config == {"setting": 2}
    for result in (decision.result, native.result):
        assert result.improvements["qualification"]["metrics"]["loss"]["deltas"] == (1, 1)
        usage = result.resource_usage
        assert (usage["model_calls"], usage["tokens"], usage["cost_usd"]) == (1, 2, 0.001)
        assert (usage["evaluations"], usage["compute_units"]) == (4, 12)

    # Independent references changed. Keep the full first bill and decline the advice.
    review = trial.prepare_followup(
        [Case(i, i + 1, group=f"sensor-{i}") for i in (6, 7)],
        impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=0.1),
    )
    report = review.run()
    assert not report["accepted"] and not report["deployment_authorized"]
    assert report["costs"]["prior"] == 1.201 and report["costs"]["total"] == 1.601
    assert review.choice_for(8) == decision.fallback
    assert len(peer.requests) == 16 and len(advisor.messages) == 1


def test_builtin_operation_search_needs_no_provider_or_discretionary_spend() -> None:
    peer = Sensor()
    trial = _trial(peer, None)
    assert trial.plan["strategy_names"] == ()
    decision = trial.run()
    assert decision.config == {"setting": 2} and len(peer.requests) == 12
    usage = decision.result.resource_usage
    assert usage["tokens"] == usage["model_calls"] == usage["cost_usd"] == 0


def test_explicit_allowance_and_reservation_precede_proposal() -> None:
    peer, advisor = Sensor(), Advisor()
    with pytest.raises(ValueError, match="explicit resource allowance"):
        _trial(peer, advisor, budget=None)
    with pytest.raises(TypeError, match="propose"):
        _trial(peer, advisor, strategies={"advisor": object()})
    assert not peer.requests and not advisor.messages
    trial = _trial(peer, advisor, budget=replace(LIMITS, max_cost_usd=0.001))
    with pytest.raises(BudgetExceeded, match="cost_usd"):
        trial.run()
    assert len(peer.requests) == 4 and not advisor.messages


def test_proposer_cannot_add_controls_or_grant_permission() -> None:
    peer, advisor = Sensor(), Advisor()
    advisor.model = replace(advisor.model, generate=lambda _: Reply('{"setting":2,"deploy":true}'))
    with pytest.raises(ValueError, match="unknown or inactive"):
        _trial(peer, advisor).run()
    assert [d["config"] for d in peer.requests] == [{"setting": 1}] * 4


def test_cancellation_during_inference_stops_challenger_dispatch() -> None:
    peer, advisor = Sensor(), Advisor()

    def cancel(messages: Messages) -> Reply:
        trial.cancel()
        return advisor.suggest(messages)

    advisor.model = replace(advisor.model, generate=cancel)
    trial = _trial(peer, advisor)
    with pytest.raises(Cancelled):
        trial.run()
    assert len(advisor.messages) == 1 and len(peer.requests) == 4
    with pytest.raises(Cancelled):
        trial.choice()


def test_change_during_scoring_blocks_the_next_paid_proposal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    peer, advisor = Sensor(), Advisor()

    def score(value: int, case: Case) -> dict[str, int]:
        if case.value == 3:
            monkeypatch.setattr(Advisor, "propose", lambda *_: pytest.fail("changed source"))
        return _score(value, case)

    with pytest.raises(ValueError, match="implementation changed"):
        _trial(peer, advisor, measure=score).run()
    assert len(peer.requests) == 4 and not advisor.messages


def test_replay_reuses_the_invoice_only_for_the_same_proposer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    peer, advisor = Sensor(), Advisor()
    options = dict(profile=RSI.open(tmp_path), run_id="calibration", case_key=b"k" * 32)
    trial = _trial(peer, advisor, **options)
    result = trial.run().result
    assert _trial(peer, advisor, **options).run().result == result
    monkeypatch.setattr(Advisor, "propose", lambda *_: pytest.fail("stale replay"))
    with pytest.raises(ValueError, match="implementation changed"):
        trial.choice()
    changed = _trial(peer, advisor, **options)
    assert changed.plan["revision"] != trial.plan["revision"]
    with pytest.raises(ValueError, match="revision"):
        changed.run()
    assert len(peer.requests) == 12 and len(advisor.messages) == 1
