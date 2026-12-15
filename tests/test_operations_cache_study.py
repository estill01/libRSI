"""Small invented histories for the cache recursion protocol."""

import pytest

from docs.implementation.operations.recursion import cache_screen as study


def test_cache_policy_hits_and_shallow_probes_have_exact_witnesses():
    cycle = [*range(13), 0]
    assert study.hits("lru", cycle) == 0
    assert study.hits("clock", cycle) == 0
    assert study.hits("mru", cycle) == 1
    assert study.hits("bottom", cycle) == 1
    assert study.hits("alternate", cycle) == 1
    assert study.hits("fifo", [*range(12), 0, 12, 0]) == 1
    assert study.hits("lfu", [*range(12), 0, 12, 0]) == 2
    assert study.hits("seen2", [1] * 5) == 3
    assert study.hits("seen3", [1] * 5) == 2
    _, invoice = study.search_task("invented", cycle, 0, 2, ["fifo", "mru"])
    assert invoice == [["fifo", 0], ["mru", 1]]
    with pytest.raises(ValueError, match="unknown policy"):
        study.hits("invented", cycle)


def test_an_additional_probe_can_recover_a_different_strong_action():
    history = [
        dict(
            features=[0] * 8,
            baseline=10,
            trials=list(zip(study.MENU, [*scores, 0, 0, 0, 0, 0], strict=True)),
        )
        for scores in ((22, 21, 0), (9, 8, 20))
    ]
    assert study.plan(history, [0] * 8, ("all", 2, "rank")) == ["fifo", "mru"]
    assert study.plan(history, [0] * 8, ("all", 2, "add")) == ["fifo", "lfu"]


def test_screen_demands_different_winners_and_probes_even_with_oracle_slack():
    panel = []
    for i in range(study.SCREEN * study.SCREEN_JOBS):
        order = {k: ["fifo", "mru"] for k in study.DIRECT}
        order["leader"] = ["fifo"]
        order["neighbors3"] = ["fifo", "mru", "lfu"]
        order["challenger"] = ["lfu", "seen2"]
        service = dict.fromkeys(("lru", *study.MENU), 10)
        service["lfu" if i % 2 == 0 else "seen2"] = 20
        panel.append(
            dict(
                baseline=10,
                orders=order,
                trials=list(dict.fromkeys(study.MENU, 10).items()),
                service=[service, service],
            )
        )
    rows = {"invented": {"sample": panel}}
    assert study.estimate(rows)["eligible"]
    for job in panel:
        job["orders"]["challenger"] = ["mru", "fifo"]
    assert not study.estimate(rows)["eligible"]
    for job in panel:
        job["orders"]["challenger"] = ["lfu", "seen2"]
        job["service"][0]["lfu"] = 20
    assert not study.estimate(rows)["eligible"]
    panel.pop()
    with pytest.raises(ValueError, match="incomplete screen"):
        study.estimate(rows)


def test_shadow_review_charges_losses_and_stops_a_bad_switch():
    from docs.implementation.operations.recursion.cache_collect import serve

    before, after = [*range(13), 11], [*range(13), 0]
    result = serve("mru", before, after)
    assert result["rollback"] and result["observed"] == [0]
    result = serve("mru", after, before)
    assert not result["rollback"] and result["observed"] == [1, 0]
    result = serve("lru", before, after)
    assert result == dict(observed=[], rollback=False, clocks_ns=[0, 0])


def test_proposal_ties_favor_no_change_then_the_first_ordered_probe():
    from docs.implementation.operations.recursion.cache_collect import tune

    row = tune("invented", "expert", [1] * 5, 4, [], {}, {})
    assert row["trials"] == [["mru", 4], ["lfu", 4]]
    assert row["action"] == "lru"
    row = tune("invented", "expert", [1] * 5, 0, [], {}, {})
    assert row["action"] == "mru"


def test_nominal_and_stress_match_integer_invoice_for_rejected_revision():
    from docs.implementation.operations.recursion import cache_report as report

    setup = dict(stream="test", accepted=False, clocks_ns={"recursive": [100_000_000, 80_000_000]})
    candidate = dict(
        trials=[["mru", 42], ["fifo", 38]],
        action="mru",
        clocks_ns=[20_000_000, 50_000_000],
        ordinary=dict(observed=[38], rollback=True, clocks_ns=[5_000_000, 1_000_000]),
    )
    jobs = [
        dict(
            label="example",
            baseline=40,
            arms=dict(original=candidate),
            reference=dict(ordinary=[39, 32]),
        )
    ]
    receipt, details = report.invoice(setup, jobs, "ordinary", "gated", "recursive")
    assert details == {"switches": 1, "restorations": 1}
    assert receipt.changes["example"] == -report.UNIT
    assert receipt.setup == 168 and receipt.evaluations == 170
    assert receipt.other_cost == 1_268_000_000  # 8 × 0.125 + 0.018 + 0.250
    assert receipt.stress_cost == 2 * (170 * report.RATE + 268_000_000) + 2_720_000_000
    candidate["ordinary"]["observed"].append(45)
    with pytest.raises(ValueError, match="rollback"):
        report.invoice(setup, jobs, "ordinary", "gated", "recursive")


def test_no_imputed_qualifications_service_or_search_costs():
    from docs.implementation.operations.recursion import cache_report as report

    with pytest.raises(ValueError, match="missing training"):
        report.gate(dict(stream="test", history=[]))
    with pytest.raises(ValueError, match="invalid clock"):
        report.cost(2, 0, 0, 0, [[1, -1]])
    with pytest.raises(ValueError, match="wrong probes"):
        report.action(dict(trials=[["lfu", 12], ["lfu", 12]]), 0, "challenger")
    with pytest.raises(ValueError, match="unearned service"):
        report.observed(
            dict(action="lru", ordinary=dict(observed=[8], rollback=False, clocks_ns=[0, 0])),
            "ordinary",
            [5, 6],
        )


def test_receipt_rejects_unregistered_panel_and_fabricated_gate():
    from copy import deepcopy

    from docs.implementation.operations.recursion import cache_collect as collector
    from docs.implementation.operations.recursion import cache_report as report

    path = collector.HERE / "setup.jsonl.gz"
    with pytest.raises(ValueError, match="wrong archive"):
        collector.load(path, "0" * 64, "setup", collector.SCREEN_ROOT)
    rows, _ = collector.load(
        path,
        "f7313eb2338314cecd2061f470a5e439b254f71aa2400da301efb24176cbf97d",
        "setup",
        collector.SCREEN_ROOT,
    )
    declined = next(r for r in rows if not r["accepted"])
    assert report.gate(declined) is False
    altered = deepcopy(declined)
    altered["accepted"] = True
    with pytest.raises(ValueError, match="wrong adoption"):
        report.gate(altered)
    altered = deepcopy(declined)
    altered["panels"]["confirmation"] = altered["panels"]["qualification"]
    with pytest.raises(ValueError, match="reused qualification"):
        report.gate(altered)
