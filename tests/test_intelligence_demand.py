"""Measured gaps, deliberate disclosure and the recipient's economic decision."""

import json
from dataclasses import replace
from typing import Any

import pytest

from librsi.autonomous import Objective
from librsi.discovery.diagnosis import Observation
from librsi.identity import digest
from librsi.intelligence.demand import Check, Interest, Lead, Target, derive, disclose, scan
from librsi.tuning import Activity

TARGET = Target(
    owner="buyer",
    purpose="reduce-work",
    revision=digest("workload-v2"),
    baseline=digest("incumbent"),
    objective=Objective(minimize="work", description="private project objective"),
    desired=8,
    unit="reads",
    horizon=400,
    currency="USD",
    topic="paging",
    requires=("seek", "keys"),
)
ROWS = (Observation("private-case", "g", {"work": 12}),)
NEED = derive(TARGET, ROWS)
LEAD = Lead(
    issuer="lab",
    item="page",
    revision=digest("page-v1"),
    terms=digest("reviewed"),
    intent="acquire",
    topics=("paging",),
    capabilities=("keys", "seek"),
    expires_at=300,
)


def allow(_: Check) -> bool:
    return True


def test_gap_uses_equal_group_weights_and_exact_objective():
    rows = (
        Observation("a", "g", {"work": 4}),
        Observation("b", "g", {"work": 8}),
        Observation("c", "h", {"work": 20}),
    )
    actual = derive(TARGET, rows)
    assert (actual.status, actual.support, actual.observed, actual.gap) == ("shortfall", 2, 13, 5)
    assert derive(TARGET, rows[::-1]).root == actual.root
    assert derive(TARGET, rows, minimum_support=2).root != actual.root
    assert derive(TARGET, rows, minimum_support=3).status == "unresolved"
    assert derive(replace(TARGET, desired=14), rows).status == "satisfied"
    larger = replace(TARGET, objective=Objective(maximize="work"), desired=17)
    assert derive(larger, rows).gap == 4
    assert derive(replace(larger, desired=13), rows).gap == 0
    assert derive(TARGET).status == "unresolved" and derive(TARGET).gap is None
    assert derive(TARGET, explore=True).status == "explore"
    assert derive(replace(TARGET, horizon=600), rows).root != actual.root
    with pytest.raises(ValueError, match="duplicate"):
        derive(TARGET, rows + rows)
    with pytest.raises(PermissionError):
        replace(rows[0], role="qualification")


def test_unknown_is_not_success_and_each_guard_survives():
    t = replace(TARGET, objective=Objective(minimize="work", constraints=["complete == 1"]))
    assert derive(t, ROWS).missing == ("complete",)
    assert derive(t, ROWS).status == "unresolved"
    assert derive(TARGET, [replace(ROWS[0], failure=None)]).status == "unresolved"
    row = replace(ROWS[0], scores={"work": 1, "complete": 0}, failure=True)
    result = derive(t, [row])
    assert (result.status, result.gap, result.guards) == ("repair", 0, ("complete", "failure"))
    assert (
        derive(replace(TARGET, objective=Objective(minimize="work", minimum_effect=5)), ROWS).status
        == "satisfied"
    )


def test_ranked_activity_is_measured_per_outer_use_not_inferred_savings():
    activity = Activity(limit=1)
    activity.record_total("private-component", calls=10, elapsed_ns=0, work=96, recursive_calls=2)
    (lead,) = activity.rank(focus="work")
    outcome = derive(TARGET, opportunity=lead)
    assert (outcome.support, outcome.observed, outcome.gap) == (8, 12, 4)
    assert lead.share == 1
    with pytest.raises(ValueError, match="additive"):
        derive(replace(TARGET, objective=Objective(minimize="elapsed_ns")), opportunity=lead)
    assert not activity.record("overflow", elapsed_ns=1)
    (lead,) = activity.rank(focus="work")
    assert derive(TARGET, opportunity=lead).status == "unresolved"
    assert derive(
        replace(TARGET, objective=Objective(minimize="work", constraints=["work <= 8"])),
        opportunity=lead,
    ).missing == ("case_constraints", "dropped")
    with pytest.raises(ValueError):
        derive(TARGET, ROWS, opportunity=lead)


def test_interest_is_a_separately_authorized_projection_without_private_commitments():
    intent = Interest(intent="acquire", topic="paging", requires=("keys",))
    grant = Check(NEED.root, "disclose", intent.root, "catalog")
    encoded = disclose(NEED, intent, destination="catalog", permit=lambda c: c == grant)
    assert json.loads(encoded) == {
        "schema": "librsi.interest/v1",
        "topic": "paging",
        "requires": ["keys"],
        "intent": "acquire",
    }
    assert Interest.from_json(encoded) == intent
    for dest, request in [("elsewhere", intent), ("catalog", replace(intent, topic=None))]:
        with pytest.raises(PermissionError):
            disclose(NEED, request, destination=dest, permit=lambda c: c == grant)
    with pytest.raises(ValueError):
        disclose(NEED, replace(intent, requires=("private",)), destination="catalog", permit=allow)
    with pytest.raises(PermissionError):
        disclose(
            derive(replace(TARGET, owner="other"), ROWS),
            intent,
            destination="catalog",
            permit=lambda c: c == grant,
        )
    assert (
        disclose(
            derive(replace(TARGET, owner="other"), ROWS),
            intent,
            destination="catalog",
            permit=allow,
        )
        == encoded
    )


