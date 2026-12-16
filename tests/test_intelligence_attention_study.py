"""Hold the frozen generator, previously recorded decisions and refusals apart."""

import json
import runpy
from pathlib import Path

import pytest

HERE = (
    Path(__file__).resolve().parents[1]
    / "docs/implementation/operations/intelligence/opportunities"
)


def test_independent_reader_recovers_choices_comparisons_and_decision():
    audit = runpy.run_path(str(HERE / "audit.py"))["analyze"]
    report = audit(json.loads((HERE / "trace-v1.json").read_bytes()))
    assert report == json.loads((HERE / "results-v1.json").read_bytes())
    assert report["decision"] == "retain_simple"
    for window in report["windows"].values():
        assert window["learned_minus"]["chronological"]["lower"] > 0
        assert window["learned_minus"][window["best_simple"]]["partial"][1] < 0


@pytest.mark.parametrize(
    "field", ["family", "alerts", "conditions", "abstained", "rule", "support"]
)
def test_auditor_does_not_trust_saved_choices_or_fit(field):
    doc = json.loads((HERE / "trace-v1.json").read_bytes())
    batch = doc["panels"]["later"][0]
    if field == "rule":
        doc["default"] = "defer"
    elif field == "support":
        doc["unknown"] = 0
    elif field == "alerts":
        batch[field]["learned"] = [99]
    elif field == "family":
        batch[field] = "development-00"
    elif field == "conditions":
        batch[field][0] = "unverified"
    else:
        batch[field] = [0]
    with pytest.raises(AssertionError):
        runpy.run_path(str(HERE / "audit.py"))["analyze"](doc)
