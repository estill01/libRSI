"""Use practice databases for live tests. Recheck the SQ1 archive without rerunning SQLite."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from statistics import fmean, stdev

import pytest

from benchmarks.applications.sqlite_workload import (
    _OBJECTIVE,
    _tune,
    cases,
    compare,
    evaluate,
    reference,
    score,
    serve,
    workload,
)
from librsi.identity import digest

LAYOUTS = ["none", "tenant", "tenant_state", "queue", "pending"]


@pytest.mark.parametrize(("surge", "size", "reads"), [(False, 8, 48), (True, 128, 5)])
def test_sqlite_queues_match_python_ties_closure_reopening_and_tenant_isolation(surge, size, reads):
    case = cases("test-queries", 2, write_heavy=surge)[1]
    initial, batches = workload(case.value)
    assert len(initial) == 192
    assert all(len(batch.additions) == len(batch.edits) == size for batch in batches)
    answers, final = reference(case.value)
    assert len(answers) == reads
    assert len(final) == 192 + 2 * size
    assert [row[0] for row in answers[0]] == [1, 2, 3, 4, 5]
    assert answers[1] == ()
    boundary = len(batches[0].queries)
    assert answers[boundary : boundary + 3] == [((9, 3, 20, "Refund"),), (), ()]
    for index in LAYOUTS:
        result = serve(case.value, index=index)
        assert result.answers == answers
        assert result.tickets == final
        assert 0 < result.pages <= 32
        assert result.plan
        for name in ("setup", "load", "writes", "reads", "audit"):
            assert result.phases[name] > 0
        assert (result.phases["build"] > 0) == (index != "none")
        assert score(result, case)["work"] == sum(result.phases.values())
        assert score(result, case)["errors"] == 0


def test_progress_counts_repeat_and_include_the_cost_of_maintaining_an_index():
    case = cases("test-meter", 2)[1]
    base = serve(case.value)
    ordered = serve(case.value, index="queue")
    assert serve(case.value, index="queue") == ordered
    assert base.plan != ordered.plan
    assert ordered.phases["reads"] < base.phases["reads"]
    assert ordered.phases["writes"] > base.phases["writes"]
    assert ordered.phases["load"] == base.phases["load"]
    with pytest.raises(ValueError, match="unknown ticket index"):
        serve(case.value, index="other")


def test_corrupt_answers_stale_state_and_excess_pages_are_hard_failures():
    case = cases("test-guards", 1)[0]
    output = serve(case.value, index="pending")
    reversed_ties = [output.answers[0][::-1], *output.answers[1:]]
    leaked = [output.answers[0], output.answers[0], *output.answers[2:]]
    for broken in (
        replace(output, answers=reversed_ties),
        replace(output, answers=leaked),
        replace(output, answers=output.answers[:-1]),
        replace(output, tickets=output.tickets[:-1]),
    ):
        assert _OBJECTIVE.violations(score(broken, case)) == ("errors",)
    assert _OBJECTIVE.violations(score(replace(output, pages=33), case)) == ("pages",)


def test_grid_tuning_bills_every_database_and_cannot_consume_the_two_final_panels():
    practice = _tune(cases("test-source", 4), cases("test-shadow", 4))
    assert practice["search_order"] == LAYOUTS[1:]
    assert practice["fallback"] == "none"
    assert practice["usage"]["evaluations"] == 7
    invoices = practice["executions"]
    assert len(invoices) == practice["usage"]["compute_units"] == 28
    assert practice["work"] == sum(sum(r["phases"].values()) for r in invoices)
    assert all(r["errors"] == 0 and r["pages"] <= 32 for r in invoices)
    metric = practice["improvements"]["qualification"]["metrics"]["work"]
    assert metric["n"] == 4 and metric["threshold"] == 1
    chosen = practice["selected"]
    assert chosen == (practice["candidate"] if metric["lower"] >= 1 else None)
    seen = {row["group"] for row in invoices}
    assert len(seen) == 8
    for stage in ("test-fresh", "test-write-heavy"):
        roster = cases(stage, 2, write_heavy=stage.endswith("heavy"))
        panel = evaluate(roster, selected=chosen, setup=practice["work"])
        records = panel["executions"]
        groups = {row["group"] for row in records}
        assert len(groups) == 2 and groups.isdisjoint(seen)
        seen.update(groups)
        assert [row["index"] for row in records] == LAYOUTS + LAYOUTS[1:] + LAYOUTS[:1]
        assert panel["full_panel_work"] == sum(r["work"] for r in records)
        costs = {(r["group"], r["index"]): r["work"] for r in records}
        for baseline, effect in panel["comparisons"].items():
            deltas = {g: costs[g, baseline] - costs[g, chosen or "none"] for g in groups}
            assert effect["by_group"] == deltas
            assert effect["worst_savings"] == min(deltas.values())
            assert effect["losses"] == sum(d < 0 for d in deltas.values())
            assert effect["net_savings"] == sum(deltas.values()) - practice["work"]


def test_single_skewed_loss_vetoes_positive_total_and_abstention_keeps_the_invoice():
    roster = cases("test-veto", 2)
    panel = evaluate(roster, selected="pending", setup=1)
    rows = panel["executions"]
    groups = [case.group for case in roster if case.group is not None]
    assert len(groups) == 2
    assert panel["comparisons"]["none"]["decision"] == "benefit"
    fallback = compare(rows, groups, selected=None, setup=123)
    assert fallback["chosen"] == "none"
    assert fallback["comparisons"]["none"]["net_savings"] == -123
    assert fallback["comparisons"]["none"]["decision"] == "hold"
    with pytest.raises(ValueError, match="every layout"):
        compare(rows[:-1], groups, selected="pending", setup=1)
    with pytest.raises(ValueError, match="invalid matched"):
        compare([dict(rows[0], errors=1), *rows[1:]], groups, selected="pending", setup=1)
    over = compare([dict(rows[0], pages=33), *rows[1:]], groups, selected="pending", setup=1)
    assert over["infeasible"] == ["none"]
    assert over["comparisons"]["none"]["decision"] == "hold"
    control = next(r for r in rows if r["skewed"] and r["index"] == "none")
    candidate = next(r for r in rows if r["skewed"] and r["index"] == "pending")
    extra = control["work"] - candidate["work"] + 1
    candidate["phases"]["reads"] += extra
    candidate["work"] += extra
    effect = compare(rows, groups, selected="pending", setup=1)["comparisons"]["none"]
    assert effect["net_savings"] > 0 and effect["skewed"]["losses"] == 1
    assert effect["worst_group"] == groups[1] and effect["decision"] == "hold"


def test_archived_sq1_replays_every_python_answer_and_reconciles_qualification_and_net_decisions():
    archive = (
        Path(__file__).parents[1] / "docs/implementation/audit/evidence/sqlite-application.json"
    )
    report = json.loads(archive.read_text(encoding="utf-8"))
    assert report["protocol"] == "SQ1"
    assert (report["python"], report["sqlite"]) == ("3.12.14", "3.53.1")
    study = report["tuning"]
    panels = report["panels"]
    assert set(panels) == {"ordinary", "write_heavy"}
    rows = [
        *study["executions"],
        *panels["ordinary"]["executions"],
        *panels["write_heavy"]["executions"],
    ]
    assert len(rows) == 148

    # Reconstruct seeds from the protocol, without calling the study's roster,
    # query executor, optimizer, metrics or comparison implementation.
    answers = {}
    for row in rows:
        group = row["group"]
        _, stage, i = group.split("/")
        skewed = bool(int(i) % 2)
        assert row["skewed"] is skewed
        if group not in answers:
            seed = int(hashlib.sha256(group.encode("utf-8")).hexdigest(), 16)
            value = {"seed": seed, "skewed": skewed, "write_heavy": stage == "write_heavy"}
            answers[group] = digest(reference(value))
        assert answers[group] == row["answer_root"]
        assert row["errors"] == 0 and 0 < row["pages"] <= 32
        assert row["plan"]
        assert set(row["phases"]) == {"setup", "load", "build", "writes", "reads", "audit"}
        assert (row["phases"]["build"] == 0) == (row["index"] == "none")
        assert all(type(v) is int and v >= 0 for v in row["phases"].values())
        assert sum(row["phases"].values()) == row["work"]
    assert len(answers) == 32
    assert sum(r["work"] for r in rows) == report["all_study_work"] == 4_355_181

    source = [f"SQ1/development/{i}" for i in range(4)]
    qualification = [f"SQ1/qualification/{i}" for i in range(4)]
    costs = {(r["group"], r["index"]): r["work"] for r in study["executions"]}
    assert len(costs) == len(study["executions"]) == study["usage"]["compute_units"] == 28
    assert study["usage"]["evaluations"] == 7 and study["search_order"] == LAYOUTS[1:]
    assert study["fallback"] == "none"
    winner = min(LAYOUTS[1:], key=lambda name: sum(costs[g, name] for g in source))
    assert winner == study["candidate"] == study["selected"] == "pending"
    assert set(costs) == {(g, k) for g in source for k in LAYOUTS} | {
        (g, k) for g in qualification for k in ("none", winner)
    }
    setup = sum(costs.values())
    assert setup == study["work"] == 889_264
    saved = [costs[g, "none"] - costs[g, winner] for g in qualification]
    metric = study["improvements"]["qualification"]["metrics"]["work"]
    # Two-sided 95% Student interval with three degrees of freedom.
    lower = fmean(saved) - 3.1824463053 * stdev(saved) / 2
    assert saved == metric["deltas"] and fmean(saved) == metric["mean"]
    assert metric["lower"] == pytest.approx(lower) and lower > metric["threshold"] == 1
    assert study["disposition"] == "qualified"

    for stage, best, expected_net in (
        ("ordinary", "pending", {"none": -320_962, "queue": -878_490}),
        ("write_heavy", "tenant", {"none": -900_507, "queue": -869_851}),
    ):
        cohort = panels[stage]
        assert cohort["chosen"] == winner and cohort["tuning_work"] == setup
        assert not cohort["infeasible"]
        groups = [f"SQ1/{stage}/{i}" for i in range(12)]
        records = cohort["executions"]
        assert [(r["group"], r["index"]) for r in records] == [
            (g, LAYOUTS[(i + j) % 5]) for i, g in enumerate(groups) for j in range(5)
        ]
        prices = {(r["group"], r["index"]): r["work"] for r in records}
        totals = {k: sum(prices[g, k] for g in groups) for k in LAYOUTS}
        assert totals == cohort["work_by_layout"]
        assert sum(totals.values()) == cohort["full_panel_work"]
        assert min(totals, key=lambda k: totals[k]) == cohort["best_fixed_in_hindsight"] == best
        for control, net in expected_net.items():
            effect = cohort["comparisons"][control]
            deltas = {g: prices[g, control] - prices[g, winner] for g in groups}
            assert effect["by_group"] == deltas
            for summary, subset in ((effect, groups), (effect["skewed"], groups[1::2])):
                worst = min(subset, key=lambda g: deltas[g])
                assert summary["worst_group"] == worst
                assert summary["worst_savings"] == deltas[worst]
                assert summary["gross_savings"] == sum(deltas[g] for g in subset)
                assert summary["wins"] == sum(deltas[g] > 0 for g in subset)
                assert summary["losses"] == sum(deltas[g] < 0 for g in subset)
                assert summary["ties"] == sum(deltas[g] == 0 for g in subset)
            assert sum(deltas.values()) - setup == effect["net_savings"] == net < 0
            assert effect["decision"] == "hold"
