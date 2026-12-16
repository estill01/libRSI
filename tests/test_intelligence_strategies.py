"""Frozen inputs and failure cases for the matched metered acquisition study."""

from __future__ import annotations

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from docs.implementation.operations.intelligence.strategies import proposal, verify
from librsi import ReasoningResult
from librsi.reasoning.prompt import reasoning_prompt

HERE = Path(verify.__file__).parent


def _response(cutoffs: list, **extra: object) -> ReasoningResult:
    return ReasoningResult.propose(
        request=proposal.request(verify.inputs()),
        content={
            "interventions": [
                {
                    "kind": "cutoffs",
                    "specification": {"forwarded": cutoffs, **extra},
                    "rationale": {},
                    "expected_effects": {},
                }
            ],
        },
    )


def test_model_can_propose_only_an_ordered_menu_projection() -> None:
    design = verify.inputs()
    frozen = json.loads((HERE / "model-v1.json").read_bytes())
    prompt = reasoning_prompt(proposal.request(design))
    assert sha256(prompt.encode()).hexdigest() == frozen["prompt_sha256"]
    assert all(k not in prompt for k in ("later_shift", "fallback_model", "biases", design["seed"]))
    assert frozen["source"] == "predeclared-stand-in"
    valid = [520, 600, 720]
    assert proposal.project(design, _response(valid)) == valid
    for response in (
        _response([True, 600, 720]),
        _response([520, 600]),
        _response([520, 600.0, 720]),
        _response([520, 530, 720]),
        _response(valid, approved=True),
    ):
        with pytest.raises(ValueError):
            proposal.project(design, response)


def test_standard_library_rebuilds_all_costs_decisions_and_receipts() -> None:
    design = verify.inputs()
    raw = (HERE / "ledger-v1.jsonl").read_bytes()
    entries = verify.verify(raw, design)
    assert len(entries) == 60 + 48 * 6
    report = verify.summarize(design, entries)
    assert json.loads((HERE / "summary-v1.json").read_bytes()) == report
    assert report["ledger_sha256"] == sha256(raw).hexdigest()
    assert report["field_effect"] == "unmeasured"
    training = report["training"]
    assert training["expense"] == 1_285_800
    assert {r["training"] for r in entries if r["arm"] == "automatic"} == {training["root"]}
    windows = report["windows"]
    for arm, result in windows["both"].items():
        assert result["net"] == result["gross"] - result["expense"]
        assert result["net"] == sum(windows[phase][arm]["net"] for phase in ("assessment", "later"))
        assert result["missed"] + result["net"] == 4_968_220
    assert windows["both"]["automatic"]["net"] == 3_702_000 - training["expense"]
    assert windows["both"]["delegate"]["net"] == 3_755_360
    assert report["automatic_minus"]["delegate"]["total"] == -1_339_160
    assert report["automatic_minus"]["stop"]["low"] == 17_205.83


def test_protected_cases_keep_exclusions_stops_and_losses() -> None:
    ledger = [json.loads(line) for line in (HERE / "ledger-v1.jsonl").read_bytes().splitlines()]
    protected = [r for r in ledger if not r["task"].startswith("development/")]
    assert all("episode" not in r for r in protected)
    for row in protected:
        if row["task"].endswith("/4"):
            assert row["choice"] not in {"delegate", "model"}
        if row["choice"] == "stop":
            assert row["cash"] == row["delay_cost"] == row["evaluations"] == row["net"] == 0
        if row["status"] in ("cost_veto", "quality_veto"):
            assert not row["outcome"] and row["net"] < 0 and row["implementation"] == 0
        if row["status"] == "withheld":
            assert row["fee"] and row["net"] < 0 and not row["verification"]
    breach = next(
        r for r in protected if r["arm"] == "automatic" and r["task"] == "assessment/570/7"
    )
    assert breach["choice"] == "compute" and min(breach["verify"]) >= 950
    assert min(breach["outcome"]) == 949 and breach["gross"] == -40_000
    assert breach["net"] == -40_000 - 800 - 200 - 3000 - 5000 - 128 * 100


def test_reader_rejects_rewriting_evidence_or_assignments() -> None:
    design = verify.inputs()
    lines = (HERE / "ledger-v1.jsonl").read_bytes().splitlines(keepends=True)
    for value in (b"".join(lines[1:]), b"".join(lines[::-1]), b"".join([*lines, lines[-1]])):
        with pytest.raises(ValueError):
            verify.verify(value, design)
    for i, key, replacement in (
        (0, "episode", "a" * 64),
        (0, "cash", True),
        (2, "gross", 0),
        (59, "probes", []),
        (60, "choice", "stop"),
        (65, "training", None),
        (65, "quotes", {}),
        (65, "selection", "b" * 64),
        (65, "outcome", []),
    ):
        updated = lines.copy()
        row = json.loads(updated[i])
        assert row[key] != replacement
        row[key] = replacement
        updated[i] = json.dumps(row, sort_keys=True, separators=(",", ":")).encode() + b"\n"
        with pytest.raises(ValueError, match="disagrees"):
            verify.verify(b"".join(updated), design)


@pytest.mark.slow
def test_replay_all_routes_on_isolated_interpreter(tmp_path: Path) -> None:
    actual = subprocess.run(
        [sys.executable, "-IB", str(HERE / "study.py")],
        cwd=tmp_path,
        capture_output=True,
        timeout=120,
        check=True,
    )
    assert actual.stdout == (HERE / "ledger-v1.jsonl").read_bytes()
    checked = subprocess.run(
        [sys.executable, "-ISB", str(HERE / "verify.py")],
        cwd=tmp_path,
        capture_output=True,
        timeout=30,
        check=True,
    )
    assert checked.stdout == (HERE / "summary-v1.json").read_bytes()
