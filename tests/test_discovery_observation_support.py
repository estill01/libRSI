"""A host's derived observations may describe one common measurement."""

from __future__ import annotations

from pathlib import Path

import pytest

from librsi.discovery import Discovery, DiscoveryLibrary
from librsi.knowledge import KnowledgeQuery, StoredKnowledge
from librsi.records import Observation, RecordRef
from librsi.sqlite_knowledge import SQLiteKnowledgeStore


def _failure(
    library: DiscoveryLibrary, run: str, evidence: RecordRef, *, share: tuple[str, ...] = ()
) -> Discovery:
    return library.record(
        kind="strategy",
        family="curve",
        procedure={"degree": 2},
        gain=-1,
        run_id=run,
        failure="drift",
        evidence=(evidence,),
        share_with=share,
    )


def _score(name: str, *sources: RecordRef) -> Observation:
    return Observation(kind="score", value={"context": "lab", "label": name}, source_refs=sources)


def test_derived_scores_share_one_failure_and_cannot_replicate_it(tmp_path: Path) -> None:
    path = tmp_path / "measurements.sqlite"
    raw = _score("raw")
    first = _score("first calculation", raw.ref)
    middle = _score("intermediate", raw.ref)
    second = _score("second calculation", middle.ref)
    candidate = _score("proposed replication", middle.ref)
    with (
        SQLiteKnowledgeStore(path) as store,
        DiscoveryLibrary(store, context="lab") as lib,
    ):
        for row in (raw, first, second, candidate):
            store.put(row)
        initial = _failure(lib, "first", first.ref)
        duplicate = _failure(lib, "second", second.ref)
        assert lib.consolidate()[0].failures == {"drift": 2}
        # Completing the missing link through a different connection must
        # affect the next read, including evidence proposed for the first time.
        with SQLiteKnowledgeStore(path) as writer:
            writer.put(middle)
        (report,) = lib.consolidate()
        assert report.failures == {"drift": 1}
        assert report.gains == (-1,) and report.overlapping == (duplicate.root,)
        with pytest.raises(ValueError, match="independent"):
            lib.replicate(
                initial, family="curve", run_id="third", gain=9, evidence=(candidate.ref,)
            )
        assert lib.history() == (initial, duplicate)

        # Neither an observation's lineage nor the replicated discovery's
        # parent supplies measurements for this fresh observation.
        fresh = Observation(
            kind="score",
            value={"context": "lab", "label": "new sample"},
            lineage=(raw.ref,),
        )
        store.put(fresh)
        replica = lib.replicate(
            initial, family="curve", run_id="third", gain=2, evidence=(fresh.ref,)
        )
        descendant = _score("dependent", duplicate.record.ref)
        store.put(descendant)
        dependent = _failure(lib, "fourth", descendant.ref)
        lib.invalidate(raw.ref, reason="stale target labels")

    with DiscoveryLibrary(path, context="lab") as reopened:
        assert reopened.history(include_invalid=True) == (initial, duplicate, replica, dependent)
        assert reopened.history() == (replica,)
        assert reopened.consolidate()[0].gains == (2,)
        assert reopened.recommend(kind="strategy", family="curve") == (replica,)
        with pytest.raises(ValueError, match="independent"):
            reopened.replicate(
                replica, family="curve", run_id="again", gain=10, evidence=(candidate.ref,)
            )


def test_export_grants_no_access_to_host_measurement_ancestry() -> None:
    with (
        SQLiteKnowledgeStore() as store,
        DiscoveryLibrary(store, context="lab") as owner,
        DiscoveryLibrary(store, context="reader") as reader,
    ):
        raw = _score("private sample")
        left, right = (_score(name, raw.ref) for name in ("left", "right"))
        for row in (raw, left, right):
            store.put(row)
        first = _failure(owner, "a", left.ref, share=("reader",))
        next_row = _failure(owner, "b", right.ref, share=("reader",))
        assert owner.consolidate()[0].overlapping == (next_row.root,)
        bundle = owner.export([first.root, next_row.root], destination="reader")
        assert left.root in bundle and right.root in bundle
        assert raw.root not in bundle and "private sample" not in bundle
        reader.import_bundle(bundle, trusted_source="lab")
        assert not reader.consolidate()[0].overlapping
        with pytest.raises(ValueError, match="unknown"):
            reader.invalidate(raw.ref, reason="out of scope")
        owner.invalidate(raw.ref, reason="withdrawn")
        assert not owner.history()
        assert {entry.root for entry in reader.history()} == {first.root, next_row.root}


