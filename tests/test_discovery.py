"""Knowledge is useful evidence for future search. It never confers authority."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace

import pytest

from librsi.discovery import Discovery, DiscoveryLibrary
from librsi.identity import canonical_json
from librsi.records import Observation, RecordRef
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.sqlite_knowledge import SQLiteKnowledgeStore


def save(library, **overrides):
    return library.record(
        **dict(
            {
                "kind": "strategy",
                "family": "curve",
                "procedure": {"a": 2},
                "gain": 1,
                "run_id": "r1",
                "description": "Fit smooth curves",
                "features": {"shape": "linear"},
            },
            **overrides,
        )
    )


def test_generalize_across_independent_runs_keep_contrary_observations(tmp_path):
    path = tmp_path / "history.sqlite"
    with SQLiteKnowledgeStore(path) as store:
        store.put(Observation(kind="unrelated", value=True))
        with DiscoveryLibrary(store, context="local") as lib:
            first = save(lib, evidence=(Observation(kind="score", value=1).ref,))
            assert save(lib, evidence=first.evidence) == first
            second = lib.replicate(
                first,
                family="speed",
                run_id="r2",
                gain=3,
                features={"shape": "linear", "units": "m"},
            )
            duplicate = save(lib, run_id="r3", evidence=first.evidence, gain=100)
            assert store.get(first.root) == first.record
            bad = save(lib, run_id="r4", gain=-1, failure="drift")
            again = save(lib, run_id="r5", gain=-1, failure="drift")
            pending = save(lib, run_id="r6", gain=None)
            assert lib.recommend(kind="strategy", family="curve") == ()
            assert lib.recommend(kind="strategy", family="speed") == (second,)
            assert (first, second, duplicate, bad, again, pending) == lib.history()
        assert store.get(first.root) == first.record
    with DiscoveryLibrary(path, context="local") as lib:
        (summary,) = lib.consolidate()
        assert summary.families == ("curve", "speed")
        assert summary.common_features == {"shape": "linear"}
        assert summary.gains == (1, 3, -1, -1)
        assert summary.mean_gain == 0.5 and summary.standard_error > 0
        assert summary.overlapping == (duplicate.root,)
        assert summary.unresolved == (pending.root,)
        assert summary.failures == {"drift": 2}
        assert Discovery.from_record(first.record) == first
        assert second.parent == first.record.ref
        assert second.procedure_id == first.procedure_id


def test_relevance_structure_and_revision_filters():
    with DiscoveryLibrary(context="app") as lib:
        first = save(lib, requirements={"shape": "linear"}, dependencies={"evaluator": "2"})
        other = save(lib, procedure={"b": ["sampling"]}, description="Random sampling", run_id="r2")
        kwargs = dict(
            kind="strategy",
            family="f",
            features={"shape": "linear"},
            dependencies={"evaluator": "2"},
        )
        assert lib.retrieve(**kwargs, query="smooth", structure={"a": 0}) == (first, other)
        assert lib.retrieve(
            **kwargs,
            query="sample",
            semantic_similarity=lambda q, d: float("sampling" in d),
            limit=1,
        ) == (other,)
        assert lib.recommend(kind="strategy", family="f") == (other,)
        assert lib.recommend(
            kind="strategy",
            family="f",
            features={"shape": "linear"},
            dependencies={"evaluator": "3"},
        ) == (other,)
        assert lib.recommend(**kwargs, limit=0) == ()
        with pytest.raises(ValueError):
            lib.retrieve(**kwargs, limit=-1)
        with pytest.raises(ValueError):
            lib.recommend(**kwargs, limit=-1)
        assert lib.recommend(kind="evaluator", family="f") == ()


def test_transitive_invalidation_and_independent_requalification():
    with DiscoveryLibrary(context="local") as lib:
        trial = Observation(kind="comparison", value=True)
        first = save(lib, evidence=(trial.ref,))
        second = save(lib, run_id="r2", evidence=(first.record.ref,), procedure={"a": 3})
        save(lib, run_id="r3", evidence=(second.record.ref,), kind="algorithm")
        lib.invalidate(trial.ref, reason="stale label")
        assert not lib.history() and len(lib.history(include_invalid=True)) == 3
        with pytest.raises(ValueError, match="independent"):
            lib.replicate(first, run_id=first.run_id, family="curve", gain=1)
        with pytest.raises(ValueError, match="independent"):
            lib.replicate(first, run_id="r4", family="curve", gain=1, evidence=first.evidence)
        independent = lib.replicate(
            first, family="curve", run_id="r4", gain=4, dependencies={"score": "2"}
        )
        assert lib.get(independent.root) == independent
        with pytest.raises(KeyError):
            lib.get(first.root)
        assert (
            lib.replicate(first, family="curve", run_id="r4", gain=4, dependencies={"score": "2"})
            == independent
        )
        assert lib.history() == (independent,)
        assert not lib.recommend(kind="strategy", family="curve")
        assert lib.recommend(kind="strategy", family="curve", dependencies={"score": "2"}) == (
            independent,
        )
        with pytest.raises(ValueError, match="unknown"):
            lib.invalidate(Observation(kind="x", value=1).ref, reason="unseen")
        lib.invalidate(independent, reason="superseded")
        assert not lib.history()


def test_import_permissions_atomic_failure_and_safe_reopen(tmp_path):
    with DiscoveryLibrary(context="a") as source:
        grant = save(source, share_with=("b", "c"))
        hidden = save(source, run_id="r2")
        with pytest.raises(PermissionError):
            source.export([hidden.root], destination="b")
        bundle = source.export([grant.root], destination="b")
    path = tmp_path / "import.sqlite"
    with DiscoveryLibrary(path, context="b") as reader:
        with pytest.raises(PermissionError):
            reader.import_bundle(bundle, trusted_source="c")
        with pytest.raises(ValueError, match="digest"):
            reader.import_bundle(bundle, trusted_source="a", expected_digest="bad")
        altered = json.loads(bundle)
        altered["records"].append(canonical_json(hidden.record.to_dict()))
        with pytest.raises(PermissionError, match="source grant"):
            reader.import_bundle(canonical_json(altered), trusted_source="a")
        assert not reader.history()
        with pytest.raises(ValueError, match="invalid"):
            reader.import_bundle("{}", trusted_source="a")
        altered["records"][1] += " "
        with pytest.raises(ValueError, match="canonical"):
            reader.import_bundle(canonical_json(altered), trusted_source="a")
        checksum = hashlib.sha256(bundle.encode()).hexdigest()
        for _ in range(2):
            assert reader.import_bundle(bundle, trusted_source="a", expected_digest=checksum) == (
                grant,
            )
        with pytest.raises(PermissionError):
            reader.export((grant.root,), destination="c")
    with DiscoveryLibrary(path, context="c") as reader:
        assert not reader.history()
        with pytest.raises(PermissionError):
            reader.import_bundle(bundle, trusted_source="a")
        with pytest.raises(ValueError, match="unknown"):
            reader.replicate(grant, family="curve", run_id="r2", gain=1)
    with DiscoveryLibrary(path, context="b") as reader:
        assert reader.recommend(kind="strategy", family="line") == (grant,)
        reader.replicate(grant, family="line", run_id="r2", gain=-1)
        assert reader.recommend(kind="strategy", family="line") == ()
        assert reader.recommend(kind="strategy", family="curve") == (grant,)


def test_matched_transfer_charges_each_case_and_suppresses_negative_transfer(tmp_path):
    with (
        SQLiteKnowledgeStore(tmp_path / "trials.sqlite") as store,
        DiscoveryLibrary(store, context="study") as lib,
    ):
        original = save(lib, requirements={"shape": "linear"})
        control = {"a": 1}
        ledger = Ledger(Budget(evaluations=8))
        settings = dict(
            baseline=control,
            evaluate=lambda p, c: p["a"] * c["value"],
            ledger=ledger,
            family="linear",
            features={"shape": "linear"},
            dependencies={"cost": "v1"},
        )
        good = lib.test_transfer(
            original, run_id="gain", cases=({"value": 1}, {"value": 2}), **settings
        )
        assert good.gain == 1.5 and good.uncertainty == pytest.approx(0.5)
        measurement = store.get(good.evidence[0].root)
        assert measurement.value["rows"][0]["procedure"] == 2
        assert ledger.usage["evaluations"] == 4
        bad = lib.test_transfer(
            original, run_id="loss", cases=({"value": -2}, {"value": -4}), **settings
        )
        assert bad.gain == -3 and ledger.usage["evaluations"] == 8
        assert (
            lib.recommend(
                kind="strategy",
                family="linear",
                features=settings["features"],
                dependencies=settings["dependencies"],
            )
            == ()
        )
        with pytest.raises(BudgetExceeded):
            lib.test_transfer(
                original, run_id="out", cases=({"value": 5}, {"value": 6}), **settings
            )
        for cases, overrides in [
            (({}, {}), {}),
            (({"v": 1}, {"v": 2}), {"baseline": {"a": 2}}),
            (({}, {}), {"features": {}}),
        ]:
            with pytest.raises(ValueError):
                lib.test_transfer(
                    original, run_id="invalid", cases=cases, **dict(settings, **overrides)
                )
        assert len(lib.history()) == 3


@pytest.mark.parametrize(
    "changes",
    [
        {"kind": " "},
        {"gain": True},
        {"gain": float("nan")},
        {"cost": -1},
        {"dependencies": {"evaluator": ""}},
        {"requirements": {"foo": 1}},
        {"limitations": ("x", "x")},
        {"share_with": "all"},
        {"procedure": {}},
        {"description": False},
    ],
)
def test_discovery_rejects_ambiguous_observations(changes):
    with DiscoveryLibrary(context="checks") as lib:
        with pytest.raises((ValueError, TypeError)):
            save(lib, **changes)
        assert not lib.history()


def test_unknown_discovery_shapes_are_not_authoritative():
    with DiscoveryLibrary(context="checks") as lib:
        pending = save(lib, gain=None)
        (summary,) = lib.consolidate()
        assert not summary.common_features
        assert summary.mean_gain is None and summary.standard_error is None
        with pytest.raises(ValueError):
            replace(pending, parent=RecordRef("metric", "b" * 64))
        with pytest.raises(TypeError):
            replace(pending, requirements=None)
        with pytest.raises(ValueError):
            Discovery.from_record(replace(pending.record, valid=False))
        with pytest.raises(ValueError):
            Discovery.from_record(replace(pending.record, metadata={"extra": True}))
    with pytest.raises(TypeError):
        DiscoveryLibrary(False, context="x")
