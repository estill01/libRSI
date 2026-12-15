"""Check the distinct histories of the failed build, upgrade and latest installed jobs."""

from __future__ import annotations

import gzip
import json
from hashlib import sha256
from typing import Any

import pytest

from docs.implementation.audit import candidate, pilot_upgrade, wheel_checks
from librsi.tuning import TrialTiming

WORK = candidate.HERE
DATA = WORK / "evidence"
ACCEPTED = candidate.TARGETS["2eea04e"]
ATTEMPT = candidate.TARGETS["54fa99a"]


def _receipt(name: str, pin: str) -> dict[str, Any]:
    path = DATA / name
    assert candidate.sha(path) == pin
    return json.loads(path.read_bytes(), object_pairs_hook=wheel_checks.observe.unique)


def test_new_attempt_retains_all_cases_and_prices_both_stopping_decisions() -> None:
    raw = gzip.decompress((DATA / "rejected-54fa99a.json.gz").read_bytes())
    assert (
        sha256(raw).hexdigest()
        == "ada640bda942291d37518782920ace234d161df9253d604d1fbd01495e49e624"
    )
    rejected = json.loads(raw, object_pairs_hook=wheel_checks.observe.unique)
    earlier, fixtures = wheel_checks.manifest(WORK / "precheck-selection.json")
    assert rejected["collected"] == earlier and len(earlier) == 37 and rejected["exit"] == 1
    assert rejected["revision"] == ATTEMPT.revision
    assert rejected["selection"] == candidate.sha(WORK / "precheck-selection.json")
    failed = {
        k
        for k, phases in rejected["tests"].items()
        if any(p["outcome"] != "passed" for p in phases)
    }
    assert failed == {earlier[3], earlier[28]}
    assert all(k in (DATA / "failed-54fa99a.txt").read_text() for k in failed)
    current = _receipt(
        "installed-2eea04e.json", "eae3ec074b284cd5e49b9a4aedbc843f3f5767a633e882dea8662a6a8b54ee40"
    )
    wheel_checks.validate(current, ACCEPTED, WORK / "consumer-selection.json")
    assert wheel_checks.manifest(WORK / "consumer-selection.json")[1] == fixtures
    assert set(current["collected"]) - set(earlier) == {
        "tests/test_tuning_batch_plan.py::test_costlier_candidate_stops_before_qualification_and_has_no_full_timing"
    }
    assert set(earlier) <= current["tests"].keys()
    assert rejected["inputs"].keys() == current["inputs"].keys()
    changed = {p for p, h in rejected["inputs"].items() if current["inputs"][p] != h}
    assert changed == {k.partition("::")[0] for k in failed}
    assert candidate.reviewed(ATTEMPT)["inputs"] == candidate.reviewed(ACCEPTED)["inputs"]


def test_legacy_receipt_replayed_with_no_authority_on_either_installation() -> None:
    for build, pin in [
        (ATTEMPT, "caf6c371396605726127155f832836d10ac1061d4296504c331ab184ef3d87ab"),
        (ACCEPTED, "b059b9a88ce2dbdd51ba5e1fcd1cfe8dea289c5cba02d6da2f5c5632bd9f2ff2"),
    ]:
        result = _receipt(f"pilot-upgrade-{build.revision[:7]}.json", pin)
        before, after = result["writer"], result["reader"]
        for target, record in [(candidate.PILOT, before), (build, after)]:
            assert record["revision"] == target.revision and record["archive"] == target.source
            assert record["wheel"] == target.digests[candidate.WHEEL]
            assert record["inputs"]["fixture"] == candidate.sha(
                candidate.ROOT / pilot_upgrade.FIXTURE
            )
            assert record["inputs"]["driver"] == candidate.sha(WORK / "pilot_upgrade.py")
            assert record["modules"] > 0 and record["python"] == "3.12.14"
        assert before["pilot"] == after["pilot"]
        assert before["implementations"] == after["implementations"]
        assert (
            before["callbacks"] == before["pilot"]["issued"] == before["pilot"]["confirmed"] == 16
        )
        assert after["callbacks"] == 0 and after["review"] == [pilot_upgrade.HOLD]
        assert after["direct"].keys() == set(pilot_upgrade.MEMBERS)
        assert all(
            pilot_upgrade.HOLD in reason for reason in (*after["direct"].values(), after["resume"])
        )
        assert before["archived"] == after["archived"] == pilot_upgrade.archived()


@pytest.mark.parametrize(
    ("name", "pin"),
    [
        ("2eea04e", "98c6b574facf2d7eeaf752fe3622e81ec4b501a400ef74941a506b13c081917d"),
        ("b28c087", "1533ee23bb698bad6c4e2b4c12c4041d08f965dac1a4c580786c1a18e5fe1b62"),
    ],
    ids=["consumer", "activation"],
)
def test_installed_host_examples_use_the_reviewed_inputs_and_keep_the_incumbent(
    name: str, pin: str
) -> None:
    target = candidate.TARGETS[name]
    obs = _receipt(f"consumers-{name}.json", pin)
    assert obs["revision"] == target.revision and obs["archive"] == target.source
    assert obs["wheel"] == target.digests[candidate.WHEEL] and obs["node"] == "v24.22.3"
    assert len(obs["scripts"]) == 5
    for name, h in obs["scripts"].items():
        assert candidate.sha(candidate.ROOT / name) == h
    assert set(obs["checks"]) == {"3.12.14", "3.13.5", "3.14.10"}
    for r in obs["checks"].values():
        check = r["installation"]
        assert check["verified_members"] == target.members == 393
        assert check["recommendation"] == "qualified" and len(check["backend_versions"]) == 10
        assert r["operation"] == dict(
            decision="qualified", choice={"merge": True}, calls=8.0, bytes_saved_per_log=84
        )
        assert r["schedule"]["decline"] and r["schedule"]["calls"] == 0
        assert (
            r["schedule"]["root"]
            == "ca88db0ff7add6cc0ee0c4bbbc2a9b648259433f14dc7140f874c11d136bb894"
        )
        job = r["freight"]
        timing = TrialTiming.from_dict(job["timing"])
        assert timing.complete and timing.calls == job["calls"] == 132
        assert timing.elapsed_ns <= job["elapsed_seconds"] * 1e9
        assert job["collected"] == {"run:summarize": 12, "run:top_charge": 12}
        assert job["selected"] == "run:summarize" and job["decision"] == "check in use"
        assert job["suggested"] == {"method": "index"} and job["active"] == {"method": "scan"}
        for name, setting, calls in [
            ("baseline", "single", 144),
            ("setting", None, 0),
            ("function", "sort", 216),
        ]:
            fixed = r[name]
            assert fixed["control"] == name and set(fixed["operations"]) == job["collected"].keys()
            assert fixed["state"] == ("checked" if calls else "already-available")
            assert fixed["followup_calls"] == calls and fixed["accepted"] is (name == "baseline")
            assert fixed["reviewed"] == ({"chooser": setting} if setting else None)
            assert not fixed["deployment_authorized"] and fixed["active"] == {"chooser": "sort"}
