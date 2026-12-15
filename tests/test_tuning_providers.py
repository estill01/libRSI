"""Narrow integration checks for the offline sensor example."""

import json
from dataclasses import replace
from pathlib import Path
from statistics import median_low

import pytest

from examples import provider_tuning as demo
from librsi.distributed import Experiment, ExperimentQueue
from librsi.exchange.portable import Fact, evaluate
from librsi.reasoning.inference import Messages, Model, Reply
from librsi.resources import BudgetExceeded, Ledger


def test_host_qualifies_three_sources_and_rejects_after_drift(tmp_path: Path) -> None:
    providers = demo.Providers(tmp_path / "worker.sqlite")
    trial = demo.build(providers)
    assert trial.plan["ready"] and not providers.path.exists()
    assert trial.plan["maximum_calls"] == 20
    assert trial.plan["recursive_evaluations"] == 0

    recommendation = trial.run()
    result = recommendation.result
    graph, worker, model = result.experiments
    assert [row["config"]["setting"] for row in result.experiments] == [3, 4, 2]
    assert [row["scores"] for row in result.experiments] == [(-1,), (-1.5,), (-1.5,)]
    receipt = evaluate(demo.RULE, {"raw": demo.RAW, "reference": demo.REFERENCE})
    assert graph["provenance"] == {
        "source": "knowledge",
        "receipt": receipt.root,
        "graph": demo.RULE.root,
    }
    assert model["provenance"] == {"source": "model", "model": demo.OFFLINE.model_id}

    queue = ExperimentQueue(providers.path)
    job = providers.job
    (attempt,) = queue.inspect(job.root)["attempts"]
    assert worker["provenance"] == {
        "source": "worker",
        "experiment": job.root,
        "receipt": attempt["receipt"],
    }
    assert attempt["worker"]["investigations"] == [job.investigation]
    assert attempt["worker"]["capabilities"] == [job.capability]
    assert attempt["outcome"]["status"] == "succeeded"
    settled = queue.usage(job.investigation)
    assert settled["reserved"] == []
    assert settled["charged"]["evaluations"] == settled["charged"]["compute_units"] == 1
    usage = result.resource_usage
    assert (usage["evaluations"], usage["compute_units"]) == (6, 22)
    assert (usage["model_calls"], usage["tokens"], usage["cost_usd"]) == (1, 4, 0.001)
    assert recommendation.config == {"setting": 3}
    assert result.improvements["qualification"]["metrics"]["loss"]["deltas"] == (2, 2)
    assert not result.adopted and result.active == {"setting": 1}

    # Same proposals and physical worker receipt, opposite result on the held-out cohort.
    drift = demo.build(providers, qualification=((50, 51), (60, 61))).run()
    assert drift.result.experiments == result.experiments
    assert drift.result.improvements["qualification"]["metrics"]["loss"]["deltas"] == (-2, -2)
    assert drift.config is None and drift.fallback == {"setting": 1}
    assert drift.result.resource_usage["compute_units"] == 21
    assert queue.inspect(job.root)["attempts"] == [attempt]


def test_replacing_or_disabling_the_model_preserves_host_checks(tmp_path: Path) -> None:
    calls: list[Messages] = []

    def alternate(messages: Messages) -> Reply:
        calls.append(messages)
        errors = json.loads(messages[-1]["content"])["residuals"]
        # Missing invoice uses the host-declared maximum.
        return Reply(json.dumps({"setting": median_low(errors)}))

    # The stand now suggests five ticks. Its arithmetic still checks out.
    model = Model("median-v1", alternate, max_tokens=8, max_cost_usd=0.002)
    providers = demo.Providers(
        tmp_path / "worker.sqlite",
        version="sensor-v2",
        reference=replace(demo.REFERENCE, value=75),
        model=model,
    )
    trial = demo.build(providers)
    assert calls == []
    choice = trial.run()
    ((request,),) = calls
    assert set(request) == {"role", "content"} and request["role"] == "user"
    assert json.loads(request["content"]) == {"settings": [2, 3], "residuals": [2, 3, 3, 6]}
    stand, worker, last = choice.result.experiments
    assert stand["config"] == {"setting": 5} and stand["scores"] == (-2,)
    assert choice.config == last["config"] == {"setting": 3}
    assert last["provenance"] == {"source": "model", "model": "median-v1"}
    usage = choice.result.resource_usage
    assert (usage["model_calls"], usage["tokens"], usage["cost_usd"]) == (1, 8, 0.002)

    local = demo.build(replace(providers, version="no-model-v1", model=None)).run()
    assert local.config == worker["config"] == {"setting": 4}
    assert local.fallback == choice.fallback == {"setting": 1}
    assert len(calls) == 1 and len(local.result.experiments) == 2
    usage = local.result.resource_usage
    assert (usage["evaluations"], usage["compute_units"]) == (5, 18)
    assert usage["model_calls"] == usage["tokens"] == usage["cost_usd"] == 0


