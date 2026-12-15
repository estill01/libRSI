"""Pilot fixtures only. Registered seeds belong to the separately frozen campaign."""

import gzip
import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from benchmarks.ablations import __main__ as campaign
from benchmarks.ablations.check import audit, summarize
from benchmarks.ablations.study import run_arm
from benchmarks.ablations.work import ARMS, CELLS, SEARCH, SIZE, STAGES, batches, reserve

PILOT = ("fixture-a", "fixture-b")


def test_answer_change_cannot_disguise_repeated_inputs() -> None:
    assert set(PILOT).isdisjoint(campaign.LABELS)
    data = batches("quadratic", PILOT[0])
    assert list(data) == list(STAGES)
    assert len(reserve("quadratic", data)[1]) == 5
    data["novel"][0] = [*data["development"][0][:-1], -1]
    with pytest.raises(ValueError, match="overlap"):
        reserve("quadratic", data)


@pytest.mark.parametrize("cell", SEARCH)
def test_last_search_slot_is_replaceable_and_fully_priced(cell: str) -> None:
    off, on, mask = [run_arm(cell, PILOT[0], a) for a in ARMS]
    assert on["setup"] == mask["setup"] and on["setup"]["compute_units"] >= 1
    assert off["setup"]["compute_units"] == 0
    assert on["log"]["acquired"] == mask["log"]["acquired"]
    assert off["trace"] == mask["trace"]
    assert audit(off) == audit(mask)
    audit(on)
    if cell == "constraint":
        assert on["log"]["warm"] == 0
        candidate = on["candidate"]
        assert candidate["x"] + 2 * candidate["y"] == 48
    else:
        assert on["trace"][:9] == off["trace"][:9] and len(on["trace"]) == 10
        if cell == "hybrid":
            assert on["log"]["program"]["expression"]
        if cell == "polynomial":
            assert on["log"]["fit"] == 72 and on["log"]["optimizer"] > 0


@pytest.mark.parametrize("cell", ("rewrite", "reduction", "proxy"))
def test_acquisition_cannot_leak_to_the_masked_decision(cell: str) -> None:
    off, on, mask = [run_arm(cell, PILOT[0], a) for a in ARMS]
    assert off["trace"] == mask["trace"]
    assert off["assessments"] == mask["assessments"]
    assert audit(off) == audit(mask)
    audit(on)
    assert on["log"] == mask["log"] and on["setup"] == mask["setup"]
    if cell == "rewrite":
        assert len(off["trace"]) == 1 and len(on["trace"]) == 2
        assert on["accepted"] and not off["accepted"]
    elif cell == "reduction":
        assert on["log"]["status"] == "verified"
        assert len(off["trace"]) == len(on["trace"]) == 7
        assert len({t["config"]["x"] for t in on["trace"]}) == 7
        assert on["proposals"]["compute_units"] == 9 < off["proposals"]["compute_units"]
    else:
        assert len(on["log"]["roots"]) == 3 and on["setup"]["compute_units"] == 96
        assert on["log"]["status"] in {"qualified", "qualification-failed"}
        assert on["log"]["qualified"] == 2
        assert off["candidate"]["name"] == "legacy"


def test_solver_veto_protects_against_an_unseen_failure_with_a_real_opportunity_cost() -> None:
    cells = ("proof-safe", "proof-hole")
    rows = [
        run_arm(cell, label, arm)
        for cell in cells
        for i, label in enumerate(PILOT)
        for arm in ARMS[i:] + ARMS[:i]
    ]
    result = summarize(rows, PILOT, cells)
    assert set(SEARCH).union(cells, ("reduction", "rewrite", "proxy")) == set(CELLS)
    safe = result["proof-safe"]
    assert safe["ordinary"]["paired"]["ties"] == 2 and safe["ordinary"]["priced"] < 0
    off, on, mask = rows[6:9]
    assert off["trace"] == on["trace"] == mask["trace"]
    assert off["assessments"] == on["assessments"] == mask["assessments"]
    assert off["accepted"] and not on["accepted"] and mask["accepted"]
    assert on["log"]["status"] == "counterexample" and on["log"]["witness"]
    assert on["assessments"]["novel"][1]["errors"] == [0]
    hazard = result["proof-hole"]
    assert hazard["novel"]["failures"] == {"on": 0, "off": 2, "masked": 2}
    assert hazard["ordinary"]["paired"]["mean"] < 0 < hazard["novel"]["paired"]["mean"]
    assert hazard["novel"]["paired"]["alpha"] == 0.05 / 20
    assert hazard["novel"]["paired"]["n"] == 2
    assert len(on["assessments"]["novel"][0]["scores"]) == SIZE
    with pytest.raises(ValueError, match="roster"):
        summarize(rows[:-1], PILOT, cells)
    with pytest.raises(ValueError, match="roster"):
        summarize([*rows[:-1], rows[0]], PILOT, cells)


def test_replay_rejects_false_scores_costs_exposures_decisions_and_proof_metadata() -> None:
    row = run_arm("proof-hole", PILOT[0], "on")
    audit(row, replay=True)
    forged = deepcopy(row)
    forged["assessments"]["novel"][1]["scores"][0] = 1.0
    with pytest.raises(ValueError, match="case result"):
        audit(forged)
    with pytest.raises(ValueError, match="total bill"):
        audit({**row, "usage": {**row["usage"], "evaluations": 1}})
    with pytest.raises(ValueError, match="exposure"):
        audit({**row, "evidence": "0" * 64})
    with pytest.raises(ValueError, match="retention"):
        audit({**row, "retained": row["candidate"]})
    with pytest.raises(ValueError, match="replay"):
        audit({**row, "log": {**row["log"], "proof": "0" * 64}}, replay=True)


def test_small_archive_replays_and_cannot_be_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "pilot.json.gz"
    monkeypatch.setattr(campaign, "LABELS", PILOT)
    monkeypatch.setattr(campaign, "CELLS", ("proof-safe",))
    monkeypatch.setattr(sys, "argv", ["pilot", "--output", str(path)])
    campaign.main()
    with pytest.raises(FileExistsError):
        campaign.main()
    monkeypatch.setattr(sys, "argv", ["pilot", "--check", str(path)])
    campaign.main()
    raw = json.loads(gzip.decompress(path.read_bytes()))
    raw["summary"]["proof-safe"]["ordinary"]["paired"]["mean"] = 1
    with pytest.raises(ValueError, match="summary"):
        campaign.check(raw)
