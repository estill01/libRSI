"""Live adapter boundaries over a real loopback Exchange registry."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from librsi.discovery.knowledge import Catalog
from librsi.exchange import (
    Client,
    Contribution,
    Evidence,
    Identity,
    Observation,
    Package,
    Recipient,
    Registry,
    requirements,
)
from librsi.observatory import _report_evidence
from librsi.observatory import network as adapter
from librsi.observatory._packing import SETTINGS, TASK, _loopback, observe, panel, register
from librsi.observatory.contracts import Context
from librsi.observatory.network import Network, Submission, Verification
from librsi.observatory.supervisor import Observatory
from librsi.resources import Budget, Ledger
from librsi.sessions import Case

pytest.importorskip("fastapi")
pytest.importorskip("uvicorn")

_PROFILE = replace(SETTINGS, trial_cost=2.56)


class Lab:
    def __init__(self, directory: Path) -> None:
        self.path = directory / "local.db"
        self.registry = Registry.create(directory / "private.db", name="Observatory tests")
        self.destination = self.registry.info.destination

        def grant(actor: str, role: str) -> str:
            return self.registry.grant(actor, organization="packing-lab", role=role)

        self.writer = grant("origin", "contributor")
        self.key = grant("north", "reader")
        self.editor = self.registry.connect(grant("editor", "curator"))
        self.peer_token = grant("peer", "contributor")
        self.peer = self.registry.connect(self.peer_token)
        self.author = self.registry.connect(self.writer)
        self.requests = 0
        self.calls = 0
        self.origin = ""
        self.package = Package(
            destination=self.destination,
            name="packing-test",
            version=1,
            title="Test rule",
            summary="Sort by density",
            limitations="Synthetic comparison",
            terms="internal",
            method="density",
            stage="generation",
            workload=TASK,
            evidence=self.evidence("source"),
            expires_at=int(time.time()) + 7200,
        )
        self.root = self.package.root("origin")
        self.recipient = Recipient(self.path, profile="north")
        self.trial = Verification(
            root=self.root,
            host=register(self.path, "north"),
            recipient=self.recipient,
            panel=panel("private-input", count=256),
            trial_id="test",
            basis="generated",
            ledger=Ledger(Budget(evaluations=512, max_cost_usd=2.56)),
            measure=self.measure,
            valid_until=int(time.time()) + 3600,
        )

    def measure(self, config: Mapping[str, Any], case: Case) -> Observation:
        self.calls += 1
        return observe(config, case)

    @staticmethod
    def evidence(name: str, gain: float = 0.5) -> Evidence:
        return Evidence.from_pairs(
            TASK,
            ((f"{name}-{n}", 0.5, 0.5 + gain) for n in range(256)),
            measured_at=int(time.time()),
            basis="generated",
            cost=1,
            extra_cost=0,
            latency_ms=0,
            failures=0,
            breaches=0,
        )

    def publish(self, package: Package | None = None) -> str:
        root = self.author.submit(package or self.package, disclose=True).root
        self.editor.review(root, approve=True, reason="Test comparison")
        return root

    def credential(self) -> str:
        self.requests += 1
        return self.key

    def network(self, **kw: Any) -> Network:
        args: dict[str, Any] = dict(
            instance="Dispatch",
            origin=self.origin,
            actor="north",
            family="packing",
            credential=self.credential,
            destination=self.destination,
            profile=_PROFILE,
        )
        return Network(**{**args, **kw})

    def draft(self) -> Submission:
        catalog = Catalog(profile="origin")
        contract = requirements(TASK, stage="generation")
        expires = self.package.expires_at
        entry = catalog.capture(
            kind="algorithm",
            family="packing",
            method="density",
            operations=("order", "pack"),
            features={**TASK.features, **contract},
            requirements=contract,
            dependencies=TASK.dependencies,
            run_id="private-run",
            cost=0.01,
            gain=0.3,
            share_with=(self.destination,),
            expires_at=expires,
        )
        lesson = Contribution.prepare(
            catalog,
            [entry.root],
            destination=self.destination,
            name="draft",
            version=1,
            title="Draft",
            summary="Approved aggregate",
            limitations="One observation",
            terms="internal",
            method="density",
            stage="generation",
            workload=TASK,
            measured_at=int(time.time()),
            basis="generated",
            extra_cost=0,
            latency_ms=0,
            breaches=0,
            expires_at=expires,
        )
        return Submission(catalog=catalog, contribution=lesson)


@pytest.fixture
def lab(tmp_path: Path) -> Iterator[Lab]:
    app = Lab(tmp_path)
    with _loopback(app.registry) as origin:
        app.origin = origin
        yield app


def test_read_only_until_opt_in_then_independent_verification_once(
    lab: Lab, tmp_path: Path
) -> None:
    lab.publish()
    connection = lab.network(verification=lab.trial)
    payload = {"action": "verify", "root": lab.root}
    assert not connection.view()["connected"]
    with pytest.raises(PermissionError):
        connection.plan(payload)
    with pytest.raises(PermissionError):
        connection.update({"action": "refresh"})
    with pytest.raises(ValueError):
        connection.update({"action": "connect", "origin": "http://127.0.0.1:8080"})
    assert lab.requests == lab.calls == 0
    snapshot = connection.update({"action": "connect"})
    assert snapshot["findings"][0]["decision"] == "trial"
    assert snapshot["verification"]["state"] == "available" and snapshot["role"] == "reader"
    assert snapshot["verification"]["measurement"] is None
    finding = snapshot["findings"][0]
    assert finding["definition"] == TASK.definition
    assert finding["reported_cost"] == lab.package.evidence.cost
    bounds = finding["assessment"]
    assert bounds["lower"] < finding["gain"] < bounds["upper"]
    assert bounds["external_reports"] == 0 and bounds["conservative_net"] > 0
    snapshot["findings"][0]["reports"].append("changed")
    assert connection.view()["findings"][0]["reports"] == []
    assert lab.key not in json.dumps(snapshot)
    with pytest.raises(PermissionError):
        connection.plan({**payload, "cost_usd": 0})
    plan = connection.plan(payload)
    assert plan.describe()["limits"] == {"evaluations": 512, "prepaid_usd": 2.56}
    assert lab.requests == 1 and lab.calls == 0
    events: list[dict[str, Any]] = []
    ctx = Context("test", tmp_path, events.append, lambda: None)
    outcome = plan.run(ctx).to_dict()
    assert outcome["decision"] == "eligible" and outcome["approved"] == "No advice grant"
    assert outcome["usage"] == plan.describe()["limits"]
    study = lab.recipient.history()["test"]
    assert study["result"] == outcome["evidence"]["study"]
    assert study["approval"] is None and not lab.author.get(lab.root).replications
    assert connection.view()["verification"]["state"] == "complete"
    assert [e["evidence"]["measurement"]["returned"] for e in events if e["kind"] == "stage"] == [
        0,
        128,
        256,
        384,
    ]
    settled = outcome["evidence"]["measurement"]
    assert settled == connection.view()["verification"]["measurement"]
    assert settled["stage"] == "settled" and settled["returned"] == settled["entered"] == 512
    assert settled["cost_usd"] == 2.56 and not settled["suppressed"]
    view = {"mode": "live", "plan": plan.describe()}
    log = "\n".join(line for item in events for line in _report_evidence.event(view, item))
    assert "stage settled" in log and "returned 512" in log and "suppressed 0" in log
    assert "Checkpoints share one charge" in log and "groups 256" in log
    assert "No complete pair" not in log and "withdrawn yes" not in log
    assert lab.calls == 512 and lab.trial.ledger.remaining_evaluations == 0
    for private in ("private-input", lab.key, str(lab.path)):
        assert private not in json.dumps([events, outcome])
    with pytest.raises(PermissionError):
        connection.run(payload, ctx)
    connection.close()
    with pytest.raises(PermissionError):
        connection.update({"action": "connect"})
    restarted = lab.network(verification=lab.trial)
    assert not restarted.view()["connected"]
    assert restarted.update({"action": "connect"})["verification"]["state"] == "complete"
    assert restarted.view()["verification"]["measurement"] is None
    with pytest.raises(PermissionError):
        restarted.plan(payload)
    assert lab.calls == 512


def test_concurrent_client_receives_saved_result_without_claiming_callbacks(
    lab: Lab, tmp_path: Path
) -> None:
    lab.publish()
    first = lab.network(verification=lab.trial)
    fresh = Ledger(Budget(evaluations=512, max_cost_usd=2.56))
    second = lab.network(verification=replace(lab.trial, ledger=fresh))
    first.update({"action": "connect"})
    second.update({"action": "connect"})
    payload = {"action": "verify", "root": lab.root}
    plan = second.plan(payload)
    original = first.run(payload, Context("first", tmp_path, lambda _: None, lambda: None))
    events: list[dict[str, Any]] = []
    replay = plan.run(Context("replay", tmp_path, events.append, lambda: None))
    assert lab.calls == 512 and fresh.usage["evaluations"] == 0
    assert replay.evidence["study"] == original.evidence["study"]
    assert replay.usage == {"evaluations": 0, "prepaid_usd": 0}
    assert replay.evidence["measurement"] is None
    assert second.view()["verification"]["measurement"] is None
    assert not any(event["kind"] == "stage" for event in events)
    assert next(e for e in events if e["kind"] == "experiment")["evidence"]["replayed"]


def test_refresh_tracks_changes_expiry_and_loss_of_authority(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.publish()
    connection = lab.network(verification=lab.trial)
    snapshot = connection.update({"action": "connect"})
    assert snapshot["findings"][0]["decision"] == "trial"
    adverse = lab.evidence("other", gain=-0.5)
    lab.peer.replicate(lab.root, adverse, disclose=True)
    assert not connection.view()["findings"][0]["reports"]
    changed = connection.update({"action": "refresh"})
    item = changed["findings"][0]
    assert item["decision"] == "hold" and "nonpositive_gain" in item["reasons"]
    assert item["reports"][0]["gain"] == -0.5 and item["reports"][0]["internal"]
    assert changed["changes"][0]["state"] == "evidence changed"
    assert changed["verification"]["state"] == "hold"
    lab.peer.retract(lab.root, actor="peer", reason="Withdraw evidence")
    removed = connection.update({"action": "refresh"})
    assert removed["changes"][0]["state"] == "report retracted"
    assert removed["findings"][0]["retracted"] == 1
    newer = lab.publish(replace(lab.package, version=2, title="Correction"))
    corrected = connection.update({"action": "refresh"})
    assert corrected["findings"][0]["root"] == newer
    assert corrected["changes"][0]["state"] == "superseded"
    lab.author.withdraw(newer, reason="Invalid condition")
    closed = connection.update({"action": "refresh"})
    assert not closed["findings"] and closed["changes"][0]["state"] == "withdrawn"
    lab.publish(replace(lab.package, version=3))
    connection.update({"action": "refresh"})
    later = lab.package.expires_at + 1
    monkeypatch.setattr(adapter, "time", SimpleNamespace(time=lambda: later))
    lab.registry.clock = lambda: later
    assert connection.view()["stale"]
    assert connection.view()["findings"][0]["state"] == "expired"
    assert connection.update({"action": "refresh"})["changes"][0]["state"] == "expired"
    lab.registry.revoke("north")
    with pytest.raises(PermissionError):
        connection.update({"action": "refresh"})
    assert not connection.view()["connected"] and not connection.view()["findings"]
    assert lab.calls == 0


def test_only_prepared_aggregate_is_disclosed_with_explicit_consent(lab: Lab) -> None:
    draft = lab.draft()
    publisher = lab.network(actor="origin", credential=lambda: lab.writer, publication=draft)
    info = publisher.update({"action": "connect"})["publication"]
    assert info["state"] == "available" and info["package"] == draft.contribution.package.to_dict()
    assert "private-run" not in json.dumps(info)
    command = {"action": "publish", "root": info["root"], "disclose": True}
    with pytest.raises(PermissionError):
        publisher.update({**command, "disclose": 1})
    with pytest.raises(ValueError):
        publisher.update({**command, "package": {}})
    assert not lab.editor.browse(view="pending").items
    assert publisher.update(command)["publication"]["state"] == "pending"
    assert not lab.peer.browse().items
    assert lab.editor.get(info["root"]).package == draft.contribution.package
    with pytest.raises(PermissionError):
        publisher.update(command)
    assert len(lab.editor.browse(view="pending").items) == 1
    lab.editor.review(info["root"], approve=True, reason="Release")
    assert publisher.update({"action": "refresh"})["publication"]["state"] == "published"


@pytest.mark.parametrize("interrupt", ["revoke", "disconnect"])
def test_no_publication_after_loss_of_grant_during_identity_check(
    lab: Lab, monkeypatch: pytest.MonkeyPatch, interrupt: str
) -> None:
    draft = lab.draft()
    publisher = lab.network(actor="origin", credential=lambda: lab.writer, publication=draft)
    info = publisher.update({"action": "connect"})["publication"]
    original = Client.identity
    lookups = 0

    def inspect(client: Client) -> Identity:
        nonlocal lookups
        result = original(client)
        lookups += 1
        if lookups == 2:  # immediately before the nested POST
            if interrupt == "revoke":
                draft.catalog.revoke(draft.contribution.roots[0], destination=lab.destination)
            else:
                publisher.update({"action": "disconnect"})
        return result

    monkeypatch.setattr(Client, "identity", inspect)
    with pytest.raises(PermissionError):
        publisher.update({"action": "publish", "root": info["root"], "disclose": True})
    assert lookups == 2
    assert not lab.editor.browse(view="pending").items
    assert not publisher.view()["busy"]


def test_revoke_during_pause_stops_even_the_first_prepaid_callback(
    lab: Lab, tmp_path: Path
) -> None:
    lab.publish()
    connection = lab.network(verification=lab.trial)
    connection.update({"action": "connect"})
    entered, resume = threading.Event(), threading.Event()

    def pause(event: dict[str, Any]) -> None:
        if event["kind"] == "stage":
            entered.set()
            assert resume.wait(5)

    ctx = Context("pause", tmp_path, pause, lambda: None)
    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(connection.run, {"action": "verify", "root": lab.root}, ctx)
        try:
            assert entered.wait(5)
            assert connection.view()["busy"]
            with pytest.raises(PermissionError):
                connection.update({"action": "refresh"})
            with Recipient(lab.path, profile="north") as other:
                other.revoke("test", reason="Withhold")
        finally:
            resume.set()
        with pytest.raises(PermissionError):
            task.result(timeout=5)
    assert lab.trial.ledger.usage["evaluations"] == 512
    assert lab.calls == 0 and lab.recipient.history()["test"]["result"] is None
    stopped = connection.view()["verification"]["measurement"]
    assert stopped["stage"] == "stopped" and stopped["withdrawn"]
    assert stopped["entered"] == 0 and stopped["suppressed"] == 512
    assert connection.update({"action": "refresh"})["verification"]["state"] == "revoked"
    assert connection.view()["verification"]["measurement"] is None


def test_action_revoked_with_one_call_outstanding_observes_the_return_and_suppression(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.publish()
    entered, resume = threading.Event(), threading.Event()
    events: list[dict[str, Any]] = []

    def blocked(config: Mapping[str, Any], case: Case) -> Observation:
        result = lab.measure(config, case)
        entered.set()
        assert resume.wait(5)
        return result

    def no_read(*args: Any) -> None:
        pytest.fail("Network.view must not probe the journal or check a credential")

    connection = lab.network(verification=replace(lab.trial, measure=blocked))
    connection.update({"action": "connect"})
    context = Context("blocked", tmp_path, events.append, lambda: None)
    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(connection.run, {"action": "verify", "root": lab.root}, context)
        try:
            assert entered.wait(5)
            with Recipient(lab.path, profile="north") as owner:
                owner.revoke("test", reason="local-private-reason")
            with monkeypatch.context() as patch:
                patch.setattr(Recipient, "_withdrawn", no_read)
                patch.setattr(connection, "_credential", no_read)
                pending = connection.view()["verification"]["measurement"]
                assert pending["stage"] == "measuring" and pending["withdrawn"] is None
                assert pending["entered"] == pending["outstanding"] == 1
                assert pending["suppressed"] == pending["failed"] == pending["returned"] == 0
                pending["suppressed"] = 999
                assert connection.view()["verification"]["measurement"]["suppressed"] == 0
        finally:
            resume.set()
        with pytest.raises(PermissionError):
            task.result(timeout=5)
    assert lab.calls == 1 and lab.recipient.history()["test"]["result"] is None
    stopped = connection.view()["verification"]["measurement"]
    assert stopped["stage"] == "stopped" and stopped["stop_reason"] == "withdrawn"
    assert stopped["withdrawn"] and stopped["entered"] == stopped["returned"] == 1
    assert stopped["failed"] == stopped["outstanding"] == 0 and stopped["suppressed"] == 511
    assert events[-1]["evidence"]["measurement"] == stopped
    assert events[-1]["usage"] == {"evaluations": 512, "prepaid_usd": 2.56}
    assert "local-private-reason" not in json.dumps(events)
    record = {"mode": "live", "plan": {"key": "network-verification"}}
    text = "\n".join(_report_evidence.event(record, events[-1]))
    assert "stage stopped" in text and "stop reason withdrawn" in text
    assert "returned 1" in text and "suppressed 511" in text
    assert "prepaid evaluations 512" in text and "local-private-reason" not in text


def test_disconnect_stops_future_callbacks_and_invalidates_queued_plan(
    lab: Lab, tmp_path: Path
) -> None:
    lab.publish()

    def abort(config: Mapping[str, Any], case: Case) -> Observation:
        result = lab.measure(config, case)
        connection.update({"action": "disconnect"})
        return result

    connection = lab.network(verification=replace(lab.trial, measure=abort))
    connection.update({"action": "connect"})
    payload = {"action": "verify", "root": lab.root}
    old = connection.plan(payload)
    connection.update({"action": "disconnect"})
    connection.update({"action": "connect"})
    ctx = Context("disconnect", tmp_path, lambda event: None, lambda: None)
    with pytest.raises(PermissionError):
        old.run(ctx)
    assert lab.calls == 0 and lab.trial.ledger.usage["evaluations"] == 0
    with pytest.raises(PermissionError):
        connection.run(payload, ctx)
    assert lab.calls == 1 and not connection.view()["connected"]
    assert connection.view()["verification"] is None
    assert lab.recipient.history()["test"]["result"] is None
    assert connection.update({"action": "connect"})["verification"]["state"] == "reserved"


def test_supervised_cancellation_keeps_prepaid_calls_without_claiming_revocation(
    lab: Lab, tmp_path: Path
) -> None:
    lab.publish()
    entered, resume = threading.Event(), threading.Event()

    def blocked(config: Mapping[str, Any], case: Case) -> Observation:
        entered.set()
        assert resume.wait(5)
        return lab.measure(config, case)

    connection = lab.network(verification=replace(lab.trial, measure=blocked))
    connection.update({"action": "connect"})
    plan = connection.plan({"action": "verify", "root": lab.root})
    directory = tmp_path / "operator"
    with Observatory(directory) as supervisor:
        run = supervisor.submit(plan, submission="once")
        try:
            assert entered.wait(5)
            assert supervisor.control(run, "cancel")["state"] == "cancelling"
            assert connection.view()["verification"]["measurement"]["outstanding"] == 1
        finally:
            resume.set()
        record = supervisor.wait(run, timeout=5)
        assert record["state"] == "cancelled" and not supervisor.history(mode="demo")
        assert record["events"][-1]["usage"] == {"evaluations": 512, "prepaid_usd": 2.56}
    with Observatory(directory, readonly=True) as viewer:
        reopened = viewer.read(run)
        measured = [
            e["evidence"]["measurement"] for e in reopened["events"] if e["kind"] == "stage"
        ]
    assert len(measured) == 2 and measured[0]["stage"] == "admitted"
    assert measured[-1]["stage"] == "stopped" and measured[-1]["withdrawn"] is False
    assert measured[-1]["returned"] == lab.calls == 1 and measured[-1]["suppressed"] == 511
    study = lab.recipient.history()[lab.trial.trial_id]
    assert study["result"] is None and not study["revoked"]


def test_bad_pins_untrusted_exceptions_and_insufficient_budget(lab: Lab) -> None:
    lab.publish()
    with pytest.raises(ValueError):
        lab.network(origin="http://example.invalid")
    for mismatch in ({"actor": "origin"}, {"destination": "exchange.private." + "f" * 64}):
        network = lab.network(**mismatch)
        with pytest.raises(PermissionError):
            network.update({"action": "connect"})
        assert network.view()["findings"] == []

    def fail() -> str:
        raise RuntimeError(lab.key)

    network = lab.network(credential=fail)
    with pytest.raises(PermissionError) as blocked:
        network.update({"action": "connect"})
    assert lab.key not in str(blocked.value)
    assert not network.view()["connected"]
    denied = lab.network(verification=replace(lab.trial, ledger=Ledger(Budget(evaluations=511))))
    assert denied.update({"action": "connect"})["verification"]["state"] == "budget"
    with pytest.raises(PermissionError):
        denied.plan({"action": "verify", "root": lab.root})
    assert lab.calls == 0


def test_read_only_factory_resolves_the_configured_file_only_on_command(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.publish()
    key_path = tmp_path / "reader.key"
    for key, value in {
        "ORIGIN": lab.origin,
        "DESTINATION": lab.destination,
        "FAMILY": "packing",
        "ACTOR": "north",
        "KEY_FILE": str(key_path),
    }.items():
        monkeypatch.setenv("LIBRSI_EXCHANGE_" + key, value)
    net = adapter.from_environment()
    assert not net.view()["connected"] and not key_path.exists()
    key_path.write_text(lab.key + "\n")
    connected = net.update({"action": "connect"})
    assert not connected["profile"] and connected["findings"][0]["decision"] == "unassessed"
    assert connected["verification"] is connected["publication"] is None
    assert str(key_path) not in json.dumps(connected)
    with pytest.raises(PermissionError):
        net.plan({"action": "verify", "root": lab.root})
    key_path.write_text(lab.writer)
    with pytest.raises(PermissionError):
        net.update({"action": "refresh"})
    assert not net.view()["connected"] and not net.view()["findings"]


@pytest.mark.parametrize("block", ["updated_report", "expired", "revoked", "refreshed"])
def test_queued_authority_is_rechecked_before_any_charge(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, block: str
) -> None:
    lab.publish()
    granted = True
    connection = lab.network(verification=replace(lab.trial, permitted=lambda: granted))
    snapshot = connection.update({"action": "connect"})
    plan = connection.plan({"action": "verify", "root": lab.root})
    if block == "updated_report":
        # A second supporting study would still pass a fresh external screen.
        # The queued command was for a different evidence snapshot.
        lab.peer.replicate(lab.root, lab.evidence("new"), disclose=True)
    elif block == "expired":
        monkeypatch.setattr(
            adapter, "time", SimpleNamespace(time=lambda: snapshot["updated_at"] + 301)
        )
    elif block == "revoked":
        granted = False
    else:
        connection.update({"action": "refresh"})
    with pytest.raises(PermissionError):
        plan.run(Context("queue", tmp_path, lambda event: None, lambda: None))
    assert lab.trial.ledger.usage["evaluations"] == lab.calls == 0
    assert lab.recipient.history() == {}


def test_profile_permissions_remain_independent_of_the_credential(lab: Lab) -> None:
    lab.publish()
    blocked = lab.network(
        verification=lab.trial,
        profile=replace(_PROFILE, publishers=()),
        actor="peer",
        credential=lambda: lab.peer_token,
    )
    snapshot = blocked.update({"action": "connect"})
    assert snapshot["role"] == "contributor"
    assert snapshot["findings"][0]["decision"] == "incompatible"
    assert "publisher" in snapshot["findings"][0]["reasons"]
    assert snapshot["verification"]["state"] == "hold"
    assert snapshot["publication"] is None
    with pytest.raises(PermissionError):
        blocked.plan({"action": "verify", "root": lab.root})
    assert lab.trial.ledger.usage["evaluations"] == lab.calls == 0


def test_receipt_cannot_be_relabelled_by_reusing_a_trial_id(lab: Lab, tmp_path: Path) -> None:
    lab.publish()
    first = lab.network(verification=lab.trial)
    first.update({"action": "connect"})
    result = first.run(
        {"action": "verify", "root": lab.root},
        Context("first", tmp_path, lambda _: None, lambda: None),
    )
    assert result.decision == "eligible"
    prior = lab.recipient.history()[lab.trial.trial_id]
    assert prior["request"] == lab.recipient.trial_request_root(
        lab.root, lab.trial.host, _PROFILE, panel=lab.trial.panel, basis=lab.trial.basis
    )
    changed = lab.publish(replace(lab.package, version=2, title="A revised comparison"))
    for grant, profile in (
        (replace(lab.trial, root=changed), _PROFILE),
        (replace(lab.trial, panel=panel("another-panel", count=256)), _PROFILE),
        (lab.trial, replace(_PROFILE, uses=_PROFILE.uses + 1)),
    ):
        fresh = lab.network(verification=grant, profile=profile)
        snapshot = fresh.update({"action": "connect"})
        assert snapshot["verification"]["state"] == "conflict"
        with pytest.raises(PermissionError):
            fresh.plan({"action": "verify", "root": grant.root})
    assert lab.calls == 512 and lab.recipient.history()[lab.trial.trial_id] == prior


def test_permission_ending_with_the_last_score_cannot_confirm_a_trial(
    lab: Lab, tmp_path: Path
) -> None:
    lab.publish()
    trial = replace(lab.trial, permitted=lambda: lab.calls < lab.trial.evaluations)
    connection = lab.network(verification=trial)
    connection.update({"action": "connect"})
    events: list[dict] = []
    with pytest.raises(PermissionError):
        connection.run(
            {"action": "verify", "root": lab.root},
            Context("permission", tmp_path, events.append, lambda: None),
        )
    assert lab.calls == lab.trial.evaluations == 512
    assert lab.trial.ledger.usage["evaluations"] == 512
    assert events[-1]["usage"]["evaluations"] == 512
    stopped = events[-1]["evidence"]["measurement"]
    assert stopped["stage"] == "stopped" and stopped["stop_reason"] == "permission_lost"
    assert stopped["entered"] == 512 and stopped["failed"] == 1
    assert stopped["returned"] == 511 and stopped["suppressed"] == 0
    assert lab.recipient.history()[trial.trial_id]["result"] is None
    assert connection.view()["verification"]["state"] == "revoked"
    assert connection.view()["findings"][0]["decision"] == "hold"


@pytest.mark.parametrize(
    "change", ["withdrawn", "superseded", "revoked", "adverse", "during_review"]
)
def test_paid_trial_with_late_change_preserves_evidence_without_eligibility(
    lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    lab.publish()
    allowed = True
    measured = False
    events: list[dict] = []

    def publish(event: dict) -> None:
        nonlocal allowed, measured
        events.append(event)
        if event["kind"] == "experiment":
            measured = True
            if change == "withdrawn":
                lab.author.withdraw(lab.root, reason="Correction")
            elif change == "superseded":
                lab.publish(replace(lab.package, version=2, title="New revision"))
            elif change == "adverse":
                lab.peer.replicate(lab.root, lab.evidence("other", gain=-0.5), disclose=True)
            elif change == "revoked":
                allowed = False

    original = Client.get

    def fetch(client: Client, root: str):
        nonlocal allowed
        release = original(client, root)
        if measured and change == "during_review":
            allowed = False
        return release

    monkeypatch.setattr(Client, "get", fetch)
    connection = lab.network(verification=replace(lab.trial, permitted=lambda: allowed))
    connection.update({"action": "connect"})
    result = connection.run(
        {"action": "verify", "root": lab.root}, Context("review", tmp_path, publish, lambda: None)
    )
    assert result.decision == "hold" and result.approved == "No advice grant"
    assert result.usage == {"evaluations": 512, "prepaid_usd": 2.56} and lab.calls == 512
    study = lab.recipient.history()["test"]
    assert study["result"] == result.evidence["study"] and study["approval"] is None
    assert events[-1]["kind"] == "finding" and events[-1]["disposition"] == "hold"
    snapshot = connection.view()
    if change == "adverse":
        assert "nonpositive_gain" in result.evidence["reasons"]
        assert snapshot["findings"][0]["reports"][0]["gain"] == -0.5
        assert snapshot["findings"][0]["decision"] == "hold"
    elif change in ("superseded", "withdrawn"):
        assert snapshot["stale"] and snapshot["findings"] == []
        assert snapshot["changes"][0]["state"] == change
        assert result.evidence["reasons"] == [change]
        assert connection.update({"action": "refresh"})["verification"]["state"] == "hold"
    else:
        assert not allowed and result.evidence["reasons"] == ["revoked"]
        assert snapshot["verification"]["state"] == "revoked"


def test_loss_of_local_access_discards_private_snapshot(lab: Lab) -> None:
    lab.publish()
    available = True

    def credential() -> str:
        if not available:
            raise FileNotFoundError("private host details")
        return lab.key

    connection = lab.network(credential=credential)
    assert connection.update({"action": "connect"})["findings"]
    available = False
    with pytest.raises(PermissionError) as stopped:
        connection.update({"action": "refresh"})
    assert "private host details" not in str(stopped.value)
    assert not connection.view()["connected"] and not connection.view()["findings"]


def test_reconnect_recovers_pending_without_disclosing_an_unsent_digest_and_never_resends(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft = lab.draft()
    root = draft.contribution.package.root("origin")
    fetched: list[str] = []
    lookup = Client.get

    def trace(client: Client, package: str):
        fetched.append(package)
        return lookup(client, package)

    monkeypatch.setattr(Client, "get", trace)

    def connect():
        connection = lab.network(actor="origin", credential=lambda: lab.writer, publication=draft)
        return connection, connection.update({"action": "connect"})["publication"]["state"]

    writer, state = connect()
    assert state == "available" and fetched == []
    command = {"action": "publish", "root": root, "disclose": True}
    assert writer.update(command)["publication"]["state"] == "pending"
    fetched.clear()
    reopened, state = connect()
    assert state == "pending" and not fetched
    with pytest.raises(PermissionError):
        reopened.update(command)
    lab.author.withdraw(root, reason="Do not redistribute")
    retired, _ = connect()
    assert not fetched
    monkeypatch.setattr(
        Client, "submit", lambda *_args, **_kw: pytest.fail("resubmitted retired package")
    )
    assert retired.update(command)["publication"]["state"] == "retired"
    assert fetched == [root]


def test_host_registered_pin_remains_reviewable_beyond_first_page(
    lab: Lab, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab.publish()
    for n in range(12):
        lab.publish(replace(lab.package, name=f"unrelated-{n}"))
    connection = lab.network(verification=lab.trial)
    snapshot = connection.update({"action": "connect"})
    assert snapshot["partial"] and len(snapshot["findings"]) == 13
    assert snapshot["findings"][-1]["root"] == lab.root
    assert snapshot["verification"]["state"] == "available"
    assert connection.plan({"action": "verify", "root": lab.root}).limits["evaluations"] == 512
    assert lab.calls == 0
    # A local pending draft is never an authorized public pin.
    draft = lab.draft()
    root = draft.contribution.package.root("origin")
    monkeypatch.setattr(Client, "get", lambda *_: pytest.fail("exposed an undisclosed digest"))
    writer = lab.network(
        actor="origin",
        credential=lambda: lab.writer,
        publication=draft,
        verification=replace(lab.trial, root=root),
    )
    view = writer.update({"action": "connect"})
    assert view["verification"]["state"] == "hold" and view["publication"]["state"] == "available"
