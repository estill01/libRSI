"""Follow-up admission, atomic evidence fencing and restart under a real native run."""

from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from typing import Any, Literal

import pytest

from librsi.autonomous import RSI, journal
from librsi.experimental import EvidenceLedger
from librsi.identity import FrozenMap, canonical_json, digest
from librsi.resources import Cancelled
from librsi.tuning import Case, prepare
from librsi.tuning._cases import _commit
from librsi.tuning._follow_journal import open_followup, record

type Source = tuple[Path, str, str, str]
_KEY = b"F" * 32


def _estimate(size: int, *, width: Literal[1, 2] = 1) -> int:
    return size * width


@pytest.fixture(scope="module")
def investigation(tmp_path_factory: pytest.TempPathFactory) -> Source:
    directory = tmp_path_factory.mktemp("native")
    trial = prepare(
        _estimate,
        [Case(n, group=f"site-{n}") for n in range(1, 9)],
        name="estimate",
        objective="maximize score",
        measure=lambda n, case: {"score": n},
        version="application-v1",
        case_key=_KEY,
        profile=RSI.open(directory),
        run_id="original",
    )
    result = trial.run().result
    assert result.disposition == "qualified"
    return directory, "estimate", result.run_id, digest(result.to_dict())


@pytest.fixture
def source(tmp_path: Path, investigation: Source) -> Source:
    directory, component, run_id, root = investigation
    return shutil.copytree(directory, tmp_path / "profile"), component, run_id, root


def _inputs(*, prefix: str = "new", family: str = "fresh") -> EvidenceLedger:
    evidence = EvidenceLedger()
    evidence.reserve(
        "followup",
        [{"case_id": f"{prefix}-{i}", "payload": f"private-value-{prefix}-{i}"} for i in (1, 2)],
        families=[family, prefix + "-other"],
        protected=True,
    )
    evidence.seal("followup", candidates=["candidate", "baseline"], scorer="host")
    return evidence


def _pin(**fields: Any) -> FrozenMap:
    return FrozenMap({**fields, "root": digest(fields)})


def _plan(source: Source, inputs: EvidenceLedger, maximum: int = 9) -> FrozenMap:
    return _pin(
        component=source[1],
        run_id=source[2],
        source_root=source[3],
        evidence_root=digest(inputs.to_dict()),
        maximum_calls=maximum,
        evaluations=2,
    )


def _revise(document: FrozenMap, **edits: Any) -> FrozenMap:
    fields = document.to_dict()
    del fields["root"]
    return _pin(**{**fields, **edits})


def _report(plan: FrozenMap, state: str = "completed") -> FrozenMap:
    inputs = _inputs()
    inputs.expose("followup", "recipient", purpose="assessment")
    return _pin(
        plan_root=plan["root"],
        source_root=plan["source_root"],
        state=state,
        accepted=False,
        evidence=inputs.to_dict(),
        resource_usage={
            "compute_units": float(plan["maximum_calls"]) if state == "completed" else 4.0,
            "evaluations": 2 if state == "completed" else 1,
        },
    )


def _db(source: Source) -> sqlite3.Connection:
    return sqlite3.connect(source[0] / "investigations.sqlite", timeout=0)


def _splits(source: Source) -> set[tuple[str, str, str, int]]:
    with closing(_db(source)) as db:
        return set(db.execute("SELECT * FROM splits"))


def test_one_atomic_claim_and_exact_completed_replay(source: Source) -> None:
    initial = _splits(source)
    assert record(*source) is None
    with closing(_db(source)) as db:
        assert not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='tuning_followups_v1'"
        ).fetchone()
    inputs = _inputs()
    plan = _plan(source, inputs)
    report = _report(plan)
    with open_followup(*source, plan, inputs) as slot:
        assert slot.result is None
        assert record(*source) == {"state": "pending", "plan": plan, "report": None}
        claimed = _splits(source)
        assert initial < claimed and len(claimed - initial) == 6
        assert all(row[-1] == 1 for row in claimed - initial)
        inputs.expose("followup", "recipient", purpose="assessment")
        slot.finish(report)
        assert slot.result == report
        with pytest.raises(RuntimeError):
            slot.finish(report)
    assert record(*source) == {"state": "completed", "plan": plan, "report": report}
    with open_followup(*source, plan, _inputs()) as replay:
        assert replay.result == report
        with pytest.raises(RuntimeError):
            replay.finish(report)
    other = _inputs(prefix="different", family="independent")
    with (
        pytest.raises(ValueError, match="different follow-up plan"),
        open_followup(*source, _plan(source, other), other),
    ):
        pytest.fail("a second plan reached the host")
    assert _splits(source) == claimed
    with journal.owner(source[0], source[1]) as db:
        with pytest.raises(ValueError, match="already used"):
            journal.reserve(db, source[1], _inputs())
        assert (
            "private-value" not in db.execute("SELECT body FROM tuning_followups_v1").fetchone()[0]
        )


