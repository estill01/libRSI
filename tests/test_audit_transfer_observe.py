"""Installed transfer citations are evidence for only the named local checks."""

import json
from pathlib import Path

import pytest

from docs.implementation.audit import transfer_observe as observer

PIN = "4da3c1131c6dde9a30e4ef9df6d330707b78f372d91129b35d30fd0064390aa4"
REPORT = observer.HERE / "evidence/transfer-checks-267148e.json"


def test_exact_transfer_receipt_binds_one_reviewed_case_per_criterion(tmp_path: Path) -> None:
    record = observer.read_report(observer.HERE.parents[2], REPORT, PIN)
    assert record["tests"] == dict.fromkeys(observer.selection().values(), 1)
    # This is evidence on the preceding wheel. Recompute drift for every recorded path.
    assert "src/librsi/objectives.py" in record["changes"]
    assert record["changes"] == observer.helper("candidate").changed(
        observer.HERE.parents[2], json.loads(REPORT.read_bytes())["inputs"]
    )
    changed = tmp_path / REPORT.name
    changed.write_bytes(REPORT.read_bytes() + b" ")
    with pytest.raises(ValueError, match="unreviewed"):
        observer.read_report(tmp_path, changed, PIN)


@pytest.mark.parametrize("error", ["revision", "swap", "omit", "phase", "skip", "xfail"])
def test_mismatched_or_incomplete_observation_is_rejected(error: str) -> None:
    record = json.loads(REPORT.read_bytes())
    nodes, mapping = record["collected"], record["mapping"]
    phases = record["tests"][nodes[-1]]
    if error == "revision":
        record["revision"] = "1" * 40
    elif error == "swap":
        mapping["T-14"], mapping["T-15"] = mapping["T-15"], mapping["T-14"]
    elif error == "omit":
        del record["tests"][nodes.pop()]
    elif error == "phase":
        phases.pop()
    elif error == "skip":
        phases[1]["outcome"] = "skipped"
    else:
        phases[1]["expected_failure"] = True
    with pytest.raises(ValueError, match="transfer inputs|test nodes|passing phases"):
        observer.validate(record)
