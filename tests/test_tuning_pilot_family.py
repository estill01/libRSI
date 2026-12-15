"""A sibling pilot is exposed evidence even after only the chosen main trial reopens."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from librsi.autonomous import RSI, ImpactPolicy
from librsi.tuning import (
    Activity,
    Case,
    Pilot,
    Trial,
    TrialEstimate,
    pilot_record,
    prepare,
    prepare_pilot,
    resume_pilot,
)

POLICY = ImpactPolicy(uses=500, value_per_unit=1, compute_unit_cost=0.01)


def cases(start: int) -> list[Case]:
    return [Case(i, i, group=f"private_customer_{i}") for i in range(start, start + 4)]


def proposal(
    path: Path | None,
    name: str,
    calls: list[int],
    *,
    run: str | None = None,
    first: int | None = None,
    fail: bool = False,
) -> Pilot:
    def operation(request: int, *, index: int = 0) -> int:
        calls.append(index)
        if fail and request == 101:
            raise TimeoutError
        return request

    def judge(answer: int, case: Case) -> dict[str, int]:
        return {"work": 20 - 5 * calls[-1]}

    start = first or (1 if name == "small" else 11)
    t = prepare(
        operation,
        cases(start),
        name=name,
        space={"index": [0, 1]},
        objective="minimize work",
        measure=judge,
        profile=RSI.open(path) if path else None,
        case_key=name.encode() * 16,
        version="v1",
        run_id=run or f"main_{name}",
    )
    return Pilot(
        TrialEstimate(t, next_cost=2), setting={"index": 1}, cases=cases(100 + start), cost=1
    )


def proposals(*options: Pilot):
    activity = Activity()
    for name, count in [("small", 100), ("big", 1000)]:
        activity.record_total(name, calls=count, work=count * 20, elapsed_ns=count * 50)
    return prepare_pilot(activity, options, unit="work", available=10, maximum_calls=48)


def chosen(path: Path | None, calls: list[int], *, reopen: bool = False) -> Trial:
    a = proposal(path, "small", calls)
    b = proposal(path, "big", calls)
    study = proposals(a, b)
    decision = study.run()
    assert decision.report["selected"] == "big"
    assert len(calls) == 16
    assert "private_customer_" not in str(study.plan)
    trial = b.estimate.trial
    if reopen:
        trial = proposal(path, "big", calls).estimate.trial
        decision = resume_pilot(trial, expected_root=decision.report["root"])
    assert decision.run().config == {"index": 1}
    assert len(calls) == 24
    return trial


@pytest.mark.parametrize("mode", ["in-memory", "persistent", "reopen", "ordinary-replay"])
def test_sibling_requests_and_groups_never_become_confirmation(tmp_path: Path, mode: str) -> None:
    path = None if mode == "in-memory" else tmp_path
    calls: list[int] = []
    trial = chosen(path, calls, reopen=mode == "reopen")
    if mode == "ordinary-replay":
        trial = proposal(path, "big", calls).estimate.trial
        assert trial.run().config and len(calls) == 24
    calls.clear()
    for related in (
        cases(101)[0],
        Case.call((), {"request": 102}, expected=102, group="renamed"),
        Case(500, 500, group="private_customer_103"),
    ):
        with pytest.raises(ValueError, match="pilot"):
            trial.prepare_followup([related, *cases(200)], impact=POLICY)
    assert not calls
    check = trial.prepare_followup(cases(200), impact=POLICY)
    assert check.run()["accepted"] and len(calls) == 8


def test_unselected_sibling_reservations_survive_a_new_native_id(tmp_path: Path) -> None:
    calls: list[int] = []
    chosen(tmp_path, calls)
    calls.clear()
    other = proposal(tmp_path, "big", calls, run="another", first=101)
    with pytest.raises(ValueError, match="already used"):
        other.estimate.trial.run()
    assert not calls


def test_early_abort_still_protects_the_whole_registered_family() -> None:
    calls: list[int] = []
    left = proposal(None, "small", calls, fail=True)
    right = proposal(None, "big", calls)
    study = proposals(left, right)
    with pytest.raises(TimeoutError):
        study.run()
    main = right.estimate.trial
    assert main.run().config
    calls.clear()
    with pytest.raises(ValueError, match="pilot"):
        main.prepare_followup(cases(101), impact=POLICY)
    assert not calls


def test_missing_peer_reservation_after_planning_stops_dispatch(tmp_path: Path) -> None:
    calls: list[int] = []
    trial = chosen(tmp_path, calls, reopen=True)
    calls.clear()
    check = trial.prepare_followup(cases(200), impact=POLICY)
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        db.execute("DELETE FROM splits WHERE name='small' AND kind='families'")
    with pytest.raises(ValueError, match="reservation"):
        pilot_record(RSI.open(tmp_path), "main_big")
    with pytest.raises(ValueError, match="pilot|reservation|source"):
        check.run()
    assert not calls


def test_other_method_default_cannot_return_disguised_as_a_new_input() -> None:
    calls: list[str] = []

    def standard(x: int, y: int = 0) -> int:
        calls.append("original")
        return x

    def indexed(x: int, y: int = 1) -> int:
        calls.append("index")
        return x

    def measure(value: int, case: Case) -> dict[str, int]:
        return {"work": 2 if calls[-1] == "index" else 10}

    def right(start: int) -> list[Case]:
        return [Case.call((i, 1), expected=i, group=f"right_{i}") for i in range(start, start + 4)]

    def option(name: str, training: list[Case], sample: list[Case]) -> Pilot:
        trial = prepare(
            standard,
            training,
            name=name,
            alternatives={"index": indexed},
            objective="minimize work",
            measure=measure,
        )
        return Pilot(
            TrialEstimate(trial, next_cost=2), setting={"method": "index"}, cases=sample, cost=1
        )

    first = option("small", cases(1), cases(101))
    other = option("big", right(11), right(111))
    answer = proposals(first, other).run()
    assert answer.report["selected"] == "big" and answer.run().config
    calls.clear()
    with pytest.raises(ValueError, match="pilot"):
        other.estimate.trial.prepare_followup(right(101), impact=POLICY)
    assert not calls


def test_deleted_claim_cannot_silently_erase_the_attached_history(tmp_path: Path) -> None:
    calls: list[int] = []
    chosen(tmp_path, calls)
    calls.clear()
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        db.execute("DELETE FROM tuning_pilot_claims_v1")
    replay = proposal(tmp_path, "big", calls).estimate.trial
    with pytest.raises(ValueError, match="missing or changed pilot"):
        replay.run()
    assert not calls
