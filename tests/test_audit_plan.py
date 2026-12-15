"""The audit must not silently promote an uninspected requirement or stale evidence."""

import json
from graphlib import CycleError
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

from docs.implementation.audit import plan


@pytest.fixture(scope="module")
def data() -> plan.Row:
    return plan.compile_plan(complete=True)


def test_three_preserved_registers_and_review_coverage(data: plan.Row) -> None:
    tasks, items = data["tasks"], data["items"]
    groups = [tasks[f"A-{i:02d}"]["links"] for i in range(2, 6)]
    assert [len(x) for x in groups] == [196, 166, 12, 20]
    assert set.union(*map(set, groups)) == set(items)
    assert all(items[k]["evidence"] == "S" for k in groups[0])
    for key in items:
        row = items[key]
        assert row["verdict"] in plan.INSPECTED and row["finding"].strip()
        if row["verdict"] == "covered":
            assert all(data["lines"][ref] > 0 for ref in row["tests"])
    assert not set(plan.FINISHED) & {tasks[k]["state"] for k in ("X-03", "X-04")}
    assert {"X-03", "X-04"} <= set(sum(data["remaining"]["X-05"], []))
    views = plan.render(data)
    assert "T-20" in views["criteria.md"]
    assert "<script src=" not in views["graph.html"]
    assert "__DATA__" not in views["graph.html"]


def test_historical_records_stay_separate_and_use_only_selected_metadata(data: plan.Row) -> None:
    archive = data["historical"]
    views = plan.render(data)
    summary = archive["summary"]
    assert "## Historical test records" in views["README.md"]
    assert (
        f"{summary['all_references']['recorded']} of {len(data['items'])} criteria"
        in views["README.md"]
    )
    assert "2 failures" in views["README.md"] and "No second full run" in views["README.md"]
    html = views["graph.html"]
    assert 'aria-label="Test records" hidden' in html
    assert '<optgroup label="Historical reports">' in html
    assert '<option value="installed">Installed case recorded</option>' in html
    script = html.split('<script id="payload" type="application/json">')[1].split("</script>")[0]
    embedded = json.loads(script)
    assert embedded["items"] == data["items"] and embedded["tasks"] == data["tasks"]
    shown = embedded["historical"]
    assert shown["tests"].keys() == {k for k, v in archive["tests"].items() if v["run"]}
    for key, row in data["items"].items():
        counts = archive["items"][key]
        assert (
            f"[Historical records](graph.html#{key}) · {counts['recorded']} of {len(row['tests'])} checks recorded · {counts['both_same']} with matching files"
            in views["criteria.md"]
        )
        assert shown["items"][key]["recorded"] == sum(ref in shown["tests"] for ref in row["tests"])
        assert shown["items"][key]["both_same"] == sum(
            shown["tests"][ref]["test_match"] == "same"
            and shown["items"][key]["sources"][shown["tests"][ref]["run"]]["match"] == "same"
            for ref in row["tests"]
            if ref in shown["tests"]
        )
    assert all("history" not in row for row in shown["tests"].values())
    for name, run in shown["runs"].items():
        assert set(run) == {"date", "manifest", "junit"}
        assert run["date"] == archive["runs"][name]["started"][:10]
        assert run["manifest"] == archive["runs"][name]["manifest"]
        assert run["junit"] == archive["runs"][name]["junit"]
    assert len(shown["runs"]) < len(archive["runs"])


def test_standalone_plan_preserves_failures_from_other_directories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    spec = spec_from_file_location("isolated_audit", plan.__file__)
    assert spec and spec.loader
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    ref = "tests/test_calibrated_evaluation.py::test_direct_constraints_validation_and_monitoring"
    item = dict(tests=[ref], source=["src/librsi/autonomous/engine.py"])
    records = module.graph_records(module.historical_records({"example": item}))
    test = records["tests"][ref]
    assert test["run"] == "exchange/wheel" and test["counts"] == {"passed": 1}
    assert test["earlier"] == {"exchange/full": {"failed": 1}}
    assert records["runs"].keys() == {"exchange/full", "exchange/wheel"}


