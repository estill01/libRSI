"""Compare decisions against exact shares, including when displayed shares tie."""

from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from types import ModuleType
from typing import Literal

import pytest

from librsi.tuning import (
    Activity,
    Case,
    FunctionProfile,
    ProfileReport,
    Project,
    Trial,
    prepare,
    scout,
    select,
)

HIGH = 2**53


def _trial(name: str) -> Trial:
    def work(order: int, *, batch: Literal[1, 2] = 1) -> int:
        return order + 2 - batch

    return prepare(
        work,
        [Case(i) for i in range(4)],
        name=name,
        objective="minimize work",
        measure=lambda amount, case: {"work": amount},
    )


@pytest.mark.parametrize("signal", ("time", "work", "errors"))
def test_automatic_and_direct_selection_distinguish_equal_display_shares(signal: str) -> None:
    meter = Activity()
    trials = [_trial("first"), _trial("second")]
    # The smaller total would win both call count and name tie-breakers.
    counts = {"first": HIGH, "second": HIGH + 1}
    for label, amount in counts.items():
        assert meter.record_total(
            label,
            calls=HIGH + 2 if label == "first" else HIGH + 1,
            elapsed_ns=amount if signal == "time" else HIGH,
            work=amount if signal == "work" else 0,
            failures=amount if signal == "errors" else 0,
        )
    shares = {name: Fraction(amount, sum(counts.values())) for name, amount in counts.items()}
    assert shares["second"] > Fraction(1, 2) > shares["first"]
    assert float(shares["second"]) == float(shares["first"]) == 0.5
    automatic = select(meter, trials)
    for plan in (automatic, select(meter, trials, focus=signal)):
        assert plan and plan.trial is trials[1]
        assert (plan.lead.component, plan.lead.focus) == ("second", signal)
        assert plan.lead.share == plan.alternatives[0].share == 0.5
    # The selected investigation spends only the winner's budget.
    assert automatic and automatic.run().config == {"batch": 2}
    assert trials[0].available and not trials[1].available
    remaining = select(meter, trials, focus=signal)
    assert remaining and remaining.lead.component == "first" and remaining.lead.share == 0.5


def test_zero_totals_error_thresholds_and_true_ties() -> None:
    meter = Activity()
    trial = _trial("read")
    assert not meter.rank()
    assert meter.record_total("read", calls=3, elapsed_ns=0)
    assert select(meter, [trial]) is None
    assert meter.record("read", elapsed_ns=0, failed=True)
    assert not meter.rank() and not meter.rank(focus="work")
    assert meter.rank(focus="errors")[0].share == 1
    assert meter.record("read", elapsed_ns=0, failed=True)
    plan = select(meter, [trial])
    assert plan and plan.lead.focus == "errors" and plan.lead.share == 1

    meter.snapshot(reset=True)
    for component, calls in (("alpha", 3), ("gamma", 4), ("beta", 4)):
        assert meter.record_total(component, calls=calls, elapsed_ns=HIGH, work=7, failures=2)
    ranking = meter.rank()
    assert [row.component for row in ranking] == ["beta", "gamma", "alpha"]
    assert all(row.focus == "time" and row.share == 1 / 3 for row in ranking)
    assert meter.rank(components=["alpha"])[0].share == 1 / 3


def test_profile_selection_and_scout_check_the_unrounded_coverage(tmp_path: Path) -> None:
    path = tmp_path / "billing.py"
    source = """from typing import Literal
def quote(n, *, batch: Literal[1, 2] = 1):
    return n + 2 - batch
"""
    path.write_text(source, encoding="utf-8")
    host = ModuleType("billing")
    exec(compile(source, str(path), "exec", dont_inherit=True), vars(host))
    project = Project.inspect(tmp_path)
    trial = prepare(
        host.quote,
        [Case(i) for i in range(4)],
        project=project,
        objective="minimize work",
        measure=lambda amount, case: {"work": amount},
    )
    app = project.application
    row = FunctionProfile("billing:quote", 4, 0, 1, HIGH, HIGH)
    below = ProfileReport(app.root, (row,), 1, HIGH + 1, 2 * HIGH + 1, ())
    exact = replace(below, unmapped_self_ns=HIGH)
    assert below.time_coverage == exact.time_coverage == 0.5
    assert Fraction(HIGH, 2 * HIGH + 1) < Fraction(1, 2)
    assert select(below, [trial], application=app) is None
    assert select(below, [trial], application=app, focus="errors") is None
    assert select(exact, [trial], application=app)
    denied = scout(project, below, allow=[host.quote])
    assert not denied.lead and denied.skipped == {"billing:quote": "insufficient-coverage"}
    assert scout(project, exact, allow=[host.quote]).lead
    # A decimal threshold of 0.4 must still admit an exact two-fifths share.
    fraction = replace(below, unmapped_self_ns=HIGH * 3 // 2, wall_ns=HIGH * 5 // 2)
    assert select(fraction, [trial], application=app, minimum_time_coverage=0.4)
    complete = replace(
        below, functions=(replace(row, self_ns=HIGH * 2, total_ns=HIGH * 2),), unmapped_self_ns=1
    )
    assert complete.time_coverage == 1
    assert select(complete, [trial], application=app, minimum_time_coverage=1) is None
