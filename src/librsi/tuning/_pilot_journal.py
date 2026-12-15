"""Claim a whole pilot under the target leases and record paid progress incrementally."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..autonomous import RSI, journal
from ..autonomous.contracts import label
from ..experimental import EvidenceLedger
from ..identity import FrozenMap, canonical_json, digest
from ._follow_journal import _checked, _reader, _reserved
from ._pilot_plan import _SCHEMA as _PLAN_SCHEMA
from ._pilot_plan import Item, Row, _identity
from ._pilot_review import charged, verify_pilot

if TYPE_CHECKING:
    from ._cases import Case
    from .study import Trial

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tuning_pilots_v1(
    id TEXT PRIMARY KEY, header TEXT NOT NULL,
    progress TEXT NOT NULL, seal TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tuning_pilot_claims_v1(
    request TEXT PRIMARY KEY, id TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS tuning_pilot_members_v1 ON tuning_pilot_claims_v1(id);
CREATE TABLE IF NOT EXISTS tuning_pilot_rows_v1(
    id TEXT NOT NULL, position INTEGER NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(id,position)
);
"""


def _ledger(tokens: tuple[FrozenMap, ...], stage: str = "pilot") -> EvidenceLedger:
    evidence = EvidenceLedger()
    evidence.reserve(stage, tokens, families=tuple(digest(t["group"]) for t in tokens))
    return evidence


def _family(item: Item) -> EvidenceLedger:
    # This is a reservation of exposed identities, not a count of calls.
    # A label marker also reserves the matching native family. This keeps
    # ordinary new runs from reusing a sibling pilot as fresh evidence.
    tokens = tuple(
        FrozenMap(dict(case_id=marker, payload=marker, group=marker)) for marker in item.markers
    )
    return _ledger(tokens)


def _decode(raw: str) -> FrozenMap:
    entry = FrozenMap(json.loads(raw))
    if canonical_json(entry) != raw:
        raise ValueError("noncanonical pilot data")
    return entry


def _seal(header: str, progress: Mapping[str, Any]) -> str:
    return digest(["librsi.pilot-journal/v1", header, progress])


def _schedule(plan: FrozenMap) -> Iterator[tuple[str, int, str, int]]:
    """A score requires all repeats plus the first arm's project checks."""
    for name in plan["order"]:
        row = plan["trials"][name]
        for index in range(row["requests"]):
            calls = row["repeats"] + (row["regressions"] if not index else 0)
            arms = ("baseline", "challenger")
            for arm in arms[::-1] if index % 2 else arms:
                yield name, index, arm, calls


def _read(db: sqlite3.Connection, key: str, *, member: str | None = None) -> FrozenMap:
    row = db.execute(
        "SELECT header,progress,seal FROM tuning_pilots_v1 WHERE id=?", (key,)
    ).fetchone()
    if not row:
        raise ValueError("missing pilot record")
    header, progress = _decode(row[0]), _decode(row[1])
    plan = header["plan"]
    _checked(plan, "pilot")
    stamp = digest(header)
    if key != plan["root"] or row[2] != _seal(stamp, progress):
        raise ValueError("pilot journal integrity check failed")
    claims = {
        r[0] for r in db.execute("SELECT request FROM tuning_pilot_claims_v1 WHERE id=?", (key,))
    }
    if claims != {r["request_id"] for r in plan["trials"].values()}:
        raise ValueError("missing pilot claim")
    private: Row = {}
    for name in plan["order"]:
        data = header["evidence"][name]
        EvidenceLedger.from_dict(data)
        offer = plan["trials"][name]
        if "family_root" in offer:
            split = data["splits"]["pilot"]
            ids = split["ids"]
            if (
                digest(ids) != offer["family_root"]
                or split["payloads"] != ids
                or split["families"] != tuple(map(digest, ids))
                or split["protected"] is not True
            ):
                raise ValueError("pilot family reservations differ from the original plan")
            if name == member:
                private["family"] = dict(plan=key, ids=ids, shared_knobs=offer["shared_knobs"])
        _reserved(db, name, data)
    schedule = iter(_schedule(plan))
    head = stamp
    confirmed = 0
    observed: Row = {}
    count = 0
    for position, body in db.execute(
        "SELECT position,body FROM tuning_pilot_rows_v1 WHERE id=? ORDER BY position", (key,)
    ):
        task = next(schedule, None)
        if position != count or not task:
            raise ValueError("missing or additional pilot measurement")
        name, index, arm, calls = task
        score = _decode(body)
        head = digest([head, position, score])
        confirmed += calls
        count += 1
        observed_row = observed.setdefault(name, dict(groups=[], baseline=[], challenger=[]))
        if index == len(observed_row["groups"]):
            observed_row["groups"].append(score["group"])
        if observed_row["groups"][index] != score["group"]:
            raise ValueError("unpaired pilot groups")
        observed_row[arm].append(score["metrics"])
    pending = next(schedule, None)
    issued = progress["issued"]
    if (
        count != progress["received"]
        or head != progress["head"]
        or type(issued) is not int
        or not confirmed <= issued <= confirmed + (pending[3] if pending else 0)
    ):
        raise ValueError("changed pilot measurement history or dispatch count")
    state = progress["state"]
    report = progress["report"]
    if state == "completed":
        if pending or digest(report["observations"]) != digest(observed):
            raise ValueError("incomplete pilot evidence")
        verify_pilot(plan, report, expected_root=report["root"])
    elif state == "aborted":
        _checked(report, "interrupted pilot")
        if report["plan_root"] != key or report["selected"] is not None or report["state"] != state:
            raise ValueError("invalid aborted pilot")
        if plan["schema"] == _PLAN_SCHEMA:
            usage = charged(report)["resource_usage"]
            # The account is debited before recording dispatch. A failed
            # write may leave one charge above the last durable intent.
            if not (
                issued <= usage["compute_units"] <= min(issued + 1, plan["pilot_calls"])
                and usage["evaluations"] <= 2 * len(plan["order"])
            ):
                raise ValueError("aborted pilot charge differs from issued work")
    elif state != "pending" or report is not None:
        raise ValueError("unknown pilot state")
    return FrozenMap(
        dict(
            state=state,
            plan=plan,
            report=report,
            observations=observed,
            issued=issued,
            confirmed=confirmed,
            unresolved=issued - confirmed,
            **private,
        )
    )


