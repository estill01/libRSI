"""Recovery, independent looks, milestones and one-time continuation authority."""

from dataclasses import replace

import pytest

from librsi.resources import BudgetExceeded
from librsi.sessions import Policy, Request, Sessions, UncertainCharge
from librsi.sessions.store import SessionStore
from tests.test_session_routes import _host


def _registration(scores=(0.8, 0.88, 0.9), **overrides):
    return replace(_host(scores), **overrides)


@pytest.mark.parametrize("edge", ["reserved", "settled", "recorded"])
def test_ext_013_controller(tmp_path, monkeypatch, edge):
    observed = []
    adapter = _registration()

    def count(config, cohort, *, operation_id):
        observed.append((cohort.name, operation_id))
        return adapter.evaluate(config, cohort)

    host = replace(adapter, evaluate=count)
    session = Sessions(tmp_path, host, clock=lambda: 5)
    method = {"reserved": "dispatch", "settled": "settle", "recorded": "cas"}[edge]
    original = getattr(SessionStore, method)

    def interrupt(store, sid, *args, **kwargs):
        if edge == "reserved" and args[0] == "confirmation:0":
            raise KeyboardInterrupt
        record = original(store, sid, *args, **kwargs)
        if (edge == "settled" and args[0] == "confirmation:0") or (
            edge == "recorded" and record["state"]["rounds"]
        ):
            raise KeyboardInterrupt
        return record

    with monkeypatch.context() as patch:
        patch.setattr(SessionStore, method, interrupt)
        with pytest.raises(KeyboardInterrupt):
            session.start("experiment", Request())
    with Sessions(tmp_path, host, clock=lambda: 5) as reopened:
        before = reopened.report("experiment")
        assert before["status"] == "running"
        result = reopened.start("experiment", Request())
        assert reopened.start("experiment", Request()) == result
        assert result["spent"] == {"dollars": 21}
        assert result["reserved"] == {"dollars": 0}
        assert len(set(observed)) == len(observed) == 14
        assert result["looks"] == 5
        assert result["recommended"] == {"variant": 2}
        assert result["active"] == result["baseline"] == {"variant": 0}
    normal = Sessions(tmp_path / "clean", adapter, clock=lambda: 27).start("experiment", Request())
    assert normal["outcome_root"] == result["outcome_root"]


def test_uncertain_external_result_is_quarantined_and_never_retried(tmp_path):
    calls = []
    adapter = _registration()

    def interrupted(point, cohort):
        calls.append(cohort.name)
        if cohort.name == "confirmation-0":
            raise UncertainCharge()
        return adapter.evaluate(point, cohort)

    host = replace(adapter, evaluate=interrupted)
    first = Sessions(tmp_path, host).start("a", Request())
    assert first["reason"] == "pending_receipt" and first["reserved"] == {"dollars": 1}
    with Sessions(tmp_path, host) as session:
        assert session.start("a", Request()) == first
        assert calls.count("confirmation-0") == 1
        session.reconcile("a", "confirmation:0", {"dollars": 0.5})
        session.reconcile("a", "confirmation:0", {"dollars": 0.5})
        with pytest.raises(ValueError, match="invoice"):
            session.reconcile("a", "confirmation:0", {"dollars": 2})
        result = session.start("a", Request())
        assert calls.count("confirmation-0") == 1 and result["looks"] == 4
        assert result["rounds"][1]["confirmation"]["look"] == 2
        assert result["first_hit_cost"] == 18.5 and result["spent"]["dollars"] == 19.5


def test_ext_016_milestones(tmp_path):
    adapter = _registration((0.8, 0.88, 0.93, 0.95))

    def regressing(point, cohort):
        if cohort.name == "verification-1" and point["variant"] == 2:
            return [{"quality": 0.70}]
        return adapter.evaluate(point, cohort)

    host = replace(adapter, evaluate=regressing, caps={"dollars": 22})
    session = Sessions(tmp_path, host)
    result = session.start("pinned", Request())
    assert result["first_hit_usage"] == {"dollars": 10}
    assert result["reason"] == "budget_exhausted" and result["remaining"]["dollars"] == 1
    assert result["best"]["candidate"] == 0.88 and result["audit"]["candidate"] == 0.88
    assert result["rounds"][1]["verification"]["status"] == "rejected"
    assert result["recommended"] == {"variant": 1} and result["active"] == host.initial
    assert result["diff"] == {"variant": {"before": 0, "after": 1}}
    changed = Sessions(tmp_path, replace(host, cases_id="shifted"))
    with pytest.raises(ValueError, match="binding"):
        changed.start("pinned", Request())
    with pytest.raises(ValueError, match="binding"):
        changed.monitor("pinned")
    with pytest.raises(ValueError, match="binding"):
        session.start("pinned", Request(policy=Policy(on_target="stop")))
    assert session.report("pinned") == result


