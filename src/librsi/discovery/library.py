"""Persistent discovery, transfer and invalidation over the native KnowledgeStore."""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict, deque
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from pathlib import Path
from statistics import fmean, stdev
from typing import Any

from ..experimental.evidence import _case_identity
from ..identity import FrozenMap, canonical_json, digest
from ..knowledge import KnowledgeQuery, KnowledgeStore, KnowledgeWrite
from ..records import Observation, RecordRef, deserialize_record, serialize_record
from ..resources import Ledger
from ..sqlite_knowledge import SQLiteKnowledgeStore
from .records import DISCOVERY, Discovery, label, labels, number, subset
from .retrieval import Generalization, _claim_evidence, consolidate, relevance

_IMPORT = "discovery.import.v1"
_INVALID = "discovery.invalidate.v1"
_TRANSFER = "discovery.transfer.v1"
_BUNDLE = "librsi.discovery.v1"
type _Measurements = dict[RecordRef, tuple[RecordRef, ...]]


def _fingerprints(case: FrozenMap) -> dict[str, str]:
    root = digest(case)
    identity, payload = _case_identity(case)
    if identity == payload == root:
        return {"case": root}
    return {"case": root, "identity": identity, "payload": payload}


def _case_refs(row: Mapping[str, Any]) -> tuple[RecordRef, ...]:
    # Older measurements retain only the digest of the complete case.
    whole = RecordRef("transfer.input", row["case"])
    if "identity" not in row:
        return (whole,)
    return (
        whole,
        RecordRef("transfer.id", row["identity"]),
        RecordRef("transfer.input", row["payload"]),
    )


def _read_discovery(text: str) -> Discovery:
    record = deserialize_record(text)
    if not isinstance(record, Observation) or serialize_record(record) != text:
        raise ValueError("a bundle must contain canonical discovery observations")
    return Discovery.from_record(record)