def _review(db: sqlite3.Connection, plan: FrozenMap, run_id: str) -> tuple[str, ...]:
    """Check the queried run's compatibility without changing historical evidence."""
    holds = [] if plan["schema"] == _PLAN_SCHEMA else ["legacy-pilot-plan"]
    if not holds and any("family_root" not in r for r in plan["trials"].values()):
        holds.append("unbound-pilot-family")
    prior = db.execute("SELECT name,body,root FROM runs WHERE id=?", (run_id,)).fetchone()
    if prior is not None:
        offer = plan["trials"].get(prior[0])
        try:
            state = journal._checked(prior[1], prior[2])
            matches = bool(
                offer
                and offer["request_id"] == digest(run_id)
                and state["run_id"] == run_id
                and digest(state["request"]) == state["identity"]
                and (plan["schema"] != _PLAN_SCHEMA or offer["native_request"] == state["identity"])
            )
        except (KeyError, ValueError, TypeError):
            matches = False
        if not matches:
            holds.append("conflicting-main-run")
    return tuple(holds)


def require_current(review: tuple[str, ...]) -> None:
    if review:
        reasons = ", ".join(review)
        raise ValueError(f"pilot requires review ({reasons}), prepare a separate main run ID")


def check_main(
    db: sqlite3.Connection,
    key: str,
    run_id: str,
    name: str,
    identity: str,
    expected_root: str | None,
) -> FrozenMap:
    """The claim fences every native request. Only a pilot handoff needs a selection."""
    entry = _read(db, key)
    plan, report = entry["plan"], entry["report"]
    require_current(_review(db, plan, run_id))
    offer = plan["trials"].get(name)
    if not offer or offer["request_id"] != digest(run_id) or offer["native_request"] != identity:
        raise ValueError("pilot reserved this run ID for a different main request")
    if expected_root is not None and (
        entry["state"] != "completed"
        or report["root"] != expected_root
        or report["selected"] != name
    ):
        raise ValueError("different or incomplete selected pilot receipt")
    if report is None:
        raise ValueError("pilot work is unresolved, inspect the record before a separate study")
    return charged(report)


def check_followup(db: sqlite3.Connection, key: str, run_id: str, name: str) -> FrozenMap:
    """Recheck the original family under the same database snapshot as the main run."""
    entry = _read(db, key, member=name)
    plan = entry["plan"]
    require_current(_review(db, plan, run_id))
    if "family" not in entry or plan["trials"][name]["request_id"] != digest(run_id):
        raise ValueError("missing pilot membership")
    if entry["report"] is None:
        raise ValueError("pilot work is unresolved")
    return FrozenMap({**entry["family"], "work": charged(entry["report"])})


def fresh_panel(trial: Trial, cases: Sequence[Case]) -> str | None:
    """Reject aliases even when the caller reopened only the selected trial."""
    source = trial._source
    family = trial._attempt.pilot_family
    if source.directory is not None and source.run_id is not None:
        path = source.directory / "investigations.sqlite"
        if not path.is_file():
            raise ValueError("missing source investigation")
        with _reader(path) as db:
            key = journal.pilot_key(db, source.run_id)
            if family is not None and family["plan"] != key:
                raise ValueError("changed pilot membership")
            if key is not None:
                family = check_followup(db, key, source.run_id, source.native.name)
    if family is None:
        return None
    markers = _identity(cases, source, source.key, knobs=family["shared_knobs"])
    if not set(family["ids"]).isdisjoint(map(digest, markers)):
        raise ValueError("follow-up cannot reuse a pilot input or group from any component")
    return str(family["plan"])