def test_parent_family_overlap_rolls_back_plan_and_every_new_case(source: Source) -> None:
    before = _splits(source)
    native_group = digest(_commit(_KEY, "group", "site-1"))
    # The native reservation visits new ids and payloads before finding this overlap.
    overlap = _inputs(family=native_group)
    with (
        pytest.raises(ValueError, match="already used"),
        open_followup(*source, _plan(source, overlap), overlap),
    ):
        pytest.fail("a previously used family reached the host")
    assert _splits(source) == before and record(*source) is None
    fresh = _inputs()
    plan = _plan(source, fresh)
    with open_followup(*source, plan, fresh) as slot:
        slot.finish(_report(plan))


@pytest.mark.parametrize("mode", ["wal", "delete"])
def test_component_lease_excludes_writers_without_blocking_accounting(
    source: Source, mode: str
) -> None:
    directory, component, _, _ = source
    journal.configure(directory, mode)
    plan = _plan(source, _inputs())

    def compete() -> None:
        with open_followup(*source, plan, _inputs()):
            pytest.fail("concurrent follow-up entered measurement")

    with open_followup(*source, plan, _inputs()) as slot:
        with ThreadPoolExecutor(max_workers=1) as workers:
            with pytest.raises(RuntimeError, match="owns this target"):
                workers.submit(compete).result(timeout=5)
            pending = workers.submit(record, *source).result(timeout=5)
            assert pending and pending["state"] == "pending"
        with (
            pytest.raises(RuntimeError, match="owns this target"),
            journal.owner(directory, component),
        ):
            pytest.fail("native writer acquired an active follow-up lease")
        with closing(_db(source)) as db:
            db.execute("BEGIN IMMEDIATE")
            db.rollback()
        slot.finish(_report(plan))


def test_aborted_and_unsettled_slots_cannot_become_successes(source: Source) -> None:
    plan = _plan(source, _inputs())
    aborted = _report(plan, "aborted")
    with open_followup(*source, plan, _inputs()) as slot:
        with pytest.raises(ValueError, match="terminal state"):
            slot.finish(aborted)
        with pytest.raises(ValueError, match="terminal state"):
            slot.finish(_report(_plan(source, _inputs(), 15)))
        with pytest.raises(ValueError, match="report root"):
            slot.finish(FrozenMap({**_report(plan), "accepted": True}))
        slot.finish(aborted, aborted=True)
        assert slot.result is None
    with pytest.raises(RuntimeError):
        slot.finish(_report(plan))
    assert record(*source) == {"state": "aborted", "plan": plan, "report": aborted}
    with pytest.raises(RuntimeError, match="aborted"), open_followup(*source, plan, _inputs()):
        pytest.fail("aborted work was retried")


def test_preaccess_cancellation_preserves_the_unspent_quote(source: Source) -> None:
    inputs = _inputs()
    plan = _plan(source, inputs)
    stopped = _revise(
        _report(plan, "aborted"),
        evidence=inputs.to_dict(),
        resource_usage={"compute_units": 0, "evaluations": 0},
    )
    with open_followup(*source, plan, inputs) as slot:
        with pytest.raises(ValueError, match="charges"):
            slot.finish(_revise(_report(plan, "aborted"), evidence=inputs.to_dict()), aborted=True)
        slot.finish(stopped, aborted=True)
    assert record(*source) == {"state": "aborted", "plan": plan, "report": stopped}


