"""One paid follow-up per completed investigation, under the native target lease."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..autonomous import journal
from ..autonomous.contracts import Result, label
from ..experimental import EvidenceLedger
from ..identity import FrozenMap, canonical_json, digest

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tuning_followups_v1 (
    name TEXT NOT NULL, run_id TEXT NOT NULL, body TEXT NOT NULL, root TEXT NOT NULL,
    PRIMARY KEY(name,run_id)
)
"""


def _reserved(db: sqlite3.Connection, component: str, evidence: Mapping[str, Any]) -> None:
    """Verify the original fences in place without reserving them a second time."""
    for split in evidence["splits"].values():
        for kind in ("ids", "payloads", "families"):
            for key in set(split[kind]):
                row = db.execute(
                    "SELECT protected FROM splits WHERE name=? AND kind=? AND key=?",
                    (component, kind, key),
                ).fetchone()
                if not row or (split["protected"] and row != (1,)):
                    raise ValueError("missing investigation evidence reservation")


@dataclass(frozen=True, slots=True)
class _Source:
    component: str
    run_id: str
    root: str

    @property
    def key(self) -> tuple[str, str]:
        return label(self.component), label(self.run_id)

    def verify(self, db: sqlite3.Connection, plan: FrozenMap | None = None) -> str:
        row = db.execute("SELECT body,root FROM runs WHERE name=? AND id=?", self.key).fetchone()
        if row is None:
            raise ValueError("missing source investigation")
        try:
            state = journal._checked(*row)
            result = Result.from_dict(state["result"])
            account, unresolved = journal._account(state)
            if (
                state["run_id"] != self.run_id
                or result.run_id != self.run_id
                or digest(state["request"]) != state["identity"]
                or digest(result.to_dict()) != self.root
                or digest(result.evidence) != digest(state["evidence"])
                or unresolved is not None
                # The parent takes its timing snapshot before the final checkpoint.
                or any(
                    result.resource_usage.get(key) != amount
                    for key, amount in account.usage.items()
                    if key != "seconds"
                )
            ):
                raise ValueError("source investigation changed")
            pilot = journal.pilot_key(db, self.run_id)
            if state.get("pilot_plan") != pilot or (
                plan is not None and plan.get("pilot_plan") != pilot
            ):
                raise ValueError("missing or changed pilot family")
            if pilot is not None:
                from ._pilot_journal import check_followup

                saved = check_followup(db, pilot, self.run_id, self.component)["work"]
                if (
                    digest(saved) != digest(result.pilot)
                    or digest(saved) != digest(state.get("pilot_work"))
                    or plan is not None
                    and plan.get("pilot_decision") != saved["decision_root"]
                ):
                    raise ValueError("changed pilot invoice")
            elif result.pilot is not None or state.get("pilot_work") is not None:
                raise ValueError("missing pilot for this invoice")
            EvidenceLedger.from_dict(state["evidence"])
            _reserved(db, self.component, state["evidence"])
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("expected a completed source investigation") from error
        return str(row[1])

    def stamp(self, parent: str, entry: FrozenMap) -> str:
        return digest(["librsi.tuning.followup-journal/v1", self.key, parent, entry])


def _checked(document: FrozenMap, kind: str) -> None:
    if not isinstance(document, FrozenMap):
        raise ValueError(f"expected a frozen follow-up {kind}")
    fields = document.to_dict()
    root = fields.pop("root", None)
    if root != digest(fields):
        raise ValueError(f"invalid follow-up {kind} root")


def _inputs(source: _Source, plan: FrozenMap, data: Mapping[str, Any]) -> EvidenceLedger:
    _checked(plan, "plan")
    if (
        plan.get("source_root") != source.root
        or plan.get("component", source.component) != source.component
        or plan.get("run_id", source.run_id) != source.run_id
        or plan.get("evidence_root") != digest(data)
    ):
        raise ValueError("follow-up plan does not match its source or evidence")
    for limit in (plan.get("maximum_calls"), plan.get("evaluations", 1)):
        if type(limit) is not int or limit < 1:
            raise ValueError("invalid follow-up charge bound")
    roster = EvidenceLedger.from_dict(data)
    if (
        set(data["splits"]) != {"followup"}
        or not data["splits"]["followup"]["protected"]
        or "followup" not in data["seals"]
        or roster.exposures
    ):
        raise ValueError("supply only fresh, sealed and protected followup inputs")
    return roster


def _terminal(plan: FrozenMap, report: FrozenMap, state: str) -> None:
    _checked(report, "report")
    if (
        state not in ("completed", "aborted")
        or report.get("state") != state
        or report.get("plan_root") != plan["root"]
        or report.get("source_root", plan["source_root"]) != plan["source_root"]
        or report.get("deployment_authorized", False) is not False
        or (state == "aborted" and report.get("accepted", False) is not False)
    ):
        raise ValueError("follow-up report does not match its plan or terminal state")
    supplied = report.get("evidence")
    if not isinstance(supplied, FrozenMap):
        raise ValueError("missing follow-up evidence")
    try:
        exposures = EvidenceLedger.from_dict(supplied).exposures
    except (KeyError, AttributeError, IndexError, TypeError) as error:
        raise ValueError("invalid follow-up evidence") from error
    # Removing the single assessment must restore the exact pre-access commitment.
    initial = dict(supplied)
    del initial["root"]
    initial["exposures"] = []
    initial["root"] = digest(initial)
    if (
        digest(initial) != plan["evidence_root"]
        or len(exposures) > 1
        or (not exposures and state == "completed")
        or (exposures and exposures[0].purpose != "assessment")
    ):
        raise ValueError("invalid follow-up exposure or roster")
    usage = report.get("resource_usage")
    if not isinstance(usage, FrozenMap):
        raise ValueError("missing follow-up charges")
    for bound, meter in (("maximum_calls", "compute_units"), ("evaluations", "evaluations")):
        if bound not in plan:
            continue
        actual = usage.get(meter)
        if (
            not isinstance(actual, int | float)
            or isinstance(actual, bool)
            or not actual.is_integer()
            or not 0 <= actual <= plan[bound]
            or (state == "completed" and actual != plan[bound])
            or (not exposures and actual)
        ):
            raise ValueError("follow-up charges do not match the plan")


