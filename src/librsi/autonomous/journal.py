"""Per-profile local admission, evidence reservations and crash recovery."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..errors import MeasurementStorageError
from ..experimental import EvidenceLedger
from ..identity import FrozenMap, canonical_json, digest
from ..resources import BudgetExceeded, Ledger
from . import adaptation
from .contracts import Request, Result, Target, label

if TYPE_CHECKING:
    from ..discovery import Discovery
    from ..lifecycle import Lifecycle


def _transferable(events: tuple[FrozenMap, ...], configuration: FrozenMap) -> bool:
    """The latest applicable lifecycle decision supersedes an older positive result."""
    revision = digest(configuration)
    for event in reversed(events):
        review = event.get("fallback_review")
        if review and review["withdrawn"] and review["configuration"] == revision:
            return False
        state = event["state"]
        if digest(state["tracked"]) == revision:
            return state["status"] == "active" and not state["rebind"]
    # A recommendation may never have been put into service.
    return True


def criteria_root(objective: str, scorer: str, group_key: str | None, *, weighted: bool) -> str:
    """Keep assessments under the same objective, scorer, grouping and traffic rules."""
    return digest([objective, scorer, group_key, *(["request-mix-v1"] if weighted else [])])


def bind(directory: Path, target: Target, criteria: str | None = None) -> None:
    """Fence implementation and measurement drift across serving and learning."""
    bind_all(directory, ((target, criteria),))


def bind_all(
    directory: Path, entries: tuple[tuple[Target, str | None], ...], *, existing: bool = False
) -> None:
    """Keep a failed multi-target admission from binding a prefix of the family."""
    path = directory / "bindings.sqlite"
    if existing:
        if not path.is_file():
            raise ValueError("missing stored target binding")
        connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    else:
        directory.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
    with closing(connection) as db, db:
        if not existing:
            db.execute(
                "CREATE TABLE IF NOT EXISTS bindings(name TEXT PRIMARY KEY, revision TEXT NOT NULL, criteria TEXT)"
            )
        db.execute("BEGIN" if existing else "BEGIN IMMEDIATE")
        for target, criteria in entries:
            found = db.execute(
                "SELECT revision,criteria FROM bindings WHERE name=?", (target.name,)
            ).fetchone()
            if found is None:
                if existing:
                    raise ValueError("missing stored target binding")
                db.execute(
                    "INSERT INTO bindings VALUES (?,?,?)",
                    (target.name, target.binding_root, criteria),
                )
                continue
            revision, pinned = found
            if revision != target.binding_root or (pinned and criteria and pinned != criteria):
                raise ValueError(
                    "target revision or protected criteria changed, register a new versioned target name"
                )
            if pinned is None and criteria is not None:
                if existing:
                    raise ValueError("missing protected criteria")
                db.execute("UPDATE bindings SET criteria=? WHERE name=?", (criteria, target.name))


def _checked(raw: str, expected: str) -> dict[str, Any]:
    data = json.loads(raw)
    if digest(data) != expected:
        raise ValueError("investigation journal integrity check failed")
    evidence = data.get("evidence")
    if (
        isinstance(evidence, dict)
        and evidence.get("version") == 2
        and (
            type(evidence["version"]) is not int
            or set(evidence) != {"version", "root", "seals", "exposures"}
            or "result" in data
            or digest(data["request"]) != data["identity"]
        )
    ):
        raise ValueError("invalid compact evidence checkpoint")
    return data


class UnresolvedMeasurement(MeasurementStorageError):
    """A case was authorized, but the process left no conclusive invoice."""

    def __init__(self, run_id: str, stage: str, key: str, operation_id: str) -> None:
        super().__init__(
            f"unresolved {stage} measurement {operation_id}, reconcile its charges before retrying"
        )
        self.run_id = run_id
        self.stage = stage
        self.key = key
        self.operation_id = operation_id


class UnresolvedMonitoring(UnresolvedMeasurement):
    """A monitoring tick has an outstanding callback invoice."""

    @property
    def tick_id(self) -> str:
        return self.run_id


def _account(
    state: dict[str, Any], *, tick_id: str | None = None
) -> tuple[Ledger, UnresolvedMeasurement | None]:
    document = state["ledger"]
    if "issued_measurement_v1" not in document:
        return Ledger.resume(document), None
    issued = document["issued_measurement_v1"]
    if "result" in state or set(document) != {"issued_measurement_v1", "checkpoint"}:
        raise ValueError("invalid pending measurement")
    stage, key = label(issued["stage"]), label(issued["key"])
    account = Ledger.resume(document["checkpoint"])
    if tick_id is not None and stage != "monitoring":
        raise ValueError("invalid monitoring authorization")
    owner = account if tick_id is not None else account.child(stage)
    if owner.usage["compute_units"] < 1:
        raise ValueError("missing measurement authorization")
    if tick_id is not None:
        operation = digest(["monitor.v1", state["target"], tick_id, document])
        return account, UnresolvedMonitoring(tick_id, stage, key, operation)
    operation = digest([state["identity"], state["run_id"], document])
    return account, UnresolvedMeasurement(state["run_id"], stage, key, operation)


def reconcile_measurement(
    db: sqlite3.Connection,
    target: Target,
    run_id: str,
    operation_id: str,
    additional_usage: Mapping[str, int | float],
) -> None:
    """Abandon one unobserved outcome and post its missing charges under the owner lease."""
    db.execute("BEGIN IMMEDIATE")
    row = db.execute(
        "SELECT body,root FROM runs WHERE id=? AND name=?", (run_id, target.name)
    ).fetchone()
    if row is None:
        raise KeyError(run_id)
    state = _checked(*row)
    if (
        state["run_id"] != run_id
        or state["request"]["target"] != target.root
        or digest(state["request"]) != state["identity"]
    ):
        raise ValueError("measurement belongs to another target or request")

    def write() -> None:
        db.execute(
            "UPDATE runs SET body=?,root=? WHERE id=?",
            (canonical_json(state), digest(state), run_id),
        )
        db.commit()

    _settle(state, operation_id, additional_usage, write=write)


def _settle(
    state: dict[str, Any],
    operation_id: str,
    additional_usage: Mapping[str, int | float],
    *,
    write: Callable[[], None],
    tick_id: str | None = None,
) -> None:
    """Commit one verified invoice and its authority outcome together."""
    if not isinstance(additional_usage, Mapping):
        raise ValueError("supply only missing measurement charges")
    usage: dict[str, Any] = dict(additional_usage)
    if set(usage) - {
        "compute_units",
        "model_calls",
        "cost_usd",
        "tokens",
        "memory_mb",
        "evaluations",
    }:
        raise ValueError("supply only missing measurement charges")
    receipts = state.setdefault("measurement_receipts_v1", {})
    if operation_id in receipts:
        if digest(receipts[operation_id]["additional_usage"]) != digest(usage):
            raise ValueError("conflicting measurement charges")
        return
    account, pending = _account(state, tick_id=tick_id)
    if pending is None or pending.operation_id != operation_id:
        raise ValueError("no matching unresolved measurement")
    # The native unit was already billed before dispatch. A real overrun
    # must stay on the books even though it revokes all further authority.
    failure = None
    try:
        owner = account if tick_id is not None else account.child(pending.stage)
        owner.account_usage(**usage)
    except BudgetExceeded as error:
        failure = error
    receipts[operation_id] = dict(stage=pending.stage, key=pending.key, additional_usage=usage)
    state["ledger"] = account.checkpoint()
    write()
    if failure is not None:
        raise failure


def history(directory: Path, target: str | None = None) -> tuple[dict[str, Any], ...]:
    path = directory / "investigations.sqlite"
    if not path.exists():
        return ()
    with _connection(directory) as db:
        # Keep the read snapshot through verification of the final row.
        db.execute("BEGIN")
        rows = db.execute(
            "SELECT body,root FROM runs WHERE (? IS NULL OR name=?) ORDER BY rowid",
            (target, target),
        )
        return tuple(
            item["result"] for item in (_checked(*row) for row in rows) if "result" in item
        )


def pilot_key(db: sqlite3.Connection, run_id: str) -> str | None:
    """An optional pilot claims the same profile-wide run ID as a native investigation."""
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tuning_pilot_claims_v1'"
    ).fetchone():
        return None
    row = db.execute(
        "SELECT id FROM tuning_pilot_claims_v1 WHERE request=?", (digest(label(run_id)),)
    ).fetchone()
    return row[0] if row else None


def check_pilot(
    db: sqlite3.Connection, run_id: str, request: Request, expected_root: str | None
) -> FrozenMap | None:
    """Check any pilot before changing bindings, while holding the target lease."""
    with db:
        db.execute("BEGIN")
        key = pilot_key(db, run_id)
        if key is None:
            if expected_root is not None:
                raise ValueError("missing selected pilot receipt")
            return None
        from ..tuning._pilot_journal import check_main

        return check_main(
            db, key, run_id, request.target.name, digest(request.identity), expected_root
        )


@dataclass(frozen=True, slots=True)
class _EvidenceSnapshot:
    ledger: EvidenceLedger
    revision: int
    data: dict[str, Any]
    text: str


class Journal:
    def __init__(
        self,
        db: sqlite3.Connection,
        directory: Path,
        run_id: str,
        request: Request,
        baseline: FrozenMap,
        head: FrozenMap,
        *,
        compact_checkpoints: bool = False,
        pilot: str | None = None,
        pilot_work: FrozenMap | None = None,
    ) -> None:
        self.db = db
        self.run_id = label(run_id)
        self.directory = directory / "runs" / digest(run_id)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.name = request.target.name
        self.evidence = request.evidence
        self._gepa_payloads = request.gepa_payloads
        # Keep the single-pass encoder for small rosters. Larger ones repeat
        # three lists of split fingerprints at every per-case checkpoint.
        rosters = (
            request.development,
            request.validation,
            request.qualification,
            request.verification,
        )
        self._cache_evidence = compact_checkpoints or sum(map(len, rosters)) >= 64
        self._compact_splits = self.evidence.to_dict()["splits"] if compact_checkpoints else None
        self._snapshot: _EvidenceSnapshot | None = None
        self._issuing: dict[str, str] | None = None
        identity = digest(request.identity)
        db.execute("BEGIN IMMEDIATE")
        # Another target could have claimed this ID after the admission
        # check. Compare again in the transaction that reserves the cases.
        if pilot_key(db, run_id) != pilot:
            raise ValueError("pilot claim changed before main investigation")
        existing = db.execute("SELECT body,root FROM runs WHERE id=?", (run_id,)).fetchone()
        if existing is None:
            reserve(
                db,
                self.name,
                request.evidence,
                protect=request.contextual is not None,
                gepa_payloads=self._gepa_payloads,
            )
            self.state: dict[str, Any] = {
                "run_id": run_id,
                "identity": identity,
                "baseline": baseline.to_dict(),
                "head": head["root"],
                "context": head["state"]["context"] or "default",
                "request": request.identity,
                # Pin development scoring before any call. An interrupted earlier
                # search must finish under its original row-weighted rule.
                "development_v2": True,
            }
            if pilot is not None:
                self.state["pilot_plan"] = pilot
            if pilot_work is not None:
                self.state["pilot_work"] = pilot_work.to_dict()
            if request.transfer and request.contextual is None:
                # Keep earlier writers' frozen source and forecast formats intact.
                self.state["consolidation_v1"] = {"withheld": 0}
            if len(request.objective.priorities) > 1 or request.frequencies:
                # Pin the development rule before the first observation. Old
                # journals may already have sealed finalists under the old rule.
                self.state["secondary_losses_v1"] = {}
            if request.recursive and request.search == "adaptive":
                # Older investigations compared a generic portfolio. Never
                # change their comparison rule partway through a replay.
                self.state["selector_search_v1"] = {}
            if request.contextual is not None:
                # Claim every group and pin the eligible source runs in this
                # same admission transaction, before any callbacks execute.
                # Share exposure fences across versions, never reward history.
                fence = request.contextual._exposure_scope(request)
                reserve(db, "librsi.contextual." + fence, request.evidence, protect=True)
                scope = request.contextual.scope(request)
                records = adaptation.pin(db, request, scope)
                self.state["learning"] = {
                    "scope": scope,
                    "records": records,
                    "domain": request.target.domain.to_dict(),
                }
            self.ledger = Ledger(request.budget)
            self.save()
        else:
            db.commit()
            self.state = _checked(*existing)
            if self.state.get("pilot_plan") != pilot:
                raise ValueError("missing or changed pilot claim for this investigation")
            if self.state["identity"] != identity or self.state["run_id"] != run_id:
                raise ValueError("run id already names a different objective, workload or policy")
            if digest(self.state.get("pilot_work")) != digest(pilot_work) or (
                "result" in self.state
                and digest(self.state["result"].get("pilot")) != digest(pilot_work)
            ):
                raise ValueError("pilot invoice changed before replay")
            stored = self.state["evidence"]
            if not isinstance(stored, dict):
                raise ValueError("invalid evidence checkpoint")
            if stored.get("version") == 2:
                # The root commits to the entire v1 ledger, including the
                # omitted split descriptors. Verify it before any work.
                splits = self._compact_splits or request.evidence.to_dict()["splits"]
                stored = {**stored, "version": 1, "splits": splits}
            self.evidence = EvidenceLedger.from_dict(stored)
            self.ledger, pending = _account(self.state)
            if pending is not None:
                raise pending
        self.baseline = FrozenMap(self.state["baseline"])

    @property
    def secondary_losses(self) -> dict[str, list[float]] | None:
        return self.state.get("secondary_losses_v1")

    def _body(self) -> str:
        if not self._cache_evidence:
            self.state["evidence"] = self.evidence.to_dict()
            return canonical_json(self.state)

        cached = self._snapshot
        revision = self.evidence._checkpoint_revision
        if (
            cached is None
            or cached.ledger is not self.evidence
            or cached.revision != revision
            or ("result" in self.state and cached.data["version"] == 2)
        ):
            data = self.evidence.to_dict()
            # A future or earlier writer could reserve extra splits. Keep
            # the full ledger whenever the request cannot reproduce them.
            if (
                self._compact_splits is not None
                and "result" not in self.state
                and data["splits"] == self._compact_splits
            ):
                del data["splits"]
                data["version"] = 2
            cached = self._snapshot = _EvidenceSnapshot(
                self.evidence, revision, data, canonical_json(data)
            )
        self.state["evidence"] = cached.data
        # Reproduce canonical key order without traversing the immutable
        # fingerprints again. The baseline and run_id guarantee nonempty sides.
        before = {key: value for key, value in self.state.items() if key < "evidence"}
        after = {key: value for key, value in self.state.items() if key > "evidence"}
        return (
            canonical_json(before)[:-1]
            + ',"evidence":'
            + cached.text
            + ","
            + canonical_json(after)[1:]
        )

    def save(self) -> None:
        self.state["ledger"] = self.ledger.checkpoint()
        if self._issuing is not None:
            # A prior reader must fail closed on an unfinished callback. A
            # side field beside a valid ledger would let it retry blindly.
            self.state["ledger"] = {
                "issued_measurement_v1": self._issuing,
                "checkpoint": self.state["ledger"],
            }
        # identity.digest hashes canonical UTF-8. Reuse the exact body about
        # to be committed instead of encoding the entire run twice per case.
        body = self._body()
        root = hashlib.sha256(body.encode("utf-8")).hexdigest()
        self.db.execute(
            "INSERT INTO runs VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body,root=excluded.root",
            (self.run_id, self.name, body, root),
        )
        self.db.commit()

    def selector(self, active: Mapping[str, Any], request: Request) -> FrozenMap:
        """Freeze active knobs and compatible development statistics before any calls."""
        if "starting_selector" not in self.state:
            selected = dict(active)
            if request.transfer and request.search == "adaptive" and request.contextual is None:
                fields = (
                    "target",
                    "objective",
                    "group_key",
                    "scorer",
                    "calibration",
                    "strategy_ids",
                    "search",
                )
                identity = self.state["request"]
                rows = self.db.execute(
                    "SELECT body,root FROM runs WHERE name=? AND id!=? ORDER BY rowid DESC",
                    (self.name, self.run_id),
                )
                for row in rows:
                    old = _checked(*row)
                    if (
                        "learning" in old
                        or "result" not in old
                        or (
                            identity["group_key"] is not None
                            and old.get("development_v2") != self.state.get("development_v2")
                        )
                        or ("frequency_root" in old["request"]) != ("frequency_root" in identity)
                        or old["request"].get("gepa") != identity.get("gepa")
                        or ("secondary_losses_v1" in old) != (self.secondary_losses is not None)
                        or any(
                            digest(old["request"][key]) != digest(identity[key]) for key in fields
                        )
                    ):
                        continue
                    prior = old["selector"]
                    # Copy only rolling development gains and the corresponding
                    # bounded program descriptions. Never restore tunable knobs
                    # or measured outcomes from qualification/verification.
                    selected["history"] = prior["history"]
                    selected["programs"] = prior["programs"]
                    self.state["method_source"] = old["run_id"]
                    break
            self.state["starting_selector"] = selected
            self.save()
        return FrozenMap(self.state["starting_selector"])

    def discovery_owner(
        self, entry: Discovery, lifecycle: Lifecycle, histories: dict[str, tuple[FrozenMap, ...]]
    ) -> str | None:
        """Resolve only discoveries cited by their completed, unscoped investigation."""
        row = self.db.execute(
            "SELECT name,body,root FROM runs WHERE id=?", (entry.run_id,)
        ).fetchone()
        if row is None:
            return None
        name, body, root = row
        previous = _checked(body, root)
        if "learning" in previous:
            # A scoped experiment must not become a back door into an
            # unrelated profile through ordinary configuration transfer.
            return None
        result = previous.get("result", {})
        if previous["run_id"] != entry.run_id or (result and result.get("run_id") != entry.run_id):
            raise ValueError("discovery run identity mismatch")
        if entry.root not in result.get("discoveries", ()):
            return None
        # The SQL index name is outside the journal digest. The admission
        # head commits to the target name, including for earlier writers.
        if name not in histories:
            try:
                histories[name] = lifecycle.history(name)
            except KeyError as exc:
                raise ValueError("discovery owner has no lifecycle history") from exc
        if not any(row["root"] == previous["head"] for row in histories[name]):
            raise ValueError("discovery owner disagrees with its frozen lifecycle head")
        return name

    def transfer_source(self, entry: Discovery, lifecycle: Lifecycle) -> str | None:
        """Resolve a still-eligible source without reserving any evidence."""
        histories: dict[str, tuple[FrozenMap, ...]] = {}
        name = self.discovery_owner(entry, lifecycle, histories)
        if name is None:
            return None
        if not _transferable(histories[name], entry.procedure):
            return None
        if name != self.name and not _transferable(lifecycle.history(self.name), entry.procedure):
            return None
        return name

    def inherit(self, entry: Discovery, lifecycle: Lifecycle) -> bool:
        """Fence transfers against reuse of the source's evidence, including ancestors."""
        name = self.transfer_source(entry, lifecycle)
        if name is None:
            return False
        if name == self.name:
            return True
        # This transaction is committed with the frozen proposal in save().
        # Carry forward only fingerprints, including those from earlier transfers.
        if not self.db.in_transaction:
            self.db.execute("BEGIN IMMEDIATE")
        for kind, protected, keys in _fingerprints(
            self.db, self.evidence.to_dict(), self._gepa_payloads
        ):
            existing = _existing(self.db, name, kind, keys)
            if existing and (protected or any(existing.values())):
                return False
        self.db.execute(
            """INSERT INTO splits SELECT ?,kind,key,protected FROM splits WHERE name=?
               ON CONFLICT(name,kind,key) DO UPDATE SET protected=max(protected,excluded.protected)""",
            (self.name, name),
        )
        return True

    def measurement(self, key: str) -> FrozenMap | None:
        """Check the run and observation identity as well as the stored content."""
        try:
            row = self.db.execute(
                "SELECT body,root FROM measurements WHERE id=? AND key=?", (self.run_id, key)
            ).fetchone()
            if row is None:
                return None
            value = json.loads(row[0])
            if digest([self.run_id, key, value]) != row[1]:
                raise ValueError("measurement identity mismatch")
            return FrozenMap(value)
        except (sqlite3.Error, TypeError, ValueError) as exc:
            raise MeasurementStorageError("cannot recover recorded measurement") from exc

    def issue(self, stage: str, key: str) -> None:
        """Persist the attempt before handing control to the target or evaluator."""
        previous = self.ledger.checkpoint()
        self.ledger.child(stage).charge(compute_units=1)
        self._issuing = {"stage": stage, "key": key}
        try:
            self.save()
        except sqlite3.Error as exc:
            self.db.rollback()
            self.ledger = Ledger.resume(previous)
            raise MeasurementStorageError("cannot authorize measurement") from exc
        finally:
            # A normal result or Python exception checkpoints the final
            # local bill. Hard exits leave the issued envelope on disk.
            self._issuing = None

    def record(self, key: str, value: FrozenMap) -> None:
        # Commit the measurement and the updated resource ledger together.
        # Previous samples need never be rewritten as the cohort grows.
        try:
            self.db.execute(
                "INSERT INTO measurements VALUES (?,?,?,?)",
                (self.run_id, key, canonical_json(value), digest([self.run_id, key, value])),
            )
            self.save()
        except sqlite3.Error as exc:
            self.db.rollback()
            raise MeasurementStorageError("cannot persist measurement") from exc

    def finish(self, result: Result) -> Result:
        if "learning" in self.state and self.state.get("trials"):
            self.db.execute(
                "INSERT INTO strategy_sources_v1 VALUES (?,?,?)",
                (
                    self.state["learning"]["scope"],
                    self.run_id,
                    canonical_json(self.state["learning"]["context"]),
                ),
            )
        self.state["result"] = result.to_dict()
        self.save()
        return result


