"""A project check cannot become an independent request under the same grouping key."""

from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from librsi.autonomous import ImpactPolicy
from librsi.tuning import (
    Activity,
    Case,
    Pilot,
    Project,
    TrialEstimate,
    capture,
    prepare,
    prepare_pilot,
)

PROGRAM = """
from typing import Literal
calls = []
def price(order, rows, *, method: Literal["sort", "scan"]="sort"):
    calls.append((order, method))
    return max(rows) if method == "scan" else sorted(rows)[-1]
def checkout():
    for order in range(1,7):
        price(order,[order,0])
"""

TESTS = """
from cart import price
def test_edge():
    assert price(order=-1,rows=[7,1],method="sort") == 7
    assert price(-1,[7,1],method="scan") == 7
    assert price(-1,[4,5]) == 5
"""
POLICY = ImpactPolicy(uses=500, value_per_unit=1, compute_unit_cost=1)


def shop(path: Path) -> tuple[ModuleType, Project]:
    program = path / "cart.py"
    program.write_text(PROGRAM)
    (path / "test_cart.py").write_text(TESTS)
    app = ModuleType("cart")
    exec(compile(PROGRAM, str(program), "exec", dont_inherit=True), vars(app))
    return app, Project.inspect(path)


def terms(app: ModuleType) -> dict[str, Any]:
    def work(answer: int, case: Case) -> dict[str, int]:
        return {"visits": 1 if app.calls[-1][1] == "scan" else 8}

    return dict(measure=work, objective="minimize visits")


def requests(*labels: int) -> list[Case]:
    return [Case.call((label,), {"rows": [label, 8]}, expected=max(8, label)) for label in labels]


@pytest.mark.parametrize("phase", ["development", "qualification", "verification"])
def test_capture_keeps_project_families_out_of_each_split(tmp_path: Path, phase: str) -> None:
    app, project = shop(tmp_path)
    sample = capture(app.price, group="order", project=project)

    def checkout() -> None:
        if phase == "development":
            app.price(-1, [5, 4])
        app.checkout()
        if phase == "qualification":
            app.price(-1, [9, 4])

    assert sample.collect(checkout)["retained"] == (6 if phase == "verification" else 7)
    app.calls.clear()
    fresh = requests(20, 21, 22, -1 if phase == "verification" else 23)
    with pytest.raises(ValueError, match="project regression group"):
        sample.prepare(**terms(app), impact=POLICY, verification={"regional": fresh})
    assert app.calls == []


def test_pilot_and_later_panels_cannot_reuse_related_project_checks(tmp_path: Path) -> None:
    app, project = shop(tmp_path)
    window = capture(app.price, project=project, group="order")
    window.collect(app.checkout)
    app.calls.clear()
    trial = window.prepare(**terms(app))
    assert trial.plan["regression_cases"] == 2
    activity = Activity()
    activity.record_total("cart:price", calls=10000, work=80000, elapsed_ns=1000)
    probe = Pilot(
        TrialEstimate(trial, next_cost=100, remaining_gain_per_use=8),
        cost=50,
        cases=requests(-1, 200, 201),
        setting={"method": "scan"},
    )
    with pytest.raises(ValueError, match="project regression group"):
        prepare_pilot(
            activity,
            [probe],
            unit="visits",
            available=999,
            maximum_calls=48,
            application=project.application,
        )
    assert not app.calls
    assert trial.run().config == {"method": "scan"}
    app.calls.clear()
    with pytest.raises(ValueError, match="project regression group"):
        trial.prepare_followup(requests(301, -1, 303), impact=POLICY)
    assert not app.calls
    follow = trial.prepare_followup(requests(301, 302, 303), impact=POLICY)
    report = follow.run()
    assert len(app.calls) == follow.plan["maximum_calls"] == 10
    assert report["accepted"]


def test_explicit_grouping_applies_to_keywords_defaults_and_caller_labels(tmp_path: Path) -> None:
    app, project = shop(tmp_path)
    fixed = dict(project=project, group="order", **terms(app))
    with pytest.raises(ValueError, match="project regression group"):
        prepare(app.price, requests(5, 6, 7, 8, 9, -1), **fixed)
    with pytest.raises(ValueError, match="group differs"):
        prepare(
            app.price,
            [*requests(1, 2, 3, 4), Case.call((-1, [100]), group="101", expected=100)],
            **fixed,
        )
    with pytest.raises(ValueError, match="group by"):
        prepare(app.price, requests(1, 2, 3, 4), project=project, group="method")
    trial = prepare(app.price, requests(1, 2, 3, 4, 5, 6), **fixed)
    assert trial.plan["group_argument"] == "order"
    assert trial.plan["groups"] == 6 and not app.calls
    assert trial.run().config == {"method": "scan"}
    app.calls.clear()
    with pytest.raises(ValueError, match="project regression group"):
        trial.prepare_followup(requests(7, -1), impact=POLICY)
    assert not app.calls


def test_default_argument_and_textual_alias_share_a_project_family(tmp_path: Path) -> None:
    module = PROGRAM.replace("price(order, rows, *,", "price(rows, *, order=-1,")
    path = tmp_path / "cart.py"
    path.write_text(module)
    (tmp_path / "test_cart.py").write_text(
        "from cart import price\ndef test_baseline():\n    assert price([4, 8]) == 8\n"
    )
    app = ModuleType("cart")
    exec(compile(module, str(path), "exec", dont_inherit=True), vars(app))
    project = Project.inspect(tmp_path)
    cases = [Case.call(([i],), {"order": i}, expected=i) for i in range(10)]
    cases.append(Case.call(([9, 99],), {"order": "-1"}, expected=99))
    with pytest.raises(ValueError, match="project regression group"):
        prepare(app.price, cases, project=project, group="order", **terms(app))
    assert not app.calls


def test_matching_labels_dont_make_two_grouping_rules_interchangeable(tmp_path: Path) -> None:
    from typing import Literal

    from librsi.autonomous import RSI

    calls = []

    def total(a: int, b: int, *, mode: Literal[0, 1] = 0) -> int:
        calls.append(mode)
        return a + b

    def measure(answer: int, case: Case) -> dict[str, int]:
        return {"steps": 2 - calls[-1]}

    def prepare_for(group: str):
        return prepare(
            total,
            [Case.call((i, i), expected=2 * i) for i in range(6)],
            profile=RSI.open(tmp_path),
            case_key=b"x" * 32,
            version="v1",
            run_id="same",
            group=group,
            objective="minimize steps",
            measure=measure,
        )

    initial = prepare_for("a")
    assert initial.run().config == {"mode": 1}
    calls.clear()
    changed = prepare_for("b")
    assert initial.plan["workload_root"] == changed.plan["workload_root"]
    with pytest.raises(ValueError, match="scorer|criteria|different|objective"):
        changed.run()
    assert not calls
