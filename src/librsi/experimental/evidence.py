"""Split ownership and exposure histories without retaining held-out payloads."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from ..identity import digest


def _name(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError("supply a nonempty identity without surrounding whitespace")
    return value


def _case_identity(case: Any) -> tuple[str, str]:
    # Ignore a cosmetic id change when comparing payloads. A declared payload
    # also keeps changes to external answers from disguising repeated inputs.
    identifier = None
    payload = case
    if hasattr(case, "case_id") and hasattr(case, "payload"):
        identifier, payload = case.case_id, case.payload
    elif isinstance(case, Mapping):
        keys = ("case_id", "task_id", "id")
        identifier = next((case[key] for key in keys if key in case), None)
        features = {key: value for key, value in case.items() if key not in keys}
        payload = case.get("payload", features or case)
    if isinstance(identifier, str):
        _name(identifier)
    return digest(identifier) if identifier is not None else digest(payload), digest(payload)


@dataclass(frozen=True, slots=True)
class _Split:
    ids: tuple[str, ...]
    payloads: tuple[str, ...]
    families: tuple[str, ...]
    protected: bool


@dataclass(frozen=True, slots=True)
class Exposure:
    stage: str
    recipient: str
    purpose: str


@dataclass(slots=True)
class EvidenceLedger:
    """A serializable split registry for a single investigation and its descendants.

    Reserve all splits before any provider calls. Seal a protected split with the
    precommitted candidate and scorer identities before reporting exposure. Hosts
    are responsible for access control, source identity and durable storage.
    """

    _splits: dict[str, _Split] = field(default_factory=dict, init=False)
    _seals: dict[str, tuple[str, ...]] = field(default_factory=dict, init=False)
    _history: list[Exposure] = field(default_factory=list, init=False)

    @property
    def exposures(self) -> tuple[Exposure, ...]:
        return tuple(self._history)

    @property
    def _checkpoint_revision(self) -> int:
        # Reservations and seals are immutable once installed. Every change
        # appends an entry to one of these collections, including repeated reads.
        return len(self._splits) + len(self._seals) + len(self._history)

    def reserve(
        self,
        stage: str,
        cases: Sequence[Any],
        *,
        families: Sequence[str] | None = None,
        protected: bool | None = None,
    ) -> str:
        """Reject cross-stage overlap by id, payload or host-defined family.

        More than one distinct case can belong to one family within the same
        stage. Treat such cases as correlated observations when estimating effects.
        """
        if isinstance(cases, (str, bytes)) or not isinstance(cases, Sequence) or not cases:
            raise ValueError("reserve a nonempty sequence of cases")
        if families is not None and (
            not isinstance(families, Sequence)
            or isinstance(families, str)
            or len(families) != len(cases)
        ):
            raise ValueError("supply one family per case")
        keys = [_case_identity(case) for case in cases]
        return self._reserve(
            _name(stage),
            _Split(
                tuple(item[0] for item in keys),
                tuple(item[1] for item in keys),
                tuple(digest(_name(name)) for name in families) if families is not None else (),
                stage not in {"training", "development"} if protected is None else protected,
            ),
        )

    def _reserve(self, stage: str, split: _Split) -> str:
        n = len(split.ids)
        if (
            not n
            or len(set(split.ids)) != n
            or len(split.payloads) != n
            or len(set(split.payloads)) != n
            or len(split.families) not in (0, n)
            or type(split.protected) is not bool
        ):
            raise ValueError(
                "split requires distinct case ids and payloads, aligned families and a protection flag"
            )
        if stage in self._splits and self._splits[stage] != split:
            raise ValueError("a reservation cannot be changed after it is made")
        for other, reserved in self._splits.items():
            if stage != other and (
                not set(reserved.ids).isdisjoint(split.ids)
                or not set(reserved.payloads).isdisjoint(split.payloads)
                or not set(reserved.families).isdisjoint(split.families)
            ):
                raise ValueError(
                    f"evidence overlap between {stage} and {other}, use disjoint cases and families"
                )
        self._splits[stage] = split
        return digest([stage, asdict(split)])

    def seal(self, stage: str, *, candidates: Sequence[str], scorer: str) -> str:
        """Freeze the complete comparison family, including the scorer revision."""
        if stage not in self._splits or not candidates or isinstance(candidates, str):
            raise ValueError("seal a reserved stage against at least one candidate")
        refs = tuple(sorted(_name(value) for value in candidates))
        if len(set(refs)) != len(refs):
            raise ValueError("predeclared candidates must be distinct")
        binding = (_name(scorer), *refs)
        if self._seals.setdefault(stage, binding) != binding:
            raise ValueError("cannot change a sealed comparison, reserve fresh evidence")
        return digest([stage, asdict(self._splits[stage]), binding])

    def expose(self, stage: str, recipient: str, *, purpose: str) -> Exposure:
        """Record every read, including repeated analysis of the same split."""
        if stage not in self._splits or purpose not in {"development", "assessment", "audit"}:
            raise ValueError("exposure requires a reserved split and an explicit purpose")
        if self._splits[stage].protected and (purpose == "development" or stage not in self._seals):
            raise ValueError(
                "protected evidence requires a sealed comparison and non-development use"
            )
        row = Exposure(stage, _name(recipient), purpose)
        self._history.append(row)
        return row

    def to_dict(self) -> dict[str, Any]:
        data = {
            "version": 1,
            "splits": {key: asdict(split) for key, split in self._splits.items()},
            "seals": dict(self._seals),
            "exposures": [asdict(row) for row in self._history],
        }
        return {**data, "root": digest(data)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> EvidenceLedger:
        """Verify the envelope and replay the exact reservation and exposure rules."""
        document = dict(data)
        expected = document.pop("root", None)
        if expected != digest(document) or document.get("version") != 1:
            raise ValueError("invalid evidence ledger version or digest")
        value = cls()
        for stage, descriptor in data["splits"].items():

            def hashes(key: str, row: Mapping[str, Any] = descriptor) -> tuple[str, ...]:
                items = tuple(row[key])
                # Equality during overlap checks uses the exact lowercase
                # digest text produced when the split was first reserved.
                if any(
                    not isinstance(item, str)
                    or len(item) != 64
                    or not set(item).issubset("0123456789abcdef")
                    for item in items
                ):
                    raise ValueError("invalid split fingerprint")
                return items

            value._reserve(
                _name(stage),
                _Split(
                    hashes("ids"), hashes("payloads"), hashes("families"), descriptor["protected"]
                ),
            )
        for stage, seal in data["seals"].items():
            value.seal(stage, candidates=seal[1:], scorer=seal[0])
        for exposure in data["exposures"]:
            value.expose(**exposure)
        if expected != value.to_dict()["root"]:
            raise ValueError("inconsistent evidence ledger")
        return value
