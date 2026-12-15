"""Lifecycle boundaries for local callable trials, including bound inputs and proposals."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

import pytest

from librsi.autonomous import RSI, Budget, Objective
from librsi.resources import BudgetExceeded, Cancelled
from librsi.tuning import Case, parameters, prepare, tune


def test_plan_discovers_literal_choices_then_tests_only_a_frozen_winner_on_unseen_groups():
    calls = []

    def pack(value, *, block: Literal[1, 2, 4] = 1):
        calls.append((value, block))
        return value // block

    dev = [Case(i * 8, group=str(i // 2)) for i in range(1, 7)]
    final = [Case(n, group=str(n)) for n in (72, 80)]
    study = prepare(
        pack,
        dev,
        qualification=final,
        objective="minimize blocks",
        measure=lambda result, case: {"blocks": result},
    )
    assert parameters(pack) == {"block": (1, 2, 4)}
    assert study.plan["search_evaluations"] == 2
    assert study.plan["maximum_calls"] == 22 and not calls
    with pytest.raises(RuntimeError, match="complete"):
        study.choice()
    report = study.run()
    assert report.config == study.choice() == {"block": 4}
    assert report.result.resource_usage["evaluations"] == 5
    assert report.result.resource_usage["compute_units"] == len(calls) == 22
    assert report.fallback == {"block": 1} and not report.result.adopted
    assert sorted((x, b) for x, b in calls if x >= 72) == [(72, 1), (72, 4), (80, 1), (80, 4)]
    net = report.net_lower(uses=100, value_per_unit=0.25, investigation_cost=26, per_use_cost=1)
    assert net is not None
    assert net == pytest.approx(
        25 * report.result.improvements["qualification"]["metrics"]["blocks"]["lower"] - 126
    )
    assert study.run() is report and len(calls) == 22


def test_held_out_failure_retains_priced_incumbent_and_cannot_trigger_reranking():
    attempted = []

    def route(value, *, size: Literal[1, 2, 4] = 1):
        attempted.append((value, size))
        return 5 - size, float(size == 4 and value == 99)

    task = prepare(
        route,
        [Case(i) for i in (1, 2, 3, 4, 97, 99)],
        objective=Objective(minimize="cost", constraints=["urgent_error <= 0"]),
        measure=lambda result, case: {"cost": result[0], "urgent_error": result[1]},
    )
    report = task.run()
    assert report.result.disposition == "rejected"
    assert report.config is None and task.choice() == {"size": 1}
    assert report.net_lower(uses=100000, value_per_unit=1, investigation_cost=0) is None
    assert report.result.improvements["qualification"]["violations"] == ("urgent_error",)
    assert (97, 2) not in attempted and (99, 2) not in attempted
    assert report.result.resource_usage["compute_units"] == len(attempted) == 16


def test_defaults_time_exact_answers_on_copies_and_never_accept_a_fast_boolean(monkeypatch):
    from librsi.tuning import study

    tick = 0

    class Clock:
        @staticmethod
        def perf_counter_ns():
            return tick

    monkeypatch.setattr(study, "time", Clock)

    def current(row):
        nonlocal tick
        tick += 99
        row.pop()
        return 1

    def good(row):
        nonlocal tick
        tick += 5
        assert len(row) == 1
        return 1

    def wrong(row):
        nonlocal tick
        tick += 1
        return True

    raw = [[i] for i in range(6)]
    cases = [Case(v, 1) for v in raw]
    trial = prepare(current, cases, alternatives={"first": wrong, "second": good})
    raw[1].append(777)
    report = trial.run()
    assert report.config == {"method": "second"}
    assert report.result.resource_usage["compute_units"] == trial.plan["maximum_calls"] == 48
    assert report.result.improvements["qualification"]["metrics"]["elapsed_ns"]["mean"] == 94
    assert raw == [[0], [1, 777], [2], [3], [4], [5]]


def test_persistent_replay_excludes_arguments_answers_and_family_names(tmp_path):
    calls = []

    def length(x, *, units: Literal[1, 2] = 1):
        calls.append(x)
        return "private-response-" + x[-1]

    key = b"host-only-key" * 4
    cases = [
        Case(
            "private-input-" + str(i), "private-response-" + str(i), group="private-group-" + str(i)
        )
        for i in range(6)
    ]
    settings: dict = dict(
        version="length-v1", profile=RSI.open(tmp_path), case_key=key, run_id="test-persistence"
    )
    trial = prepare(length, cases, **settings)
    assert not list(tmp_path.iterdir())
    a = trial.run()
    amount = len(calls)
    assert amount and a.result == tune(length, cases, **settings).result and len(calls) == amount
    with pytest.raises(ValueError, match="different"):
        tune(length, [*cases[:-1], Case("private-input-5", "wrong")], **settings)
    with pytest.raises(ValueError):
        tune(length, cases, **{**settings, "run_id": "another"})
    with pytest.raises(ValueError, match="criteria"):
        tune(length, cases, **{**settings, "case_key": b"X" * 32, "run_id": "rotated"})
    for file in tmp_path.rglob("*"):
        if file.is_file():
            data = file.read_bytes()
            assert b"private-" not in data and key not in data
    assert "private-" not in repr(trial) and "private-" not in repr(a)
    assert len(calls) == amount


def test_repeated_inputs_changed_labels_and_correlated_group_cannot_buy_evidence():
    def fn(x, *, k: Literal[1, 2] = 1):
        raise AssertionError

    cases = [
        Case(1, 1),
        Case(2, 2),
        Case(3, 3),
        Case.call((), {"x": 1.0}, expected=2, group="other"),
    ]
    with pytest.raises(ValueError, match="repeated input"):
        prepare(fn, cases)
    with pytest.raises(ValueError, match="disjoint"):
        prepare(
            fn,
            [Case(i, i, group=str(i)) for i in range(4)],
            qualification=[Case(8, 8, group="3"), Case(9, 9)],
        )
    with pytest.raises(ValueError, match="tuning parameter"):
        prepare(fn, [*cases[:3], Case.call((4,), {"k": 1}, expected=4)])
    with pytest.raises(ValueError, match="reference"):
        prepare(fn, [Case(i) for i in range(4)])
    with pytest.raises(ValueError, match="directional"):
        prepare(
            fn,
            [Case(i) for i in range(4)],
            objective="better utility",
            measure=lambda *_: {"utility": 42},
        )


def test_budget_refusal_precedes_execution_and_stale_defaults_invalidate_the_plan():
    def fn(x, *, key: Literal["a", "b"] = "a"):
        pytest.fail("host must not be called")

    cases = [Case(i, i) for i in range(6)]
    trial = prepare(fn, cases, budget=Budget(evaluations=4, compute_units=35))
    assert not trial.plan["ready"]
    with pytest.raises(BudgetExceeded):
        trial.run()
    trial = prepare(fn, cases)
    fn.__kwdefaults__ = {"key": "b"}
    with pytest.raises(ValueError, match="changed"):
        trial.run()


def test_cancellation_before_start_and_during_host_callback_prevent_further_dispatch():
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def host(value, *, k: Literal[1, 2] = 1):
        calls.append(value)
        entered.set()
        assert release.wait(timeout=5)
        return value

    cases = [Case(i, i) for i in range(6)]
    refused = prepare(host, cases)
    refused.cancel()
    with pytest.raises(Cancelled):
        refused.run()
    assert not calls
    trial = prepare(host, cases)
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(trial.run)
        assert entered.wait(timeout=5)
        try:
            with pytest.raises(RuntimeError, match="started"):
                trial.run()
            trial.cancel()
        finally:
            release.set()
        with pytest.raises(Cancelled):
            pending.result(timeout=5)
    assert len(calls) == 1
    with pytest.raises(Cancelled):
        trial.choice()


def test_annotation_discovery_does_not_evaluate_expressions_or_enable_boolean_switches():
    def dangerous():
        pytest.fail("annotation executed")

    def host(value, *, cache=False, option: dangerous() = 1):  # type: ignore[valid-type]
        pytest.fail("no option registered")

    assert not parameters(host)
    with pytest.raises(ValueError, match="no finite"):
        prepare(host, [Case(i, i) for i in range(4)])


def test_each_substitute_checks_defaulted_arguments_across_both_splits():
    def baseline(x, y=1):
        pytest.fail("registration executed the incumbent")

    def altered(x, y=2):
        pytest.fail("registration executed the challenger")

    with pytest.raises(ValueError, match="repeated input under an alternative"):
        prepare(
            baseline,
            [Case(1), Case(2)],
            qualification=[Case.call((1, 2)), Case.call((2, 2))],
            alternatives={"altered": altered},
            objective="maximize score",
            measure=lambda x, case: {"score": x},
        )


def test_pricing_preserves_exact_decimal_break_even_and_refuses_overflow():
    def count(x, *, k: Literal[1, 2] = 1):
        return 3 * k

    receipt = tune(
        count,
        [Case(i) for i in range(4)],
        objective="maximize score",
        measure=lambda x, case: {"score": x},
    )
    assert receipt.config == {"k": 2}
    assert (
        receipt.net_lower(uses=10**18, value_per_unit=0.1, per_use_cost=0.3, investigation_cost=1)
        == -1
    )
    with pytest.raises(ValueError, match="finite"):
        receipt.net_lower(uses=10**400, value_per_unit=1, investigation_cost=1)


def test_timed_repeats_isolate_mutable_knobs_and_require_boolean_authority():
    seen = []

    def process(x, *, queue, commit: Literal[False, True] = False):
        assert not commit
        seen.append(tuple(queue))
        queue.clear()
        return x

    assert not parameters(process)
    tune(
        process,
        [Case(i, i) for i in range(4)],
        space={"queue": [[1], [2]]},
        initial={"queue": [1]},
        repeats=3,
    )
    assert len(seen) >= 12 and set(seen) == {(1,), (2,)}


@pytest.mark.parametrize("kind", ["call", "alias"])
def test_case_representation_and_shared_containers_cannot_replay_old_scores(tmp_path, kind):
    def baseline(x):
        return 0

    def challenger(x):
        return 1

    def score(value, case):
        allowed = type(case.value) is int if kind == "call" else case.value[0] is case.value[1]
        return {"score": value if allowed else -value}

    settings: dict = dict(
        alternatives={"challenger": challenger},
        measure=score,
        objective="maximize score",
        version="one",
        case_key=b"X" * 32,
        run_id="same",
    )
    profile = RSI.open(tmp_path)
    a, b = [Case(i) for i in range(4)], [Case.call((i,)) for i in range(4)]
    if kind == "alias":
        a = [Case([row, row]) for row in [[i] for i in range(4)]]
        b = [Case([[i], [i]]) for i in range(4)]
    before = prepare(baseline, a, profile=profile, **settings)
    after = prepare(baseline, b, profile=profile, **settings)
    assert before.plan["workload_root"] != after.plan["workload_root"]
    assert before.run().config == {"method": "challenger"}
    with pytest.raises(ValueError, match="different"):
        after.run()
    assert tune(baseline, b, **settings).config is None


def test_registration_refuses_lossy_baselines_and_invalid_proposers_before_any_calls():
    from librsi.search import Real

    def service(x, *, profile=(1,), level=1):
        pytest.fail("registration called the operation")

    cases = [Case(i, i) for i in range(4)]
    for grid in ({"profile": [(1,), (2,)]}, {"level": Real(0, 2)}):
        with pytest.raises(ValueError, match="incumbent setting"):
            prepare(service, cases, space=grid)
    with pytest.raises(TypeError, match="propose"):
        prepare(
            service,
            cases,
            space={"level": [1, 2]},
            search="invalid",
            strategies={"invalid": object()},  # type: ignore[dict-item]
            version="one",
            budget=Budget(evaluations=4),
        )


def test_exact_answers_reject_implicit_dictionary_key_coercion():
    from enum import StrEnum

    class Name(StrEnum):
        STATUS = "status"

    trial = prepare(
        lambda i: {"status": i},
        [Case(i, {"status": i}) for i in range(5)],
        alternatives={"alt": lambda i: {Name.STATUS: i}},
        objective="maximize grade",
        measure=lambda x, case: {"grade": int(type(next(iter(x))) is Name)},
    )
    assert trial.run().config is None


def test_persistent_comparisons_share_one_unambiguous_exposure_definition(tmp_path):
    def first(x, y=1):
        pytest.fail("cannot register different default bindings")

    def second(x, y=2):
        pytest.fail("cannot register different default bindings")

    with pytest.raises(ValueError, match="matching argument"):
        prepare(
            first,
            [Case(i, i) for i in range(4)],
            profile=RSI.open(tmp_path),
            case_key=b"x" * 32,
            version="one",
            alternatives={"second": second},
        )
    assert not list(tmp_path.iterdir())


def test_preview_distinguishes_seeds_and_opaque_request_identifiers():
    def first(x, *, y: Literal[1, 2, 3] = 1):
        return x

    def preview(seed, run):
        return prepare(
            first,
            [Case(i, i) for i in range(4)],
            case_key=b"z" * 32,
            search="random",
            seed=seed,
            run_id=run,
            trials=1,
        ).plan

    assert preview(1, "private-run") != preview(2, "private-run")
    assert preview(1, "private-run") != preview(1, "other-run")
    assert "private-run" not in str(preview(1, "private-run"))
