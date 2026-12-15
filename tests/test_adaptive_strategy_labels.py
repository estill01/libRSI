"""Use the public example as an ordinary CLI host, without a server or a model."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from librsi.observatory.native import Native

_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLE = _ROOT / "examples" / "adaptive_strategy.py"
_PRIVATE = "private-example-profile"


def _run(profile: Path, labels: Path | None = None) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-B"]
    if labels is None:
        command.extend(
            [
                "-c",
                "import runpy, sys\n"
                "sys.argv = sys.argv[1:]\n"
                "runpy.run_path(sys.argv[0], run_name='__main__')\n"
                "assert 'librsi.observatory' not in sys.modules\n",
            ]
        )
    command.extend([str(_EXAMPLE), "--data-dir", str(profile), "--profile", _PRIVATE])
    if labels is not None:
        command.extend(["--labels", str(labels)])
    return subprocess.run(
        command,
        cwd=profile.parent,
        text=True,
        capture_output=True,
        env={**os.environ, "PYTHONPATH": str(_ROOT / "src")},
        timeout=90,
    )


@pytest.mark.slow
def test_explicit_reviewed_captions_match_the_saved_pass_and_visible_prefix(tmp_path: Path) -> None:
    profile = tmp_path / "ordinary"
    labels = tmp_path / "reviewed.json"
    default = _run(profile)
    assert default.returncode == 0, default.stderr
    assert not labels.exists()
    original = json.loads(default.stdout)
    exported = _run(profile, labels)
    assert exported.returncode == 0, exported.stderr
    summary = json.loads(exported.stdout)
    assert summary["native_result_root"] == original["native_result_root"]
    assert summary["next_task_strategy_root"] == original["active_root"]
    raw = labels.read_text(encoding="utf-8")
    for hidden in (
        _PRIVATE,
        "ordinary-a",
        "held-out",
        "Generate ideas",
        "verified",
        "accepted",
        "winner",
        "adopted",
    ):
        assert hidden not in raw
    if os.name == "posix":
        assert labels.stat().st_mode & 0o077 == 0
    captions = json.loads(raw)
    assert len(captions) == 8 and summary["native_result_root"] not in captions
    (journal,) = [j for j in Native(profile).view()["journals"] if j["kind"] == "learning"]
    assert journal["title"] != "Integer offset search"
    watched = Native(profile, labels=captions)
    first = watched.read(journal["id"], through=1)
    assert first["title"] == captions[journal["id"]] == "Integer offset search"
    assert first["events"][0]["captions"] == {
        "input": "Reduce the distance from the closest generated number to the target.",
        "baseline": "Add 1 to the input",
        "metric": "Absolute error (distance units)",
    }
    assert captions[summary["baseline_root"]] == "Add 1 to the input"
    assert "Try both offsets" not in json.dumps(first)
    check = watched.read(journal["id"])
    stages = {e["evidence"].get("stage"): e for e in check["events"]}
    assert stages["hypothesis-generation"]["captions"]["result"].startswith(
        "A local rule subtracts"
    )
    assert (
        stages["governance"]["captions"]["review"]
        == "A separate rule checks the measured shadow evaluation."
    )
    assert {
        e["evidence"]["ordinal"]: e["captions"]["strategy"]
        for e in check["events"]
        if e["evidence"].get("stage") == "training-scores"
    } == {
        0: "Add 1 to the input",
        1: "Try both offsets (+3 and +4)",
        2: "Try only the largest offset (+4)",
    }
    earlier = watched.read(journal["id"], through=stages["governance"]["seq"] - 1)
    assert "A separate rule" not in json.dumps(earlier)
    assert (
        check["events"][-1]["evidence"]["decision"]["result_root"] == original["native_result_root"]
    )


def test_existing_caption_file_is_preserved_before_any_host_work(tmp_path: Path) -> None:
    labels = tmp_path / "reviewed.json"
    labels.write_bytes(b"keep my reviewed labels")
    profile = tmp_path / "ordinary"
    refused = _run(profile, labels)
    assert refused.returncode == 2 and "new file for --labels" in refused.stderr
    assert labels.read_bytes() == b"keep my reviewed labels"
    assert not profile.exists()