def pilot_record(profile: RSI, run_id: str) -> FrozenMap | None:
    """Inspect one pilot. The unsealed review reasons describe this run's current profile."""
    run_id = label(run_id)
    path = profile.directory / "investigations.sqlite"
    if not path.is_file():
        return None
    with _reader(path) as db:
        key = journal.pilot_key(db, run_id)
        if key is None:
            return None
        entry = _read(db, key)
        return FrozenMap({**entry, "review": _review(db, entry["plan"], run_id)})


@dataclass(slots=True, repr=False)
class Slot:
    db: sqlite3.Connection
    key: str
    header: str
    progress: Row
    seal: str

    def _update(self, **updates: Any) -> None:
        status = {**self.progress, **updates}
        stamp = _seal(self.header, status)
        change = self.db.execute(
            "UPDATE tuning_pilots_v1 SET progress=?,seal=? WHERE id=? AND seal=?",
            (canonical_json(status), stamp, self.key, self.seal),
        )
        if change.rowcount != 1:
            raise ValueError("pilot journal changed while active")
        self.progress = status
        self.seal = stamp

    def issue(self) -> None:
        # Record admission before a host could observe the call. Failure after
        # this commit is ambiguous and cannot be retried automatically.
        with self.db:
            self._update(issued=self.progress["issued"] + 1)

    def receive(self, group: int, metrics: FrozenMap) -> None:
        score = dict(group=group, metrics=metrics)
        i = self.progress["received"]
        head = digest([self.progress["head"], i, score])
        with self.db:
            self.db.execute(
                "INSERT INTO tuning_pilot_rows_v1 VALUES(?,?,?)",
                (self.key, i, canonical_json(score)),
            )
            self._update(received=i + 1, head=head)

    def finish(self, report: FrozenMap) -> None:
        with self.db:
            self._update(state=report["state"], report=report)
            # Verify on the publishing connection. A failed check rolls back
            # the terminal update, leaving a visible, non-retryable attempt.
            _read(self.db, self.key)


def _preview(db: sqlite3.Connection, items: tuple[Item, ...]) -> None:
    # Test whether the planned independent cases remain usable. Leave the
    # real reservations to the one separately authorized main study.
    db.execute("SAVEPOINT pilot_preview")
    for item in items:
        source = item.trial._source
        if db.execute("SELECT 1 FROM runs WHERE id=?", (source.run_id,)).fetchone():
            raise ValueError("main trial already started")
        for stage in ("development", "qualification", "verification"):
            tokens = getattr(source.roster, stage)
            if tokens:
                journal.reserve(db, source.native.name, _ledger(tokens, stage))
    db.execute("ROLLBACK TO pilot_preview")
    db.execute("RELEASE pilot_preview")


def _open(
    db: sqlite3.Connection, plan: FrozenMap, items: tuple[Item, ...], admit: Callable[[], None]
) -> Slot | FrozenMap:
    key = plan["root"]
    rosters = {i.trial.plan["component"]: _family(i) for i in items}
    header = FrozenMap(dict(plan=plan, evidence={k: v.to_dict() for k, v in rosters.items()}))
    stamp = digest(header)
    directory = items[0].trial._source.directory
    assert directory is not None
    bindings = tuple((i.trial._source.native, i.trial._source.criteria) for i in items)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if saved := db.execute("SELECT header FROM tuning_pilots_v1 WHERE id=?", (key,)).fetchone():
            if saved[0] != canonical_json(header):
                raise ValueError("pilot registration changed")
            entry = _read(db, key)
            if entry["state"] != "completed":
                raise RuntimeError(f"pilot already {entry['state']}, inspect pilot_record")
            for item in items:
                run_id = item.trial._source.run_id
                assert run_id is not None
                require_current(_review(db, plan, run_id))
            journal.bind_all(directory, bindings, existing=True)
            return entry["report"]
        admit()
        for offer in plan["trials"].values():
            request = offer["request_id"]
            if db.execute(
                "SELECT 1 FROM tuning_pilot_claims_v1 WHERE request=?", (request,)
            ).fetchone():
                raise ValueError("main trial belongs to a different pilot plan")
            db.execute("INSERT INTO tuning_pilot_claims_v1 VALUES(?,?)", (request, key))
        for component, evidence in rosters.items():
            journal.reserve(db, component, evidence, protect=True)
        _preview(db, items)
        journal.bind_all(directory, bindings)
        progress = dict(state="pending", issued=0, received=0, head=stamp, report=None)
        seal = _seal(stamp, progress)
        db.execute(
            "INSERT INTO tuning_pilots_v1 VALUES(?,?,?,?)",
            (key, canonical_json(header), canonical_json(progress), seal),
        )
    return Slot(db, key, stamp, progress, seal)


@contextmanager
def claim(
    plan: FrozenMap, items: tuple[Item, ...], admit: Callable[[], None]
) -> Iterator[Slot | FrozenMap | None]:
    directory = items[0].trial._source.directory
    if directory is None:
        admit()
        yield None
        return
    with ExitStack() as stack:
        owners = {
            name: stack.enter_context(journal.owner(directory, name))
            for name in sorted(plan["order"])
        }
        db = next(iter(owners.values()))
        db.executescript(_SCHEMA)
        yield _open(db, plan, items, admit)
