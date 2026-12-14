"""Acceptance checks for the exploration and contextual optimization extension."""

import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from examples.adaptive_stopping import compare
from examples.strategy_reuse import demonstrate
from librsi.identity import digest

ROOT = Path(__file__).resolve().parents[1]
STUDIES = ROOT / "docs" / "benchmarks"
PROGRAM = ROOT / "docs" / "implementation"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_frozen_designs():
    assert (
        sha256(STUDIES / "exploration/design.json")
        == "7c0b126c62efdc187f53f2f76ce36c64503b291674356cf8046f0e027f563eab"
    )
    assert (
        sha256(STUDIES / "contextual/protocol.json")
        == "437c1e8495cb2f86e07cd629cfb24bd699bdf2a82b8b11f6f9a5afd0407441d3"
    )
    assert (
        sha256(STUDIES / "contextual/followup/protocol.json")
        == "05156dbe9cbf8b8335d381324def1dbcddb3aa1bdc3f7f775a794583dacd47e1"
    )


def test_preserved_program():
    subprocess.run([sys.executable, str(PROGRAM / "render.py"), "--check"], cwd=ROOT, check=True)
    program = json.loads((PROGRAM / "program.json").read_bytes())
    assert (
        digest(program["tasks"][:252])
        == "65bbfe7a4033ad80da11500c9f37fdccb87807c52cbc4399c36057a9e13b29cd"
    )
    assert (
        digest({f"B{i}": program["blocks"][f"B{i}"] for i in range(25)})
        == "44af5df4728786411bf07cd21685b1e2abd54784cf043ffae1e98978ecdf2b99"
    )
    adaptive = program["tasks"][252:272]
    assert [t["id"] for t in adaptive] == [f"ADP-{i:03d}" for i in range(1, 21)]
    for task in adaptive:
        assert task["depends_on"] == program["blocks"][task["block"]]["depends_on"]
    assert (
        digest(program["tasks"][:272])
        == "798bbd480c01b853c02b869a874fca565264a3c315c9c023102c6fc17397b399"
    )
    assert (
        digest({f"B{i}": program["blocks"][f"B{i}"] for i in range(34)})
        == "217c4ba5b271a010f0f8cf8b571bd427742dd443c49b7931e89fa090a665fe94"
    )
    assert len(program["tasks"]) == 362
    assert set(program["blocks"]) == {f"B{i}" for i in range(51)}
    discovery = program["tasks"][272:362]
    assert [t["id"] for t in discovery] == [f"DSC-{i:03d}" for i in range(1, 91)]
    for task in discovery:
        assert task["depends_on"] == program["blocks"][task["block"]]["depends_on"]
    assert (
        sha256(STUDIES / "session-policies/runs.json.gz")
        == "c03e474c95f7fab811d700904d833dbbf21f3962e9e3c5809a86376490f6a4c8"
    )
    assert (
        sha256(STUDIES / "session-policies/summary.json")
        == "c963ce069f5d58a2a12586f6f101cab2c0b0c0632f6734c6e68ee028aa898088"
    )


def test_adaptive_evidence():
    exploration = STUDIES / "exploration"
    record = json.loads((exploration / "summary.json").read_bytes())
    assert record["runs"] == 5440
    assert sha256(exploration / "blocks.jsonl.gz") == record["sha256"]
    assert sha256(exploration / "design.json") == record["design_sha256"]
    for name, blocks, runs in (("contextual", 520, 12480), ("contextual/followup", 256, 2048)):
        folder = STUDIES / name
        summary = json.loads((folder / "summary.json").read_bytes())
        assert summary["blocks"] == blocks and summary["runs"] == runs
        with gzip.open(folder / "runs.jsonl.gz", "rb") as records:
            assert hashlib.file_digest(records, "sha256").hexdigest() == summary["jsonl_sha256"]


@pytest.mark.slow
def test_packaged_examples(tmp_path):
    delayed, found, flat, exhausted = compare(tmp_path / "stopping")
    assert found["audit_supported"] and not delayed["audit_supported"]
    assert len(found["probes"]) <= 2
    assert exhausted["spent"]["dollars"] - flat["spent"]["dollars"] == 16
    assert not exhausted["audit_supported"]
    assert all(row["active"] == delayed["active"] for row in [found, flat, exhausted])
    report = demonstrate(tmp_path / "dispatch")
    assert report["historical_evaluations_per_profile"] == 48
    assert report["short_horizon"]["selector_evaluations"] == 0
    long = report["long_horizon"]
    assert long["first_method"] == "grid"
    assert long["selector_evaluations"] == 54 and long["audit"] == "qualified"
    assert long["recommended"] == {"wait": 0} and long["active"] == {"wait": 63}
    assert demonstrate(tmp_path / "dispatch") == report
