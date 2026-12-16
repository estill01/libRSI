"""The manifest is portable. Current authority for each exact use is not."""

from __future__ import annotations

import hmac
import json
import multiprocessing
import secrets
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from librsi.discovery.issuer import Grant, LiveIssuer, respond
from librsi.discovery.knowledge import Catalog, Finding
from librsi.discovery.lineage import research_key
from librsi.identity import canonical_json, digest
from tests.test_exchange_catalog import _put

_QUERY: dict[str, Any] = dict(
    family="calibration",
    features={"shape": "smooth"},
    dependencies={"engine": "v1"},
    alternatives=("fit", "other", "safe"),
)


class _Link:
    """Local authenticated transport with a separate, replaceable rights check."""

    def __init__(self, owner: Catalog, *rows: Finding, revision="r1", expires_at=120):
        self.owner = owner
        self.key = secrets.token_bytes(32)
        self.requests: list[bytes] = []
        self.responses: list[bytes] = []
        self.grant = Grant(
            issuer=owner.profile,
            destination="recipient",
            purpose="comparison",
            revision=revision,
            expires_at=expires_at,
            roots=tuple(row.root for row in rows),
        )
        self.active = self.grant
        self.online = True
        self.live = LiveIssuer(self.grant, send=self.send, verify=self.verify, clock=owner.clock)

    def sign(self, msg: bytes) -> bytes:
        return hmac.digest(self.key, msg, "sha256")

    def verify(self, msg: bytes, proof: bytes) -> bool:
        return hmac.compare_digest(self.sign(msg), proof)

    def send(self, raw: bytes) -> bytes:
        self.requests.append(raw)
        if not self.online:
            raise TimeoutError("private diagnostic")
        response = respond(self.owner, raw, grant=self.active, sign=self.sign)
        self.responses.append(response)
        return response

    def manifest(self, *rows: Finding) -> str:
        return self.owner.export(
            [row.root for row in rows] or self.grant.roots, destination="recipient"
        )

    def install(self, recipient: Catalog, *rows: Finding):
        text = self.manifest(*rows)
        return recipient.import_bundle(text, owner=self.live, expected_digest=digest(text))


def test_live_screen_uses_one_snapshot_and_keeps_local_vetoes(tmp_path):
    with (
        Catalog(profile="lab", clock=lambda: 1) as source,
        Catalog(tmp_path / "peer", profile="recipient", clock=lambda: 1) as reader,
    ):
        parent = _put(source, "original")
        child = _put(source, "derived", lineage=(research_key(parent.root),))
        bad = _put(source, "bad", method="other", status="failed", failure="loss", gain=None)
        safe = _put(source, "independent", method="safe", gain=0.1)
        link = _Link(source, child, bad, safe)
        assert link.install(reader) == link.grant.roots
        assert len(link.requests) == 1
        with patch.object(source, "_read_stream", wraps=source._read_stream) as reads:
            assert reader.screen(**_QUERY) == (("fit", "safe"), frozenset({"other"}))
            assert sum(call.args[1] == "catalog" for call in reads.call_args_list) == 1
        assert len(link.requests) == 2
        local = _put(reader, "counterexample", share_with=(), method="safe", gain=-1)
        assert reader.screen(**_QUERY) == (("fit",), frozenset({"other", "safe"}))
        source.withdraw(parent.root, reason="superseded")
        assert reader.screen(**_QUERY) == ((), frozenset({"other", "safe"}))
        source.revoke(bad.root, destination="recipient")
        assert reader.history(historical=True) == (local, safe)
        assert reader.screen(**_QUERY) == ((), frozenset({"safe"}))
        assert len(link.requests) == 6
        assert len({json.loads(raw)["nonce"] for raw in link.requests}) == 6
        snapshot = json.loads(link.responses[-1])["snapshot"]
        assert snapshot["admitted"] == [safe.root]
        assert snapshot["request"] == json.loads(link.requests[-1])
        assert snapshot["request"]["grant"] == link.grant.root
        assert snapshot["request"]["requested"] == list(link.grant.roots)
        assert snapshot["records"] == [safe.to_dict()]
        reader.withdraw(local.root, reason="new data")
        assert reader.suggest(**_QUERY) == ("safe",)
        assert link.live.admitted(link.grant.roots, destination="recipient") == (safe,)
        with pytest.raises(PermissionError):
            link.live.shared(link.grant.roots, destination="recipient")
        assert link.live.shared((safe.root,), destination="recipient") == (safe,)
        assert link.live.export((safe.root,), destination="recipient") == link.manifest(safe)


