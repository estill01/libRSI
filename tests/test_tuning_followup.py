"""A second sample measures a recommendation in use, without reopening selection."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event
from types import ModuleType
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI, Budget, ImpactPolicy
from librsi.experimental import EvidenceLedger
from librsi.identity import digest
from librsi.resources import BudgetExceeded, Cancelled
from librsi.tuning import Case, FollowUp, Project, Trial, capture, followup, prepare, study

PRICES = ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=0.5, setup_cost=2)


def _rows(n):
    return [Case(i, i, group=f"customer-{i // 2}") for i in range(n, n + 8)]


def _trial(calls, *, priced=True, options=None, callback=None, first=0):
    def lookup(x, *, method: Literal["old", "new"] = "old"):
        calls.append((x, method))
        if callback is not None:
            return callback(x, method)
        return x

    def score(value, case):
        return {"reads": 10 if calls[-1][1] == "old" else 1}

    return prepare(
        lookup,
        _rows(first),
        qualification=_rows(first + 8),
        objective="minimize reads",
        measure=score,
        impact=PRICES if priced else None,
        verification=_rows(first + 16) if priced else None,
        **(options or {}),
    )


def test_paid_followup_binds_every_group_and_both_bills_without_adopting():
    calls: list[tuple[int, str]] = []
    trial = _trial(calls)
    with pytest.raises(RuntimeError, match="complete"):
        trial.prepare_followup(_rows(32))
    prior = trial.run()
    assert len(calls) == 48 and prior.config == {"method": "new"}
    panels = {"ordinary": _rows(32), "changed": _rows(40)}
    check = trial.prepare_followup(panels, mode="batch", extra_cost=4)
    assert isinstance(check, FollowUp) and check.plan["maximum_calls"] == 32
    assert check.plan["prior_cost"] == 30 and check.plan["groups"] == 8
    assert len(calls) == 48 and not trial.followup_record()
    with pytest.raises(RuntimeError, match="complete"):
        check.choices_for(_rows(64))
    # Mutation of the host list after planning cannot substitute unrelated requests.
    panels["ordinary"].clear()
    result = check.run()
    assert result["accepted"] and result["state"] == "completed"
    assert "measurements" not in result
    assert check.choices_for(_rows(64)[:2]) == ({"method": "new"},) * 2
    with pytest.raises(ValueError, match="batch"):
        check.choice_for(70)
    assert len(calls) == 80 and sorted(x for x, _ in calls[48:]) == sorted(list(range(32, 48)) * 2)
    assert result["root"] == digest({k: v for k, v in result.items() if k != "root"})
    assert result["plan_root"] == check.plan["root"] and result["source_root"] == digest(
        prior.result.to_dict()
    )
    assert (
        result["active"] == prior.fallback == {"method": "old"}
        and not result["deployment_authorized"]
    )
    assert result["lookups"] == 8 and result["settings"] == {digest(prior.config): 16}
    assert result["costs"]["total"] == 46 and result["resource_usage"]["compute_units"] == 32
    for panel in result["panels"].values():
        effect = panel["baseline"]
        metric = effect["comparison"]["metrics"]["reads"]
        assert metric["mean"] == 9 and metric["n"] == 4 and metric["alpha"] == 0.025
        assert (
            effect["projection"]["lower"] == 854 and effect["projection"]["first_passing_use"] == 6
        )
    (exposure,) = EvidenceLedger.from_dict(result["evidence"]).exposures
    assert exposure.purpose == "assessment" and exposure.stage == "followup"
    assert "customer-" not in repr(result) and "customer-" not in repr(check.plan)
    assert check.run() is result and trial.run() is prior
    assert trial.followup_record() == dict(state="completed", plan=check.plan, report=result)
    assert (
        trial.prepare_followup(
            {"ordinary": _rows(32), "changed": _rows(40)}, mode="batch", extra_cost=4
        ).run()
        == result
    )
    with pytest.raises(ValueError, match="different follow-up"):
        trial.prepare_followup(_rows(64)).run()
    assert len(calls) == 80


@pytest.mark.parametrize("mode,lookups,net", [("each", 8, -30), ("batch", 4, 30)])
def test_elapsed_objective_charges_real_lookup_at_its_independent_group_size(
    monkeypatch, mode, lookups, net
):
    class Clock:
        tick = 0

        @classmethod
        def perf_counter_ns(cls):
            return cls.tick

    def read(index, *, mode: Literal["old", "new"] = "old"):
        Clock.tick += 100 if mode == "old" else 10
        return index

    monkeypatch.setattr(study, "time", Clock)
    monkeypatch.setattr(followup, "time", Clock)
    trial = prepare(read, _rows(0), repeats=1)
    assert trial.run().config == {"mode": "new"}
    attr = "choice_for" if mode == "each" else "choices_for"
    ordinary = getattr(Trial, attr)

    def timed(self, *args, **kwargs):
        Clock.tick += 120
        return ordinary(self, *args, **kwargs)

    monkeypatch.setattr(Trial, attr, timed)
    report = trial.prepare_followup(_rows(8), mode=mode, impact=PRICES).run()
    assert report["lookups"] == lookups and report["advice_ns"] == lookups * 120
    assert report["accepted"] is (net > 0)
    pair = report["panels"]["all"]["baseline"]
    assert pair["comparison"]["metrics"]["elapsed_ns"]["lower"] == net
    assert pair["projection"]["lower"] == 100 * net - (16 + 16) * 0.5 - 2
    assert trial.choice() == {"mode": "new"} and report["active"] == {"mode": "old"}


def test_followup_correctness_blocks_a_cheaper_method_on_later_data():
    calls: list[tuple[int, str]] = []

    def shifts(x, mode):
        return x - 1 if mode == "new" and x == 61 else x

    trial = _trial(calls, callback=shifts)
    assert trial.run().config
    later = trial.prepare_followup(
        {"steady": _rows(40), "rare": _rows(56)}, retain_measurements=True
    )
    report = later.run()
    assert report["observed_root"] == digest([later.plan["root"], report["measurements"]])
    assert report["measurements"]["candidate"][13]["matches_reference"] == 0
    assert later.choice_for(61) == {"method": "old"}
    later.cancel()
    with pytest.raises(Cancelled):
        later.choice_for(61)
    assert not report["accepted"] and report["active"] == {"method": "old"}
    assert report["reasons"] == ({"reason": "constraint", "panel": "rare", "control": "baseline"},)
    weak = report["panels"]["rare"]["baseline"]
    assert weak["projection"]["clears_net"]
    assert weak["comparison"]["violations"] == ("matches_reference",)
    assert report["panels"]["steady"]["baseline"]["comparison"]["accepted"]
    assert len(calls) == 80


def test_refuse_reused_inputs_families_or_insufficient_authority_before_measurement():
    calls: list[tuple[int, str]] = []
    trial = _trial(calls)
    assert trial.run().config
    for start in (0, 8, 16):
        with pytest.raises(ValueError, match="overlap"):
            trial.prepare_followup(
                [replace(x, group=f"renamed-{i}") for i, x in enumerate(_rows(start))]
            )
        with pytest.raises(ValueError, match="overlap"):
            trial.prepare_followup([replace(x, value=x.value + 100) for x in _rows(start)])
    with pytest.raises(ValueError, match="retain"):
        trial.prepare_followup([Case(i, i) for i in range(64, 72)])
    with pytest.raises(ValueError, match="answer"):
        trial.prepare_followup([Case(i) for i in range(64, 72)])
    with pytest.raises(ValueError, match="disjoint"):
        trial.prepare_followup(
            {
                "first": _rows(24),
                "second": [replace(row, value=row.value + 100) for row in _rows(24)],
            }
        )
    with pytest.raises(BudgetExceeded):
        trial.prepare_followup(_rows(64), budget=Budget(compute_units=15))
    with pytest.raises(BudgetExceeded):
        trial.prepare_followup(_rows(64), budget=Budget(evaluations=1))
    with pytest.raises(ValueError, match="inherits"):
        trial.prepare_followup(_rows(64), impact=replace(PRICES, compute_unit_cost=0))
    with pytest.raises(ValueError, match="inclusive"):
        trial.prepare_followup(_rows(64), host_seconds=2)
    assert len(calls) == 48 and trial.followup_record() is None


def test_prior_hold_cannot_be_overridden_by_a_new_review():
    calls: list[tuple[int, str]] = []
    trial = _trial(calls, callback=lambda x, mode: x + int(x >= 16 and mode == "new"))
    result = trial.run()
    assert result.result.disposition == "impact-hold"
    with pytest.raises(ValueError, match="qualified"):
        trial.prepare_followup(_rows(32))
    assert trial.followup_record() is None and len(calls) == 48


@pytest.mark.parametrize("reason", ["parent", "followup", "host"])
def test_stopping_inside_an_operation_preserves_actual_spend_and_exhausts_the_panel(reason):
    calls: list[tuple[int, str]] = []

    def callback(x, method):
        if x >= 32:
            if reason == "host":
                raise LookupError("private details")
            (trial if reason == "parent" else check).cancel()
        return x

    trial = _trial(calls, callback=callback)
    assert trial.run().config
    check = trial.prepare_followup(_rows(32))
    with pytest.raises(LookupError if reason == "host" else Cancelled):
        check.run()
    record = trial.followup_record()
    assert record["state"] == "aborted" and not record["report"]["accepted"]
    assert "private details" not in repr(record)
    assert record["report"]["resource_usage"]["compute_units"] == 1
    assert record["report"]["resource_usage"]["evaluations"] == 1
    if reason != "parent":
        with pytest.raises(RuntimeError, match="aborted"):
            trial.prepare_followup(_rows(32)).run()
    assert len(calls) == 49


def test_two_previews_cannot_dispatch_the_same_unfinished_window():
    entered, release = Event(), Event()
    calls: list[tuple[int, str]] = []

    def wait(x, mode):
        if x == 32:
            entered.set()
            assert release.wait(5)
        return x

    trial = _trial(calls, callback=wait)
    assert trial.run().config
    first = trial.prepare_followup(_rows(32))
    second = trial.prepare_followup(_rows(32))
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(first.run)
        try:
            assert entered.wait(5)
            assert trial.followup_record()["state"] == "pending"
            with pytest.raises(RuntimeError, match="pending"):
                second.run()
        finally:
            release.set()
        assert pending.result(timeout=5)["accepted"]
    assert len(calls) == 64


def test_reopen_recovers_without_calls_and_reserves_families_for_later_native_search(
    tmp_path: Path,
):
    calls: list[tuple[int, str]] = []

    def restore():
        return _trial(
            calls,
            options=dict(
                version="v1",
                run_id="original",
                profile=RSI.open(tmp_path),
                case_key=b"key-" * 8,
                name="inventory",
            ),
        )

    first = restore()
    source = first.run()
    check = first.prepare_followup(_rows(32))
    report = check.run()
    assert len(calls) == 64
    later = restore()
    assert later.run().result.to_dict() == source.result.to_dict()
    assert later.followup_record() == first.followup_record()
    again = later.prepare_followup(_rows(32))
    assert again.plan == check.plan and again.run() == report
    with pytest.raises(ValueError, match="different follow-up"):
        later.prepare_followup(_rows(48)).run()
    assert len(calls) == 64
    fresh = _trial(
        calls,
        first=32,
        options=dict(
            version="v1",
            run_id="different",
            profile=RSI.open(tmp_path),
            case_key=b"key-" * 8,
            name="inventory",
        ),
    )
    with pytest.raises(ValueError, match="already used"):
        fresh.run()
    assert len(calls) == 64


def test_rechecks_capture_group_on_both_anonymous_and_renamed_families():
    methods = []

    def item(site, order, *, mode: Literal["slow", "fast"] = "slow"):
        methods.append(mode)
        return order

    window = capture(item, group="site")
    for site in range(8):
        assert window(site, site + 1) == site + 1
    trial = window.prepare(
        objective="minimize work",
        measure=lambda value, row: {"work": 100 if methods[-1] == "slow" else 1},
    )
    assert trial.run().config
    supplied = [Case.call((i, i + 100), expected=i + 100) for i in range(6)]
    with pytest.raises(ValueError, match="overlap"):
        trial.prepare_followup(supplied, impact=PRICES)
    with pytest.raises(ValueError, match="captured argument"):
        trial.prepare_followup([replace(row, group="other") for row in supplied], impact=PRICES)
    independent = [Case.call((i, i + 100), expected=i + 100) for i in range(20, 26)]
    check = trial.prepare_followup(independent, impact=PRICES)
    assert check.plan["groups"] == 6 and check.run()["accepted"]


def _direct(x):
    return 10 if x >= 64 else 9


def test_fresh_direct_control_can_refuse_a_strong_setting_after_prior_verification():
    def lookup(x, *, mode: Literal[1, 2, 3] = 1):
        return 9 if mode == 3 else mode

    policy = replace(PRICES, controls={"pair": {"mode": 2}})
    trial = prepare(
        lookup,
        [Case(x) for x in range(8)],
        objective="maximize hits",
        measure=lambda value, case: {"hits": value},
        impact=policy,
        verification=[Case(i) for i in range(8, 16)],
    )
    prior = trial.run()
    assert prior.config == {"mode": 3}
    # Deliberately give every direct method an answer different from
    # what the application promises. It must not support a favorable claim.
    review = trial.prepare_followup([Case(x, 9) for x in range(64, 72)], controls={"hand": _direct})
    assert review.plan["evaluations"] == 4
    result = review.run()
    assert not result["accepted"] and result["resource_usage"]["compute_units"] == 32
    assert set(result["panels"]["all"]) == {"baseline", "pair", "hand"}
    assert result["panels"]["all"]["hand"]["comparison"]["metrics"]["hits"]["mean"] == -1
    assert {r["control"] for r in result["reasons"] if r["reason"] == "invalid-control"} == {
        "baseline",
        "pair",
        "hand",
    }
    assert result["active"] == {"mode": 1}


def test_regressions_are_charged_but_never_add_to_the_sample_size(tmp_path: Path) -> None:
    source = """
