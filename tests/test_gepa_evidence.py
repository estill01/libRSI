"""Direct GEPA feedback is part of the target's development exposure."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.autonomous import RSI, Budget, CalibratedEvaluator
from librsi.autonomous import client as client_module
from librsi.experimental import EvidenceLedger
from librsi.identity import FrozenMap, canonical_json, digest
from librsi.reasoning.dspy import Feedback, GEPAProposer
from librsi.reasoning.inference import Model, Reply
from librsi.records import Observation
from librsi.representations import Procedure
from librsi.resources import Ledger
from librsi.search import Space
from librsi.tuning import Case, prepare

from .test_calibrated_evaluation import calibration


def _case(reading: int) -> dict[str, Any]:
    return {
        "case_id": f"reading-{reading}",
        "site": f"station-{reading}",
        "payload": {"reading": reading},
        "reading": reading,
        "answer": reading + 1,
    }


def _request(
    private: list[dict[str, Any]],
    calls: list[tuple[str, int]],
    traces: list[Observation],
) -> dict[str, Any]:
    program = Procedure(
        "instrument",
        "calibration",
        "expression",
        {"reading": "integer"},
        {"estimate": "integer"},
        {"expressions": {"estimate": "reading + offset"}, "offset": 0},
        Space({"offset": [0, 1]}).to_dict(),
    )

    def train(candidate: Procedure, case: FrozenMap, ledger: Ledger) -> Feedback:
        calls.append(("train", case["reading"]))
        value = candidate.run({"reading": case["reading"]}, ledger=ledger)
        return Feedback(-abs(value["estimate"] - case["answer"]))

    def reflect(messages: tuple[FrozenMap, ...]) -> Reply:
        rows = json.loads(messages[-1]["content"])["feedback"]["program"]
        calls.extend(("reflect", row["input"]["reading"]) for row in rows)
        return Reply('{"config":{"offset":1}}')

    def score(out: FrozenMap, case: FrozenMap) -> int:
        calls.append(("score", case["reading"]))
        return abs(out["estimate"] - case["answer"])

    strategy = GEPAProposer(
        program, private, train, Model("local-v1", reflect), save_trace=traces.append
    )
    return dict(
        target=program,
        objective="minimize loss",
        evaluator=score,
        development_cases=[_case(1), _case(2)],
        qualification_cases=[_case(3), _case(4)],
        group_key="site",
        budget=Budget(evaluations=14),
        search="reflect-v1",
        strategies={"reflect-v1": strategy},
        transfer=False,
    )


@pytest.mark.parametrize(
    ("split", "private"),
    [
        ("qualification", _case(3)),
        ("validation", {**_case(8), "case_id": "reading-3"}),
        ("verification", {**_case(8), "payload": {"reading": 3}}),
        ("qualification", {**_case(8), "site": "station-3"}),
    ],
)
def test_reflection_overlap_stops_before_dispatch(
    tmp_path: Path, split: str, private: dict[str, Any]
) -> None:
    calls: list[tuple[str, int]] = []
    traces: list[Observation] = []
    request = _request([private], calls, traces)
    if split != "qualification":
        request[split + "_cases"] = request["qualification_cases"]
        request["qualification_cases"] = [_case(5), _case(6)]
        request["search"] = "adaptive"
    profile = RSI.open(tmp_path / "study")
    for operation in (profile.plan, profile.improve):
        with pytest.raises(ValueError, match="evidence overlap"):
            operation(**request)
    assert not calls and not traces and not profile.directory.exists()


def test_stage_tags_cannot_hide_identical_untagged_inputs(tmp_path: Path) -> None:
    private = {"reading": 3, "answer": 4, "stage": "training"}
    request = _request([private], [], [])
    request["group_key"] = None
    request["qualification_cases"] = [{"reading": 3, "answer": 4}, _case(4)]
    with pytest.raises(ValueError, match="evidence overlap"):
        RSI.open(tmp_path).plan(**request)
    with pytest.raises(ValueError, match="only development"):
        _request([{**private, "stage": "verification"}], [], [])


@pytest.mark.parametrize("gepa_first", [True, False])
@pytest.mark.parametrize("explicit_payload", [True, False])
def test_tagged_private_examples_cannot_cross_runs_in_either_direction(
    tmp_path: Path, gepa_first: bool, explicit_payload: bool
) -> None:
    calls: list[tuple[str, int]] = []
    traces: list[Observation] = []
    row = {"reading": 3, "answer": 4}
    private: dict[str, Any] = {**row, "stage": "training"}
    if explicit_payload:
        private["payload"] = row
    direct = _request([private], calls, traces)
    direct.update(qualification_cases=[_case(5), _case(6)], group_key=None)
    grid = {
        **direct,
        "strategies": {},
        "search": "grid",
        "qualification_cases": [{**row, "stage": "qualification"}, _case(4)],
    }
    first, second = (direct, grid) if gepa_first else (grid, direct)
    assert RSI.open(tmp_path).improve(**first).disposition == "qualified"
    calls.clear()
    traces.clear()
    with pytest.raises(ValueError, match="already used"):
        RSI.open(tmp_path).improve(**second)
    assert not calls and not traces


def test_callable_tuning_declines_only_selected_gepa_before_dispatch() -> None:
    def adjust(reading: int, *, offset: int = 0) -> int:
        pytest.fail("the host function ran during planning")

    calls: list[tuple[str, int]] = []
    traces: list[Observation] = []
    rows = [Case(i, i + 1) for i in range(4)]
    settings: dict[str, Any] = dict(
        space={"offset": [0, 1]},
        budget=Budget(evaluations=14),
        version="local",
        strategies=_request([_case(3)], calls, traces)["strategies"],
    )
    for search in ("reflect-v1", "adaptive", ("grid", "reflect-v1")):
        with pytest.raises(ValueError, match="GEPA.*RSI.improve"):
            prepare(adjust, rows, search=search, **settings)
    assert prepare(adjust, rows, search="grid", **settings).plan["ready"]
    assert not calls and not traces


def test_failed_reflection_keeps_its_reservations_across_reopen(tmp_path: Path) -> None:
    def fail(messages: tuple[FrozenMap, ...]) -> Reply:
        raise RuntimeError("reflection interrupted")

    calls: list[tuple[str, int]] = []
    traces: list[Observation] = []
    request = _request([_case(9)], calls, traces)
    strategy = request["strategies"]["reflect-v1"]
    request["strategies"]["reflect-v1"] = replace(
        strategy, reflection=replace(strategy.reflection, generate=fail)
    )
    with pytest.raises(RuntimeError, match="reflection interrupted"):
        RSI.open(tmp_path).improve(**request)
    assert ("train", 9) in calls
    assert [trace.kind for trace in traces] == ["procedure.optimization.failure"]
    calls.clear()
    profile = RSI.open(tmp_path)
    assert profile.history() == ()
    request.update(search="grid", strategies={}, qualification_cases=[_case(9), _case(6)])
    with pytest.raises(ValueError, match="already used"):
        profile.improve(**request)
    assert not calls


def test_undeclared_groups_and_calibration_references_are_not_private_training(
    tmp_path: Path,
) -> None:
    profile = RSI.open(tmp_path)
    with pytest.raises(ValueError, match="group key"):
        profile.plan(**_request([{"reading": 9}], [], []))
    report = calibration()
    request = _request([{**_case(9), "case_id": "r-confirm-0"}], [], [])
    request.update(
        objective=report.plan.objective,
        evaluator=CalibratedEvaluator(report, lambda *_: {}, lambda *_: 1),
    )
    with pytest.raises(ValueError, match="overlap evaluator references"):
        profile.plan(**request)


def test_gepa_inputs_are_frozen_reserved_and_replayed_without_more_calls(tmp_path: Path) -> None:
    calls: list[tuple[str, int]] = []
    traces: list[Observation] = []
    private = [_case(1), {**_case(9), "note": "private calibration"}]
    request = _request(private, calls, traces)
    profile = RSI.open(tmp_path, compact_checkpoints=True)
    plan = profile.plan(**request)
    assert plan["gepa"] == {"examples": {"reflect-v1": 2}, "reserved_development": 3}
    assert plan["splits"]["development"] == 2 and not calls
    private[1]["payload"]["reading"] = 3
    private[:] = [_case(3), _case(4)]
    result = profile.improve(**request, run_id="first")
    assert result.disposition == "qualified"
    assert sorted(i for op, i in calls if op == "reflect") == [1, 9]
    assert sorted(i for op, i in calls if op == "score") == [1, 1, 2, 2, 3, 3, 4, 4]
    (trace,) = traces
    assert result.experiments[0]["provenance"]["trace_root"] == trace.root
    assert {m["input"]["payload"]["reading"] for m in trace.value["measurements"]} == {1, 9}
    splits = EvidenceLedger.from_dict(result.evidence).to_dict()["splits"]
    assert len(splits["development"]["ids"]) == 3
    assert digest({"reading": 9}) in splits["development"]["payloads"]
    assert "private calibration" not in canonical_json(profile.history())

    calls.clear()
    traces.clear()
    reopened = RSI.open(tmp_path)
    assert reopened.improve(**request, run_id="first") == result
    method = request["strategies"]["reflect-v1"]
    for changed in (
        replace(method, development_cases=[_case(8)]),
        replace(method, reflection=replace(method.reflection, model_id="second")),
        replace(method, rounds=2),
    ):
        with pytest.raises(ValueError, match="different objective, workload or policy"):
            reopened.improve(**{**request, "strategies": {"reflect-v1": changed}}, run_id="first")
    assert not calls and not traces


def test_private_cases_and_protected_groups_stay_disjoint_across_runs(tmp_path: Path) -> None:
    calls: list[tuple[str, int]] = []
    traces: list[Observation] = []
    original = _request([_case(9)], calls, traces)
    assert RSI.open(tmp_path).improve(**original).disposition == "qualified"
    calls.clear()
    traces.clear()
    profile = RSI.open(tmp_path)
    for private in (_case(3), {**_case(8), "site": "station-4"}):
        request = _request([private], calls, traces)
        request["qualification_cases"] = [_case(5), _case(6)]
        assert profile.plan(**request)["ready"]
        with pytest.raises(ValueError, match="already used"):
            profile.improve(**request)
    # Even a subsequent grid search cannot promote private examples to a test.
    grid = {**original, "strategies": {}, "search": "grid"}
    for reused in (_case(9), {**_case(8), "site": "station-9"}):
        with pytest.raises(ValueError, match="already used"):
            profile.improve(**{**grid, "qualification_cases": [reused, _case(6)]})
    assert not calls and not traces


def test_old_report_without_private_case_binding_is_historical_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, int]] = []
    traces: list[Observation] = []
    profile = RSI.open(tmp_path)
    # Reproduce a writer that recorded only the method name.
    with monkeypatch.context() as patch:
        patch.setattr(client_module, "_gepa_inputs", lambda *_: FrozenMap())
        original = profile.improve(**_request([_case(3)], calls, traces), run_id="before")
    assert original.disposition == "qualified" and ("reflect", 3) in calls
    calls.clear()
    traces.clear()
    with pytest.raises(ValueError, match="evidence overlap"):
        profile.improve(**_request([_case(3)], calls, traces), run_id="before")
    # A corrected proposer cannot silently reuse the original measurements.
    with pytest.raises(ValueError, match="different objective, workload or policy"):
        profile.improve(**_request([_case(1)], calls, traces), run_id="before")
    assert not calls and not traces and profile.history() == (original.to_dict(),)
