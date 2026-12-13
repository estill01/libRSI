"""Recovery boundaries for a protected monitoring tick and its optional child run."""

import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from librsi.autonomous import RSI, Budget, MaintenancePolicy, Objective, Target
from librsi.autonomous.journal import owner
from librsi.autonomous.monitoring_journal import MonitoringJournal
from librsi.errors import MeasurementStorageError
from librsi.lifecycle import Lifecycle, RequalificationRequired
from librsi.longitudinal import EffectivenessPolicy
from librsi.resources import BudgetExceeded, Ledger

TARGET = Target("estimate", {"n": 0}, {"n": [0, 1, 2]})
GOAL = Objective(minimize="loss", constraints=["memory <= 1"])
TICK = MaintenancePolicy((21, 22), now=1, authorized=True)
REPLACE = replace(
    TICK,
    development_cases=(1, 2),
    replacement_cases=(11, 12),
    verification_cases=(31, 32),
    replace_on_drift=True,
    authorized=False,
    budget=Budget(
        evaluations=18,
        model_calls=128,
        tokens=256,
        max_cost_usd=12.8,
        compute_units=128,
        seconds=180,
        memory_mb=8,
    ),
)


def good(config, case):
    return {"loss": 2 - config["n"], "memory": 1}


def bad(config, case):
    return {"loss": 2 - config["n"], "memory": 2}


def unused(*args):
    pytest.fail("a committed measurement was repeated")


def tick(path, policy=TICK, evaluator=good, goal=GOAL):
    return RSI.open(path).maintain(
        target=TARGET, objective=goal, evaluator=evaluator, policy=policy
    )


def history(path):
    with Lifecycle(path / "lifecycle.sqlite") as lifecycle:
        return lifecycle.history(TARGET.name)


@pytest.mark.parametrize("error", [TimeoutError, KeyboardInterrupt])
def test_restart_charges_attempts_and_reuses_only_committed_samples(tmp_path, error):
    seen = []

    def evaluate(config, case, *, ledger):
        seen.append(case)
        ledger.charge(model_calls=1, tokens=4)
        if len(seen) == 2:
            raise error()
        return good(config, case)

    policy = replace(TICK, budget=Budget(evaluations=1, compute_units=3, model_calls=3, tokens=12))
    with pytest.raises(error):
        tick(tmp_path, policy, evaluate)
    for change in (dict(now=2), dict(authorized=False), dict(max_age=8), dict(context="other")):
        with pytest.raises(ValueError, match="already used"):
            tick(tmp_path, replace(policy, **change), unused)
    result = tick(tmp_path, policy, evaluate)
    assert seen == [21, 22, 22]
    usage = result["resource_usage"]
    assert usage["compute_units"] == usage["model_calls"] == 3
    assert usage["evaluations"] == 1 and usage["tokens"] == 12
    assert tick(tmp_path, policy, unused) == result
    result["active"].clear()
    assert tick(tmp_path, policy, unused)["active"] == TARGET.initial
    assert len(history(tmp_path)) == 2


def test_interruption_does_not_refresh_a_consumed_budget(tmp_path):
    policy = replace(TICK, budget=Budget(compute_units=1))

    def interrupt(*_):
        raise TimeoutError

    with pytest.raises(TimeoutError):
        tick(tmp_path, policy, interrupt)
    with pytest.raises(BudgetExceeded, match="compute_units"):
        tick(tmp_path, policy, unused)
    assert len(history(tmp_path)) == 1


def test_admission_failure_does_not_consume_evidence(tmp_path, monkeypatch):
    with monkeypatch.context() as patch:

        def fail(*args):
            raise RuntimeError("checkpoint unavailable")

        patch.setattr(MonitoringJournal, "save", fail)
        with pytest.raises(RuntimeError, match="unavailable"):
            tick(tmp_path, evaluator=unused)
    assert tick(tmp_path)["decision"]["reason"] == "qualified"