_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, body TEXT NOT NULL, root TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS target_runs ON runs(name);
CREATE TABLE IF NOT EXISTS measurements (
    id TEXT NOT NULL, key TEXT NOT NULL, body TEXT NOT NULL, root TEXT NOT NULL,
    PRIMARY KEY(id,key));
CREATE TABLE IF NOT EXISTS splits (
    name TEXT NOT NULL, kind TEXT NOT NULL, key TEXT NOT NULL,
    protected INTEGER NOT NULL, PRIMARY KEY(name,kind,key));
"""


@contextmanager
def _access(directory: Path, *, exclusive: bool) -> Iterator[None]:
    """Fence mode changes even while a target owner is between commits."""
    leases = directory / "owners"
    leases.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(leases / "journal-mode", timeout=0)) as gate:
        try:
            gate.execute("BEGIN EXCLUSIVE" if exclusive else "BEGIN")
            if not exclusive:
                # A deferred transaction needs a read to acquire its shared lock.
                gate.execute("SELECT count(*) FROM sqlite_master").fetchone()
        except sqlite3.OperationalError as error:
            raise RuntimeError("journal configuration requires a quiescent profile") from error
        yield


def _full_sync(db: sqlite3.Connection) -> None:
    # SQLite persists WAL mode, but synchronous is local to the connection.
    # FULL (2) and EXTRA (3) both sync the log on every commit.
    if db.execute("PRAGMA synchronous").fetchone() not in ((2,), (3,)):
        db.execute("PRAGMA synchronous=FULL")
        if db.execute("PRAGMA synchronous").fetchone() not in ((2,), (3,)):
            raise RuntimeError("SQLite FULL synchronization is unavailable")


@contextmanager
def _connection(directory: Path, *, timeout: float = 5) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(directory / "investigations.sqlite", timeout=timeout)) as db:
        current = db.execute("PRAGMA journal_mode").fetchone()
        if current is None:
            raise RuntimeError("cannot inspect SQLite journal mode")
        if current == ("wal",):
            _full_sync(db)
        yield db


def configure(directory: Path, mode: str) -> str:
    """Switch the shared investigation journal while all targets are idle."""
    if type(mode) is not str or mode not in ("wal", "delete"):
        raise ValueError("journal mode must be 'wal' or 'delete'")
    with _access(directory, exclusive=True):
        try:
            with _connection(directory, timeout=0) as db:
                _full_sync(db)
                db.executescript(_SCHEMA)
                sql = "PRAGMA journal_mode=WAL" if mode == "wal" else "PRAGMA journal_mode=DELETE"
                if db.execute(sql).fetchone() != (mode,):
                    raise RuntimeError("SQLite did not accept the requested journal mode")
                _full_sync(db)
        except sqlite3.OperationalError as error:
            primary = getattr(error, "sqlite_errorcode", 0) & 0xFF
            if primary not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            raise RuntimeError(
                "journal configuration requires a quiescent local database"
            ) from error
    return mode


@contextmanager
def disposable() -> Iterator[sqlite3.Connection]:
    """A new, private SQLite database for a single disposable comparison.

    An empty filename lets SQLite spill large pages to temporary storage.
    It closes and removes the database on exit. There is no persistent path
    or concurrent owner that can already have claims against this profile.
    """
    with closing(sqlite3.connect("")) as db:
        db.executescript(_SCHEMA)
        yield db


@contextmanager
def owner(directory: Path, name: str) -> Iterator[sqlite3.Connection]:
    """A separate SQLite lease serializes one target while leaving reads available."""
    with (
        _access(directory, exclusive=False),
        closing(sqlite3.connect(directory / "owners" / digest(name), timeout=0)) as lock,
    ):
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as error:
            raise RuntimeError("another investigation owns this target") from error
        with _connection(directory) as db:
            db.executescript(_SCHEMA)
            yield db


def _fingerprints(
    db: sqlite3.Connection, data: Mapping[str, Any], gepa_payloads: frozenset[str] = frozenset()
) -> Iterator[tuple[str, bool, tuple[str, ...]]]:
    """Keep one kind and permission per batch, including on reduced SQLite limits."""
    # The write needs three bindings in addition to the keys. Retain the
    # default cap even when the backend allows much larger statements.
    width = min(256, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 3)
    if width < 1:
        raise ValueError("SQLite must support at least four bound parameters")
    for stage, split in data["splits"].items():
        protected = stage != "development" or split["protected"]
        for kind in ("ids", "payloads", "families"):
            keys = set(split[kind])
            if stage == "development" and kind == "payloads":
                keys.update(gepa_payloads)
            for page in batched(sorted(keys), width):
                yield kind, protected, page


def _existing(
    db: sqlite3.Connection, name: str, kind: str, keys: tuple[str, ...]
) -> dict[str, int]:
    marks = ",".join("?" for _ in keys)
    rows = dict(
        db.execute(
            f"SELECT key,protected FROM splits WHERE name=? AND kind=? AND key IN ({marks})",
            (name, kind, *keys),
        )
    )
    if any(type(flag) is not int or flag not in (0, 1) for flag in rows.values()):
        raise ValueError("invalid investigation evidence reservation")
    return rows


def check_reserved(db: sqlite3.Connection, name: str, data: Mapping[str, Any]) -> None:
    """Check a complete roster under the caller's stable read transaction."""
    for kind, protected, keys in _fingerprints(db, data):
        existing = _existing(db, name, kind, keys)
        if len(existing) != len(keys) or (protected and not all(existing.values())):
            raise ValueError("missing investigation evidence reservation")