class DiscoveryLibrary:
    """A context-scoped library. Only explicitly imported foreign rows are visible.

    This consumer of the native store does not execute, trust or activate procedures.
    Authenticating hosts and providing comparable gains are caller responsibilities.
    """

    def __init__(self, path: str | Path | KnowledgeStore = ":memory:", *, context: str) -> None:
        self.context = label(context)
        self._owned = isinstance(path, (str, Path))
        self._store: KnowledgeStore = (
            SQLiteKnowledgeStore(path) if isinstance(path, (str, Path)) else path
        )
        if not isinstance(self._store, KnowledgeStore):
            raise TypeError("expected a KnowledgeStore or SQLite path")

    def __enter__(self) -> DiscoveryLibrary:
        return self

    def close(self) -> None:
        if self._owned:
            self._store.close()

    def __exit__(self, *args: object) -> None:
        self.close()

    def _inventory(
        self, *, include_invalid: bool = True, measurements: _Measurements | None = None
    ) -> tuple[dict[str, Discovery], set[RecordRef]]:
        """Read visible discoveries and local withdrawals in the same store snapshot."""
        if type(self._store) is SQLiteKnowledgeStore:
            records = self._store._observations()
        else:
            query = KnowledgeQuery(record_types=("observation",), valid=True)
            records = tuple(
                saved.record
                for saved in reversed(self._store.query(query))
                if isinstance(saved.record, Observation)
            )
        entries: dict[str, Discovery] = {}
        invalid: set[RecordRef] = set()
        for record in records:
            if record.kind == _TRANSFER and measurements is not None:
                if record.value["context"] == self.context:
                    measurements[record.ref] = tuple(
                        ref for row in record.value["rows"] for ref in _case_refs(row)
                    )
                continue
            if record.kind not in {
                DISCOVERY,
                _IMPORT,
                _INVALID,
            }:
                continue
            if record.value["context"] != self.context:
                continue
            if record.kind == _INVALID:
                invalid.update(record.source_refs)
                continue
            if record.kind == _IMPORT:
                entry = _read_discovery(record.value["serialized"])
                if (
                    record.source_refs != (entry.record.ref,)
                    or entry.context != record.value["source"]
                    or self.context not in entry.share_with
                ):
                    raise ValueError("import receipt does not match its grant")
            else:
                entry = Discovery.from_record(record)
            entries[entry.root] = entry
        # Evidence dependencies invalidate transitively. A fresh independent
        # replication keeps its source as provenance, not supporting evidence.
        if not include_invalid and invalid:
            dependents: dict[RecordRef, list[RecordRef]] = defaultdict(list)
            for entry in entries.values():
                for ref in entry.evidence:
                    dependents[ref].append(entry.record.ref)
            pending = deque(invalid)
            while pending:
                ref = pending.popleft()
                if ref.record_type == "observation":
                    entries.pop(ref.root, None)
                pending.extend(dependents.pop(ref, ()))
        return entries, invalid

    def history(self, *, include_invalid: bool = False) -> tuple[Discovery, ...]:
        """Inspect distinct attempts, including failures, in original recording order."""
        entries, _ = self._inventory(include_invalid=include_invalid)
        return tuple(entries.values())

    def get(self, root: str) -> Discovery:
        """Resolve an applicable library identity within the current context."""
        for entry in self.history():
            if entry.root == root:
                return entry
        raise KeyError(root)

    def _append(self, entry: Discovery, *, measurement: Observation | None = None) -> Discovery:
        existing = self._store.get(entry.root)
        if existing is None:
            writes = [KnowledgeWrite(entry.record, source_run_id=entry.run_id)]
            if measurement is not None:
                writes.insert(0, KnowledgeWrite(measurement, source_run_id=entry.run_id))
            self._store.put_many(writes)
        elif existing.to_dict() != entry.record.to_dict():
            raise ValueError("discovery root already exists with different bytes")
        return entry

    def record(
        self,
        *,
        kind: str,
        family: str,
        procedure: Mapping[str, Any],
        gain: float | None,
        run_id: str,
        features: Mapping[str, Any] | None = None,
        requirements: Mapping[str, Any] | None = None,
        dependencies: Mapping[str, str] | None = None,
        description: str = "",
        limitations: Sequence[str] = (),
        evidence: Sequence[RecordRef] = (),
        share_with: Sequence[str] = (),
        failure: str | None = None,
        cost: float | None = None,
        uncertainty: float | None = None,
    ) -> Discovery:
        """Retain a portable version and measured gain, or an unresolved hypothesis."""
        entry = Discovery(
            context=self.context,
            kind=kind,
            run_id=run_id,
            family=family,
            procedure=FrozenMap(procedure),
            gain=gain,
            evidence=tuple(evidence),
            features=FrozenMap(features),
            requirements=FrozenMap(requirements),
            dependencies=FrozenMap(dependencies),
            description=description,
            limitations=labels(limitations),
            share_with=labels(share_with),
            failure=failure,
            cost=cost,
            uncertainty=uncertainty,
        )
        return self._append(entry)

    def invalidate(self, source: Discovery | RecordRef, *, reason: str) -> Observation:
        """Invalidate a discovery or any typed source of its supporting evidence."""
        ref = source.record.ref if isinstance(source, Discovery) else source
        if not any(
            ref in (row.record.ref, *row.evidence) for row in self.history(include_invalid=True)
        ):
            raise ValueError("unknown discovery or evidence")
        marker = Observation(
            kind=_INVALID,
            value={"context": self.context, "reason": label(reason)},
            source_refs=(ref,),
        )
        self._store.put(marker)
        return marker

    def consolidate(self) -> tuple[Generalization, ...]:
        measurements: _Measurements = {}
        entries, _ = self._inventory(include_invalid=False, measurements=measurements)
        return consolidate(tuple(entries.values()), measurements=measurements)

    def _applicable(
        self,
        kind: str,
        family: str,
        features: Mapping[str, Any] | None,
        dependencies: Mapping[str, str] | None,
    ) -> list[Discovery]:
        label(kind)
        label(family)
        return [
            row
            for row in self.history()
            if row.kind == kind
            and subset(row.requirements, features or {})
            and subset(row.dependencies, dependencies or {})
        ]

    def retrieve(
        self,
        *,
        kind: str,
        family: str,
        features: Mapping[str, Any] | None = None,
        dependencies: Mapping[str, str] | None = None,
        query: str = "",
        structure: Mapping[str, Any] | None = None,
        semantic_similarity: Callable[[str, str], float] | None = None,
        limit: int | None = None,
    ) -> tuple[Discovery, ...]:
        """Retrieve applicable evidence including counterexamples and alternatives."""
        if limit is not None and (type(limit) is not int or limit < 0):
            raise ValueError("invalid discovery limit")
        rows = self._applicable(kind, family, features, dependencies)
        return tuple(
            sorted(
                reversed(rows),
                key=lambda row: relevance(
                    row,
                    family=family,
                    features=features or {},
                    query=query,
                    structure=structure,
                    semantic_similarity=semantic_similarity,
                ),
                reverse=True,
            )[:limit]
        )

    def recommend(
        self,
        *,
        kind: str,
        family: str,
        features: Mapping[str, Any] | None = None,
        dependencies: Mapping[str, str] | None = None,
        limit: int = 3,
    ) -> tuple[Discovery, ...]:
        """Offer distinct procedures, withholding locally unsuccessful transfers."""
        if type(limit) is not int or limit < 0:
            raise ValueError("invalid discovery limit")
        rows = self._applicable(kind, family, features, dependencies)
        # Most recent local evidence for the requested family takes priority
        # over imported results or a good score measured in another family.
        local = {
            row.procedure_id: row
            for row in rows
            if row.family == family and row.context == self.context
        }
        candidates = {row.procedure_id: row for row in rows}
        candidates.update({row.procedure_id: row for row in rows if row.family == family})
        candidates.update(local)
        ranked = sorted(
            (row for row in candidates.values() if row.promising),
            key=lambda row: relevance(
                row,
                family=family,
                features=features or {},
                query="",
                structure=None,
                semantic_similarity=None,
            ),
            reverse=True,
        )
        return tuple(ranked[:limit])

    def _owner(self, source: Discovery) -> AbstractContextManager[None]:
        if type(self._store) is SQLiteKnowledgeStore:
            return self._store._replication_owner(self.context, source.procedure_id)
        return nullcontext()

    def _replication(
        self,
        source: Discovery,
        run_id: str,
        evidence: Sequence[RecordRef],
        *,
        exact_root: str | None = None,
    ) -> None:
        support: _Measurements = {}
        entries, invalid = self._inventory(measurements=support if evidence else None)
        if entries.get(source.root) != source:
            raise ValueError("unknown discovery in this context")
        if exact_root in entries:
            return  # An exact retry supplies no new evidence and cannot undo withdrawal.
        procedure = source.procedure_id
        prior = [row for row in entries.values() if row.procedure_id == procedure]
        if run_id == source.run_id or any(
            row.context == self.context and row.run_id == run_id for row in prior
        ):
            raise ValueError("replication requires an independent run")
        if evidence:
            support.update((row.record.ref, row.evidence) for row in entries.values())
            claimed: set[RecordRef] = set()
            _claim_evidence((row.record.ref for row in prior), support, claimed)
            claimed.update(invalid)
            if _claim_evidence(evidence, support, claimed):
                raise ValueError("replication requires independent, current evidence")

    def replicate(
        self,
        source: Discovery,
        *,
        family: str,
        run_id: str,
        gain: float | None,
        features: Mapping[str, Any] | None = None,
        dependencies: Mapping[str, str] | None = None,
        evidence: Sequence[RecordRef] = (),
        failure: str | None = None,
        cost: float | None = None,
        uncertainty: float | None = None,
    ) -> Discovery:
        """Record a new measurement of the identical procedure in another context."""
        entry = Discovery(
            context=self.context,
            kind=source.kind,
            family=family,
            run_id=run_id,
            procedure=source.procedure,
            gain=gain,
            parent=source.record.ref,
            dependencies=source.dependencies if dependencies is None else FrozenMap(dependencies),
            features=FrozenMap(features),
            requirements=source.requirements,
            limitations=source.limitations,
            description=source.description,
            evidence=tuple(evidence),
            failure=failure,
            cost=cost,
            uncertainty=uncertainty,
        )
        with self._owner(source):
            self._replication(source, run_id, entry.evidence, exact_root=entry.root)
            return self._append(entry)

    def test_transfer(
        self,
        source: Discovery,
        *,
        family: str,
        run_id: str,
        baseline: Mapping[str, Any],
        cases: Sequence[Mapping[str, Any]],
        evaluate: Callable[[FrozenMap, FrozenMap], float],
        ledger: Ledger,
        features: Mapping[str, Any] | None = None,
        dependencies: Mapping[str, str] | None = None,
    ) -> Discovery:
        """Measure matched downstream utility on fresh cases supplied by the host."""
        label(family)
        if not subset(source.requirements, features or {}):
            raise ValueError("transfer violates procedure requirements")
        control = FrozenMap(baseline)
        samples = tuple(FrozenMap(case) for case in cases)
        if len(samples) < 2:
            raise ValueError("transfer requires distinct matched cases")
        fingerprints = tuple(_fingerprints(case) for case in samples)
        refs: set[RecordRef] = set()
        for fingerprint in fingerprints:
            marks = _case_refs(fingerprint)
            if not refs.isdisjoint(marks):
                raise ValueError("transfer requires distinct matched cases")
            refs.update(marks)
        with self._owner(source):
            self._replication(source, label(run_id), tuple(refs))
            if digest(control) == digest(source.procedure):
                raise ValueError("transfer needs a different baseline")
            tab = ledger.child(f"transfer:{run_id}")
            rows = []
            deltas = []
            for index, case in enumerate(samples):
                scores = {}
                # Counterbalance arm order across successive cases.
                arms = (("baseline", control), ("procedure", source.procedure))
                for name, procedure in arms if index % 2 == 0 else reversed(arms):
                    tab.charge(evaluations=1)
                    scores[name] = number(evaluate(procedure, case))
                    tab.check()
                deltas.append(scores["procedure"] - scores["baseline"])
                rows.append({**fingerprints[index], **scores})
            measurement = Observation(
                kind=_TRANSFER,
                value={
                    "context": self.context,
                    "run_id": run_id,
                    "control": control,
                    "rows": rows,
                    "family": family,
                },
                lineage=(source.record.ref,),
            )
            entry = Discovery(
                context=self.context,
                kind=source.kind,
                family=family,
                run_id=run_id,
                procedure=source.procedure,
                gain=fmean(deltas),
                parent=source.record.ref,
                dependencies=source.dependencies
                if dependencies is None
                else FrozenMap(dependencies),
                features=FrozenMap(features),
                requirements=source.requirements,
                limitations=source.limitations,
                description=source.description,
                evidence=(measurement.ref,),
                uncertainty=stdev(deltas) / math.sqrt(len(deltas)),
            )
            return self._append(entry, measurement=measurement)

    def export(self, roots: Sequence[str], *, destination: str) -> str:
        """Export only explicitly granted entries owned by this context."""
        rows = {row.root: row for row in self.history()}
        selected = []
        for root in labels(roots):
            row = rows.get(root)
            if row is None or row.context != self.context or destination not in row.share_with:
                raise PermissionError("discovery not available for this destination")
            selected.append(serialize_record(row.record))
        return canonical_json(
            {
                "schema": _BUNDLE,
                "source": self.context,
                "destination": label(destination),
                "records": selected,
            }
        )

    def import_bundle(
        self, text: str, *, trusted_source: str, expected_digest: str | None = None
    ) -> tuple[Discovery, ...]:
        """Import a bundle from a caller-authenticated channel as scoped receipts."""
        if (
            expected_digest is not None
            and hashlib.sha256(text.encode()).hexdigest() != expected_digest
        ):
            raise ValueError("bundle digest mismatch")
        body = json.loads(text)
        if (
            not isinstance(body, dict)
            or set(body) != {"schema", "source", "destination", "records"}
            or body["schema"] != _BUNDLE
            or not isinstance(body["records"], list)
            or canonical_json(body) != text
        ):
            raise ValueError("invalid discovery bundle")
        if body["source"] != label(trusted_source) or body["destination"] != self.context:
            raise PermissionError("incorrect source or destination")
        entries = tuple(_read_discovery(value) for value in body["records"])
        writes = []
        for entry in entries:
            if entry.context != trusted_source or self.context not in entry.share_with:
                raise PermissionError("discovery is missing a source grant")
            receipt = Observation(
                kind=_IMPORT,
                source_refs=(entry.record.ref,),
                value={
                    "context": self.context,
                    "source": trusted_source,
                    "serialized": serialize_record(entry.record),
                },
            )
            if self._store.get(receipt.root) is None:
                writes.append(KnowledgeWrite(receipt, source_run_id=entry.run_id))
        self._store.put_many(writes)
        return entries