@pytest.mark.parametrize("committed", [False, True])
def test_reconcile_interruption_on_either_side_of_lifecycle_commit(
    tmp_path, monkeypatch, committed
):
    original = Lifecycle.monitor

    def interrupted(self, *args, **kwargs):
        if committed:
            original(self, *args, **kwargs)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(Lifecycle, "monitor", interrupted)
        with pytest.raises(KeyboardInterrupt):
            tick(tmp_path, evaluator=bad)

    assert len(history(tmp_path)) == 1 + committed
    decision = tick(tmp_path, evaluator=unused)
    assert decision["decision"]["reason"] == "protected_failure"
    assert decision["active"] is None
    with pytest.raises(RequalificationRequired):
        RSI.open(tmp_path).active(TARGET)
    assert len(history(tmp_path)) == 2

    newer = tick(tmp_path, MaintenancePolicy((23, 24), now=2, authorized=True))
    assert newer["decision"]["action"] == "reactivate"
    assert tick(tmp_path, evaluator=unused) == decision
    assert RSI.open(tmp_path).active(TARGET) == TARGET.initial
    assert len(history(tmp_path)) == 3


def test_prepared_tick_never_overwrites_new_context_or_newer_time(tmp_path):
    def concurrent(config, case):
        if case == 22:
            with Lifecycle(tmp_path / "lifecycle.sqlite") as registry:
                registry.monitor(TARGET.name, policy=EffectivenessPolicy(5), now=2, context="new")
        return bad(config, case)

    with pytest.raises(ValueError, match="superseded"):
        tick(tmp_path, evaluator=concurrent)
    with pytest.raises(ValueError, match="superseded"):
        tick(tmp_path, evaluator=unused)
    with pytest.raises(ValueError, match="monotonic"):
        tick(tmp_path, MaintenancePolicy((23, 24), now=1), unused)
    assert history(tmp_path)[-1]["state"]["context"] == "new"
    assert len(history(tmp_path)) == 2
    assert (
        tick(tmp_path, MaintenancePolicy((23, 24), now=3, context="new"))["active"]
        == TARGET.initial
    )


def test_unfinished_sample_cannot_follow_a_new_head(tmp_path):
    def interrupt(*_):
        raise TimeoutError

    with pytest.raises(TimeoutError):
        tick(tmp_path, evaluator=interrupt)
    tick(tmp_path, MaintenancePolicy((23, 24), now=2))
    with pytest.raises(ValueError, match="superseded"):
        tick(tmp_path, evaluator=unused)


def test_acknowledged_decision_is_historical_even_after_a_later_suspension(tmp_path, monkeypatch):
    original = Lifecycle.monitor

    def interrupt(self, *args, **kwargs):
        original(self, *args, **kwargs)
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(Lifecycle, "monitor", interrupt)
        with pytest.raises(TimeoutError):
            tick(tmp_path)
    newer = tick(tmp_path, MaintenancePolicy((23, 24), now=2, authorized=True), bad)
    assert newer["active"] is None
    recovered = tick(tmp_path, evaluator=unused)
    assert recovered["active"] == TARGET.initial
    assert recovered["decision"]["reason"] == "qualified"
    assert len(history(tmp_path)) == 3
    with pytest.raises(RequalificationRequired):
        RSI.open(tmp_path).active(TARGET)


