"""Recalculate serving losses, timing history and all-in decisions from local receipts."""

from __future__ import annotations

from hashlib import sha256

import pytest

from docs.implementation.audit.freight import score
from examples.freight import run as app


def test_preserved_workflow_prices_misses_and_direct_comparison() -> None:
    assert (
        sha256(score.SAVED.read_bytes()).hexdigest()
        == "d1366a82c83f9d6cdfa578cd0d14c562a31f5fafa4657e684c9a7f825bd6df65"
    )
    records = score.reconcile(score.load())
    overall = score.summarize(records)
    assert (len(records), overall["calls"], overall["matched"]) == (48, 6336, 36)
    assert overall["improved_quotes"] == 36
    assert overall["matched_abs_error_ms"] == [69.848, 4.027]
    assert overall["total_investigation_seconds"] == [26.533739, 19.075902]
    assert overall["net_seconds"] == dict(
        net_direct=209.110255,
        reference_static=180.769627,
        learning_static=185.267345,
        reference_batch=113.676977,
        learning_batch=118.840294,
    )
    missed = [row for row in records if not row["take"] and row["approved"]]
    assert len(missed) == 9
    assert sum(row["reference_batch"] > 0 for row in missed) == 1
    assert sum(row["reference_static"] > 0 for row in missed) == 7
    assert overall["batch_wins"] == 6 and overall["beats_direct"] == 0
    charge = [r for r in records if r["operation"] == "top_charge" and r["uses"] == 240000]
    assert len(charge) == 6 and all(r["learning_static"] > 0 > r["learning_batch"] for r in charge)


def test_an_absent_dispatch_or_unearned_learning_record_cannot_be_replayed() -> None:
    data = score.load()
    start = data["workers"][0]
    start["total_ns"] -= 1
    with pytest.raises(ValueError, match="unsettled"):
        score.reconcile(data)
    start["total_ns"] += 1
    first, _, held, later = start["rows"]
    assert held["learned"]["selected"] is None
    # Add an otherwise valid timing obtained only through the laboratory arm.
    old = [row["timing"] for row in (first, start["rows"][1], held)]
    with pytest.raises(ValueError, match="unearned"):
        score.pricing(later, "learned", old)
    later["service"]["groups"][0]["batch"] = 0
    with pytest.raises(ValueError, match="service"):
        score.reconcile(data)


def test_the_sql_oracle_checks_order_corrections_ties_and_negative_charges() -> None:
    jobs: list[app.Shipment] = [
        (8001, [(9, 3), (3, 8), (9, -4), (3, 0)], [-8, -2, -2]),
        (8002, [(4, 0), (2, 3), (7, 4)], [10, 5, 12, 12]),
    ]
    items, fees = app.witnesses(jobs)
    assert list(items[0].expected.items()) == [(9, -1), (3, 8)]
    assert list(items[1].expected.items()) == [(4, 0), (2, 3), (7, 4)]
    assert [x.expected for x in fees] == [-2, 12]
    for order, amount, charge in zip(jobs, items, fees, strict=True):
        i, rows, values = order
        for actual in (app.summarize(i, rows), app.summarize(i, rows, method="index")):
            assert list(actual.items()) == list(amount.expected.items())
        assert (
            app.top_charge(i, values)
            == charge.expected
            == app.top_charge(i, values, chooser="single")
        )
