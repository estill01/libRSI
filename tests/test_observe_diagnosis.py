"""Matched development probes remain distinct from qualification and from ceilings."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.discovery import Action, DiscoverySpec
from librsi.discovery.diagnosis import Probe
from librsi.discovery.learning import ResearchMemory
from librsi.discovery.lineage import projection_root
from librsi.observatory._matching import Catalog
from librsi.observatory.native import Native
from librsi.sessions import Criterion, Goal, Host, Policy, Request, Route, Sessions
from tests import test_dsc_controller as dsc
from tests.test_dsc_learning import qualify, train
from tests.test_session_routes import _host


def _read(path: Path):
    reader = Native(path)
    [item] = reader.view()["journals"]
    record = reader.read(item["id"])
    before = reader.read(item["id"], through=record["steps"] - 1)
    assert all("decision" not in event["evidence"] for event in before["events"])
    public = json.dumps(record)
    for private in (
        str(path),
        "private-stage",
        "private-probe",
        "line-",
        "ITEM-",
        "SUP",
        "supplier-index",
        "preview",
        "formatting",
        "saved-user",
    ):
        assert private not in public
    return record["events"][-1]["evidence"]["decision"]


def _run(path: Path, host: Host):
    with Sessions(path, host, clock=lambda: 2) as session:
        report = session.start("saved-user", Request())
        invoice = session.replay("saved-user")["invoice"]
    decision = _read(path)
    assert decision["invoice"]["spent"] == invoice["spent"]
    return report, decision


def test_measured_responses_control_the_next_option_without_inventing_failure_labels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dsc.test_dsc_048_integrate(tmp_path)

    def forbidden(*args, **kwargs):
        pytest.fail("A read must not run an application or forecast a new ceiling")

    from librsi.discovery import insights

    monkeypatch.setattr(Sessions, "__init__", forbidden)
    monkeypatch.setattr(insights, "describe", forbidden)
    for index, (expected, next_kind) in enumerate(
        ((1, "acquisition"), (2, "invention"), (None, "probe"))
    ):
        decision = _read(tmp_path / str(index))
        check = decision["diagnosis"]
        assert check["status"] == "matched" and check["cases"] == check["groups"] == 1
        assert check["recommended_round"] == expected
        assert check["failures"] is check["distinct_fixes"] is check["unknown_loss"] is None
        assert decision["selected"]["kind"] == next_kind
        assert "ceilings" not in decision
        for effect in check["probes"]:
            assert effect["fixed"] is effect["broken"] is None
            assert effect["gain"] == (
                0 if not expected else 0.14 if effect["round"] == expected else 0.09
            )
            assert effect["cost_dollars"] == 8 and effect["diagnostic"]
        assert decision["reason"] == ("target_reached" if expected else "search_exhausted")


def test_development_repairs_do_not_claim_a_single_solution_or_override_the_audit(
    tmp_path: Path,
) -> None:
    report, decision = _run(tmp_path, Catalog("shift", lambda: None).registration())
    summary = decision["diagnosis"]
    assert summary["cases"] == summary["groups"] == 12
    assert summary["distinct_fixes"] == summary["failures"] == 8
    assert summary["unknown_loss"] == 0 and summary["uncertainty"] == "census"
    assert summary["recommended_round"] == 1 and decision["recommendation_round"] == 3
    assert report["discovery"]["diagnosis"]["recommended"] == "preview"
    assert [(p["fixed"], p["broken"]) for p in summary["probes"]] == [(6, 0), (2, 0)]
    assert all(p["gain"] == p["lower"] == p["upper"] for p in summary["probes"])
    assert decision["target_met"] and not decision["audit_supported"]


def _probes(*, kind: str = "information", parallel: bool = False, census: bool = True) -> Host:
    host = Catalog("aliases", lambda: None).registration()
    spec = host.discovery
    assert spec
    probes = {**spec.probes, "preview": Probe("preview", ("private-stage",), kind)}
    return replace(
        host,
        discovery=replace(spec, probes=probes, propose=None, parallelism=2 if parallel else 1),
        max_rounds=2,
        census=census,
    )


def test_negative_control_prevents_recommendation_and_is_excluded_from_coverage(
    tmp_path: Path,
) -> None:
    report, decision = _run(tmp_path, _probes(kind="negative"))
    assert report["discovery"]["diagnosis"]["confounded"]
    summary = decision["diagnosis"]
    assert summary["status"] == "confounded" and summary["recommended_round"] is None
    control, other = summary["probes"]
    assert control["kind"] == "negative" and control["gain"] == 0.5
    assert control["diagnostic"] and not control["feasible"]
    assert other["fixed"] == summary["distinct_fixes"] == 2
    assert summary["unknown_loss"] == 6


def test_paired_parallel_comparison_checks_quotes_and_preserves_interval(tmp_path: Path) -> None:
    host = _probes(parallel=True, census=False)
    report, decision = _run(tmp_path, host)
    summary = decision["diagnosis"]
    assert summary["uncertainty"] == "paired"
    assert decision["invoice"]["spent"] == dict(evaluations=48)
    first, second = summary["probes"]
    intervals = report["discovery"]["diagnosis"]["probes"]["preview"]["intervals"]
    assert [first["lower"], first["upper"]] == intervals["correct"]
    assert first["lower"] > 0 and second["lower"] < 0 < second["upper"]
    assert all(p["cost_dollars"] == 0 for p in summary["probes"])
    with Sessions(tmp_path, host, clock=lambda: 2) as session:
        token = session.store.load("saved-user")
        token["state"]["rounds"][0]["quote"]["evaluations"] = 1
        session.store.cas("saved-user", token["revision"], token["state"])
    with pytest.raises(ValueError):
        _read(tmp_path)


def test_nonadditive_quantiles_get_no_synthetic_contrasts(tmp_path: Path) -> None:
    host = _probes()
    metric = replace(host.metrics["correct"], aggregation="p95", direction="minimize")
    goal = Goal((Criterion(metric, kind="absolute", target=0.3),))
    _, decision = _run(tmp_path, replace(host, metrics={"correct": metric}, goal=goal))
    assert decision["diagnosis"] == {"status": "requires_distributional_contrast"}


def test_protected_overlap_withholds_the_whole_matched_panel(tmp_path: Path) -> None:
    host = _probes()
    assert host.discovery
    with ResearchMemory(profile=host.discovery.profile) as memory:
        assert qualify(memory, train(memory), "line")["qualified"]
        bound = replace(host, discovery=replace(host.discovery, memory=memory))
        _, decision = _run(tmp_path, bound)
    assert all(row["learning_withheld"] for row in decision["history"])
    assert "diagnosis" not in decision and decision["development"] is None
    assert decision["invoice"]["spent"] == dict(evaluations=48)


def test_bounded_diagnosis_keeps_the_earlier_recommended_probe(tmp_path: Path) -> None:
    keys = [f"private-probe-{i}" for i in range(8)]
    routes = tuple(Route(k, expected_gain=0.2 - i * 0.02) for i, k in enumerate(keys))
    host = _host((0.8, 0.99, 0.86, 0.85, 0.84, 0.83, 0.82, 0.81, 0.8), routes)
    spec = DiscoverySpec(
        "private-stage",
        "owner",
        probes={k: Probe(k, ("private-stage",)) for k in keys},
        actions={k: Action("probe", diagnostic=True) for k in keys},
    )
    _, decision = _run(
        tmp_path,
        replace(host, discovery=spec, max_rounds=len(keys), policy=Policy(on_target="stop")),
    )
    check = decision["diagnosis"]
    assert check["probe_count"] == 8 and check["recommended_round"] == 1
    assert [p["round"] for p in check["probes"]] == [1, 4, 5, 6, 7, 8]
    assert decision["invoice"]["spent"] == dict(dollars=64)


@pytest.mark.parametrize("change", ["gain", "broken", "interval", "cost", "panel", "link"])
def test_resealed_summary_must_still_match_its_metered_development_receipts(
    tmp_path: Path, change: str
) -> None:
    with Sessions(tmp_path, _probes(), clock=lambda: 2) as session:
        session.start("s", Request())
        token = session.store.load("s")
        state = token["state"]
        stored = state["diagnosis"]["probes"]["preview"]
        if change == "panel":
            state["panel_root"] = "private-fake-panel"
        elif change == "link":
            state["probes"]["preview"] = "search:1"
        elif change == "interval":
            stored["intervals"]["correct"] = [0.9, 0.9]
        else:
            stored[change] = 1
        state["projection_root"] = projection_root(state)
        session.store.cas("s", token["revision"], state)
    with pytest.raises(ValueError) as exc:
        _read(tmp_path)
    assert "private" not in str(exc.value)
