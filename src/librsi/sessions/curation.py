"""Bounded case preparation with entity, ancestry and time isolation."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ..experimental import EvidenceLedger, sample_balance
from ..experimental.evidence import _name
from ..identity import digest
from ..resources import Ledger
from .inputs import Case, Cohort, Cohorts


def exposure_manifest(cohorts: Cohorts) -> dict[str, Any]:
    """Private restart input. The public session report only needs its digest."""
    data = {
        "registry": cohorts.reserve().to_dict(),
        "cohorts": cohorts.root,
        "ancestry": sorted(
            {digest(a) for c in cohorts.all for case in c.cases for a in case.ancestors}
        ),
        "sources": list(cohorts.provenance.get("originals", ())),
    }
    if cohorts._prior:
        data["inherited"] = {key: list(values) for key, values in cohorts._prior.items()}
    return {**data, "root": digest(data)}


def _previous(manifests: Sequence[Mapping[str, Any]]) -> tuple[set[str], set[str]]:
    marked: set[str] = set()
    families: set[str] = set()
    for manifest in manifests:
        data = dict(manifest)
        if data.pop("root", None) != digest(data):
            raise ValueError("invalid prior exposure manifest")
        registry = EvidenceLedger.from_dict(data["registry"])
        for split in registry.to_dict()["splits"].values():
            marked.update("id:" + value for value in split["ids"])
            marked.update("payload:" + value for value in split["payloads"])
            families.update(split["families"])
        marked.update("payload:" + value for value in data["sources"])
        marked.update("id:" + value for value in data["ancestry"])
        # Store one flattened exclusion set, never a recursively nested
        # catalog of all earlier snapshots.
        if "inherited" in data:
            marked.update(data["inherited"]["marks"])
            families.update(data["inherited"]["families"])
    return marked, families


@dataclass(frozen=True)
class CaseSource:
    """An approved immutable snapshot. Requested sizes count independent entities."""

    name: str
    version: str
    cases: Sequence[Case]
    permitted: bool = False

    def __post_init__(self) -> None:
        _name(self.name)
        _name(self.version)
        rows = tuple(self.cases)
        if not rows or any(not isinstance(row, Case) for row in rows):
            raise ValueError("identify source cases and their provenance")
        object.__setattr__(self, "cases", rows)

    def curate(
        self,
        *,
        development: int,
        confirmations: Sequence[int],
        verifications: Sequence[int] = (),
        audits: Sequence[int] = (),
        monitoring: Sequence[int] = (),
        stress: Sequence[Cohort] = (),
        seed: int = 0,
        as_of: int | None = None,
        previous: Sequence[Mapping[str, Any]] = (),
        transform: Callable[[Any], Any] | None = None,
        transform_id: str | None = None,
        expected: Mapping[str, float] | None = None,
        ledger: Ledger | None = None,
    ) -> Cohorts:
        if self.permitted is not True:
            raise PermissionError("case source needs explicit permission")
        if transform is not None and (
            ledger is None or not transform_id or not callable(transform)
        ):
            raise ValueError("a transform requires an implementation identity and shared ledger")
        if transform_id is not None:
            _name(transform_id)
            if transform is None:
                raise ValueError("provide the registered transform implementation")
        if type(seed) is not int or (as_of is not None and type(as_of) is not int):
            raise ValueError("integer seed and time cutoff required")
        blocked, families = _previous(previous)
        groups: dict[str, list[Case]] = defaultdict(list)
        owners: dict[str, str] = {}
        seen: set[str] = set()
        duplicates = 0
        for case in self.cases:
            root = case.root
            if root in seen:
                duplicates += 1
                continue
            seen.add(root)
            group = case.group
            for marker in case._marks():
                if owners.setdefault(marker, group) != group:
                    raise ValueError("shared identity, payload or ancestor requires one entity")
            groups[group].append(case)
        unseen = []
        for key, rows in groups.items():
            if digest(key) in families or any(c._marks() & blocked for c in rows):
                continue
            unseen.append(sorted(rows, key=lambda item: (item.time, item.case_id)))
        unseen.sort(key=lambda rows: (rows[0].time, digest([seed, rows[0].group])))
        cursor = 0
        last_time: int | None = None
        balance = {}

        def take(name: str, count: int) -> Cohort:
            nonlocal cursor, last_time
            if type(count) is not int or count < 1:
                raise ValueError(f"{name} needs a positive independent group count")
            available = len(unseen) - cursor
            if available < count:
                raise ValueError(f"{name} needs {count - available} additional independent groups")
            chosen = unseen[cursor : cursor + count]
            cursor += count
            cohort = Cohort(name, tuple(row for group in chosen for row in group))
            if last_time is not None and min(c.time for c in cohort.cases) < last_time:
                raise ValueError(f"{name} needs later independent groups after earlier entities")
            last_time = max(c.time for c in cohort.cases)
            if expected is not None:
                coverage = sample_balance([c.stratum for c in cohort.cases], expected)
                if coverage.missing:
                    raise ValueError(
                        f"{name} needs cases from strata {', '.join(coverage.missing)}"
                    )
                balance[name] = {
                    "variation": coverage.total_variation,
                    "underrepresented": list(coverage.underrepresented),
                }
            return cohort

        def batches(stage: str, sizes: Sequence[int]) -> tuple[Cohort, ...]:
            return tuple(take(f"{stage}-{i + 1}", size) for i, size in enumerate(sizes))

        prepared = Cohorts(
            take("development", development),
            batches("confirmation", confirmations),
            batches("verification", verifications),
            batches("audit", audits),
            batches("monitor", monitoring),
            source=f"{self.name}@{self.version}",
            seed=seed,
            stress=stress,
            as_of=as_of,
            _prior={"marks": sorted(blocked), "families": sorted(families)} if previous else {},
            provenance={
                "source": digest(sorted(c.root for c in self.cases)),
                "duplicates": duplicates,
                "skipped_groups": len(groups) - len(unseen),
                "previous": [m["root"] for m in previous],
                "balance": balance,
                "transform": transform_id,
                "expected": expected,
            },
        )
        if transform is None:
            return prepared
        # Validate every split before a single transformation is allowed.
        assert ledger is not None

        def convert(cohort: Cohort) -> Cohort:
            transformed = []
            for case in cohort.cases:
                ledger.charge(compute_units=1)
                payload = transform(case.payload)
                marker = "payload:" + digest(payload)
                if marker in blocked:
                    raise ValueError("a transformed input overlaps earlier evidence")
                if owners.get(marker, case.group) != case.group:
                    raise ValueError("a transformed input uses another entity's source")
                transformed.append(replace(case, payload=payload))
            return Cohort(cohort.name, transformed)

        return replace(
            prepared,
            development=convert(prepared.development),
            confirmations=tuple(map(convert, prepared.confirmations)),
            verifications=tuple(map(convert, prepared.verifications)),
            audits=tuple(map(convert, prepared.audits)),
            monitoring=tuple(map(convert, prepared.monitoring)),
            provenance={
                **prepared.provenance,
                "originals": sorted(digest(case.payload) for c in prepared.all for case in c.cases),
            },
        )


def generate_stress(
    name: str, generator: Callable[[int, int], Case], *, count: int, seed: int, ledger: Ledger
) -> Cohort:
    """A generator registered by the host cannot turn generated rows into live evidence."""
    _name(name)
    if type(count) is not int or count <= 0 or type(seed) is not int:
        raise ValueError("supply a bounded positive case count and integer seed")
    rows = []
    for index in range(count):
        ledger.charge(compute_units=1)
        row = generator(seed, index)
        if not isinstance(row, Case) or not row.ancestors:
            raise ValueError("generated stress cases need source ancestry")
        rows.append(replace(row, synthetic=True))
    return Cohort(f"{name}-{seed}", rows)