def test_graph_rejects_cycles_and_unknown_work() -> None:
    with pytest.raises(CycleError):
        plan.waves({"a": ["b"], "b": ["a"]})
    with pytest.raises(ValueError, match="Edges"):
        plan.waves({"a": ["unknown"]})
    with pytest.raises(ValueError, match="Edges"):
        plan.waves({"a": [], "b": ["a", "a"]})
    tasks = {
        "complete": dict(state="measured", needs=[]),
        "other": dict(state="active", needs=[]),
        "gate": dict(state="external", needs=["complete"]),
        "use": dict(state="planned", needs=["gate"]),
    }
    assert plan.remaining(tasks, ["use"]) == [["gate"], ["use"]]


def test_reviews_reject_forged_assertions_and_collisions(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="named pytest case"):
        plan.resolve("tests/test_audit_plan.py", test=True)
    with pytest.raises(ValueError, match="Missing declaration"):
        plan.resolve("tests/test_audit_plan.py::test_missing", test=True)
    one = tmp_path / "review.json"
    one.write_text('{"A":{},"A":{}}')
    with pytest.raises(ValueError, match="Duplicate key"):
        plan.read(one)
    one.write_text('{"A":{"source":[],"tests":[],"verdict":"covered","finding":"yes","gap":""}}')
    with pytest.raises(ValueError, match="Full coverage"):
        plan.review({"A": {}}, [one])
    one.write_text('{"A":{"source":[],"tests":[],"verdict":"gap","finding":"none","gap":"absent"}}')
    with pytest.raises(ValueError, match="repeated"):
        plan.review({"A": {}}, [one, one])


def test_frontier_separates_actionable_work_from_independent_decisions(data: plan.Row) -> None:
    tasks = {
        "done": dict(state="checked", needs=[]),
        "test": dict(state="active", needs=["done"]),
        "pilot": dict(state="external", needs=["done"]),
        "decide": dict(state="planned", needs=["test", "pilot"]),
        "release": dict(state="external", needs=["decide"]),
    }
    assert plan.frontier(tasks) == {"ready": ["test"], "awaiting": ["pilot"]}
    assert plan.frontier({}) == {"ready": [], "awaiting": []}
    assert set(data["ready"]).isdisjoint(data["awaiting"])
    assert sorted(data["ready"] + data["awaiting"]) == data["pending"][0]
    assert set(data["awaiting"]) >= {"X-03", "X-04"}
    assert all(data["tasks"][k]["state"] != "external" for k in data["ready"])
    html = plan.render(data)["graph.html"]
    assert 'id="openWork"' in html and 'id="frontier">Ready locally' in html


def test_check_locations_cover_each_cited_test_including_delegated_cases(data: plan.Row) -> None:
    cited = {ref for row in data["items"].values() for ref in row["tests"]}
    work = {
        ref
        for task in data["tasks"].values()
        for ref in task["refs"]
        if ref.startswith("tests/") and "::test_" in ref
    }
    assert cited | work == data["sites"].keys()
    for ref, site in data["sites"].items():
        assert site["ranges"] and sum(site["counts"].values()) > 0
        if site["caveats"] and "calls asyncio.run" in site["caveats"][0]:
            assert len(site["caveats"]) == 1
            assert ref.startswith(site["path"] + "::")
            assert site["ranges"][0][0] > data["lines"][ref]
        elif site["caveats"]:
            assert ref.startswith("tests/test_dsc_scenarios.py::")
            assert site["path"] in {"tests/dsc_project.py", "tests/dsc_math.py"}
        else:
            assert ref.startswith(site["path"] + "::")
            assert site["ranges"][0][0] > data["lines"][ref]
    graph = plan.render(data)["graph.html"]
    assert "Check locations" in graph and "Static code locations only." in graph