def test_restart_cannot_substitute_scope_or_legacy_catalog(tmp_path):
    path = tmp_path / "peer"
    with Catalog(profile="lab", clock=lambda: 1) as owner:
        a, b, c = (_put(owner, key) for key in ("a", "b", "c"))
        left, right = _Link(owner, a), _Link(owner, b, revision="r2")
        with Catalog(path, profile="recipient", clock=lambda: 1) as reader:
            left.install(reader)
            right.install(reader)
            native = owner.export([c.root], destination="recipient")
            reader.import_bundle(native, owner=owner, expected_digest=digest(native))
            assert reader.history() == (a, b, c)

        def read(*owners):
            with Catalog(path, profile="recipient", owners=owners, clock=lambda: 1) as reader:
                return reader.history()

        assert read() == ()
        assert read(owner) == (c,)
        assert read(left.live, right.live) == (a, b)
        left.online = False
        assert read(left.live, right.live, owner) == (b, c)
        with pytest.raises(PermissionError, match="fresh") as unavailable:
            left.live.shared([a.root], destination="recipient")
        assert "private diagnostic" not in str(unavailable.value)
        left.online = True
        for revised in (
            replace(left.grant, purpose="other"),
            replace(left.grant, destination="third"),
            replace(left.grant, revision="r3"),
            replace(left.grant, expires_at=121),
            replace(left.grant, roots=(a.root, b.root)),
        ):
            before = len(left.requests)
            left.active = revised
            assert read(replace(left.live, grant=revised), right.live, owner) == (b, c)
            assert len(left.requests) == before
            assert read(left.live, right.live, owner) == (b, c)
        left.active = left.grant
        with Catalog(
            path, profile="recipient", clock=lambda: 1, owners=(left.live, right.live, owner)
        ) as reader:
            text = left.manifest()
            with pytest.raises(ValueError, match="conflicting replay"):
                reader.import_bundle(text, owner=owner, expected_digest=digest(text))
            assert reader.history() == (a, b, c)
        with Catalog(profile="third", clock=lambda: 1) as other, pytest.raises(PermissionError):
            other.import_bundle(text, owner=left.live, expected_digest=digest(text))


def test_no_onward_sharing_through_aliases_or_incidental_copy(tmp_path):
    path = tmp_path / "peer"
    with (
        Catalog(profile="lab", clock=lambda: 1) as owner,
        Catalog(path, profile="recipient", clock=lambda: 1) as reader,
    ):
        seed = _put(owner, "seed")
        link = _Link(owner, seed)
        link.install(reader)
        middle = _put(reader, "wrapper", lineage=(research_key(seed.root),), share_with=("third",))
        last = _put(reader, "derivative", lineage=("wrapper",), share_with=("third",))
        copied = replace(
            seed, discovery=replace(seed.discovery, context="recipient", share_with=("third",))
        )
        reader.retain(copied)
        independent = _put(reader, "fresh", share_with=("third",))
        assert set(reader.history()) == {seed, middle, last, copied, independent}
        calls = len(link.requests)
        for row in (seed, middle, last, copied):
            with pytest.raises(PermissionError):
                reader.export([row.root], destination="third")
        from_peer = Grant(
            issuer=reader.profile,
            destination="third",
            revision="r1",
            expires_at=10,
            roots=(middle.root, last.root, copied.root, independent.root),
        )
        third = LiveIssuer(
            from_peer,
            send=lambda raw: respond(reader, raw, grant=from_peer, sign=link.sign),
            verify=link.verify,
            clock=lambda: 1,
        )
        assert third.admitted(from_peer.roots, destination="third") == (independent,)
        assert len(link.requests) == calls
        owner.revoke(seed.root, destination="recipient")
        assert reader.history() == (independent,)
    with Catalog(path, profile="recipient", clock=lambda: 1) as offline:
        assert offline.history(historical=True) == (independent,)
        assert offline.admitted(
            [last.root, copied.root, independent.root], destination="third"
        ) == (independent,)


