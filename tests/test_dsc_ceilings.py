"""Six scoped explanations for low returns, including one independently proven bound."""

import math
from collections.abc import Mapping
from dataclasses import replace
from itertools import product
from typing import Any

import pytest

from librsi.discovery.bounds import Bound, CheckedBound, Scope, domain_root
from librsi.discovery.ceilings import Adjudication, Contrast, analyze, resolution
from librsi.discovery.diagnosis import Observation, Probe, diagnose
from librsi.discovery.economics import Option
from librsi.identity import canonical_json
from librsi.resources import Budget, Ledger
from librsi.sessions import Policy


def test_dsc_043_categories() -> None:
    short = [{"cost": 10, "gain": 0.01}]
    ambiguous = analyze(short)
    assert ambiguous["supported"] == [] and len(ambiguous["unresolved"]) == 6
    assert (
        ambiguous["status"] == "insufficient_evidence" and ambiguous["forecast"]["ceiling"] is None
    )
    assert set(ambiguous["limits"]) == {
        "search",
        "implementation",
        "information",
        "measurement",
        "economic",
        "theoretical",
    }
    mixed = analyze(
        short,
        evidence=[
            Contrast("information", 0.1, 1, interval=(0.05, 0.15)),
            Contrast("measurement", -0.2, 5, interval=(-0.25, -0.12)),
        ],
    )
    assert mixed["status"] == "mixed" and mixed["supported"] == ["information", "measurement"]
    for item in mixed["limits"].values():
        assert (
            item["scope"] and item["assumptions"] and item["evidence_class"] and item["next_test"]
        )
        assert len(item["competing"]) == 5
    assert "registered" in canonical_json(mixed)
    with pytest.raises(PermissionError):
        analyze([dict(short[0], search={"source": "confirmation"})])
    with pytest.raises(ValueError, match="scopes"):
        analyze(short, evidence=[Contrast("search", 0.1, 2, scope="other")])
    with pytest.raises(PermissionError):
        Contrast("information", 1, 1, role="verification")


def test_dsc_044_structural() -> None:
    # Search and architecture interventions use the same held-fixed development
    # population, spend and scoring rule. Only the location of the defect changes.
    rows = [
        Observation(str(i), str(i), {"quality": int(i >= 20)}, failure=i < 20) for i in range(100)
    ]
    probes = [
        Probe("alternative", ("order",), cost=4),
        Probe("broader", ("pipeline",), cost=4),
        Probe("ideal", ("pipeline",), "ideal", cost=4),
    ]

    def compare(cause: str, coverage: float) -> dict[str, Any]:
        def replace_stage(p: Probe, row: Observation) -> Observation:
            fixed = p.name == "ideal" or p.name == cause and int(row.case) < 8
            return replace(row, scores={"quality": 1}, failure=False) if fixed else row

        ledger = Ledger(Budget(evaluations=300, max_cost_usd=12))
        report = diagnose(rows, probes=probes, evaluate=replace_stage, ledger=ledger, census=True)
        evidence = [
            Contrast.from_diagnosis(
                report,
                p.name,
                kind="search" if p.name == "alternative" else "implementation",
                coverage=coverage,
            )
            for p in probes
        ]
        return analyze([], evidence=evidence)

    simple = compare("alternative", 0.9)
    structural = compare("broader", 0.9)
    open_question = compare("broader", 0.1)
    assert simple["supported"] == ["search"]
    assert structural["supported"] == ["implementation"]
    assert open_question["status"] == "insufficient_evidence"
    assert structural["limits"]["implementation"]["contrasts"][0]["gain"] == 0.08
    assert structural["limits"]["implementation"]["price"] == 4
    assert simple["limits"]["implementation"]["contrasts"][1]["idealized"]
    mismatch = analyze(
        [],
        evidence=[
            Contrast("search", 0, 2, interval=(0, 0), coverage=1),
            Contrast("implementation", 0.1, 7, interval=(0.1, 0.1)),
        ],
    )
    assert mismatch["supported"] == []


