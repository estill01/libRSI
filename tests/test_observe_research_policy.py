"""Learned ordering is historical evidence, separate from approval and effectiveness."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from examples.discovery_learning import run
from librsi.discovery import Action, DiscoverySpec, journal
from librsi.discovery.learning import ResearchMemory, ResearchPolicy
from librsi.observatory.native import Native
from librsi.sessions import Case, Cohort, Host, Policy, Request, Route, Sessions
from librsi.sessions.rounds import Investigation
from tests import test_dsc_learning as fixture
from tests.test_session_routes import _host


def _views(path: Path):
    reader = Native(path)
    for item in reader.view()["journals"]:
        record = reader.read(item["id"])
        if record["steps"] > 1:
            prefix = reader.read(item["id"], through=record["steps"] - 1)
            assert "research_policy" not in json.dumps(prefix)
        yield record, record["events"][-1]["evidence"]["decision"]


def test_real_learning_reversal_and_requalification_reopen_without_research_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = run(tmp_path)
    assert result["accounting"]["total"] == 1829
    assert result["accounting"]["external_charges"] == 0
    assert result["initial"]["policy"] != result["fresh"]["policy"]
    assert result["reversal"]["monitor"]["retired"]
    assert result["reversal"]["monitor"]["forgetting"] == 0.25

    def forbidden(*args, **kwargs):
        pytest.fail("Native must not reconstruct a controller or consult the research store")

    monkeypatch.setattr(Sessions, "__init__", forbidden)
    monkeypatch.setattr(ResearchMemory, "_db", forbidden)
    monkeypatch.setattr(ResearchPolicy, "choose", forbidden)
    advised = list(_views(tmp_path / "learner"))
    assert len(advised) == 2
    for record, decision in advised:
        review = decision["research_policy"]
        assert review["status"] == "advised" and review["reason"] == "contextual"
        assert review["stage"] == "generation" and review["changed"]
        assert review["fallback_kind"] == "search" and decision["selected"]["kind"] == "transfer"
        assert review["fallback_quoted_dollars"] == decision["selected"]["quoted_dollars"] == 24
        assert review["estimate"] == dict(
            attempts=3,
            support=3,
            missing=0,
            failures=0,
            families=3,
            estimate=0.5,
            uncertainty=0,
            score=0.5,
            historical_cost=30,
        )
        assert record["usage"] == decision["invoice"]["spent"] == dict(compute_units=32, dollars=32)
        assert decision["development"]["gain"] == 0.5
        assert decision["audit_supported"] and decision["saved_active"] == "baseline"
        for phase in ("initial", "fresh"):
            cycle = result[phase]
            for value in (
                cycle["policy"],
                cycle["procedure"],
                *cycle["sources"],
                cycle["training"][0]["development_root"],
                "threshold",
                "classifier",
                "signed",
                "balanced-1",
                "orientation",
                str(tmp_path),
            ):
                assert value not in json.dumps(record)
    controls = list(_views(tmp_path / "control"))
    assert len(controls) == 2
    assert all("research_policy" not in d for _, d in controls)
    [(record, fallback)] = _views(tmp_path / "fallback")
    assert fallback["research_policy"] == dict(
        stage="generation",
        changed=False,
        fallback_kind="search",
        fallback_quoted_dollars=24,
        estimate=None,
        status="unavailable",
        reason="revision_unavailable",
    )
    assert fallback["advice_counts"] == {} and not fallback["target_met"]
    assert fallback["invoice"]["spent"] == dict(compute_units=8, dollars=8)
    assert "retired" not in json.dumps(record)


def _approved(memory: ResearchMemory) -> Host:
    # Two matched contexts. Only one has a positive historical gain. The
    # qualification tasks cover that context, never the negative one.
    for i in range(3):
        memory.record(fixture.episode(f"good-{i}"))
        memory.record(fixture.episode(f"bad-{i}", features={"shape": "rough"}, reward=-1))
    p = ResearchPolicy.fit(memory.episodes(), **fixture.BOUND)
    assert fixture.qualify(memory, p, "clean")["qualified"]
    memory.approve("clean", approval_id="private-ok", expires_at=100)
    spec = DiscoverySpec(
        "device",
        "operator",
        profile="lab",
        family=fixture.SCOPE,
        features=fixture.BASE,
        actions={"direct": Action("search"), "learned": Action("transfer")},
        memory=memory,
        policy_root=p.root,
        dependencies=fixture.PINS,
    )
    routes = (Route("direct", expected_gain=0.18), Route("learned", expected_gain=0.08))
    return replace(
        _host((0.8, 0.89, 0.96), routes),
        discovery=spec,
        policy=Policy(on_target="stop"),
        max_rounds=1,
    )


@pytest.mark.parametrize(
    ("change", "status", "reason"),
    [
        (dict(features={"shape": "rough"}), "abstained", "no_positive_evidence"),
        (dict(features={"shape": "unseen"}), "abstained", "insufficient_overlap"),
        (dict(dependencies={"workload": "new"}), "unavailable", "revision_unavailable"),
        (dict(policy_root="wrong-private-pin"), "unavailable", "revision_unavailable"),
    ],
)
def test_fallback_has_an_explanation_but_no_advice_or_private_data(
    tmp_path: Path, change, status, reason
) -> None:
    with ResearchMemory(profile="lab", clock=lambda: 1) as memory:
        base = _approved(memory)
        assert base.discovery
        host = replace(base, discovery=replace(base.discovery, **change))
        with Sessions(tmp_path, host) as sessions:
            report = sessions.start("local", Request())
            [intent] = sessions.replay("local")["decisions"]
        assert intent["policy"] is None
        assert (
            intent["chosen"]
            == intent["eligible"][intent["policy_review"]["fallback_index"]]
            == "direct"
        )
    [(record, decision)] = _views(tmp_path)
    review = decision["research_policy"]
    assert review["status"] == status and review["reason"] == reason
    assert not review["changed"] and review["estimate"] is None
    assert not decision["advice_counts"] and decision["selected"]["advice"] is None
    assert report["spent"] == record["usage"] == dict(dollars=11)
    for private in ("shape", "unseen", "rough", "workload", "wrong-private-pin", "private-ok"):
        assert private not in json.dumps(record)


def test_advice_can_agree_with_default_but_cannot_raise_the_price(tmp_path: Path) -> None:
    with ResearchMemory(profile="lab", clock=lambda: 1) as memory:
        host = _approved(memory)
        higher_gain = replace(host.routes[1], expected_gain=0.3)
        higher_price = replace(host.routes[1], search_cost={"dollars": 9})
        for key, route in (("same", higher_gain), ("price", higher_price)):
            current = replace(host, routes=(host.routes[0], route))
            with Sessions(tmp_path / key, current) as sessions:
                sessions.start(key, Request())
    [(_, agreed)] = _views(tmp_path / "same")
    comparison = agreed["research_policy"]
    assert comparison["status"] == "advised" and not comparison["changed"]
    assert comparison["fallback_kind"] == agreed["selected"]["kind"] == "transfer"
    [(_, retained)] = _views(tmp_path / "price")
    assert retained["research_policy"]["status"] == "abstained"
    assert retained["selected"]["kind"] == "search" and not retained["advice_counts"]
    assert retained["invoice"]["spent"] == agreed["invoice"]["spent"] == dict(dollars=11)


def test_overlapping_qualification_case_suppresses_research_details(tmp_path: Path) -> None:
    with ResearchMemory(profile="lab", clock=lambda: 1) as memory:
        host = _approved(memory)
        panel = Cohort("development", (Case("clean-0", "private-repeat"),))
        host = replace(host, cohorts=replace(host.cohorts, development=panel))
        with Sessions(tmp_path, host) as sessions:
            result = sessions.start("local", Request())
            assert result["rounds"][0]["learning_withheld"] == "protected_overlap"
        assert len(memory.episodes()) == 6
    [(record, decision)] = _views(tmp_path)
    assert decision["history"][0]["learning_withheld"] and decision["development"] is None
    assert "research_policy" not in decision and "private-repeat" not in json.dumps(record)


@pytest.mark.parametrize("legacy", [False, True])
def test_pending_policy_choice_survives_reopen_without_backfill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, legacy: bool
) -> None:
    create = journal.intent

    def before_extension(token, options, index, point, decision):
        decision.pop("policy_review", None)
        return create(token, options, index, point, decision)

    def stop(*args, **kwargs):
        raise RuntimeError("interrupted before dispatch")

    path = tmp_path / "operator.sqlite"
    with ResearchMemory(path, profile="lab", clock=lambda: 1) as memory:
        host = _approved(memory)
        with monkeypatch.context() as patch, Sessions(tmp_path, host) as session:
            if legacy:
                patch.setattr(journal, "intent", before_extension)
            patch.setattr(Investigation, "_advance", stop)
            with pytest.raises(RuntimeError, match="interrupted"):
                session.start("test", Request())
            [pending] = session.replay("test")["decisions"]
            assert ("policy_review" not in pending) == legacy
            assert pending["outcome"] == "pending"
    [(_, view)] = _views(tmp_path)
    assert view["selected"]["pending"] and view["invoice"]["spent"] == {}
    assert view["research_policy"]["changed"] is (None if legacy else True)
    assert view["research_policy"]["stage"] == (None if legacy else "generation")
    assert view["research_policy"]["fallback_kind"] == (None if legacy else "search")
    with ResearchMemory(path, profile="lab", clock=lambda: 2) as reopened:
        assert host.discovery
        bound = replace(host, discovery=replace(host.discovery, memory=reopened))
        with Sessions(tmp_path, bound) as session:
            report = session.start("test", Request())
            [after] = session.replay("test")["decisions"]
            assert after["id"] == pending["id"] and after["outcome"] == "settled"
            assert ("policy_review" not in after) == legacy
            assert session.start("test", Request())["spent"] == report["spent"] == dict(dollars=11)
        assert len(reopened.episodes()) == 7
    [(_, current)] = _views(tmp_path)
    assert current["research_policy"] == view["research_policy"]
    assert current["research_policy"]["estimate"]["support"] == 3
    assert current["audit_supported"] and not current["selected"]["pending"]


def test_policy_review_is_bound_to_the_existing_intent(tmp_path: Path) -> None:
    with (
        ResearchMemory(profile="lab", clock=lambda: 1) as memory,
        Sessions(tmp_path, _approved(memory)) as session,
    ):
        session.start("test", Request())
        token = session.store.load("test")
        token["state"]["rounds"][0]["intent"]["policy_review"]["fallback_index"] = 1
        session.store.cas("test", token["revision"], token["state"])
        with pytest.raises(ValueError, match="altered decision"):
            session.replay("test")
    with pytest.raises(ValueError):
        list(_views(tmp_path))
