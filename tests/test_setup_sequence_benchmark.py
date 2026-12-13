"""Offline controls for directed scheduling, optional exact scores and bounded search."""

from __future__ import annotations

import itertools
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from examples import sequence_program as program
from examples.setup_sequence import (
    SequenceProblem,
    build_oracle,
    cost,
    greedy,
    local_search,
    workload,
)
from librsi.resources import Budget, BudgetExceeded, Ledger


@pytest.fixture(scope="module")
def oracle(tmp_path_factory):
    if not shutil.which("c++"):
        pytest.skip("the optional exact comparison requires a C++17 compiler named c++")
    return build_oracle(tmp_path_factory.mktemp("sequence-oracle") / "oracle")


@pytest.mark.parametrize("family", range(4))
def test_exact_oracle_matches_exhaustive_directed_cycles(oracle, family):
    p = SequenceProblem(workload(1234 + family, family, size=7), oracle)
    exhaustive = min(cost(p.matrix, [0, *rest]) for rest in itertools.permutations(range(1, 7)))
    assert p.optimal_cost == exhaustive
    assert p.optimal_order is not None and p.optimal_order[0] == 0
    assert cost(p.matrix, p.optimal_order) == exhaustive
    assert p.starting_order == greedy(p.matrix)
    assert exhaustive <= cost(p.matrix, local_search(p.matrix, p.starting_order)) <= p.starting_cost
    winner = {"order": ",".join(map(str, p.optimal_order))}
    assert p.evaluate([{"configuration": winner}])["quality"] == 1


def test_reference_is_separate_from_search(oracle):
    tested = program.demonstrate(oracle)
    blind = program.demonstrate()
    assert tested["optimal_cost"] <= tested["cost"] < tested["starting_cost"]
    assert tested["quality"] == tested["optimal_cost"] / tested["cost"]
    assert {**tested, "quality": None, "optimal_cost": None} == blind
    with pytest.raises(FileExistsError):
        build_oracle(oracle)


def test_directed_return_edge_and_invalid_candidate_fallback():
    matrix = [[0, 1, 40], [30, 0, 2], [3, 20, 0]]
    p = SequenceProblem({"id": "cycle", "costs": matrix})
    matrix[2][0] = 100  # A caller changing its copy cannot alter this case.
    assert cost(p.matrix, [0, 1, 2]) == 6
    assert cost(p.matrix, [0, 2, 1]) == 90
    result = p.evaluate(
        [
            {"configuration": {"order": "0,1,1"}},
            {"configuration": None},
            {"configuration": {"order": "0,2,1"}},
        ]
    )
    assert [row["valid"] for row in result["candidates"]] == [False, False, True]
    assert result["candidates"][-1]["transitions"][-1] == {"from": 1, "to": 0, "minutes": 30}
    assert result["cost"] == p.starting_cost == 6
    assert result["selected"] == {"order": "0,1,2"} and result["quality"] is None


def test_invalid_workloads():
    with pytest.raises(ValueError, match="family"):
        workload(1, 4)
    with pytest.raises(ValueError, match="3 to 20"):
        workload(1, 0, size=21)
    with pytest.raises(ValueError, match="square"):
        SequenceProblem({"id": "bad", "costs": [[1], [1], [1]]})
    data = workload(1, 0, size=3)
    data["costs"][0][1] = True
    with pytest.raises(ValueError, match="integer"):
        SequenceProblem(data)


def stage(**settings):
    return {
        "operators": ["swap", "relocate", "reverse"],
        "sampling": "scan",
        "acceptance": "improve",
        "temperature": 0.1,
        "cooling": 1,
        "restart": "continue",
        "kick": 0,
        "weight": 1,
        **settings,
    }


def configuration(*stages):
    return {"program": json.dumps({"stages": stages})}


def test_bounded_program_is_deterministic_preserves_coverage_and_budget():
    p = SequenceProblem(workload(1234, 0, size=7))
    ledger = Ledger(Budget(evaluations=256))
    baseline = program.execute(program.BASE_PROGRAM, p, ledger=ledger)
    assert baseline["evaluations"] == 0 and baseline["cost"] == p.starting_cost
    search = configuration(
        stage(),
        stage(restart="kick", kick=4, sampling="random", acceptance="threshold"),
        stage(restart="best", sampling="expensive", acceptance="anneal"),
    )
    first = program.execute(search, p, ledger=ledger)
    assert first == program.execute(search, p)
    assert ledger.usage["evaluations"] == first["evaluations"] == 256
    assert [row["evaluations"] for row in first["stages"]] == [85, 85, 86]
    assert all(row["best_cost"] <= row["cost_before"] for row in first["stages"])
    assert sorted(first["order"]) == list(range(7)) and first["order"][0] == 0
    assert first["cost"] == cost(p.matrix, first["order"]) <= p.starting_cost


def test_shared_limit_stops_before_scoring_an_unfunded_move(monkeypatch):
    p = SequenceProblem(workload(5, 2, size=4))
    ledger = Ledger(Budget(evaluations=7))
    calls = []

    def counted(matrix, order):
        calls.append(tuple(order))
        return cost(matrix, order)

    monkeypatch.setattr(program, "cost", counted)
    with pytest.raises(BudgetExceeded):
        program.execute(configuration(stage()), p, ledger=ledger)
    assert len(calls) == ledger.usage["evaluations"] == 7


@pytest.mark.parametrize(
    "invalid",
    [
        {"program": '{"stages":[], "stages":[]}'},
        configuration(*[stage()] * 7),
        configuration(stage(operators=["swap", "swap"])),
        configuration(stage(operators=["unknown"])),
        configuration(stage(sampling=[])),
        configuration(stage(acceptance="unknown")),
        configuration(stage(temperature=float("nan"))),
        configuration(stage(cooling=float("inf"))),
        configuration(stage(weight=True)),
        configuration(stage(kick=5)),
        configuration(stage(budget=257)),
    ],
)
def test_invalid_program_refused_before_spending(invalid):
    p = SequenceProblem(workload(1, 0, size=3))
    ledger = Ledger(Budget(evaluations=256))
    with pytest.raises(ValueError):
        program.execute(invalid, p, ledger=ledger)
    assert ledger.usage["evaluations"] == 0


def test_offline_example_from_another_working_directory(tmp_path):
    with pytest.raises(ValueError, match="stage count"):
        program.parse_program(program.BASE_PROGRAM, allow_baseline=False)
    script = Path(program.__file__).resolve()
    output = subprocess.check_output([sys.executable, str(script)], cwd=tmp_path, text=True)
    result = json.loads(output)
    assert result == program.demonstrate()
    assert result["cost"] < result["starting_cost"]
    assert result["evaluations"] == 256 and result["optimal_cost"] is None
