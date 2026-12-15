"""Consumer tests also run outside the checkout with an installed wheel."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from decimal import ROUND_DOWN, Inexact, localcontext
from importlib import import_module
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from librsi.autonomous import RSI
from librsi.cli import main
from librsi.discovery import DiscoveryLibrary
from librsi.distributed import ExperimentQueue
from librsi.errors import RSICapabilityError
from librsi.http import HTTPTokenPolicy, create_http_app
from librsi.identity import canonical_json, digest
from librsi.mcp import create_mcp_server
from librsi.resources import Ledger
from librsi.search import SearchContext
from librsi.service import RegisteredImprovements, ServiceLimits


@pytest.fixture
def provider(monkeypatch):
    # The operator module lives beside tests/, outside the installed package.
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return import_module("examples.provider_binding")


def _exercise(transport, directory, name, capsys, host):
    actions = ("plan", "improve", "history")
    run_id = "first-batch"
    if transport == "cli":
        args = ["--data-dir", str(directory), "autonomous"]
        factory = ["--factory", "examples.provider_binding:service"]
        documents = []
        for op in actions:
            run = ["--run-id", run_id] if op == "improve" else []
            assert main([*args, op, name, *factory, *run]) == 0
            documents.append(json.loads(capsys.readouterr().out))
        return documents
    if transport == "http":
        auth = HTTPTokenPolicy.from_tokens(mutate_token="operator")
        app = create_http_app(host, token_policy=auth, close_service=False)
        with TestClient(app, headers={"authorization": "Bearer operator"}) as client:
            path = f"/v1/autonomous/{name}/"
            responses = [
                client.post(path + "plan", json={}),
                client.post(path + "improve", json={"run_id": run_id}),
                client.get(path + "history"),
            ]
            assert [r.status_code for r in responses] == [200] * 3
            return [r.json() for r in responses]

    async def mcp():
        async with Client(create_mcp_server(host)) as client:
            answers = []
            for op in actions:
                params = {"name": name}
                if op == "improve":
                    params["run_id"] = run_id
                answer = await client.call_tool("librsi_autonomous_" + op, params)
                assert not answer.is_error
                answers.append(answer.structured_content)
            return answers

    assert transport == "mcp"
    return asyncio.run(mcp())


@pytest.mark.parametrize("first", ["cli", "http", "mcp"])
def test_consumer_programs_run_and_replay_on_every_transport(
    tmp_path, provider, capsys, monkeypatch, first
):
    # Starting with each transport in a fresh directory proves it can execute
    # both native programs, even if the other two only read an existing result.
    calls = []

    def counted(generate):
        def generate_once(messages):
            calls.append(canonical_json(messages))
            return generate(messages)

        return generate_once

    monkeypatch.setattr(provider, "_baker", counted(provider._baker))
    monkeypatch.setattr(provider, "_sorter", counted(provider._sorter))
    with provider.service(data_directory=str(tmp_path), limits=ServiceLimits()) as host:
        for name, method, family, policy, signals, units, gain in (
            ("bakery", "median-shortfall-v1", "jaz", "Bake 2 extra loaves.", [2, 2, 4], 61, 2),
            ("recycling", "clean-cutoff-v1", "dspy", "Recover scores at or above 50.", [49], 41, 1),
        ):
            calls.clear()
            results = _exercise(first, tmp_path, name, capsys, host)
            for other in sorted({"cli", "http", "mcp"} - {first}):
                assert _exercise(other, tmp_path, name, capsys, host) == results
            plan, run, history = [doc["data"] for doc in results]
            assert history == {"items": [run], "total": 1}
            assert plan["ready"] and plan["search_evaluations"] == 3
            assert plan["planned_samples"] == plan["model_calls"] == len(calls) == 20
            assert plan["cost_usd"] == 0.04
            assert all("demand" not in text and "clean" not in text for text in calls)
            usage = run["resource_usage"]
            assert usage["model_calls"] == 20 and usage["tokens"] == 100
            assert usage["cost_usd"] == 0.04 and usage["compute_units"] == units
            assert usage["evaluations"] == 8
            if name == "bakery":
                assert plan["objective"]["minimize"] == ["mismatch"]
                assert run["active"] == {"instructions": "Bake 0 extra loaves."}
            else:
                assert plan["objective"]["constraints"] == ["contaminants == 0"]
                assert run["active"] == {"instructions": "Recover scores at or above 100."}
                assert any(t["scores"][0] < 0 for t in run["experiments"])
            assert run["best_candidate"] == {"instructions": policy}
            assert run["disposition"] == "qualified"
            assert all(run["improvements"][s]["accepted"] for s in ("validation", "qualification"))
            assert run["search_strategies"] == ["random", method, "local"]
            extension = run["experiments"][1]
            assert extension["config"] == run["best_candidate"] and extension["reward"] > 0
            assert extension["forecast"]["observations"] == 1
            trace = extension["provenance"]
            queue = ExperimentQueue(tmp_path / "proposals.sqlite")
            report = queue.inspect(trace["experiment"])
            assert report["experiment"]["inputs"] == {"signals": signals}
            assert report["status"] == "succeeded"
            (attempt,) = report["attempts"]
            investigation = report["experiment"]["investigation"]
            assert attempt["receipt"] == trace["receipt"]
            assert attempt["worker"]["investigations"] == [investigation]
            assert attempt["worker"]["capabilities"] == [method]
            assert queue.usage(investigation)["charged"]["compute_units"] == 1
            profile = tmp_path / "autonomous" / digest(name)
            with DiscoveryLibrary(profile / "knowledge.sqlite", context="profile") as library:
                (entry,) = library.history()
                assert run["discoveries"] == [entry.root]
                assert entry.procedure == run["best_candidate"] and entry.family == family
                assert entry.gain == gain and entry.failure is None


def test_bound_authority_and_rates_are_not_client_options(tmp_path, provider):
    with provider.service(data_directory=str(tmp_path), limits=ServiceLimits()) as host:
        auth = HTTPTokenPolicy.from_tokens(apply_token="owner")
        app = create_http_app(host, token_policy=auth, close_service=False)
        with TestClient(app, headers={"authorization": "Bearer owner"}) as client:
            prefix = "/v1/autonomous/bakery/"
            for overrides in (
                {"objective": "maximize utility"},
                {"strategies": {"unreviewed": "plugin:factory"}},
                {"evaluator": "plugin:factory"},
                {"model_calls_per_sample": 0},
                {"cost_per_sample_usd": 0},
            ):
                assert client.post(prefix + "plan", json=overrides).status_code == 422
                body = {"run_id": "attempt", **overrides}
                assert client.post(prefix + "improve", json=body).status_code == 422
            body = {"run_id": "attempt", "adopt": True}
            assert client.post(prefix + "improve", json=body).status_code == 403

        async def schema():
            async with Client(create_mcp_server(host)) as client:
                tools = {t.name: t.input_schema for t in (await client.list_tools()).tools}
                assert set(tools["librsi_autonomous_plan"]["properties"]) == {"name"}
                assert set(tools["librsi_autonomous_improve"]["properties"]) == {"name", "run_id"}

        asyncio.run(schema())
        assert host.autonomous("history", "bakery")["data"]["total"] == 0
    assert not (tmp_path / "proposals.sqlite").exists()


def test_ambiguous_goals_and_invalid_declarations_fail_at_registration(tmp_path, provider):
    binding = provider.bakery(tmp_path)
    for text in (
        "",
        "reduce",
        "protect utility",
        "decrease error without exceeding cost",
        "minimize error\nmaximize speed",
        "mİnimize error",
    ):
        with pytest.raises(ValueError, match="direction"):
            replace(binding, objective=text)
    for options in (
        {"cost_per_sample_usd": float("nan")},
        {"cost_per_sample_usd": -1},
        {"model_calls_per_sample": True},
        {"model_calls_per_sample": 1.25},
        {"strategies": ["name"]},
        {"strategies": {"unbound": object()}},
        {"strategies": {"../other": object()}},
    ):
        with pytest.raises((ValueError, TypeError)):
            replace(binding, **options)
    original = dict(binding.strategies)
    protected = replace(binding, strategies=original, objective="Reduce cost.usd")
    original.clear()
    assert protected.objective.minimize == ("cost.usd",)
    assert protected.strategies == binding.strategies
    with pytest.raises(TypeError):
        protected.strategies["bad"] = object()


def test_worker_may_only_select_a_fixed_policy_index(tmp_path, provider, monkeypatch):
    for i, invalid in enumerate(
        ({"index": -1}, {"index": 11}, {"index": True}, {"index": 2, "adopt": True})
    ):
        binding = provider.bakery(tmp_path / str(i))
        (extension,) = binding.strategies.values()
        monkeypatch.setattr(provider, "_estimate", lambda job, ledger, out=invalid: out)
        ledger = Ledger(binding.budget)
        context = SearchContext(binding.target.domain, (), 0, ledger, 1)
        with pytest.raises(ValueError, match="unknown policy"):
            extension.propose(context)
        assert ledger.usage["compute_units"] == 1
        assert ledger.usage["model_calls"] == ledger.usage["evaluations"] == 0


def test_exact_planning_refuses_insufficient_rates_before_provider_or_storage(
    tmp_path, provider, monkeypatch
):
    def forbidden(_):
        pytest.fail("a blocked plan must never call a provider")

    monkeypatch.setattr(provider, "_baker", forbidden)
    original = provider.bakery(tmp_path)
    directory = tmp_path / "profile"
    with localcontext() as decimal:
        decimal.prec = 1
        decimal.rounding = ROUND_DOWN
        cost = "insufficient-estimated-cost-allowance"
        models = "insufficient-estimated-model-calls"
        for cap, calls, blockers in ((0.027, 14, [cost]), (0.028, 13, [models]), (0.028, 14, [])):
            # An ambient Decimal product would silently turn 0.028 into 0.02
            # on the first pass, then fail on the inexact-result trap.
            decimal.traps[Inexact] = cap == 0.028
            binding = replace(
                original,
                budget=replace(original.budget, max_cost_usd=cap, model_calls=calls),
            )
            registry = RegisteredImprovements(directory, [binding])
            plan = registry.request("plan", "bakery")["data"]
            assert plan["minimum_samples"] == 14 and plan["ready"] is (not blockers)
            assert plan["blockers"] == blockers
            assert plan["cost_usd"] == 0.04 and plan["model_calls"] == 20
            if blockers:
                with pytest.raises(RSICapabilityError):
                    registry.request("improve", "bakery", run_id="blocked")
    with pytest.raises(ValueError, match="finite reporting range"):
        RSI.open(directory).plan(
            target=original.target,
            objective=original.objective,
            evaluator=original.evaluator,
            development_cases=original.development_cases,
            qualification_cases=original.qualification_cases,
            budget=original.budget,
            cost_per_sample_usd=1e308,
        )
    assert not directory.exists() and not (tmp_path / "proposals.sqlite").exists()


def test_transferred_policy_is_retested_and_loses_on_fresh_contamination(tmp_path, provider):
    directory = tmp_path / "autonomous"
    original = provider.recycling(tmp_path)
    first = RegisteredImprovements(directory, [original])
    before = first.request("improve", original.name, run_id="first")["data"]
    changed = replace(original, strategies={"revised-v2": next(iter(original.strategies.values()))})
    with pytest.raises(RSICapabilityError):
        RegisteredImprovements(directory, [changed]).request(
            "improve", original.name, run_id="first"
        )
    with pytest.raises(RSICapabilityError):
        first.request("improve", original.name, run_id="reuse-held-out")
    new_batch = replace(
        original,
        validation_cases=[{"task": "57", "clean": True}, {"task": "59", "clean": True}],
        qualification_cases=[{"task": "51", "clean": False}, {"task": "50", "clean": True}],
    )
    second = RegisteredImprovements(directory, [new_batch])
    after = second.request("improve", original.name, run_id="next")["data"]
    transferred = after["experiments"][0]
    assert transferred["strategy"] == "transfer"
    assert transferred["forecast"]["source"] == before["discoveries"][0]
    assert transferred["config"] == after["best_candidate"] == before["best_candidate"]
    assert after["improvements"]["validation"]["accepted"]
    assert after["improvements"]["qualification"]["violations"] == ["contaminants"]
    assert after["disposition"] == "rejected" and after["active"] == before["active"]
    with DiscoveryLibrary(
        directory / digest(original.name) / "knowledge.sqlite", context="profile"
    ) as library:
        assert library.get(after["discoveries"][0]).failure == "rejected"
