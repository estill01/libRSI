"""Focused checks for the historical reports. No archived test is invoked here."""

import json
from pathlib import Path

import pytest

from docs.implementation.audit import historical_cases as history

PAID = "tests/test_session_integration.py::test_setup_rechecks_serving_point_after_adoption"
SCREEN = "tests/test_calibrated_evaluation.py::test_direct_constraints_validation_and_monitoring"
SUPPORT = "tests/test_autonomy_acceptance.py::test_ext_029_support_agent"


def test_preserved_failures_and_runs_for_all_referenced_cases() -> None:
    items = {
        key: row
        for file in (history.PRIOR / "audit/reviews").glob("*.json")
        for key, row in json.loads(file.read_bytes()).items()
    }
    result = history.inspect(items)
    summary, runs = result["summary"], result["runs"]
    assert len(result["items"]) == len(items) == 394
    assert set(result["tests"]) == {t for row in items.values() for t in row["tests"]}
    assert summary["references"]["references"] == sum(len(row["tests"]) for row in items.values())
    assert summary["reports"] == 19 and summary["executions"] == 10240
    assert summary["counts"] == dict(passed=10238, failed=2, skipped=0, error=0)
    assert set(result["exceptions"]) == {PAID, SCREEN}
    for ref, rerun in ((PAID, "exchange/fix"), (SCREEN, "exchange/screen-3.12")):
        events = result["exceptions"][ref]
        assert events["exchange/full"] == "failed"
        assert events[rerun] == events["exchange/wheel"] == "passed"
    assert runs["exchange/full"]["exit_code"] == 1
    assert runs["exchange/full"]["manifest"].endswith("/integrated.sha256")
    assert runs["exchange/fix"]["manifest"].endswith("/preparation.sha256")
    assert runs["exchange/wheel"]["manifest"].endswith("/inputs.sha256")
    assert all(r["started"].startswith("2026-12-13T") and r["command"] for r in runs.values())


def test_select_one_dated_report_and_resolve_only_the_known_import() -> None:
    other = "tests/test_other.py::test_dsc_080_learning"
    tests = [history.DEFINITION, other, SUPPORT, SCREEN]
    result = history.inspect({"demo": dict(source=[], tests=tests)})
    rows = result["tests"]
    assert rows[history.DEFINITION]["collected_as"] == history.COLLECTOR
    assert rows[other]["outcome"] == rows[other]["test_match"] == "absent"
    assert rows[SUPPORT]["history"]["discovery/fast"] == {"passed": 3}
    assert rows[SUPPORT]["run"] == "exchange/full" and rows[SUPPORT]["cases"] == 4
    assert rows[SUPPORT]["parameters"] == ["interruption", "missing", "tail", "win"]
    assert rows[SCREEN]["run"] == "exchange/wheel"
    assert rows[SCREEN]["history"]["exchange/full"] == {"failed": 1}
    assert result["items"]["demo"]["source_same"] == 0


def test_mixed_class_outcomes_are_not_promoted_and_inputs_use_the_same_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    xml = b"""<testsuite tests="4" errors="1" failures="1" skipped="1" timestamp="2026-01-01T01:00:00Z">
        <testcase classname="tests.test_x.A" name="test_y[ok]"/>
        <testcase classname="tests.test_x.A" name="test_y[skip::value]"><skipped/></testcase>
        <testcase classname="tests.test_x.B" name="test_y"><failure/></testcase>
        <testcase classname="tests.test_x" name="test_y"><error/></testcase>
    </testsuite>"""
    _, cases = history._cases(xml)
    path, source = "tests/test_x.py", "src/demo.py"
    a, b, c = (path + "::" + s for s in ("A::test_y", "B::test_y", "test_y"))
    prior = {a + "[earlier]": "passed", b: "passed"}
    inputs = {"older": {path: "same", source: "stale"}, "later": {path: "stale", source: "same"}}
    monkeypatch.setattr(history, "_live", lambda name: "same")
    monkeypatch.setattr(
        history,
        "_archives",
        lambda: (
            {"older": {}, "later": {}},
            {"older": prior, "later": cases},
            inputs,
        ),
    )
    result = history.inspect(
        {
            "known": dict(source=[source + "::run"], tests=[a, b, c]),
            "missing": dict(source=[source, "docs/new.md"], tests=[a]),
        }
    )
    rows = result["tests"]
    assert [rows[k]["outcome"] for k in (a, b, c)] == ["mixed", "failed", "error"]
    assert rows[a]["parameters"] == ["ok", "skip::value"]
    assert result["exceptions"][a + "[skip::value]"] == {"later": "skipped"}
    known = result["items"]["known"]
    assert known["recorded"] == known["source_same"] == 3
    assert known["passed"] == known["test_same"] == known["both_same"] == 0
    assert result["items"]["missing"]["sources"]["later"] == dict(
        match="unknown",
        changed=[],
        unknown=["docs/new.md"],
    )


def test_reject_duplicate_observations_counts_and_modified_archives(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = b'<testcase classname="tests.test_x" name="test_y"/>'
    suite = b'<testsuite tests="2" errors="0" failures="0" skipped="0" timestamp="2026-01-01T01:00:00Z">'
    with pytest.raises(ValueError, match="Ambiguous"):
        history._cases(suite + case * 2 + b"</testsuite>")
    with pytest.raises(ValueError, match="totals"):
        history._cases(suite + case + b"</testsuite>")
    for name in ("session-integrated.json", "session-recheck.md", "discovery/previous-ext2.xml.gz"):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes((history.PRIOR / name).read_bytes())
    (tmp_path / "session-screen.sha256").write_text("forged")
    monkeypatch.setattr(history, "PRIOR", tmp_path)
    with pytest.raises(ValueError, match="digest mismatch for session-screen"):
        history.inspect({})
    (tmp_path / "discovery/previous-ext2.xml.gz").write_bytes(b"modified")
    with pytest.raises(ValueError, match="digest mismatch for discovery/previous-ext2"):
        history.inspect({})
