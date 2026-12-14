"""Session account, evidence and operator projection checks across requests."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Barrier

import pytest

from librsi.service import RegisteredSessions
from librsi.sessions import Batch, Criterion, Goal, Policy, Request, Route, Scope, Sessions
from librsi.sessions.execution import evidence_keys
from librsi.sessions.planning import plan
from librsi.sessions.store import SessionStore
from tests.test_goal_contracts import ACCURACY, SECRET, session_host
from tests.test_session_routes import _host
from tests.test_session_schedule import STOP, scheduled


def test_public_parameter_and_meter_names_do_not_hide_private_evidence(tmp_path: Path) -> None:
    metric = replace(ACCURACY, key="rows")

    def evaluate(point, cohort) -> Batch:
        return Batch(
            [{"rows": int(i < 8 + point["labels"])} for i, _ in enumerate(cohort.cases)],
            evidence={"labels": SECRET, "metrics": {"rows": SECRET}},
        )

    host = replace(
        session_host(),
        scope=Scope({"labels": [0, 1]}),
        initial={"labels": 0},
        candidates=({"labels": 1},),
        evaluate=evaluate,
        prepare=lambda: {"notes": SECRET},
        metrics={"rows": metric},
        goal=Goal((Criterion(metric),)),
        caps={"labels": 5},
        costs={
            stage: {"labels": 1}
            for stage in ("preparation", "search", "confirmation", "verification", "audit")
        },
    )
    with Sessions(tmp_path / "local", host) as controller:
        original = controller.start("one", Request())
        assert original["best"]["evidence"]["labels"] == original["preparation"] == SECRET
    service = RegisteredSessions(tmp_path / "shared", {"example": host})
    fields = {"session_id": "one"}
    service.request("start", "example", {**fields, "request": {}}, role="mutate")
    for role in ("read", "mutate", "apply"):
        result = service.request("report", "example", fields, role=role)["data"]
        assert SECRET not in json.dumps(result)
        assert ("checkpoint" in result) == (role != "read")
        assert result["plan"]["scope"] == original["plan"]["scope"]
        assert result["recommended"] == result["rounds"][0]["config"] == {"labels": 1}
        assert result["frontier"] == [{"labels": 1}] and result["active"] == {"labels": 0}
        assert result["diff"] == {"labels": {"before": 0, "after": 1}}
        assert result["best"]["metrics"]["rows"]["candidate"] == 0.9
        assert result["spent"] == {"labels": 5}
        assert all(r["actual"] == {"labels": 1} for r in result["receipts"])
        assert result["outcome_root"] == original["outcome_root"]


def test_forecasts_must_describe_one_affordable_opening_route(tmp_path: Path) -> None:
    first = Route("cheap", probability=0.9, search_cost={"dollars": 1})
    second = Route("estimated", expected_gain=0.1, search_cost={"dollars": 8})
    host = _host((0.8, 0.89, 0.9), (first, second))
    economic = Policy(economic=True, uses_per_period=1000, dollars_per_unit=1)
    both = replace(economic, least_cost=True)
    with Sessions(tmp_path, host) as sessions:
        for request in (
            Request(policy=economic, caps={"dollars": 10}),
            Request(policy=both),
        ):
            denied = sessions.start("denied", request)
            assert denied["status"] == "needs-information"
            assert "affordable first route" in denied["questions"][0]
        assert not sessions.store.path or not sessions.store.path.exists()
    covered = replace(host, routes=(first, replace(second, probability=0.8)), policy=both)
    preview = plan(covered, Request())
    assert preview.ready and preview.root == replace(preview, opening=None).root
    assert preview.projected_cost["minimum"] == {"dollars": 4}
    assert preview.to_dict()["resolution"]["opening"] == {
        "route": 1,
        "minimum": {"dollars": 11},
        "reserve": {"dollars": 3},
    }
    with Sessions(tmp_path, covered) as sessions:
        result = sessions.start("valid", Request(expected_plan=preview.root))
        assert result["rounds"][0]["method"] == "estimated"
        assert result["spent"]["dollars"] == 11


def test_repeated_development_is_distinct_from_paid_preparation(tmp_path: Path) -> None:
    calls: list[str] = []

    def prepare():
        calls.append("prepared")
        return {}

    base = session_host()
    host = replace(base, prepare=prepare, costs={**base.costs, "preparation": {"dollars": 1}})
    with Sessions(tmp_path, host) as sessions:
        first = sessions.start("first", Request())
        assert first["audit_supported"] and calls == ["prepared"]
    with Sessions(tmp_path, host) as sessions:
        assert sessions.start("first", Request()) == first
        denied = sessions.start("new-id", Request())
        assert denied["reason"] == "inadequate_evidence"
        assert denied["receipts"] == [] and not denied["spent"]["dollars"]
        assert denied["evidence_warning"] and calls == ["prepared"]
    with Sessions(tmp_path, base) as sessions:
        repeat = sessions.start("repeat", Request())
        assert [r["stage"] for r in repeat["receipts"]] == ["search"]
        assert repeat["reason"] == "inadequate_evidence" and repeat["evidence_warning"]
        assert not repeat["target_met"] and not repeat["looks"]
    with Sessions(tmp_path, replace(host, exploratory=True)) as sessions:
        exploratory = sessions.start("explore", Request())
        assert exploratory["exploratory"] and exploratory["recommended"] is None
        assert [r["stage"] for r in exploratory["receipts"]] == ["preparation", "search"]
        assert calls == ["prepared", "prepared"]


def test_manual_pause_prices_match_approval_after_reopen(tmp_path: Path) -> None:
    calls: list[tuple[str, int]] = []
    host = scheduled(calls)
    with Sessions(tmp_path, host, clock=lambda: 0) as controller:
        controller.start("active", STOP)
        controller.pause("active")
        inspection = controller.report("active", prices=(2, 3))
        low, enough = inspection["options"]
        assert not low["funded"] and enough["funded"] and enough["total_to_authorize"] == 4
        assert not calls and not inspection["receipts"]
    with Sessions(tmp_path, host, clock=lambda: 0) as controller:
        controller.resume("active", inspection["checkpoint"], "approve", 4)
        outcome = controller.run_due("active", worker="w")
        assert outcome["spent"]["dollars"] == 4 and outcome["audit_supported"]
        controller.pause("active")
        [monitor] = controller.report("active", prices=(1,))["options"]
        assert monitor["funded"] and monitor["total_to_authorize"] == 1


def test_intervening_claim_prevents_new_authority(tmp_path: Path) -> None:
    host = scheduled([])
    with Sessions(tmp_path, host, clock=lambda: 0) as controller:
        controller.start("waiting", STOP)
        checkpoint = controller.pause("waiting")["checkpoint"]
        assert controller.report("waiting", prices=(3,))["options"][0]["funded"]
        controller.start("other", STOP)
        assert controller.run_due("other", worker="w")["audit_supported"]
    with Sessions(tmp_path, host, clock=lambda: 0) as reopened:
        before = reopened.report("waiting", prices=(3,))
        assert not before["options"][0]["funded"] and before["checkpoint"] == checkpoint
        with pytest.raises(ValueError, match="fresh"):
            reopened.resume("waiting", checkpoint, "cannot-buy", 4)
        assert reopened.report("waiting", prices=(3,)) == before


def test_preflight_checks_the_exact_registered_group_prefix(tmp_path: Path) -> None:
    host = replace(
        session_host(two_candidates=True),
        census=False,
        routes=(Route("full"), Route("partial", confirmation_groups=5)),
    )
    # Another accepted request used only the last entity of the larger panel.
    panel = host.cohorts.confirmations[0]
    with Sessions(tmp_path, host) as sessions:
        sessions.store.create("old", target="router", binding="past", state={}, caps={"dollars": 1})
        sessions.store.claim_evidence(
            "old", "prior", evidence_keys(host, replace(panel, cases=panel.cases[-1:]))
        )
        result = sessions.start("current", Request())
        assert result["rounds"][0]["method"] == "partial"
        assert result["rounds"][0]["confirmation"]["metrics"]["accuracy"]["count"] == 5
        assert result["looks"] == 1  # Underpowered confirmation cannot qualify.


def test_preview_never_generates_new_host_proposals(tmp_path: Path) -> None:
    from librsi.discovery.contracts import Action, DiscoverySpec

    invoked = []

    def propose(_view):
        invoked.append("proposal")
        return ()

    host = replace(
        scheduled([]),
        discovery=DiscoverySpec(
            "local", "owner", propose=propose, actions={"search": Action("search")}
        ),
        routes=(Route(), Route()),
    )
    with Sessions(tmp_path, host, clock=lambda: 0) as sessions:
        sessions.start("test", STOP)
        sessions.pause("test")
        report = sessions.report("test", prices=(1, 2, 3))
        assert not invoked and not report["receipts"]
        assert [quote["funded"] for quote in report["options"]] == [False, False, True]


def test_preview_does_not_claim_evidence_or_override_a_concurrent_reservation(
    tmp_path: Path,
) -> None:
    path = tmp_path / "accounts.sqlite"
    with SessionStore(path) as store:
        for sid in ("a", "b"):
            store.create(sid, target="test", binding="root", state={}, caps={"dollars": 1})
    boundary = Barrier(2)

    def reserve(sid: str) -> bool:
        with SessionStore(path) as store:
            assert store.can_claim(sid, "confirmation:0", ["group", "case"])
            boundary.wait(timeout=5)
            try:
                store.reserve(
                    sid,
                    "confirmation:0",
                    {"dollars": 1},
                    stage="confirmation",
                    evidence=["case", "group"],
                )
            except ValueError as error:
                assert "evidence already used" in str(error)
                assert not store.can_claim(sid, "confirmation:0", ["group"])
                assert not store.load(sid)["reserved"]["dollars"]
                return False
            assert store.can_claim(sid, "confirmation:0", ["group", "case"])
            assert not store.can_claim(sid, "confirmation:0", ["other"])
            assert not store.can_claim(sid, "confirmation:1", ["case"])
            return True

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(reserve, ("a", "b"))) == [False, True]
