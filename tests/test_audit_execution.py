"""Read every retained ID, without running any of the archived tests."""

from pathlib import Path

import pytest

from docs.implementation.audit import execution, plan


@pytest.fixture(scope="module")
def evidence() -> tuple[plan.Row, plan.Row]:
    data = plan.compile_plan(complete=True)
    return data, execution.reconcile(data)


def test_every_criterion_resolves_to_a_report_with_exact_executions(
    evidence: tuple[plan.Row, plan.Row],
) -> None:
    data, index = evidence
    assert index["items"].keys() == data["items"].keys()
    assert len(index["items"]) == 394
    assert index["summary"]["original_module"]["historical"] == 196
    summary = index["summary"]
    assert summary["installed"] == 234
    assert summary["candidate"] == 187
    assert summary["all_on_candidate"] == 14
    assert summary["original_module"] == dict(
        criteria=196,
        historical=196,
        installed=196,
        both=196,
        all_citations_observed=80,
        candidate=175,
        all_on_candidate=14,
    )
    assert index["summary"]["observed_functions"] < index["summary"]["cited_functions"]
    assert index["summary"]["all_citations_observed"] < 394
    for key in index["items"]:
        trace = execution.trace(data, index, key)
        assert trace["runs"] and trace["work"]
        assert set(trace["tests"]) == set(trace["criterion"]["tests"])
        fields = ("candidate", "prior_installed_only", "historical_only", "absent")
        counts = data["records"][key]
        citations = trace["citations"]
        assert {field: len(citations[field]) for field in fields} == counts
        assert sum(counts.values()) == len(trace["tests"])
        assert {ref for field in fields for ref in citations[field]} == trace["tests"].keys()
        for ref, row in trace["tests"].items():
            assert row["line"] > 0 and row["static_sites"]["ranges"]
            if "installed" in row:
                run = trace["runs"][row["installed"]["run"]]
                group = (
                    "candidate"
                    if run["revision"] == data["installed"]["candidate"]
                    else "prior_installed_only"
                )
                assert ref in citations[group]
            elif "historical" in row:
                assert ref in citations["historical_only"]
            if ref in trace["citations"]["absent"]:
                assert not {"historical", "installed"} & row.keys()
                continue
            for kind in {"historical", "installed"} & row.keys():
                seen = row[kind]
                run = trace["runs"][seen["run"]]
                assert run["kind"] == kind
                assert run.get("base") or run.get("revision")
                assert run["command"] and len(run["receipt_sha256"]) == 64
                assert len(seen["test_sha256"]) == 64 and seen["cases"]
                if kind == "historical":
                    assert len(run["inputs_sha256"]) == len(run["junit_sha256"]) == 64
                else:
                    assert len(run["wheel_sha256"]) == len(run["archive_sha256"]) == 64
                    assert run["runner"] == "pytest.main"
                    assert all(node.partition("[")[0] == ref for node in seen["cases"])


def test_earlier_failures_and_current_external_status_survive_the_join(
    evidence: tuple[plan.Row, plan.Row],
) -> None:
    data, index = evidence
    for name in ("T-13", "T-14", "T-15"):
        trace = execution.trace(data, index, name)
        assert trace["criterion"]["verdict"] == "external"
        assert trace["citations"]["installed"] and not trace["citations"]["historical"]
        assert trace["citations"]["absent"]
    old = index["historical"]
    assert any(row["history"].get("exchange/full", {}).get("failed") for row in old.values())
    assert any(any("[" in n for n in r["cases"]) for r in old.values())
    trial = execution.trace(data, index, "T-08")
    assert len(trial["runs"]) == 3
    ref = next(r for r in trial["tests"] if "committed_revocation" in r)
    newest = trial["tests"][ref]["installed"]
    (previous,) = newest["earlier_builds"]
    assert newest["cases"] == previous["cases"] and len(newest["cases"]) == 2
    assert trial["runs"][newest["run"]]["revision"] == data["installed"]["candidate"]
    assert trial["runs"][previous["run"]]["revision"].startswith("267148e")
    assert (
        trial["runs"][newest["run"]]["receipt_sha256"]
        != trial["runs"][previous["run"]]["receipt_sha256"]
    )


@pytest.mark.parametrize(
    "field", ["parameters", "history", "command", "installed", "missing", "overcredit", "extra"]
)
def test_removing_or_inventing_execution_evidence_fails(
    evidence: tuple[plan.Row, plan.Row],
    field: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data, index = evidence
    archive = data["historical"]
    row = next(r for r in archive["tests"].values() if r.get("parameters"))
    if field == "overcredit":
        key = next(k for k, v in index["items"].items() if v["absent"])
        counts = data["records"][key]
        monkeypatch.setitem(counts, "absent", counts["absent"] - 1)
        monkeypatch.setitem(counts, "candidate", counts["candidate"] + 1)
    elif field == "extra":
        monkeypatch.setitem(data["records"], "unrelated", {})
    elif field == "installed":
        monkeypatch.setitem(data["installed"]["reports"][0], "cases", ["invented"])
    elif field == "missing":
        name = next(k for k, v in index["items"].items() if v["absent"])
        monkeypatch.setitem(data["items"][name], "tests", index["items"][name]["absent"])
    elif field == "command":
        monkeypatch.setitem(archive["runs"][row["run"]], "command", "invented")
    elif field == "parameters":
        monkeypatch.setitem(row, "parameters", [*row["parameters"], "invented"])
    else:
        monkeypatch.setitem(row, "history", {})
    with pytest.raises(
        ValueError, match="variant|history|command|installed|No cited|citation counts"
    ):
        execution.reconcile(data)


def test_bad_evidence_path_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Bad path"):
        execution.digest(str(tmp_path / "unrelated"))