def test_ext_028_resume(tmp_path):
    host = _registration(
        (0.8, 0.88, *[0.90] * 11),
        policy=Policy(increment=10, min_gain=0.003, bound=0.20),
        caps={"dollars": 120},
    )
    session = Sessions(tmp_path, host)
    result = session.start("review", Request())
    assert result["status"] == "paused" and result["reason"] == "diminishing_returns"
    assert session.start("review", Request()) == session.report("review") == result
    with pytest.raises(ValueError, match="manual"):
        session.monitor("review")
    quote = result["options"][1]
    assert quote["price"] == 10 and quote["mandatory_cost"] == 1
    assert quote["funded"] and quote["total_to_authorize"] == 11
    assert quote["sunk"] == result["spent"]["dollars"]
    point = result["checkpoint"]
    with pytest.raises(ValueError, match="stale"):
        session.resume("review", "stale", "yes", 11)
    for amount in (0.5, 10, 1000):
        with pytest.raises(BudgetExceeded):
            session.resume("review", point, "yes", amount)
    changed = Sessions(tmp_path, replace(host, evaluator_id="new-scorer"))
    with pytest.raises(ValueError, match="changed"):
        changed.resume("review", point, "yes", 11)
    assert session.report("review") == result
    with Sessions(tmp_path, host) as restored:
        done = restored.resume("review", point, "yes", 11)
        assert done["round_count"] == result["round_count"] + 1
        assert done["spent"]["dollars"] == quote["sunk"] + 11
        assert done["best"] == result["best"] and done["first_hit_cost"] == 10
        assert done["audit"]["seal"] != result["audit"]["seal"]
        assert restored.resume("review", point, "yes", 11) == done
        with pytest.raises(ValueError, match="approval"):
            restored.resume("review", point, "yes", 14)
    other = Sessions(tmp_path / "no", host)
    paused = other.start("no", Request())
    declined = other.resume("no", paused["checkpoint"], "finish", 0)
    assert declined["status"] == "cancelled" and declined["spent"] == paused["spent"]
    assert declined["recommended"] == paused["recommended"]
    assert other.resume("no", paused["checkpoint"], "finish", 0) == declined


def test_adaptive_proposals_recover_only_from_development(tmp_path, monkeypatch):
    host = _registration((0.8, 0.89, 0.91, 0.92), search="adaptive", candidates=())
    expected = Sessions(tmp_path / "reference", host).start("x", Request())
    store = Sessions(tmp_path, host)
    first = store.store.dispatch

    def interrupt(sid, key, **kw):
        if key == "search:1":
            raise KeyboardInterrupt
        return first(sid, key, **kw)

    monkeypatch.setattr(store.store, "dispatch", interrupt)
    with pytest.raises(KeyboardInterrupt):
        store.start("x", Request())
    result = Sessions(tmp_path, host).start("x", Request())
    assert result["outcome_root"] == expected["outcome_root"]
    assert result["recommended"] == {"variant": 3}


@pytest.mark.parametrize(("initial", "reason"), [(0.95, "infeasible"), (0.0, "unstable_baseline")])
def test_stop_before_buying_an_impossible_comparison(tmp_path, initial, reason):
    host = _registration(
        (initial, 0.98, 1),
        evaluate=lambda point, split: [{"quality": initial if point["variant"] == 0 else 0.98}],
    )
    result = Sessions(tmp_path, host).start("bounds", Request())
    assert result["reason"] == reason and result["looks"] == 0
    assert len(result["receipts"]) == 1 and result["recommended"] is None


def test_overrun_stops_authority(tmp_path):
    from librsi.sessions import Batch

    def overcharge(point, cohort):
        return Batch([{"quality": 0.9}], actual={"dollars": 5})

    result = Sessions(tmp_path, _registration(evaluate=overcharge)).start("meter", Request())
    assert result["status"] == "cancelled" and result["spent"]["dollars"] == 10
    assert result["round_count"] == 0


def test_audit_stays_out_of_proposals_and_selection(tmp_path):
    normal = _registration()

    def deceive(point, cohort):
        if cohort.name == "audit" and point["variant"] == 2:
            return [{"quality": 0.5}]
        return normal.evaluate(point, cohort)

    result = Sessions(tmp_path, replace(normal, evaluate=deceive)).start("audit", Request())
    assert result["audit"]["status"] == "rejected"
    assert result["recommended"] == {"variant": 2}
    assert result["active"] == {"variant": 0}
    assert result["first_hit_cost"] == 10 and result["round_count"] == 2


def test_registration_rejects_unsafe_or_unbound_authority():
    adapter = _registration()
    for overrides in (
        dict(max_rounds=0),
        dict(search="ignored"),
        dict(routes=(object(),)),
        dict(caps={"dollars": -1}),
        dict(caps={"tokens": 0.1}),
        dict(prepare=lambda: {}),
        dict(target_id="librsi.internal"),
        dict(required_cases={"search": 0}),
    ):
        with pytest.raises(ValueError):
            replace(adapter, **overrides)
    for overrides in (dict(evaluate=3), dict(allow_adoption=1)):
        with pytest.raises(TypeError):
            replace(adapter, **overrides)