def reserve(
    db: sqlite3.Connection,
    name: str,
    evidence: EvidenceLedger,
    *,
    protect: bool = False,
    gepa_payloads: frozenset[str] = frozenset(),
) -> None:
    """Install a whole roster or none, leaving a successful transaction open for its caller."""
    nested = db.in_transaction
    db.execute("SAVEPOINT reserve_roster" if nested else "BEGIN IMMEDIATE")
    try:
        for kind, protected, keys in _fingerprints(db, evidence.to_dict(), gepa_payloads):
            locked = protect or protected
            existing = _existing(db, name, kind, keys)
            # Development may reuse unprotected development inputs only.
            if existing and (locked or any(existing.values())):
                raise ValueError(
                    "evidence already used by this target, supply fresh independent cases"
                )
            new = tuple(k for k in keys if k not in existing)
            if new:
                marks = ",".join("(?)" for _ in new)
                db.execute(
                    f"WITH entries(fingerprint) AS (VALUES {marks}) "
                    "INSERT INTO splits (name,kind,key,protected) SELECT ?,?,fingerprint,? FROM entries",
                    (*new, name, kind, int(locked)),
                )
        if nested:
            db.execute("RELEASE reserve_roster")
    except BaseException:
        if db.in_transaction:
            if nested:
                db.execute("ROLLBACK TO reserve_roster")
                db.execute("RELEASE reserve_roster")
            else:
                db.rollback()
        raise
