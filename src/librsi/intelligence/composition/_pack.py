"""Portable dependency manifests. Content and authority travel separately."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from typing import ClassVar, Self

from ...exchange.contracts import (
    BASES,
    Record,
    Row,
    decode,
    fingerprint,
    nested,
    number,
    one_of,
    symbol,
)
from ...exchange.portable import Receipt
from ...identity import canonical_json, digest
from ...resources import Ledger
from ..production import Product
from ..understanding import Understanding

_LIMIT = 2 * 1024 * 1024
_KINDS = ("portable", "attached", "published", "scoped", "external", "observation")
_RESULTS = ("none", "positive", "negative", "mixed", "inconclusive", "failed")


def _pins(items: Sequence[str], n: int) -> tuple[str, ...]:
    if not isinstance(items, (tuple, list)) or len(items) > n:
        raise ValueError("too many dependencies or evidence pins")
    pins = tuple(sorted(fingerprint(k) for k in items))
    if len(set(pins)) != len(pins):
        raise ValueError("duplicate dependency or evidence pin")
    return pins


@dataclass(frozen=True, slots=True)
class Holder(Record):
    """An additional origin with its own rights, including an external helper."""

    owner: str
    subject: str
    terms: str

    def __post_init__(self) -> None:
        symbol(self.owner)
        fingerprint(self.subject)
        fingerprint(self.terms)


def _references(report: Understanding) -> tuple[str, ...]:
    """Versions whose correction invalidates applicability without merging trial cohorts."""
    return tuple(
        sorted(
            {
                x
                for x in (
                    report.expected_root,
                    report.receipt.package if isinstance(report.receipt, Receipt) else None,
                    report.receipt.release if isinstance(report.receipt, Receipt) else None,
                    report.publication_root,
                    report.projection.source if report.projection else None,
                    report.projection.mapping if report.projection else None,
                    report.subject.root if report.subject else None,
                )
                if x
            }
        )
    )


def _binding(report: Understanding) -> str:
    """Keep representation, scope, subject, omissions and exact release intact."""
    if type(report) is not Understanding:
        raise TypeError("supply a local computational review")
    return digest(
        [
            "librsi.intelligence.representation-binding/v1",
            report.kind,
            report.expected_root,
            report.dependencies,
            report.subject.to_dict() if report.subject else None,
            report.receipt.release if isinstance(report.receipt, Receipt) else None,
            report.publication_root,
            report.projection.to_dict() if report.projection else None,
        ]
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Member(Record):
    """Content identity, provenance and evidence aliases, without the private content."""

    owner: str
    root: str
    kind: str
    binding: str
    terms: str
    finding: str | None = None
    finding_pin: str | None = None
    expires_at: float | None = None
    measured: str = "none"
    basis: str = "none"
    workload: str | None = None
    evidence: tuple[str, ...] = ()
    parents: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    holders: tuple[Holder, ...] = ()

    def __post_init__(self) -> None:
        symbol(self.owner)
        for pin in (self.root, self.binding, self.terms):
            fingerprint(pin)
        one_of(self.kind, _KINDS)
        one_of(self.measured, _RESULTS)
        object.__setattr__(self, "parents", _pins(self.parents, 32))
        object.__setattr__(self, "references", _pins(self.references, 7))
        object.__setattr__(self, "evidence", _pins(self.evidence, 8192))
        if self.root in self.parents:
            raise ValueError("a member cannot inherit from itself")
        if not isinstance(self.holders, (tuple, list)) or len(self.holders) > 32:
            raise ValueError("declare a bounded set of additional rights holders")
        holders = tuple(
            sorted((nested(Holder, h) for h in self.holders), key=lambda h: (h.owner, h.subject))
        )
        if len(set((h.owner, h.subject) for h in holders)) != len(holders):
            raise ValueError("duplicate holder identity")
        object.__setattr__(self, "holders", holders)
        if self.finding is None:
            if (
                self.measured != "none"
                or self.basis != "none"
                or self.workload is not None
                or self.evidence
                or self.kind == "observation"
                or self.expires_at is not None
                or self.finding_pin is not None
            ):
                raise ValueError("a statement alone has no measurement")
            if self.kind != "external" and self.root != self.binding:
                raise ValueError("unbound computational record")
        elif self.kind == "external" or not self.evidence or self.measured == "none":
            raise ValueError("a measurement requires a native product and evidence")
        else:
            fingerprint(self.finding)
            one_of(self.basis, BASES)
            if self.workload is None:
                raise ValueError("identify the original measurement contract")
            fingerprint(self.workload)
            if self.finding_pin is None:
                raise ValueError("identify the full grant and lineage")
            fingerprint(self.finding_pin)
            if self.expires_at is not None:
                number(self.expires_at, 0)

    @classmethod
    def product(
        cls,
        owner: str,
        product: Product,
        *,
        terms: str | None = None,
        holders: tuple[Holder, ...] = (),
    ) -> Self:
        if type(product) is not Product:
            raise TypeError("supply a qualified product")
        return cls(
            owner=owner,
            root=product.root,
            kind=product.report.kind if product.report else "observation",
            binding=_binding(product.report)
            if product.report
            else digest(
                [
                    "librsi.intelligence.observation-binding/v1",
                    product.comparison.root,
                    product.finding.root,
                ]
            ),
            references=_references(product.report) if product.report else (),
            finding=product.finding.root,
            finding_pin=digest(product.finding.to_dict()),
            expires_at=product.finding.expires_at,
            measured=product.verdict,
            basis=product.comparison.basis,
            workload=digest(product.workload.to_dict()),
            evidence=product.evidence_ids,
            parents=product.dependencies,
            holders=holders,
            terms=terms if terms is not None else digest(["owner-only", owner, product.root]),
        )

    @classmethod
    def calculation(
        cls,
        owner: str,
        report: Understanding,
        *,
        terms: str | None = None,
        parents: tuple[str, ...] = (),
        holders: tuple[Holder, ...] = (),
    ) -> Self:
        root = _binding(report)
        return cls(
            owner=owner,
            root=root,
            kind=report.kind,
            binding=root,
            references=_references(report),
            parents=parents,
            holders=holders,
            terms=terms if terms is not None else digest(["owner-only", owner, root]),
        )

    @classmethod
    def external(
        cls,
        owner: str,
        *,
        root: str,
        contract: str,
        terms: str,
        parents: tuple[str, ...] = (),
        holders: tuple[Holder, ...] = (),
    ) -> Self:
        """Retain an opaque document commitment without interpreting its language."""
        return cls(
            owner=owner,
            root=root,
            kind="external",
            binding=fingerprint(contract),
            terms=terms,
            parents=parents,
            holders=holders,
        )

    @property
    def pins(self) -> tuple[str, ...]:
        """Immutable inputs whose withdrawal invalidates this member."""
        return tuple(
            pin
            for pin in (
                self.root,
                self.finding,
                self.finding_pin,
                self.terms,
                self.binding,
                self.workload,
                *self.evidence,
                *self.references,
                *(h.subject for h in self.holders),
                *(h.terms for h in self.holders),
                *self.parents,
            )
            if pin is not None
        )

    def matches(self, report: Understanding) -> bool:
        return (
            self.kind not in ("observation", "external")
            and self.binding == _binding(report)
            and self.kind == report.kind
            and self.references == _references(report)
        )


@dataclass(frozen=True, slots=True)
class Relation(Record):
    """Owner-pinned comparison of two claims under the recipient's assumptions."""

    left: str
    right: str
    kind: str
    basis: str

    def __post_init__(self) -> None:
        fingerprint(self.left)
        fingerprint(self.right)
        fingerprint(self.basis)
        one_of(self.kind, ("equivalent", "incompatible", "overlap"))
        if self.left == self.right:
            raise ValueError("a relationship needs two different members")
        a, b = sorted((self.left, self.right))
        object.__setattr__(self, "left", a)
        object.__setattr__(self, "right", b)


