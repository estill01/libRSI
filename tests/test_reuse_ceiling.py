"""A preflight bound can stop a study, never establish that it will pay."""

import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from librsi.reuse import ReuseBounds, ReuseOutcome, assess_reuse, screen_reuse

SCOPE = "queues/v2/points"
ROSTER = {key: (key + "-a", key + "-b") for key in ("red", "blue", "green")}


def option(cost, gain, source="planning-receipt/v1"):
    return ReuseBounds(source=source, setup_cost=cost, net_per_job=gain)


def test_checkpoint_receipts_reproduce_all_thresholds_and_net_bounds_without_a_workload():
    path = Path(__file__).resolve().parents[1] / "docs/implementation/audit/evidence"
    report = json.loads((path / "checkpoint-report.json").read_bytes())
    setup = report["setup"]
    for law, endpoints in report["summary"].items():
        for endpoint, rows in endpoints.items():
            # Express each direct option relative to the stronger free fixed rule.
            gain = min(Fraction(rows[k]["saving"]) for k in ("fixed8", "fixed32"))
            direct = {
                k: option(setup["controls"][k]["setup"], gain - Fraction(row["saving"]), k)
                for k, row in rows.items()
            }
            terms = dict(
                scope=f"{law}/{endpoint}/bytes",
                recursive=option((setup["selector_floor"], None), (None, gain), report["sha256"]),
                alternatives=direct,
            )
            for key, row in rows.items():
                first = row["first_possible"]
                assert key not in screen_reuse(jobs=first, **terms).blockers
                if first > 1:
                    assert key in screen_reuse(jobs=first - 1, **terms).blockers
            for jobs in (1, 2048):
                screen = screen_reuse(jobs=jobs, **terms)
                assert screen.first_possible == max(row["first_possible"] for row in rows.values())
                assert screen.last_possible is None
                assert screen.ruled_out == any(jobs in row["ruled_out"] for row in rows.values())
                for key, row in rows.items():
                    assert jobs * screen.upper_per_job[key] == Fraction(row["upper"][str(jobs)])
                    assert (key in screen.blockers) == (jobs in row["ruled_out"])


def test_money_ties_large_integers_and_no_change_are_strict():
    for jobs, minimum in ((3, 0), (6, Decimal("0.05"))):
        screen = screen_reuse(
            scope=SCOPE,
            jobs=jobs,
            minimum_net=minimum,
            recursive=option(Decimal("0.3"), Decimal("0.4")),
            alternatives={"direct": option(0, 0.3)},
        )
        assert screen.upper_per_job["direct"] == minimum
        assert screen.blockers == ("direct",)
        assert screen.first_possible == jobs + 1
    huge = 10**18
    exact = screen_reuse(
        scope=SCOPE,
        jobs=huge,
        recursive=option(huge, huge + 1),
        alternatives={"direct": option(0, huge)},
    )
    assert exact.upper_per_job["direct"] == 0 and exact.first_possible == huge + 1
    zero = screen_reuse(
        scope=SCOPE, jobs=1, recursive=option(0, 0), alternatives={"direct": option(1, 0)}
    )
    assert zero.blockers == ("unchanged",) and zero.first_possible is None


def test_all_alternatives_share_a_single_strict_integer_window():
    direct = {"cheap": option(0, 1), "better": option(8, 3), "equal": option(3, 2)}
    for jobs in (1, 2, 3, 5, 6, 100):
        result = screen_reuse(scope=SCOPE, jobs=jobs, recursive=option(2, 2), alternatives=direct)
        assert (result.first_possible, result.last_possible) == (3, 5)
        assert result.ruled_out == (jobs < 3 or jobs > 5)
    direct["other"] = option(0, 1.8)
    impossible = screen_reuse(scope=SCOPE, jobs=7, recursive=option(2, 2), alternatives=direct)
    assert impossible.ruled_out and impossible.first_possible is impossible.last_possible is None


