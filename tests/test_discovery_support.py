"""An independent measurement needs fresh support even when its run name changes."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery import Discovery, DiscoveryLibrary
from librsi.discovery.retrieval import _claim_evidence
from librsi.identity import FrozenMap, digest
from librsi.records import Observation, RecordRef
from librsi.resources import Budget, Ledger
from librsi.sqlite_knowledge import SQLiteKnowledgeStore


def _record(
    library: DiscoveryLibrary,
    run: str,
    *support: RecordRef,
    method: int = 2,
    gain: float = 1.0,
    share: tuple[str, ...] = (),
) -> Discovery:
    return library.record(
        kind="strategy",
        family="curve",
        procedure={"a": method},
        run_id=run,
        gain=gain,
        evidence=support,
        share_with=share,
    )


def test_replicas_cannot_restate_their_source_or_a_withdrawn_peer(tmp_path: Path) -> None:
    path = tmp_path / "local.sqlite"
    first = Observation(kind="metric", value=1).ref
    peer = Observation(kind="metric", value=2).ref
    with DiscoveryLibrary(path, context="lab") as lib:
        source = _record(lib, "initial", first)
        bridge = _record(lib, "helper", first, method=3)
        wrapper = _record(lib, "wrapped", bridge.record.ref, method=4)
        fresh = lib.replicate(source, family="curve", run_id="next", gain=3, evidence=(peer,))
        via_peer = _record(lib, "peer", peer, method=5)
        lib.invalidate(peer, reason="withdrawn labels")
    with DiscoveryLibrary(path, context="lab") as reopened:
        original = reopened.history(include_invalid=True)
        for ref in (
            source.record.ref,
            first,
            bridge.record.ref,
            wrapper.record.ref,
            peer,
            via_peer.record.ref,
            fresh.record.ref,
        ):
            with pytest.raises(ValueError, match="independent"):
                reopened.replicate(source, family="curve", run_id="fresh", gain=9, evidence=(ref,))
        assert reopened.history(include_invalid=True) == original
        assert (
            reopened.replicate(source, family="curve", run_id="next", gain=3, evidence=(peer,))
            == fresh
        )
        assert fresh not in reopened.history()
        # A parent is lineage. Fresh support remains usable after the source is withdrawn.
        new = Observation(kind="metric", value=3).ref
        independent = reopened.replicate(
            source, family="curve", run_id="fresh", gain=4, evidence=(new,)
        )
        reopened.invalidate(first, reason="expired")
        assert reopened.history() == (independent,)


def test_visible_imports_and_active_peers_retain_their_shared_evidence() -> None:
    original = Observation(kind="measurement", value="origin").ref
    current = Observation(kind="measurement", value="recipient").ref
    with DiscoveryLibrary(context="owner") as owner:
        source = _record(owner, "original", original, share=("peer",))
        alias = _record(owner, "other", original, method=3, share=("peer",))
        package = owner.export([source.root, alias.root], destination="peer")
    with DiscoveryLibrary(context="peer") as peer:
        peer.import_bundle(package, trusted_source="owner")
        attempt = peer.replicate(source, family="line", run_id="next", gain=1, evidence=(current,))
        helper = _record(peer, "linked", current, method=4)
        for ref in (alias.record.ref, current, attempt.record.ref, helper.record.ref):
            with pytest.raises(ValueError, match="independent"):
                peer.replicate(source, family="line", run_id="new", gain=3, evidence=(ref,))
        summary = next(g for g in peer.consolidate() if g.procedure_id == source.procedure_id)
        assert summary.gains == (1, 1) and not summary.overlapping


def test_consolidation_counts_support_once_including_the_rest_of_an_overlapping_row() -> None:
    with DiscoveryLibrary(context="lab") as lib:
        first, second = (Observation(kind="metric", value=i).ref for i in (1, 2))
        source = _record(lib, "first", first)
        alias = _record(lib, "alias", first, method=3)
        copy = _record(lib, "copy", source.record.ref, gain=8)
        partial = _record(lib, "partial", alias.record.ref, second, gain=9)
        repeated = _record(lib, "last", second, gain=10)
        new = _record(lib, "new", RecordRef("other", first.root), gain=3)
        summary = next(row for row in lib.consolidate() if row.procedure_id == source.procedure_id)
        assert summary.gains == (1, 3) and summary.mean_gain == 2
        assert summary.overlapping == (copy.root, partial.root, repeated.root)
        assert summary.sources == (source.root, *summary.overlapping, new.root)


def test_evidence_walk_handles_deep_and_cyclic_links_without_recursion() -> None:
    refs = [RecordRef("observation", f"{i:064x}") for i in range(1200)]
    graph = {ref: (refs[(i + 1) % len(refs)],) for i, ref in enumerate(refs)}
    claimed: set[RecordRef] = set()
    assert not _claim_evidence((refs[0],), graph, claimed)
    assert claimed == set(refs)
    assert _claim_evidence((refs[700],), graph, claimed)


def test_transfer_rejects_known_case_reuse_before_spending_and_can_retry_a_failed_call(
    tmp_path: Path,
) -> None:
    path = tmp_path / "cases.sqlite"
    ledger = Ledger(Budget(evaluations=9))
    calls: list[int] = []

    def measure(config: FrozenMap, case: FrozenMap) -> float:
        calls.append(case["payload"])
        if len(calls) == 1:
            raise TimeoutError
        return config["a"] * case["payload"]

    options: dict[str, Any] = dict(
        family="curve", baseline={"a": 1}, evaluate=measure, ledger=ledger
    )
    batch = ({"case_id": "a", "payload": 1}, {"case_id": "b", "payload": 2})
    with DiscoveryLibrary(path, context="lab") as lib:
        source = _record(lib, "initial")
        with pytest.raises(TimeoutError):
            lib.test_transfer(source, run_id="first", cases=batch, **options)
        assert lib.history() == (source,)
        result = lib.test_transfer(source, run_id="first", cases=batch, **options)
        assert result.gain == 1.5 and ledger.usage["evaluations"] == 5
        lib.invalidate(result, reason="superseded")
    with DiscoveryLibrary(path, context="lab") as reopened:
        new = {"case_id": "c", "payload": 3}
        for repeated in (batch[0], {"id": "a", "payload": 4}, {"task_id": "d", "payload": 2}):
            with pytest.raises(ValueError, match="independent"):
                reopened.test_transfer(source, run_id="next", cases=[new, repeated], **options)
        with pytest.raises(ValueError, match="distinct matched cases"):
            reopened.test_transfer(
                source, run_id="next", cases=[new, {"id": "c", "payload": 4}], **options
            )
        assert len(calls) == ledger.usage["evaluations"] == 5
        result = reopened.test_transfer(
            source, run_id="next", cases=[new, {"id": "d", "payload": 4}], **options
        )
        assert result.gain == 3.5 and ledger.usage["evaluations"] == 9


def test_old_measurements_with_the_same_case_digest_do_not_buy_extra_evidence() -> None:
    with SQLiteKnowledgeStore() as store, DiscoveryLibrary(store, context="lab") as lib:
        source = _record(lib, "initial")
        batch = ({"x": 1}, {"x": 2})
        ledger = Ledger(Budget(evaluations=4))
        settings: dict[str, Any] = dict(
            family="curve", baseline={"a": 1}, evaluate=lambda p, c: p["a"] * c["x"], ledger=ledger
        )
        first = lib.test_transfer(source, run_id="first", cases=batch, **settings)
        previous = store.get(first.evidence[0].root)
        assert isinstance(previous, Observation)
        assert previous.value["rows"][0] == {
            "case": digest(batch[0]),
            "baseline": 1.0,
            "procedure": 2.0,
        }
        former = replace(previous, value={**previous.value, "run_id": "old"})
        store.put(former)
        repeated = _record(lib, "old", former.ref, gain=1.5)
        (summary,) = lib.consolidate()
        assert summary.gains == (1.0, 1.5) and summary.overlapping == (repeated.root,)
        with pytest.raises(ValueError, match="independent"):
            lib.test_transfer(source, run_id="new", cases=batch, **settings)
        assert ledger.usage["evaluations"] == 4


@pytest.mark.parametrize("in_memory", (False, True))
def test_transfer_checks_and_publishes_under_one_scoped_owner(
    tmp_path: Path, in_memory: bool
) -> None:
    path = tmp_path / "knowledge.sqlite"
    with SQLiteKnowledgeStore(":memory:" if in_memory else path) as store:
        if in_memory:
            other = DiscoveryLibrary(store, context="lab")
        else:
            alias = tmp_path / "alias.sqlite"
            try:
                alias.symlink_to(path)
            except OSError:
                subdir = tmp_path / "subdir"
                subdir.mkdir()
                alias = subdir / ".." / path.name
            other = DiscoveryLibrary(alias, context="lab")
        with DiscoveryLibrary(store, context="lab") as first, other:
            source = _record(first, "initial")
            paid = Ledger(Budget(evaluations=4))
            denied = Ledger(Budget(evaluations=4))
            options: dict[str, Any] = dict(
                family="curve", baseline={"a": 1}, cases=({"x": 1}, {"x": 2})
            )

            def try_again() -> None:
                other.test_transfer(
                    source,
                    run_id="second",
                    evaluate=lambda p, c: p["a"] * c["x"],
                    ledger=denied,
                    **options,
                )

            def measure(config: FrozenMap, case: FrozenMap) -> float:
                if paid.usage["evaluations"] == 1:
                    with pytest.raises(RuntimeError, match="another replication"):
                        try_again()
                    with pytest.raises(RuntimeError, match="another replication"):
                        other.replicate(source, family="curve", run_id="peer", gain=2)
                    # The state database and other scopes remain writable.
                    independent = _record(other, "unrelated", method=3)
                    other.replicate(independent, family="curve", run_id="peer", gain=3)
                return config["a"] * case["x"]

            result = first.test_transfer(
                source, run_id="first", evaluate=measure, ledger=paid, **options
            )
            assert result.gain == 1.5 and other.get(result.root) == result
            with pytest.raises(ValueError, match="independent"):
                try_again()
            assert paid.usage["evaluations"] == 4 and denied.usage["evaluations"] == 0
            assert [row.run_id for row in first.history()] == [
                "initial",
                "unrelated",
                "peer",
                "first",
            ]


def test_custom_store_keeps_its_own_coordination(tmp_path: Path) -> None:
    class Custom(SQLiteKnowledgeStore):
        pass

    with (
        Custom(tmp_path / "custom.sqlite") as store,
        DiscoveryLibrary(store, context="lab") as library,
    ):
        source = _record(library, "initial")
        result = library.test_transfer(
            source,
            run_id="first",
            family="curve",
            cases=[{"x": 1}, {"x": 2}],
            baseline={"a": 1},
            evaluate=lambda config, case: config["a"] * case["x"],
            ledger=Ledger(Budget(evaluations=4)),
        )
        assert result.gain == 1.5
        assert not list(tmp_path.glob("*.owner"))
