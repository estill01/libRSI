"""Verify the archived scheduling studies without running models or native workflows."""

import csv
import gzip
import hashlib
import json
from pathlib import Path
from statistics import fmean

import pytest

DATA = Path(__file__).resolve().parents[1] / "docs" / "benchmarks"

# Pin the publication manifests as well as the files they list. The native
# records stay compressed and the historical recovery scripts are data only.
MANIFESTS = {
    "meta-diagnosis": "b4e46afb3e1f4b014709ac9c8f236dfe03e0f3d75148e4216c2050b3ef0c8be8",
    "setup-sequence": "cfc01828335e8aa207f407c39637c33d433649637d0832af8d52ef50d72d8d00",
    "native-sequence": "e0ffee1bf30500a08b7c93799f2b5637550991ad96a2be88c904df63470bfc07",
}


@pytest.mark.parametrize("study", MANIFESTS)
def test_sequence_manifest(study):
    directory = DATA / study
    manifest = directory / "evidence-manifest.json"
    raw = manifest.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == MANIFESTS[study]
    document = json.loads(raw)
    expected = document.get("sha256", document)
    files = {p.relative_to(directory).as_posix(): p for p in directory.rglob("*") if p.is_file()}
    del files[manifest.name]
    assert files.keys() == expected.keys()
    for name, path in files.items():
        with path.open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == expected[name], name


def test_original_native_graphs_match_archived_bytes():
    figures = json.loads((DATA / "native-sequence" / "figures.json").read_bytes())
    for name, checksum in figures.items():
        assert hashlib.sha256((DATA.parents[1] / name).read_bytes()).hexdigest() == checksum


def _check_means(report, percentages, workloads):
    assert report["scores"].keys() == percentages.keys()
    for arm, rows in report["scores"].items():
        assert len(rows) == 32 and all(len(row) == workloads for row in rows)
        mean = fmean(map(fmean, rows))
        assert mean == pytest.approx(report["means"][arm], abs=1e-14)
        assert round(100 * mean, 2) == percentages[arm]


def test_setup_sequence_measured_candidates_without_adoption():
    with gzip.open(DATA / "setup-sequence" / "report.json.gz") as stream:
        report = json.load(stream)
    _check_means(report, {"ordinary": 5.02, "revised": 5.71, "equal_calls": 4.27}, 128)
    assert report["frozen_policies"]["native_adopted"] is False
    assert all(report[key]["adopted"] is False for key in ("ordinary_native", "transfer_native"))
    assert report["effort"]["model_calls"] == 261


def test_native_sequence_retained_systems_and_run_scores():
    directory = DATA / "native-sequence"
    with gzip.open(directory / "confirmed-report.json.gz") as stream:
        report = json.load(stream)
    with gzip.open(directory / "report.json.gz") as stream:
        original = json.load(stream)
    _check_means(
        report, {"ordinary": 15.94, "after_meta": 15.99, "forced_revision_diagnostic": 15.52}, 512
    )
    assert report["meta"]["adopted"] is False
    assert report["instructions"]["after_meta"] == report["instructions"]["ordinary"]
    contrast = report["primary_contrast"]
    assert round(100 * contrast["mean_effect"], 3) == 0.048
    low, high = contrast["bootstrap_95_percentile"]
    assert low < 0 < high
    assert report["effort"]["model_calls"] == 171
    assert report["effort"]["unknown_usage_timeout_calls"] == 2
    with (directory / "run-scores.csv").open(newline="", encoding="utf-8") as stream:
        base, *rows = csv.DictReader(stream)
    assert base["case"] == "base" and float(base["mean_cost_reduction_percent"]) == 0
    by_label = {row["optimization_run"]: row for row in rows}
    assert len(rows) == len(by_label) == len(report["runs"]) == 96
    for arm, scores in report["scores"].items():
        assert [row[:128] for row in scores] == original["scores"][arm]
        runs = [run for run in report["runs"] if run["label"].startswith(arm + "-")]
        for run, values in zip(runs, scores, strict=True):
            row = by_label.pop(run["label"])
            assert row["case"] == arm and int(row["test_workloads"]) == len(values)
            assert row["scheduler_adopted"] == str(run["adopted"]) == "True"
            percent = float(row["mean_cost_reduction_percent"])
            assert percent == pytest.approx(100 * fmean(values), abs=1e-12)
