"""Practice cases only. The registered SQ1 panels stay outside these regressions."""

from dataclasses import replace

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
