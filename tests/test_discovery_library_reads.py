"""Fresh, fully checked native reads and compatibility with alternative stores."""

from __future__ import annotations

from pathlib import Path

import pytest

from librsi.discovery import Discovery, DiscoveryLibrary
from librsi.knowledge import KnowledgeQuery, StoredKnowledge
from librsi.records import Claim, Observation, RecordRef, serialize_record
from librsi.sqlite_knowledge import SQLiteKnowledgeStore


def save(
    library: DiscoveryLibrary,
    *,
    run_id: str = "initial",
    evidence: tuple[RecordRef, ...] = (),
    share_with: tuple[str, ...] = (),
) -> Discovery:
    return library.record(
        kind="strategy",
        family="curve",
        run_id=run_id,
        procedure={"a": 1},
        gain=1,
        evidence=evidence,
        share_with=share_with,
    )


def test_external_import_and_invalidation_follow_typed_evidence(tmp_path: Path) -> None:
    path = tmp_path / "shared.sqlite"
    with (
        DiscoveryLibrary(path, context="owner") as owner,
        DiscoveryLibrary(path, context="reader") as reader,
        DiscoveryLibrary(path, context="reader") as writer,
    ):
        first = save(owner, share_with=("reader",))
        with pytest.raises(KeyError):
            reader.get(first.root)
        writer.import_bundle(
            owner.export([first.root], destination="reader"), trusted_source="owner"
        )
        assert reader.get(first.root) == first
        child = save(writer, run_id="child", evidence=(first.record.ref,))
        leaf = save(writer, run_id="leaf", evidence=(child.record.ref,))
        replica = writer.replicate(first, family="curve", run_id="fresh", gain=2)
        assert reader.history() == (first, child, leaf, replica)
        assert reader.get(leaf.root) == leaf
        writer.invalidate(first, reason="source no longer applicable")
        with pytest.raises(KeyError):
            reader.get(leaf.root)
        assert reader.history() == (replica,)
        assert reader.history(include_invalid=True) == (first, child, leaf, replica)
        assert owner.get(first.root) == first


def test_native_reader_respects_rollback_closed_store_and_prior_encodings() -> None:
    with SQLiteKnowledgeStore() as store, DiscoveryLibrary(store, context="test") as library:
        first = save(library)
        db = store._connection
        with db:
            # The established decoder accepts equivalent JSON whitespace.
            db.execute("UPDATE knowledge_records SET serialized = ' ' || serialized")
        returned = library.get(first.root)
        assert returned == first
        object.__setattr__(returned, "gain", -1)
        assert library.get(first.root) == first
        db.execute("UPDATE knowledge_occurrences SET valid=0")
        assert not library.history()
        db.rollback()
        assert library.history() == (first,)
    with pytest.raises(RuntimeError, match="closed"):
        library.get(first.root)


def test_known_root_checks_import_receipts_and_non_observation_support() -> None:
    with (
        SQLiteKnowledgeStore() as store,
        DiscoveryLibrary(store, context="owner") as source,
        DiscoveryLibrary(store, context="test") as library,
    ):
        claim = Claim(statement="The test population is current")
        store.put(claim)
        first = save(library, evidence=(claim.ref,))
        store.put(first.record, source_run_id="duplicate")
        assert library.history() == (first,)
        library.invalidate(claim.ref, reason="obsolete")
        assert not library.history()
        current = save(library, run_id="current")
        hidden = save(source)
        store.put(
            Observation(
                kind="discovery.import.v1",
                source_refs=(hidden.record.ref,),
                value=dict(
                    context="test", source="owner", serialized=serialize_record(hidden.record)
                ),
            )
        )
        with pytest.raises(ValueError, match="grant"):
            library.get(current.root)


@pytest.mark.parametrize(
    ("statement", "match"),
    [
        ("UPDATE knowledge_occurrences SET source_run_id=' ' WHERE record_root=?", "source run"),
        ("UPDATE knowledge_occurrences SET stored_at=' ' WHERE record_root=?", "stored at"),
        ("UPDATE knowledge_occurrences SET valid=3 WHERE record_root=?", "validity"),
        ("UPDATE knowledge_records SET record_type='claim' WHERE root=?", "root/type"),
        ("UPDATE knowledge_records SET schema_version=9 WHERE root=?", "schema version"),
        ("INSERT INTO knowledge_targets VALUES (?, 'wrong')", "projection"),
    ],
)
def test_known_root_still_validates_unrelated_invalid_occurrences(
    statement: str, match: str
) -> None:
    with SQLiteKnowledgeStore() as store, DiscoveryLibrary(store, context="test") as library:
        first = save(library)
        hidden = Observation(kind="unrelated", value=True)
        store.put(hidden, valid=False)
        assert library.get(first.root) == first
        db = store._connection
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute(statement, (hidden.root,))
        with pytest.raises(ValueError, match=match):
            library.get(first.root)
        db.rollback()
        assert library.get(first.root) == first


def test_subclass_query_remains_authoritative() -> None:
    class Filtered(SQLiteKnowledgeStore):
        def query(self, query: KnowledgeQuery | None = None) -> tuple[StoredKnowledge, ...]:
            assert query == KnowledgeQuery(record_types=("observation",), valid=True)
            return super().query(query)[:1]

    with Filtered() as store, DiscoveryLibrary(store, context="test") as library:
        first = save(library)
        last = save(library, run_id="last")
        assert library.history() == (last,)
        with pytest.raises(KeyError):
            library.get(first.root)
