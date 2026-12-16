"""Follow measurements to the right proposals even when the account total is unchanged."""

from copy import deepcopy
from dataclasses import replace

import pytest

from librsi.discovery.contracts import DiscoverySpec
from librsi.discovery.journal import _linked_replay, invoice, replay
from librsi.identity import digest
from librsi.observatory.native import Native
from librsi.sessions import Request, Sessions
from tests.test_dsc_parallel import _host as parallel
from tests.test_session_routes import _host

SID = "paid-trials"
SCORES = (0.8, 0.99, 0.95, 0.97, 0.94, 0.87, 0.92, 0.88, 0.91, 0.94)


@pytest.mark.parametrize("stage", ["search", "confirmation", "verification"])
def test_correctly_rehashed_checkpoint_still_cannot_claim_a_different_paid_round(tmp_path, stage):
    with Sessions(tmp_path, _host(SCORES)) as sessions:
        sessions.start(SID, Request())
        token, receipts = sessions.store.snapshot(SID)
        valid = sessions.replay(SID)
        assert valid["invoice"]["spent"] == {"dollars": 91}
        first, second = token["state"]["rounds"][:2]
        assert first[stage]["gain"] != second[stage]["gain"]
        # Both halves of the wrong join agree with one paid action. No
        # charge, request or settlement in the database changes.
        second[stage] = first[stage]
        second[stage + "_action"] = first[stage + "_action"]
        sessions.store.cas(SID, token["revision"], token["state"])
        changed, actual = sessions.store.snapshot(SID)
        assert actual == receipts
        assert invoice(changed, actual) == valid["invoice"]
        with pytest.raises(ValueError, match="this round"):
            sessions.replay(SID)
    reader = Native(tmp_path)
    [journal] = reader.view()["journals"]
    with pytest.raises(ValueError) as error:
        reader.read(journal["id"])
    assert SID not in str(error.value)


def test_trial_order_counts_actual_attempts_and_binds_the_audit(tmp_path):
    with Sessions(tmp_path, _host((0.8, 0.751983, 0.96, 0.91))) as sessions:
        sessions.start(SID, Request())
        token, receipts = sessions.store.snapshot(SID)
        story, rows = _linked_replay(token, receipts)
        assert story == sessions.replay(SID)
    assert rows == [
        {"search": 1, "confirmation": 2},
        {"search": 3, "confirmation": 4, "verification": 5},
        {"search": 6, "confirmation": 7, "verification": 8},
    ]
    assert receipts[4]["action_id"] == "verification:0"
    assert token["state"]["audits"][0]["round"] == 1
    for field in ("configuration", "baseline", "plan"):
        changed = deepcopy(receipts)
        changed[1]["request"][field] = changed[2]["request"]["configuration"]
        with pytest.raises(ValueError):
            replay(token, changed)
    changed = deepcopy(token)
    changed["state"]["audits"][0]["round"] = 2
    with pytest.raises(ValueError, match="configuration"):
        replay(changed, receipts)
    changed = deepcopy(token)
    changed["state"]["rounds"][1]["verification"]["gain"] = 0
    with pytest.raises(ValueError, match="receipt"):
        replay(changed, receipts)
    changed = deepcopy(token)
    changed["state"]["verification"] += 1
    with pytest.raises(ValueError, match="counter"):
        replay(changed, receipts)


def test_discovery_choices_commit_to_the_correct_earlier_observations(tmp_path):
    host = replace(_host((0.8, 0.92, 0.94, 0.91)), discovery=DiscoverySpec("shape", "owner"))
    with Sessions(tmp_path, host) as sessions:
        sessions.start(SID, Request())
        token, receipts = sessions.store.snapshot(SID)
        events = sessions.replay(SID)["decisions"]
    rows = token["state"]["rounds"]
    assert len(events) == 3
    assert [event["evidence"] for event in events] == [
        digest([r["search"] for r in rows[:i]]) for i in range(3)
    ]
    # A self-consistent proposal that ignored the second observation.
    intent = rows[-1]["intent"]
    intent["evidence"] = events[1]["evidence"]
    intent["id"] = digest({k: v for k, v in intent.items() if k != "id"})
    with pytest.raises(ValueError, match="altered decision"):
        replay(token, receipts)


def test_a_parallel_comparison_binds_the_children_and_a_single_free_join(tmp_path):
    with Sessions(tmp_path, parallel()) as sessions:
        sessions.start(SID, Request())
        token, receipts = sessions.store.snapshot(SID)
    _, [row] = _linked_replay(token, receipts)
    assert row == dict(baseline=1, challenger=2, search=3, confirmation=4, verification=5)
    assert receipts[2]["actual"] == {}
    for field, value in (
        ("arm", "challenger"),
        ("parallel_trial", "search:1"),
        ("decision", "wrong"),
    ):
        bad = deepcopy(receipts)
        bad[0]["request"][field] = value
        with pytest.raises(ValueError, match="parallel|decision"):
            replay(token, bad)
