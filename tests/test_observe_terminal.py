"""The last charge must remain inspectable even if a run filled its observation allowance."""

from copy import deepcopy
from dataclasses import replace

import pytest

from librsi.observatory import Observatory, journal, verify_export
from librsi.observatory.contracts import canonical, digest
from tests.test_observe_export import DEMO, _files, _job
from tests.test_observe_polling import _checkpoint, _start


def _extra(row, state, kind="status"):
    # A freshly computed hash alone is insufficient for a legal transition.
    forged = deepcopy(row)
    n = row["seq"] + 1
    item = dict(
        kind=kind,
        title="Extra",
        detail="",
        at=row["updated"],
        seq=n,
        state=state,
        previous=row["revision"],
    )
    item["revision"] = digest(item)
    forged["events"].append(item)
    forged.update(seq=n, state=state, revision=item["revision"])
    return canonical(forged)


@pytest.mark.slow
def test_final_model_allowance_survives_cancellation_at_the_actual_ceiling(tmp_path):
    owner = journal.Journal(tmp_path / "live", "live")
    run = _start(owner)
    note = dict(kind="stage", title="Measured", detail="")
    for _ in range(journal.MAX_EVENTS - 3):
        owner.append(run, note)
    owner.append(run, _checkpoint("pending", model_calls=1))
    full = owner.read(run)
    assert full["seq"] == 1500
    with pytest.raises(journal.Conflict):
        owner.append(run, note)
    with pytest.raises(journal.Conflict):
        owner.append(run, note, state="cancelling")
    end = dict(kind="status", title="Stop requested", detail="")
    owner.append(run, end, state="cancelling")
    stopping = owner.read(run)
    owner.append(run, dict(end, usage={"tokens": 3}), state="cancelled")
    stopped = owner.read(run)
    assert stopped["seq"] == 1502 and stopped["state"] == "cancelled"
    assert stopped["usage"]["tokens"] == 3 and stopping["usage"]["tokens"] == 0
    before = _files(tmp_path)
    with Observatory(tmp_path, readonly=True) as source:
        for row in (full, stopping, stopped):
            assert row["unconfirmed_model_use"]
            receipt = verify_export(canonical(row), source=source)
            assert receipt["through"] == receipt["event_hashes"] == row["seq"]
        # Preserve the ordinary event cap. Reject a stop slot repurposed as
        # a measurement, a second stop request and an already closed history.
        for content in (
            _extra(full, "running"),
            _extra(full, "cancelling", "stage"),
            _extra(stopping, "cancelling"),
            _extra(stopped, "cancelled"),
        ):
            with pytest.raises(ValueError, match="inconsistent"):
                verify_export(content)
    assert _files(tmp_path) == before


def test_full_investigation_can_finish_but_no_terminal_can_continue(tmp_path, monkeypatch):
    # Queued, running, one measured checkpoint. Permit final settlement.
    monkeypatch.setattr(journal, "MAX_EVENTS", 3)
    with Observatory(tmp_path) as owner:
        row = owner.wait(owner.submit(replace(DEMO, run=_job), submission="finish"))
        assert row["seq"] == 4 and row["state"] == "completed"
        assert row["usage"] == {"compute_units": 2}
        assert verify_export(canonical(row), source=owner)["event_hashes"] == 4
    short = journal.Journal(tmp_path / "live", "live")
    rid = _start(short, "failed")
    short.append(rid, dict(kind="status", title="Failed", detail=""), state="failed")
    last = short.read(rid)
    monkeypatch.setattr(journal, "MAX_EVENTS", 10)
    with pytest.raises(ValueError, match="inconsistent"):
        verify_export(_extra(last, "failed"))
