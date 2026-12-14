"""Discriminating development experiments on mixed, overlapping failure modes."""

from dataclasses import replace
from random import Random
from typing import Any

import pytest

from librsi.discovery.diagnosis import Observation, Probe, design, diagnose, prioritize
from librsi.discovery.tracing import Span, Trace
from librsi.identity import canonical_json
from librsi.resources import Budget, BudgetExceeded, Ledger


def _workload() -> list[Observation]:
    return [
        Observation(str(i), str(i), {"quality": int(i >= 20)}, failure=i < 20) for i in range(100)
    ]


def _repair(
    rows: list[Observation], fixed: set[int], broken: set[int] | None = None
) -> list[Observation]:
    result = []
    for row in rows:
        failed = (row.failure and int(row.case) not in fixed) or int(row.case) in (broken or set())
        result.append(replace(row, scores={"quality": int(not failed)}, failure=failed))
    return result


def test_dsc_017_clusters() -> None:
    rows = []
    rng = Random(42)
    for i in range(120):
        failed = i < 20
        rows.append(
            Observation(
                str(i),
                str(i // 2),
                {"quality": int(not failed)},
                failure=failed,
                protected=i == 0,
                severity=5.0 if i == 0 else 1.0,
                features={"short": i < 14, "random": rng.randint(0, 1), "count": i},
                stages={"lookup": "miss" if 6 <= i < 20 else "ok"},
            )
        )
    rows.append(Observation("unknown", "unknown", {"quality": 0}, failure=None))
    result = diagnose(rows)
    assert result["failures"] == 20 and result["groups"] == 61
    assert result["unknown"] == 1 and result["protected_failures"] == 1
    assert result["prevalence"] == 20 / 121 and result["grouped_prevalence"] == 10 / 61
    assert result["overlapping"] >= 8
    clusters = {(c["key"], c["value"]): c for c in result["clusters"]}
    for key in (("short", True), ("lookup", "miss")):
        group = clusters[key]
        assert group["stable"] and group["groups"] == 7 and group["cases"] == 14
        assert group["interval"][0] < group["prevalence"] < group["interval"][1]
    assert clusters["protected", True]["cases"] == 1
    assert any(not c["stable"] for c in result["clusters"] if c["key"] == "random")
    assert result["unknown_loss"] == 20 and result["distinct_fixes"] == 0
    assert canonical_json(result) == canonical_json(diagnose(rows[::-1]))


def test_development_projection_only() -> None:
    trace = Trace(
        [
            Span(
                "first",
                "rank",
                0,
                1,
                result="timeout",
                features={"age": 2, "secret": "private", "label": "later"},
                available_at={"age": 0, "secret": 0, "label": 3},
            ),
            Span("repeat", "rank", 1, 1, retry_of="first"),
        ],
        allowed_features=["age", "label"],
    )
    record = Observation.from_trace("case", "team", {"quality": 1}, trace)
    assert record.features["rank.age"] == 2 and record.stages == {"rank": "timeout+success"}
    assert "private" not in canonical_json(record.to_dict()) and "later" not in canonical_json(
        record.to_dict()
    )
    assert Observation.from_dict(record.to_dict()) == record
    with pytest.raises(PermissionError):
        Observation.from_trace("case", "team", {"quality": 1}, replace(trace, role="audit"))
    with pytest.raises(PermissionError):
        replace(record, role="verification")


def test_dsc_018_hypotheses() -> None:
    rows = [replace(r, stages={"extract": "warning", "decide": "warning"}) for r in _workload()]
    initial = diagnose(rows)
    claims = {h["cause"]: h for h in initial["hypotheses"]}
    assert {
        "extract",
        "decide",
        "input",
        "information",
        "objective",
        "measurement",
        "null",
    } <= claims.keys()
    assert all(
        h["evidence"] == "hypothesis" and h["test"] and h["confounders"] for h in claims.values()
    )
    choices = []
    for cause in ("extract", "decide"):
        probes = [Probe(stage, (stage,), "alternative") for stage in ("extract", "decide")]
        results = {
            p.name: (_repair(rows, set(range(20))) if p.name == cause else rows) for p in probes
        }
        report = diagnose(rows, probes=probes, results=results, census=True)
        tested = {
            h["cause"]: h["findings"][0]["status"] for h in report["hypotheses"] if h["findings"]
        }
        assert tested[cause] == "supported"
        assert set(tested.values()) == {"supported", "contradicted"}
        choices.append(report["recommended"])
    assert choices == ["extract", "decide"]
    # Changing an inert control is evidence against the design itself.
    control = Probe("placebo", ("extract",), "negative")
    bad = diagnose(
        rows,
        probes=[*probes, control],
        results={**results, "placebo": _repair(rows, {2})},
        census=True,
    )
    assert bad["confounded"] and bad["recommended"] is None
    assert prioritize(bad, current=rows, available={}, uses=1)["reason"] == "confounded"


def test_dsc_019_probes() -> None:
    rows = _workload()
    tests = design(("signal", "noise"), pairs=[("signal", "noise")], cost=0.5)

    def execute(probe: Probe, row: Observation) -> Observation:
        i = int(row.case)
        enabled = probe.kind not in {"ablation", "negative"} and "signal" in probe.stages
        correct = i >= 20 or enabled and (i < 8 or probe.kind == "ideal")
        return replace(row, scores={"quality": int(correct)}, failure=not correct)

    account = Ledger(Budget(evaluations=len(rows) * len(tests), max_cost_usd=len(tests) * 0.5))
    result = diagnose(rows, probes=tests, ledger=account, evaluate=execute, census=True)
    assert account.usage["evaluations"] == 800 and account.usage["cost_usd"] == 4
    estimates = result["probes"]
    assert estimates["ideal:signal"]["conditional_headroom"] == 0.2
    assert not estimates["ideal:signal"]["feasible"]
    assert estimates["alternative:signal"]["gain"] == 0.08
    assert estimates["ideal:noise"]["fixed"] == 0 and estimates["control"]["gain"] == 0
    assert result["recommended"] == "alternative:signal" and result["unknown_loss"] == 12
    with pytest.raises(BudgetExceeded):
        diagnose(rows, probes=tests, ledger=account, evaluate=execute)
    with pytest.raises(ValueError, match="ledger"):
        diagnose(rows, probes=tests, evaluate=execute)
    # Reject deletion of a hard case, entity relabeling and context drift.
    for trial in (
        rows[1:],
        [replace(rows[0], group="altered"), *rows[1:]],
        [replace(rows[0], condition="easier"), *rows[1:]],
    ):
        with pytest.raises(ValueError, match="matched|retain"):
            diagnose(rows, probes=tests[:1], results={"control": trial})
    billed = Ledger(Budget(evaluations=100, max_cost_usd=1))

    def failed(probe: Probe, row: Observation) -> Observation:
        raise TimeoutError

    with pytest.raises(TimeoutError):
        diagnose(rows, probes=tests[:1], ledger=billed, evaluate=failed)
    assert billed.usage["cost_usd"] == 0.5


def test_dsc_020_attribution() -> None:
    rows = _workload()
    a, b = set(range(8)), set(range(4, 10))
    probes = [Probe("left", ("a",)), Probe("right", ("b",)), Probe("both", ("a", "b"), "joint")]
    results = {"left": _repair(rows, a), "right": _repair(rows, b), "both": _repair(rows, a | b)}
    estimate = diagnose(rows, probes=probes, results=results, census=True)
    assert estimate["failures"] == 20
    assert estimate["distinct_fixes"] == 10 and estimate["unknown_loss"] == 10
    pair = estimate["interactions"][0]
    assert pair["overlap"] == 4 and pair["union_fixes"] == 10
    assert pair["interaction"] == pytest.approx(-0.04)
    assert pair["attribution"]["left"] == pytest.approx([0.08, 0.04])
    synergy = diagnose(
        rows, probes=probes, results={**results, "left": rows, "right": rows}, census=True
    )
    pair = synergy["interactions"][0]
    assert pair["joint_only_fixes"] == 10 and pair["interaction"] == 0.10
    assert pair["union_fixes"] == 0 and pair["joint_gain"] == 0.10
    single = diagnose(
        rows, probes=probes[:2], results={"left": _repair(rows, a, {90, 91}), "right": rows}
    )
    assert single["interactions"][0]["interaction"] is None
    left = single["probes"]["left"]
    assert left["gain"] == 0.06 and left["fixed"] == 8 and left["broken"] == 2
    low, high = left["intervals"]["quality"]
    assert low < 0.06 < high


def test_dsc_021_prioritize() -> None:
    base = _workload()
    a, b = Probe("a", ("a",), next_cost=1), Probe("b", ("b",), next_cost=4, risk=0.1)
    repaired = _repair(base, set(range(10)))

    def run(rows: list[Observation]) -> dict[str, Any]:
        return diagnose(
            rows,
            probes=[a, b],
            results={"a": _repair(rows, set(range(10))), "b": _repair(rows, set(range(10, 16)))},
            census=True,
        )

    first = run(base)
    params: dict[str, Any] = dict(available={"dollars": 8}, prices={"quality": 1}, uses=100)
    assert prioritize(first, current=base, **params)["choice"] == "a"
    assert prioritize(first, current=repaired, **params)["reason"] == "stale_diagnosis"
    shifted = [replace(r, condition="revised") for r in base]
    assert prioritize(first, current=shifted, **params)["reason"] == "stale_diagnosis"
    second = run(repaired)
    assert prioritize(second, current=repaired, **params)["choice"] == "b"
    assert (
        prioritize(
            second, current=repaired, available={"dollars": 8}, prices={"quality": 1}, uses=10
        )["reason"]
        == "low_value"
    )
    mixed = [replace(row, scores={**row.scores, "speed": 0}) for row in base]
    slow = [replace(row, scores={**row.scores, "speed": -1}) for row in repaired]
    fast = [replace(row, scores={**row.scores, "speed": 1}) for row in mixed]
    result = diagnose(mixed, probes=[a, b], results={"a": slow, "b": fast}, census=True)
    assert (
        prioritize(result, current=mixed, available={"dollars": 8}, uses=100)["reason"]
        == "tradeoff_review"
    )
    assert result["recommended"] is None
    assert (
        prioritize(
            result,
            current=mixed,
            available={"dollars": 8},
            uses=100,
            prices={"quality": 1, "speed": 1},
        )["choice"]
        == "b"
    )
    unsafe = [replace(slow[0], protected=True), *slow[1:]]
    result = diagnose(mixed, probes=[a], results={"a": unsafe}, census=True)
    assert result["probes"]["a"]["protected_failures"] == 1 and result["recommended"] is None


def test_sparse_or_invalid_diagnoses() -> None:
    case = _workload()[0]
    probe = Probe("one", ("a",))
    result = diagnose([case], probes=[probe], results={"one": [case]})
    assert result["probes"]["one"]["intervals"]["quality"] == [None, None]
    assert prioritize(result, current=[case], uses=100, available={})["choice"] is None
    with pytest.raises(ValueError, match="distinct"):
        diagnose([case, case])
    with pytest.raises(ValueError, match="primary"):
        diagnose([case], primary="other")
    with pytest.raises(ValueError, match="every"):
        diagnose([case], probes=[probe])
    with pytest.raises(ValueError, match="failures"):
        replace(case, protected=1)  # type: ignore[arg-type]
    for kw in ({"stages": ()}, {"kind": "invalid"}, {"label_assisted": 0}):
        with pytest.raises(ValueError):
            replace(probe, **kw)
    with pytest.raises(ValueError, match="declared"):
        design(["x"], pairs=[("x", "y")])


def test_repeated_entity_gain_is_descriptive_until_supported() -> None:
    rows = [Observation(str(i), "one", {"quality": 0}, failure=True) for i in range(4)]
    probe = Probe("fix", ("lookup",))
    result = diagnose(rows, probes=[probe], results={"fix": _repair(rows, {0, 1, 2, 3})})
    observed = result["probes"]["fix"]
    assert observed["gain"] == 1 and observed["intervals"]["quality"] == [None, None]
    assert result["groups"] == 1 and result["recommended"] is None
    assert prioritize(result, current=rows, uses=100, available={})["choice"] is None

    rows[-1] = replace(rows[-1], group="two")
    choices = {"fix": _repair(rows, {0, 1, 2})}
    sample = diagnose(rows, probes=[probe], results=choices)
    observed = sample["probes"]["fix"]
    assert observed["gain"] == 0.5 and observed["event_gains"]["quality"] == 0.75
    assert observed["intervals"]["quality"][0] < 0 and sample["recommended"] is None
    census = diagnose(rows, probes=[probe], results=choices, census=True)
    assert census["recommended"] == "fix"


def test_single_repair_can_conflict_with_retaining_the_incumbent() -> None:
    before = Observation("case", "account", {"quality": 0, "speed": -100}, failure=True)
    after = replace(before, scores={"quality": 1, "speed": -120}, failure=False)
    report = diagnose(
        [before],
        probes=[Probe("repair", ("lookup",), cost=1)],
        results={"repair": [after]},
        census=True,
    )
    assert report["recommended"] is None

    def choose(prices: dict[str, float]) -> dict[str, Any]:
        return prioritize(
            report, current=[before], available={"dollars": 1}, uses=10, prices=prices
        )

    review = choose({})
    assert review["reason"] == "tradeoff_review" and review["choice"] is None
    assert review["frontier"] == ["repair"] and review["stop"]["retains_incumbent"]
    assert choose({"quality": 1, "speed": 0.1})["reason"] == "low_value"
    assert choose({"quality": 1, "speed": 0.01})["choice"] == "repair"


def test_distinct_substitutions_of_one_stage_are_not_a_factorial_pair() -> None:
    first = replace(_workload()[0], features={"partial": None, "single": "rare"})
    other = _workload()[-1]
    samples = [first, other]
    candidates = [Probe("first", ("stage",)), Probe("second", ("stage",))]
    result = diagnose(samples, probes=candidates, results={p.name: samples for p in candidates})
    assert result["interactions"] == result["clusters"] == []
    assert diagnose([other])["hypotheses"] == []
