"""Durable local study reservations. Host authority and measurement stay external."""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Self

from ...identity import canonical_json, digest
from .._database import _new_file
from ..conditions import Outcome, Plan, replay_study
from ..contracts import Release, decode, fingerprint, timestamp
from ..portable import Knowledge, evaluate
from ._analysis import Report, capacity, summarize
from ._collection import collect, stopped
from ._records import Clearance, Design, Family, Observation, Registration, Screen

_SCHEMA = """
CREATE TABLE studies (
    pin TEXT PRIMARY KEY, registration TEXT NOT NULL, opened INTEGER,
    clearance TEXT, evidence TEXT, report TEXT
);
CREATE TABLE reserved (identity TEXT PRIMARY KEY, pin TEXT NOT NULL, stage TEXT NOT NULL);
CREATE INDEX roles ON reserved(pin, stage);
"""


def _participants(release: Release) -> set[str]:
    return {
        release.publisher,
        release.organization,
        *(r.actor for r in release.replications),
        *(r.organization for r in release.replications),
    }


def _clearance(study: Registration, receipt: Clearance, opened: int) -> None:
    if (
        not isinstance(receipt, Clearance)
        or receipt.registration != study.root
        or not study.frozen_at <= opened < study.design.cutoff < receipt.expires_at
    ):
        raise PermissionError("live authorization must cover this exact study through cutoff")
    hosts = {s.family.host for s in study.screens}
    if receipt.reviewer in hosts | _participants(study.release):
        raise PermissionError("the compatibility reviewer must be separate from the participants")
    reuse = {receipt.authorization, receipt.compatibility, receipt.registration}
    if any(reuse.intersection(s.family.identities) for s in study.screens):
        raise PermissionError("authorization and review must be separate from enrollment")


def _check_enrollment(db: sqlite3.Connection, study: Registration, pin: str) -> None:
    reserved = {
        r[0]
        for r in db.execute(
            "SELECT identity FROM reserved WHERE pin=? AND stage='enrollment'", (pin,)
        )
    }
    marker = db.execute(
        "SELECT 1 FROM reserved WHERE identity=? AND stage='source'", (pin,)
    ).fetchone()
    if (
        not marker
        or study.root != pin
        or reserved != {v for s in study.screens for v in s.family.identities}
    ):
        raise ValueError("changed registration or reservations")


def _reserve_clearance(db: sqlite3.Connection, study: Registration, receipt: Clearance) -> None:
    try:
        db.execute(
            "INSERT INTO reserved VALUES (?, ?, 'authorization')",
            (receipt.authorization, receipt.registration),
        )
        if receipt.compatibility is not None:
            # A review can cover several studies of the same gate. Its author
            # and graph must agree, and the host still checks its actual scope.
            review = digest([study.graph, receipt.reviewer])
            db.execute(
                """INSERT INTO reserved SELECT ?, ?, 'review' WHERE NOT EXISTS (
                    SELECT 1 FROM reserved WHERE identity=? AND pin=? AND stage='review'
                )""",
                (receipt.compatibility, review, receipt.compatibility, review),
            )
    except sqlite3.IntegrityError as exc:
        raise PermissionError("supply separate matching authorization and review receipts") from exc


def _check_clearance(db: sqlite3.Connection, study: Registration, receipt: Clearance) -> None:
    expected = [(receipt.authorization, receipt.registration, "authorization")]
    if receipt.compatibility is not None:
        expected.append((receipt.compatibility, digest([study.graph, receipt.reviewer]), "review"))
    for row in expected:
        if not db.execute(
            "SELECT 1 FROM reserved WHERE identity=? AND pin=? AND stage=?", row
        ).fetchone():
            raise ValueError("changed clearance reservations")