def test_interval_arithmetic_favors_recursion_and_freezes_all_receipts():
    direct = {"direct": option((0, 2), (2, None))}
    terms = dict(scope=SCOPE, jobs=3, recursive=option((5, None), (-1, 3)), alternatives=direct)
    bound = screen_reuse(**terms)
    assert bound.upper_per_job["direct"] == 0 and bound.first_possible == 4
    direct["direct"] = option((0, 3), (2, None))
    assert not screen_reuse(**terms).ruled_out
    assert bound.ruled_out and bound.alternatives["direct"].setup_cost == (0, 2)
    direct["direct"] = option((0, 2), (2, None), "amended")
    amended = screen_reuse(**terms)
    assert amended.upper_per_job == bound.upper_per_job
    assert amended.evidence_root != bound.evidence_root


def test_incomplete_or_invalid_bounds_do_not_call_any_host():
    terms = dict(scope=SCOPE, jobs=2, recursive=option(1, 2), alternatives={"direct": option(0, 1)})
    for amount in (
        lambda: pytest.fail("unexpected call"),
        True,
        (2, 1),
        float("inf"),
        Decimal("NaN"),
    ):
        with pytest.raises(ValueError):
            option(1, amount)
    changes: tuple[dict, ...] = (
        dict(jobs=True),
        dict(jobs=0),
        dict(minimum_net=-1),
        dict(alternatives={}),
        dict(alternatives={"unchanged": option(0, 0)}),
        dict(alternatives={"direct": option((1, None), 1)}),
        dict(alternatives={"direct": option(0, (None, 1))}),
        dict(recursive=option(0, (1, None))),
    )
    for change in changes:
        with pytest.raises(ValueError):
            screen_reuse(**{**terms, **change})
    with pytest.raises(ValueError):
        option(-1, 0)


def _pilot():
    return [
        ReuseOutcome(
            SCOPE, stream, arm, dict.fromkeys(jobs, gain), units, setup=setup, other_cost=cost
        )
        for stream, jobs in ROSTER.items()
        for arm, gain, units, setup, cost in (
            ("recursive", 10, 8, 4, 2),
            ("original", 6, 4, 0, 0),
            ("reinvest", 8, 8, 0, 0),
        )
    ]


def _screen(**changes):
    terms = dict(
        scope=SCOPE,
        jobs=2,
        recursive=option(2, 9),
        alternatives={"original": option(0, 5.5), "reinvest": option(0, 7)},
    )
    return screen_reuse(**{**terms, **changes})


def _decide(rows, bound):
    return assess_reuse(rows, scope=SCOPE, assignments=ROSTER, price=0.25, ceiling=bound)


def test_ceiling_vetoes_conflicts_but_never_upgrades_pilot_support():
    rows = _pilot()
    unbound = _decide(rows, None)
    matched = _decide(rows, _screen())
    assert matched.supports(SCOPE, jobs=2)
    assert matched.effects == unbound.effects and matched.evidence_root != unbound.evidence_root
    # The same net would require four setup units but the full invoice
    # contains only one unit of known setup and two units of unsplit fees.
    conflict = _decide(rows, _screen(recursive=option(4, 10)))
    assert conflict.reasons == ("outside-bounds/recursive",)
    veto = _decide(rows, _screen(recursive=option(4, 9)))
    assert "ceiling/reinvest" in veto.reasons and not veto.supports(SCOPE, jobs=2)
    for change in (
        dict(violations=("red-a",)),
        dict(stress_cost=30),
        dict(changes={"red-a": 5, "red-b": 5}),
    ):
        altered = [replace(rows[0], **change), *rows[1:]]
        original = _decide(altered, None)
        checked = _decide(altered, _screen())
        assert original.reasons and set(original.reasons) <= set(checked.reasons)
        assert not checked.supports(SCOPE, jobs=2)


def test_pilot_binding_rejects_unrelated_or_changed_preflight():
    for bound in (
        _screen(scope="wrong"),
        _screen(jobs=3),
        _screen(minimum_net=0.1),
        _screen(alternatives={"original": option(0, 5.5)}),
        replace(_screen(), first_possible=999),
    ):
        with pytest.raises(ValueError, match="ceiling"):
            _decide(_pilot(), bound)
