"""Use existing implementations without declaring a search parameter or editing call sites."""

from __future__ import annotations

from pathlib import Path
from types import ModuleType

import pytest

from librsi.autonomous import Budget
from librsi.resources import BudgetExceeded
from librsi.tuning import capture, scout

APP = """
calls = []

def slow(method, *, offset=0):
    calls.append("scan")
    return sum(range(method)) + offset

def quick(method, *, offset=0):
    calls.append("fast")
    return method*(method-1)//2 + offset

def other(method, *, offset=0):
    calls.append("other")
    return 9999

def different(method, *, offset=1):
    return method+offset

def workflow(first=1):
    for number in range(first,first+6):
        slow(number, offset=1)
"""
CONTRACT = """
from local import slow, quick, other, different

def test_baseline():
    assert slow(3000) == 4498500
    assert slow(20, offset=3) == 193

def test_implementation():
    assert 193 == quick(offset=3, method=20)
    assert quick(3000, offset=0) == 4498500

def test_other():
    assert other(20, offset=3) == 193
    assert other(3000) == -1

def test_shape():
    assert different(20, offset=3) == 193
    assert different(3000, offset=0) == 4498500
"""


def _load(path: Path, *, contract: str = CONTRACT, code: str = APP) -> ModuleType:
    name = path / "local.py"
    name.write_text(code)
    (path / "test_local.py").write_text(contract)
    module = ModuleType("local")
    exec(compile(code, str(name), "exec", dont_inherit=True), vars(module))
    return module


def _compare(module: ModuleType, root: Path):
    return scout(
        root,
        module.workflow,
        allow=[module.quick, module.slow, module.other, module.different],
        match_tests=True,
    )


def test_matching_assertions_shortlist_without_running_a_substitute(tmp_path: Path) -> None:
    m = _load(tmp_path)
    with pytest.raises(ValueError, match="eligible controls"):
        scout(tmp_path, m.workflow, allow=[m.quick, m.slow])
    with pytest.raises(TypeError, match="permission"):
        scout(tmp_path, m.workflow, allow=[m.slow, m.quick], match_tests=1)  # type: ignore[arg-type]
    assert not m.calls
    ranking = _compare(m, tmp_path)
    assert m.calls == ["scan"] * 6
    assert ranking.lead and ranking.lead.component == "local:slow"
    assert "4498500" not in repr(ranking)
    assert ranking.controls["local:slow"] == {"method": ("current", "local:quick")}
    assert ranking.substitutes == {"local:quick": ("local:slow",), "local:slow": ("local:quick",)}
    assert (
        ranking.skipped["local:different"] == ranking.skipped["local:other"] == "no-matching-tests"
    )
    # The cached implementation is a candidate, never a target from unobserved time.
    with pytest.raises(ValueError, match="eligible"):
        ranking.capture(component="local:quick")
    window = ranking.capture(group="method")
    seen = window.collect(lambda: m.workflow(50))
    assert seen["accepted"] == 6 and not seen["overrides"]
    assert m.calls == ["scan"] * 12

    def work(answer, case):
        return {"work": int(m.calls[-1] == "scan")}

    trial = window.prepare(objective="minimize work", measure=work)
    assert trial.plan["regression_cases"] == 2 and trial.plan["maximum_calls"] == 20
    assert not set(m.calls) - {"scan"}
    outcome = trial.run()
    assert outcome.config == trial.choice() == {"method": "local:quick"}
    assert outcome.fallback == {"method": "current"}
    assert m.calls.count("fast") == 10 and m.calls.count("scan") == 22
    assert outcome.result.resource_usage["compute_units"] == 20
    assert trial.run() is outcome and len(m.calls) == 32


def test_permission_budget_and_fresh_answers_still_govern_an_inferred_comparison(
    tmp_path: Path,
) -> None:
    code = APP.replace("return method*", "if method == 55: return -1\n    return method*")
    m = _load(tmp_path, code=code)
    ranking = _compare(m, tmp_path)
    for cap in (19, 20):
        window = ranking.capture()
        window.collect(lambda: m.workflow(50))
        trial = window.prepare(
            objective="minimize work",
            measure=lambda *_: {"work": int(m.calls[-1] == "scan")},
            budget=Budget(compute_units=cap),
        )
        if cap == 19:
            with pytest.raises(BudgetExceeded):
                trial.run()
            assert set(m.calls) == {"scan"}
        else:
            outcome = trial.run()
            assert not outcome.config and trial.choice() == {"method": "current"}
            assert outcome.result.improvements["qualification"]["violations"] == (
                "matches_reference",
            )


@pytest.mark.parametrize(
    "change", ["extra", "conflicting", "constant", "wrong-type", "alias", "empty"]
)
def test_distinct_supported_tests_and_consistent_evidence_required(
    tmp_path: Path, change: str
) -> None:
    edit = {
        "extra": CONTRACT + "    assert quick(31) == 465\n",
        "conflicting": CONTRACT + "    assert slow(3000) == 11\n",
        "constant": CONTRACT.replace("4498500", "193"),
        "wrong-type": CONTRACT.replace("193 == quick", "193.0 == quick"),
        "alias": CONTRACT + "    assert slow(3000, offset=0) == 4498500\n",
        "empty": "",
    }[change]
    m = _load(tmp_path, contract=edit)
    with pytest.raises(ValueError, match="eligible controls"):
        scout(tmp_path, m.workflow, allow=[m.slow, m.quick], match_tests=True)
    assert not m.calls


def test_reject_stale_substitute_and_project_inputs_in_fresh_panel(tmp_path: Path) -> None:
    m = _load(tmp_path)
    ranking = _compare(m, tmp_path)
    window = ranking.capture()
    for i in (3000, 42, 43, 44, 45, 46):
        window(i)
    with pytest.raises(ValueError, match="regression"):
        window.prepare()
    second = ranking.capture()
    second.collect(lambda: m.workflow(50))
    trial = second.prepare()
    m.quick.__code__ = m.other.__code__
    with pytest.raises(ValueError, match="changed"):
        trial.run()
    with pytest.raises(ValueError):
        ranking.capture()
    assert set(m.calls) == {"scan"}


def test_explicit_alternative_capture_keeps_real_method_argument(tmp_path: Path) -> None:
    m = _load(tmp_path, contract="")
    alternatives = {"formula": m.quick}
    window = capture(m.slow, group="method", alternatives=alternatives)
    alternatives["formula"] = m.other
    for i in range(1, 7):
        assert window(method=i) == sum(range(i))
    assert window.summary()["accepted"] == 6
    trial = window.prepare(
        objective="minimize work", measure=lambda *_: {"work": int(m.calls[-1] == "scan")}
    )
    assert trial.run().config == {"method": "formula"}
    assert "other" not in m.calls
    with pytest.raises(ValueError, match="alternatives"):
        capture(m.slow, space={"offset": [0, 1]}, alternatives=alternatives)


def test_image_search_oracle_matches_every_request_and_breaks_ties_in_order() -> None:
    from examples.digit_search.lookup import nearest, sample, vectorized, witness

    requests = sample()
    assert len(requests) == 26
    assert len({tuple(v) for query, gallery in requests for v in [query, *gallery]}) == 26 * 65
    for pair in requests:
        evidence = witness(pair)
        assert nearest(*pair) == vectorized(*pair) == evidence.expected
    tied = ([0, 0], [[1, 0], [0, 1]])
    assert nearest(*tied) == vectorized(*tied) == witness(tied).expected == 0
