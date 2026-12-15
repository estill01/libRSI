"""Keep old assertions, source movement and narrower later executions distinct."""

import ast
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from docs.implementation.audit import plan
from docs.implementation.operations import evidence

STORE = "src/librsi/runtime/sqlite.py"
METHOD = "SQLiteRuntimeStore._check_projections"
BASE = "class _RuntimeReader:\n    def _check_projections(self): pass\n"
DERIVED = "class SQLiteRuntimeStore(_RuntimeReader): pass\n"


def test_declaration_follows_only_the_reviewed_sqlite_move() -> None:
    with ZipFile(plan.HERE / "retained.zip") as archive:
        previous = plan.declarations(STORE, archive.read(STORE))
    original = previous["SQLiteRuntimeStore"]
    assert isinstance(original, ast.ClassDef) and previous[METHOD] in original.body
    current = plan.symbols(STORE)
    assert current[METHOD] is current["_RuntimeReader._check_projections"]
    assert plan.resolve(f"{STORE}::{METHOD}") == current[METHOD].lineno
    assert METHOD not in plan.declarations("other.py", (BASE + DERIVED).encode())


@pytest.mark.parametrize(
    "code",
    [
        BASE + "class SQLiteRuntimeStore: pass",
        BASE + "class SQLiteRuntimeStore(Other): pass",
        BASE + "class SQLiteRuntimeStore(_RuntimeReader, Other): pass",
        BASE + "class SQLiteRuntimeStore(_RuntimeReader): _check_projections = None",
        BASE + BASE + DERIVED,
        BASE + "    def _check_projections(self): pass\n" + DERIVED,
        BASE + DERIVED + DERIVED,
        BASE + "_RuntimeReader = Other\n" + DERIVED,
        BASE + "class Other(_RuntimeReader): pass",
        DERIVED + BASE,
    ],
)
def test_ambiguous_or_missing_owner_does_not_get_credit(code: str) -> None:
    assert METHOD not in plan.declarations(STORE, code.encode())


def test_frozen_citations_still_match_the_original_registers() -> None:
    graph, hashes = evidence.frozen()
    items, _ = plan.history()
    assert len(items) == 394 and items.keys() == graph["items"].keys()
    assert all(
        graph["items"][key]["acceptance"] == row["acceptance"]
        and graph["items"][key]["evidence"] == row["evidence"]
        for key, row in items.items()
    )
    assert sum(row["evidence"] == "S" for row in items.values()) == 196
    paths = {
        ref.partition("::")[0]
        for row in graph["items"].values()
        for ref in row["source"] + row["tests"]
    }
    assert len(paths) == 673 and paths <= hashes.keys()
    assert (
        plan.citation_counts(graph["items"], graph["installed"], graph["historical"])
        == graph["records"]
    )


def test_changed_source_and_lost_test_are_independent_of_historical_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / STORE
    source.parent.mkdir(parents=True)
    source.write_text(BASE + DERIVED)
    readme = tmp_path / "readme"
    readme.write_text("old")
    test = tmp_path / "tests" / "test_one.py"
    test.parent.mkdir()
    test.write_text("def test_one(): pass")
    ref = "tests/test_one.py::test_one"
    shared = dict(acceptance="keep", verdict="covered", tests=[ref])
    items = {
        "A": dict(source=[f"{STORE}::{METHOD}"], evidence="S", **shared),
        "B": dict(source=[STORE], evidence="X", **shared),
        "C": dict(source=["readme"], evidence="T", **shared),
    }
    installed = dict(reports=[], tests={}, candidate="older")
    historical = dict(tests={ref: dict(run="old")})
    graph = dict(
        items=items,
        installed=installed,
        historical=historical,
        records=plan.citation_counts(items, installed, historical),
    )
    hashes = {
        p.relative_to(tmp_path).as_posix(): evidence.sha(p.read_bytes())
        for p in (source, readme, test)
    }
    monkeypatch.setattr(evidence, "frozen", lambda: (graph, hashes))
    assert not evidence.compare(tmp_path, "worktree")["changes"]
    source.write_text(BASE + DERIVED + "# same declarations\n")
    result = evidence.compare(tmp_path, "worktree")
    assert result["changes"][STORE]["criteria"] == ["A", "B"]
    assert result["summary"]["changed"] == 2 and result["original_module"]["changed"] == 1
    assert result["summary"]["unresolved"] == 0
    assert result["summary"]["archived_functions"] == 1 and result["focused_cases"] == 0
    with pytest.raises(ValueError, match="Different inputs"):
        evidence.compare(tmp_path, evidence.CHECKED)
    test.write_text("test_one = 42")
    source.write_text(BASE)
    missing = evidence.compare(tmp_path, "worktree")
    assert missing["summary"]["unresolved"] == 3
    assert missing["items"]["A"]["unresolved"] == [f"{STORE}::{METHOD}", ref]
    assert missing["items"]["B"]["unresolved"] == [ref]
    assert missing["items"]["C"]["archived_counts"]["historical_only"] == 1
    readme.unlink()
    deleted = evidence.compare(tmp_path, "worktree")
    assert deleted["changes"]["readme"]["after_sha256"] is None
    assert deleted["items"]["C"]["unresolved"] == ["readme", ref]


def test_focused_receipt_needs_exact_inputs_and_every_selected_phase(tmp_path: Path) -> None:
    raw = evidence.RECEIPT.read_bytes()
    assert evidence.sha(raw) == evidence.CHECKED_RECEIPT
    receipt = json.loads(raw)
    assert set(receipt["observations"]) == set(evidence.SELECTION)
    assert len(receipt["observations"]) == len(evidence.SELECTION) == 29
    for path in receipt["tests"]:
        target = tmp_path / path
        target.parent.mkdir(exist_ok=True)
        target.write_text(path)
        receipt["tests"][path] = evidence.sha(target.read_bytes())
    evidence.check_receipt(tmp_path, receipt)
    altered = receipt["observations"][evidence.SELECTION[-1]]
    altered["teardown"] = "failed"
    with pytest.raises(ValueError, match="failed phase"):
        evidence.check_receipt(tmp_path, receipt)
    altered["teardown"] = "passed"
    (tmp_path / next(iter(receipt["tests"]))).write_text("changed")
    with pytest.raises(ValueError, match="Changed test input"):
        evidence.check_receipt(tmp_path, receipt)
    with pytest.raises(ValueError, match="full commit"), evidence.snapshot("HEAD"):
        pytest.fail("floating references cannot be used as measurements")
