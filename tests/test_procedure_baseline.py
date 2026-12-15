"""Bind each measurement to the exact procedure received by the host."""

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.autonomous import RSI, Target
from librsi.identity import FrozenMap
from librsi.representations import Environment, Procedure
from librsi.resources import Budget, Ledger
from librsi.search import Real, Space


def _sensor() -> Procedure:
    return Procedure(
        "sensor",
        "calibration",
        "expression",
        {"reading": "integer"},
        {"estimate": "integer"},
        config={"offset": 0, "expressions": {"estimate": "reading + offset"}},
        parameters=Space({"offset": [0, 1]}).to_dict(),
    )


def _study(path: Path, target: Target | Procedure, seen: list[int]) -> dict[str, Any]:
    def loss(output: FrozenMap, case: FrozenMap) -> int:
        seen.append(case["reading"])
        return abs(output["estimate"] - case["reading"] - 1)

    result = RSI.open(path).improve(
        target=target,
        objective="reduce loss",
        evaluator=loss,
        development_cases=[{"reading": 1}, {"reading": 2}],
        qualification_cases=[{"reading": 3}, {"reading": 4}],
        search="exhaustive",
        transfer=False,
    )
    assert result.disposition == "qualified" and result.best_candidate == {"offset": 1}
    return result.to_dict()


def test_host_receives_original_revision_for_serving_and_comparison(tmp_path: Path) -> None:
    baseline = replace(_sensor(), implementation="registry", config={"offset": 0})
    candidate = baseline.revise(offset=1)
    implementations = {baseline.root: 0, candidate.root: 1}
    calls: list[tuple[str, int]] = []

    def resolve(program: Procedure, inputs: FrozenMap, ledger: Ledger) -> dict[str, int]:
        calls.append((program.root, inputs["reading"]))
        return {"estimate": inputs["reading"] + implementations[program.root]}

    environment = Environment(bindings={"registry": resolve})
    target = Target.procedure(baseline, environment=environment)
    profile = RSI.open(tmp_path)
    assert profile.execute(target, {"reading": 0}) == {"estimate": 0}
    assert calls == [(baseline.root, 0)]
    calls.clear()
    report = _study(tmp_path, target, [])
    assert sorted(calls) == sorted((root, i) for root in implementations for i in range(1, 5))

    calls.clear()
    reopened = Target.procedure(Procedure.from_dict(baseline.to_dict()), environment=environment)
    assert _study(tmp_path, reopened, []) == report and not calls
    assert RSI.open(tmp_path).execute(reopened, {"reading": 5}) == {"estimate": 5}
    assert calls == [(baseline.root, 5)]


def test_expression_report_replays_but_changed_host_adapter_requires_new_profile(
    tmp_path: Path,
) -> None:
    baseline = _sensor()

    # Previous adapters always built a child, including for the baseline.
    def legacy(config: Mapping[str, Any], case: FrozenMap, *, ledger: Ledger) -> FrozenMap:
        return baseline.revise(**config).run(case, ledger=ledger)

    original = Target(
        baseline.name,
        {"offset": 0},
        Space.from_dict(baseline.parameters),
        legacy,
        baseline.root,
        baseline.kind,
    )
    seen: list[int] = []
    report = _study(tmp_path, original, seen)
    assert seen
    seen.clear()
    assert _study(tmp_path, baseline, seen) == report and not seen

    host = replace(baseline, implementation="registry")
    profile = RSI.open(tmp_path / "host")
    profile.active(replace(original, version=host.root))
    with pytest.raises(ValueError, match="target revision"):
        profile.active(Target.procedure(host))


def test_normalized_initial_point_preserves_original_types_and_distinct_choices() -> None:
    base = replace(_sensor(), parameters=Space({"offset": Real(0, 1)}).to_dict())
    target = Target.procedure(base)
    assert type(target.initial["offset"]) is float and target.version != base.root
    # The declared integer output requires the original integer parameter.
    result = target.execute(target.initial, {"reading": 5}, Ledger(Budget()))
    assert type(result["estimate"]) is int and result["estimate"] == 5

    flags = replace(
        base,
        parameters=Space({"offset": [0, False]}).to_dict(),
        implementation="identify",
        outputs={"root": "text"},
    )
    env = Environment(bindings={"identify": lambda program, *_: {"root": program.root}})
    adapted = Target.procedure(flags, environment=env)
    for value, expected in ((0, flags), (False, flags.revise(offset=False))):
        result = adapted.execute({"offset": value}, {"reading": 0}, Ledger(Budget()))
        assert result["root"] == expected.root


def test_substitution_only_procedure_is_executable_but_not_a_tuning_target() -> None:
    fixed = replace(_sensor(), transformations=("substitute",))
    assert fixed.run({"reading": 7}, ledger=Ledger(Budget())) == {"estimate": 7}
    with pytest.raises(ValueError, match="tun"):
        Target.procedure(fixed)
