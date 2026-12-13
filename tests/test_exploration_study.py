"""Registered comparisons of delayed gains and spending after true exhaustion."""

from __future__ import annotations

import json
from collections import Counter
from copy import deepcopy
from functools import partial

import pytest

from benchmarks import exploration as study
from librsi.experimental import paired_power


def test_exploration_design(tmp_path, monkeypatch):
    assert study.PLAN["analysis"]["seed_count"] == 224
    counts = Counter(family for family, _ in study.block_keys())
    assert counts == {"late": 16, **dict.fromkeys(study.HELD["families"], 224)}
    assert len(set(study.block_keys())) == 16 + 6 * 224
    assert study.COUNT == study.previous.SLOTS == 14
    assert study.PLAN["evidence"]["cases"] == study.previous.CASES == 32
    assert study.LIMITS["cap"] == study.previous.CAP == 100
    assert study.LIMITS["audit"] == study.previous.AUDIT == 10
    assert study.HELD["seeds"][0] > study.PLAN["historical"]["seeds"][1]
    assert study.ARMS == ("plateau", "budget", "ordered", "explore")
    assert study._policy("plateau").exploration is None
    assert study._policy("ordered") == study._policy("explore")
    probe = study._policy("explore").exploration
    assert probe is not None and probe.max_probes == 2 and probe.reserve == 16
    monkeypatch.setattr(study, "DEFAULT", tmp_path)
    (tmp_path / "design.json").write_text("{}")
    with pytest.raises(ValueError, match="registration"):
        study.design()


def test_exploration_power():
    # Two prespecified comparisons, independent of the realized outcomes.
    design = study.PLAN["analysis"]
    n = design["seed_count"]
    alpha = design["per_primary_alpha"]
    assert alpha * len(design["primary"]) == design["familywise_alpha"]
    assert study.power(n, 0.10, 0.20, alpha) == pytest.approx(0.85835, abs=1e-5)
    assert paired_power(n, effect=4, sd=16, alpha=alpha) > 0.93
    assert study._two_tails(0, 0) == 1
    assert study._two_tails(8, 0) == 2 / 256


@pytest.mark.slow
def test_retained_exploration():
    summary = study.check()
    assert summary["runs"] == 5440
    assert summary["families"]["late"]["plateau"]["premature"] == 16
    assert summary["design_sha256"] == study.DESIGN
    for row in summary["primary"].values():
        assert row["n"] == row["wins"] + row["losses"] + row["ties"] == 224
        assert row["alpha"] == 0.025 and row["lower"] <= row["mean"] <= row["upper"]
    for name, family in summary["families"].items():
        for arm, result in family.items():
            assert result["runs"] == (16 if name == "late" else 224)
            means = result["means"]
            assert 0 <= means["exhausted_spend"] <= means["cost"] - study.AUDIT
            assert 0 <= means["failed_spend"] <= means["cost"] - study.AUDIT
            assert means["cost"] <= means["cost_to_audit_or_cap"] <= study.CAP
            assert means["audited"] <= means["hit"]
            assert result["rescues"] <= result["gained_targets"] <= result["audited"]
            assert means["probe_cost"] <= (0 if arm in ("plateau", "budget") else 16)
            if name == "null":
                assert means["exhausted_spend"] == pytest.approx(means["cost"] - study.AUDIT)
    for factor in ("order", "price", "first_affected", "extent", "jump"):
        rows = [v for k, v in summary["delayed_breakdown"].items() if k.startswith(factor + "=")]
        assert sum(r["explore"]["runs"] for r in rows) == 224


def test_exploration_accounting():
    # This smoke seed is excluded from the study. Observe all four policies
    # on preassigned data and check matching before and after any reordering.
    problem = study.Scenario("exhausted", 99999)
    block = study.run_block((problem.family, problem.seed))
    arms = block["arms"]
    ordered = [s["x"] for s in arms["budget"]["attempts"]]
    signals: dict[int, tuple[float | None, bool]] = {}
    for name, row in arms.items():
        totals = study.score(problem, name, row)
        assert totals["cost"] == sum(step["cost"] for step in row["attempts"]) + study.AUDIT
        if name in {"ordered", "plateau"}:
            ids = [step["x"] for step in row["attempts"]]
            assert ids == ordered[: len(ids)]
        for step in row["attempts"]:
            x = step["x"]
            signal = step["development"], step["failed"]
            assert signals.setdefault(x, signal) == signal
            if step["direct"]:
                assert step["direct"] == problem.panel(x, step["previous"])
        assert row["audit"]["cohort"] == "audit"
        assert (
            row["audit"]["sample_root"]
            == problem.panel(row["audit"]["x"], 0, audit=True)["sample_root"]
        )
    check = partial(study.score, problem, "explore")
    for field, value, error in (
        ("cost", 0, "invoice"),
        ("seal", "forged", "seal"),
        ("incumbent", -1, "retention"),
    ):
        changed = deepcopy(arms["explore"])
        changed["attempts"][0][field] = value
        with pytest.raises(ValueError, match=error):
            check(changed)
    changed = deepcopy(arms["explore"])
    changed["audit"]["cost"] = 0
    with pytest.raises(ValueError, match="audit"):
        check(changed)


@pytest.mark.slow
def test_paired_exploration_replay(tmp_path, monkeypatch):
    # Full replay is also available as a release command. Exercise every
    # family here with just two matched blocks to keep regression costs small.
    selected = tuple(key for key in study.block_keys() if key[1] in {1, 2, 1001, 1002})
    monkeypatch.setattr(study, "block_keys", lambda: iter(selected))
    report = study.write(tmp_path)
    assert report["runs"] == 56
    assert study.check(tmp_path, replay=True) == report
    blocks = list(study._records(tmp_path / study.TRIALS))
    blocks[0]["arms"]["explore"]["audit"]["gain"] += 1
    with pytest.raises(ValueError, match="drift"):
        study.summarize(blocks, replay=True)
    del blocks[0]["arms"]["explore"]
    with pytest.raises(ValueError, match="matching"):
        study.summarize(blocks)
    altered = {**report, "runs": 0}
    (tmp_path / "summary.json").write_text(json.dumps(altered))
    with pytest.raises(ValueError, match="summary"):
        study.check(tmp_path)
    (tmp_path / study.TRIALS).write_bytes(b"changed archive")
    with pytest.raises(ValueError, match="digest"):
        study.check(tmp_path)
