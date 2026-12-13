"""Cross-block checks for progressive authority, economics and independent evidence."""

from dataclasses import replace

import pytest

from librsi.sessions import (
    Case,
    Cohort,
    Criterion,
    Goal,
    Policy,
    Request,
    Route,
    Sessions,
    UncertainCharge,
)
from librsi.sessions.store import SessionStore
from tests.test_session_routes import _host
from tests.test_session_schedule import STOP, scheduled


def test_weighted_progress_tracks_the_agreed_tradeoff(tmp_path):
    base = _host((0.8, 0.7, 0.6))
    quality = base.metrics["quality"]
    time = replace(
        quality, key="delay", direction="minimize", bounds=(0, 100), unit="ms", formula="mean delay"
    )
    goal = Goal((Criterion(quality), Criterion(time)), weights={"quality": 1, "delay": 3})

    def measure(config, data):
        index = config["variant"]
        return [{"quality": (0.8, 0.7, 0.6)[index], "delay": (90, 40, 10)[index]}]

    host = replace(base, goal=goal, metrics={"quality": quality, "delay": time}, evaluate=measure)
    with Sessions(tmp_path, host) as service:
        result = service.start("weighted", Request())
        assert result["progress_unit"] == "normalized utility"
        assert result["recommended"] == {"variant": 2}
        assert result["audit_supported"] and result["audit"]["gain"] == pytest.approx(-0.2)
        assert [r["gain"] for r in result["rounds"]] == pytest.approx([0.35, 0.55])
        assert result["decision"]["trajectory"]["best_confirmed_gain"] == pytest.approx(0.55)
        assert service.start("weighted", Request()) == result


def test_bounded_purchases_with_no_automatic_exploration(tmp_path):
    base = _host((0.8, 0.88, *[0.90] * 15))
    groups = replace(
        base.cohorts, audits=(*base.cohorts.audits, Cohort("last", [Case("last", {"job": "last"})]))
    )
    host = replace(
        base,
        cohorts=groups,
        caps={"dollars": 160},
        policy=Policy(increment=10, min_gain=0.003, bound=0.2),
    )
    with Sessions(tmp_path, host) as service:
        paused = service.start("ordinary", Request())
        assert paused["reason"] == "diminishing_returns"
        assert paused["remaining"]["dollars"] > 22 and paused["available"]["dollars"] == 0
        first = service.resume("ordinary", paused["checkpoint"], "one", 11)
        assert first["status"] == "paused" and first["reason"] == "approval_exhausted"
        assert first["spent"]["dollars"] == paused["spent"]["dollars"] + 11
        assert first["round_count"] == paused["round_count"] + 1
        assert first["options"][1]["funded"] and not first["options"][1]["authorized"]
    with Sessions(tmp_path, host) as service:
        assert service.start("ordinary", Request()) == first
        assert service.resume("ordinary", paused["checkpoint"], "one", 11) == first
        second = service.resume("ordinary", first["checkpoint"], "two", 11)
        assert second["spent"]["dollars"] == first["spent"]["dollars"] + 11
        assert second["round_count"] == first["round_count"] + 1
        assert second["status"] == "completed"
        assert second["recommended"] == paused["recommended"]
        assert len({item["result"]["seal"] for item in second["audits"]}) == 3


@pytest.mark.parametrize("edge", ["reserved", "settled", "disputed"])
def test_monitor_reclaims_last_paid_slot_without_double_billing(tmp_path, monkeypatch, edge):
    visits: list[tuple[str, int]] = []
    now = [0]
    original = scheduled(visits)

    def bound(point, cohort):
        if cohort.name == "drift" and edge == "disputed":
            visits.append((cohort.name, point["depth"]))
            raise UncertainCharge
        return original.evaluate(point, cohort)

    host = replace(original, evaluate=bound, caps={"dollars": 5, "model_calls": 0})
    with Sessions(tmp_path, host, clock=lambda: now[0]) as controller:
        controller.start("one", STOP)
        finished = controller.run_due("one", worker="initial", ttl=2)
        assert finished["spent"]["dollars"] == 4
        now[0] = 5
        if edge == "disputed":
            pending = controller.run_due("one", worker="first", ttl=2)
            assert pending["reason"] == "pending_receipt"
            assert pending["reserved"]["dollars"] == 1
            controller.reconcile("one", "monitoring:0", {"dollars": 1})
        else:
            method = "dispatch" if edge == "reserved" else "settle"
            original_call = getattr(SessionStore, method)

            def fail(store, *args, **kwargs):
                if edge == "settled":
                    original_call(store, *args, **kwargs)
                raise KeyboardInterrupt

            with monkeypatch.context() as patch:
                patch.setattr(SessionStore, method, fail)
                with pytest.raises(KeyboardInterrupt):
                    controller.run_due("one", worker="first", ttl=2)
        assert controller.status("one")["available"]["dollars"] == 0
    now[0] = 7
    with Sessions(tmp_path, host, clock=lambda: now[0]) as controller:
        recovered = controller.run_due("one", worker="retry", ttl=2)
        assert len(recovered["monitoring"]) == 1
        assert recovered["monitoring"][0]["action"] == (
            "inconclusive" if edge == "disputed" else "observation"
        )
        assert recovered["spent"]["dollars"] == 5
        assert recovered["reserved"]["dollars"] == 0
        assert len([name for name, _ in visits if name == "drift"]) == (
            1 if edge == "disputed" else 2
        )
        now[0] = 10
        assert controller.run_due("one", worker="done", ttl=2)["receipts"] == recovered["receipts"]


