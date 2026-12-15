"""Adversarial protocol checks only. All field inputs here are synthetic."""

import sqlite3
from dataclasses import replace

import pytest

from librsi.exchange.field import Ledger
from librsi.identity import digest
from tests.exchange_fixtures import NOW
from tests.test_exchange_field import DESIGN, _approve, _observe, _roster, _unexpected
from tests.test_exchange_field import ledger as ledger
from tests.test_exchange_field import source as source


def test_compilation_or_training_cannot_supply_new_clearance(ledger, source):
    study = ledger.register(DESIGN, _roster(), **source)
    approval = _approve(study)
    for fake in (
        replace(approval, compatibility=study.graph),
        replace(approval, compatibility=study.original_report),
        replace(approval, authorization=study.plan.validation[0]),
        replace(approval, authorization=study.screens[0].receipt),
        replace(approval, compatibility=source["training"][0].lineage[0]),
        replace(approval, compatibility=digest(source["training"][0].to_dict())),
    ):
        with pytest.raises(PermissionError, match="separate"):
            ledger.run(study.root, authorize=lambda _, r=fake: r, observe=_unexpected)


def test_ancestral_source_identity_cannot_be_a_fresh_measurement(ledger, source):
    study = ledger.register(DESIGN, _roster(), **source)

    def measure(locked):
        rows = _observe(locked)
        rows[0] = replace(rows[0], receipt=source["training"][0].lineage[0])
        return rows

    with pytest.raises(ValueError, match="measurement receipt"):
        ledger.run(study.root, authorize=_approve, observe=measure)
    with pytest.raises(PermissionError, match="opened"):
        ledger.run(study.root, authorize=_unexpected, observe=_unexpected)


def test_preregistration_is_rechecked_after_authorization(ledger, source, tmp_path):
    study = ledger.register(DESIGN, _roster(), **source)

    def check(locked):
        with sqlite3.connect(tmp_path / "private.sqlite") as db:
            db.execute("DELETE FROM reserved WHERE identity=?", (locked.screens[0].family.panel,))
        return _approve(locked)

    with pytest.raises(ValueError, match="reservations"):
        ledger.run(study.root, authorize=check, observe=_unexpected)


def test_missing_comparator_cannot_hide_known_out_of_bound_loss(ledger, source):
    study = ledger.register(DESIGN, _roster(), **source)

    def measure(locked):
        rows = _observe(locked)
        i = next(i for i, s in enumerate(locked.screens) if s.selected)
        row = rows[i].outcome
        prior, remote = row.alternatives
        # The known zero-value incumbent alone establishes a loss of at least
        # 101, outside the prespecified 100-unit bound. A stronger local
        # choice would only make the loss larger.
        rows[i] = replace(
            rows[i],
            outcome=replace(row, benefit=-99, alternatives=(replace(prior, net=None), remote)),
        )
        return rows

    report = ledger.run(study.root, authorize=_approve, observe=measure)
    assert report.decision == "hold" and not report.scope
    assert report.reasons == ("outside_bound",) and report.charge == 800
    assert all(group.selected_losses == 1 and group.vs_local is None for group in report.groups)
    assert all(group.net_losses == 101 and group.censored == 1 for group in report.groups)


def test_revocation_during_collection_keeps_costs_and_adverse_evidence(ledger, source, tmp_path):
    study = ledger.register(DESIGN, _roster(), **source)
    calls = []

    def authorize(locked):
        assert ledger.read(locked.root) == locked
        calls.append("check")
        if len(calls) > 1:
            raise PermissionError("withdrawn")
        return _approve(locked)

    def measure(locked):
        calls.append("measure")
        rows = _observe(locked)
        rows[0] = replace(rows[0], outcome=replace(rows[0].outcome, breaches=1))
        return rows

    report = ledger.run(study.root, authorize=authorize, observe=measure)
    assert calls == ["check", "measure", "check"]
    assert report.decision == "hold" and report.reasons == ("authorization_lost",)
    assert report.charge == 800 and len(report.cases) == len(study.screens)
    assert all(g.decision == "retire" and g.breaches == 1 for g in report.groups)
    reopened = Ledger(tmp_path / "private.sqlite", clock=lambda: NOW + 20)
    assert reopened.replay(study.root, expected_report=report.root) == report


def test_changed_postcheck_blocks_passing_scope_and_is_bound_on_replay(ledger, source, tmp_path):
    study = ledger.register(DESIGN, _roster(), **source)
    first = _approve(study)
    answers = iter((first, replace(first, authorization=digest("different"))))
    report = ledger.run(study.root, authorize=lambda _: next(answers), observe=_observe)
    assert all(g.decision == "clears_thresholds" for g in report.groups)
    assert report.decision == "hold" and not report.scope
    assert report.reasons == ("authorization_lost",) and report.charge == 800
    with sqlite3.connect(tmp_path / "private.sqlite") as db:
        db.execute(
            """UPDATE studies SET evidence=replace(
                evidence,'"authorization_current":false','"authorization_current":true'
            )"""
        )
    with pytest.raises(ValueError, match="changed field evidence"):
        ledger.replay(study.root, expected_report=report.root)


def test_review_reuse_requires_matching_author_and_a_fresh_grant(ledger, source):
    roster = _roster(400)
    first = ledger.register(DESIGN, roster[:200], **source)
    prior = ledger.run(first.root, authorize=_approve, observe=_observe)
    second = ledger.register(DESIGN, roster[200:], **source)
    valid = replace(_approve(second), compatibility=prior.clearance.compatibility)
    for fake in (
        replace(valid, reviewer="someone-else"),
        replace(valid, authorization=prior.clearance.authorization),
        replace(valid, authorization=prior.cases[0].observation.receipt),
        replace(valid, compatibility=prior.root),
    ):
        with pytest.raises(PermissionError, match="separate"):
            ledger.run(second.root, authorize=lambda _, r=fake: r, observe=_unexpected)
    report = ledger.run(second.root, authorize=lambda _: valid, observe=_observe)
    assert report.clearance == valid and report.scope == ("pilot",)
