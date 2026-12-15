"""Installed checks preserve the exact artifacts, selection, phases and input hashes."""

import json
from pathlib import Path

import pytest

from docs.implementation.audit import candidate, wheel_checks

PIN = "a01aa9315e32897d32b069219dd26892be671fbb74f271b1e02715cd8f8802dd"
PATH = wheel_checks.HERE / "evidence/installed-deea5f9.json"
SELECTION = wheel_checks.HERE / "routing-selection.json"


def test_isolated_distribution_is_bound_to_the_selected_cases(tmp_path: Path) -> None:
    root = wheel_checks.HERE.parents[2]
    build = candidate.ROUTING
    run = wheel_checks.read_report(root, PATH, PIN, build, SELECTION)
    assert run["revision"] == build.revision
    assert run["wheel"] == build.digests[candidate.WHEEL]
    assert run["changes"] == candidate.changed(root, json.loads(PATH.read_bytes())["inputs"])
    assert len(run["cases"]) == 26 and len(run["tests"]) == 22
    assert (
        run["tests"][
            "tests/test_tuning_batch.py::test_no_partial_advice_on_cancellation_or_source_change"
        ]
        == 2
    )
    with pytest.raises(ValueError, match="wrong selection"):
        wheel_checks.read_report(root, PATH, PIN, candidate.CURRENT, SELECTION)
    changed = tmp_path / "selection.json"
    selection = json.loads(SELECTION.read_bytes())
    selection["tests"].pop()
    changed.write_text(json.dumps(selection))
    with pytest.raises(ValueError, match="wrong selection"):
        wheel_checks.read_report(root, PATH, PIN, build, changed)
    altered = tmp_path / "result.json"
    doc = json.loads(PATH.read_bytes())
    doc["inputs"]["tests/test_search_counts.py"] = "0" * 64
    altered.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="unreviewed"):
        wheel_checks.read_report(tmp_path, altered, PIN, build, SELECTION)


@pytest.mark.parametrize(
    "problem", ["module", "fixture", "extra", "command", "failure", "pending", "exit"]
)
def test_incomplete_or_changed_execution_is_rejected(problem: str) -> None:
    report = json.loads(PATH.read_bytes())
    phases = report["tests"][report["collected"][0]]
    if problem == "module":
        report["inputs"]["src/librsi/tuning/study.py"] = "0" * 64
    elif problem == "fixture":
        del report["inputs"]["tests/conftest.py"]
    elif problem == "extra":
        report["collected"].append("tests/test_added.py::test_inserted")
    elif problem == "command":
        report["command"].pop()
    elif problem == "failure":
        phases[1]["outcome"] = "failed"
    elif problem == "pending":
        phases.pop()
    else:
        report["exit"] = False
    with pytest.raises(ValueError, match="different|incomplete|missing"):
        wheel_checks.validate(report, candidate.ROUTING, SELECTION)


def test_runner_pins_are_scoped_to_the_observed_distribution():
    report = json.loads(PATH.read_bytes())
    pins = {target.revision for target in candidate.TARGETS.values()}
    assert candidate.ROUTING.revision in pins
    assert len(pins) == len(candidate.TARGETS)
    report["runner"] = "0" * 64
    with pytest.raises(ValueError, match="wrong selection"):
        wheel_checks.validate(report, candidate.ROUTING, SELECTION)
    report["runner"] = candidate.sha(wheel_checks.HERE / "wheel_checks.py")
    wheel_checks.validate(report, candidate.ROUTING, SELECTION)