from typing import Literal
calls=[]
def lookup(x, *, option: Literal[0,1]=0):
    calls.append(option)
    return x+1
"""
    file = tmp_path / "catalogue.py"
    file.write_text(source)
    (tmp_path / "test_catalogue.py").write_text(
        "from catalogue import lookup\ndef test_zero():\n    assert lookup(0) == 1\n"
    )
    host = ModuleType("catalogue")
    exec(compile(source, str(file), "exec", dont_inherit=True), vars(host))
    trial = prepare(
        host.lookup,
        [Case(i, i + 1) for i in range(8, 16)],
        project=Project.inspect(tmp_path),
        objective="minimize accesses",
        measure=lambda v, c: {"accesses": 100 if host.calls[-1] == 0 else 1},
    )
    assert trial.run().config
    host.calls.clear()
    with pytest.raises(ValueError, match="regression"):
        trial.prepare_followup([Case(i, i + 1) for i in range(4)], impact=PRICES)
    cases = [Case(i, i + 1) for i in range(32, 36)]
    check = trial.prepare_followup(cases, impact=PRICES, controls={"direct": {"option": 1}})
    assert check.plan["regression_cases"] == 1 and check.plan["maximum_calls"] == 15
    result = check.run()
    assert len(host.calls) == 15 and all(result["regressions"].values())
    assert result["panels"]["all"]["baseline"]["comparison"]["metrics"]["accesses"]["n"] == 4
    # The same raw fast option can be used without paying for a decision.
    assert (
        not result["accepted"]
        and result["panels"]["all"]["direct"]["comparison"]["metrics"]["accesses"]["ties"] == 4
    )
    file.write_text(source + "# new revision\n")
    with pytest.raises(ValueError, match="changed"):
        check.run()
    assert (stored := trial.followup_record()) and stored["report"] == result


def test_foreign_operation_uses_the_same_validation_and_charges_one_call_each():
    import hashlib
    import json

    from librsi.tuning import prepare_operation

    received = []

    def transport(raw):
        msg = json.loads(raw)
        received.append(msg)
        return json.dumps(
            dict(
                schema="librsi.operation.result/v1",
                request_sha256=hashlib.sha256(raw).hexdigest(),
                output=msg["input"],
            )
        ).encode()

    trial = prepare_operation(
        "total",
        [Case(i, i) for i in range(8)],
        version="operation-v1",
        invoke=transport,
        initial={"size": 1},
        space={"size": [1, 2]},
        objective="maximize units",
        measure=lambda answer, c: {"units": received[-1]["config"]["size"]},
    )
    assert trial.run().config == {"size": 2}
    received.clear()
    with pytest.raises(TypeError):
        trial.prepare_followup([Case((1,), 1), Case((2,), 2)], impact=PRICES)
    assert received == []
    check = trial.prepare_followup([Case(i, i) for i in range(20, 24)], impact=PRICES)
    result = check.run()
    assert result["accepted"] and result["resource_usage"]["compute_units"] == len(received) == 8
    assert all(set(k) == {"schema", "operation", "version", "config", "input"} for k in received)
    assert result["active"] == {"size": 1}


def _bucket(order, size=1):
    return order


def test_reject_a_direct_control_that_aliases_distinct_requests_before_dispatch():
    calls = []

    def price(order, size=2, *, fast: Literal[0, 1] = 0):
        calls.append(fast)
        return order

    trial = prepare(
        price,
        _rows(0),
        objective="maximize points",
        measure=lambda value, case: {"points": calls[-1] * 100},
    )
    assert trial.run().config
    calls.clear()
    cases = [
        Case.call(args, expected=i, group=f"fresh-{i}")
        for i in range(20, 24)
        for args in ((i,), (i, 1))
    ]
    with pytest.raises(ValueError, match="repeated input under an alternative"):
        trial.prepare_followup(cases, impact=PRICES, controls={"same": _bucket})
    assert not calls and trial.followup_record() is None


def test_routed_comparison_charges_fallback_and_loses_to_direct_on_long_orders():
    from librsi.tuning import Route

    calls = []

    def lookup(store, items, *, method: Literal["scan", "index"] = "scan"):
        calls.append((store, len(items), method))
        return store

    def work(answer, case):
        _, n, selected = calls[-1]
        return {"work": 100 if selected == "scan" else (200 if n < 5 else 10)}

    def orders(first, sizes):
        return [
            Case.call((store, [1] * n), group=f"site-{store}", expected=store)
            for store in range(first, first + 4)
            for n in sizes
        ]

    trial = prepare(
        lookup,
        orders(0, (1, 8)),
        qualification=orders(4, (1, 8)),
        verification=orders(8, (1, 8)),
        impact=PRICES,
        route=Route("items"),
        objective="minimize work",
        measure=work,
    )
    proposal = trial.run()
    assert proposal.config == {"route": {"minimum": 8, "setting": {"method": "index"}}}
    calls.clear()
    check = trial.prepare_followup(
        {"normal": orders(12, (1, 8)), "large": orders(16, (8, 15))},
        mode="batch",
        controls={"index": {"method": "index"}},
        retain_measurements=True,
    )
    measured = check.run()
    assert not measured["accepted"]
    assert len(calls) == 48 == measured["resource_usage"]["compute_units"]
    assert measured["settings"] == {digest({"method": "index"}): 8, digest({"method": "scan"}): 8}
    assert measured["lookups"] == 8
    for panel in ("normal", "large"):
        assert measured["panels"][panel]["baseline"]["comparison"]["metrics"]["work"]["lower"] == 45
    normal, large = (measured["panels"][k]["index"] for k in ("normal", "large"))
    assert normal["comparison"]["metrics"]["work"]["lower"] == 50
    assert large["comparison"]["metrics"]["work"]["upper"] == -45
    assert {r["panel"] for r in measured["reasons"]} == {"large"}
    assert trial.choice_for(33, [1] * 8) == {"method": "index"}
    assert check.choices_for(orders(40, (8, 15))) == ({"method": "scan"},) * 8


def test_completed_review_remains_bound_to_prices_references_and_direct_implementation(
    tmp_path: Path,
):
    calls: list[tuple[int, str]] = []

    def restore():
        trial = _trial(
            calls,
            priced=False,
            options=dict(
                version="stable",
                run_id="tested",
                profile=RSI.open(tmp_path),
                case_key=b"this-key" * 4,
                name="local",
            ),
        )
        assert trial.run().config
        return trial

    def direct(x, shift=0):
        return x + shift

    trial = restore()
    control = {"plain": direct}
    review = trial.prepare_followup(_rows(32), impact=PRICES, controls=control)
    prior = review.run()
    calls.clear()
    reopened = restore()
    rows = _rows(32)
    for cases, price in (
        (rows, replace(PRICES, uses=115)),
        ([replace(row, expected=0) for row in rows], PRICES),
    ):
        with pytest.raises(ValueError, match="different follow-up"):
            reopened.prepare_followup(cases, impact=price, controls=control).run()
    direct.__defaults__ = (1,)
    with pytest.raises(ValueError, match="changed after planning"):
        review.run()
    with pytest.raises(ValueError, match="different follow-up"):
        reopened.prepare_followup(rows, impact=PRICES, controls=control).run()
    assert reopened.followup_record()["report"] == prior and not calls


@pytest.mark.parametrize("incumbent, alternative", [(True, 1), (1, 1.0), (0.0, -0.0)])
@pytest.mark.parametrize("mode", ["each", "batch"])
def test_fallback_and_active_setting_keep_distinct_types_on_the_measured_path(
    incumbent, alternative, mode
):
    from librsi.tuning import Route, verify_followup

    seen = []

    def delivery(order, count, *, compress=incumbent):
        seen.append((count, digest({"compress": compress})))
        return order * count

    original = digest({"compress": incumbent})
    alternate = digest({"compress": alternative})
    assert incumbent == alternative and original != alternate

    def visits(answer, case):
        count, kind = seen[-1]
        return {"visits": 100 if kind == original else (5 if count >= 4 else 180)}

    def orders(start, sizes):
        return [
            Case.call((x, n), group=f"store-{x}", expected=x * n)
            for x in range(start, start + 4)
            for n in sizes
        ]

    t = prepare(
        delivery,
        orders(0, [1, 10]),
        qualification=orders(10, [1, 10]),
        route=Route("count", kind="integer"),
        objective="minimize visits",
        measure=visits,
        space={"compress": [incumbent, alternative]},
    )
    r = t.run()
    assert r.config and digest(t.choice_for(30, 10)) == alternate
    assert digest(t.choice_for(30, 4)) == original
    check = t.prepare_followup(
        {"small": orders(30, [4]), "mixed": orders(40, [4, 10])},
        impact=PRICES,
        mode=mode,
        retain_measurements=True,
    )
    seen.clear()
    report = check.run()
    assert not report["accepted"]
    assert report["panels"]["small"]["baseline"]["comparison"]["metrics"]["visits"]["ties"] == 4
    assert report["panels"]["mixed"]["baseline"]["comparison"]["metrics"]["visits"]["mean"] == 47.5
    assert (
        seen.count((4, original)) == 16
        and seen.count((10, original)) == seen.count((10, alternate)) == 4
    )
    assert report["settings"] == {original: 8, alternate: 4}
    verify_followup(r.result, check.plan, report, expected_root=report["root"])


@pytest.mark.parametrize("unused", [False, True])
def test_only_validate_substitutes_on_new_calls_they_would_receive(unused):
    usage = []

    def ordinary(key, quantity):
        usage.append("ordinary")
        return key * quantity

    def positional(key, quantity, /):
        usage.append("positional")
        return key * quantity

    def both(key, quantity):
        usage.append("both")
        return key * quantity

    def orders(base):
        return [Case.call((j, 12), expected=j * 12) for j in range(base, base + 8)]

    alternatives = {"positional": positional}
    if unused:
        alternatives["both"] = both
    t = prepare(
        ordinary,
        orders(0),
        alternatives=alternatives,
        objective="minimize work",
        measure=lambda value, case: {
            "work": {"ordinary": 200, "positional": 50, "both": 5}[usage[-1]]
        },
    )
    source = t.run()
    assert source.config == {"method": "both" if unused else "positional"}
    later = [Case.call((), {"key": k, "quantity": 12}, expected=k * 12) for k in range(41, 49)]
    assert t.choice_for(key=45, quantity=12) == {"method": "both" if unused else "current"}
    usage.clear()
    with pytest.raises(TypeError, match="positional"):
        t.prepare_followup(
            later, impact=PRICES, controls={"incompatible": {"method": "positional"}}
        )
    assert not usage and not t.followup_record()
    check = t.prepare_followup(later, impact=PRICES)
    report = check.run()
    assert report["accepted"] is unused
    assert report["settings"] == {digest({"method": "both" if unused else "current"}): 8}
    assert usage.count("ordinary") == (8 if unused else 16) and "positional" not in usage


def _walk(x):
    return x


def _jump(x):
    return x


@pytest.mark.parametrize("strategy", ["baseline", "setting-first", "function-first"])
def test_one_direct_path_cannot_be_billed_twice_as_callback_and_as_setting(strategy):
    def score(value, case):
        return {"work": value}

    def step(x):
        return 1

    trial = prepare(
        _walk,
        [Case(i) for i in range(50, 58)],
        alternatives={"jump": step},
        objective="minimize work",
        measure=score,
    )
    assert trial.run().config
    fresh = _rows(60)
    controls: dict[str, Any] = (
        {"plain": _walk} if strategy == "baseline" else {"plain": step, "fixed": {"method": "jump"}}
    )
    if strategy == "setting-first":
        controls = dict(reversed(tuple(controls.items())))
    with pytest.raises(ValueError, match="distinct"):
        trial.prepare_followup(fresh, impact=PRICES, controls=controls)
    assert not trial.followup_record()
    # A single fixed comparator matching the recommended setting is still valid.
    assert (
        trial.prepare_followup(fresh, impact=PRICES, controls={"plain": step}).plan["evaluations"]
        == 3
    )


def test_cannot_register_the_incumbent_twice_in_the_original_pricing():
    with pytest.raises(ValueError, match="baseline"):
        prepare(
            _walk,
            _rows(0),
            alternatives={"jump": _jump},
            measure=lambda v, c: {"score": v},
            objective="maximize score",
            verification=_rows(10),
            impact=replace(PRICES, controls={"same": {"method": "current"}}),
        )


@pytest.mark.parametrize("mode", ["batch", "each"])
def test_an_advice_handle_checks_direct_defaults_too(mode):
    calls: list[tuple[int, str]] = []
    t = _trial(calls)
    assert t.run().config

    def direct(x, shift=0):
        return x + shift

    check = t.prepare_followup(_rows(32), controls={"direct": direct}, mode=mode)
    check.run()
    before = len(calls)
    direct.__defaults__ = (1,)
    with pytest.raises(ValueError, match="control changed"):
        if mode == "each":
            check.choice_for(45)
        else:
            check.choices_for(_rows(45))
    assert len(calls) == before


def test_direct_function_with_implicit_defaults_duplicates_a_raw_control_only_at_those_defaults():
    def fetch(x, *, step: Literal[1, 3] = 1):
        return step

    def trial(initial):
        job = prepare(
            fetch,
            [Case(i) for i in range(8)],
            initial={"step": initial},
            objective="maximize output" if initial == 1 else "minimize output",
            measure=lambda value, case: {"output": value},
        )
        assert job.run().config
        return job

    basic = trial(1)
    with pytest.raises(ValueError, match="distinct"):
        basic.prepare_followup(_rows(32), impact=PRICES, controls={"plain": fetch})
    alternative = trial(3)
    separate = alternative.prepare_followup(_rows(32), impact=PRICES, controls={"plain": fetch})
    assert separate.plan["evaluations"] == 3
    with pytest.raises(ValueError, match="distinct"):
        alternative.prepare_followup(
            _rows(32), impact=PRICES, controls={"plain": fetch, "default": {"step": 1}}
        )