def test_monitoring_and_replacement_splits_are_independent_even_after_restart(tmp_path):
    def cases(start, first=None):
        return [
            {"id": i, "payload": str(i), "family": first if i == start and first is not None else i}
            for i in (start, start + 1)
        ]

    with pytest.raises(ValueError, match="group key"):
        replace(TICK, group_key="family")
    with pytest.raises(ValueError, match="independent groups"):
        MaintenancePolicy(cases(1, first=2), now=1, group_key="family")
    settings = dict(
        now=2,
        group_key="family",
        replace_on_drift=True,
        development_cases=cases(10),
        replacement_cases=cases(20),
        verification_cases=cases(30),
    )
    with pytest.raises(ValueError, match="overlap"):
        MaintenancePolicy(cases(5, first=30), **settings)
    tick(tmp_path, MaintenancePolicy(cases(1), now=1, group_key="family"))
    for changed in (
        cases(5, first=2),
        [{**cases(5)[0], "id": 1}, cases(5)[1]],
        [{**cases(5)[0], "payload": "2"}, cases(5)[1]],
    ):
        with pytest.raises(ValueError, match="already used"):
            tick(tmp_path, MaintenancePolicy(changed, now=2, group_key="family"), unused)
    # Planned child cohorts are checked before any evaluation. Their preflight
    # does not burn either the new monitor or the unused independent splits.
    with pytest.raises(ValueError, match="already used"):
        tick(
            tmp_path,
            MaintenancePolicy(cases(5), **{**settings, "replacement_cases": cases(1)}),
            unused,
        )
    result = tick(tmp_path, MaintenancePolicy(cases(5), **settings))
    assert "replacement" not in result
    tick(tmp_path, MaintenancePolicy(cases(20), now=3, group_key="family"))


@pytest.mark.parametrize("committed", [False, True])
def test_nested_replacement_replays_once_with_frozen_budget(tmp_path, monkeypatch, committed):
    original = RSI.improve
    calls = []
    measured = []

    def evaluate(config, case, *, ledger):
        measured.append(case)
        ledger.charge(model_calls=1, tokens=2, cost_usd=0.1, memory_mb=6 if case in (21, 22) else 3)
        return bad(config, case) if case in (21, 22) else good(config, case)

    def interrupt(self, **request):
        with owner(tmp_path, TARGET.name):
            calls.append((request["run_id"], request["budget"]))
        if len(calls) == 1:
            if committed:
                original(self, **request)
            raise TimeoutError
        return original(self, **request)

    monkeypatch.setattr(RSI, "improve", interrupt)
    with pytest.raises(TimeoutError):
        tick(tmp_path, REPLACE, evaluate)
    assert len(RSI.open(tmp_path).history(TARGET)) == int(committed)
    result = tick(tmp_path, REPLACE, unused if committed else evaluate)
    assert len(calls) == 2 and calls[0] == calls[1]
    assert calls[0][1].seconds < REPLACE.budget.seconds
    usage = result["resource_usage"]
    child = result["replacement"]["resource_usage"]
    assert usage["evaluations"] == child["evaluations"] + 1
    assert usage["memory_mb"] == 6 and child["memory_mb"] == 3
    assert usage["tokens"] == 2 * len(measured)
    assert usage["cost_usd"] == len(measured) / 10
    assert usage["model_calls"] == usage["compute_units"] == len(measured)
    assert usage["seconds"] > child["seconds"]
    assert result["replacement"]["disposition"] == "qualified"
    assert len(history(tmp_path)) == len(calls) == 2
    assert len(RSI.open(tmp_path).history(TARGET)) == 1
    assert tick(tmp_path, REPLACE, unused) == result


@pytest.mark.parametrize("committed", [False, True])
def test_intervening_revision_fences_child_work(tmp_path, monkeypatch, committed):
    original = RSI.improve

    def interrupt(self, **request):
        if committed:
            original(self, **request)
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(RSI, "improve", interrupt)
        with pytest.raises(TimeoutError):
            tick(tmp_path, REPLACE, bad)
    newer = tick(tmp_path, MaintenancePolicy((23, 24), now=2, context="new", authorized=True))
    assert newer["active"] is None
    if committed:
        report = tick(tmp_path, REPLACE, unused)
        assert report["replacement"] == RSI.open(tmp_path).history(TARGET)[0]
    else:
        with pytest.raises(ValueError, match="handoff is stale"):
            tick(tmp_path, REPLACE, unused)
    assert len(history(tmp_path)) == 3
    with pytest.raises(RequalificationRequired):
        RSI.open(tmp_path).active(TARGET)