def _read(db: sqlite3.Connection, source: _Source, parent: str) -> FrozenMap | None:
    row = db.execute(
        "SELECT body,root FROM tuning_followups_v1 WHERE name=? AND run_id=?", source.key
    ).fetchone()
    if row is None:
        return None
    entry = FrozenMap(json.loads(row[0]))
    if (
        set(entry) != {"plan", "state", "report", "evidence"}
        or source.stamp(parent, entry) != row[1]
        or canonical_json(entry) != row[0]
    ):
        raise ValueError("follow-up journal integrity check failed")
    _inputs(source, entry["plan"], entry["evidence"])
    _reserved(db, source.component, entry["evidence"])
    if entry["state"] != "pending" or entry["report"] is not None:
        _terminal(entry["plan"], entry["report"], entry["state"])
    return entry


@contextmanager
def _reader(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        yield db


def record(directory: Path, component: str, run_id: str, source_root: str) -> FrozenMap | None:
    """Read a committed accounting snapshot, including an interrupted plan's quote."""
    path = directory / "investigations.sqlite"
    if not path.is_file():
        return None
    source = _Source(component, run_id, source_root)
    with _reader(path) as db:
        parent = source.verify(db)
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tuning_followups_v1'"
        ).fetchone():
            return None
        entry = _read(db, source, parent)
    if entry is None:
        return None
    return FrozenMap({key: entry[key] for key in ("state", "plan", "report")})


@dataclass(slots=True, repr=False)
class Slot:
    """Only the owner of a new claim can publish its single terminal receipt."""

    _db: sqlite3.Connection | None
    _source: _Source
    _parent: str
    _entry: FrozenMap

    @property
    def result(self) -> FrozenMap | None:
        return self._entry["report"] if self._entry["state"] == "completed" else None

    def finish(self, report: FrozenMap, *, aborted: bool = False) -> None:
        db = self._db
        if db is None or self._entry["state"] != "pending":
            raise RuntimeError("no open follow-up reservation")
        if type(aborted) is not bool:
            raise TypeError("mark a follow-up abort explicitly")
        state = "aborted" if aborted else "completed"
        _terminal(self._entry["plan"], report, state)
        final = FrozenMap({**self._entry, "state": state, "report": report})
        source = self._source
        with db:
            db.execute("BEGIN IMMEDIATE")
            if source.verify(db) != self._parent:
                raise ValueError("source investigation changed during follow-up")
            _reserved(db, source.component, self._entry["evidence"])
            changed = db.execute(
                """UPDATE tuning_followups_v1 SET body=?,root=?
                   WHERE name=? AND run_id=? AND root=? AND body=?""",
                (
                    canonical_json(final),
                    source.stamp(self._parent, final),
                    *source.key,
                    source.stamp(self._parent, self._entry),
                    canonical_json(self._entry),
                ),
            )
            if changed.rowcount != 1:
                raise ValueError("follow-up reservation changed before settlement")
        self._entry = final


@contextmanager
def open_followup(
    directory: Path,
    component: str,
    run_id: str,
    source_root: str,
    plan: FrozenMap,
    evidence: EvidenceLedger,
) -> Iterator[Slot]:
    """Claim all protected identities before dispatch. Never retry an uncertain attempt."""
    source = _Source(component, run_id, source_root)
    # Freeze the pre-access roster. The caller records exposure after admission.
    data = FrozenMap(evidence.to_dict())
    roster = _inputs(source, plan, data)
    path = directory / "investigations.sqlite"
    if not path.is_file():
        raise ValueError("missing source investigation")
    with _reader(path) as reader:
        parent = source.verify(reader, plan)
    with journal.owner(directory, component) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if source.verify(db, plan) != parent:
                raise ValueError("source investigation changed before follow-up")
            db.execute(_SCHEMA)
            entry = _read(db, source, parent)
            if entry is None:
                entry = FrozenMap(dict(state="pending", plan=plan, report=None, evidence=data))
                journal.reserve(db, component, roster, protect=True)
                db.execute(
                    "INSERT INTO tuning_followups_v1 VALUES (?,?,?,?)",
                    (*source.key, canonical_json(entry), source.stamp(parent, entry)),
                )
            elif entry["plan"]["root"] != plan["root"]:
                raise ValueError("different follow-up plan for this investigation")
            elif entry["state"] != "completed":
                raise RuntimeError(f"follow-up already {entry['state']}, inspect its record")

        # The separate owner lease remains held, with no open investigation transaction.
        slot = Slot(db, source, parent, entry)
        try:
            yield slot
        finally:
            slot._db = None
