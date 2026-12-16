"""Exercise real Discovery reservations, wire replies and reference-dependent trials."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from threading import Event
from typing import Any

import pytest

from librsi.discovery import Inquiry
from librsi.identity import digest
from librsi.intelligence.contracts import Question, Reply
from librsi.intelligence.dispatch import Consent, Route
from librsi.intelligence.inquiry import bind, question, settle_reply, verify_reply
from librsi.intelligence.selection import Offer
from librsi.observatory.native import Native
from librsi.sessions import Request, Sessions
from tests.test_dsc_information import _adapter
from tests.test_goal_contracts import SECRET

_USAGE = {"cost_usd": 1.5, "tokens": 22, "compute_units": 1}
_CHARGED = {"dollars": 1.5, "tokens": 22, "compute_units": 1}
_MAXIMUM = {"dollars": 3, "tokens": 100, "compute_units": 1}


def _reply(q: Question, **changes: Any) -> Reply:
    return Reply(
        **{
            "request_root": q.root,
            "status": "answered",
            "content": {"reference": "guide-v1"},
            "actual": _USAGE,
            "expires_at": q.expires_at,
            **changes,
        }
    )


class _Owner:
    def __init__(self):
        self.now = 1.0
        self.requests: list[Question] = []
        self.seen: list[Any] = []
        self.allowed = {"guide-v1": 1, "ineffective": 0}
        self.route = Route(
            offer=Offer("catalog", "knowledge", ("catalog/v3",), 6, 3),
            send=self.send,
            contract="lookup/v1",
            terms=digest("price"),
            fields=("document",),
            stages=("retrieval",),
            expires_at=80,
            limits={"tokens": 100, "compute_units": 1},
        )
        self.grant = Consent(
            self.route.root, "owner-v1", 60, tuple(self.route.permissions("retrieval"))
        )
        self.current: Consent | None = self.grant

    def send(self, raw: bytes) -> bytes:
        q = Question.from_json(raw)
        self.requests.append(q)
        return self.reply(q)

    def reply(self, q: Question) -> bytes:
        return _reply(q).encode()

    def clock(self):
        return self.now

    def source(self, **changes: Any):
        return bind(
            changes.pop("route", self.route),
            **{
                "namespace": "store-7",
                "consent": self.grant,
                "authorize": lambda *_: self.current,
                "fields": {"document": "public-key", "secret": "private-field"},
                "check": self.allowed.__contains__,
                "retention": 15,
                "permitted": True,
                "operational": True,
                "clock": self.clock,
                **changes,
            },
        )

    def host(self, source: Inquiry):
        base = _adapter(source, self.seen)

        def evaluate(point, cohort, information=None):
            if point["depth"]:
                # Both handles are authentic. Only one actually improves the local score.
                depth = self.allowed[information["reference"]]
                if not depth:
                    self.seen.append(information)
                point = {"depth": depth}
            return base.evaluate(point, cohort, information)

        return replace(
            base, evaluate=evaluate, caps={**base.caps, "tokens": 1000, "compute_units": 20}
        )


def _visible(path: Path):
    reader = Native(path)
    [item] = reader.view()["journals"]
    record = reader.read(item["id"])
    for private in ("guide-v1", "public-key", SECRET, "private-field", "question:", "catalog"):
        assert private not in json.dumps(record)
    return record["events"][-1]["evidence"]["decision"]["inquiry"]


def test_session_acquires_once_and_independently_checks_the_handle(tmp_path):
    owner = _Owner()
    source = owner.source()
    host = owner.host(source)
    with Sessions(tmp_path, host, clock=owner.clock) as session:
        plan = session.plan(Request())
        assert plan["projected_cost"]["minimum"] == {**_MAXIMUM, "dollars": 7}
        result = session.start("case", Request(expected_plan=plan["root"]))
        assert result["target_met"] and result["recommended"] == {"depth": 1}
        assert result["spent"]["dollars"] == 5.5
        assert session.replay("case")["invoice"]["by_stage"]["acquisition"] == _CHARGED
        receipt = session.store.receipts("case")[0]
        assert receipt["status"] == "settled" and receipt["actual"] == _CHARGED
    [sent] = owner.requests
    assert sent == question(source, receipt)
    assert sent.sources == owner.route.offer.sources and sent.terms == owner.route.terms
    assert sent.fields == {"document": "public-key"} and sent.expires_at == 60
    for private in [SECRET, "private-field", "owner-v1", "store-7", "question:"]:
        assert private.encode() not in sent.encode() and private not in json.dumps(
            receipt["request"]
        )
    assert (
        owner.seen
        == [{"source": "catalog", "version": source.version, "reference": "guide-v1"}] * 4
    )
    public = _visible(tmp_path)
    assert public["status"] == "accepted" and public["trial"] == "settled"
    assert public["maximum"] == _MAXIMUM and public["actual"] == _CHARGED
    raw = _reply(sent).encode()
    verify_reply(source, receipt, raw)
    with pytest.raises(ValueError, match="differs"):
        verify_reply(source, receipt, _reply(sent, actual={**_USAGE, "tokens": 23}).encode())
    with pytest.raises(ValueError, match="differs"):
        verify_reply(source, receipt, _reply(sent, content={"reference": "ineffective"}).encode())
    with pytest.raises(ValueError):
        question(owner.source(namespace="store-8"), receipt)
    with pytest.raises(ValueError):
        verify_reply(source, {**receipt, "settled_at": 2}, raw)
    with Sessions(tmp_path, owner.host(owner.source()), clock=owner.clock) as reopened:
        reopened.start("case", Request())
        assert reopened.store.receipts("case")[0] == receipt and owner.requests == [sent]
    assert source.usable(receipt, 2, operational=True)
    assert not source.usable(receipt, 16)
    owner.current = replace(owner.grant, revision="changed")
    assert not source.usable(receipt, 2)
    owner.current = owner.grant
    del owner.allowed["guide-v1"]
    assert not source.usable(receipt, 2)
    verify_reply(source, receipt, raw)  # Evidence replay grants no continuing permission.


@pytest.mark.parametrize("diagnostic", [True, False])
def test_admission_cannot_replace_measurement_or_upgrade_scope(tmp_path, diagnostic, monkeypatch):
    owner = _Owner()
    if not diagnostic:
        monkeypatch.setattr(
            owner, "reply", lambda q: _reply(q, content={"reference": "ineffective"}).encode()
        )
    source = owner.source(operational=not diagnostic)
    with Sessions(tmp_path, owner.host(source), clock=owner.clock) as s:
        report = s.start("case", Request())
        receipt = s.store.receipts("case")[0]
        assert source.usable(receipt, 1)
        assert source.usable(receipt, 1, operational=True) is (not diagnostic)
        assert len(owner.seen) == 1 and report["recommended"] is None
        assert report["spent"]["dollars"] == 2.5


def test_registration_pins_all_components_and_preflights_the_wire_request():
    owner = _Owner()
    source = owner.source()
    with pytest.raises(ValueError, match="fresh"):
        replace(source, maximum={"dollars": 0})
    with pytest.raises(ValueError, match="fresh"):
        replace(source, revoked=None)
    with pytest.raises(ValueError, match="pin"):
        owner.source(route=replace(owner.route, terms=digest("changed")))
    with pytest.raises(ValueError, match="stage"):
        owner.source(stage="replication")
    with pytest.raises(ValueError, match="positive"):
        owner.source(wait_seconds=0)
    with pytest.raises(TypeError):
        owner.source(permitted=1)
    with pytest.raises(TypeError):
        owner.source(authorize=None)
    assert not owner.source(permitted=False).available(1)
    assert not owner.source(contains_answers=True).available(1)
    assert not owner.source(route=replace(owner.route, send=None)).available(1)
    assert not owner.source(authorize=lambda *_: 1 / 0).available(1)
    assert not owner.source().available(60)
    assert not owner.source(clock=lambda: float("nan")).available(1)
    assert owner.requests == []
    route = replace(
        owner.route,
        offer=Offer("bundle", "combined", ("model/v1", "license/v2", "trial/v3"), 10, 3),
        components=("model", "license", "research"),
        limits={"model_calls": 1, "tokens": 200},
    )
    rights = route.permissions("retrieval")
    assert rights == {
        "consult",
        "observe",
        "disclose",
        "spend",
        "license",
        "purchase",
        "commission",
        "experiment",
    }
    for missing in (*rights, None):
        grant = Consent(route.root, "r1", 60, tuple(rights - {missing}))
        combined = owner.source(route=route, consent=grant, authorize=lambda *_, g=grant: g)
        assert combined.available(1) == (missing is None)
    fields = {f"key-{i}": "\U0001f680" * 1024 for i in range(64)}
    huge = replace(owner.route, fields=tuple(fields))
    with pytest.raises(ValueError, match="size limit"):
        owner.source(route=huge, fields=fields, consent=replace(owner.grant, route_root=huge.root))


@pytest.mark.parametrize(
    "outcome",
    [
        "abstain",
        "extra",
        "invalid",
        "unknown",
        "short",
        "long",
        "revoked",
        "expired",
        "cost",
        "tokens",
    ],
)
def test_bad_advice_with_a_bound_invoice_is_billed_and_withheld(tmp_path, outcome, monkeypatch):
    owner = _Owner()

    def reply(q):
        if outcome == "revoked":
            owner.current = None
        if outcome == "expired":
            owner.now = q.expires_at
        changes: dict[str, dict[str, Any]] = {
            "abstain": dict(status="abstained", content={}),
            "extra": dict(content={"reference": "guide-v1", "deploy": True}),
            "invalid": dict(content={"reference": "secret material"}),
            "unknown": dict(content={"reference": "missing"}),
            "short": dict(expires_at=q.expires_at - 1),
            "long": dict(expires_at=q.expires_at + 1),
            "cost": dict(actual={**_USAGE, "cost_usd": 4}),
            "tokens": dict(actual={**_USAGE, "tokens": 101}),
        }
        return _reply(q, **changes.get(outcome, {})).encode()

    monkeypatch.setattr(owner, "reply", reply)
    source = owner.source()
    with Sessions(tmp_path, owner.host(source), clock=owner.clock) as s:
        report = s.start("case", Request())
        [receipt] = s.store.receipts("case")
        assert not owner.seen and report["recommended"] is None
        assert receipt["status"] == "failed" and source.matches(receipt)
        assert receipt["result"]["reference"] is None
        assert receipt["result"]["disposition"] == (
            {
                "expired": "expired",
                "revoked": "revoked",
                "cost": "overrun",
                "tokens": "overrun",
            }.get(outcome, "denied")
        )
        assert receipt["overrun"] is (outcome in {"cost", "tokens"})
        amount = {
            **_CHARGED,
            "dollars": 4 if outcome == "cost" else 1.5,
            "tokens": 101 if outcome == "tokens" else 22,
        }
        assert s.replay("case")["invoice"]["by_stage"]["acquisition"] == amount
        assert "guide-v1" not in json.dumps(receipt) and "secret material" not in json.dumps(
            receipt
        )


@pytest.mark.parametrize("error", ["timeout", "malformed", "missing-meter", "other-request"])
def test_unbound_reply_preserves_full_hold_until_validated_after_restart(
    tmp_path, error, monkeypatch
):
    owner = _Owner()

    def send(q):
        if error == "timeout":
            raise TimeoutError("private-field")
        if error == "malformed":
            return b"{}"
        if error == "missing-meter":
            return _reply(q, actual={"cost_usd": 0}).encode()
        return _reply(q, request_root=digest("another")).encode()

    monkeypatch.setattr(owner, "reply", send)
    source = owner.source()
    host = owner.host(source)
    with Sessions(tmp_path, host, clock=owner.clock) as s:
        report = s.start("case", Request())
        assert report["reason"] == "pending_receipt" and report["reserved"] == {
            **_MAXIMUM,
            "model_calls": 0,
        }
        [pending] = s.store.receipts("case")
        key = pending["action_id"]
        assert not owner.seen and _visible(tmp_path)["pending"]
    [q] = owner.requests
    with Sessions(tmp_path, host, clock=owner.clock) as s:
        assert s.start("case", Request())["reason"] == "pending_receipt"
        assert question(source, pending) == q and owner.requests == [q]
        with pytest.raises(ValueError, match="unknown"):
            settle_reply(s, "case", "other", b"{}")
        with pytest.raises(ValueError, match="another"):
            settle_reply(s, "case", key, _reply(q, request_root=digest("other")).encode())
        assert s.store.receipt("case", key) == pending and not owner.seen
        raw = _reply(q).encode()
        settled = settle_reply(s, "case", key, raw)
        assert settled["target_met"] and settled["spent"]["dollars"] == 5.5
        assert len(owner.seen) == 4 and owner.requests == [q]
        owner.current = None
        duplicate = settle_reply(s, "case", key, raw)
        assert duplicate["spent"] == settled["spent"] and len(owner.seen) == 4
        assert s.replay("case")["invoice"]["complete"]


def test_wait_meter_is_native_and_delayed_reply_rechecks_consent(tmp_path, monkeypatch):
    owner = _Owner()
    entered, released = Event(), Event()

    def paused(q):
        entered.set()
        released.wait(5)
        return _reply(q).encode()

    monkeypatch.setattr(owner, "reply", paused)
    source = owner.source(wait_seconds=0.15)
    host = owner.host(source)
    with Sessions(tmp_path, host, clock=owner.clock) as s:
        try:
            report = s.start("case", Request())
            assert report["reason"] == "pending_receipt" and entered.is_set()
            [pending] = s.store.receipts("case")
            assert 0 < pending["minimum"]["seconds"] <= 0.15
        finally:
            released.set()
        [q] = owner.requests
        assert "seconds" not in q.maximum
        owner.current = None
        settled = settle_reply(s, "case", pending["action_id"], _reply(q).encode())
        [receipt] = s.store.receipts("case")
        assert not owner.seen and settled["recommended"] is None
        assert receipt["result"]["disposition"] == "revoked"
        assert receipt["actual"] == {**_CHARGED, **pending["minimum"]}
        owner.current = owner.grant
        # A changed grant cannot turn a charged rejection into an acceptance on retry.
        repeated = settle_reply(s, "case", pending["action_id"], _reply(q).encode())
        assert repeated["spent"] == settled["spent"] and not owner.seen
        with pytest.raises(ValueError, match="invoice differs"):
            settle_reply(
                s, "case", pending["action_id"], _reply(q, actual={**_USAGE, "tokens": 3}).encode()
            )


@pytest.mark.parametrize("limit", [{"dollars": 5}, {"tokens": 99}])
def test_session_refuses_unfunded_acquisition_and_evidence_before_dispatch(tmp_path, limit):
    owner = _Owner()
    host = owner.host(owner.source())
    with Sessions(tmp_path, replace(host, caps={**host.caps, **limit}), clock=owner.clock) as s:
        result = s.start("case", Request())
        assert not result["ready"] and result["status"] == "needs-information"
        assert not owner.requests and not owner.seen


def test_revoked_before_selection_and_subsecond_deadline_prevent_transport(tmp_path):
    owner = _Owner()
    source = owner.source()
    host = owner.host(source)
    owner.current = None
    with Sessions(tmp_path / "revoked", host, clock=owner.clock) as s:
        result = s.start("case", Request())
        assert result["spent"]["dollars"] == 0 and not s.store.receipts("case")
    owner.current = owner.grant
    with Sessions(tmp_path / "short", replace(host, expires_at=1.9), clock=owner.clock) as s:
        result = s.start("case", Request())
        [receipt] = s.store.receipts("case")
        assert receipt["result"]["disposition"] == "expired"
        assert receipt["actual"] == dict.fromkeys(_MAXIMUM, 0)
    assert not owner.requests and not owner.seen


def test_local_validation_cannot_extend_a_deadline_or_restore_authority(tmp_path):
    owner = _Owner()

    def check(_):
        owner.current = None
        return True

    source = owner.source(check=check)
    with Sessions(tmp_path / "revoke", owner.host(source), clock=owner.clock) as s:
        s.start("case", Request())
        [receipt] = s.store.receipts("case")
        assert receipt["actual"] == _CHARGED and receipt["result"]["disposition"] == "revoked"
        assert not owner.seen
    owner.current = owner.grant
    source = owner.source(wait_seconds=3)
    with Sessions(
        tmp_path / "expire", replace(owner.host(source), expires_at=9.5), clock=owner.clock
    ) as s:
        s.start("case", Request())
        receipt = s.store.receipts("case")[0]
        q = owner.requests[-1]
        assert q.expires_at == 9 and receipt["request"]["valid_before"] == 9.5
        assert 0 < receipt["actual"]["seconds"] <= 3
        verify_reply(source, receipt, _reply(q).encode())
        assert source.usable(receipt, 8.9) and not source.usable(receipt, 9)
        owner.now = 9
        assert not source.usable(receipt, 1)
