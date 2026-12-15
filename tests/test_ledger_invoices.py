"""Named integer amounts and spendable headroom must survive owner recovery."""

from __future__ import annotations

import json
from decimal import Inexact, Rounded, localcontext

import pytest

from librsi.identity import digest
from librsi.resources import Budget, BudgetExceeded, Cancelled, Ledger


@pytest.mark.parametrize("units", [2**53 + 1, 2**53 + 3, 10**25 + 99])
def test_named_charges_round_trip_without_hiding_a_unit_or_billing_twice(units):
    bill = dict(compute_units=units, memory_mb=units, cost_usd=units, evaluations=1)
    owner = Ledger(Budget(evaluations=2, compute_units=units + 1))
    assert owner.child("original").charge(operation_id="once", **bill)
    doc = json.loads(json.dumps(owner.checkpoint(), allow_nan=False))
    for key, value in bill.items():
        assert doc["body"]["operations"]["once"][key] == value
        assert owner.usage[key] == value
    after = Ledger.resume(doc)
    assert not after.child("different").charge(operation_id="once", **bill)
    assert after.child("different").usage["evaluations"] == 0
    assert after.child("original").usage["compute_units"] == units
    with pytest.raises(ValueError, match="conflicting"):
        after.charge(operation_id="once", **dict(bill, compute_units=units - 1))
    after.charge(compute_units=1, operation_id="last")
    final = Ledger.resume(after.checkpoint())
    assert final.remaining_compute_units == 0
    assert final.usage["compute_units"] == units + 1
    with pytest.raises(BudgetExceeded):
        final.charge(compute_units=1)


def test_metered_overrun_remains_stopped_and_deduplicated_after_owner_recovery():
    cap = 2**53
    tree = Ledger(Budget(compute_units=cap))
    with pytest.raises(BudgetExceeded, match="actual"):
        tree.child("worker").account_usage(operation_id="late", compute_units=cap + 1)
    restored = Ledger.resume(json.loads(json.dumps(tree.checkpoint())))
    with pytest.raises(Cancelled):
        restored.child("another").check()
    assert not restored.account_usage(operation_id="late", compute_units=cap + 1)
    assert restored.usage["compute_units"] == cap + 1


def test_spendable_remainder_never_rounds_past_a_parent_limit():
    parent = Ledger(Budget(compute_units=2**53 + 3, max_cost_usd=1))
    child = parent.child("trial")
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = context.traps[Rounded] = True
        parent.charge(cost_usd=1e-25)
        cost = child.remaining_cost_usd
        units = child.remaining_compute_units
        assert units == 2**53 + 3 and cost is not None and 0.99 < cost < 1
        child.charge(cost_usd=cost, compute_units=units)
        assert parent.remaining_compute_units == 0
        with pytest.raises(BudgetExceeded):
            parent.charge(compute_units=1)


def test_recovery_requires_every_meter_even_with_a_fresh_digest():
    owner = Ledger(Budget())
    owner.charge(operation_id="a", evaluations=1)
    for entry in ("invoice", "total"):
        doc = owner.checkpoint()
        if entry == "invoice":
            del doc["body"]["operations"]["a"]["evaluations"]
        else:
            doc["body"]["nodes"][0]["usage"]["evaluations"] = True
        doc["digest"] = digest(doc["body"])
        with pytest.raises(ValueError):
            Ledger.resume(doc)
