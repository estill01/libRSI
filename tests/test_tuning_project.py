"""Use already trusted application code. Literal tests are vetoes, not efficacy data."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from librsi.autonomous import Budget
from librsi.resources import BudgetExceeded, Cancelled
from librsi.tuning import Activity, Case, Project, prepare, select


def _load(tmp_path: Path):
    source = tmp_path / "queueing.py"
    source.write_text(
        "from typing import Literal\n"
        "calls = []\n"
        "def fetch(rows, *, step: Literal[1, 2, 4] = 1):\n"
        "    calls.append((rows, step))\n"
        "    if rows == 87651 and step == 4: return 0\n"
        "    return (rows + step - 1) // step\n"
    )
    (tmp_path / "test_queueing.py").write_text(
        "from queueing import fetch\n"
        "def test_empty():\n"
        "    assert fetch(0) == 0\n"
        "def test_batch():\n"
        "    assert fetch(87651) == 87651\n"
    )
    spec = importlib.util.spec_from_file_location("queueing", source)
    assert spec and spec.loader
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    return host, source


def _score(n, case):
    return {"work": n}


def _cases():
    return [Case(i) for i in range(11, 19)]


def test_a_faster_incompatible_method_is_not_efficacy_evidence(tmp_path):
    host, source = _load(tmp_path)
    project = Project.inspect(tmp_path)
    assert len(project.application.cases) == 2
    study = prepare(
        host.fetch, _cases(), project=project, measure=_score, objective="minimize work"
    )
    assert not host.calls and study.plan["regression_cases"] == 2
    assert "87651" not in str(study.plan)
    assert study.plan["component"] == "queueing:fetch"
    result = study.run()
    # Both changes break the absolute contract on 87651. Neither qualifies.
    assert not result.config and study.choice() == {"step": 1}
    assert len(host.calls) == 3 * (6 + 2) == result.result.resource_usage["compute_units"]
    assert not any(n in (17, 18) for n, _ in host.calls)
    source.write_text(source.read_text() + "# changed\n")
    with pytest.raises(ValueError, match="changed"):
        study.choice()
    with pytest.raises(ValueError, match="changed"):
        study.run()


def test_contract_costs_and_fresh_score_counts_survive_local_selection(tmp_path):
    host, _ = _load(tmp_path)

    # The faster alternative preserves the complete registered contract.
    def good(x):
        return x if x in (0, 87651) else x - 1

    project = Project.inspect(tmp_path)
    study = prepare(
        host.fetch,
        _cases(),
        project=project,
        alternatives={"efficient": good},
        objective="minimize work",
        measure=_score,
    )
    assert study.plan["maximum_calls"] == 24
    activity = Activity()
    assert select(activity, [study], application=project.application) is None
    activity.record_total("queueing:fetch", calls=20, elapsed_ns=180)
    activity.record_total("unregistered", calls=20, elapsed_ns=1000)
    assert select(activity, [study], application=project.application, maximum_calls=23) is None
    plan = select(activity, [study], application=project.application, maximum_calls=24)
    assert plan and plan.lead.component == "queueing:fetch"
    assert plan.lead.share == pytest.approx(180 / 1180)
    assert plan.lead.application_root == project.application.root
    assert not host.calls
    report = plan.run()
    assert report.config == {"method": "efficient"} and study.choice() == report.config
    assert report.result.resource_usage["compute_units"] == 24
    assert report.result.improvements["qualification"]["metrics"]["work"]["n"] == 2
    assert select(activity, [study], application=project.application) is None


def test_registration_rejects_source_drift_before_running_a_single_callback(tmp_path):
    host, source = _load(tmp_path)
    project = Project.inspect(tmp_path)
    trial = prepare(
        host.fetch, _cases(), project=project, objective="minimize work", measure=_score
    )
    source.write_text(source.read_text().replace("// step", "// 1"))
    with pytest.raises(ValueError, match="changed"):
        trial.run()
    with pytest.raises(ValueError, match="loaded function differs"):
        prepare(
            host.fetch,
            _cases(),
            project=Project.inspect(tmp_path),
            objective="minimize work",
            measure=_score,
        )
    with pytest.raises(ValueError, match="same inspected"):
        select(Activity(), [trial], application=Project.inspect(tmp_path).application)
    assert not host.calls


def test_contracts_cannot_become_holdouts_or_bypass_the_call_cap(tmp_path):
    host, _ = _load(tmp_path)
    project = Project.inspect(tmp_path)
    with pytest.raises(ValueError, match="regression"):
        prepare(
            host.fetch,
            [*_cases(), Case.call((), {"rows": 87651})],
            project=project,
            objective="minimize work",
            measure=_score,
        )
    study = prepare(
        host.fetch,
        _cases(),
        project=project,
        objective="minimize work",
        measure=_score,
        budget=Budget(evaluations=5, compute_units=23),
    )
    assert not study.plan["ready"]
    with pytest.raises(BudgetExceeded):
        study.run()
    assert not host.calls


def test_explicit_priorities_change_the_choice_without_autorunning_or_ignoring_drops():
    def compute(x, *, level=1):
        pytest.fail("planning ran the application")

    def register(name):
        return prepare(
            compute,
            _cases(),
            name=name,
            space={"level": [1, 2]},
            objective="minimize work",
            measure=_score,
        )

    a, b = register("compute"), register("read")
    activity = Activity(limit=2)
    activity.record_total("read", calls=10, elapsed_ns=1000, work=10)
    activity.record_total("compute", calls=10, elapsed_ns=4, work=410)
    chosen = select(activity, [a, b])
    specific = select(activity, [a, b], focus="work")
    assert chosen and chosen.trial is b and chosen.alternatives[0].component == "compute"
    assert specific and specific.trial is a
    with pytest.raises(ValueError, match="one trial"):
        select(activity, [a, a])
    b.cancel()
    with pytest.raises(Cancelled):
        chosen.run()
    assert select(activity, [b]) is None
    assert not activity.record("missing", elapsed_ns=100000)
    assert select(activity, [a]) is None


def test_new_inspection_rejects_old_defaults_even_with_identical_code(tmp_path):
    old, source = _load(tmp_path)
    source.write_text(source.read_text().replace("] = 1", "] = 4"))
    with pytest.raises(ValueError, match="loaded function differs"):
        Project.inspect(tmp_path).bind(old.fetch)
    assert not old.calls


def test_three_file_project_guide_recommends_only_after_all_paid_checks(tmp_path):
    import os
    import re
    import subprocess
    import sys

    guide = Path(__file__).parents[1] / "docs/tuning-project.md"
    blocks = re.findall(r"```python\n(.*?)```", guide.read_text(), re.S)
    files = ("rollup.py", "test_rollup.py", "evaluate_rollup.py")
    for name, code in zip(files, blocks, strict=True):
        (tmp_path / name).write_text(code)
    # Use the same import root without relying on the caller's directory.
    import librsi.tuning as tuning

    output = subprocess.run(
        [sys.executable, "-B", files[2]],
        cwd=tmp_path,
        timeout=30,
        env={**os.environ, "PYTHONPATH": str(Path(tuning.__file__).parents[2])},
        check=True,
        capture_output=True,
        text=True,
    )
    assert output.stdout.splitlines() == ["rollup:rollup time", "qualified {'page': 32}", "31.0"]