class Ledger:
    """Use a single protected file across studies to fence repeated family exposure."""

    @classmethod
    def create(cls, path: str | Path, *, clock: Callable[[], float] = time.time) -> Self:
        with _new_file(Path(path)) as db:
            db.executescript(_SCHEMA)
        return cls(path, clock=clock)

    def __init__(self, path: str | Path, *, clock: Callable[[], float] = time.time) -> None:
        self._uri = Path(path).resolve(strict=True).as_uri() + "?mode=rw"
        self._clock = clock

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self._uri, uri=True)) as db:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()

    def register(
        self,
        design: Design,
        families: Sequence[Family],
        *,
        release: Release,
        plan: Plan,
        training: Sequence[Outcome],
        validation: Sequence[Outcome],
        expected_report: str,
        expected_graph: str,
        base: Knowledge | None = None,
        version: int | None = None,
    ) -> Registration:
        """Replay the source, screen the fresh roster and commit before any access."""
        if not 1 <= len(families) <= 4096:
            raise ValueError("enroll one to 4096 independent families")
        training, validation = tuple(training), tuple(validation)
        report = replay_study(plan, training, validation, expected_root=expected_report)
        graph = report.compile(base=base, version=version)
        if graph.root != fingerprint(expected_graph) or release.root != plan.package:
            raise ValueError("unexpected graph or release")
        package = release.package
        if {package.method, package.workload.baseline}.intersection(design.alternatives):
            raise ValueError("name alternatives separately from transfer and incumbent")
        now = timestamp(int(self._clock()))
        if not release.submitted_at <= now < design.cutoff or any(
            r.submitted_at > now for r in release.replications
        ):
            raise ValueError("freeze a live release before cutoff")
        seen = {
            plan.root,
            release.root,
            expected_report,
            report.fit.training.evidence,
            report.validation.evidence,
            graph.root,
            package.evidence.cohort,
            *(r.evidence.cohort for r in release.replications),
            *(r.origin for r in release.replications if r.origin is not None),
        }
        if plan.base_root is not None:
            seen.add(plan.base_root)
        for row in (*training, *validation):
            if row.measured_at > now:
                raise ValueError("source observations must predate registration")
            seen.update((row.family, *row.lineage, digest(row.to_dict())))
        source = seen.copy()
        screens = []
        participants = _participants(release)
        for family in sorted(families, key=lambda item: item.family):
            if family.host in participants:
                raise ValueError("enroll a recipient outside the source and replication hosts")
            if seen.intersection(family.identities):
                raise ValueError("reused source or field family, ancestry, panel or receipt")
            seen.update(family.identities)
            if (
                family.population not in design.populations
                or family.stratum not in design.strata
                or not family.infeasible.keys() <= set(design.alternatives)
            ):
                raise ValueError("undeclared population, stratum or alternative")
            receipt = evaluate(graph, family.facts, release=release, now=design.cutoff)
            if receipt.release_issues:
                raise ValueError("release must be current and unchallenged through cutoff")
            if receipt.release is not None:
                source.add(receipt.release)
            verdict = "forecast" if receipt.has_forecast else receipt.verdict
            screens.append(Screen(family, receipt.root, verdict))
        study = Registration(
            now, release, plan, expected_report, graph.root, design, tuple(screens)
        )
        pin = study.root
        source.update(s.receipt for s in screens)
        source.add(pin)
        try:
            with self._transaction() as db:
                db.execute(
                    "INSERT INTO studies(pin, registration) VALUES (?, ?)",
                    (pin, canonical_json(study.to_dict())),
                )
                # Share prior evidence across independent studies, never across
                # roles. A collision with a non-source row aborts registration.
                db.executemany(
                    """INSERT INTO reserved SELECT ?, ?, 'source' WHERE NOT EXISTS (
                        SELECT 1 FROM reserved WHERE identity=? AND stage='source'
                    )""",
                    ((value, pin, value) for value in source),
                )
                db.executemany(
                    "INSERT INTO reserved VALUES (?, ?, 'enrollment')",
                    ((value, pin) for screen in screens for value in screen.family.identities),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("study or family exposure already reserved") from exc
        return study

    def read(self, pin: str) -> Registration:
        """Check the private record against an externally retained commitment."""
        with self._transaction() as db:
            return self._load(db, pin, unopened=False)

    @staticmethod
    def _load(db: sqlite3.Connection, pin: str, *, unopened: bool) -> Registration:
        row = db.execute(
            "SELECT registration, opened FROM studies WHERE pin=?", (fingerprint(pin),)
        ).fetchone()
        if row is None:
            raise ValueError("unknown registration")
        if unopened and row[1] is not None:
            raise PermissionError("already opened study")
        study = Registration.from_dict(decode(row[0].encode()))
        _check_enrollment(db, study, pin)
        return study

    def _open(
        self,
        pin: str,
        authorize: Callable[[Registration], Clearance],
        cancelled: Callable[[], bool] | None = None,
    ) -> tuple[Registration, Clearance, int]:
        with self._transaction() as db:
            study = self._load(db, pin, unopened=True)
        if any(group.reasons for group in capacity(study)):
            raise PermissionError("infeasible preregistration, inspect capacity before access")
        if stopped(cancelled):
            raise PermissionError("field collection cancelled before opening")
        clearance = authorize(study)
        if stopped(cancelled):
            raise PermissionError("field collection cancelled before opening")
        with self._transaction() as db:
            _check_enrollment(db, study, pin)
            # A competing writer can delay the reservation beyond cutoff.
            # Read the trusted clock once we own the opening transaction.
            opened = timestamp(int(self._clock()))
            _clearance(study, clearance, opened)
            changed = db.execute(
                """UPDATE studies SET opened=?, clearance=?
                   WHERE pin=? AND opened IS NULL AND registration=?
                     AND clearance IS NULL AND evidence IS NULL AND report IS NULL""",
                (opened, canonical_json(clearance.to_dict()), pin, canonical_json(study.to_dict())),
            )
            if changed.rowcount != 1:
                raise PermissionError("changed or already opened study")
            _reserve_clearance(db, study, clearance)
        # Commit before invoking host code. An interruption or rejected panel
        # leaves the reservation spent, including across process restarts.
        return study, clearance, opened

    def run(
        self,
        pin: str,
        *,
        authorize: Callable[[Registration], Clearance],
        observe: Callable[[Registration], Sequence[Observation]],
    ) -> Report:
        """Check live permission before opening and after observation, outside ledger locks."""
        study, clearance, opened = self._open(pin, authorize)
        observations = tuple(observe(study))
        if any(not isinstance(o, Observation) for o in observations):
            raise ValueError("supply typed field observations")
        try:
            renewed = authorize(study)
            current = isinstance(renewed, Clearance) and renewed == clearance
        except Exception:
            # A revoked or unavailable authority must not erase adverse outcomes
            # and charges already incurred on the authorized panel.
            current = False
        closed = timestamp(int(self._clock()))
        return self._finish(study, clearance, opened, closed, observations, current)

    def run_each(
        self,
        pin: str,
        *,
        authorize: Callable[[Registration], Clearance],
        observe: Callable[[Registration, Screen], Observation | None],
        settle: Callable[[Registration, Screen, str], Observation],
        cancelled: Callable[[], bool] | None = None,
    ) -> Report:
        """Reserve the full panel, then check permission around each host measurement.

        A stop is final. For every missing result the host must supply a censored
        accounting record with actual costs and a separate receipt. Settlement
        must never open a panel. A running callback requires host cancellation.
        """
        if not callable(observe) or not callable(settle):
            raise TypeError("provide both measurement and settlement callbacks")
        study, clearance, opened = self._open(pin, authorize, cancelled)
        # Autocommit releases each receipt lookup before the next callback.
        # The final transaction also protects against a concurrent reservation.
        with closing(sqlite3.connect(self._uri, uri=True, isolation_level=None)) as db:

            def claimed(receipt: str) -> bool:
                with closing(
                    db.execute("SELECT 1 FROM reserved WHERE identity=?", (receipt,))
                ) as c:
                    return c.fetchone() is not None

            observations, closed, current = collect(
                study,
                clearance,
                opened,
                clock=self._clock,
                authorize=authorize,
                observe=observe,
                settle=settle,
                cancelled=cancelled,
                claimed=claimed,
            )
        return self._finish(study, clearance, opened, closed, observations, current)

    def _finish(
        self,
        study: Registration,
        clearance: Clearance,
        opened: int,
        closed: int,
        observations: tuple[Observation, ...],
        current: bool,
    ) -> Report:
        pin = clearance.registration
        report = summarize(study, clearance, observations, opened, closed, current=current)
        root = report.root
        evidence = {
            "closed": closed,
            "authorization_current": current,
            "observations": [o.to_dict() for o in observations],
        }
        with self._transaction() as db:
            _check_enrollment(db, study, pin)
            _check_clearance(db, study, clearance)
            try:
                db.execute("INSERT INTO reserved VALUES (?, ?, 'report')", (root, pin))
                db.executemany(
                    "INSERT INTO reserved VALUES (?, ?, 'measurement')",
                    ((o.receipt, pin) for o in observations),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("report or measurement receipt already reserved") from exc
            changed = db.execute(
                """UPDATE studies SET evidence=?, report=?
                   WHERE pin=? AND opened=? AND report IS NULL AND registration=? AND clearance=?""",
                (
                    canonical_json(evidence),
                    root,
                    pin,
                    opened,
                    canonical_json(study.to_dict()),
                    canonical_json(clearance.to_dict()),
                ),
            )
            if changed.rowcount != 1:
                raise ValueError("changed study while observing")
        return report

    def replay(self, pin: str, *, expected_report: str) -> Report:
        """Recompute the historical comparison without opening the panel again."""
        with self._transaction() as db:
            study = self._load(db, pin, unopened=False)
            opened, approval, evidence, root = db.execute(
                "SELECT opened, clearance, evidence, report FROM studies WHERE pin=?", (pin,)
            ).fetchone()
            if (
                not evidence
                or root != fingerprint(expected_report)
                or not db.execute(
                    "SELECT 1 FROM reserved WHERE identity=? AND pin=? AND stage='report'",
                    (root, pin),
                ).fetchone()
            ):
                raise ValueError("missing or unexpected report")
            clearance = Clearance.from_dict(decode(approval.encode()))
            _clearance(study, clearance, opened)
            _check_clearance(db, study, clearance)
            reserved = {
                r[0]
                for r in db.execute(
                    "SELECT identity FROM reserved WHERE pin=? AND stage='measurement'", (pin,)
                )
            }
        body = decode(evidence.encode())
        if (
            set(body) != {"closed", "observations", "authorization_current"}
            or type(body["authorization_current"]) is not bool
        ):
            raise ValueError("changed field evidence")
        observations = tuple(Observation.from_dict(o) for o in body["observations"])
        report = summarize(
            study,
            clearance,
            observations,
            opened,
            timestamp(body["closed"]),
            current=body["authorization_current"],
        )
        if report.root != root or {o.receipt for o in observations} != reserved:
            raise ValueError("changed field evidence")
        return report
