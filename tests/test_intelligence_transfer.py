"""Public synthetic transfer vectors and a cold, two-process replay."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from docs.implementation.operations.intelligence.transfer import run

HERE = Path(run.__file__).parent


def _read(name: str) -> dict[str, Any]:
    return json.loads((HERE / name).read_bytes())


def test_recipient_uses_its_own_costs_and_strongest_local_option() -> None:
    saved = _read("installed-v1.json")
    trial = saved["phases"]["investigate"]
    assert saved["basis"] == "generated" and saved["field_effect"] == "unmeasured"
    assert trial["support"] == 2
    assert trial["evaluations"] == 2 * 2 * 64
    assert trial["study_cost_usd"] == 2 * 64 * 0.001
    assert trial["shifted"]["breaches"] == 64 and trial["shifted"]["status"] == "failed"
    assert trial["shifted"]["comparison"] != trial["comparison"]
    assert trial["screens"] == {
        "changed_audit": "incomplete",
        "minimum_charge": "incomplete",
        "missing_quality": "incomplete",
        "quality_breach": "refuted",
        "falsifying_fees": "refuted",
    }
    assert trial["derivative"] == "refused" and trial["deployment"] is False
    # Independently price the 32 even and 32 odd groups in one eligible replication.
    gain = 12000 - (3000 + 12 * (618 + 622) // 2)
    assert trial["measured_gain"] == gain
    subtotal = 1000 * (gain - 100) - 100000 - 64000
    prices = {
        "standard": {"cascade": subtotal - 50000},
        "expensive": {"cascade": subtotal - 1600000},
        "competitor": {"cascade": subtotal - 50000, "bulk": 1000 * (12000 - 10000) - 64000},
    }
    assert set(trial["choices"]) == set(prices)
    for name, options in prices.items():
        decision = trial["choices"][name]
        assert decision["net"] == options
        options = {**options, "stop": 0}
        assert decision["choice"] == max(options, key=options.__getitem__)
    assert trial["sandbox"] == "cascade" and trial["sandbox_fees"] == 3000 + 618 * 12


def test_fresh_grants_and_replay_are_separate_from_retained_results() -> None:
    record = _read("installed-v1.json")
    pins = _read("pins-v1.json")
    build = _read("build-v1.json")
    assert record["installed"] == {k: build["installed"] for k in ("producer", "recipient")}
    assert all(
        build["verification"][k] == build["installed"][k]
        for k in ("python_sha256", "portable_sha256")
    )
    phases = record["phases"]
    assert set(phases) == set(run.PHASES)
    reopened = phases["reopen"]
    assert reopened["current"] == "ready_to_test" and reopened["blocked"] == 0
    assert reopened["refusals"] == {
        reason: [pins["replication"]["finding"]]
        for reason in (
            "expired",
            "purpose",
            "destination",
            "revision",
            "disconnected",
            "wrong_key",
            "replay",
        )
    }
    for phase, remaining, blocked in [("withdraw", ["replication"], 2), ("revoke", [], 3)]:
        item = phases[phase]
        assert item["available"] == remaining and item["blocked"] == blocked
        assert item["current"] == "stale" and item["history"]["state"] == item["current"]
        assert item["sandbox"] == "direct" and item["sandbox_fees"] == 12000
        history = item["history"]
        assert history["before"] == phases["investigate"]["review"]
        assert history["before"] != history["after"]
        assert history["status"] == "improved"
        assert history["assessment"] == reopened["history"]["assessment"]
    for key in ("verification_key", "signature", "nonce", "proof", "records", "pairs"):
        assert f'"{key}"' not in json.dumps(record)


def test_installation_guard_rejects_one_prefix_or_an_unreviewed_inventory(monkeypatch) -> None:
    info = _read("build-v1.json")["installed"]
    responses = iter([["same", info], ["same", info], ["other", {**info, "distributions": "x"}]])
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: json.dumps(next(responses)))
    with pytest.raises(ValueError, match="independent"):
        run.installed(Path("producer"), Path("recipient"), Path("wheel"))
    with pytest.raises(ValueError, match="inventory"):
        run.installed(Path("producer"), Path("recipient"), Path("wheel"))


@pytest.mark.slow
def test_cold_transfer_reproduces_the_installed_decisions_from_another_directory(tmp_path) -> None:
    (tmp_path / "librsi.py").write_text("raise RuntimeError('untrusted working directory')")
    output = subprocess.check_output(
        [sys.executable, "-IB", HERE / "run.py"], cwd=tmp_path, timeout=420
    )
    result = json.loads(output)
    # Developer mode must never claim two approved installations.
    assert result == {**_read("installed-v1.json"), "installed": {}}
