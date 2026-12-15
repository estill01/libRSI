"""Check operation identity separately from the speed of repeated source checks."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from librsi.identity import digest
from librsi.tuning import operation
from librsi.tuning._binding import _fingerprint

from .test_tuning_operation_providers import Advisor, Sensor, _score, _trial
from .test_tuning_operation_revision import Host
from .test_tuning_operation_revision import _trial as prepare_host


def _v1(callback: Callable[..., Any]) -> str:
    return digest([callback.__module__, callback.__qualname__, _fingerprint(callback)])


def test_original_wire_identity_is_sealed_once_but_version_and_proposal_checks_are_live(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    peer, advisor = Sensor(), Advisor()
    reads = []

    def current() -> str:
        reads.append(1)
        return "sensor-v1"

    trial = _trial(peer, advisor, current_version=current)
    assert trial.plan["revision"] == digest(
        [
            trial.plan["operation"],
            None,
            _v1(peer.invoke),
            _v1(_score),
            {"advisor": _v1(advisor.propose)},
            "local-version/v1",
            _v1(current),
        ]
    )
    # Registration is complete. All four routine identities must be checked
    # directly on every boundary without rebuilding the protocol digest.
    monkeypatch.setattr(operation, "digest", lambda _: pytest.fail("unexpected reseal"))
    receipt = trial.run()
    assert receipt.config == {"setting": 2}
    assert len(peer.requests) == 12 and len(reads) >= 3 * len(peer.requests)
    monkeypatch.setattr(Advisor.propose, "__qualname__", "changed")
    with pytest.raises(ValueError, match="implementation changed"):
        trial.choice()


def test_fingerprints_retain_unusual_metadata_and_mutable_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    host = Host()
    metadata = ["service"]
    monkeypatch.setattr(Host.invoke, "__module__", metadata)
    trial = prepare_host(host)
    metadata.append("changed")
    with pytest.raises(ValueError, match="implementation changed"):
        trial.run()
    assert not host.calls
    monkeypatch.undo()

    def transport(raw: bytes, options: list[str]) -> bytes:
        return host.invoke(raw)

    options = ["old"]
    transport.__defaults__ = (options,)
    guarded = prepare_host(host, invoke=transport)
    options.append("changed")
    with pytest.raises(ValueError, match="implementation changed"):
        guarded.run()
    assert not host.calls