@pytest.mark.parametrize(
    "attack",
    [
        "proof",
        "replay",
        "nonce",
        "wrong-issuer",
        "wrong-purpose",
        "wrong-destination",
        "wrong-revision",
        "wrong-grant",
        "wrong-expiry",
        "wrong-requested",
        "wrong-independent",
        "extra",
        "duplicate",
        "missing",
        "other-record",
        "malformed",
        "unknown-schema",
        "future",
        "empty-proof",
        "noncanonical",
        "duplicate-key",
        "unverified",
    ],
)
def test_every_use_authenticates_exact_challenge_and_records(attack, tmp_path):
    path = tmp_path / "peer"
    with Catalog(profile="lab", clock=lambda: 1) as owner:
        row = _put(owner, "shared")
        other = _put(owner, "other")
        link = _Link(owner, row)
        with Catalog(path, profile="recipient", clock=lambda: 1) as reader:
            link.install(reader)
        prior = link.responses[-1]

        def alter(raw):
            message = link.send(raw)
            if attack == "proof":
                return message.replace(b'"proof":"', b'"proof":"00')
            if attack == "replay":
                return prior
            if attack == "noncanonical":
                return message + b" "
            if attack == "duplicate-key":
                return b'{"proof":"00",' + message[1:]
            if attack == "unverified":
                return message
            data = json.loads(message)
            snapshot = data["snapshot"]
            if attack.startswith("wrong-"):
                key = attack.removeprefix("wrong-")
                snapshot["request"]["expires_at" if key == "expiry" else key] = "wrong"
            elif attack == "nonce":
                snapshot["request"]["nonce"] = digest("replayed")
            elif attack == "extra":
                snapshot["admitted"].append(other.root)
                snapshot["records"].append(other.to_dict())
            elif attack == "duplicate":
                snapshot["admitted"] *= 2
                snapshot["records"] *= 2
            elif attack == "missing":
                snapshot["records"] = []
            elif attack == "other-record":
                snapshot["records"] = [other.to_dict()]
            elif attack == "malformed":
                snapshot["records"][0]["lineage"] = "bad"
            elif attack == "unknown-schema":
                snapshot["schema"] = "different"
            elif attack == "future":
                snapshot["issued_at"] = 2
            data["proof"] = (
                ""
                if attack == "empty-proof"
                else link.sign(canonical_json(snapshot).encode()).hex()
            )
            return canonical_json(data).encode()

        def not_verified(*_) -> Any:
            return 1  # Truthiness alone never establishes an authenticated snapshot.

        wire = replace(
            link.live, send=alter, verify=not_verified if attack == "unverified" else link.verify
        )
        with Catalog(path, profile="recipient", clock=lambda: 1, owners=(wire,)) as reader:
            assert reader.history() == ()
        with Catalog(profile="recipient", clock=lambda: 1) as fresh:
            text = link.manifest()
            with pytest.raises(PermissionError):
                fresh.import_bundle(text, owner=wire, expected_digest=digest(text))
            assert not fresh.history()
        with Catalog(path, profile="recipient", clock=lambda: 1, owners=(link.live,)) as restored:
            assert restored.history() == (row,)


def test_changed_provenance_with_same_root_does_not_hide_unchanged_grant():
    with (
        Catalog(profile="lab", clock=lambda: 1) as original,
        Catalog(profile="lab", clock=lambda: 1) as replacement,
        Catalog(profile="recipient", clock=lambda: 1) as reader,
    ):
        a, b = (_put(original, key) for key in ("a", "b"))
        link = _Link(original, a, b)
        prior = link.manifest()
        link.install(reader)
        wrapper = _put(reader, "derived", lineage=("a",), share_with=())
        assert wrapper in reader.history()
        changed = replace(a, lineage=("silent-change",))
        assert changed.root == a.root
        replacement.retain(changed)
        replacement.retain(b)
        link.owner = replacement
        assert reader.history() == (b,)
        with pytest.raises(ValueError, match="manifest no longer matches"):
            reader.import_bundle(prior, owner=link.live, expected_digest=digest(prior))


