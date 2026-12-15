"""Screen executable changes and price the observed requests independently of group size."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import pytest

from librsi.autonomous import Objective
from librsi.identity import digest
from librsi.search import Real
from librsi.tuning import (
    Activity,
    Case,
    Pilot,
    PilotStudy,
    Route,
    Trial,
    TrialEstimate,
    prepare,
    prepare_pilot,
    verify_pilot,
)


def _study(*options: Pilot, calls: int = 1000, unit: str = "work") -> PilotStudy:
    activity = Activity()
    for item in options:
        activity.record_total(
            item.estimate.trial.plan["component"],
            calls=calls,
            work=20 * calls,
            elapsed_ns=50 * calls,
        )
    return prepare_pilot(activity, options, unit=unit, available=10, maximum_calls=120)


def _work(answer: int, case: Case) -> dict[str, int]:
    return {"work": answer}


def _grouped(*, secondary: bool = False, count: int = 20, calls: int = 1000) -> PilotStudy:
    def service(order: int, *, fast: int = 0) -> tuple[int, int]:
        work = 20 - fast * (1 if order < 100 else -1)
        return (20 - fast if secondary else work), work

    def measure(answer: tuple[int, int], case: Case) -> dict[str, int]:
        return {"work": answer[0], "latency": answer[1]}

    trial = prepare(
        service,
        [Case(i) for i in range(4)],
        space={"fast": [0, 1]},
        objective=Objective(minimize=["work", "latency"] if secondary else "work"),
        measure=measure,
    )
    rows = [Case(i, group=str(i)) for i in range(10, 19)]
    rows.extend(Case(i, group="busy") for i in range(100, 100 + count))
    priced = count != 20
    probe = Pilot(
        TrialEstimate(trial, next_cost=2, remaining_gain_per_use=5 if priced else None),
        setting={"fast": 1},
        cases=rows,
        cost=1,
        value_per_unit=0.1 if priced else None,
    )
    return _study(probe, calls=calls, unit="credits" if priced else "work")


@pytest.mark.parametrize("metric", ["work", "latency"])
def test_request_losses_veto_a_positive_group_estimate(metric: str) -> None:
    pilot = _grouped(secondary=metric == "latency")
    result = pilot.run().report
    row = result["trials"]["service"]
    effect = row["comparison"]
    assert effect["metrics"][metric]["lower"] > 0
    assert effect["metrics"][metric]["n"] == 10
    assert effect["request_mix"]["metrics"][metric]["ratio"] == (-11, 29)
    assert not effect["request_mix"]["accepted"]
    assert row["net_ratio"] == ((-11087, 29) if metric == "work" else (997, 1))
    assert row["decision"] == "pilot-failed" and result["selected"] is None
    assert result["schema"] == "librsi.pilot-decision/v2"
    assert verify_pilot(pilot.plan, result, expected_root=result["root"]) == result


def test_request_ceiling_and_decimal_conversion_keep_the_exact_tie() -> None:
    # One unit saved per 17 requests, each unit worth 0.1, total price 3.
    for calls in (510, 511):
        result = _grouped(count=8, calls=calls).run().report
        row = result["trials"]["service"]
        assert row["comparison"]["accepted"]
        assert row["comparison"]["request_mix"]["metrics"]["work"]["ratio"] == (1, 17)
        assert row["net_ratio"] == ((0, 1) if calls == 510 else (1, 170))
        assert result["selected"] == (None if calls == 510 else "service")


def _seal(record: dict[str, Any]) -> None:
    record.pop("root")
    record["root"] = digest(record)


def test_v1_verifies_the_original_group_only_decision() -> None:
    pilot = _grouped()
    plan = pilot.plan.to_dict()
    report = pilot.run().report.to_dict()
    assert plan["schema"] == "librsi.pilot-plan/v2" and report["selected"] is None
    # Reconstruct the earlier receipt on the same raw observations. The
    # earlier writer multiplied the grouped lower bound by the request count.
    plan["schema"] = "librsi.pilot-plan/v1"
    for field in ("native_request", "grid_rank", "shared_knobs", "family_root"):
        del plan["trials"]["service"][field]
    _seal(plan)
    row = report["trials"]["service"]
    comparison = row["comparison"]
    del comparison["request_mix"]
    comparison["accepted"] = True
    metric = comparison["metrics"]["work"]
    exact = metric.get("ratios", {}).get("lower")
    lower = Fraction(*exact) if exact else Fraction(str(metric["lower"]))
    net = lower * 1000 - 3
    assert net > 0
    row.update(
        decision="selected", screened_net=float(net), net_ratio=[net.numerator, net.denominator]
    )
    report.update(schema="librsi.pilot-decision/v1", plan_root=plan["root"], selected="service")
    _seal(report)
    assert verify_pilot(plan, report, expected_root=report["root"])["selected"] == "service"
    with pytest.raises(ValueError):
        verify_pilot(pilot.plan, report, expected_root=report["root"])


def _option(trial: Trial, rows: list[Case], **setting: Any) -> Pilot:
    return Pilot(TrialEstimate(trial, next_cost=2), setting=setting, cases=rows, cost=1)


def test_substitute_must_match_lookup_without_expanding_development_forms() -> None:
    calls: list[int] = []

    def current(order: int, tax: int = 0) -> int:
        calls.append(order)
        return 20

    def indexed(order: int, tax: int = 1) -> int:
        calls.append(order)
        return 10

    trial = prepare(
        current,
        [Case(i) for i in range(4)],
        alternatives={"index": indexed},
        objective="minimize work",
        measure=_work,
    )
    with pytest.raises(ValueError, match="serving lookup"):
        _study(_option(trial, [Case.call((i,), {"tax": 0}) for i in (100, 101)], method="index"))
    assert not calls
    decision = _study(_option(trial, [Case(100), Case(101)], method="index")).run()
    assert decision.run().config == {"method": "index"}
    assert trial.choice_for(100) == {"method": "index"}
    assert trial.choice_for(100, tax=0) == {"method": "current"}


def test_routed_fallback_can_handle_a_new_form_outside_the_active_branch() -> None:
    def current(order: int, tax: int = 0) -> int:
        return 20

    def indexed(order: int) -> int:
        return 10

    trial = prepare(
        current,
        [Case(i) for i in (1, 2, 5, 10)],
        qualification=[Case(i) for i in (3, 4, 7, 8)],
        alternatives={"index": indexed},
        objective="minimize work",
        measure=_work,
        route=Route("order", kind="integer", cutoffs=(5,), maximum=10),
    )
    route = dict(setting={"method": "index"}, minimum=5)
    with pytest.raises(ValueError, match="serving lookup"):
        _study(_option(trial, [Case(6), Case.call((9,), {"tax": 0})], route=route))
    valid = _option(trial, [Case(6), Case.call((11,), {"tax": 0})], route=route)
    observed = _study(valid).run().report["observations"]["current"]
    assert [r["work"] for r in observed["challenger"]] == [10, 20]


def test_shared_substitute_binds_hidden_defaults_across_components() -> None:
    def batch(x: int, y: int = 0) -> int:
        pytest.fail("the baseline ran during planning")

    def direct(x: int, y: int = 1) -> int:
        pytest.fail("the other baseline ran during planning")

    def shared(x: int, y: int = 1) -> int:
        pytest.fail("the shared alternative ran during planning")

    main = prepare(
        batch,
        [Case(i) for i in range(4)],
        alternatives={"fast": shared},
        objective="minimize work",
        measure=_work,
    )
    other = prepare(
        direct,
        [Case.call((i, 1)) for i in range(99, 103)],
        alternatives={"fast": shared},
        objective="minimize work",
        measure=_work,
    )
    probe = _option(main, [Case(101), Case(102)], method="fast")
    second = _option(other, [Case.call((i, 1)) for i in (120, 121)], method="fast")
    with pytest.raises(ValueError, match="another study"):
        _study(probe, second)


def test_shared_method_is_tunable_elsewhere_and_accepts_named_inputs() -> None:
    class Service:
        def lookup(self, x: int, y: int = 1) -> int:
            pytest.fail("the shared service ran during planning")

    def batch(x: int, y: int = 0) -> int:
        pytest.fail("the original service ran during planning")

    service = Service()
    first = prepare(
        batch,
        [Case(0), Case.call((1, 1)), Case(2), Case.call((3, 1))],
        alternatives={"index": service.lookup},
        objective="minimize work",
        measure=_work,
        version="local",
    )
    direct = prepare(
        service.lookup,
        [Case.call((), {"x": i}) for i in range(99, 103)],
        space={"y": [0, 1]},
        initial={"y": 0},
        objective="minimize work",
        measure=_work,
        version="local",
    )
    second = _option(direct, [Case(120), Case(121)], y=1)
    for inputs in ([Case(101), Case(102)], [Case.call((101, 1)), Case.call((102, 1))]):
        with pytest.raises(ValueError, match="another study"):
            _study(_option(first, inputs, method="index"), second)
    plan = _study(_option(first, [Case(201), Case(202)], method="index"), second).plan
    assert plan["ready"]
    assert plan["trials"]["batch"]["shared_knobs"] == {"index": ("y",)}
    assert plan["trials"]["lookup"]["shared_knobs"] == {"current": ("y",)}


def test_typed_grid_rank_and_no_second_pilot_on_a_sampled_trial() -> None:
    calls: list[int] = []

    def service(order: int, *, index: int = 1) -> int:
        calls.append(order)
        return 10 if index is True else 20

    trial = prepare(
        service,
        [Case(i) for i in range(4)],
        space={"index": [1, True, 2]},
        trials=1,
        search=("grid", "exhaustive"),
        objective="minimize work",
        measure=_work,
    )
    with pytest.raises(ValueError, match="grid allowance"):
        _study(_option(trial, [Case(100), Case(101)], index=2))
    pilot = _study(_option(trial, [Case(100), Case(101)], index=True))
    assert pilot.plan["trials"]["service"]["grid_rank"] == 1
    assert not calls
    decision = pilot.run()
    with pytest.raises(RuntimeError, match="already sampled"):
        _study(_option(trial, [Case(110), Case(111)], index=True))
    assert calls == [100, 100, 101, 101] and trial.available
    choice = decision.run().config
    assert choice and choice["index"] is True


def test_real_grid_checks_reachability_without_expanding_large_grids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def service(order: int, *, rate: float = 0.0) -> int:
        pytest.fail("grid planning called the service")

    def main(points: int, search: str) -> Trial:
        return prepare(
            service,
            [Case(i) for i in range(4)],
            space={"rate": Real(0, 1, points)},
            objective="minimize work",
            measure=_work,
            search=search,
        )

    cases = [Case(10), Case(11)]
    trial = main(5, "grid")
    with pytest.raises(ValueError, match="grid allowance"):
        _study(_option(trial, cases, rate=0.4))
    pilot = _study(_option(trial, cases, rate=0.5))
    assert pilot.plan["trials"]["service"]["grid_rank"] == 2

    def unused(self: Real) -> tuple[float, ...]:
        pytest.fail("planning expanded an unbounded real grid")

    monkeypatch.setattr(Real, "grid", unused)
    with pytest.raises(ValueError, match="4096 real points"):
        _study(_option(main(100_000, "grid"), cases, rate=0.5))
    unranked = _study(_option(main(100_000, "adaptive"), cases, rate=0.4))
    assert unranked.plan["trials"]["service"]["grid_rank"] is None
