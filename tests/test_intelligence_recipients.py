"""Protect installation checks and the meaning of the controlled reader trace."""

import json
import runpy
import subprocess
from pathlib import Path

import pytest

HERE = (
    Path(__file__).resolve().parents[1] / "docs/implementation/operations/intelligence/recipients"
)


@pytest.mark.parametrize("version", [1, 2, 3])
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


def test_one_meter_window_retains_the_adverse_and_unanswered_trials():
    replay = runpy.run_path(str(HERE / "meter.py"))["review"]()
    assert replay == json.loads((HERE / "meter-v1.json").read_bytes())
    assert replay["operators"] == 1
    assert not (replay["payment"] or replay["training"] or replay["executed"])
    high, low = replay["rows"]
    assert high["recommendation"] != low["recommendation"]
    for row in (high, low):
        assert (row["support"], row["mean"]) == (1, 240 / 20)
        assert row["new_window_denied"] and row["corrected_source_denied"]
        assert row["initial"] == row["after_withdrawal"] == "test"
        assert row["zero_cash"] == "stop"
        # Compare admissible gross value less expenses and downside independently.
        affordable = {"stop": 0}
        if row["cash"] >= 3:
            affordable["test"] = 5 - 3
        if row["cash"] >= 5 + 1 + 2:
            affordable["tree"] = 12 - 5 - 1 - 2 - 1
        assert row["choice"] == max(affordable, key=affordable.__getitem__)
    adverse = high["outcome"]
    assert adverse["status"] == "adverse" and adverse["primary_met"] and adverse["investigate"]
    assert adverse["signed_error"] == adverse["estimate"] - adverse["actual"] == -1
    missing = low["outcome"]
    assert missing["status"] == "unknown" and missing["samples"] == 0
    assert missing["actual"] is missing["signed_error"] is missing["primary_met"] is None
