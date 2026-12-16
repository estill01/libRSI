"""Use the real evaluator and reproduce the public assessment from private case rows."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

import pytest

from examples import observatory_payloads as payloads
from librsi.identity import digest
from librsi.observatory import Context, Observatory, record_comparison, verify_comparison
from librsi.observatory.reports import report
from librsi.sessions import Criterion, Goal, Metric
from librsi.sessions.metrics import assess


def test_terminal_hold_survives_restart_without_disclosing_case_rows(tmp_path):
    with Observatory(tmp_path) as host:
        handle = host.submit(payloads.JOB, submission="one")
        run = host.wait(handle, timeout=15)
    payloads.check(run)
    panels = [e for e in run["events"] if e["kind"] == "experiment"]
    early, late = [p["evidence"] for p in panels]
    assert early["status"] == "qualified" and late["status"] == "infeasible"
    assert early["assessment"] != late["assessment"] and early["contract"] == late["contract"]
    primary, protected = late["criteria"]
    assert primary["gain"] == 840 and primary["increment"] == 496 and primary["target_met"]
    assert protected["failed_cases"] == 4 and protected["hard_failed"]
    assert protected["numerator"] == 8 and protected["denominator"] == 12
    assert run["outcome"]["active"] == "Compact JSON"
    assert all(key not in json.dumps(run) for key in ("batch-1-", "station_id", "temperature"))
    text = report(run)
    for phrase in (
        "gain 840",
        "increment 496",
        "failed cases 4",
        "active Compact JSON",
        late["assessment"],
    ):
        assert phrase in text
    with Observatory(tmp_path, readonly=True) as host:
        assert host.read(handle) == run
        partial = host.read(handle, through=panels[0]["seq"])
        assert partial["usage"] == {"round_trips": 36} and partial["outcome"] is None
        assert late["assessment"] not in report(partial)
        assert early["assessment"] in report(partial)
    altered = deepcopy(run)
    altered["events"][panels[1]["seq"] - 1]["evidence"]["criteria"][1]["failed_cases"] = 0
    with pytest.raises(ValueError, match="differs"):
        payloads.check(altered)


def _case():
    def metric(name, **options):
        return Metric(
            "private." + name,
            "ms",
            "minimize",
            "private.formula",
            "private.population",
            "private.evaluator",
            "private.reference",
            **options,
        )

    goal = Goal(
        (
            Criterion(metric("latency", aggregation="p95"), kind="relative", target=0.1),
            Criterion(
                metric("floor", missing="zero"),
                role="constraint",
                scope="subgroup",
                subgroup="private.late",
            ),
        )
    )
    rows: list[dict[str, Any]] = [
        {
            "private.latency": 10 + i,
            "private.floor": None,
            "_group": "private.late" if i % 2 else "other",
            "_id": f"private.subject{i}",
            "_cluster": i // 2,
        }
        for i in range(6)
    ]
    candidate = [{**row, "private.latency": row["private.latency"] - 1} for row in rows]
    settings = dict(
        stage="monitoring",
        panel="June",
        reference="Current",
        challenger="Trial",
        public_metrics={"private.latency": "Delay", "private.floor": "Evening delay"},
        alpha=0.01,
    )
    return goal, rows, candidate, settings


def test_unbounded_clustered_estimate_and_private_subgroup(tmp_path):
    seen: list[dict[str, Any]] = []
    goal, base, candidate, terms = _case()
    local = record_comparison(
        Context("test", tmp_path, seen.append, lambda: None), goal, base, candidate, **terms
    )
    assert local == assess(goal, base, candidate, alpha=0.01)
    assert len(seen) == 1 and "private." not in json.dumps(seen)
    projected = seen[0]["evidence"]
    assert projected["assessment"] == digest(local) and projected["status"] == "inconclusive"
    public, guard = projected["criteria"]
    assert public["n"] == 3 and public["count"] == 6 and public["gain"] == 1
    assert public["lower"] is None and public["upper"] is None and public["unstable_baseline"]
    assert guard["count"] == 3 and guard["missing"] == "zero"
    verify_comparison(json.loads(json.dumps(projected)), goal, base, candidate, **terms)
    for replacement in (dict(alpha=0.002), dict(panel="July"), dict(census=True)):
        with pytest.raises(ValueError, match="differs"):
            verify_comparison(projected, goal, base, candidate, **{**terms, **replacement})
    candidate[-1]["private.latency"] += 4
    with pytest.raises(ValueError, match="differs"):
        verify_comparison(projected, goal, base, candidate, **terms)


@pytest.mark.parametrize(
    "problem",
    [
        "contract",
        "unit",
        "cluster",
        "group",
        "missing",
        "order",
        "duplicate",
        "anonymous",
        "guard",
        "incumbent",
        "alias",
    ],
)
def test_unmatched_or_unapproved_panel_never_publishes(tmp_path, problem):
    goal, base, candidate, terms = _case()
    seen: list[dict[str, Any]] = []
    match problem:
        case "contract":
            candidate[0]["_contract"] = "other"
        case "unit":
            candidate[0]["_units"] = {"private.latency": "s"}
        case "cluster":
            candidate[0]["_cluster"] = 2
        case "group":
            candidate[0]["_group"] = "private.late"
        case "missing":
            candidate.pop()
        case "order":
            candidate.reverse()
        case "duplicate":
            candidate[0]["_id"] = candidate[1]["_id"]
        case "anonymous":
            for row in base + candidate:
                del row["_id"]
        case "guard":
            del terms["public_metrics"]["private.floor"]
        case "incumbent":
            terms["incumbent"] = base
        case "alias":
            terms["public_metrics"]["private.floor"] = "Delay"
    with pytest.raises(ValueError):
        record_comparison(
            Context("test", tmp_path, seen.append, lambda: None), goal, base, candidate, **terms
        )
    assert not seen