def test_withdrawal_respects_record_type_and_requires_reachable_inputs() -> None:
    with SQLiteKnowledgeStore() as store, DiscoveryLibrary(store, context="lab") as lib:
        stale = Observation(kind="score", value={"context": "lab"}, valid=False)
        dependent = _score("invalid input", stale.ref)
        distinct = _score("different type", RecordRef("claim", stale.root))
        unrelated = _score("unrelated", _score("not cited").ref)
        for row in (stale, dependent, distinct, unrelated):
            store.put(row)
        invalid = _failure(lib, "one", dependent.ref)
        active = _failure(lib, "two", distinct.ref)
        assert lib.history(include_invalid=True) == (invalid, active)
        assert lib.history() == (active,)
        with pytest.raises(ValueError, match="independent"):
            lib.replicate(active, family="curve", run_id="three", gain=5, evidence=(stale.ref,))
        with pytest.raises(ValueError, match="unknown"):
            lib.invalidate(unrelated.source_refs[0], reason="never cited")
        lib.invalidate(RecordRef("claim", stale.root), reason="withdrawn claim")
        assert not lib.history()


def test_invalid_measurement_keeps_its_exposure_and_late_inputs_revoke_a_score() -> None:
    with SQLiteKnowledgeStore() as store, DiscoveryLibrary(store, context="lab") as lib:
        sample = _score("used")
        failed = Observation(
            kind="score",
            value={"context": "lab", "label": "defective calculation"},
            source_refs=(sample.ref,),
            valid=False,
        )
        alias = _score("another calculation", sample.ref)
        store.put(sample)
        store.put(alias)
        prior = _failure(lib, "initial", failed.ref)
        assert lib.history() == (prior,)
        store.put(failed)
        assert not lib.history()
        with pytest.raises(ValueError, match="independent"):
            lib.replicate(prior, family="curve", run_id="reuse", gain=1, evidence=(alias.ref,))

        # A previously unseen measurement with an invalid input is ineligible
        # even when none of its inputs overlap with the original procedure.
        stale = Observation(kind="other", value={"context": "lab"}, valid=False)
        proposed = _score("new calculation", stale.ref)
        store.put(stale)
        store.put(proposed)
        with pytest.raises(ValueError, match="current"):
            lib.replicate(prior, family="curve", run_id="new", gain=2, evidence=(proposed.ref,))
        assert lib.history(include_invalid=True) == (prior,)


def test_filtered_and_unscoped_observations_stay_opaque_in_a_single_store_snapshot() -> None:
    class Filtered(SQLiteKnowledgeStore):
        queries = 0

        def query(self, query: KnowledgeQuery | None = None) -> tuple[StoredKnowledge, ...]:
            self.queries += 1
            return tuple(s for s in super().query(query) if s.record.root != hidden.root)

        def get(self, root: str):
            assert root != hidden.root, "an independent lookup bypassed the scoped query"
            return super().get(root)

    raw = _score("local")
    hidden = _score("filtered", raw.ref)
    excluded = _score("invalid occurrence", raw.ref)
    unscoped = Observation(
        kind="score", value=1, metadata={"context": "lab"}, source_refs=(raw.ref,)
    )
    store = Filtered()
    with store, DiscoveryLibrary(store, context="lab") as lib:
        for index, row in enumerate((raw, hidden, excluded, unscoped)):
            store.put(row, valid=row is not excluded)
            _failure(lib, str(index), row.ref)
        assert not lib.consolidate()[0].overlapping
        assert store.queries == 1
        lib.invalidate(raw.ref, reason="withdrawn")
        assert [entry.run_id for entry in lib.history()] == ["1", "2", "3"]
        assert store.queries == 3
