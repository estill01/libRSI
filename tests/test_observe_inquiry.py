"""A request, accepted reply, charged comparison and authority are different facts."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.discovery import Answer, Inquiry
from librsi.discovery.learning import ResearchMemory
from librsi.observatory.contracts import Document
from librsi.observatory.native import Native
from librsi.sessions import Request, Sessions
from librsi.sessions._session_db import put_receipt
from librsi.sessions.store import SessionStore
from tests.test_dsc_information import _adapter, _inquiry
from tests.test_dsc_learning import qualify, train

_REPLY: Document = dict(
    source="catalog",
    version="v1",
    respondent="owner",
    reference="private-document",
    actual={"dollars": 2},
)


def _read(path: Path):
    reader = Native(path)
    [item] = reader.view()["journals"]
    record = reader.read(item["id"])
    body = json.dumps(record)
    for secret in (
        str(path),
        "question:",
        "private-document",
        "owner",
        "catalog",
        "record-v1",
        "private-payload",
        "private-meter",
        "private-session",
    ):
        assert secret not in body
    before = reader.read(item["id"], through=record["steps"] - 1)
    assert "inquiry" not in json.dumps(before)
    return record["events"][-1]["evidence"]["decision"]


def test_delayed_disputed_answer_settles_once_and_expires_at_the_saved_clock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list = []
    pending: list = []
    source = _inquiry(
        handler=lambda q: pending.append(q),
        revoked=lambda: False,
        maximum={"dollars": 3, "private-meter": 1},
    )
    host = _adapter(source, seen)
    now = [1]
    with Sessions(tmp_path, host, clock=lambda: now[0]) as s:
        first = s.start("private-session", Request())
        key = first["discovery"]["questions"][0]["id"]
        issued = _read(tmp_path)["inquiry"]
        assert issued == dict(
            count=1,
            round=1,
            kind="adjudication",
            scope="development_only",
            status="dispatched",
            pending=True,
            disputes=0,
            window_elapsed=False,
            revocable=True,
            trial="none",
            maximum=dict(dollars=3),
            actual=None,
        )
        now[0] = 3
        dispute = {**_REPLY, "reference": None, "disposition": "disputed"}
        for _ in range(2):
            report = s.answer("private-session", key, **dispute)
        question = _read(tmp_path)["inquiry"]
        assert question == {**issued, "disputes": 1, "status": "disputed"}
        assert report["discovery"]["questions"][0]["status"] == question["status"]
        assert len(pending) == 1 and not seen
        answered = s.answer("private-session", key, **_REPLY)
        resolved = _read(tmp_path)
        assert resolved["inquiry"] == {
            **question,
            "pending": False,
            "status": "accepted",
            "actual": {"dollars": 2},
            "trial": "settled",
        }
        assert len(seen) == 1 and answered["recommended"] is None
        assert resolved["invoice"]["spent"] == dict(dollars=3)
        now[0] = 13
        assert _read(tmp_path) == resolved  # A reader cannot advance the grant clock.
        s.answer("private-session", key, **_REPLY)

    def forbidden(*args, **kwargs):
        pytest.fail("Do not contact a rights service or execute the application")

    monkeypatch.setattr(Inquiry, "available", forbidden)
    monkeypatch.setattr(Sessions, "__init__", forbidden)
    latest = _read(tmp_path)
    assert latest["inquiry"] == {**resolved["inquiry"], "window_elapsed": True}
    assert latest["invoice"] == resolved["invoice"] and len(seen) == 1


@pytest.mark.parametrize(
    "outcome", ["denied", "cancelled", "revoked", "expired", "overrun", "reconciled"]
)
def test_unusable_reply_or_reconciliation_bills_the_request_without_a_trial(
    tmp_path: Path, outcome: str
) -> None:
    seen: list = []
    now = [1]
    source = _inquiry(revoked=lambda: now[0] > 1 and outcome == "revoked", operational=True)
    host = replace(_adapter(source, seen), expires_at=5)
    charge = 4 if outcome == "overrun" else 2
    with Sessions(tmp_path, host, clock=lambda: now[0]) as session:
        first = session.start("s", Request())
        key = first["discovery"]["questions"][0]["id"]
        now[0] = 5 if outcome == "expired" else 2
        if outcome == "cancelled":
            session.cancel("s")
            pending = _read(tmp_path)["inquiry"]
            assert pending["pending"] and pending["actual"] is None
        if outcome == "reconciled":
            session.reconcile("s", key, {"dollars": charge})
            session.start("s", Request())
        else:
            reply = {**_REPLY, "actual": {"dollars": charge}}
            if outcome == "denied":
                reply.update(disposition="denied", reference=None)
            session.answer("s", key, **reply)
    decision = _read(tmp_path)
    view = decision["inquiry"]
    assert view["scope"] == "operational" and view["status"] == outcome
    assert view["window_elapsed"] is (outcome == "expired")
    assert view["maximum"] == dict(dollars=3)
    assert view["actual"] == decision["invoice"]["spent"] == dict(dollars=charge)
    assert view["trial"] == "none" and not seen
    assert not view["pending"] and decision["invoice"]["complete"]


def test_elapsed_request_is_still_open_until_the_reply_arrives(tmp_path: Path) -> None:
    now = [1]
    with Sessions(tmp_path, _adapter(_inquiry(), []), clock=lambda: now[0]) as session:
        session.start("s", Request())
        now[0] = 41
        session.cancel("s")
    decision = _read(tmp_path)
    assert decision["invoice"]["pending"] == 1
    view = decision["inquiry"]
    assert view["pending"] and view["status"] == "expired"
    assert view["window_elapsed"] and view["actual"] is None


def test_shared_protected_cases_withhold_details_but_preserve_the_invoice(tmp_path: Path) -> None:
    source = _inquiry(handler=lambda _: Answer("owner", "private-document", {"dollars": 2}))
    host = _adapter(source, [])
    assert host.discovery
    with ResearchMemory(profile=host.discovery.profile) as memory:
        # The protected task dev-0 is also present in this development cohort.
        assert qualify(memory, train(memory), "dev")["qualified"]
        bound = replace(host, discovery=replace(host.discovery, memory=memory))
        with Sessions(tmp_path, bound, clock=lambda: 1) as session:
            session.start("s", Request())
        assert len(memory.episodes()) == 3
    decision = _read(tmp_path)
    assert decision["history"][0]["learning_withheld"] and decision["development"] is None
    assert "inquiry" not in decision
    assert decision["invoice"]["by_stage"]["acquisition"] == dict(dollars=2)


def test_acquisition_and_parallel_trial_can_be_inspected_before_the_join(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from librsi.discovery import parallel

    source = _inquiry(
        operational=True, handler=lambda _: Answer("owner", "private-document", {"dollars": 2})
    )
    host = _adapter(source, [])
    assert host.discovery
    host = replace(host, discovery=replace(host.discovery, parallelism=2))
    original = parallel.join
    observed: list = []

    def watch(*args, **kwargs):
        observed.append(_read(tmp_path)["inquiry"])
        return original(*args, **kwargs)

    monkeypatch.setattr(parallel, "join", watch)
    with Sessions(tmp_path, host, clock=lambda: 1) as session:
        session.start("s", Request())
    [during] = observed
    assert during["status"] == "accepted" and during["trial"] == "unjoined"
    assert _read(tmp_path)["inquiry"] == {**during, "trial": "settled"}


@pytest.mark.parametrize("change", ["answer", "reservation", "quote"])
def test_inconsistent_inner_acquisition_is_withheld_even_with_valid_outer_digest(
    tmp_path: Path, change: str
) -> None:
    source = _inquiry(handler=lambda _: Answer("owner", "private-document", {"dollars": 2}))
    with Sessions(tmp_path, _adapter(source, []), clock=lambda: 1) as session:
        session.start("s", Request())
        token, receipts = session.store.snapshot("s")
        if change == "quote":
            token["state"]["rounds"][0]["acquisition"]["dollars"] = 1
            session.store.cas("s", token["revision"], token["state"])
        else:
            answer = receipts[0]
            if change == "reservation":
                answer["request"]["valid_before"] = 500
            else:
                answer["settled_at"] += 1
            with closing(sqlite3.connect(tmp_path / "sessions.sqlite")) as db, db:
                put_receipt(db, answer)
    with pytest.raises(ValueError) as exc:
        _read(tmp_path)
    assert "private-document" not in str(exc.value)


def test_legacy_unbound_acquisition_keeps_only_generic_usage(tmp_path: Path) -> None:
    with SessionStore(tmp_path / "sessions.sqlite") as store:
        store.create("s", target="app", binding="old", state={}, caps={"dollars": 4})
        store.reserve("s", "x", {"dollars": 2}, stage="acquisition", request={"body": "private"})
        store.dispatch("s", "x")
        store.settle("s", "x", {"dollars": 1}, result={"disposition": "accepted"})
    reader = Native(tmp_path)
    [item] = reader.view()["journals"]
    record = reader.read(item["id"])
    assert record["usage"] == {"dollars": 1}
    assert "inquiry" not in json.dumps(record) and "private" not in json.dumps(record)