def test_exception_before_settlement_preserves_claim_and_closes_slot(source: Source) -> None:
    inputs = _inputs()
    plan = _plan(source, inputs)
    with pytest.raises(Cancelled), open_followup(*source, plan, inputs) as slot:
        inputs.expose("followup", "recipient", purpose="assessment")
        raise Cancelled("interrupted before a receipt")
    assert record(*source) == {"state": "pending", "plan": plan, "report": None}
    with pytest.raises(RuntimeError, match="no open"):
        slot.finish(_report(plan))
    with pytest.raises(RuntimeError, match="pending"), open_followup(*source, plan, _inputs()):
        pytest.fail("a cancelled callback was retried")


def test_terminal_receipt_requires_the_exact_roster_and_single_assessment(source: Source) -> None:
    plan = _plan(source, _inputs())
    report = _report(plan)
    wrong = _inputs(prefix="different")
    wrong.expose("followup", "recipient", purpose="assessment")
    audit = _inputs()
    audit.expose("followup", "recipient", purpose="audit")
    repeated = _inputs()
    for _ in range(2):
        repeated.expose("followup", "recipient", purpose="assessment")
    with open_followup(*source, plan, _inputs()) as slot:
        for evidence in (_inputs(), wrong, audit, repeated):
            with pytest.raises(ValueError, match="exposure or roster"):
                slot.finish(_revise(report, evidence=evidence.to_dict()))
        for receipt in (
            _revise(report, source_root=digest("other")),
            _revise(report, deployment_authorized=True),
            _revise(_report(plan, "aborted"), accepted=True),
        ):
            with pytest.raises(ValueError, match="terminal state"):
                slot.finish(receipt, aborted=receipt["state"] == "aborted")
        slot.finish(report)


@pytest.mark.parametrize("state", ["completed", "aborted"])
def test_charges_must_be_whole_bounded_and_complete_on_success(source: Source, state: str) -> None:
    plan = _plan(source, _inputs())
    report = _report(plan, state)
    with open_followup(*source, plan, _inputs()) as slot:
        for meter, bound in (("compute_units", 9), ("evaluations", 2)):
            for amount in (
                -1,
                0.5,
                True,
                bound + 1,
                None,
                *([bound - 1] if state == "completed" else []),
            ):
                bill = {**report["resource_usage"], meter: amount}
                with pytest.raises(ValueError, match="charges"):
                    slot.finish(_revise(report, resource_usage=bill), aborted=state == "aborted")
        slot.finish(report, aborted=state == "aborted")
    assert record(*source) == {"state": state, "plan": plan, "report": report}


def test_hard_exit_keeps_quote_and_protected_inputs_without_permitting_redispatch(
    source: Source,
) -> None:
    plan = _plan(source, _inputs())
    before = _splits(source)
    code = """
import json, os, sys
from pathlib import Path
from librsi.experimental import EvidenceLedger
from librsi.identity import FrozenMap
from librsi.tuning._follow_journal import open_followup
source = (Path(sys.argv[1]), *sys.argv[2:5])
plan, evidence = json.loads(sys.argv[5])
with open_followup(*source, FrozenMap(plan), EvidenceLedger.from_dict(evidence)) as slot:
    if slot.result is None:
        os._exit(79)
"""
    death = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            code,
            *map(str, source),
            canonical_json([plan, _inputs().to_dict()]),
        ],
        timeout=10,
        check=False,
    )
    assert death.returncode == 79
    pending = record(*source)
    assert pending == {"state": "pending", "plan": plan, "report": None}
    assert pending and pending["plan"]["maximum_calls"] == 9
    assert len(_splits(source) - before) == 6
    with pytest.raises(RuntimeError, match="pending"), open_followup(*source, plan, _inputs()):
        pytest.fail("uncertain charges caused automatic redispatch")
    with (
        pytest.raises(ValueError, match="different follow-up plan"),
        open_followup(*source, _plan(source, _inputs(), 20), _inputs()),
    ):
        pytest.fail("a changed ceiling reopened spent work")


