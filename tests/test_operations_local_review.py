"""Static checks on focused evidence. No archived test is executed here."""

import json
from copy import deepcopy

import pytest

from docs.implementation.operations import local_review as review


def test_selection_inputs_and_phase_outcomes_cannot_be_substituted(tmp_path):
    group = "pricing"
    raw = (review.HERE / "checks" / (group + ".json")).read_bytes()
    assert review.evidence.sha(raw) == review.PINS[group]
    data = json.loads(raw)
    for name in data["tests"]:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("original input")
        data["tests"][name] = review.evidence.sha(path.read_bytes())
    fingerprint = data["implementation"]
    review.validate(tmp_path, group, data, fingerprint)
    with pytest.raises(ValueError, match="Package inputs differ"):
        review.validate(tmp_path, group, data, dict(fingerprint, files=0))
    for key in ("group", "revision"):
        with pytest.raises(ValueError, match="selection or revision"):
            review.validate(tmp_path, group, dict(data, **{key: "other"}), fingerprint)
    for phase in ("setup", "call", "teardown"):
        altered = deepcopy(data)
        altered["observations"][review.CHECKS[group][0]][phase] = "skipped"
        with pytest.raises(ValueError, match="changed or failed"):
            review.validate(tmp_path, group, altered, fingerprint)
    altered = deepcopy(data)
    altered["observations"].pop(review.CHECKS[group][0])
    with pytest.raises(ValueError, match="changed or failed"):
        review.validate(tmp_path, group, altered, fingerprint)
    (tmp_path / next(iter(data["tests"]))).write_text("pass")
    with pytest.raises(ValueError, match="case inputs"):
        review.validate(tmp_path, group, data, fingerprint)


def test_local_selection_is_exact_and_historical_verdict_stays_separate(tmp_path, monkeypatch):
    original = {
        name: json.loads((review.HERE / "checks" / (name + ".json")).read_bytes())
        for name in review.CHECKS
    }
    assert len({record["implementation"]["sha256"] for record in original.values()}) == 1
    for name, record in original.items():
        assert record["revision"] == review.SOURCE and list(
            sorted(record["observations"])
        ) == sorted(review.CHECKS[name])
    # Case file checks are tested separately with temporary source bytes.
    # A future change to a test must not invalidate its archived receipt.
    monkeypatch.setattr(review, "validate", lambda *_: None)
    # Prove exact case attribution without reading or executing another suite.
    node = review.CHECKS["sessions"][0]
    assert "[" in node
    row = dict(
        tests={node.partition("[")[0]: 1}, changed=["changed.py"], archived_verdict="inconclusive"
    )
    monkeypatch.setattr(review, "implementation", lambda _: original["sessions"]["implementation"])
    monkeypatch.setattr(
        review.evidence,
        "compare",
        lambda *_: dict(
            cited_inputs_sha256=review.CITED, summary=dict(unresolved=0), items={"criterion": row}
        ),
    )
    result = review.check(tmp_path, "criterion")
    assert result["selected_citations"] == {node: "sessions"}
    assert result["record"]["archived_verdict"] == "inconclusive"
    assert review.evidence.CHECKED != review.SOURCE
    with pytest.raises(ValueError, match="Unknown criterion"):
        review.check(tmp_path, "absent")
    monkeypatch.setitem(review.PINS, "readers", "0" * 64)
    with pytest.raises(ValueError, match="Different selection receipt"):
        review.check(tmp_path, "criterion")


def test_checkpoint_reconciliation_binds_the_source_and_cannot_merge_executions(tmp_path):
    first = review.FIRST
    later = review.HANDOFF
    assert first.checks.keys().isdisjoint(later.checks)
    assert first.revision != later.revision and first.cited != later.cited
    for name, selection in later.checks.items():
        raw = (review.HERE / "checks" / (name + ".json")).read_bytes()
        assert review.evidence.sha(raw) == later.pins[name]
        data = json.loads(raw)
        assert set(data["observations"]) == set(selection)
        for path in data["tests"]:
            file = tmp_path / path
            file.parent.mkdir(exist_ok=True)
            file.write_bytes(b"original input")
            data["tests"][path] = review.evidence.sha(file.read_bytes())
        review.validate(tmp_path, name, data, data["implementation"], later)
        data["revision"] = first.revision
        with pytest.raises(ValueError, match="selection or revision"):
            review.validate(tmp_path, name, data, data["implementation"], later)
