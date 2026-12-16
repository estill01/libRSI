"""One live grant snapshot per trusted issuer, with independent recipient safeguards."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Event
from typing import Any
from unittest.mock import patch

import pytest

from librsi.discovery.knowledge import Catalog, Finding
from librsi.discovery.learning import Episode, ResearchMemory, ResearchPolicy, ResearchTask
from librsi.discovery.lineage import research_key
from librsi.identity import canonical_json, digest
from librsi.resources import Budget, Ledger
from tests.test_dsc_knowledge import _transfer, environment, instantiate, template


def _put(store: Catalog, run: str, **changes: Any) -> Finding:
    settings: dict[str, Any] = dict(
        run_id=run,
        family="calibration",
        kind="algorithm",
        operations=("predict",),
        method="fit",
        features={"shape": "smooth"},
        dependencies={"engine": "v1"},
        cost=1,
        gain=0.2,
        share_with=("recipient",),
        expires_at=20,
    )
    return store.capture(**{**settings, **changes})


def _send(store: Catalog, reader: Catalog, *items: Finding) -> tuple[str, ...]:
    text = store.export([item.root for item in items], destination=reader.profile)
    return reader.import_bundle(text, owner=store, expected_digest=digest(text))


def test_exchange_batch_ancestry_and_expiries() -> None:
    now = 1
    with Catalog(profile="issuer", clock=lambda: now) as owner:
        # Each requested root needs coverage for its own lifetime, even
        # when an intermediate product requested too long a grant.
        parent = _put(owner, "parent", expires_at=12)
        long = _put(owner, "long", lineage=("parent",), expires_at=15)
        short = _put(owner, "short", lineage=(long.root,), expires_at=8)
        equal = _put(owner, "equal", lineage=(parent.root,), expires_at=12)
        independent = _put(owner, "independent")
        batch = [short, parent, independent, equal]
        keys = [row.root for row in batch]
        expected = tuple(sorted(batch, key=lambda row: row.root))
        assert owner.shared(keys, destination="recipient") == expected
        assert owner.export(keys[::-1], destination="recipient") == canonical_json(
            dict(
                schema="discovery.manifest.v1",
                source="issuer",
                destination="recipient",
                records=[row.to_dict() for row in expected],
            )
        )
        assert owner.shared((), destination="recipient") == ()
        with pytest.raises(ValueError, match="duplicate"):
            owner.shared(keys + keys, destination="recipient")
        with pytest.raises(PermissionError):
            owner.shared(keys, destination="someone-else")
        for unavailable in [long.root, "missing"]:
            with pytest.raises(PermissionError):
                owner.shared([*keys, unavailable], destination="recipient")
        now = 8
        with pytest.raises(PermissionError):
            owner.shared(keys, destination="recipient")
        assert owner.shared([equal.root], destination="recipient") == (equal,)
        owner.revoke(parent.root, destination="recipient")
        with pytest.raises(PermissionError):
            owner.shared([independent.root, equal.root], destination="recipient")
        assert owner.shared([independent.root], destination="recipient") == (independent,)
        # Sharing restrictions do not retire an owner's own active development findings.
        assert equal in owner.history() and short not in owner.history()


def test_exchange_batch_issuer_scans_recheck_and_restart(tmp_path: Path) -> None:
    path = tmp_path / "reader"
    with (
        Catalog(profile="a", clock=lambda: 1) as a,
        Catalog(profile="b", clock=lambda: 1) as b,
    ):
        items = [_put(a, f"a-{i}") for i in range(5)]
        other = _put(b, "b-0")
        with Catalog(path, profile="recipient", clock=lambda: 1) as reader:
            with patch.object(a, "_read_stream", wraps=a._read_stream) as scans:
                first = _send(a, reader, *items[:4])
                # One export and one live issuer check at import, independent of batch size.
                assert sum(call.args[1] == "catalog" for call in scans.call_args_list) == 2
            middle = _send(b, reader, other)
            last = _send(a, reader, items[4])
            with patch.object(a, "_read_stream", wraps=a._read_stream) as scans:
                assert tuple(row.root for row in reader.history()) == first + middle + last
                assert sum(call.args[1] == "catalog" for call in scans.call_args_list) == 1
            child = _put(reader, "derivative", lineage=("a-0",), share_with=("third",))
            with pytest.raises(PermissionError):
                reader.shared([child.root], destination="third")
            assert child in reader.history()
        with Catalog(path, profile="recipient", clock=lambda: 1, owners=(b,)) as reader:
            assert reader.history() == (other,)
        with Catalog(path, profile="recipient", clock=lambda: 1, owners=(a, b)) as reader:
            assert child in reader.history()
            a.revoke(items[0].root, destination="recipient")
            a.withdraw(items[1].root, reason="retired")
            expected = {other.root, *(item.root for item in items[2:])}
            assert {row.root for row in reader.history()} == expected
            assert {row.root for row in reader.history(historical=True)} == expected
            reader.withdraw(items[2].root, reason="unused")
            assert {row.root for row in reader.history()} == expected - {items[2].root}


def test_exchange_batch_alias_cycles_and_contrary_evidence() -> None:
    query: dict[str, Any] = dict(
        family="calibration",
        features={"shape": "smooth"},
        dependencies={"engine": "v1"},
        alternatives=("fit", "other"),
    )
    with (
        Catalog(profile="issuer", clock=lambda: 1) as owner,
        Catalog(profile="recipient", clock=lambda: 1) as reader,
    ):
        left = _put(owner, "left", lineage=("right",))
        right = _put(owner, "right", lineage=("left",))
        positive = _put(owner, "positive")
        failure = _put(owner, "failure", method="other", status="failed", failure="loss", gain=None)
        _send(owner, reader, left, right, positive, failure)
        assert reader.suggest(**query) == ("fit",)
        assert reader.vetoed(**query) == frozenset({"other"})
        local = _put(reader, "neutral", gain=0, share_with=())
        assert reader.vetoed(**query) == frozenset({"fit", "other"})
        assert reader.suggest(**query) == ()
        unrelated: list[dict[str, Any]] = [
            dict(family="elsewhere"),
            dict(features={}),
            dict(dependencies={}),
        ]
        for change in unrelated:
            assert not reader.vetoed(**{**query, **change})
        owner.revoke(left.root, destination="recipient")
        owner.revoke(failure.root, destination="recipient")
        assert reader.history() == (local, positive)
        assert reader.vetoed(**query) == frozenset({"fit"})
        reader.withdraw(local.root, reason="reassessed")
        assert reader.suggest(**query) == ("fit",)
        assert reader.vetoed(**query) == frozenset()


def test_exchange_batch_role_protection_and_atomic_import(tmp_path: Path) -> None:
    path = tmp_path / "recipient"
    menu = dict(direct=1, adaptive=1, reuse=1, learned=1)
    with ResearchMemory(path, profile="recipient") as memory:
        for i in range(3):
            memory.record(
                Episode(f"dev-{i}", 0, "training", "generation", {}, menu, "learned", 1, 1)
            )
        policy = ResearchPolicy.fit(memory.episodes(), scope="scope", dependencies={})
        tasks = [
            ResearchTask(
                f"private-{i}", "unseen", "generation", {}, menu, "direct", "adaptive", "reuse", 1
            )
            for i in range(2)
        ]
        memory.qualify(
            policy,
            tasks,
            evaluation_id="test",
            evaluate=lambda *_: 0.0,
            ledger=Ledger(Budget(evaluations=20, compute_units=20)),
        )
    # The private ancestor goes on the second canonical root. Fail after
    # inserting the first import and make any partial write visible.
    with Catalog(profile="issuer", clock=lambda: 1) as draft:
        safe, second = sorted((_put(draft, "a"), _put(draft, "b")), key=lambda row: row.root)
    conflict = replace(second, lineage=("private-0",))
    with (
        Catalog(profile="issuer", clock=lambda: 1) as owner,
        Catalog(path, profile="recipient", clock=lambda: 1, owners=(owner,)) as reader,
    ):
        owner.retain(safe)
        owner.retain(conflict)
        with pytest.raises(ValueError, match="protected"):
            _send(owner, reader, safe, conflict)
        assert not reader.history()
        with pytest.raises(ValueError, match="protected"):
            _put(reader, "private-1")
        with pytest.raises(ValueError, match="nondevelopment"):
            _put(owner, "not-public", source="verification")
        private = replace(safe, discovery=replace(safe.discovery, description="opaque notes"))
        owner.retain(private)
        with pytest.raises(PermissionError, match="curated"):
            owner.shared([safe.root, private.root], destination="recipient")
        _send(owner, reader, safe)
        assert reader.history() == (safe,)


def test_exchange_batch_concurrent_revocation(tmp_path: Path) -> None:
    # Pause after an issuer snapshot, without holding a database lock.
    checkpoint, resume = Event(), Event()
    armed = False

    def clock() -> int:
        if armed:
            checkpoint.set()
            assert resume.wait(10)
        return 1

    path = tmp_path / "issuer"
    with (
        Catalog(path, profile="issuer", clock=clock) as owner,
        Catalog(path, profile="issuer", clock=lambda: 1) as writer,
        Catalog(profile="recipient", clock=lambda: 1) as reader,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        rows = [_put(owner, f"row-{i}") for i in range(3)]
        roots = _send(owner, reader, *rows)
        armed = True
        result = pool.submit(reader.history)
        try:
            assert checkpoint.wait(10)
            writer.revoke(roots[-1], destination="recipient")
        finally:
            resume.set()
        assert tuple(row.root for row in result.result(timeout=10)) == roots
        assert tuple(row.root for row in reader.history()) == roots[:-1]
        with pytest.raises(PermissionError):
            owner.shared(roots, destination="recipient")


def test_exchange_batch_checks_recipient_clock_and_exact_commitment(tmp_path: Path) -> None:
    path = tmp_path / "recipient"
    now = 1
    with (
        Catalog(profile="issuer", clock=lambda: 1) as owner,
        Catalog(profile="issuer", clock=lambda: 1) as replacement,
        Catalog(path, profile="recipient", clock=lambda: now) as reader,
    ):
        short = _put(owner, "short", expires_at=5)
        longer = _put(owner, "longer")
        roots = _send(owner, reader, short, longer)
        now = 5
        assert reader.history() == (longer,)
        # These findings retain the same native observation roots. A different
        # retention grant still changes both the manifest and the receipt.
        replacement.retain(short)
        replacement.retain(replace(longer, expires_at=30))
        prior = owner.export(roots, destination="recipient")
        with pytest.raises(ValueError, match="manifest no longer matches"):
            reader.import_bundle(prior, owner=replacement, expected_digest=digest(prior))
        with (
            Catalog(
                path, profile="recipient", clock=lambda: now, owners=(replacement,)
            ) as reopened,
            pytest.raises(ValueError, match="imported observation changed"),
        ):
            reopened.history()


@pytest.mark.parametrize("opaque_source", (True, False))
def test_opaque_ancestry_needs_a_current_grant(opaque_source: bool) -> None:
    with Catalog(profile="issuer", clock=lambda: 1) as owner:
        source = _put(owner, research_key("origin") if opaque_source else "origin", share_with=())
        alias = "origin" if opaque_source else research_key("origin")
        middle = _put(owner, "middle", lineage=(alias,))
        child = _put(owner, "child", lineage=(research_key(middle.root),))
        independent = _put(owner, "fresh")
        for roots in ([child.root], [middle.root, independent.root]):
            with pytest.raises(PermissionError):
                owner.shared(roots, destination="recipient")
        with pytest.raises(ValueError, match="replacement"):
            owner.withdraw(source.root, reason="correction", superseded_by=child.root)
        owner.withdraw(source.root, reason="correction", superseded_by=independent.root)
        assert owner.history() == (independent,)
        assert owner.history(historical=True) == (source, middle, child, independent)


@pytest.mark.parametrize("opaque_source", (True, False))
def test_opaque_import_ancestry_survives_restart(tmp_path: Path, opaque_source: bool) -> None:
    path = tmp_path / "recipient"
    with Catalog(profile="issuer", clock=lambda: 1) as owner:
        source = _put(owner, research_key("origin") if opaque_source else "origin")
        alias = "origin" if opaque_source else research_key("origin")
        with Catalog(path, profile="recipient", clock=lambda: 1) as reader:
            _send(owner, reader, source)
            middle = _put(reader, "middle", lineage=(alias,), share_with=("third",))
            child = _put(reader, "child", lineage=(middle.root,), share_with=("third",))
            independent = _put(reader, "fresh", share_with=("third",))
            assert reader.history() == (middle, child, independent, source)
            with pytest.raises(PermissionError):
                reader.export([child.root], destination="third")
            assert reader.shared([independent.root], destination="third") == (independent,)
        with Catalog(path, profile="recipient", clock=lambda: 1) as offline:
            assert offline.history() == (independent,)
        with Catalog(path, profile="recipient", clock=lambda: 1, owners=(owner,)) as reader:
            assert child in reader.history()
            owner.revoke(source.root, destination="recipient")
            assert reader.history() == reader.history(historical=True) == (independent,)


def test_opaque_ancestors_do_not_multiply_independent_support() -> None:
    pins = {"engine": "v1"}
    with Catalog(profile="owner", clock=lambda: 1) as owner:
        _put(owner, "one", lineage=("origin",), family="first")
        _put(owner, "two", lineage=(research_key("origin"),), family="second", gain=0.4)
        assert owner.principles(dependencies=pins) == ()
        _put(owner, "three", family="third", gain=0.7)
        (pattern,) = owner.principles(dependencies=pins)
        assert pattern.support == 2 and pattern.gain == pytest.approx(0.5)
        _put(owner, "four", lineage=("origin",), family="fourth", gain=-0.1)
        assert owner.principles(dependencies=pins) == ()


def test_independent_manifest_tracks_unselected_connections_in_one_scan() -> None:
    with Catalog(profile="issuer", clock=lambda: 1) as owner:
        first = _put(owner, "source", expires_at=12)
        bridge = _put(owner, "bridge", lineage=(research_key(first.root),))
        last = _put(owner, "last", lineage=("bridge",), expires_at=12)
        sibling = _put(owner, "sibling", lineage=(first.root,), expires_at=12)
        other = _put(owner, "independent")
        with pytest.raises(PermissionError):
            owner.shared([bridge.root], destination="recipient")
        for pair in ([first.root, last.root], [sibling.root, last.root]):
            assert len(owner.shared(pair, destination="recipient")) == 2
            with (
                patch.object(owner, "_read_stream", wraps=owner._read_stream) as scans,
                pytest.raises(ValueError, match="independent"),
            ):
                owner.shared(pair, destination="recipient", require_independent=True)
            assert sum(call.args[1] == "catalog" for call in scans.call_args_list) == 1
        assert owner.shared([last.root], destination="recipient", require_independent=True) == (
            last,
        )
        fresh = [last.root, other.root]
        assert owner.shared(
            fresh, destination="recipient", require_independent=True
        ) == owner.shared(fresh, destination="recipient")
        owner.revoke(first.root, destination="recipient")
        with pytest.raises(PermissionError):
            owner.shared(fresh, destination="recipient", require_independent=True)


def test_alias_panel_refused_before_charging_or_reserving() -> None:
    visits: list[int] = []
    ledger = Ledger(Budget(evaluations=36, compute_units=74))
    with Catalog(profile="lab") as store:
        tpl = template(store)
        env = environment(visits)
        candidate = instantiate(tpl, env)
        cases = [f"fresh-{i}" for i in range(11)]
        with pytest.raises(ValueError, match="independent|duplicate"):
            _transfer(
                store,
                tpl,
                candidate,
                env,
                "fresh",
                cases=[*cases, research_key(cases[0])],
                ledger=ledger,
            )
        assert not visits and not store.assessments()
        assert ledger.usage["evaluations"] == ledger.usage["compute_units"] == 0
        assert _transfer(store, tpl, candidate, env, "fresh", ledger=ledger)["qualified"]
