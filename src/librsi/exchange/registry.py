"""Durable, versioned registry with scoped identities and review before publication."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from ..identity import canonical_json, digest
from ._database import Database, ExchangeError, Member, member, record
from .contracts import (
    MAX_REPORTS,
    Evidence,
    Package,
    Record,
    RegistryInfo,
    Release,
    Replication,
    Row,
    decode,
    fingerprint,
    identifier,
    integer,
    nested,
    one_of,
    symbol,
    text,
    timestamp,
)
from .portable import Knowledge, Publication, _catalog

# Earlier registries allowed a report to reuse a cohort once the original
# submission left public view. Keep the stored evidence and expose a blocking
# gap on every read, including counts for the operator and batch lookups.
_REPORTS = """(
    SELECT r.*, CASE WHEN EXISTS (
        SELECT 1 FROM packages p
        WHERE p.comparison=r.comparison AND p.cohort=r.cohort
    ) THEN 0 ELSE r.visible_until END AS usable_until
    FROM reports r
)"""


@dataclass(frozen=True, slots=True)
class Identity(Record):
    registry: RegistryInfo
    member: Member | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "registry", nested(RegistryInfo, self.registry))
        if self.member is not None:
            object.__setattr__(self, "member", nested(Member, self.member))
        elif self.registry.visibility == "private":
            raise ValueError("missing registry membership")


@dataclass(frozen=True, slots=True)
class Receipt(Record):
    root: str
    state: str

    def __post_init__(self) -> None:
        fingerprint(self.root)
        one_of(
            self.state,
            (
                "pending",
                "published",
                "superseded",
                "rejected",
                "withdrawn",
                "expired",
                "replicated",
                "retracted",
            ),
        )


@dataclass(frozen=True, slots=True)
class Listing(Record):
    root: str
    publisher: str
    package: Package
    state: str
    submitted_at: int
    reports: int
    adverse: int
    retracted: int

    def __post_init__(self) -> None:
        package = nested(Package, self.package)
        object.__setattr__(self, "package", package)
        if self.root != package.root(self.publisher):
            raise ValueError("invalid listing fingerprint")
        one_of(self.state, ("pending", "published"))
        timestamp(self.submitted_at)
        integer(self.reports, 0, MAX_REPORTS)
        integer(self.adverse, 0, self.reports)
        integer(self.retracted, 0, MAX_REPORTS - self.reports)


@dataclass(frozen=True, slots=True)
class Page(Record):
    items: tuple[Listing, ...]
    total: int
    publishers: int
    replications: int
    families: tuple[str, ...]
    before: int | None

    def __post_init__(self) -> None:
        if not isinstance(self.items, (tuple, list)) or len(self.items) > 48:
            raise ValueError("invalid listing page")
        object.__setattr__(self, "items", tuple(nested(Listing, item) for item in self.items))
        integer(self.total, len(self.items))
        integer(self.publishers, 0, self.total)
        integer(self.replications, 0, self.total * MAX_REPORTS)
        if self.before is not None:
            integer(self.before, 1)
        if not isinstance(self.families, (tuple, list)) or len(self.families) > 100:
            raise ValueError("invalid family list")
        object.__setattr__(self, "families", tuple(symbol(f) for f in self.families))


@dataclass(frozen=True, slots=True)
class Batch(Record):
    """A bounded, consistent slice of publications and their current observations."""

    items: tuple[Release, ...]
    before: int | None

    def __post_init__(self) -> None:
        if not isinstance(self.items, (tuple, list)) or len(self.items) > 12:
            raise ValueError("invalid evidence page")
        object.__setattr__(self, "items", tuple(nested(Release, item) for item in self.items))
        if any(row.state != "published" for row in self.items) or len(
            {r.root for r in self.items}
        ) != len(self.items):
            raise ValueError("duplicate or unpublished item in evidence page")
        if self.before is not None:
            integer(self.before, 1)
            if not self.items:
                raise ValueError("an empty batch cannot advance the cursor")


class Source(Protocol):
    """Both an in-process connection and a remote client serve the same read contract."""

    def identity(self) -> Identity: ...
    def get(self, root: str) -> Release: ...
    def evidence(self, family: str, *, before: int | None = None, limit: int = 12) -> Batch: ...
    def browse(
        self,
        *,
        q: str = "",
        family: str = "",
        publisher: str = "",
        view: str = "published",
        before: int | None = None,
        limit: int = 20,
    ) -> Page: ...


class Registry(Database):
    def connect(self, token: str | None = None) -> Access:
        return Access(self, token)


def _fetch(db: sqlite3.Connection, root: str) -> sqlite3.Row:
    row = db.execute(
        """SELECT p.*,a.organization FROM packages p
        JOIN actors a ON p.publisher=a.name WHERE root=?""",
        (fingerprint(root),),
    ).fetchone()
    if not row:
        raise ExchangeError(404, "Unknown package.")
    return row


def _state(row: sqlite3.Row, now: int) -> str:
    state: str = row["state"]
    return "expired" if state not in ("withdrawn", "rejected") and row["expires"] <= now else state


def _package(row: sqlite3.Row, info: RegistryInfo) -> Package:
    item = Package.from_dict(decode(row["document"].encode()))
    if (
        item.destination != info.destination
        or item.root(row["publisher"]) != row["root"]
        or item.name != row["name"]
        or item.version != row["version"]
        or item.workload.family != row["family"]
        or item.expires_at != row["expires"]
        or item.evidence.cohort != row["cohort"]
        or item.terms != row["terms"]
        or item.comparison(row["organization"]) != row["comparison"]
    ):
        raise ExchangeError(503, "Inconsistent package record.")
    return item


def _disclosure(confirmed: bool) -> None:
    if confirmed is not True:
        raise ValueError("confirm rights to share these aggregates with this audience")


class Access:
    """Every operation rechecks membership, expiry and current state in one transaction."""

    def __init__(self, registry: Registry, token: str | None) -> None:
        self._registry = registry
        self._token = token

    @contextmanager
    def _write(self, role: str | None) -> Iterator[tuple[sqlite3.Connection, int, Member]]:
        with self._registry._transaction(write=True) as (db, now):
            who = member(db, self._token, self._registry.info, now, role=role)
            if not who:
                raise ExchangeError(401, "Membership required.")
            yield db, now, who

    def identity(self) -> Identity:
        with self._registry._transaction() as (db, now):
            info = self._registry.info
            return Identity(info, member(db, self._token, info, now))

    def _portable_parent(self, db: sqlite3.Connection, now: int, package: str) -> sqlite3.Row:
        info = self._registry.info
        if info.sample:
            raise ExchangeError(403, "Sample registries cannot serve portable graphs.")
        row = _fetch(db, package)
        if row["state"] in ("pending", "rejected"):
            raise ExchangeError(404, "Unknown package.")
        if _state(row, now) != "published" or row["submitted"] > now:
            raise ExchangeError(410, "Portable graphs require a current release.")
        _package(row, info)
        return row

    def knowledge(
        self, package: str, *, expected_root: str | None = None, pending: bool = False
    ) -> Publication:
        """Read the current graph and current release in a single snapshot."""
        if type(pending) is not bool:
            raise ValueError("specify pending as a Boolean")
        with self._registry._transaction() as (db, now):
            info = self._registry.info
            who = member(db, self._token, info, now)
            row = self._portable_parent(db, now, package)
            if pending and not (
                who
                and (
                    who.role == "curator"
                    or (who.role == "contributor" and who.actor == row["publisher"])
                )
            ):
                raise ExchangeError(404, "Unknown portable graph.")
            release = self._expand(db, [row], now)[0]
            return _catalog.read(
                db, now, info, release, pending=pending, expected_root=expected_root
            )

    def submit_knowledge(self, knowledge: Knowledge, *, disclose: bool) -> Receipt:
        """Offer a version for review under the current package's audience and terms."""
        _disclosure(disclose)
        if knowledge.package is None:
            raise ValueError("a portable submission requires a package")
        with self._write("contributor") as (db, now, who):
            row = self._portable_parent(db, now, knowledge.package)
            if who.actor != row["publisher"]:
                raise ExchangeError(403, "Only the publisher may submit a portable graph.")
            state = _catalog.submit(db, now, who.actor, knowledge)
            return Receipt(knowledge.root, state)

    def review_knowledge(self, package: str, root: str, *, approve: bool, reason: str) -> Receipt:
        if type(approve) is not bool:
            raise ValueError("specify the review decision")
        text(reason, 256)
        with self._write("curator") as (db, now, who):
            row = self._portable_parent(db, now, package)
            if who.actor == row["publisher"] or (
                self._registry.info.visibility == "public"
                and who.organization == row["organization"]
            ):
                raise ExchangeError(403, "An independent curator must review this graph.")
            state = _catalog.review(
                db, now, who.actor, package, root, approve=approve, reason=reason
            )
            return Receipt(root, state)

    def withdraw_knowledge(self, package: str, root: str, *, reason: str) -> Receipt:
        text(reason, 256)
        with self._write(None) as (db, now, who):
            row = self._portable_parent(db, now, package)
            if who.role != "curator" and not (
                who.role == "contributor" and who.actor == row["publisher"]
            ):
                raise ExchangeError(403, "Only the publisher or a curator may withdraw.")
            return Receipt(
                root, _catalog.withdraw(db, now, who.actor, package, root, reason=reason)
            )

    def submit(self, package: Package, *, disclose: bool) -> Receipt:
        """First version is one. Every subsequent version consumes the next number."""
        _disclosure(disclose)
        info = self._registry.info
        if package.destination != info.destination:
            raise ValueError("wrong sharing audience")
        with self._write("contributor") as (db, now, who):
            root = package.root(who.actor)
            current = db.execute("SELECT * FROM packages WHERE root=?", (root,)).fetchone()
            if current:
                return Receipt(root, _state(current, now))
            if not package.evidence.measured_at <= now < package.expires_at:
                raise ValueError("future or expired evidence")
            comparison = package.comparison(who.organization)
            if db.execute(
                "SELECT 1 FROM replications WHERE comparison=? AND cohort=?",
                (comparison, package.evidence.cohort),
            ).fetchone():
                raise ExchangeError(409, "The publisher cannot reuse a replication cohort.")
            owner = (who.actor, package.name)
            last = db.execute(
                "SELECT * FROM packages WHERE publisher=? AND name=? ORDER BY version DESC LIMIT 1",
                owner,
            ).fetchone()
            expected = 1
            if last:
                if _state(last, now) == "pending":
                    raise ExchangeError(409, "A version is still awaiting review.")
                expected = last["version"] + 1
            if package.version != expected:
                raise ExchangeError(409, f"Next version must be {expected}.")
            # An expired pending row must never block a fresh submission.
            if last and last["state"] == "pending":
                db.execute("UPDATE packages SET state='expired' WHERE root=?", (last["root"],))
                record(db, now, "operator", "expired", last["root"])
            workload = package.workload
            search = " ".join(
                (
                    who.actor,
                    package.name,
                    package.method,
                    package.title,
                    package.summary,
                    workload.metric,
                    workload.family,
                )
            ).casefold()
            db.execute(
                """INSERT INTO packages(root,publisher,name,version,family,search,
                submitted,expires,document,comparison,cohort,terms,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'pending')""",
                (
                    root,
                    *owner,
                    package.version,
                    workload.family,
                    search,
                    now,
                    package.expires_at,
                    canonical_json(package.to_dict()),
                    comparison,
                    package.evidence.cohort,
                    package.terms,
                ),
            )
            record(db, now, who.actor, "submit", root, info.destination)
            return Receipt(root, "pending")

    def review(self, root: str, *, approve: bool, reason: str) -> Receipt:
        if type(approve) is not bool:
            raise ValueError("specify the review decision")
        text(reason, 256)
        with self._write("curator") as (db, now, who):
            row = _fetch(db, root)
            info = self._registry.info
            if who.actor == row["publisher"] or (
                info.visibility == "public" and who.organization == row["organization"]
            ):
                raise ExchangeError(403, "An independent curator must review this package.")
            state = "published" if approve else "rejected"
            if _state(row, now) == state:
                return Receipt(root, state)
            if _state(row, now) != "pending":
                raise ExchangeError(409, "This package is no longer awaiting review.")
            _package(row, info)
            if approve:
                previous = db.execute(
                    """SELECT root FROM packages WHERE publisher=? AND name=?
                    AND state='published'""",
                    (row["publisher"], row["name"]),
                ).fetchall()
                for item in previous:
                    db.execute(
                        "UPDATE packages SET state='superseded' WHERE root=?", (item["root"],)
                    )
                    record(db, now, who.actor, "supersede", item["root"], root)
            db.execute("UPDATE packages SET state=? WHERE root=?", (state, root))
            record(db, now, who.actor, state, root, reason)
            return Receipt(root, state)

    def withdraw(self, root: str, *, reason: str) -> Receipt:
        text(reason, 256)
        with self._write(None) as (db, now, who):
            row = _fetch(db, root)
            if who.role != "curator" and not (
                who.actor == row["publisher"] and who.role == "contributor"
            ):
                raise ExchangeError(403, "Only the publisher or a curator may withdraw.")
            if row["state"] == "rejected":
                raise ExchangeError(409, "This package was rejected.")
            if row["state"] != "withdrawn":
                db.execute("UPDATE packages SET state='withdrawn' WHERE root=?", (root,))
                record(db, now, who.actor, "withdraw", root, reason)
            return Receipt(root, "withdrawn")

    def replicate(self, root: str, evidence: Evidence, *, disclose: bool) -> Receipt:
        """One report per outside organization or private sibling, always on fresh groups."""
        _disclosure(disclose)
        with self._write("contributor") as (db, now, who):
            row = _fetch(db, root)
            if _state(row, now) != "published":
                raise ExchangeError(409, "Only a current publication accepts reports.")
            package = _package(row, self._registry.info)
            internal = who.organization == row["organization"]
            if who.actor == row["publisher"] or (
                internal and self._registry.info.visibility == "public"
            ):
                raise ExchangeError(
                    403, "Use a different application in private or an outside organization."
                )
            evidence.check(package.workload)
            if not row["submitted"] <= evidence.measured_at <= now:
                raise ValueError("use fresh groups measured after submission")
            comparison = row["comparison"]
            if db.execute(
                "SELECT 1 FROM packages WHERE comparison=? AND cohort=?",
                (comparison, evidence.cohort),
            ).fetchone():
                raise ExchangeError(409, "Cohort already recorded.")
            existing = db.execute(
                """SELECT * FROM replications WHERE comparison=? AND
                (author=? OR cohort=? OR (internal=0 AND organization=?))""",
                (comparison, who.actor, evidence.cohort, who.organization),
            ).fetchone()
            document = canonical_json(evidence.to_dict())
            if existing:
                if (
                    existing["root"] == root
                    and existing["author"] == who.actor
                    and existing["document"] == document
                ):
                    return Receipt(root, "retracted" if existing["withdrawn"] else "replicated")
                raise ExchangeError(
                    409, "Contributor, outside organization or cohort already recorded."
                )
            if (
                db.execute(
                    "SELECT COUNT(*) FROM replications WHERE comparison=?", (comparison,)
                ).fetchone()[0]
                >= MAX_REPORTS
            ):
                raise ExchangeError(409, "Report limit reached.")
            adverse = int(bool(evidence.breaches or evidence.failures or evidence.gain <= 0))
            db.execute(
                """INSERT INTO replications(root,author,organization,cohort,document,submitted,adverse,comparison,internal)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    root,
                    who.actor,
                    who.organization,
                    evidence.cohort,
                    document,
                    now,
                    adverse,
                    comparison,
                    internal,
                ),
            )
            record(db, now, who.actor, "replicate", root, digest(evidence.to_dict()))
            return Receipt(root, "replicated")

    def retract(self, root: str, *, actor: str, reason: str) -> Receipt:
        """Hide a report. The gap remains visible and blocks further eligibility."""
        text(reason, 256)
        identifier(actor)
        with self._write(None) as (db, now, who):
            if who.role != "curator" and not (who.role == "contributor" and who.actor == actor):
                raise ExchangeError(403, "Requires a curator or the reporting contributor.")
            item = db.execute(
                "SELECT withdrawn,root FROM replications WHERE comparison=? AND author=?",
                (_fetch(db, root)["comparison"], actor),
            ).fetchone()
            if not item:
                raise ExchangeError(404, "Unknown report.")
            if item["withdrawn"] is None:
                db.execute(
                    "UPDATE replications SET withdrawn=? WHERE root=? AND author=?",
                    (now, item["root"], actor),
                )
                record(db, now, who.actor, "retract", item["root"], canonical_json([actor, reason]))
            return Receipt(root, "retracted")

    def get(self, root: str) -> Release:
        with self._registry._transaction() as (db, now):
            info = self._registry.info
            who = member(db, self._token, info, now)
            row = _fetch(db, root)
            if row["state"] == "pending" and not (
                who and (who.role == "curator" or row["publisher"] == who.actor)
            ):
                raise ExchangeError(404, "Unknown package.")
            state = _state(row, now)
            if state not in ("published", "pending", "superseded"):
                raise ExchangeError(410, "This version is no longer available.")
            return self._expand(db, [row], now)[0]

    def evidence(self, family: str, *, before: int | None = None, limit: int = 12) -> Batch:
        """Fetch an indexed page without scanning facets or requesting each release."""
        integer(limit, 1, 12)
        with self._registry._transaction() as (db, now):
            member(db, self._token, self._registry.info, now)
            rows = db.execute(
                """SELECT p.*,a.organization FROM packages p JOIN actors a ON a.name=p.publisher
                WHERE p.state='published' AND p.family=? AND p.expires>? AND p.seq<?
                ORDER BY p.seq DESC LIMIT ?""",
                (
                    symbol(family),
                    now,
                    integer(before, 1) if before is not None else 10**9 + 1,
                    limit + 1,
                ),
            ).fetchall()
            cursor = rows[limit - 1]["seq"] if len(rows) > limit else None
            return Batch(self._expand(db, rows[:limit], now), cursor)

    def _expand(
        self, db: sqlite3.Connection, rows: list[sqlite3.Row], now: int
    ) -> tuple[Release, ...]:
        if not rows:
            return ()
        groups = {row["comparison"] for row in rows}
        marks = ",".join("?" for _ in groups)
        reports: dict[str, list[Replication]] = {k: [] for k in groups}
        gaps = dict.fromkeys(groups, 0)
        for report in db.execute(
            f"SELECT * FROM {_REPORTS} WHERE comparison IN ({marks}) ORDER BY seq", tuple(groups)
        ):
            key = report["comparison"]
            if report["usable_until"] <= now:
                gaps[key] += 1
                continue
            evidence = Evidence.from_dict(decode(report["document"].encode()))
            if evidence.cohort != report["cohort"]:
                raise ExchangeError(503, "Inconsistent replication.")
            reports[key].append(
                Replication(
                    actor=report["author"],
                    organization=report["organization"],
                    evidence=evidence,
                    submitted_at=report["submitted"],
                    origin=report["root"],
                    expires_at=report["expires"],
                    terms=report["terms"],
                )
            )
        return tuple(
            Release(
                root=row["root"],
                publisher=row["publisher"],
                organization=row["organization"],
                package=_package(row, self._registry.info),
                submitted_at=row["submitted"],
                state=_state(row, now),
                replications=tuple(reports[row["comparison"]]),
                retracted=gaps[row["comparison"]],
            )
            for row in rows
        )

    def versions(
        self,
        publisher: str,
        name: str,
        *,
        before: int | None = None,
        limit: int = 50,
    ) -> list[Row]:
        """Visible versions only. Owners may also see their consumed version numbers."""
        with self._registry._transaction() as (db, now):
            who = member(db, self._token, self._registry.info, now)
            show_all = bool(who and (who.role == "curator" or who.actor == publisher))
            return [
                dict(
                    root=row["root"],
                    version=row["version"],
                    state=_state(row, now),
                    submitted_at=row["submitted"],
                )
                for row in db.execute(
                    """SELECT root,version,state,submitted,expires FROM packages
                    WHERE publisher=? AND name=? AND (? OR (state IN ('published','superseded')
                    AND expires>?)) AND version<? ORDER BY version DESC LIMIT ?""",
                    (
                        identifier(publisher),
                        identifier(name),
                        show_all,
                        now,
                        10**9 + 1 if before is None else integer(before, 1),
                        integer(limit, 1, 100),
                    ),
                )
            ]

    def browse(
        self,
        *,
        q: str = "",
        family: str = "",
        publisher: str = "",
        view: str = "published",
        before: int | None = None,
        limit: int = 20,
    ) -> Page:
        """Seek by descending sequence. Recheck visibility even on subsequent pages."""
        one_of(view, ("published", "pending", "mine"))
        integer(limit, 1, 48)
        with self._registry._transaction() as (db, now):
            info = self._registry.info
            who = member(db, self._token, info, now)
            filters = ["p.expires>?"]
            args: list[Any] = [now]
            if view == "mine":
                if not who:
                    raise ExchangeError(401, "Membership required.")
                filters.append("p.state IN ('pending','published') AND p.publisher=?")
                args.append(who.actor)
            else:
                if view == "pending" and (not who or who.role != "curator"):
                    raise ExchangeError(403, "Review queue requires the curator role.")
                filters.append("p.state=?")
                args.append(view)
            if q != "":
                filters.append("instr(p.search,?)>0")
                args.append(text(q, 120).casefold())
            if publisher != "":
                filters.append("p.publisher=?")
                args.append(identifier(publisher))
            scope = " FROM packages p WHERE " + " AND ".join(filters)
            families = tuple(
                row[0]
                for row in db.execute(
                    "SELECT DISTINCT p.family" + scope + " ORDER BY p.family LIMIT 100", args
                )
            )
            if family != "":
                scope += " AND p.family=?"
                args.append(symbol(family))
            total, publishers = db.execute(
                "SELECT COUNT(*), COUNT(DISTINCT p.publisher)" + scope,
                args,
            ).fetchone()
            replicas = db.execute(
                f"SELECT COUNT(*) FROM {_REPORTS} WHERE usable_until>? AND comparison IN (SELECT p.comparison"
                + scope
                + ")",
                [now, *args],
            ).fetchone()[0]
            if before is not None:
                scope += " AND p.seq<?"
                args.append(integer(before, 1))
            rows = db.execute(
                "SELECT p.*,(SELECT organization FROM actors WHERE name=p.publisher) AS organization"
                + scope
                + " ORDER BY p.seq DESC LIMIT ?",
                [*args, limit + 1],
            ).fetchall()
            cursor = rows[limit - 1]["seq"] if len(rows) > limit else None
            rows = rows[:limit]
            counts: dict[str, tuple[int, int, int]] = {}
            if rows:
                marks = ",".join("?" for row in rows)
                for key, count, negative, hidden in db.execute(
                    f"""SELECT comparison, SUM(usable_until>?),
                    SUM(CASE WHEN usable_until>? THEN adverse ELSE 0 END), SUM(usable_until<=?)
                    FROM {_REPORTS} WHERE comparison IN ({marks}) GROUP BY comparison""",
                    [now, now, now, *(row["comparison"] for row in rows)],
                ):
                    counts[key] = count, negative, hidden
            items = tuple(
                Listing(
                    row["root"],
                    row["publisher"],
                    _package(row, info),
                    row["state"],
                    row["submitted"],
                    *counts.get(row["comparison"], (0, 0, 0)),
                )
                for row in rows
            )
            return Page(items, total, publishers, replicas, families, cursor)
