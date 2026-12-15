"""Withdrawn transfer evidence stops host work and leaves the reserved bill visible."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.knowledge import Catalog, Template
from librsi.identity import digest
from librsi.representations.procedure import Procedure
from librsi.resources import Budget, Ledger

from .test_dsc_knowledge import PINS, PUBLIC, _transfer, environment, instantiate, record, template


def _ledger() -> Ledger:
    return Ledger(Budget(evaluations=36, compute_units=74))


def _restricted(report: dict[str, Any], ledger: Ledger, calls: int, reason: str) -> None:
    assert report["status"] == "restricted" and report["reason"] == reason
    assert not report["qualified"] and not report["valid"] and not report["effects"]
    assert report["callbacks"] == calls
    assert report["charged_evaluations"] == ledger.usage["evaluations"] == 36
    assert report["cost"] == ledger.usage["compute_units"] == 74


@pytest.mark.parametrize("last", [1, 36])
def test_source_withdrawal_during_transfer_blocks_the_next_arm_and_late_result(
    tmp_path: Path, last: int
) -> None:
    path = tmp_path / "recipient.sqlite"
    env = environment([])
    calls = 0
    with Catalog(path, profile="lab") as reader, Catalog(path, profile="lab") as writer:
        tpl = template(reader)
        candidate = instantiate(tpl, env)

        def retire(
            case: str, arm: str | Procedure, ledger: Ledger
        ) -> tuple[float, dict[str, bool]]:
            nonlocal calls
            calls += 1
            if calls == last:
                writer.withdraw(tpl.principle.sources[0], reason="owner retired the evidence")
            return float(isinstance(arm, Procedure)), {"preserve": True}

        ledger = _ledger()
        report = _transfer(reader, tpl, candidate, env, "retire", ledger=ledger, evaluate=retire)
        assert calls == last
        _restricted(report, ledger, calls, "withdrawn_during_assessment")
        observed = [v for row in report["scores"] for v in row.values() if v is not None]
        assert len(observed) == last - 1
    with Catalog(path, profile="lab") as reopened:
        assert reopened.assessments()["retire"] == report
        assert (
            reopened.disposition(
                tpl, candidate, family="recipient", features=PUBLIC, dependencies=PINS
            )
            == "restricted"
        )
        retry = _ledger()
        replay = _transfer(reopened, tpl, candidate, env, "retire", ledger=retry, evaluate=retire)
        assert replay["status"] == "declined" and calls == last
        assert retry.usage["evaluations"] == retry.usage["compute_units"] == 0


def test_permission_refusal_is_terminal_but_an_ordinary_failure_is_local() -> None:
    env = environment([])
    with Catalog(profile="lab") as store:
        tpl = template(store)
        candidate = instantiate(tpl, env)
        calls = 0

        def refuse(
            case: str, arm: str | Procedure, ledger: Ledger
        ) -> tuple[float, dict[str, bool]]:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise PermissionError("private reason")
            return float(isinstance(arm, Procedure)), {"preserve": True}

        ledger = _ledger()
        report = _transfer(store, tpl, candidate, env, "stop", ledger=ledger, evaluate=refuse)
        assert calls == 1
        _restricted(report, ledger, calls, "permission_refused")
        assert "private reason" not in str(store.assessments())
        retry = _ledger()
        assert (
            _transfer(store, tpl, candidate, env, "stop", ledger=retry, evaluate=refuse) == report
        )
        assert calls == 1 and retry.usage["evaluations"] == 0
        assert (
            store.disposition(
                tpl, candidate, family="recipient", features=PUBLIC, dependencies=PINS
            )
            == "restricted"
        )
        with pytest.raises(ValueError, match="overlap"):
            _transfer(store, tpl, candidate, env, "other", ancestors=("stop-0",))

        failed = _transfer(store, tpl, candidate, env, "invalid")
        assert not failed["valid"] and failed["status"] == "provisional"
        assert failed["callbacks"] == failed["charged_evaluations"] == 36


@pytest.mark.parametrize("change", ["revoke", "expire", "unavailable"])
def test_issuer_permission_loss_during_first_arm_stops_imported_transfer(change: str) -> None:
    now = 1
    unavailable = False

    def clock() -> int:
        nonlocal unavailable
        if unavailable:
            unavailable = False
            raise OSError("temporary issuer failure")
        return now

    with (
        Catalog(profile="owner", clock=clock) as owner,
        Catalog(profile="reader", clock=lambda: 1) as reader,
    ):
        sources = [
            record(owner, name, share_with=("reader",), expires_at=10).root
            for name in ("one", "two")
        ]
        bundle = owner.export(sources, destination="reader")
        reader.import_bundle(bundle, owner=owner, expected_digest=digest(bundle))
        (principle,) = reader.principles(dependencies=PINS)
        tpl = Template(
            principle, "conditional", {"x": "number"}, {"y": "number"}, ("verify",), ("preserve",)
        )
        env = environment([])
        candidate = instantiate(tpl, env)
        calls = 0

        def revoke(
            case: str, arm: str | Procedure, ledger: Ledger
        ) -> tuple[float, dict[str, bool]]:
            nonlocal calls, now, unavailable
            calls += 1
            if calls == 1:
                if change == "revoke":
                    owner.revoke(sources[0], destination="reader")
                elif change == "expire":
                    now = 10
                else:
                    unavailable = True
            return float(isinstance(arm, Procedure)), {"preserve": True}

        ledger = _ledger()
        result = _transfer(reader, tpl, candidate, env, "issuer", ledger=ledger, evaluate=revoke)
        assert calls == 1
        if change == "unavailable":
            _restricted(result, ledger, calls, "source_unavailable")
            assert reader.principles(dependencies=PINS) == (principle,)
            retry = _ledger()
            assert (
                _transfer(reader, tpl, candidate, env, "issuer", ledger=retry, evaluate=revoke)
                == result
            )
            assert calls == 1 and retry.usage["evaluations"] == 0
        else:
            _restricted(result, ledger, calls, "withdrawn_during_assessment")
            assert not reader.principles(dependencies=PINS)
