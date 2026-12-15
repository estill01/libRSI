"""Only exact observations on the new wheel belong to its selection."""

import json
from pathlib import Path

import pytest

from docs.implementation.audit import candidate
from docs.implementation.audit import ranking_observe as observer

PIN = "0cbd422b377d6d4ebda5b35659401df74cade55091af4370ff7ca68378d3edf4"
PATH = observer.HERE / "evidence/ranking-c5d2660.json"


def test_new_case_list_and_distribution_cannot_be_swapped(tmp_path: Path) -> None:
    root = observer.HERE.parents[2]
    run = observer.read_report(root, PATH, PIN)
    assert run["revision"] == candidate.CURRENT.revision
    assert run["wheel"] == candidate.CURRENT.digests[candidate.WHEEL]
    assert run["wheel"] != candidate.LATEST.digests[candidate.WHEEL]
    assert run["changes"] == candidate.changed(root, json.loads(PATH.read_bytes())["inputs"])
    assert "src/librsi/tuning/study.py" in run["changes"]
    assert len(run["cases"]) == 27 and len(run["tests"]) == 21
    altered = tmp_path / "copy.json"
    altered.write_bytes(PATH.read_bytes() + b" ")
    with pytest.raises(ValueError, match="unreviewed"):
        observer.read_report(tmp_path, altered, PIN)


@pytest.mark.parametrize("issue", ["artifact", "module", "phase", "counts", "parameters"])
def test_incomplete_or_unrelated_ranking_run_is_rejected(issue: str) -> None:
    doc = json.loads(PATH.read_bytes())
    case = doc["collected"][0]
    if issue == "artifact":
        doc["wheel"] = candidate.DIGESTS[candidate.WHEEL]
    if issue == "module":
        doc["inputs"]["src/librsi/objectives.py"] = "0" * 64
    if issue == "phase":
        doc["tests"][case][1]["expected_failure"] = True
    if issue == "counts":
        doc["collected"].pop()
    if issue == "parameters":
        replacement = case.partition("[")[0] + "[wrong]"
        doc["collected"][0] = replacement
        doc["tests"][replacement] = doc["tests"].pop(case)
    with pytest.raises(ValueError, match="inputs|package|passing phases|collection"):
        observer.validate(doc)
