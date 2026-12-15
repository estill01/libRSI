"""Read real selector and component records without re-running the improver."""

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from shutil import copytree

import pytest

from examples.strategy_reuse import investigation, populate
from examples.verified_selector import run
from librsi.autonomous import RSI, Budget, UnresolvedEvaluation
from librsi.contextual import ReuseEconomics
from librsi.identity import canonical_json, digest
from librsi.observatory.native import Native, _public_id
from librsi.recursion import FixedProbes

from .test_autonomous import parameters
from .test_observe_native import _PRIVATE, _files, _read
from .test_selector_preflight import _request


def _view(path, key):
    native = Native(path)
    handle = _public_id(path / "investigations.sqlite", key)
    assert any(journal["id"] == handle for journal in native.view()["journals"])
    before = _files(path)
    full = _read(native, handle)
    assert _files(path) == before
    decision = full["events"][-1]["evidence"]["decision"]
    assert decision["workflow"] == "investigation"
    # No earlier event may inflate the invoice with an inclusive child bill.
    assert all(not event["usage"] for event in full["events"][:-1])
    return full, decision


def _nested(path):
    options = parameters()
    options.update(
        search="adaptive",
        recursive=True,
        run_id=_PRIVATE,
        development_cases=[1, 2, 3, 4, 5],
        budget=Budget(evaluations=430),
    )
    return RSI.open(path).improve(**options)


def test_nested_decline_uses_outer_charge_and_leaves_missing_controls_unknown(tmp_path):
    result = _nested(tmp_path)
    full, decision = _view(tmp_path, _PRIVATE)
    trace = decision["recursion"]
    assert trace["depth"] == 2 and trace["stop_reason"] == "no-development-gain"
    assert trace["controls"] is None and trace["gain"] is None
    assert trace["qualified"] is False and trace["selected_changed"] is False
    assert decision["qualification"] is True and decision["adopted"] is False
    inner, outer = trace["levels"]
    assert inner["depth"] == 2 and outer["depth"] == 1
    assert outer["child_selected"] is False and outer["nested_stop"] == inner["reason"]
    assert outer["held_out"] is outer["lower"] is outer["upper"] is None
    assert inner["evaluations"] == 26
    assert trace["usage"]["evaluations"] == outer["evaluations"] == 55
    assert not trace["additive"] and full["usage"] == result.resource_usage
    assert full["usage"]["evaluations"] == 61
    # Swapping a plausible but unrelated level bill and recomputing the
    # journal digest still fails the nested ledger comparison.
    with closing(sqlite3.connect(tmp_path / "investigations.sqlite")) as db, db:
        state = json.loads(db.execute("SELECT body FROM runs").fetchone()[0])
        for area in (state, state["result"]):
            area["recursion"]["levels"][0]["cost"]["evaluations"] += 1
        db.execute("UPDATE runs SET body=?,root=?", (canonical_json(state), digest(state)))
    with pytest.raises(ValueError):
        Native(tmp_path).read(full["id"])


@pytest.fixture(scope="module")
def source(tmp_path_factory) -> Path:
    # Every case starts with the same eight prior studies. No held-out
    # comparisons from another test influence the selection.
    directory = tmp_path_factory.mktemp("history")
    assert populate(RSI.open(directory)) == 48
    return directory


@pytest.fixture
def profile(tmp_path, source):
    return RSI.open(copytree(source, tmp_path / "profile"))