def test_only_the_sealed_fresh_plan_for_the_completed_source_can_open(source: Source) -> None:
    directory, component, run_id, root = source
    missing = directory / "absent"
    before = _splits(source)
    for wrong in (
        (missing, component, run_id, root),
        (directory, "wrong", run_id, root),
        (directory, component, "wrong", root),
        (directory, component, run_id, digest("wrong")),
    ):
        with (
            pytest.raises(ValueError, match="source"),
            open_followup(*wrong, _plan(wrong, _inputs()), _inputs()),
        ):
            pytest.fail("bogus source obtained access")
    assert not missing.exists()
    plan = _plan(source, _inputs())
    for invalid in (
        FrozenMap({**plan, "maximum_calls": 100}),
        _plan(source, _inputs(prefix="x")),
        _revise(plan, component="another"),
        _revise(plan, run_id="another"),
        _revise(plan, maximum_calls=0),
        _revise(plan, evaluations=True),
    ):
        with pytest.raises(ValueError), open_followup(*source, invalid, _inputs()):
            pytest.fail("mismatched plan obtained access")
    extra = _inputs()
    extra.reserve("development", [1])
    exposed = _inputs()
    exposed.expose("followup", "recipient", purpose="audit")
    unprotected = EvidenceLedger()
    unprotected.reserve("followup", [1], protected=False)
    unprotected.seal("followup", candidates=["c"], scorer="s")
    for evidence in (extra, exposed, unprotected):
        with (
            pytest.raises(ValueError, match="protected followup"),
            open_followup(*source, _plan(source, evidence), evidence),
        ):
            pytest.fail("invalid evidence obtained access")
    assert record(*source) is None and _splits(source) == before


@pytest.mark.parametrize(
    "change", ["incomplete", "result", "request", "reservation", "ledger", "bill"]
)
def test_parent_tampering_blocks_reservation_even_with_a_recomputed_checkpoint(
    source: Source, change: str
) -> None:
    with closing(_db(source)) as db, db:
        row = json.loads(db.execute("SELECT body FROM runs").fetchone()[0])
        if change == "incomplete":
            del row["result"]
        elif change == "result":
            row["result"]["active"] = {"width": 99}
        elif change == "request":
            row["request"]["seed"] += 1
        elif change in ("ledger", "bill"):
            checkpoint = row["ledger"]
            checkpoint["body"]["nodes"][0]["usage"]["memory_mb"] = "10"
            if change == "bill":
                checkpoint["digest"] = digest(checkpoint["body"])
        else:
            db.execute("DELETE FROM splits WHERE protected=1")
        db.execute("UPDATE runs SET body=?,root=?", (canonical_json(row), digest(row)))
    before = _splits(source)
    with pytest.raises(ValueError), open_followup(*source, _plan(source, _inputs()), _inputs()):
        pytest.fail("damaged parent obtained access")
    assert _splits(source) == before


@pytest.mark.parametrize("damage", ["parent", "pending", "receipt", "fence"])
def test_interference_cannot_replace_or_replay_a_followup(source: Source, damage: str) -> None:
    plan = _plan(source, _inputs())
    with open_followup(*source, plan, _inputs()) as slot:
        if damage in ("receipt", "fence"):
            slot.finish(_report(plan))
        with closing(_db(source)) as db, db:
            if damage == "parent":
                row = json.loads(db.execute("SELECT body FROM runs").fetchone()[0])
                row["head"] = digest("changed")
                db.execute("UPDATE runs SET body=?,root=?", (canonical_json(row), digest(row)))
            elif damage == "fence":
                db.execute("DELETE FROM splits WHERE key=?", (digest("fresh"),))
            else:
                row = json.loads(db.execute("SELECT body FROM tuning_followups_v1").fetchone()[0])
                if damage == "pending":
                    row["plan"]["maximum_calls"] += 1
                else:
                    row["report"] = _revise(_report(plan), accepted=True)
                db.execute("UPDATE tuning_followups_v1 SET body=?", (canonical_json(row),))
        if damage in ("parent", "pending"):
            with pytest.raises(ValueError, match="changed"):
                slot.finish(_report(plan))
    with pytest.raises(ValueError):
        record(*source)
    with pytest.raises(ValueError), open_followup(*source, plan, _inputs()):
        pytest.fail("damaged follow-up returned a report")