@dataclass(frozen=True, slots=True, kw_only=True)
class Pack:
    """A pinned manifest, never a grant, independent trial or Exchange release."""

    schema: ClassVar[str] = "librsi.intelligence.pack/v1"
    members: tuple[Member, ...]
    relations: tuple[Relation, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.members, (tuple, list)) or not 1 <= len(self.members) <= 32:
            raise ValueError("a pack has one to 32 pinned members")
        if not isinstance(self.relations, (tuple, list)) or len(self.relations) > 256:
            raise ValueError("too many relationships")
        if not all(type(m) is Member for m in self.members) or not all(
            type(r) is Relation for r in self.relations
        ):
            raise TypeError("supply members and relationships")
        keys = {m.root: m.parents for m in self.members}
        if len(keys) != len(self.members):
            raise ValueError("duplicate member")
        try:
            TopologicalSorter(keys).prepare()
        except CycleError as exc:
            raise ValueError("cyclic knowledge dependencies") from exc
        if any(r.left not in keys or r.right not in keys for r in self.relations):
            raise ValueError("relationship has an unknown member")
        if len({(r.left, r.right, r.kind == "overlap") for r in self.relations}) != len(
            self.relations
        ):
            raise ValueError("ambiguous relationships")
        object.__setattr__(self, "members", tuple(sorted(self.members, key=lambda m: m.root)))
        object.__setattr__(
            self,
            "relations",
            tuple(sorted(self.relations, key=lambda r: (r.left, r.right, r.kind))),
        )
        if len(self.to_bytes()) > _LIMIT:
            raise ValueError("knowledge manifest exceeds 2 MiB")

    @property
    def root(self) -> str:
        return digest(self.to_dict())

    @property
    def missing(self) -> tuple[str, ...]:
        return tuple(
            sorted({p for m in self.members for p in m.parents} - {m.root for m in self.members})
        )

    def to_dict(self) -> Row:
        return dict(
            schema=self.schema,
            members=[m.to_dict() for m in self.members],
            relations=[r.to_dict() for r in self.relations],
        )

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict()).encode()

    @classmethod
    def from_bytes(cls, raw: bytes, *, expected_root: str) -> Self:
        if type(raw) is not bytes or len(raw) > _LIMIT:
            raise ValueError("supply bounded UTF-8 manifest bytes")
        row = decode(raw)
        if (
            row.get("schema") != cls.schema
            or digest(row) != fingerprint(expected_root)
            or not isinstance(row.get("members"), list)
            or len(row["members"]) > 32
            or not isinstance(row.get("relations"), list)
            or len(row["relations"]) > 256
        ):
            raise ValueError("manifest schema, shape or trusted digest mismatch")
        pack = cls(
            members=tuple(Member.from_dict(m) for m in row["members"]),
            relations=tuple(Relation.from_dict(r) for r in row["relations"]),
        )
        if pack.root != expected_root:
            raise ValueError("noncanonical knowledge manifest")
        return pack

    def affected(self, pin: str) -> tuple[str, ...]:
        """Return the ordered dependency closure of one change in this manifest."""
        fingerprint(pin)
        if pin == self.root:
            return tuple(m.root for m in self.members)
        affected = {m.root for m in self.members if pin in m.pins}
        for r in self.relations:
            if r.basis == pin:
                affected.update((r.left, r.right))
        for _ in self.members:
            before = len(affected)
            affected.update(m.root for m in self.members if not affected.isdisjoint(m.parents))
            if len(affected) == before:
                break
        return tuple(sorted(affected))

    def verify(self, products: Mapping[str, Product], *, ledger: Ledger | None = None) -> None:
        """Reconstruct all measured entries from independent member bodies."""
        if products.keys() != {m.root for m in self.members if m.finding is not None}:
            raise ValueError("provide the exact measured members")
        for m in self.members:
            if m.finding is not None:
                item = products[m.root]
                if type(item) is not Product or item.finding.discovery.context != m.owner:
                    raise ValueError("finding belongs to a different issuer")
                if Member.product(
                    m.owner, item, terms=m.terms, holders=m.holders
                ) != m or not item.replay(ledger=ledger):
                    raise ValueError("mismatched product or evidence")
                if (
                    item.previous is not None
                    and item.previous not in self.missing
                    and (item.previous not in products or not item.follows(products[item.previous]))
                ):
                    raise ValueError(
                        "a revision must preserve the complete history of its predecessor"
                    )
