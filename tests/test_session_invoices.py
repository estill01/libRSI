"""Charge measured work at the receipt boundary, even if later scoring fails."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.resources import BudgetExceeded, Ledger
from librsi.sessions import Batch, Request, Sessions
from tests.test_session_routes import _host


@pytest.mark.parametrize(
    ("first", "second", "expected", "status"),
    [
        (9, 2, 9, "cancelled"),  # The control alone exceeded the $8 reservation.
        (1, 8, 9, "cancelled"),  # Bad observations cannot hide an overrun.
        (1, 2, 3, "completed"),  # Nor justify charging an unspent balance.
    ],
)
def test_record_invoices_before_validation(
    tmp_path: Path, first: float, second: float, expected: float, status: str
) -> None:
    calls = []

    def measure(config, cohort):
        calls.append(config["variant"])
        if config["variant"] == 0:
            return Batch([{"quality": 0.8}], actual={"dollars": first})
        return Batch([], actual={"dollars": second})

    host = replace(_host((0.8, 0.9)), evaluate=measure)
    with Sessions(tmp_path, host) as session:
        result = session.start("invoiced", Request())
        assert result["status"] == status and result["recommended"] is None
        assert result["spent"]["dollars"] == expected
        (receipt,) = result["receipts"]
        assert receipt["status"] == "failed" and receipt["actual"]["dollars"] == expected
        assert session.start("invoiced", Request()) == result
    assert calls == ([0] if first > 8 else [0, 1])


def test_itemized_nested_usage_is_inclusive_per_arm(tmp_path: Path) -> None:
    def measure(config, cohort, *, ledger: Ledger):
        if config["variant"] == 0:
            ledger.charge(cost_usd=1)
            return Batch([{"quality": 0.8}], actual={"dollars": 2})
        # Only six dollars remain, including the first arm's external costs.
        with pytest.raises(BudgetExceeded):
            ledger.charge(cost_usd=7)
        ledger.charge(cost_usd=3)
        # A second arm cannot net its underreported usage against the first.
        return Batch([{"quality": 0.7}], actual={"dollars": 0.5})

    with Sessions(tmp_path, replace(_host((0.8, 0.9)), evaluate=measure)) as session:
        result = session.start("nested", Request())
    assert result["spent"] == {"dollars": 5}
    assert result["receipts"][0]["status"] == "settled"


@pytest.mark.parametrize("kind", ["metadata", "observation", "baseline"])
def test_malformed_results_keep_real_invoices(tmp_path: Path, kind: str) -> None:
    calls = []

    def measure(config, cohort):
        calls.append(config["variant"])
        quality = 0.8 if config["variant"] == 0 else 0.9
        if kind == "baseline":
            quality = 1.1
        elif kind == "observation" and config["variant"]:
            quality = float("inf")
        return Batch(
            [{"quality": quality}],
            evidence={"bad": object()} if kind == "metadata" else {},
            actual={"dollars": 0.25},
        )

    with Sessions(tmp_path, replace(_host((0.8, 0.9)), evaluate=measure)) as session:
        result = session.start("bad", Request())
    assert result["receipts"][0]["status"] == "failed"
    assert calls == ([0] if kind == "baseline" else [0, 1])
    assert result["spent"]["dollars"] == len(calls) * 0.25


@pytest.mark.parametrize(
    "invoices",
    [
        ({"dollars": 0.5}, None),
        (None, {"dollars": 0.5}),
        ({"dollars": -1},),
        ({"dollars": float("nan")},),
        ({"tokens": 1.5},),
        (["invalid"],),
    ],
)
def test_unusable_invoices_require_reconciliation(
    tmp_path: Path, invoices: tuple[Any, ...]
) -> None:
    calls = []

    def measure(config, cohort):
        calls.append(config["variant"])
        return Batch([{"quality": 0.8}], actual=invoices[config["variant"]])

    host = replace(_host((0.8, 0.9)), evaluate=measure)
    with Sessions(tmp_path, host) as session:
        pending = session.start("unknown", Request())
        assert pending["reason"] == "pending_receipt" and pending["reserved"]["dollars"] == 8
    with Sessions(tmp_path, host) as session:
        assert session.start("unknown", Request())["reserved"]["dollars"] == 8
        session.reconcile("unknown", "search:0", {"dollars": 1})
        result = session.start("unknown", Request())
    assert result["spent"]["dollars"] == 1 and result["recommended"] is None
    assert len(calls) == len(invoices)


@pytest.mark.parametrize(("quality", "reason"), [(0.95, "infeasible"), (0, "unstable_baseline")])
def test_check_baseline_before_buying_candidate(
    tmp_path: Path, quality: float, reason: str
) -> None:
    calls = []

    def measure(config, cohort):
        calls.append(config["variant"])
        return Batch([{"quality": quality}], actual={"dollars": 0.3})

    with Sessions(tmp_path, replace(_host((0.8, 0.9)), evaluate=measure)) as session:
        result = session.start("baseline", Request())
    assert calls == [0] and result["reason"] == reason
    assert result["spent"]["dollars"] == 0.3


@pytest.mark.parametrize("revocation", ["cancel", "expire", "pause"])
def test_authority_is_rechecked_between_arms(tmp_path: Path, revocation: str) -> None:
    now = [1]
    calls = []

    def measure(config, cohort):
        calls.append(config["variant"])
        if revocation == "expire":
            now[0] = 11
        elif revocation == "pause":
            session.pause("authority")
        else:
            session.cancel("authority")
        return Batch([{"quality": 0.8}], actual={"dollars": 0.25})

    host = replace(_host((0.8, 0.9)), evaluate=measure, expires_at=10)
    with Sessions(tmp_path, host, clock=lambda: now[0]) as session:
        result = session.start("authority", Request())
    assert calls == [0]
    assert result["reason"] in {"expired", "cancelled", "user_pause"}
    assert result["spent"]["dollars"] == 0.25
    assert result["reserved"]["dollars"] == 0
    assert result["recommended"] is None


def test_lost_arm_response_after_an_itemized_control(tmp_path: Path) -> None:
    def measure(config, cohort):
        if config["variant"]:
            raise TimeoutError("provider did not return the second invoice")
        return Batch([{"quality": 0.8}], actual={"dollars": 0.25})

    with Sessions(tmp_path, replace(_host((0.8, 0.9)), evaluate=measure)) as session:
        pending = session.start("lost", Request())
        assert pending["reason"] == "pending_receipt"
        assert pending["spent"]["dollars"] == 0 and pending["reserved"]["dollars"] == 8
        session.reconcile("lost", "search:0", {"dollars": 1.25})
        assert session.start("lost", Request())["spent"]["dollars"] == 1.25


@pytest.mark.parametrize("failure", [TimeoutError, RuntimeError, KeyboardInterrupt])
def test_unfinished_invoice_preserves_prior_arms_and_nested_usage(
    tmp_path: Path, failure: type[BaseException]
) -> None:
    calls = []

    def measure(config, cohort, *, ledger: Ledger):
        calls.append(config["variant"])
        if config["variant"] == 0:
            ledger.charge(cost_usd=1)
            return Batch([{"quality": 0.8}], actual={"dollars": 6})
        # The control's inclusive invoice must already survive a lost worker here.
        held = session.store.receipt("x", "search:0")
        assert held is not None and held["minimum"] == {"dollars": 6}
        ledger.charge(cost_usd=1.5)
        raise failure()

    host = replace(_host((0.8, 0.9)), evaluate=measure)
    with Sessions(tmp_path, host) as session:
        if failure is KeyboardInterrupt:
            with pytest.raises(KeyboardInterrupt):
                session.start("x", Request())
        else:
            assert session.start("x", Request())["reason"] == "pending_receipt"
    with Sessions(tmp_path, host) as session:
        held = session.store.receipt("x", "search:0")
        assert held is not None and held["minimum"] == {"dollars": 7.5}
        with pytest.raises(ValueError, match="recorded dollars"):
            session.reconcile("x", "search:0", {"dollars": 7.49})
        interrupted = session.start("x", Request())
        assert interrupted["spent"] == {"dollars": 0} and interrupted["reserved"] == {"dollars": 8}
        assert interrupted["receipts"][0]["minimum"] == {"dollars": 7.5}
        session.reconcile("x", "search:0", {"dollars": 7.5})
        session.reconcile("x", "search:0", {"dollars": 7.5})
        final = session.start("x", Request())
        assert final["spent"] == {"dollars": 7.5}
        assert "minimum" not in final["receipts"][0]
        assert final["recommended"] is None and final["receipts"][0]["status"] == "failed"
    assert calls == [0, 1]


@pytest.mark.parametrize("failure", [TimeoutError, ConnectionError, None])
def test_first_paid_arm_requires_a_real_invoice(
    tmp_path: Path, failure: type[Exception] | None
) -> None:
    calls = []

    def measure(config, cohort, *, ledger: Ledger):
        calls.append(config["variant"])
        ledger.charge(cost_usd=2)
        if failure is not None:
            raise failure()
        return Batch([{"quality": 0.8}], actual={"tokens": 5})

    host = replace(_host((0.8, 0.9)), evaluate=measure)
    with Sessions(tmp_path, host) as session:
        pending = session.start("x", Request())
        assert pending["reason"] == "pending_receipt" and pending["reserved"] == {"dollars": 8}
        with pytest.raises(ValueError, match="explicit dollar"):
            session.reconcile("x", "search:0", {})
        with pytest.raises(ValueError, match="recorded dollars"):
            session.reconcile("x", "search:0", {"dollars": 0})
        session.reconcile("x", "search:0", {"dollars": 2})
        final = session.start("x", Request())
        assert final["spent"]["dollars"] == 2
        if failure is None:
            assert final["spent"]["tokens"] == 5
    assert calls == [0]


def test_malformed_meter_cannot_erase_a_valid_provider_charge(tmp_path: Path) -> None:
    def measure(config, cohort):
        return Batch([{"quality": 0.8}], actual={"dollars": 6, "tokens": 0.5})

    with Sessions(tmp_path, replace(_host((0.8, 0.9)), evaluate=measure)) as session:
        assert session.start("x", Request())["reason"] == "pending_receipt"
        with pytest.raises(ValueError, match="recorded dollars"):
            session.reconcile("x", "search:0", {"dollars": 5})
        session.reconcile("x", "search:0", {"dollars": 6, "tokens": 1})
        assert session.start("x", Request())["spent"] == {"dollars": 6, "tokens": 1}


def test_receipt_recovery_never_reopens_independent_evidence(tmp_path: Path) -> None:
    from tests.test_goal_contracts import session_host

    host = session_host()

    class Provider:
        __signature__ = None  # Some extension callables provide no useful Python signature.

        def __call__(self, config, cohort):
            rows = host.evaluate(config, cohort)
            assert isinstance(rows, Batch)
            return replace(rows, actual={"dollars": 0.25})

    with Sessions(tmp_path, replace(host, evaluate=Provider(), census=False)) as session:
        first = session.start("first", Request())
        assert first["rounds"][0]["search"]["uncertainty"] > 0
        second = session.start("other", Request())
        assert second["reason"] == "inadequate_evidence"
        assert second["spent"]["dollars"] == 0.5
        assert [r["stage"] for r in second["receipts"]] == ["search"]


def test_unauthorized_prepared_candidates_consume_only_the_preparation_quote(
    tmp_path: Path,
) -> None:
    host = _host((0.8, 0.9))
    prepared = replace(
        host,
        prepare=lambda: {"candidates": [{"variant": 1}]},
        costs={**host.costs, "preparation": {"dollars": 1}},
    )
    with Sessions(tmp_path, prepared) as session:
        result = session.start("unapproved", Request())
    assert result["reason"] == "preparation_failed"
    assert result["spent"] == {"dollars": 1}
    assert [receipt["stage"] for receipt in result["receipts"]] == ["preparation"]