def test_observed_direct_veto_overrides_forecast_and_protects_heldout_prefix(profile):
    result = profile.improve(**_request(_PRIVATE, method="grid"))
    full, decision = _view(profile.directory, _PRIVATE)
    trace = decision["recursion"]
    assert trace["preflight"]["ready"] and trace["forecast"]["expected_net"] > 0
    assert trace["source"] == "contextual-history" and trace["history_records"] == 8
    assert trace["depth"] == 1 and trace["stop_reason"] == "direct-control"
    assert trace["usage"]["evaluations"] == result.recursion["cost"] == 24
    assert trace["forecast"]["source"] == result.recursion["forecast"]["source"]
    assert trace["study_root"] == result.recursion["study_root"]
    assert trace["development_gain"] == 1
    assert trace["qualified"] is False and trace["selected_root"] == trace["initial_root"]
    direct, unchanged = trace["controls"]
    assert direct["name"] == "grid" and direct["development_gain"] == 0
    assert unchanged["name"] == "unchanged" and unchanged["development_gain"] == 1
    assert direct["qualification_lower"] is direct["confirmation_lower"] is None
    assert trace["repayment"] is None
    assert [
        event["evidence"]["development_gain"]
        for event in full["events"]
        if event["evidence"].get("stage") == "selector-control"
    ] == [0, 1]
    assert full["usage"]["evaluations"] == 24 + len(result.experiments) + 3
    projected = json.dumps(full)
    assert "dispatch-training" not in projected and "grid-0" not in projected
    native = Native(profile.directory)
    preflight = next(
        e for e in full["events"] if e["evidence"].get("stage") == "selector-preflight"
    )
    before = native.read(full["id"], through=preflight["seq"])
    assert "direct-control" not in json.dumps(before)
    assert not before["active"] and not before["usage"]
    assert all("decision" not in event["evidence"] for event in before["events"])


def test_qualified_policy_and_repayment_are_local_to_the_search(profile):
    params = _request("passed", method="random", terms=ReuseEconomics(200, 2, 1, 5.25))
    result = profile.improve(**params)
    full, decision = _view(profile.directory, "passed")
    trace = decision["recursion"]
    assert trace["qualified"] and trace["selected_changed"]
    assert trace["initial_root"] != trace["selected_root"] and not decision["adopted"]
    assert trace["initial_policy_root"] != trace["selected_policy_root"]
    assert trace["controls"][0]["confirmation_lower"] > 0
    assert trace["gain"] == trace["confirmation"]["mean"]
    assert trace["repayment"]["net"] == 22
    assert trace["usage"]["evaluations"] == 72
    assert full["usage"]["evaluations"] == 72 + len(result.experiments) + 3
    assert [
        e["evidence"]["stage"]
        for e in full["events"]
        if e["kind"] == "experiment" and e["state"] == "selector"
    ] == ["selector-development", "selector-qualification", "selector-confirmation"]
    # Even rewriting every enclosing digest cannot move a development
    # panel to the final comparison.
    with closing(sqlite3.connect(profile.directory / "investigations.sqlite")) as db, db:
        body = db.execute("SELECT body FROM runs WHERE id='passed'").fetchone()[0]
        state = json.loads(body)
        for area in (state, state["result"]):
            raw = area["recursion"]
            wrappers = {
                "levels",
                "method_source",
                "preflight",
                "scope",
                "sources",
                "study_root",
                "target_search",
            }
            study = {k: v for k, v in raw.items() if k not in wrappers}
            assert digest(study) == raw["study_root"]
            raw["confirmation"]["seal"] = raw["development"]["seal"]
            raw["study_root"] = digest(study)
        db.execute(
            "UPDATE runs SET body=?,root=? WHERE id='passed'",
            (canonical_json(state), digest(state)),
        )
    with pytest.raises(ValueError):
        Native(profile.directory).read(full["id"])


def test_private_fixed_probe_keeps_the_declared_commitment(profile):
    options = investigation("private-control")
    control = FixedProbes(
        name=_PRIVATE, source=_PRIVATE, space=options["target"].domain, configurations=[{"wait": 0}]
    )
    options["contextual"] = replace(options["contextual"], direct_controls=(control,))
    profile.improve(**options)
    _, decision = _view(profile.directory, options["run_id"])
    direct = decision["recursion"]["controls"][0]
    assert direct["name"] == "fixed-probe" and direct["root"] == control.root
    assert direct["development_gain"] == 0