def test_dsc_045_resolution() -> None:
    def cases(missing: bool) -> list[Adjudication]:
        rows = []
        for i in range(100):
            old = "b" if i < 20 else "a"
            new = old if missing else "a"
            rows.append(Adjudication(str(i), str(i // 2), "a", new, old, new))
        return rows

    def check(missing: bool, **kwargs: Any) -> dict[str, Any]:
        return resolution(
            cases(missing), useful=0.10, information_cost=5, measurement_cost=2, **kwargs
        )

    inputs = check(True, census=True)
    rescored = check(False, census=True)
    assert analyze([], evidence=inputs["contrasts"])["supported"] == ["information"]
    assert analyze([], evidence=rescored["contrasts"])["supported"] == ["measurement"]
    assert rescored["groups"] == 50 and rescored["cases"] == 100
    assert rescored["disagreement"] == 0.2 and rescored["noise"] > 0
    uncertain = analyze([], evidence=check(True, controlled=False, census=True)["contrasts"])
    assert uncertain["supported"] == [] and uncertain["next_price"] == 2
    assert "rescore" in uncertain["next_test"]
    sampled = check(True)
    assert sampled["resolution"] > 0.20 and sampled["detectable"] > sampled["resolution"]
    assert sampled["additional_groups"] > 0 and sampled["power_lower"] < sampled["target_power"]
    weak = analyze([], evidence=sampled["contrasts"])
    assert not weak["supported"]
    assert weak["limits"]["information"]["contrasts"][0]["gain"] is None
    with pytest.raises(PermissionError):
        replace(cases(True)[0], role="audit")
    with pytest.raises(ValueError, match="distinct"):
        resolution(cases(True) * 2, useful=0.1, information_cost=1, measurement_cost=2)
    with pytest.raises(ValueError, match="power"):
        check(True, power=1)


def test_dsc_046_economic() -> None:
    rows = [dict(gain=0.15 * (1 - math.exp(-i)), cost=10) for i in range(1, 31)]
    policy = Policy(
        economic=True,
        uses_per_period=10,
        dollars_per_unit=5,
        increment=10,
        min_gain=0.002,
        bound=0.20,
    )
    option = Option("A", "optimization", {"dollars": 5}, {"quality": 0.01})

    def check(uses: int, price: float) -> dict[str, Any]:
        return analyze(
            rows,
            policy=replace(policy, uses_per_period=uses),
            options=[replace(option, cost={"dollars": price})],
            available={"dollars": 20},
            qualified_best=0.13,
        )

    infrequent, frequent = check(10, 5), check(200, 5)
    assert infrequent["supported"] == ["economic"] and not frequent["supported"]
    assert infrequent["observed_best"] > infrequent["qualified_best"] == 0.13
    route = infrequent["routes"]["A"]
    assert route["net"] == -4.5 and route["break_even"] == 100 and route["minimum_uses"] == 101
    assert check(200, 11)["supported"] == ["economic"]
    forecast = frequent["forecast"]
    assert forecast["ceiling"]["lower"] <= 0.15 <= forecast["ceiling"]["upper"]
    assert forecast["increment"] == 10 and forecast["coverage"] == 1
    windows = forecast["backtests"]
    assert len(windows) == 6 and all(
        a["end"] <= b["start"] for a, b in zip(windows, windows[1:], strict=False)
    )
    delayed = analyze([*rows, dict(gain=0.18, cost=10)], policy=policy)["forecast"]
    assert delayed["delayed"]["recoveries"] > 0 and delayed["coverage"] < 1
    assert delayed["ceiling"] is None
    changed = analyze([*rows, dict(gain=0.02, cost=10, distribution="later")], policy=policy)
    assert changed["observed_best"] == 0.02 and changed["forecast"]["ceiling"] is None
    assert analyze(rows[:4], policy=policy)["forecast"]["ceiling"] is None
    unavailable = analyze(rows, options=[option], available={"dollars": 10})
    assert unavailable["routes"]["A"]["net"] is None and "economic" not in unavailable["supported"]
    assert unavailable["forecast"]["ceiling"] is None


def test_proxy_and_failed_trajectories_cannot_establish_a_ceiling() -> None:
    rows = [dict(gain=0.15 * (1 - math.exp(-i)), cost=1) for i in range(1, 31)]
    policy = Policy(increment=1, min_gain=0.005)
    assert analyze(rows, policy=policy)["forecast"]["ceiling"] is not None
    for outcome in ({"successful": False}, {"failed": True}, {"search": {"error": "timeout"}}):
        failed = analyze([{**row, **outcome} for row in rows], policy=policy)
        assert failed["observed_best"] is failed["forecast"]["ceiling"] is None
        assert failed["forecast"]["reason"] == "stagnation"
    # Full journals derive development status from the search result, never
    # from the success bit for independent confirmation.
    best = analyze(
        [
            dict(gain=0.2, cost=1, successful=False, search={"feasible": True}),
            dict(gain=0.9, cost=1, successful=True, search={"feasible": False}),
        ]
    )
    assert best["observed_best"] == 0.2
    projected = analyze([dict(row, proxy=True) for row in rows], policy=policy)
    assert projected["observed_best"] == rows[-1]["gain"]
    prediction = projected["forecast"]
    assert prediction["proxy"] and prediction["ceiling"] is None and prediction["backtests"]
    assert "Proxy" in prediction["ceiling_message"]
    repeated = analyze([dict(row, cluster="one") for row in rows], policy=policy)
    assert repeated["forecast"]["reason"] == "dependent_observations"
    assert repeated["forecast"]["ceiling"] is None
    with pytest.raises(ValueError, match="boolean"):
        analyze([dict(rows[0], successful=0)])


def test_label_assisted_rescoring_only_supports_measurement() -> None:
    row = Observation("case", "account", {"quality": 0}, failure=True)
    report = diagnose(
        [row],
        probes=[Probe("rescore", ("reference",), "measurement", cost=1, label_assisted=True)],
        results={"rescore": [replace(row, scores={"quality": 1}, failure=False)]},
        census=True,
    )
    evidence = [
        Contrast.from_diagnosis(report, "rescore", kind=kind)
        for kind in ("measurement", "information", "search")
    ]
    assert analyze([], evidence=evidence)["supported"] == ["measurement"]


def test_dsc_047_proof() -> None:
    # Assign each job to one of two identical machines. Minimize makespan.
    jobs = (3, 5)
    domain = [{"machines": list(c)} for c in product((0, 1), repeat=len(jobs))]
    scope = Scope(
        "two-jobs",
        "makespan",
        "exact integers",
        "minimize",
        ("nonpreemptive",),
        "enumerator-v1",
        enumeration=domain_root(domain),
    )
    ledger = Ledger(Budget(evaluations=100))

    def evaluate(point: Mapping[str, Any]) -> int | None:
        assignment = point["machines"]
        if any(x not in (0, 1) for x in assignment):
            return None
        return max(sum(d for d, m in zip(jobs, assignment, strict=True) if m == k) for k in (0, 1))

    expected = Bound(scope, 5, witness=domain[1])

    def enumerate_claim(claim: Bound) -> CheckedBound:
        return CheckedBound(claim, expected=scope, ledger=ledger, points=domain, evaluate=evaluate)

    certificate = enumerate_claim(expected)
    assert certificate.evidence["status"] == "optimal" and certificate.evidence["gap"] == 0
    assert ledger.usage["evaluations"] == 4
    completed = analyze([], proof=certificate, scope="two-jobs")
    assert completed["supported"] == ["theoretical"] and completed["next_test"] is None
    with pytest.raises(ValueError, match="domain"):
        analyze([], proof=certificate, scope="three-jobs")
    bad = enumerate_claim(Bound(scope, 6))
    assert bad.evidence["status"] == "counterexample" and bad.evidence["bound"] is None
    assert (
        enumerate_claim(Bound(scope, 5, witness=domain[0])).evidence["status"] == "invalid_witness"
    )
    weaker = enumerate_claim(Bound(scope, 4))
    assert weaker.evidence["status"] == "verified_bound" and weaker.evidence["gap"] == 1
    for changed in (
        replace(scope, arithmetic="binary64"),
        replace(scope, assumptions=("preemptive",)),
    ):
        with pytest.raises(ValueError, match="model"):
            enumerate_claim(replace(expected, scope=changed))
    with pytest.raises(ValueError, match="assumptions"):
        replace(scope, assumptions=())
    with pytest.raises(ValueError, match="cover"):
        CheckedBound(expected, expected=scope, ledger=ledger, points=domain[1:], evaluate=evaluate)
    with pytest.raises(ValueError, match="outside"):
        enumerate_claim(Bound(scope, 5, witness={"machines": [0, 2]}))

    # Independent certificate verification can also establish a lower bound
    # without a witness. The longest job cannot be split between machines.
    claim = Bound(scope, 5, certificate={"job": 1})

    def longest(item: Bound) -> bool:
        assert item.certificate is not None
        return jobs[item.certificate["job"]] == item.value

    record = CheckedBound(
        claim, expected=scope, ledger=ledger, verify=longest, evaluate=evaluate, incumbent=domain[0]
    ).to_dict()
    assert record["gap"] == 3 and record["status"] == "verified_bound" and record["witness"] is None

    def slow(_: Bound) -> bool:
        raise TimeoutError

    for checker in (slow, lambda x: False):
        refused = CheckedBound(claim, expected=scope, ledger=ledger, verify=checker)
        assert not refused.evidence["verified"] and refused.evidence["bound"] is None


def test_unverified_claims_and_missing_measurements() -> None:
    with pytest.raises(ValueError, match="independent"):
        analyze([], proof={})  # type: ignore[arg-type]
    valid = Contrast("search", 0.1, 1)
    for change in (dict(kind="economic"), dict(interval=(0.2, 0.3)), dict(idealized=None)):
        with pytest.raises(ValueError):
            replace(valid, **change)
    no_change = analyze([dict(gain=0, cost=10, search={"error": "timeout"})], evidence=[valid])
    assert not no_change["supported"]
    with pytest.raises(ValueError, match="enumeration"):
        domain_root([{}, {}])
    scope = Scope(
        "n",
        "count",
        "integers",
        "maximize",
        ("nonnegative",),
        "enum",
        enumeration=domain_root([{}]),
    )
    bound = Bound(scope, 2**53)
    meter = Ledger(Budget())
    with pytest.raises(ValueError, match="checker"):
        CheckedBound(bound, expected=scope, ledger=meter)
    with pytest.raises(ValueError, match="evaluator"):
        CheckedBound(bound, expected=scope, ledger=meter, points=[{}])
    empty = CheckedBound(bound, expected=scope, ledger=meter, points=[{}], evaluate=lambda _: None)
    assert empty.evidence["status"] == "empty_feasible_domain"
    exact = CheckedBound(
        bound, expected=scope, ledger=meter, points=[{}], evaluate=lambda _: 2**53 + 1
    )
    assert exact.evidence["status"] == "counterexample"
    contradicted = CheckedBound(
        replace(bound, certificate={"root": "bad"}),
        expected=scope,
        ledger=meter,
        verify=lambda _: True,
        evaluate=lambda _: 2**53 + 1,
        incumbent={},
    )
    assert contradicted.evidence["status"] == "counterexample"


def test_valid_bound_without_witness_and_limited_forecast() -> None:
    model = Scope("parallel", "makespan", "integer", "minimize", ("fixed durations",), "longest-v1")
    claim = Bound(model, 5, certificate={"jobs": [2, 5]})

    def verify(item: Bound) -> bool:
        assert item.certificate is not None
        return max(item.certificate["jobs"]) == item.value

    result = CheckedBound(claim, expected=model, verify=verify, ledger=Ledger(Budget()))
    assert result.evidence["verified"] and result.evidence["gap"] is None
    assert not analyze([], scope=model.domain, proof=result)["supported"]
    rows = [dict(gain=g, cost=10) for g in [0, 0, 0, 0, 0, 0.09]]
    report = analyze(
        rows,
        policy=Policy(increment=10, min_gain=0.01),
        available={"dollars": 1},
        options=[Option("x", "probe", {"dollars": 2}, {"quality": 0.04})],
    )
    assert report["forecast"]["backtests"] == []
    assert "economic" not in report["supported"] and not report["routes"]["x"]["eligible"]
