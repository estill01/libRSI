"""Protect installation checks and the meaning of the controlled reader trace."""

import json
import runpy
import subprocess
from pathlib import Path

import pytest

HERE = (
    Path(__file__).resolve().parents[1] / "docs/implementation/operations/intelligence/recipients"
)


@pytest.mark.parametrize("version", [1, 2])
def test_recipient_rejoin_preserves_private_decisions_without_qualification(version):
    script = runpy.run_path(str(HERE / "run.py"))
    record = json.loads((HERE / f"installed-v{version}.json").read_bytes())
    pins = json.loads((HERE / f"build-v{version}.json").read_bytes())
    assert record["rows"] == script["expected"]()
    assert record["wheel"] == pins["verification"]["wheel_sha256"]
    assert (record["installations"], record["operators"]) == (3, 1)
    assert (record["basis"], record["field_effect"]) == ("generated", "unmeasured")
    first, second = (
        [row for row in record["rows"] if row["reader"] == alias] for alias in ("one", "two")
    )
    # A lost delivery and a revoked delivery do not replace local evidence.
    assert [r["position"] for r in first] == [0, 0, 1, 1, 1, 1, 1, 1, 2]
    assert [r["choice"] for r in first[4:7]] == ["measure", "measure", "reuse"]
    assert first[6]["observations"] == first[7]["observations"] == 2
    # Reader two changes its private requirement, then sees an actual correction.
    assert [r["choice"] for r in second] == ["measure", "measure", "reuse", "reuse", "measure"]
    assert [r["events"] for r in second] == [0, 1, 0, 1, 1]
    assert second[2]["observations"] == 1 and second[3]["observations"] == 2
    assert first[-1]["visible"] == second[-1]["visible"] == 0


@pytest.mark.parametrize("fault", ["same installation", "drift"])
def test_installed_rehearsal_rejects_shared_prefix_or_runtime_drift(monkeypatch, tmp_path, fault):
    script = runpy.run_path(str(HERE / "run.py"))
    pins = json.loads((HERE / "build-v1.json").read_bytes())
    bins = {role: tmp_path / role / "python" for role in script["ROLES"]}

    def inspect(command, *, input, cwd, env, timeout):
        assert json.loads(input) == pins["verification"]
        assert env["HOME"] == str(cwd) and command[0] == bins[cwd.name]
        info = pins["installed"].copy()
        prefix = str(cwd)
        if cwd.name == "two":
            if fault == "same installation":
                prefix = str(tmp_path / "one")
            else:
                info["distributions"] = "a" * 64
        return json.dumps([prefix, info])

    monkeypatch.setattr(subprocess, "check_output", inspect)
    with pytest.raises(ValueError, match="separate installations|runtime inventory"):
        script["inspect_installations"](bins, tmp_path / "wheel", tmp_path)
