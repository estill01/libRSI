"""Equality that a downstream invoice exporter and billing ledger can observe."""

from __future__ import annotations

from math import copysign
from pathlib import Path
from types import ModuleType
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI, ImpactPolicy
from librsi.tuning import (
    Activity,
    Case,
    Pilot,
    TrialEstimate,
    capture,
    prepare,
    prepare_pilot,
    scout,
    study,
)


def invoice(order: int) -> dict[str, list[float]]:
    return {"shipping": [-0.0], "items": [float(order)]}


def changed(order: int, defect: str) -> dict[str, list[float]]:
    answer = invoice(order)
    if defect == "header":
        return dict(reversed(list(answer.items())))
    if defect == "credit":
        answer["shipping"][0] = 0.0
    return answer


@pytest.mark.parametrize("defect", ["header", "credit", "none"])
@pytest.mark.parametrize("stage", ["search", "independent", "follow-up"])
def test_cheaper_method_must_preserve_invoices_in_every_panel(defect: str, stage: str) -> None:
    method = []

    def serve(order: int, *, compact: Literal[0, 1] = 0) -> dict[str, list[float]]:
        method.append(compact)
        if compact and order // 10 == {"search": 0, "independent": 1, "follow-up": 2}[stage]:
            return changed(order, defect)
        return invoice(order)

    def cases(start: int) -> list[Case]:
        return [Case(i, invoice(i)) for i in range(start, start + 6)]

    impact = ImpactPolicy(uses=10000, value_per_unit=1, compute_unit_cost=0.01)
    trial = prepare(
        serve,
        cases(0),
        verification=cases(10),
        impact=impact,
        objective="minimize bytes",
        measure=lambda value, row: {"bytes": 2 if method[-1] else 20},
    )
    result = trial.run()
    assert not result.result.adopted
    assert result.fallback == {"compact": 0}
    if stage != "follow-up" and defect != "none":
        assert result.config is None
        assert trial.choice() == result.fallback
        if stage == "independent":
            assert result.impact and not result.impact["accepted"]
        return
    assert result.config == {"compact": 1}
    check = trial.prepare_followup(cases(20))
    answer = check.run()
    assert answer["accepted"] is (defect == "none")
    assert check.choice_for(30) == {"compact": int(defect == "none")}


@pytest.mark.parametrize("defect", ["header", "credit"])
def test_duplicate_answers_with_observable_variation_close_the_window(defect: str) -> None:
    ordered = True

    def serve(order: int, *, compact: Literal[0, 1] = 0) -> dict[str, list[float]]:
        return invoice(order) if ordered else changed(order, defect)

    window = capture(serve)
    before = window(8)
    ordered = False
    after = window(8)
    assert before == after
    assert list(before) != list(after) or copysign(1, before["shipping"][0]) != copysign(
        1, after["shipping"][0]
    )
    summary = window.summary()
    assert (
        summary["state"] == "conflict" and summary["retained"] == 0 and summary["duplicates"] == 0
    )


def test_explicit_negative_zero_change_is_not_the_default_fee(tmp_path: Path) -> None:
    path = tmp_path / "fees.py"
    source = """from math import copysign
def fee(order, *, adjustment=0.0):
    return copysign(float(order),adjustment)
def replay(start):
    return [fee(i,adjustment=-0.0) for i in range(start,start+6)]
"""
    path.write_text(source)
    host = ModuleType("fees")
    exec(compile(source, str(path), "exec", dont_inherit=True), vars(host))
    report = scout(
        tmp_path,
        lambda: host.replay(1),
        allow=[host.fee],
        spaces={host.fee: {"adjustment": [0.0, 1.0]}},
        minimum_time_coverage=0,
    )
    window = report.capture()
    bills: list[float] = []
    observed = window.collect(lambda: bills.extend(host.replay(20)))
    assert bills == [-20, -21, -22, -23, -24, -25]
    assert observed["overrides"] == 6 and observed["accepted"] == observed["retained"] == 0


def test_legacy_comparisons_cannot_authorize_a_new_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def serve(order: int, *, compact: Literal[0, 1] = 0) -> dict[str, list[float]]:
        calls.append(compact)
        return invoice(order)

    options: dict[str, Any] = dict(
        profile=RSI.open(tmp_path),
        case_key=b"i" * 32,
        version="billing",
        run_id="invoices",
        objective="minimize bytes",
        measure=lambda value, row: {"bytes": 1 if calls[-1] else 20},
    )
    cases = [Case(i, invoice(i)) for i in range(6)]
    with monkeypatch.context() as old:
        old.setattr(study, "_SCORER", "tuning-v1", raising=False)
        prior = prepare(serve, cases, **options)
        assert prior.run().config == {"compact": 1}
    calls.clear()
    with pytest.raises(ValueError, match="criteria|different"):
        prepare(serve, cases, **options).run()
    assert not calls
    assert prior.plan["answer_rule"] == "tuning-v1"
    assert prepare(serve, cases, **options).plan["answer_rule"] == "tuning-v2"


def test_pilot_cannot_turn_a_swapped_header_into_an_opportunity() -> None:
    history = Activity()
    history.record_total("invoice", calls=30, work=600, elapsed_ns=1000)
    calls = []

    def serve(order: int, *, compact: Literal[0, 1] = 0) -> dict[str, list[float]]:
        calls.append((order, compact))
        return changed(order, "header") if compact else invoice(order)

    trial = prepare(
        serve,
        [Case(i, invoice(i)) for i in range(6)],
        name="invoice",
        objective="minimize work",
        measure=lambda value, row: {"work": 1 if calls[-1][1] else 20},
    )
    option = Pilot(
        TrialEstimate(trial, next_cost=3),
        setting={"compact": 1},
        cases=[Case(i, invoice(i)) for i in range(40, 44)],
        cost=1,
    )
    study_plan = prepare_pilot(history, [option], unit="work", available=10, maximum_calls=20)
    result = study_plan.run()
    assert result.report["selected"] is None
    assert result.report["resource_usage"]["compute_units"] == len(calls) == 8
    assert all(40 <= order < 44 for order, _ in calls)