def test_installed_observations_resolve_to_exact_parameter_variants(data: plan.Row) -> None:
    record = data["installed"]
    assert "src/librsi/objectives.py" in record["changes"]
    assert set(record["changes"]) == {name for run in record["reports"] for name in run["changes"]}
    assert len(record["cases"]) == 365 and len(record["tests"]) == 306
    assert len(set(record["cases"])) == 349
    previous, lifecycle, latest, repeated, contracts, operations = record["reports"][8:]
    assert latest["revision"] == repeated["revision"] == record["candidate"]
    assert len({r["revision"] for r in record["reports"]}) == 9
    assert [len(r["cases"]) for r in record["reports"]] == [
        39,
        20,
        27,
        26,
        30,
        13,
        38,
        20,
        38,
        13,
        37,
        13,
        25,
        26,
    ]
    assert [len(r["tests"]) for r in record["reports"][8:]] == [37, 12, 36, 12, 25, 24]
    assert latest["revision"] == contracts["revision"] == operations["revision"]
    assert contracts["wheel"] == operations["wheel"] == latest["wheel"]
    assert not contracts["changes"] and not operations["changes"]
    original = set(data["tasks"]["A-02"]["links"])
    for count, runs in [
        (81, record["reports"][:-2]),
        (73, [contracts]),
        (63, [operations]),
        (196, record["reports"]),
    ]:
        names = {name for run in runs for name in run["tests"]}
        assert sum(bool(names.intersection(data["items"][k]["tests"])) for k in original) == count
    assert not any(r["revision"].startswith("54fa99a") for r in record["reports"])
    assert latest["wheel"] == repeated["wheel"] != previous["wheel"] == lifecycle["wheel"]
    assert previous["changes"] == lifecycle["changes"] and len(previous["changes"]) == 15
    assert not latest["changes"] and not repeated["changes"]
    assert latest["tests"].keys().isdisjoint(repeated["tests"])
    assert repeated["cases"] == lifecycle["cases"]
    for n in range(1, 12):
        observations = plan.installed_cases(data, f"E2E-{n:03d}")["reports"]
        expected = (previous, latest) if n == 9 else (lifecycle, repeated)
        assert {r["sha256"] for r in expected} <= {r["sha256"] for r in observations}
    assert previous["sha256"] in {
        r["sha256"] for r in plan.installed_cases(data, "ECO-008")["reports"]
    }
    refs = {r for task in data["tasks"].values() for r in task["refs"]}
    refs.update(r for item in data["items"].values() for r in item["tests"])
    assert set(record["tests"]) <= refs
    installed = plan.installed_cases(data, "T-08")
    assert len(installed["cases"]) == 4
    assert sum(map(len, installed["cases"].values())) == 5
    assert {
        n.split("[")[-1] for nodes in installed["cases"].values() for n in nodes if "[" in n
    } == {"True]", "False]"}
    assert [len(row["cases"]) for row in installed["reports"]] == [3, 1, 3]
    assert {k for r in installed["reports"] for k in r["tests"]} == installed["cases"].keys()
    for k in data["tasks"]["A-05"]["links"]:
        match = plan.installed_cases(data, k)
        assert record["reports"][1]["sha256"] in {run["sha256"] for run in match["reports"]}
    assert data["items"]["T-13"]["verdict"] == "external"
    assert len(plan.installed_cases(data, "T-13")["cases"]) == 5
    # The set of archived reports remains independent of the installed roster.
    for run in record["reports"]:
        assert run["receipt"] not in json.dumps(data["historical"])


def test_grouped_citations_prefer_the_candidate_once_per_function() -> None:
    items = {"a": {"tests": ["old", "both", "new", "never"]}, "b": {"tests": ["both"]}, "c": {}}
    archive = {"tests": {k: {"run": "old" if k != "never" else None} for k in items["a"]["tests"]}}
    installed = {
        "candidate": "current",
        "reports": [
            {"revision": "current", "tests": {"both": 2}},
            {"revision": "older", "tests": {"both": 2, "new": 1}},
        ],
        "tests": {"both": 4, "new": 1},
    }
    counts = plan.citation_counts(items, installed, archive)
    assert counts == {
        "a": dict(candidate=1, prior_installed_only=1, historical_only=1, absent=1),
        "b": dict(candidate=1, prior_installed_only=0, historical_only=0, absent=0),
        "c": dict(candidate=0, prior_installed_only=0, historical_only=0, absent=0),
    }
    with pytest.raises(ValueError, match="Citations for a"):
        plan.citation_counts({"a": {"tests": ["both", "both"]}}, installed, archive)


def test_repeated_cases_must_be_from_distinct_checked_builds(data: plan.Row) -> None:
    installed = data["installed"]
    version = installed["candidate"]
    original = installed["reports"][-1]
    other = {**original, "wheel": "different"}
    with pytest.raises(ValueError, match="mixed installation"):
        plan.combine_reports(version, [original, other])
    with pytest.raises(ValueError, match="repeated observation"):
        plan.combine_reports(version, [original, original])
    with pytest.raises(ValueError, match="different installed cases"):
        plan.combine_reports(version, [{**original, "cases": original["cases"][:-1]}])
    with pytest.raises(ValueError, match="missing candidate"):
        plan.combine_reports("absent", [original])
