"""End-to-end paid verification through the native profile and callable API."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI, Budget, ImpactPolicy, Objective, Target
from librsi.identity import digest
from librsi.resources import BudgetExceeded, Cancelled
from librsi.tuning import Case, prepare

RATES = ImpactPolicy(
    uses=100,
    value_per_unit=0.1,
    compute_unit_cost=0.01,
    setup_cost=2,
    per_use_cost=0.01,
    controls={"pair": {"page": 2}},
)
TRAIN = [Case(i) for i in range(10, 20)]
PANELS = {"ordinary": [Case(i) for i in range(60, 68)], "large": [Case(i) for i in range(100, 108)]}


def _cost(result, case):
    return {"reads": result}


def _plan(fn, **override):
    kwargs = dict(impact=RATES, verification=PANELS, objective="minimize reads", measure=_cost)
    return prepare(fn, TRAIN, **{**kwargs, **override})


def test_frozen_winner_must_beat_all_controls_after_paying_for_all_three_phases():
    calls = []

    def read(n, *, page: Literal[1, 2, 4] = 1):
        calls.append((n, page))
        return (n + page - 1) // page

    trial = _plan(read)
    plan = trial.plan
    assert plan["verification_scheduled"] and plan["budget"]["evaluations"] == 8
    assert plan["maximum_calls"] == 75 and not calls
    assert plan["impact"]["panels"] == (("ordinary", 8), ("large", 8))
    report = trial.run()
    results = report.impact
    assert report.config == trial.choice() == {"page": 4} and results and results["accepted"]
    assert report.fallback == {"page": 1}
    assert report.result.resource_usage["compute_units"] == len(calls) == 75
    assert report.result.resource_usage["evaluations"] == 8
    assert report.result.evidence["seals"]["verification"]
    assert results["total_cost"] == 2.75 and results["costs"]["compute"] == 0.75
    assert len({page for n, page in calls if 17 <= n <= 19}) == 2
    assert all({page for n, page in calls if n == x} == {1, 2, 4} for x in (60, 105))
    assert [calls[i][0] for i in range(27, 75, 3)] == [*range(60, 68), *range(100, 108)]
    assert len({calls[i][1] for i in (27, 30, 33)}) == 3
    assert digest({k: v for k, v in results.items() if k != "root"}) == results["root"]
    pair = results["panels"]["ordinary"]["pair"]
    measured = pair["comparison"]["metrics"]["reads"]
    assert measured["alpha"] == 0.05 / 4 and measured["deltas"] == (15, 15, 15, 16, 16, 16, 16, 17)
    assert pair["projection"]["net"] == 153.75
    assert pair["projection"]["lower"] == pytest.approx(10 * measured["lower"] - 3.75)


def test_qualification_survives_but_shift_or_a_stronger_local_option_blocks_use():
    def read(n, *, page: Literal[1, 2, 4] = 1):
        if n >= 100 and page == 4:
            return 99
        return 100 // page

    report = _plan(read).run()
    assert report.result.improvements["qualification"]["accepted"]
    assert report.result.disposition == "impact-hold" and report.config is None
    assert report.impact and not report.impact["accepted"]
    assert {v["panel"] for v in report.impact["reasons"]} == {"large"}
    assert report.result.best_candidate == {"page": 4}
    assert report.result.best_candidate in report.result.rejected_candidates
    # A control coinciding with the selected setting costs no duplicate calls.
    control = replace(RATES, controls={"fixed": {"page": 4}})
    trial = _plan(read, impact=control, verification=PANELS["ordinary"])
    report = trial.run()
    assert report.impact and not report.config and trial.choice() == report.fallback
    assert report.impact["configurations"] == 2
    assert report.result.resource_usage["compute_units"] == 27 + 2 * 8
    projected = report.impact["panels"]["all"]["fixed"]["projection"]
    assert projected["first_passing_use"] is None and projected["net"] < 0


def test_exact_price_tie_and_case_loss_veto_even_economically_positive_mean():
    def read(n, *, page: Literal[1, 4] = 1):
        return 5 - page

    settings = ImpactPolicy(
        uses=10, value_per_unit=0.1, compute_unit_cost=0, per_use_cost=0.2, setup_cost=1
    )
    trial = _plan(read, impact=settings, verification=PANELS["large"])
    tie = trial.run().impact
    assert tie and not tie["accepted"] and trial.choice() == {"page": 1}
    value = tie["panels"]["all"]["baseline"]["projection"]
    assert value["lower"] == value["net"] == 0 and value["first_passing_use"] == 11

    def risky(n, *, page: Literal[1, 2] = 1):
        if page == 2:
            return 101 if n == 88 else 10
        return 100

    trial = _plan(
        risky,
        verification=[Case(n) for n in range(60, 90)],
        impact=replace(settings, max_case_loss=0),
    )
    rejected = trial.run().impact
    assert rejected and not rejected["accepted"]
    panel = rejected["panels"]["all"]["baseline"]
    assert panel["worst_gain"] == -1 and panel["projection"]["lower"] > 0
    assert [r["reason"] for r in rejected["reasons"]] == ["case-loss"]


def test_ineligible_candidate_never_opens_review_and_unsafe_control_cannot_support_a_gain():
    seen = []

    def slower(n, *, page: Literal[1, 2, 4] = 1):
        seen.append(n)
        return page

    refused = _plan(slower).run()
    assert not refused.config and refused.impact is None and max(seen) < 20
    assert refused.result.resource_usage["compute_units"] == len(seen)
    assert not any(x["stage"] == "verification" for x in refused.result.evidence["exposures"])

    def baseline(n, *, page: Literal[1, 2, 4] = 1):
        return 20 - page, int(n != 100 or page != 2)

    trial = _plan(
        baseline,
        objective=Objective(minimize="reads", constraints=["correct == 1"]),
        measure=lambda x, c: {"reads": x[0], "correct": x[1]},
    )
    report = trial.run()
    assert report.config is None and report.impact
    assert report.impact["panels"]["large"]["pair"]["control_violations"] == ("correct",)
    assert any(r["reason"] == "invalid-control" for r in report.impact["reasons"])


def test_panel_input_fences_and_minimum_call_allowance_precede_callbacks():
    def must_not_run(n, *, page: Literal[1, 2, 4] = 1):
        pytest.fail("called during admission")

    for panels, problem in (
        ({"first": [Case(10), Case(50)]}, "repeated"),
        ({"first": [Case(80), Case(51)], "second": [Case(52), Case(80)]}, "repeated"),
        (
            {
                "first": [Case(80, group="same"), Case(51)],
                "second": [Case(52), Case(53, group="same")],
            },
            "disjoint",
        ),
        ({"first": [Case(80, group="same"), Case(51, group="same")]}, "independent"),
        ({}, "fresh"),
    ):
        with pytest.raises(ValueError, match=problem):
            _plan(must_not_run, verification=panels)
    with pytest.raises(ValueError, match="together"):
        _plan(must_not_run, verification=None)
    with pytest.raises(ValueError, match="distinct settings"):
        _plan(must_not_run, impact=replace(RATES, controls={"a": {"page": 2}, "b": {"page": 2}}))
    for allowance in (Budget(evaluations=6), Budget(evaluations=8, compute_units=67)):
        denied = _plan(must_not_run, budget=allowance)
        assert not denied.available
        with pytest.raises(BudgetExceeded):
            denied.run()
    allowed = _plan(must_not_run, budget=Budget(evaluations=8, compute_units=68))
    assert allowed.available and allowed.plan["search_evaluations"] == 1


def test_changed_prices_are_new_requests_and_held_out_groups_stay_protected(tmp_path):
    calls = []

    def read(n, *, page: Literal[1, 2, 4] = 1):
        calls.append(n)
        return (n + page - 1) // page

    def prepare_run(run, **overrides):
        options = dict(
            verification={
                name: [Case(c.value, group=f"private-case-{c.value}") for c in rows]
                for name, rows in PANELS.items()
            }
        )
        return _plan(
            read,
            profile=RSI.open(tmp_path),
            version="one",
            case_key=b"Y" * 32,
            run_id=run,
            **{**options, **overrides},
        )

    first = prepare_run("a").run()
    assert first.impact and first.impact["accepted"] and len(calls) == 75
    assert prepare_run("a").run() == first
    with pytest.raises(ValueError, match="different"):
        prepare_run("a", impact=replace(RATES, uses=1)).run()
    with pytest.raises(ValueError):
        prepare_run("b", impact=replace(RATES, uses=1)).run()
    with pytest.raises(ValueError):
        prepare_run(
            "c", verification={"new": [Case(501), Case(502)]}, qualification=[Case(100), Case(200)]
        ).run()
    assert len(calls) == 75
    assert not any(b"private-case" in f.read_bytes() for f in tmp_path.rglob("*") if f.is_file())


def test_cancellation_during_verification_stops_future_measurements():
    seen = []

    def read(n, *, page: Literal[1, 2, 4] = 1):
        seen.append(n)
        if n == 60:
            task.cancel()
        return 100 // page

    task = _plan(read)
    with pytest.raises(Cancelled):
        task.run()
    assert len(seen) == 28 and seen[-1] == 60
    with pytest.raises(Cancelled):
        task.choice()


def test_native_review_binds_objective_and_charges_provider_usage(tmp_path):
    def judge(config, n, *, ledger):
        ledger.charge(cost_usd=0.05)
        return {"score": config["page"]}

    profile = RSI.open(tmp_path)
    inputs: dict[str, Any] = dict(
        target=Target("pages", {"page": 1}, {"page": [1, 2, 4]}),
        evaluator=judge,
        objective="maximize score",
        development_cases=[1, 2],
        qualification_cases=[3, 4],
        verification_cases=[5, 6, 7, 8],
        search="grid",
        transfer=False,
        impact=replace(RATES, panels=(("north", 2), ("south", 2))),
        budget=Budget(evaluations=8, compute_units=22, max_cost_usd=1.1),
    )
    plan = profile.plan(**inputs)
    assert plan["reserved_evaluations"] == 6 and plan["planned_samples"] == 22
    assert plan["verification_scheduled"] and not plan["blockers"]
    with pytest.raises(ValueError, match="recommendation-only"):
        profile.plan(**inputs, adoption="automatic_if_qualified")
    result = profile.improve(**inputs)
    assert result.disposition == "qualified" and not result.adopted
    assert result.resource_usage["cost_usd"] == 1.1
    assert result.verification["total_cost"] == 3.32
    assert result.verification["costs"]["reported"] == 1.1
    assert result.active == {"page": 1}


def test_verification_charges_repeats_and_project_vetoes_without_inflating_samples(
    tmp_path, monkeypatch
):
    import importlib.util

    from librsi.tuning import Project, study

    tick = 0
    counts = []

    class Clock:
        @staticmethod
        def perf_counter_ns():
            return tick

    def advance(n, speed):
        nonlocal tick
        tick += 40 // speed
        counts.append((n, speed))

    monkeypatch.setattr(study, "time", Clock)
    module = tmp_path / "scores.py"
    module.write_text(
        "from typing import Literal\n"
        "def predict(n, *, speed:Literal[1,2]=1):\n"
        "    observe(n, speed)\n"
        "    return n\n"
    )
    (tmp_path / "test_scores.py").write_text(
        "from scores import predict\ndef test_zero():\n    assert predict(0)==0\n"
    )
    spec = importlib.util.spec_from_file_location("scores", module)
    assert spec and spec.loader
    host = importlib.util.module_from_spec(spec)
    vars(host)["observe"] = advance
    spec.loader.exec_module(host)
    args: dict[str, Any] = dict(
        cases=[Case(i, i) for i in range(1, 5)],
        verification=[Case(i, i) for i in range(5, 9)],
        project=Project.inspect(tmp_path),
        impact=replace(RATES, controls={}),
        repeats=2,
    )
    # 2 settings x 8 cases x 2 repeats plus one unscored fixture in each of 6 evaluations.
    assert not prepare(
        host.predict, **args, budget=Budget(evaluations=6, compute_units=37)
    ).available
    trial = prepare(host.predict, **args, budget=Budget(evaluations=6, compute_units=38))
    assert trial.available and trial.plan["maximum_calls"] == 38 and not counts
    report = trial.run()
    assert report.impact and report.config == {"speed": 2}
    assert report.result.resource_usage["compute_units"] == len(counts) == 38
    assert sum(n == 0 for n, _ in counts) == 6
    metric = report.impact["panels"]["all"]["baseline"]["comparison"]["metrics"]["elapsed_ns"]
    assert metric["n"] == 4 and metric["mean"] == 20


def test_native_reopens_paid_review_without_repeating_completed_measurements(tmp_path):
    seen = []
    stopped = False

    def scorer(config, case):
        nonlocal stopped
        seen.append((config["page"], case))
        if case == 7 and not stopped:
            stopped = True
            raise InterruptedError
        return config["page"]

    kwargs: dict[str, Any] = dict(
        target=Target("work", {"page": 1}, {"page": [1, 2, 4]}),
        evaluator=scorer,
        objective="maximize score",
        search="grid",
        transfer=False,
        development_cases=[1, 2],
        qualification_cases=[3, 4],
        verification_cases=[5, 6, 7, 8],
        impact=RATES,
        budget=Budget(evaluations=8, compute_units=23),
    )
    with pytest.raises(InterruptedError):
        RSI.open(tmp_path).improve(**kwargs)
    interrupted = seen[-1]
    receipt = RSI.open(tmp_path).improve(**kwargs)
    assert receipt.verification["accepted"] and receipt.resource_usage["compute_units"] == 23
    assert receipt.resource_usage["evaluations"] == 8
    assert len(seen) == 23 and seen.count(interrupted) == 2
    assert len(set(seen)) == 22 and sum(c == 6 for _, c in seen) == 3
    assert receipt.verification["costs"]["compute"] == 0.23
    assert RSI.open(tmp_path).improve(**kwargs) == receipt and len(seen) == 23