def test_unresolved_selector_callback_carries_no_decision_or_approval(profile):
    params = investigation("pending")
    original = params["evaluator"]

    def interrupt(config, case):
        if config["wait"] != 63:
            raise KeyboardInterrupt
        return original(config, case)

    params["evaluator"] = interrupt
    with pytest.raises(KeyboardInterrupt):
        profile.improve(**params)
    full, decision = _view(profile.directory, "pending")
    trace = decision["recursion"]
    assert full["state"] == "incomplete" and full["events"][-1]["evidence"]["pending_invoice"]
    assert trace["usage"]["evaluations"] == 1
    assert trace["qualified"] is trace["selected_root"] is trace["depth"] is None
    assert decision["adopted"] is None and not full["verified"]
    with pytest.raises(UnresolvedEvaluation) as failure:
        profile.improve(**params)
    profile.reconcile_selector(
        params["target"],
        "pending",
        operation_id=failure.value.operation_id,
        additional_usage={"cost_usd": 0.25},
    )
    params["evaluator"] = original
    result = profile.improve(**params)
    final, completed = _view(profile.directory, "pending")
    trace = completed["recursion"]
    assert trace["stop_reason"] == "interrupted-comparison" and trace["depth"] is None
    assert trace["qualified"] is None and not trace["selected_changed"]
    assert trace["usage"]["cost_usd"] == final["usage"]["cost_usd"] == 0.25
    assert trace["usage"]["evaluations"] == 1
    assert final["usage"] == result.resource_usage
    assert failure.value.operation_id not in json.dumps(final)


def test_failed_callback_with_no_comparable_measurement_still_costs_one(profile):
    params = _request("failed", method="grid")
    original = params["evaluator"]
    attempts: list[object] = []

    def fail_once(config, case):
        if config["wait"] != 63 and not attempts:
            attempts.append(config)
            raise ValueError(_PRIVATE)
        return original(config, case)

    params["evaluator"] = fail_once
    result = profile.improve(**params)
    full, decision = _view(profile.directory, "failed")
    trace = decision["recursion"]
    assert trace["stop_reason"] == "evaluation-failed" and not trace["qualified"]
    assert trace["usage"]["evaluations"] == 1
    assert trace["development_gain"] is None and trace["controls"][0]["development_gain"] is None
    assert full["usage"]["evaluations"] == len(result.experiments) + 4


def test_unpaid_preflight_hold_preserves_target_progress(tmp_path):
    result = RSI.open(tmp_path).improve(**_request("hold", method="grid", floor=1))
    _, decision = _view(tmp_path, "hold")
    trace = decision["recursion"]
    assert trace["stop_reason"] == "preflight-hold"
    assert trace["preflight"]["blockers"] == ["quote-not-repaid/grid"]
    assert not trace["preflight"]["ready"] and trace["preflight"]["first_possible"] is None
    assert trace["usage"]["evaluations"] == 0 and trace["qualified"] is None
    assert trace["controls"][0]["development_gain"] is None
    assert decision["experiments"] == len(result.experiments) > 0


@pytest.mark.slow
def test_governed_selector_change_matches_later_search_without_replaying(tmp_path):
    report = run(tmp_path)
    full, decision = _view(tmp_path, "two-probe-policy")
    assert decision["component"] == "search-selector" and decision["adopted"]
    assert decision["qualification"] and decision["native_root"] == report["native_receipt"]
    assert decision["after_root"] == digest(report["active"]) != decision["baseline_root"]
    assert full["usage"]["compute_units"] == 180 and full["usage"]["evaluations"] == 12
    assert not decision["recursion"]["requested"]  # The target itself was a component.
    _, later = _view(tmp_path, "serve-new-peaks")
    assert later["component"] is None and not later["adopted"]
    assert later["recursion"]["initial_root"] == decision["after_root"]
    assert later["strategies"] == report["probe_strategies"] == ["scipy", "local"]
