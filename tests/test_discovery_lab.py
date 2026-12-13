"""Joint JAZ, DSPy and GEPA qualification through the public API."""

from __future__ import annotations

import json

import pytest

from examples.discovery_lab import run
from librsi.autonomous import RSI
from librsi.records import record_from_dict


@pytest.mark.slow
def test_native_discovery_lab_qualifies_without_exposing_independent_cases(tmp_path):
    result = run(tmp_path)
    assert result["disposition"] == "verified" and result["native_root"]
    assert result["qualification"]["accepted"]
    assert result["corrections"] == {"jaz": 10, "dspy": 6, "gepa": 4}
    assert result["active"] == {"correction": 4} and result["estimate"] == 87
    assert result["calls"] == 5 and result["evaluations"] <= 32
    assert run(tmp_path) == result
    history = RSI.open(tmp_path).history()
    assert len(history) == 1
    trials = {t["strategy"]: t["provenance"] for t in history[0]["experiments"]}
    assert trials["dspy"]["program_root"] and trials["jaz"]["discovery_root"]
    path = tmp_path / "development" / f"{trials['gepa']['trace_root']}.json"
    trace = record_from_dict(json.loads(path.read_text()))
    assert trace.root == trials["gepa"]["trace_root"]
    assert {row["input"]["reading"] for row in trace.value["measurements"]} == {8, 12, 25}
