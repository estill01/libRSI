"""Decision and evidence boundaries for real local exchange trials."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery import Action
from librsi.discovery.knowledge import Catalog
from librsi.exchange import Observation, assess
from librsi.identity import canonical_json
from librsi.resources import Budget, BudgetExceeded, Ledger
from librsi.sessions import Case, Cohort, Cohorts, Criterion, Goal, Request, Sessions
from librsi.sessions.curation import CaseSource, exposure_manifest

from .exchange_fixtures import NOW, evidence, package, profile, release
from .test_exchange_bridge import Study, measure, panel


def _refused(s: Study, cases: Cohort) -> None:
    def unexpected(config: Mapping[str, Any], case: Case) -> Observation:
        pytest.fail("an ineligible trial reached the evaluator")

    with pytest.raises((PermissionError, ValueError)):
        s.trial(measure=unexpected, panel=cases)
    assert not s.journal.history()
    assert s.ledger.usage["evaluations"] == s.ledger.usage["cost_usd"] == 0


def test_previous_audit_cannot_become_an_exchange_trial(tmp_path: Path) -> None:
    s = Study(tmp_path)
    past = Cohorts(Cohort("initial", (Case("first", 0),)), (), (), (panel(),))
    source = CaseSource(
        "orders", "2", tuple(Case(f"new-{i}", {"new": i}) for i in range(4)), permitted=True
    )
    current = source.curate(
        development=1,
        confirmations=(1,),
        verifications=(1,),
        audits=(1,),
        previous=(exposure_manifest(past),),
    )
    s.host = replace(s.host, cohorts=current)
    # Different IDs, identical payloads from the previous audit.
    _refused(s, panel("renamed"))


def test_transformed_confirmation_still_protects_the_original_payload(tmp_path: Path) -> None:
    s = Study(tmp_path)
    source = CaseSource("orders", "1", panel("different", count=4).cases, permitted=True)
    current = source.curate(
        development=1,
        confirmations=(1,),
        verifications=(1,),
        audits=(1,),
        transform=lambda p: {"normalized": p["case"]},
        transform_id="normalize-v1",
        ledger=Ledger(Budget()),
    )
    s.host = replace(s.host, cohorts=current)
    _refused(s, panel())


@pytest.mark.parametrize("split", ["development", "confirmation", "audit"])
@pytest.mark.parametrize("session_first", [True, False])
def test_exchange_and_session_panel_claims_are_reciprocal(
    tmp_path: Path, split: str, session_first: bool
) -> None:
    s = Study(tmp_path)
    cohorts = s.host.cohorts
    original = panel().cases[0]
    if split == "development":
        reused = Case("new-case", {"content": "private-input"}, ancestors=(original.group,))
        cohorts = replace(cohorts, development=Cohort("development", (reused,)))
    elif split == "confirmation":
        renamed = Cohort("fresh", (replace(original, case_id="renamed"),))
        cohorts = replace(cohorts, confirmations=(renamed, *cohorts.confirmations[1:]))
    else:
        cohorts = replace(cohorts, audits=(Cohort("shared", (original,)),))
    host = replace(s.host, cohorts=cohorts, cases_id="other-revision")
    with Sessions(tmp_path / "sessions", host) as sessions:
        assert sessions.plan(Request())["ready"]
        assert not s.path.exists()  # A preview cannot reserve a single group.
        if session_first:
            report = sessions.start("a", Request())
            assert report["audit_supported"]
            assert sessions.start("a", Request()) == report
            with s.catalog._db() as db:
                panels = s.catalog._rows(db, "session_panels")
                assert len(panels) == 1
                assert "private-input" not in canonical_json(panels)
                assert original.group not in canonical_json(panels)
            _refused(s, panel())
        else:
            trial = s.trial()
            assert s.approve()
            with pytest.raises(ValueError, match="protected exchange trial"):
                sessions.start("a", Request())
            with pytest.raises(KeyError):
                sessions.store.load("a")
            assert s.trial() == trial and s.ledger.usage["evaluations"] == 512


@pytest.mark.parametrize("inherited", [False, True])
def test_session_claims_carry_private_originals_and_previous_exclusions(
    tmp_path: Path, inherited: bool
) -> None:
    s = Study(tmp_path)
    previous = Cohorts(Cohort("first", (Case("first", 0),)), (), (), (panel(),))
    cases = (
        tuple(Case(f"new-{i}", {"new": i}) for i in range(4))
        if inherited
        else panel("other", count=4).cases
    )
    cohorts = CaseSource("orders", "2", cases, permitted=True).curate(
        development=1,
        confirmations=(1,),
        verifications=(1,),
        audits=(1,),
        previous=(exposure_manifest(previous),) if inherited else (),
        transform=lambda p: {"normalized": p},
        transform_id="normalize-v1",
        ledger=Ledger(Budget()),
    )
    host = replace(s.host, cohorts=cohorts, cases_id="new")
    with Sessions(tmp_path / "sessions", host) as sessions:
        assert sessions.start("record", Request())["audit_supported"]
    _refused(s, panel("different"))


def test_exchange_requires_the_registered_population(tmp_path: Path) -> None:
    s = Study(tmp_path)
    assert s.host.goal
    goal = Goal((Criterion(s.host.goal.primary, scope="subgroup", subgroup="evening"),))
    s.host = replace(s.host, goal=goal)
    _refused(s, panel())


@pytest.mark.parametrize("method", ["current", "reuse"])
def test_exchange_cannot_skip_scope_consent(tmp_path: Path, method: str) -> None:
    s = Study(tmp_path)
    spec = s.host.discovery
    assert spec
    review = Action("search", review_risks=("extra work",), review_checks=("owner review",))
    s.host = replace(s.host, discovery=replace(spec, actions={**spec.actions, method: review}))
    _refused(s, panel())


def test_expired_registration_cannot_authorize_a_trial(tmp_path: Path) -> None:
    s = Study(tmp_path)
    s.host = replace(s.host, expires_at=NOW - 1)
    _refused(s, panel())


def test_expired_session_cannot_reserve_exchange_evidence(tmp_path: Path) -> None:
    s = Study(tmp_path)
    with (
        Sessions(tmp_path / "expired", replace(s.host, expires_at=NOW), clock=lambda: NOW) as run,
        pytest.raises(BudgetExceeded, match="expired"),
    ):
        run.start("expired", Request())
    assert not s.path.exists()


def test_other_owners_cannot_reserve_exchange_evidence(tmp_path: Path) -> None:
    s = Study(tmp_path)
    assert s.host.discovery
    cohorts = replace(s.host.cohorts, audits=(Cohort("audit", (panel().cases[0],)),))
    with Catalog(s.path, profile="unrelated") as other:
        discovery = replace(s.host.discovery, profile="unrelated", catalog=other)
        host = replace(s.host, discovery=discovery, cohorts=cohorts)
        with Sessions(tmp_path / "other", host) as run:
            assert run.start("other", Request())["audit_supported"]
    assert s.trial().groups == 256


@pytest.mark.parametrize("future", ["case", "outcome"])
def test_unavailable_observations_cannot_inform_a_trial(tmp_path: Path, future: str) -> None:
    cases = list(panel().cases)
    cases[-1] = replace(cases[-1], time=NOW + 1 if future == "case" else 0, outcome_time=NOW + 2)
    _refused(Study(tmp_path), Cohort("pending", cases))


@pytest.mark.parametrize("stop", ["cancellation", "deadline"])
def test_incomplete_authority_on_last_callback_keeps_bill_only(tmp_path: Path, stop: str) -> None:
    s = Study(tmp_path)
    calls = 0
    elapsed = 0
    s.ledger = Ledger(Budget(seconds=1, evaluations=512, max_cost_usd=20), clock=lambda: elapsed)

    def evaluate(config: Mapping[str, Any], case: Case) -> Observation:
        nonlocal calls, elapsed
        calls += 1
        if calls == 512:
            if stop == "cancellation":
                s.ledger.cancel()
            else:
                elapsed = 2
        return measure(config, case)

    with pytest.raises(BudgetExceeded):
        s.trial(measure=evaluate)
    assert calls == s.ledger.usage["evaluations"] == 512
    assert s.ledger.usage["cost_usd"] == 20
    record = s.journal.history()["paired"]
    assert record["result"] is None and record["approval"] is None
    with pytest.raises((ValueError, PermissionError)):
        s.approve()
    # The paid attempt already exposed these cases, even without an aggregate.
    cohorts = replace(s.host.cohorts, audits=(Cohort("audit", (panel().cases[0],)),))
    with (
        Sessions(tmp_path / "recovery", replace(s.host, cohorts=cohorts)) as run,
        pytest.raises(ValueError, match="protected exchange trial"),
    ):
        run.start("reuse", Request())


@pytest.mark.parametrize("local", [False, True])
def test_exact_break_even_never_earns_positive_net_authority(local: bool) -> None:
    item = package(evidence=evidence(extra_cost=-0.10))
    shared = release(package=item, root=item.root("north"))
    measured = evidence("local", extra_cost=-0.10, cost=0.30) if local else None
    # Isolate decimal operating savings from variability in measured quality.
    grant = profile(uses=3, value_per_unit=0, trial_cost=0.30)
    tie = assess(shared, grant, local=measured, now=NOW)
    assert tie.decision == "hold" and tie.reasons == ("net_value",)
    assert tie.conservative_net == 0
    profitable = assess(shared, replace(grant, uses=4), local=measured, now=NOW)
    assert profitable.decision == ("eligible" if local else "trial")
    assert profitable.conservative_net == pytest.approx(0.10)
