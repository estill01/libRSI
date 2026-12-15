"""Exercise the registered method on stores outside the experimental panels."""

from __future__ import annotations

import hashlib
import json

import pytest

from examples.stockroom.compare import Inventory
from librsi.tuning import TrialEstimate, prioritize


def test_registered_operation_respects_reference_order_control_and_protected_calls() -> None:
    host = Inventory()
    cases = host.panel("fixture", 65000, 1, (1, 1, 1, 2, 3, 8))
    assert len({host.requests[65000, i][2][0] for i in range(3)}) == 3
    for cutoff in (0, 1, 3, 4):
        for case in cases:
            request = json.dumps(
                dict(
                    schema="librsi.operation/v1",
                    operation="stockroom.availability",
                    version=host.version,
                    input=case.value,
                    config={"cutoff": cutoff},
                )
            ).encode()
            reply = json.loads(host.invoke(request))
            assert reply["request_sha256"] == hashlib.sha256(request).hexdigest()
            assert reply["output"] == case.expected
        work = host.work["fixture", cutoff]
        assert work.calls == work.scans + work.indexes == 6 and work.errors == 0
        assert work.protected == 3 and work.protected_indexes == (3 if cutoff == 1 else 0)
        assert work.indexes == {0: 0, 1: 6, 3: 2, 4: 1}[cutoff]
    with pytest.raises(ValueError, match="different stores"):
        host.panel("leak", 65000, 1)


def test_host_version_withdraws_registered_method_before_any_experimental_callback() -> None:
    host = Inventory()
    observed = host.observe(host.panel("activity", 66000, 2, (1, 8)))
    trial = host.plan(
        host.panel("development", 66100, 2, (1, 8)),
        host.panel("qualification", 66200, 2, (1, 8)),
        {
            "mixed": host.panel("mixed", 66300, 2, (1, 8)),
            "small": host.panel("small", 66400, 2, (1, 2)),
        },
    )
    assert trial.available and trial.plan["maximum_calls"] == 204
    operation = "stockroom.availability"
    estimate = TrialEstimate(trial, next_cost=0)
    denied = prioritize(observed, [estimate], target=operation, permitted=(), available=0)
    candidate = denied.summary()["candidates"][0]
    assert candidate["source"] == "operation" and candidate["decision"] == "not-permitted"
    authorized = prioritize(
        observed, [estimate], target=operation, permitted=[operation], available=0
    )
    assert authorized.investigation
    host.version = "new-operation-build"
    with pytest.raises(ValueError, match="version changed"):
        authorized.run()
    assert list(host.work) == [("activity", 0)] and host.work["activity", 0].calls == 4