def test_measurement_and_tick_tampering_fail_closed(tmp_path):
    def interrupt(config, case):
        if case == 22:
            raise TimeoutError
        return good(config, case)

    with pytest.raises(TimeoutError):
        tick(tmp_path, evaluator=interrupt)
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        db.execute("UPDATE monitoring_measurements SET body='{}'")
    with pytest.raises(MeasurementStorageError):
        tick(tmp_path, evaluator=unused)
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        db.execute("UPDATE monitoring SET body='{}'")
    with pytest.raises(ValueError, match="integrity"):
        tick(tmp_path, evaluator=unused)


def test_expired_commit_deadline_cannot_refresh_for_replacement(tmp_path, monkeypatch):
    clock = [0.0]
    create = Ledger.__init__
    monitor = Lifecycle.monitor

    def timed(self, *args, **kwargs):
        create(self, *args, **{**kwargs, "clock": lambda: clock[0]})

    def delayed(self, *args, **kwargs):
        result = monitor(self, *args, **kwargs)
        clock[0] += 200
        return result

    monkeypatch.setattr(Ledger, "__init__", timed)
    monkeypatch.setattr(Lifecycle, "monitor", delayed)
    monkeypatch.setattr(RSI, "improve", unused)
    for evaluate in (bad, unused):
        with pytest.raises(BudgetExceeded, match="seconds"):
            tick(tmp_path, REPLACE, evaluate)
    assert len(history(tmp_path)) == 2


def test_handoff_rechecks_head_after_releasing_coordinator(tmp_path, monkeypatch):
    original = RSI.improve

    def intervening(self, **kwargs):
        with Lifecycle(tmp_path / "lifecycle.sqlite") as registry:
            registry.monitor(TARGET.name, policy=EffectivenessPolicy(5), now=2, context="new")
        return original(self, **kwargs)

    monkeypatch.setattr(RSI, "improve", intervening)
    with pytest.raises(ValueError, match="handoff is stale"):
        tick(tmp_path, REPLACE, bad)
    assert RSI.open(tmp_path).history(TARGET) == ()
    assert history(tmp_path)[-1]["state"]["context"] == "new"


@pytest.mark.slow
def test_published_replacement_recovered_and_stale_adoption_guarded(tmp_path, monkeypatch):
    policy = replace(REPLACE, authorized=True, budget=Budget(evaluations=18))
    goal = Objective(minimize="loss")

    def interrupt(self, result):
        assert result["replacement"]["disposition"] == "verified"
        raise TimeoutError("publication committed")

    with monkeypatch.context() as patch:
        patch.setattr(MonitoringJournal, "finish", interrupt)
        with pytest.raises(TimeoutError, match="publication committed"):
            tick(tmp_path, policy, lambda config, case: 2 - config["n"], goal)
    report = tick(tmp_path, policy, unused, goal)
    assert report["active"] == {"n": 2}
    assert len(history(tmp_path)) == 3
    with Lifecycle(tmp_path / "lifecycle.sqlite") as live:
        proof = live.adoption_result(TARGET.name, pass_id=report["replacement"]["run_id"])

    # Exercise the transaction's head check with the same verified native
    # publication and an unchanged baseline but newer monitoring context.
    arguments = dict(
        expected=TARGET.initial, configuration=report["active"], result=proof, authorized=True
    )
    with Lifecycle() as second:
        second.initialize(TARGET.name, TARGET.initial)
        old = second.history(TARGET.name)[-1]["root"]
        second.monitor(TARGET.name, policy=EffectivenessPolicy(5), now=2, context="new")
        head = second.history(TARGET.name)[-1]["root"]
        with pytest.raises(ValueError, match="head is stale"):
            second.adopt(TARGET.name, expected_head=old, **arguments)
        assert second.active(TARGET.name) == TARGET.initial
        for _ in range(2):
            assert second.adopt(TARGET.name, expected_head=head, **arguments) == report["active"]
        assert len(second.history(TARGET.name)) == 3
