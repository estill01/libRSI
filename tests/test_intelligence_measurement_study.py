"""Independently recompute the economic findings from the frozen choices."""

import json
import runpy
from pathlib import Path

import pytest

HERE = (
    Path(__file__).resolve().parents[1] / "docs/implementation/operations/intelligence/measurement"
)


def test_reader_preserves_unobserved_expense_and_the_adverse_result():
    audit = runpy.run_path(str(HERE / "audit.py"))
    rows = json.loads((HERE / "choices-v1.json").read_bytes())
    report = audit["analyze"](rows)
    assert report == json.loads((HERE / "results-v1.json").read_bytes())
    assert not report["passed"] and not report["deployed"]
    assert report["field_effect"] == "unmeasured" and report["basis"] == "generated"
    for study in report["windows"].values():
        best = study["best_control"]
        arm = study["arms"]["adaptive"]
        assert arm["outcomes"] == 122 and arm["unavailable"] == 6
        assert arm["failed"] > 0 and arm["unobserved_cost"] > 0
        assert arm["net"] > study["arms"][best]["net"]
        assert arm["severe"] > study["arms"]["direct"]["severe"]
        assert study["adaptive_minus"][best]["paired_range"][0] < 0
        assert study["adaptive_minus"][best]["missing_range"][0] < 0
        assert not study["passes"]


def test_price_for_a_trial_with_no_affordable_followup_has_zero_gross_value():
    scope = runpy.run_path(str(HERE / "study.py"))
    # In this family the lab charges nine and a fallback costs at least four.
    t = scope["C"].Terms(33)
    row = scope["forecast"](t)
    assert t.price == 9 and t.cash == 12 and not row["sponsor"]
    assert set(row["rules"]["lab"].values()) == {"stop"}
    assert row["estimates"]["lab"] == -(t.price + 2 * t.rate)
    assert "lab" not in row["rank"]


@pytest.mark.parametrize("error", ["worker", "sponsor", "estimate", "reply", "rank", "case"])
def test_independent_reader_rejects_edited_price_authority_order_and_response(error):
    audit = runpy.run_path(str(HERE / "audit.py"))
    rows = json.loads((HERE / "choices-v1.json").read_bytes())
    row = rows[0]
    if error in ("worker", "sponsor"):
        row[error] = not row[error]
    elif error == "estimate":
        row["estimates"]["lab"] += 1
    elif error == "reply":
        row["rules"]["test"]["head"] = "unknown"
    elif error == "rank":
        row["rank"].append("stop")
    else:
        rows.pop()
    with pytest.raises(AssertionError):
        audit["analyze"](rows)