def test_operating_cost_and_search_bills_stay_separate(tmp_path):
    base = _host((0.80, 0.90))
    quality = base.metrics["quality"]
    cost = replace(
        quality,
        key="inference",
        direction="minimize",
        unit="USD/request",
        formula="mean cost of one prediction",
    )
    goal = Goal((Criterion(quality), Criterion(cost, role="constraint")))

    def observe(point, cohort):
        rows = base.evaluate(point, cohort)
        assert isinstance(rows, list)
        return [{**row, "inference": 0.04 if point["variant"] else 0.08} for row in rows]

    host = replace(
        base,
        goal=goal,
        evaluate=observe,
        metrics={"quality": quality, "inference": cost},
        operating_cost_metric="inference",
        routes=(Route(expected_gain=0.10, savings_per_use=0.03),),
        policy=Policy(economic=True, uses_per_period=100, dollars_per_unit=1),
    )
    assert host.root != replace(host, operating_cost_metric=None).root
    with pytest.raises(ValueError, match="per-use"):
        replace(host, operating_cost_metric="quality")
    with Sessions(tmp_path, host) as sessions:
        result = sessions.start("pricing", Request())
        assert result["spent"] == {"dollars": 11}
        assert result["operating_cost"]["verified"]["candidate"] == 0.04
        assert result["operating_cost"]["audit"]["gain"] == 0.04
        assert result["operating_cost"]["unit"] == "USD/request"
        assert result["decision"]["trajectory"]["windows"][0]["operating_cost"] == 0.04
        assert (
            result["baseline_version"] == result["active_version"] != result["recommended_version"]
        )
        assert sessions.start("pricing", Request()) == result

    with Sessions(tmp_path / "missing", replace(host, goal=base.goal)) as session:
        assert session.plan(Request())["status"] == "needs-information"
    weighted = Goal((Criterion(quality), Criterion(cost)), weights={"inference": 1, "quality": 1})
    with Sessions(tmp_path / "double", replace(host, goal=weighted)) as session:
        assert session.plan(Request())["status"] == "needs-information"


@pytest.mark.slow
def test_setup_rechecks_serving_point_after_adoption(tmp_path):
    from tests.test_goal_contracts import session_host

    def evaluate(point, group):
        return [{"accuracy": int(point["depth"] == 2)} for _ in group.cases]

    base = replace(session_host(two_candidates=True), evaluate=evaluate, allow_adoption=True)
    with Sessions(tmp_path, base) as sessions:
        active = sessions.start("adopt", Request(mode="automatic_if_qualified"))
        assert active["active"] == {"depth": 2}
    requests = []

    def prepare(*args, **kwargs):
        requests.append("charged")
        return {}

    host = replace(
        base,
        caps={"dollars": 10},
        costs={**base.costs, "preparation": {"dollars": 1}},
        prepare=prepare,
        routes=(Route("expensive", search_cost={"dollars": 20}), Route("same")),
    )
    with Sessions(tmp_path, host) as sessions:
        assert sessions.plan(Request())["ready"]
        stopped = sessions.start("next", Request())
        assert stopped["baseline"] == active["active"]
        assert stopped["reason"] == "budget_exhausted"
        assert stopped["spent"]["dollars"] == 0
        assert not requests and not stopped["receipts"]


def test_extension_preserves_requirements_and_rejects_drift():
    import json
    import runpy
    from copy import deepcopy
    from pathlib import Path

    directory = Path(__file__).resolve().parents[1] / "docs/implementation"
    validate = runpy.run_path(str(directory / "render.py"))["validate_addendum"]
    program = json.loads((directory / "program.json").read_bytes())
    validate(program)
    tasks = [task for task in program["tasks"] if task["id"].startswith("EXT-")]
    assert len(tasks) == 32
    for field in ("acceptance", "owner", "priority", "integration_references", "verify"):
        changed = deepcopy(tasks)
        changed[0][field] = ""
        with pytest.raises(ValueError, match="EXT-001"):
            validate({**program, "tasks": changed})
    with pytest.raises(ValueError, match="B17"):
        validate({**program, "blocks": {**program["blocks"], "B17": {}}})
    for drifted in (tasks[1:], [*tasks, tasks[0]]):
        with pytest.raises(ValueError, match="session work item"):
            validate({**program, "tasks": drifted})


def test_fixed_preparation_can_precede_a_permitted_period_renewal(tmp_path):
    times = [0]
    events: list[tuple[str, int]] = []
    base = scheduled(events, period_limit=4)

    def prepare(*args, **kwargs):
        events.append(("preparation", times[0]))
        return {"notes": "prepared"}

    host = replace(base, prepare=prepare, costs={**base.costs, "preparation": {"dollars": 2}})
    with Sessions(tmp_path, host, clock=lambda: times[0]) as service:
        service.start("split", STOP)
        waiting = service.run_due("split", worker="first", ttl=2)
        assert waiting["reason"] == "awaiting_renewal"
        assert waiting["spent"]["dollars"] == 2 and events == [("preparation", 0)]
    times[0] = 20
    with Sessions(tmp_path, host, clock=lambda: times[0]) as service:
        report = service.run_due("split", worker="next", ttl=2)
        assert report["audit_supported"] and report["spent"]["dollars"] == 6
        assert len([e for e in events if e[0] == "preparation"]) == 1