def test_freshness_checks_cover_transport_verifier_and_recipient_clock():
    now = [1]
    with (
        Catalog(profile="lab", clock=lambda: now[0]) as owner,
        Catalog(profile="recipient", clock=lambda: now[0]) as reader,
    ):
        short = _put(owner, "short", expires_at=8)
        long = _put(owner, "long", expires_at=150)
        link = _Link(owner, short, long, expires_at=100)
        link.install(reader)
        now[0] = 8
        assert reader.history() == (long,)

        def slow_verify(raw, proof):
            now[0] += 30
            return link.verify(raw, proof)

        delayed = replace(link.live, verify=slow_verify)
        with pytest.raises(PermissionError):
            delayed.shared([long.root], destination="recipient")
        assert reader.history() == (long,)
        now[0] = 100
        before = len(link.requests)
        assert not reader.history(historical=True) and len(link.requests) == before
        with pytest.raises(PermissionError):
            link.live.shared([long.root], destination="recipient")
        now[0] = 101
        with pytest.raises(PermissionError):
            respond(owner, link.requests[0], grant=link.grant, sign=link.sign)


def test_scope_is_checked_before_signing_or_contact_and_independence_is_native():
    with Catalog(profile="lab", clock=lambda: 1) as owner:
        a = _put(owner, "a")
        b = _put(owner, "b", lineage=(a.root,))
        c = _put(owner, "c")
        link = _Link(owner, a, b)
        with pytest.raises(PermissionError):
            link.live.shared([a.root], destination="third")
        with pytest.raises(PermissionError):
            link.live.shared([a.root, c.root], destination="recipient")
        with pytest.raises(ValueError):
            link.live.shared([a.root, a.root], destination="recipient")
        assert not link.requests
        assert link.live.shared([], destination="recipient") == ()
        with pytest.raises(PermissionError):
            link.live.shared([a.root, b.root], destination="recipient", require_independent=True)
        assert link.live.shared([a.root], destination="recipient", require_independent=True) == (a,)
        request = json.loads(link.requests[-1])
        for bad in (
            {"issuer": "other"},
            {"requested": [c.root]},
            {"nonce": "wrong"},
            {"independent": 1},
            {"schema": "v2"},
        ):
            altered = canonical_json({**request, **bad}).encode()
            with pytest.raises(PermissionError):
                respond(
                    owner,
                    altered,
                    grant=link.grant,
                    sign=lambda _: pytest.fail("out-of-scope signing"),
                )
        with pytest.raises(ValueError):
            replace(link.grant, destination="lab")
        with pytest.raises(ValueError):
            replace(link.grant, expires_at=float("inf"))
        with pytest.raises(ValueError):
            replace(link.grant, roots=("not-a-root",))
        with pytest.raises(TypeError):
            LiveIssuer(link.grant, send=link.send, verify=None)  # type: ignore[arg-type]


def _serve(path, grant, key, connection):
    # Fresh interpreter, separate Catalog connection and no shared Python objects.
    with Catalog(path, profile=grant.issuer, clock=lambda: 1) as owner, connection:
        while request := connection.recv_bytes():
            connection.send_bytes(
                respond(
                    owner, request, grant=grant, sign=lambda data: hmac.digest(key, data, "sha256")
                )
            )


def test_fresh_interpreter_can_issue_from_an_independently_opened_catalog(tmp_path: Path):
    path = tmp_path / "issuer"
    with Catalog(path, profile="lab", clock=lambda: 1) as writer:
        row = _put(writer, "first")
        text = writer.export([row.root], destination="recipient")
        link = _Link(writer, row)
        bootstrap = multiprocessing.get_context("spawn")
        local, remote = bootstrap.Pipe()
        worker = bootstrap.Process(target=_serve, args=(path, link.grant, link.key, remote))
        worker.start()
        remote.close()

        def send(raw):
            local.send_bytes(raw)
            assert local.poll(10)
            return local.recv_bytes()

        live = replace(link.live, send=send)
        try:
            with Catalog(profile="recipient", clock=lambda: 1) as recipient:
                assert recipient.import_bundle(text, owner=live, expected_digest=digest(text)) == (
                    row.root,
                )
                assert recipient.history() == (row,)
                writer.revoke(row.root, destination="recipient")
                assert recipient.history() == ()
        finally:
            local.send_bytes(b"")
            local.close()
            worker.join(10)
            if worker.is_alive():
                worker.terminate()
                worker.join(5)
        assert worker.exitcode == 0


