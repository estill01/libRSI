"""Choose one finalist using the same population as the paired review."""

import hashlib
import json
from pathlib import Path
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI, Budget, Objective, Target
from librsi.autonomous.journal import Journal
from librsi.errors import MeasurementStorageError
from librsi.search import SearchSession
from librsi.tuning import Case, prepare, prepare_operation


def _quote(item: int, *, mode: Literal["base", "batch", "steady"] = "base") -> dict[str, int]:
    work = {"base": 100, "batch": 200 if item % 10 == 9 else 20, "steady": 65}
    return {"amount": 2 * item, "work": work[mode]}


def _measure(actual: dict[str, int], case: Case) -> dict[str, int]:
    return {"work": actual["work"], "correct": int(actual["amount"] == 2 * case.value)}


def _samples(start: int, size: int = 5) -> list[Case]:
    return [Case(start + i, group=str(start)) for i in range(size)] + [
        Case(start + 9, group=str(start + 9))
    ]


@pytest.mark.parametrize("wire", [False, True])
@pytest.mark.parametrize("size", [1, 5])
def test_finalist_weights_independent_groups_even_when_large_group_favors_wrong_arm(
    wire: bool, size: int
) -> None:
    submitted = []

    def invoke(raw: bytes) -> bytes:
        doc = json.loads(raw)
        submitted.append((doc["input"], doc["config"]["mode"]))
        return json.dumps(
            dict(
                schema="librsi.operation.result/v1",
                request_sha256=hashlib.sha256(raw).hexdigest(),
                output=_quote(doc["input"], **doc["config"]),
            )
        ).encode()

    opts: dict[str, Any] = dict(
        qualification=_samples(100),
        measure=_measure,
        objective=Objective(minimize="work", constraints=["correct == 1"]),
    )
    cases = _samples(0, size)
    if wire:
        trial = prepare_operation(
            "store.quote",
            cases,
            invoke=invoke,
            version="1",
            initial={"mode": "base"},
            space={"mode": ["base", "batch", "steady"]},
            **opts,
        )
    else:
        trial = prepare(_quote, cases, **opts)
    result = trial.run().result
    assert [t["scores"] for t in result.experiments] == [(0, -110), (0, -65)]
    assert result.disposition == "qualified" and trial.choice() == {"mode": "steady"}
    metric = result.improvements["qualification"]["metrics"]["work"]
    assert metric["lower"] == 35 and metric["deltas"] == (35, 35)
    assert result.resource_usage["compute_units"] == 3 * len(cases) + 12
    if wire:
        assert len(submitted) == len(set(submitted)) == 3 * len(cases) + 12
        assert {mode for item, mode in submitted if item >= 100} == {"base", "steady"}


def _options(calls: list[tuple[int, int]], order: tuple[int, int] = (1, 2)) -> dict[str, Any]:
    def measure(config: dict[str, int], case: int) -> dict[str, int]:
        x = config["x"]
        calls.append((x, case))
        # Deliberately collide as binary64. Neither input nor the difference is inexact.
        return {"hits": 2**53 + int(x == 2), "correct": 1}

    return dict(
        target=Target("rank", {"x": 0}, {"x": [0, *order]}),
        evaluator=measure,
        budget=Budget(evaluations=5),
        search="grid",
        development_cases=[0, 1, 2],
        qualification_cases=[3, 4, 5],
        objective=Objective(maximize="hits", constraints=["correct == 1"]),
    )


@pytest.mark.parametrize("order", [(1, 2), (2, 1)])
def test_large_integer_tie_survives_optimizer_restart_and_preserves_frontier(
    order: tuple[int, int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[int, int]] = []
    opts = _options(calls, order)
    tell = SearchSession.tell

    def stop(*args: Any, **kwargs: Any) -> None:
        tell(*args, **kwargs)
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(SearchSession, "tell", stop)
        with pytest.raises(TimeoutError):
            RSI.open(tmp_path).improve(**opts)
    result = RSI.open(tmp_path).improve(**opts)
    assert result.disposition == "qualified" and result.best_candidate == {"x": 2}
    assert result.frontier == ({"x": 2},)
    assert result.experiments[0]["scores"] == result.experiments[1]["scores"]
    assert next(t for t in result.experiments if t["config"]["x"] == 2)["score_ratios"][-1] == (
        2**53 + 1,
        1,
    )
    assert result.improvements["qualification"]["metrics"]["hits"]["lower"] == 1
    assert RSI.open(tmp_path).improve(**opts) == result
    assert len(calls) == len(set(calls)) == 15 and (1, 3) not in calls


def test_lost_score_cannot_authorize_fresh_calls_to_reconstruct_a_sealed_trial(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[int, int]] = []
    opts = _options(calls)
    tell = SearchSession.tell

    def stop(*args: Any, **kwargs: Any) -> None:
        tell(*args, **kwargs)
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(SearchSession, "tell", stop)
        with pytest.raises(TimeoutError):
            RSI.open(tmp_path).improve(**opts)
    recover = Journal.measurement

    def missing(self: Journal, key: str) -> Any:
        row = recover(self, key)
        if row and len(calls) >= 9:
            return None
        return row

    monkeypatch.setattr(Journal, "measurement", missing)
    with pytest.raises(MeasurementStorageError, match="missing development"):
        RSI.open(tmp_path).improve(**opts)
    assert len(calls) == len(set(calls)) == 9 and all(case < 3 for _, case in calls)


def test_earlier_admission_keeps_its_original_row_rule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    save = Journal.save

    def before_update(journal: Journal) -> None:
        del journal.state["development_v2"]
        save(journal)
        raise TimeoutError

    options: dict[str, Any] = dict(
        target=Target("old", {"mode": "base"}, {"mode": ["base", "batch", "steady"]}),
        evaluator=lambda config, row: _quote(row["value"], **config),
        budget=Budget(evaluations=5),
        search="grid",
        development_cases=[{"value": c.value, "group": c.group} for c in _samples(0)],
        qualification_cases=[{"value": c.value, "group": c.group} for c in _samples(100)],
        group_key="group",
        objective="minimize work",
    )
    with monkeypatch.context() as patch:
        patch.setattr(Journal, "save", before_update)
        with pytest.raises(TimeoutError):
            RSI.open(tmp_path).improve(**options)
    result = RSI.open(tmp_path).improve(**options)
    assert result.experiments[0]["scores"] == (-50,)
    assert result.disposition == "rejected" and result.best_candidate == {"mode": "batch"}
    assert RSI.open(tmp_path).improve(**options) == result


@pytest.mark.parametrize("all_invalid", [True, False])
def test_exact_order_never_converts_hard_violations_to_eligibility(
    tmp_path: Path,
    all_invalid: bool,
) -> None:
    calls: list[tuple[int, int]] = []
    opts = _options(calls)

    def measure(config: dict[str, int], case: int) -> dict[str, int]:
        x = config["x"]
        calls.append((x, case))
        return {"hits": 2**53 + x, "correct": int(not x or (x == 1 and not all_invalid))}

    opts["evaluator"] = measure
    result = RSI.open(tmp_path).improve(**opts)
    assert result.experiments[-1]["scores"][0] == -3
    if all_invalid:
        assert result.disposition == "no-eligible-proposal" and not result.frontier
        assert len(calls) == 9 and "qualification" not in result.improvements
    else:
        assert result.disposition == "qualified" and result.best_candidate == {"x": 1}
        assert result.frontier == ({"x": 1},) and (2, 3) not in calls
