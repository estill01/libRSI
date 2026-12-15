"""A single setting can be checked and priced without pretending a route is constant."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI, Budget, ImpactPolicy
from librsi.identity import digest
from librsi.resources import Cancelled
from librsi.tuning import (
    Case,
    RedundantControl,
    Route,
    Trial,
    account_followup,
    prepare,
    verify_followup,
)
from librsi.tuning.followup import FollowUp

from .test_tuning_follow_verify import _rebind, _seal


def _panel(start: int) -> list[Case]:
    return [Case(x, x, group=f"job-{x // 2}") for x in range(start, start + 8)]


def _job(
    calls: list[tuple[int, str]],
    directory: Path | None = None,
    hook: Callable[[int], None] | None = None,
    *,
    defeat: bool = False,
) -> Trial:
    def total(order: int, *, method: Literal["scan", "index", "sort"] = "scan") -> int:
        calls.append((order, method))
        if hook:
            hook(order)
        return order

    def measure(answer: int, case: Case) -> dict[str, float]:
        reads = {"scan": 20, "index": 3, "sort": 1 if defeat and answer >= 100 else 7}
        return {"reads": reads[calls[-1][1]]}

    options: dict[str, Any] = {}
    if directory is not None:
        options = dict(
            name="invoice",
            run_id="first",
            profile=RSI.open(directory),
            version="v1",
            case_key=b"m" * 32,
        )
    return prepare(
        total,
        _panel(10),
        qualification=_panel(30),
        verification=_panel(50),
        impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=0.5, setup_cost=4),
        objective="minimize reads",
        measure=measure,
        **options,
    )


def _later(trial: Trial) -> FollowUp:
    return trial.prepare_followup(
        _panel(100),
        mode="fixed",
        controls={"other": {"method": "sort"}},
        budget=Budget(compute_units=24, evaluations=3),
        retain_measurements=True,
    )


def test_fixed_job_replays_the_prior_bill_and_one_unchanged_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[int, str]] = []
    trial = _job(calls, tmp_path)
    original = trial.run()
    assert original.config == {"method": "index"} and len(calls) == 56
    with pytest.raises(RedundantControl, match="already available"):
        trial.prepare_followup(_panel(100), mode="fixed", controls={"direct": {"method": "index"}})
    assert len(calls) == 56 and trial.followup_record() is None
    check = _later(trial)
    with pytest.raises(RuntimeError, match="complete"):
        check.fixed_setting()

    def unexpected(*args: Any, **kwargs: Any) -> None:
        pytest.fail("a fixed setting has no advice lookup on the request path")

    monkeypatch.setattr(Trial, "choice_for", unexpected)
    monkeypatch.setattr(Trial, "choices_for", unexpected)
    report = check.run()
    assert check.plan["schema"] == "librsi.followup-plan/v2"
    assert report["schema"] == "librsi.followup/v2" and report["accepted"]
    assert not report["deployment_authorized"] and report["active"] == {"method": "scan"}
    assert report["advice_ns"] == report["lookups"] == 0
    assert report["settings"] == {digest(original.config): 8}
    assert report["costs"]["total"] == 0.5 * (56 + 24) + 4 == 44
    assert len(calls) == 80
    assert {method for _, method in calls[56:]} == {"index", "sort", "scan"}
    assert check.account().fixed_setting() == check.fixed_setting() == original.config
    assert check.account(extra_cost=356).fixed_setting() == original.fallback
    assert check.account(extra_per_use_cost=4).fixed_setting() == original.fallback
    offline = account_followup(
        original.result, check.plan, report, extra_cost=356, expected_root=report["root"]
    )
    assert offline["worst"]["lower"] == 0 and not offline["accepted"]
    assert _later_after_restart(tmp_path, calls, report) == original.config
    assert len(calls) == 80
    with pytest.raises(ValueError, match="only fixed"):
        check.choice_for(55)
    with pytest.raises(ValueError, match="only fixed"):
        check.choices_for(_panel(201))
    trial.cancel()
    with pytest.raises(Cancelled):
        check.fixed_setting()


def _later_after_restart(directory: Path, calls: list[tuple[int, str]], prior: Any) -> Any:
    resumed = _job(calls, directory)
    resumed.run()
    follow = _later(resumed)
    assert follow.run() == prior
    return follow.account().fixed_setting()


def test_new_direct_winner_and_resealed_lookups_cannot_authorize_a_fixed_setting() -> None:
    calls: list[tuple[int, str]] = []
    job = _job(calls, defeat=True)
    source = job.run()
    check = _later(job)
    report = check.run()
    assert not report["accepted"] and source.config
    assert check.fixed_setting() == check.account().fixed_setting() == source.fallback
    verify_followup(source.result, check.plan, report)
    for change in ({"advice_ns": 1}, {"lookups": 8}, {"settings": {digest(source.fallback): 8}}):
        forged = report.to_dict()
        forged.update(change)
        _seal(forged)
        with pytest.raises(ValueError):
            verify_followup(source.result, check.plan, forged)
    plan, altered = check.plan.to_dict(), report.to_dict()
    plan["controls"]["other"]["setting"] = plan["candidate"]
    _rebind(plan, altered)
    with pytest.raises(ValueError, match="duplicate control"):
        verify_followup(source.result, plan, altered)
    assert len(calls) == 80


def test_fixed_advice_rechecks_the_job_and_its_controls_after_accounting() -> None:
    calls: list[tuple[int, str]] = []
    trial = _job(calls)
    trial.run()
    later = _later(trial)
    later.run()
    advice = later.account()
    fn = trial._source.raw.function
    assert fn.__kwdefaults__ == {"method": "scan"}
    fn.__kwdefaults__["method"] = "index"
    with pytest.raises(ValueError, match="defaults changed"):
        advice.fixed_setting()


def test_fixed_review_stops_after_a_cancelled_application_call() -> None:
    calls: list[tuple[int, str]] = []

    def stop(n: int) -> None:
        if n >= 100:
            check.cancel()

    trial = _job(calls, hook=stop)
    trial.run()
    check = _later(trial)
    with pytest.raises(Cancelled):
        check.run()
    record = trial.followup_record()
    assert record and record["state"] == "aborted"
    assert record["report"]["resource_usage"]["compute_units"] == 1
    assert len(calls) == 57
    with pytest.raises(Cancelled):
        check.fixed_setting()


def test_routes_substitutes_and_per_request_reviews_do_not_supply_a_constant() -> None:
    calls: list[str] = []

    def cost(_: Any, case: Case) -> dict[str, int]:
        return {"reads": 10 if calls[-1] == "old" else 1}

    def first(n: int) -> int:
        calls.append("old")
        return n

    def other(n: int) -> int:
        calls.append("new")
        return n

    flip = prepare(
        first, _panel(10), alternatives={"other": other}, objective="minimize reads", measure=cost
    )
    assert flip.run().config
    policy = ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=1)
    with pytest.raises(ValueError, match="substitute"):
        flip.prepare_followup(_panel(40), mode="fixed", impact=policy)
    ordinary = flip.prepare_followup(_panel(40), impact=policy)
    ordinary.run()
    with pytest.raises(ValueError, match="only each"):
        ordinary.fixed_setting()

    def packed(items: list[int], *, method: Literal["old", "new"] = "old") -> int:
        calls.append(method)
        return sum(items)

    rows = [Case([i] * n, i * n, group=f"id-{i}") for i in range(10, 18) for n in (1, 3, 8, 14)]
    routed = prepare(packed, rows, route=Route("items"), objective="minimize reads", measure=cost)
    assert routed.run().config
    with pytest.raises(ValueError, match="route"):
        routed.prepare_followup(rows, mode="fixed", impact=policy)
