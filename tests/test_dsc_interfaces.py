"""B46. The local owner and remote projections use one discovery contract."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from examples.discovery_project import GOAL, fixture
from librsi.cli import main
from librsi.discovery.client import Discovery
from librsi.discovery.consumer import main as consume
from librsi.discovery.consumer import reproduce
from librsi.discovery.contracts import DiscoverySpec
from librsi.discovery.handoff import open_handoff
from librsi.discovery.onboarding import DiscoveryTarget, inspect_project
from librsi.discovery.reporting import decision_card, explain, public
from librsi.errors import RSICapabilityError
from librsi.http import HTTPTokenPolicy, create_http_app
from librsi.identity import digest
from librsi.mcp import create_mcp_server
from librsi.service import LibRSIService, RegisteredDiscovery, ServiceLimits
from librsi.sessions import (
    Batch,
    Case,
    Cohort,
    Cohorts,
    Criterion,
    Goal,
    Host,
    Policy,
    Request,
    Route,
    Schedule,
    Scope,
    Sessions,
)
from tests.test_dsc_controller import _scoped
from tests.test_dsc_information import _adapter, _inquiry
from tests.test_dsc_onboarding import _require_runner
from tests.test_goal_contracts import ACCURACY, SECRET, session_host

_INTENT = "Increase accuracy by 10% relative to the current version."


def _host(**kwargs: Any) -> Host:
    return replace(session_host(), discovery=DiscoverySpec("registered-v1", "operator"), **kwargs)


def trusted_factory(*, data_directory: str, limits: ServiceLimits) -> LibRSIService:
    return LibRSIService.local(data_directory, discovery_targets={"app": _host()}, limits=limits)


def scoped_factory(*, data_directory: str, limits: ServiceLimits) -> LibRSIService:
    return LibRSIService.local(data_directory, discovery_targets={"app": _scoped()}, limits=limits)


def test_dsc_065_api(tmp_path: Path) -> None:
    _require_runner()
    source = tmp_path / "original"
    fixture(source, seed=6501)
    state = tmp_path / "profile"
    discovery = Discovery.project(state, source)
    plan = discovery.preview("project", GOAL)
    assert (
        not state.exists()
        and plan["ready"]
        and plan["inventory"]["entry_points"] == ["demand:peak"]
    )
    assert plan["projected_cost"]["minimum"]["evaluations"] == 10
    report = discovery.run("project", GOAL, request_id="first", plan_root=plan["root"])
    assert report["target_met"] and report["audit_supported"]
    assert report["active"] == {"selector": "sorted"} and report["recommended"] == {
        "selector": "max"
    }
    assert report["best"]["metrics"]["behavior"]["failed_cases"] == 0
    reopened = Discovery.project(state, source)
    assert reopened.status("project", "first")["spent"] == {"dollars": 0, "evaluations": 10}
    assert reopened.report("project", "first")["outcome_root"] == report["outcome_root"]
    replay = reopened.replay("project", "first")
    assert replay["invoice"]["spent"] == report["spent"] and len(replay["decisions"]) == 1
    test_file = source / "test_peak.py"
    test_file.write_text("from demand import peak\n")
    assert (
        "trusted literal tests"
        in Discovery.project(state, source).preview("project", GOAL)["questions"][0]
    )
    with pytest.raises(RSICapabilityError):
        reopened.run("project", GOAL, request_id="changed", plan_root=plan["root"])
    test_file.unlink()
    missing = Discovery.project(tmp_path / "unused", source)
    assert "trusted tests" in missing.preview("project", GOAL)["questions"][0]
    assert not (tmp_path / "unused").exists()
    with pytest.raises(ValueError):
        Discovery.project(source / "inside", source)


def test_dsc_066_transports(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    d = Discovery(tmp_path, {"app": _host()})
    req = Request(_INTENT)
    preview = d.preview("app", req)
    payload = {
        "schema_version": 1,
        "request": req.to_dict(),
        "request_id": "once",
        "plan_root": preview["root"],
    }
    client = d.run("app", req, request_id="once", plan_root=preview["root"])
    assert SECRET not in json.dumps(client)
    assert client["spent"] == {"dollars": 4, "model_calls": 0}
    source = tmp_path / "command.json"
    source.write_text(json.dumps(payload))
    argv = [
        "--data-dir",
        str(tmp_path),
        "discovery",
        "run",
        "app",
        "--factory",
        f"{__name__}:trusted_factory",
        "--input",
        str(source),
    ]
    assert main(argv) == 0
    assert json.loads(capsys.readouterr().out)["data"] == client
    assert main([*argv, "--human"]) == 0
    assert "10 percentage points" in capsys.readouterr().out
    version = {**payload, "plan_root": "different"}
    source.write_text(json.dumps(version))
    assert main(argv) == 2 and "stale" in capsys.readouterr().err
    with pytest.raises(ValueError, match="stale"):
        d.run("app", req, request_id="once", plan_root="wrong")
    with pytest.raises(ValueError):
        d.preview("../app", req)
    with pytest.raises(PermissionError):
        d.preview("app", Request(target="/tmp/foreign/project"))
    with pytest.raises(PermissionError):
        d.preview("app", Request(caps={"dollars": 101}))
    foreign = Discovery(
        tmp_path,
        {
            "app": replace(
                _host(), discovery=DiscoverySpec("registered-v1", "operator", profile="other")
            )
        },
    )
    with pytest.raises(ValueError, match="stale"):
        foreign.run("app", req, request_id="once", plan_root=preview["root"])
    with pytest.raises(RSICapabilityError):
        foreign.report("app", "once")
    tokens = HTTPTokenPolicy.from_tokens(read_token="r", mutate_token="m")
    url = "/v1/discovery/app/"
    mutate = {"authorization": "Bearer m"}
    read = {"authorization": "Bearer r"}
    with trusted_factory(data_directory=str(tmp_path), limits=ServiceLimits()) as service:
        assert service.capabilities()["data"]["discovery_targets"] == ["app"]
        with TestClient(create_http_app(service, token_policy=tokens, close_service=False)) as http:
            assert http.post(url + "run", json=payload, headers=mutate).json()["data"] == client
            assert http.post(url + "run", json=payload, headers=read).status_code == 403
            assert http.post(url + "run", json=version, headers=mutate).status_code == 400
            assert (
                http.post(
                    url + "run", json={**payload, "profile": "foreign"}, headers=mutate
                ).status_code
                == 400
            )
            assert (
                http.post(
                    url + "run", json={**payload, "request": {"target": "./secret"}}, headers=mutate
                ).status_code
                == 403
            )
            assert http.post(url + "report", json={"request_id": "once"}).status_code == 403
            shared = http.post(url + "report", json={"request_id": "once"}, headers=read).json()[
                "data"
            ]
            assert "checkpoint" not in shared and shared["review"] == client["review"]
            export = http.post(url + "export", json={"request_id": "once"}, headers=read).json()[
                "data"
            ]
            assert "artifact" not in export and export["root"] == d.export("app", "once")["root"]

        async def exercise() -> None:
            async with Client(create_mcp_server(service)) as mcp:
                reply = await mcp.call_tool(
                    "librsi_discovery", {"name": "app", "operation": "run", "payload": payload}
                )
                assert reply.structured_content and reply.structured_content["data"] == client
                for bad in (version, {**payload, "path": "."}, {**payload, "actor": "foreign"}):
                    result = await mcp.call_tool(
                        "librsi_discovery",
                        {"name": "app", "operation": "run", "payload": bad},
                    )
                    assert result.is_error

        asyncio.run(exercise())
    assert d.replay("app", "once")["invoice"]["spent"]["dollars"] == 4


def test_dsc_067_report(tmp_path: Path) -> None:
    d = Discovery(tmp_path, {"app": _host()})
    req = Request("Increase accuracy by 20 percentage points")
    plan = d.preview("app", req)
    report = d.run("app", req, request_id="miss", plan_root=plan["root"])
    assert not report["review"]["milestone"]["met"] and "unconfirmed" in report["summary"]
    charges = sum(r["actual"]["dollars"] for r in report["receipts"])
    assert report["review"]["spent"]["dollars"] == charges == report["spent"]["dollars"]
    with pytest.raises(ValueError, match="receipt"):
        decision_card({**report, "spent": {"dollars": 0}})
    # Aggregate once across stages. A rounded subtotal added to another
    # subtotal can differ from the sum of the original decimal invoices.
    charges_by_action = [
        {
            "action_id": str(i),
            "stage": "search" if i < 2 else "audit",
            "status": "settled",
            "actual": {"dollars": bill, "memory_mb": i + 1},
        }
        for i, bill in enumerate((1, 1.2e-16, 1.2e-16))
    ]
    accurate = {"dollars": 1.0000000000000002, "memory_mb": 3}
    reconciled = decision_card(
        {
            **report,
            "receipts": [*charges_by_action, charges_by_action[0]],
            "spent": accurate,
        }
    )
    assert reconciled["spent"] == accurate
    assert reconciled["by_stage"]["search"]["memory_mb"] == 2
    with pytest.raises(ValueError, match="conflicting"):
        decision_card(
            {**report, "receipts": [*charges_by_action, {**charges_by_action[0], "actual": {}}]}
        )

    def fresh(name: str) -> Cohort:
        return Cohort(name, [Case(f"{name}{i}", {"ticket": f"{name}{i}"}) for i in range(10)])

    cohorts = Cohorts(
        fresh("dev-fresh"),
        [fresh("confirm-fresh")],
        [fresh("verify-fresh")],
        [fresh("audit-fresh")],
    )
    d = Discovery(tmp_path, {"other": _host(cohorts=cohorts)})
    goal = Goal((Criterion(ACCURACY, scope="subgroup", subgroup="all"),))
    plan = d.preview("other", goal)
    measured = d.run("other", goal, request_id="ok", plan_root=plan["root"])
    card = measured["review"]
    row = card["measured"]["accuracy"]
    assert row["change"] == pytest.approx(
        (row["numerator"] - row["baseline_numerator"]) / row["denominator"]
    )
    assert card["subgroups"]["accuracy"]["subgroup"] == "all"
    assert "forecast" in card["hypothetical"] and "forecast" not in row
    pending = {"id": "question-3", "source": "oracle", "kind": "adjudicate", "status": "delayed"}
    # Reconstruct a controller snapshot with a delayed answer and an unfunded alternative.
    staged = {
        **measured,
        "discovery": {
            "questions": [pending],
            "next": [
                {
                    "name": "adjudication",
                    "kind": "acquire",
                    "funded": False,
                    "cost": {"dollars": 160},
                }
            ],
            "diagnosis": {"recommended": "retrieval"},
        },
        "receipts": [
            *measured["receipts"],
            {"action_id": "pending", "stage": "acquisition", "status": "dispatched"},
        ],
    }
    draft = decision_card(staged)
    assert draft["pending"] == ["pending"] and draft["ceilings"]["status"] == "unknown"
    summary = explain(draft)
    assert all(
        token in summary for token in ("question-3", "delayed", "unfunded", "unknown", "retrieval")
    )
    assert public(
        {
            "raw_prompt": "private",
            "rows": [{"answer": "hidden"}],
            "prompt": "do not share",
            "review": draft,
        },
        "read",
    ) == {"review": draft}
    assert SECRET not in json.dumps(measured)


def test_dsc_068_handoff(tmp_path: Path) -> None:
    d = Discovery(tmp_path, {"app": _host(), "blocked": _host()})
    with pytest.raises(KeyError):
        d.status("missing", "first")
    for name, intent in (
        ("app", _INTENT),
        ("blocked", "Increase accuracy by 20 percentage points"),
    ):
        preview = d.preview(name, intent)
        report = d.run(name, intent, request_id="first", plan_root=preview["root"])
        export = d.export(name, "first")
        if name == "blocked":
            assert export["status"] == "no-change" and export["blockers"] and export["next_steps"]
            with pytest.raises(ValueError, match="qualified"):
                open_handoff(export, expected_root=export["root"])
            continue
        assert export["status"] == "qualified" and not export["applied"]
        assert export["artifact_root"] == digest(report["recommended"])
        assert export["target_root"] == report["active_version"]
        artifact = open_handoff(json.loads(json.dumps(export)), expected_root=export["root"])
        current = report["baseline"]
        inputs = {"goal": report["goal_root"], "environment": "registered-v1"}
        candidate = artifact.apply(current, **inputs)
        assert candidate == report["recommended"] and artifact.undo(candidate, **inputs) == current
        with pytest.raises(ValueError, match="manifest"):
            open_handoff({**export, "applied": True}, expected_root=export["root"])
        with pytest.raises(ValueError, match="wrong artifact"):
            open_handoff({**export, "configuration": {"depth": 2}}, expected_root=export["root"])
        with pytest.raises(PermissionError):
            d.apply(
                "app",
                "first",
                artifact_root=export["artifact_root"],
                target_root=report["active_version"],
                approval_id="declined",
            )


def test_dsc_069_docs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _require_runner()
    guide = Path(__file__).parents[1] / "docs" / "discovery-guide.md"
    fence = chr(96) * 3
    snippets = guide.read_text().split(fence + "python\n")
    # The first code block is a copyable integration against an independent project.
    source = tmp_path / "original"
    source.mkdir()
    (source / "selection.py").write_text("def coldest(probes):\n    return sorted(probes)[0]\n")
    assertions = "".join(
        f"    assert coldest([19, 12, {j}, -9, 20, -5]) == -9\n" for j in range(12)
    )
    test = source / "test_selection.py"
    test.write_text("from selection import coldest\ndef test_temperatures():\n" + assertions)
    scope: dict[str, Any] = {"source": source, "profile": tmp_path / "profile"}
    started = time.monotonic()
    exec(compile(snippets[1].split(fence)[0], str(guide), "exec"), scope)
    assert time.monotonic() > started
    bundle: dict[str, Any] = scope["bundle"]
    assert (
        bundle["status"] == "qualified"
        and bundle["artifact"]["candidate"]["selection.py"].find("min(probes)") > 0
    )
    assert scope["plan"]["questions"] == [] and scope["report"]["spent"] == {
        "evaluations": 10,
        "dollars": 0,
    }
    assert inspect_project(source).root == bundle["source_root"]
    with pytest.raises(ValueError, match="patch"):
        open_handoff({**bundle, "patch": "bad"}, expected_root=bundle["root"])
    with pytest.raises(ValueError, match="outside"):
        reproduce(bundle, source, source / "child", expected_root=bundle["root"])
    manifest = tmp_path / "private.json"
    manifest.write_text(json.dumps(bundle))
    excluded = source / "outside.py"
    excluded.write_text("raise AssertionError()\n")
    with pytest.raises(ValueError):
        reproduce(bundle, source, tmp_path / "moved", expected_root=bundle["root"])
    assert not (tmp_path / "moved").exists()
    verified = tmp_path / "verified"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "consumer",
            "verify",
            str(manifest),
            str(source),
            str(verified),
            "--root",
            bundle["root"],
            "--exclude",
            excluded.name,
        ],
    )
    consume()
    checked = json.loads(capsys.readouterr().out)
    assert checked["root"] == bundle["candidate_root"] and not (verified / excluded.name).exists()
    restored = reproduce(
        bundle, verified, tmp_path / "restored", expected_root=bundle["root"], undo=True
    )
    assert restored["source_root"] == bundle["source_root"]
    test.unlink()
    partial = Discovery.project(tmp_path / "scratch", source)
    assert partial.preview("project", GOAL)["status"] == "needs-information"
    with pytest.raises(KeyError):
        partial.report("project", "first")


def test_discovery_stops_on_partial_or_inconsistent_regression_suite(tmp_path: Path) -> None:
    src, dst = tmp_path / "src", tmp_path / "state"
    fixture(src, seed=78311)
    tests = src / "test_peak.py"
    original = tests.read_text()
    for modified in (
        original.replace("from demand", "from other"),
        original.replace("def test_peak", "from other import peak\ndef test_peak"),
        original.replace("def test_peak():", "def test_peak(*args):"),
        original.replace("    assert", "    pass\n    assert", 1),
        original.replace(" == ", " != ", 1),
        original + "\n" + original.splitlines()[-1],
        "from demand import peak\ndef test_peak():\n    assert peak(['a']) == 1\n",
    ):
        tests.write_text(modified)
        draft = Discovery.project(dst, src).preview("project", GOAL)
        assert "literal tests" in draft["questions"][0] and not dst.exists()
    tests.write_text(original)
    app = src / "demand.py"
    original = app.read_text()
    for modified in (
        "def peak(x):return sorted(x)[1]",
        "def peak(x, y):return sorted(x)[1]",
        "def peak(min):return sorted(min)[-1]",
        "def peak(x):return sorted(x)[0]\nprint('unsupported')",
    ):
        app.write_text(modified)
        draft = Discovery.project(dst, src).preview("project", GOAL)
        assert "single-argument" in draft["questions"][0] and not dst.exists()
    _require_runner()
    app.write_text(original)
    tests.write_text(
        "from demand import peak\ndef test_inconsistent():\n"
        + "".join(f"    assert peak([1, 8, {n}]) == 0\n" for n in range(8))
    )
    d = Discovery.project(dst, src)
    plan = d.preview("project", GOAL)
    rejected = d.run("project", GOAL, request_id="bad", plan_root=plan["root"])
    assert not rejected["audit_supported"] and rejected["round_count"] == 0
    assert rejected["spent"]["evaluations"] <= 2
    assert d.export("project", "bad")["status"] == "no-change"


def test_discovery_lifecycle_roles(tmp_path: Path) -> None:
    host = _host(
        schedule=Schedule(
            cadence=10, period_seconds=60, period_caps={"dollars": 100}, expires_at=4102444800
        )
    )
    d = Discovery(tmp_path, {"app": host})
    plan = d.preview("app", _INTENT)

    def begin(sid: str) -> dict:
        result = d.run("app", _INTENT, request_id=sid, plan_root=plan["root"])
        assert result["status"] == "running" and result["spent"]["dollars"] == 0
        return d.pause("app", sid)

    paused = begin("one")
    assert paused["status"] == "paused"
    assert d.decline("app", "one", checkpoint=paused["checkpoint"])["status"] in (
        "completed",
        "cancelled",
    )
    paused = begin("two")
    assert (
        d.resume("app", "two", checkpoint=paused["checkpoint"], approval_id="yes", amount=4)[
            "status"
        ]
        == "running"
    )
    assert d.cancel("app", "two")["status"] == "cancelled"
    mutate = Discovery(tmp_path, {"app": host}, role="mutate")
    with pytest.raises(PermissionError):
        mutate.answer(
            "app",
            "two",
            question_id="q",
            source="oracle",
            version="1",
            respondent="owner",
            reference="ref",
            actual={"dollars": 1},
        )
    with pytest.raises(PermissionError):
        mutate.reconcile("app", "two", action_id="a", actual={"dollars": 1})
    with pytest.raises(PermissionError):
        mutate.rollback("app", "two", artifact_root="a", approval_id="no")
    with pytest.raises(RSICapabilityError):
        mutate.monitor("app", "two")
    with pytest.raises(ValueError, match="version"):
        RegisteredDiscovery(tmp_path, {"app": host}).request(
            "report", "app", {"schema_version": True}
        )
    with LibRSIService.local(tmp_path) as empty, pytest.raises(RSICapabilityError):
        empty.discovery("report", "app", {})


def test_discovery_scheduled_trigger_and_worker(tmp_path: Path) -> None:
    scheduled = _host(
        schedule=Schedule(
            cadence=60,
            period_seconds=3600,
            period_caps={"dollars": 100},
            expires_at=4102444800,
            start_at=4000000000,
        ),
        policy=Policy(on_target="stop"),
    )
    targets = {"app": scheduled, "manual": _host()}
    owner = Discovery(tmp_path, targets)
    mutate = Discovery(tmp_path, targets, role="mutate")
    plan = owner.preview("app", _INTENT)
    owner.run("app", _INTENT, request_id="once", plan_root=plan["root"])
    with pytest.raises(PermissionError):
        owner.run_due("manual", "once", worker="worker")
    with pytest.raises(PermissionError):
        mutate.run_due("app", "once", worker="worker")
    with pytest.raises(PermissionError):
        mutate.trigger("app", "once", trigger_id="event")
    assert owner.run_due("app", "once", worker="initial")["round_count"] == 0
    tokens = HTTPTokenPolicy.from_tokens(mutate_token="m", apply_token="a")
    with (
        LibRSIService.local(tmp_path, discovery_targets=targets) as service,
        TestClient(create_http_app(service, token_policy=tokens, close_service=False)) as client,
    ):
        url = "/v1/discovery/app/trigger"
        payload = {"request_id": "once", "trigger_id": "event"}
        assert (
            client.post(url, json=payload, headers={"authorization": "Bearer m"}).status_code == 403
        )
        assert (
            client.post(url, json=payload, headers={"authorization": "Bearer a"}).status_code == 200
        )
    restarted = Discovery(tmp_path, targets)
    result = restarted.run_due("app", "once", worker="one")
    assert result["audit_supported"] and result["spent"]["dollars"] == 4
    restarted.trigger("app", "once", trigger_id="event")
    assert restarted.run_due("app", "once", worker="two")["receipts"] == result["receipts"]


@pytest.mark.parametrize("accept", [False, True])
def test_discovery_review_scope_transports(
    tmp_path: Path, accept: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    host = _scoped()
    targets = {"app": host}
    owner = Discovery(tmp_path, targets)
    plan = owner.preview("app", Request())
    waiting = owner.run("app", Request(), request_id="one", plan_root=plan["root"])
    assert waiting["status"] == "paused" and "review_scope" in waiting["summary"]
    change = waiting["discovery"]["scope_review"]
    assert change["space"]["level"] == "architecture" and change["method"] == "replace"
    assert change["risks"] and change["checks"] and change["alternatives"]
    (offer,) = waiting["discovery"]["next"]
    assert offer["scope_plan"] == change["plan"] and offer["cost"] == {"dollars": 11}
    assert offer["funded"] and offer["requires_approval"] and not offer["authorized"]
    assert "replace is funded at 11 dollars" in waiting["summary"]
    assert (
        "explicit owner consent" in waiting["summary"]
        and "replace is unfunded" not in waiting["summary"]
    )
    decision: dict[str, Any] = dict(
        plan=change["plan"], checkpoint=waiting["checkpoint"], approval_id="review-1", accept=accept
    )
    with pytest.raises(PermissionError):
        Discovery(tmp_path, targets, role="mutate").review_scope("app", "one", **decision)
    with pytest.raises(RSICapabilityError):
        owner.review_scope("app", "one", **{**decision, "plan": "stale"})
    payload = {"request_id": "one", **decision}
    tokens = HTTPTokenPolicy.from_tokens(read_token="r", mutate_token="m", apply_token="a")
    with scoped_factory(data_directory=str(tmp_path), limits=ServiceLimits()) as service:
        with TestClient(create_http_app(service, token_policy=tokens, close_service=False)) as http:
            url = "/v1/discovery/app/"
            public_report = http.post(
                url + "report", json={"request_id": "one"}, headers={"authorization": "Bearer r"}
            ).json()["data"]
            assert public_report["discovery"]["scope_review"] == change
            assert public_report["discovery"]["next"] == [offer]
            assert "checkpoint" not in public_report
            op = url + "review_scope"
            assert (
                http.post(op, json=payload, headers={"authorization": "Bearer m"}).status_code
                == 403
            )
            auth = {"authorization": "Bearer a"}
            for invalid in (0, "true", None):
                assert (
                    http.post(op, json={**payload, "accept": invalid}, headers=auth).status_code
                    == 400
                )
            assert owner.status("app", "one")["spent"] == waiting["spent"]
            result = http.post(op, json=payload, headers=auth).json()["data"]
        assert result["status"] == "completed" and result["caps"] == waiting["caps"]
        assert result["recommended"] == {"variant": 2 if accept else 1}
        assert result["spent"] == {"dollars": 21 if accept else 11}
        assert owner.review_scope("app", "one", **decision)["spent"] == result["spent"]

        async def replay_decision() -> None:
            async with Client(create_mcp_server(service, discovery_role="apply")) as mcp:
                response = await mcp.call_tool(
                    "librsi_discovery",
                    {"name": "app", "operation": "review_scope", "payload": payload},
                )
                assert response.structured_content
                assert response.structured_content["data"]["outcome_root"] == result["outcome_root"]

        asyncio.run(replay_decision())
    command = tmp_path / "scope.json"
    command.write_text(json.dumps(payload))
    assert (
        main(
            [
                "--data-dir",
                str(tmp_path),
                "discovery",
                "review_scope",
                "app",
                "--factory",
                f"{__name__}:scoped_factory",
                "--input",
                str(command),
                "--apply",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["data"]["spent"] == result["spent"]


def test_discovery_scope_funding_is_offer_specific_and_expires(tmp_path: Path) -> None:
    host = _scoped()
    spec = host.discovery
    assert spec is not None
    action = replace(spec.actions["replace"], requires=())
    # Two configurations of the same method. Only the selected one may use
    # the approved allowance, which exactly covers the action and final audit.
    host = replace(
        host,
        routes=(Route("replace", expected_gain=0.01), Route("replace", expected_gain=0.14)),
        discovery=replace(spec, actions={"replace": action}),
        caps={"dollars": 11},
        expires_at=10,
    )
    now = 1
    with Sessions(tmp_path, host, clock=lambda: now) as sessions:
        paused = sessions.start("case", Request())
        offer = paused["discovery"]["scope_review"]
        alternatives = paused["discovery"]["next"]
        assert len(alternatives) == 2
        (selected,) = [item for item in alternatives if item["funded"]]
        assert selected["scope_plan"] == offer["plan"]
        assert selected["name"] == f"replace@{offer['candidate_root']}"
        assert not any(item["authorized"] for item in alternatives)
        now = 12
        expired = sessions.report("case")
        assert expired["expired"] and expired["spent"] == paused["spent"] == {"dollars": 0}
        assert not any(item["funded"] for item in expired["discovery"]["next"])
        assert "explicit owner consent" not in explain(decision_card(expired))


def test_discovery_public_projections_hide_private_material(tmp_path: Path) -> None:
    choices = [{"nested": {"v": "SENTINEL-A"}}, {"nested": {"v": "SENTINEL-B"}}]

    def evaluate(config, group) -> Batch:
        return Batch(
            [{"accuracy": int(config["variant"] == choices[1])} for _ in group.cases],
            evidence={"debug": "SENTINEL-E"},
        )

    host = replace(
        session_host(),
        discovery=DiscoverySpec(
            "registered-v1",
            "operator",
            dependencies={"pin": "SENTINEL-P"},
            features={"input": "SENTINEL-F"},
        ),
        scope=Scope({"variant": choices}),
        initial={"variant": choices[0]},
        candidates=({"variant": choices[1]},),
        routes=(Route("prompt-only"),),
        evaluate=evaluate,
    )
    bindings = {"app": host}
    with pytest.raises(ValueError, match="discovery_targets"):
        LibRSIService.local(tmp_path, session_hosts=bindings)
    with LibRSIService.local(tmp_path, discovery_targets=bindings) as service:
        request = {"request": Request().to_dict()}
        preview = service.discovery("preview", "app", request)
        sid = {"request_id": "once"}
        submitted = {**sid, **request, "plan_root": preview["data"]["root"]}
        for role in ("read", "mutate", "apply"):
            if role != "read":
                report = service.discovery("run", "app", submitted, role=role)
                assert report["data"]["audit_supported"]
                assert "SENTINEL" not in json.dumps(report)
        for role in ("read", "mutate", "apply"):
            for op in ("preview", "report", "replay", "status", "export"):
                response = service.discovery(
                    op, "app", request if op == "preview" else sid, role=role
                )
                assert "SENTINEL" not in json.dumps(response)
                if op == "export":
                    assert response["data"]["status"] == "qualified"
                    assert "artifact" not in response["data"]
                if op == "replay":
                    event = response["data"]["decisions"][0]
                    assert "prompt-only" in event["costs"] and "evidence" in event
                    assert event["id"] == digest(
                        {
                            k: v
                            for k, v in event.items()
                            if k not in ("id", "outcome", "result", "invoice")
                        }
                    )
            exported = Discovery(tmp_path, bindings, role=role).export("app", "once")
            assert ("artifact" in exported) == (role == "apply")


def test_discovery_profile_shares_split_claims_across_aliases(tmp_path: Path) -> None:
    original = _host()
    request = Request()
    first = Discovery(tmp_path, {"first": original})
    preview = first.preview("first", request)
    result = first.run("first", request, request_id="same", plan_root=preview["root"])
    assert result["session_id"] == "same" and result["audit_supported"]
    calls = []

    def evaluate(config, panel):
        calls.append(panel.name)
        return original.evaluate(config, panel)

    renamed = replace(
        original,
        target_id="renamed",
        evaluate=evaluate,
        cohorts=replace(
            original.cohorts,
            development=Cohort("dev2", (Case("alias", "translated", ancestors=("audit-0",)),)),
            audits=(Cohort("audit2", (Case("audit-new", "fresh"),)),),
        ),
    )
    # A new process can install a different set of names. An ancestor's
    # protected role still holds, even if the target and request are renamed.
    alias = Discovery(tmp_path, {"second": renamed, "duplicate": original})
    with pytest.raises(RSICapabilityError):
        alias.status("duplicate", "same")
    blocked = alias.preview("second", request)
    with pytest.raises(RSICapabilityError) as failure:
        alias.run("second", request, request_id="same", plan_root=blocked["root"])
    assert "lineage" in str(failure.value.__cause__) and not calls
    assert (
        first.replay("first", "same")["invoice"]["spent"]["dollars"] == result["spent"]["dollars"]
    )
    assert renamed.discovery is not None
    for separate in (
        replace(renamed.discovery, profile="separate"),
        replace(renamed.discovery, actor="other"),
    ):
        independent = Discovery(tmp_path, {"second": replace(renamed, discovery=separate)})
        plan = independent.preview("second", request)
        with pytest.raises(RSICapabilityError):
            independent.status("second", "same")
        own = independent.run("second", request, request_id="same", plan_root=plan["root"])
        assert own["session_id"] == "same" and own["spent"]["dollars"] > 0
        assert independent.export("second", "same")["request_id"] == "same"


def test_discovery_answer_requires_current_context(tmp_path: Path) -> None:
    seen: list[Any] = []
    host = _adapter(_inquiry(handler=lambda req: None, expires_at=4102444800), seen)
    changed = False

    def check() -> None:
        if changed:
            raise ValueError("changed private source")

    targets = {"app": DiscoveryTarget(host, recheck=check)}
    owner = Discovery(tmp_path, targets)
    request = Request()
    plan = owner.preview("app", request)
    report = owner.run("app", request, request_id="first", plan_root=plan["root"])
    assert report["reason"] == "pending_receipt" and not seen
    answer: dict[str, Any] = {
        "question_id": report["review"]["outstanding"][0]["id"],
        "source": "catalog",
        "version": "v1",
        "respondent": "owner",
        "reference": "private-handle",
        "actual": {"dollars": 2},
    }
    with pytest.raises(PermissionError):
        Discovery(tmp_path, targets, role="mutate").answer("app", "first", **answer)
    changed = True
    with pytest.raises(RSICapabilityError):
        owner.answer("app", "first", **answer)
    assert not seen and owner.status("app", "first")["reserved"]["dollars"] == 3
    changed = False
    settled = owner.answer("app", "first", **answer)
    assert seen and settled["status"] == "completed"
    assert "private-handle" not in json.dumps(settled)
    assert settled["spent"]["dollars"] == 3
    assert owner.answer("app", "first", **answer)["spent"] == settled["spent"]


@pytest.mark.slow
def test_discovery_exact_application_authority(tmp_path: Path) -> None:
    def panel(name: str) -> Cohort:
        return Cohort(name, tuple(Case(name + str(i), {"id": name + str(i)}) for i in range(2)))

    cohorts = Cohorts(
        panel("development"),
        [panel("confirm")],
        [panel("verify")],
        [panel("audit")],
        monitoring=[panel("post"), panel("post2")],
    )
    base = session_host(two_candidates=True)
    host = replace(
        base,
        evaluate=lambda config, group: [
            {"accuracy": int(config["depth"] == 2)} for _ in group.cases
        ],
        allow_adoption=True,
        costs={**base.costs, "adoption": {"dollars": 1}, "monitoring": {"dollars": 1}},
        cohorts=cohorts,
        discovery=DiscoverySpec("local", "owner"),
    )
    owner = Discovery(tmp_path, {"app": host})
    mutate = Discovery(tmp_path, {"app": host}, role="mutate")
    with pytest.raises(PermissionError):
        owner.preview("app", Request(mode="automatic_if_qualified"))
    plan = owner.preview("app", Request())
    result = owner.run("app", Request(), request_id="id", plan_root=plan["root"])
    assert result["active"] == host.initial
    bundle = owner.export("app", "id")
    assert bundle["status"] == "qualified"
    approval = {
        "artifact_root": bundle["artifact_root"],
        "target_root": bundle["target_root"],
        "approval_id": "activate",
    }
    with pytest.raises(PermissionError):
        mutate.apply("app", "id", **approval)
    with pytest.raises(RSICapabilityError):
        owner.apply("app", "id", **{**approval, "artifact_root": digest({"depth": 1})})
    applied = owner.apply("app", "id", **approval)
    assert applied["discovery"]["application"]["status"] == "verified"
    assert applied["active"] == {"depth": 2}
    with pytest.raises(PermissionError):
        mutate.monitor("app", "id")
    monitored = owner.monitor("app", "id")
    assert monitored["spent"]["dollars"] == applied["spent"]["dollars"] + 1
    withdraw = {"approval_id": "withdraw", "artifact_root": bundle["artifact_root"]}
    with pytest.raises(PermissionError):
        mutate.rollback("app", "id", **withdraw)
    restored = owner.rollback("app", "id", **withdraw)
    assert restored["discovery"]["application"]["status"] == "rolled_back"
    assert restored["active"] == host.initial
    assert owner.export("app", "id")["status"] == "no-change"
