"""Typed support edges visible in a single discovery-library read."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Mapping
from dataclasses import dataclass, field

from ..records import Observation, RecordRef
from .records import Discovery
from .retrieval import _claim_evidence


@dataclass(slots=True)
class LocalSupport:
    """Index host measurements without copying their payloads into discoveries."""

    context: str
    sources: dict[RecordRef, tuple[RecordRef, ...]] = field(default_factory=dict)
    invalid: set[RecordRef] = field(default_factory=set)

    def observe(self, record: Observation) -> None:
        # Only the canonical value binds scope. Neither an occurrence's run
        # name nor non-identity metadata grants access to an observation.
        if not record.source_refs and record.valid:
            return
        if not isinstance(record.value, Mapping) or record.value.get("context") != self.context:
            return
        if not record.valid:
            self.invalid.add(record.ref)
        # A failed measurement can still have exposed the underlying sample.
        if record.source_refs:
            self.sources[record.ref] = record.source_refs

    def supports(self, entries: Mapping[str, Discovery], ref: RecordRef) -> bool:
        """Only a visible discovery or a reachable input can be withdrawn."""
        if ref.record_type == "observation" and ref.root in entries:
            return True
        inputs = (source for entry in entries.values() for source in entry.evidence)
        reachable: set[RecordRef] = set()
        _claim_evidence(inputs, self.sources, reachable)
        return ref in reachable

    def exclude_invalid(self, entries: dict[str, Discovery]) -> None:
        """Propagate withdrawals across support edges, never parent lineage."""
        if not self.invalid:
            return
        dependents: dict[RecordRef, list[RecordRef]] = defaultdict(list)
        for derived, sources in self.sources.items():
            for source in sources:
                dependents[source].append(derived)
        for entry in entries.values():
            for source in entry.evidence:
                dependents[source].append(entry.record.ref)
        pending = deque(self.invalid)
        while pending:
            ref = pending.popleft()
            if ref.record_type == "observation":
                entries.pop(ref.root, None)
            pending.extend(dependents.pop(ref, ()))