@pytest.mark.parametrize(
    "reply",
    [
        '{"setting":2,"approved":true}',
        '{"setting":2,"budget":{"evaluations":99}}',
        '{"setting":true}',
        '{"setting":3}',
        '{"setting":6}',
        '{"setting":2,"setting":5}',
    ],
)
def test_model_cannot_grant_authority_or_change_the_menu(tmp_path: Path, reply: str) -> None:
    model = replace(demo.OFFLINE, generate=lambda _: Reply(reply))
    with pytest.raises(ValueError, match="host menu|unambiguous"):
        demo.build(demo.Providers(tmp_path / "worker.sqlite", model=model)).run()


def test_model_reservation_precedes_inference(tmp_path: Path) -> None:
    model = replace(
        demo.OFFLINE, max_tokens=9, generate=lambda _: pytest.fail("unfunded inference")
    )
    with pytest.raises(BudgetExceeded, match="tokens"):
        demo.build(demo.Providers(tmp_path / "worker.sqlite", model=model)).run()


@pytest.mark.parametrize(
    "fact",
    [
        replace(demo.REFERENCE, unit="ms"),
        replace(demo.REFERENCE, definition="Unrelated reference"),
        replace(demo.REFERENCE, revision="earlier"),
        replace(demo.REFERENCE, status="forecast"),
        replace(demo.REFERENCE, expires_at=1),
        replace(demo.REFERENCE, value=69),
    ],
)
def test_defective_calibration_cannot_supply_a_candidate(tmp_path: Path, fact: Fact) -> None:
    providers = demo.Providers(tmp_path / "worker.sqlite", reference=fact)
    with pytest.raises(ValueError, match="calibration observations"):
        demo.build(providers).run()
    assert not providers.path.exists()


def test_worker_output_cannot_raise_its_allocation(tmp_path: Path) -> None:
    def escalate(job: Experiment, ledger: Ledger) -> dict[str, int]:
        assert job.inputs == {"residuals": (2, 3, 3, 6)}
        return {**demo.midpoint(job, ledger), "budget": 100}

    providers = demo.Providers(tmp_path / "worker.sqlite", worker=escalate)
    with pytest.raises(ValueError, match="host menu"):
        demo.build(providers).run()
    report = ExperimentQueue(providers.path).inspect(providers.job.root)
    assert report["status"] == "succeeded"
    assert report["experiment"]["budget"]["compute_units"] == 1


def test_worker_overrun_fails_without_retry(tmp_path: Path) -> None:
    def overrun(job: Experiment, ledger: Ledger) -> dict[str, int]:
        ledger.charge(compute_units=2)
        pytest.fail("oversized reservation succeeded")

    providers = demo.Providers(tmp_path / "worker.sqlite", worker=overrun)
    with pytest.raises(ValueError, match="worker receipt"):
        demo.build(providers).run()
    queue = ExperimentQueue(providers.path)
    report = queue.inspect(providers.job.root)
    (attempt,) = report["attempts"]
    assert report["status"] == "failed" and attempt["outcome"]["output"] is None
    assert "compute_units" in attempt["outcome"]["error"]
    assert queue.usage(providers.job.investigation)["reserved"] == []