@pytest.mark.parametrize("message", [LEAD, Interest(intent="contribute", topic=None)])
def test_lead_and_interest_wire_reject_ambiguous_or_extra_fields(message: Any):
    raw = message.encode()
    assert type(message).from_json(raw) == message
    for bad in [
        b'{"intent":"acquire",' + raw[1:],
        b'{"private":3,' + raw[1:],
        raw.replace(b"/v1", b"/v2"),
        b"!" * 262145,
    ]:
        with pytest.raises(ValueError):
            type(message).from_json(bad)
    with pytest.raises(ValueError):
        replace(message, intent="execute")


def test_first_match_correction_and_loss_recompute_against_a_full_snapshot():
    active = {LEAD.root}

    def permitted(c: Check) -> bool:
        return c.demand == NEED.root and c.action == "inspect" and c.subject in active

    def refresh(leads, previous=None, now=200):
        return scan(NEED, leads, now=now, previous=previous, permit=permitted)

    empty = refresh([])
    first = refresh([LEAD, LEAD], empty)
    assert first.added == (LEAD.root,) and first.matches[0].exact
    assert refresh([LEAD], first).added == ()
    change = replace(LEAD, revision=digest("v2"), capabilities=("seek",))
    active.add(change.root)
    with pytest.raises(ValueError, match="conflicting"):
        refresh([change, LEAD], first)
    after = refresh([change], first)
    assert after.removed == (LEAD.root,) and after.added == (change.root,)
    assert after.matches[0].unconfirmed == ("keys",)
    active.clear()
    lost = refresh([change], after)
    assert lost.removed == (change.root,) and not lost.matches
    active.add(LEAD.root)
    assert refresh([LEAD], lost).added == first.added
    assert not refresh([LEAD], first, now=300).matches
    with pytest.raises(ValueError, match="mix"):
        scan(
            derive(replace(TARGET, owner="other"), ROWS),
            [LEAD],
            permit=allow,
            now=10,
            previous=first,
        )


def test_broad_discovery_never_widens_live_permission_or_purpose():
    unrelated = replace(LEAD, item="other", topics=())
    sponsor = replace(LEAD, intent="sponsor")
    batch = [unrelated, sponsor, LEAD]
    assert scan(NEED, batch, now=3, permit=allow).roots == (LEAD.root,)
    result = scan(NEED, batch, now=3, permit=allow, broad=True)
    assert result.roots == (unrelated.root, LEAD.root)
    assert not result.matches[0].exact

    def offline(_: Check) -> bool:
        raise TimeoutError

    assert not scan(NEED, batch, now=3, permit=offline, broad=True).roots
    assert scan(NEED, batch, now=3, permit=allow, intents=("sponsor",)).roots == (sponsor.root,)


def test_requirements_keep_repair_missing_evidence_and_exploration_distinct():
    (question,) = NEED.requirements
    assert (question.kind, question.subject, question.demand) == ("method", "work", NEED.root)
    assert question.root != NEED.root
    t = replace(TARGET, objective=Objective(minimize="work", constraints=["complete == 1"]))
    rows = [replace(ROWS[0], failure=True)]
    issue = derive(t, rows)
    assert [(r.kind, r.subject) for r in issue.requirements] == [
        ("repair", "failure"),
        ("evidence", "complete"),
    ]
    assert [r.kind for r in derive(TARGET, explore=True).requirements] == [
        "evidence",
        "investigation",
    ]
    assert not derive(replace(TARGET, desired=14), ROWS).requirements
    intent = Interest(intent="evaluate", topic=TARGET.topic)
    projected = disclose(NEED, intent, destination="study", permit=allow)
    assert question.root.encode() not in projected and NEED.root.encode() not in projected
    assert "work" not in projected.decode()


def test_outside_metadata_cannot_replace_a_local_objective_or_rewrite_the_scan():
    for horizon in (False, 0, 2**53):
        with pytest.raises(ValueError):
            replace(TARGET, horizon=horizon)
    with pytest.raises(ValueError):
        replace(TARGET, origin="publisher")
    with pytest.raises(ValueError):
        derive(TARGET, ROWS, minimum_support=0)
    private = scan(NEED, [LEAD], now=50, permit=allow)
    assert private.root != scan(NEED, [], now=50, permit=allow).root
    with pytest.raises(ValueError):
        scan(NEED, [LEAD], now=50, permit=allow, intents=("all",))
    row: Any = LEAD.to_dict()
    for read in (
        lambda: replace(TARGET, objective=row),
        lambda: derive(row, ROWS),
        lambda: derive(TARGET, [row]),
        lambda: scan(row, [LEAD], now=50, permit=allow),
        lambda: scan(NEED, [row], now=50, permit=allow),
        lambda: disclose(NEED, row, destination="catalog", permit=allow),
    ):
        with pytest.raises(TypeError):
            read()


def test_nested_failure_counts_do_not_determine_the_callers_failure_rate():
    activity = Activity(limit=1)
    activity.record_total("reader", calls=12, elapsed_ns=8, failures=3, recursive_calls=2)
    (hot,) = activity.rank(focus="errors")
    issue = replace(TARGET, objective=Objective(minimize="failed"), desired=0, unit="fraction")
    with pytest.raises(ValueError, match="outer-call failures"):
        derive(issue, opportunity=hot)