def test_canonical_empty_snapshot_vector():
    grant = Grant(
        issuer="lab", destination="peer", revision="release-7", expires_at=100, roots=("a" * 64,)
    )
    assert grant.root == "4d0a185fa0ac6eeeef3edab24b00f69238942f993bd409f6450ee169754c6bcf"
    assert Grant.from_dict(json.loads(canonical_json(grant.to_dict()))) == grant
    with pytest.raises(ValueError):
        Grant.from_dict({**grant.to_dict(), "schema": "unknown"})
    challenge = dict(
        schema="librsi.discovery.challenge/v1",
        issuer="lab",
        destination="peer",
        purpose="development",
        revision="release-7",
        expires_at=100.0,
        grant=grant.root,
        requested=["a" * 64],
        nonce="0" * 64,
        sent_at=5.0,
        valid_before=35.0,
        independent=False,
    )
    assert digest(challenge) == "561713c52511db67019eb012b3e75d9d76b1a09259527f8a337af6969c10488a"
    signed = []
    key = secrets.token_bytes(32)

    def sign(raw):
        signed.append(raw)
        return hmac.digest(key, raw, "sha256")

    with Catalog(profile="lab", clock=lambda: 5) as owner:
        envelope = json.loads(
            respond(owner, canonical_json(challenge).encode(), grant=grant, sign=sign)
        )
    assert signed == [canonical_json(envelope["snapshot"]).encode()]
    assert (
        digest(envelope["snapshot"])
        == "760a7429a518cb662adc3d309085ffd9218096ca97113caed7c32b63e18c2072"
    )


def test_partial_grant_cannot_authorize_atomic_import_or_suppress_surviving_parent():
    with (
        Catalog(profile="lab", clock=lambda: 1) as owner,
        Catalog(profile="recipient", clock=lambda: 1) as peer,
        Catalog(profile="recipient", clock=lambda: 1) as new,
    ):
        parent = _put(owner, "a")
        derivative = _put(owner, "b", lineage=("a",))
        link = _Link(owner, parent, derivative)
        text = link.manifest()
        with pytest.raises(ValueError, match="digest"):
            peer.import_bundle(text, owner=link.live, expected_digest="untrusted")
        assert not link.requests
        link.install(peer)
        owner.revoke(derivative.root, destination="recipient")
        assert peer.history() == (parent,)
        with pytest.raises(PermissionError):
            new.import_bundle(text, owner=link.live, expected_digest=digest(text))
        assert not new.history()


@pytest.mark.parametrize("action", ["revoked", "unavailable"])
def test_live_transfer_stops_before_second_callback_but_preserves_quoted_bill(action):
    from librsi.discovery.knowledge import Template
    from tests.test_dsc_knowledge import PINS, _transfer, environment, instantiate, record
    from tests.test_dsc_transfer_authority import _ledger, _restricted

    with (
        Catalog(profile="lab", clock=lambda: 1) as owner,
        Catalog(profile="recipient", clock=lambda: 1) as peer,
    ):
        first, second = (
            record(owner, family, share_with=("recipient",), expires_at=10)
            for family in ("one", "two")
        )
        link = _Link(owner, first, second)
        link.install(peer)
        (principle,) = peer.principles(dependencies=PINS)
        tpl = Template(
            principle, "conditional", {"x": "number"}, {"y": "number"}, ("verify",), ("preserve",)
        )
        env = environment([])
        candidate = instantiate(tpl, env)
        ledger = _ledger()
        calls = []

        def measure(case, arm, account):
            calls.append(case)
            if action == "revoked":
                owner.revoke(first.root, destination="recipient")
            else:
                link.online = False
            return 1.0, {"preserve": True}

        report = _transfer(peer, tpl, candidate, env, "live", evaluate=measure, ledger=ledger)
        assert len(calls) == 1
        reason = "withdrawn_during_assessment" if action == "revoked" else "source_unavailable"
        _restricted(report, ledger, 1, reason)
