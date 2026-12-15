"""Preserve a real regression contract while helping callers correct the request."""

from types import ModuleType
from typing import Any

import pytest

from librsi.tuning import Case, NoEligibleControls, Project, capture, prepare, scout

MODULE = """
from typing import Literal
calls = []

def total(site, values, *, method: Literal["scan", "index"]="scan"):
    calls.append((site, method))
    if method=="index" and site==-1 and invalid:
        return True
    return sum(values)

def helper(value):
    return value

def workflow():
    for i in range(1,7):
        total(i,[i])
"""

TABLE = """
from ledger import total
def test_amounts():
    assert total(-1,[1],method="scan")==1
    assert total(-1,[1],method="index")==1
    assert total(0,[])==0
"""


def _load(root, table=TABLE):
    path = root / "ledger.py"
    path.write_text(MODULE)
    (root / "test_ledger.py").write_text(table)
    host = ModuleType("ledger")
    exec(compile(MODULE, str(path), "exec", dont_inherit=True), vars(host))
    vars(host)["invalid"] = False
    return host, Project.inspect(root)


def _charge(host):
    def measure(output, case):
        return {"visits": 1 if host.calls[-1][1] == "index" else 10}

    return measure


@pytest.mark.parametrize("invalid", [True, False])
def test_control_specific_contract_is_paid_per_candidate_and_can_veto(tmp_path, invalid):
    host, project = _load(tmp_path)
    host.invalid = invalid
    report = scout(project, host.workflow, allow=[host.total], match_tests=True)
    window = report.capture(group="site")
    assert window.collect(host.workflow)["retained"] == 6
    host.calls.clear()
    trial = window.prepare(objective="minimize visits", measure=_charge(host))
    assert not host.calls and trial.plan["regression_cases"] == 2
    assert trial.plan["regression_matrix"] == dict(
        assertions=3, checks=2, controlled_inputs=1, settings=2
    )
    assert trial.plan["maximum_calls"] == 20
    outcome = trial.run()
    assert len(host.calls) == outcome.result.resource_usage["compute_units"]
    if invalid:
        assert outcome.config is None and trial.choice() == {"method": "scan"}
        assert len(host.calls) == 12
    else:
        assert trial.choice() == {"method": "index"} and outcome.fallback == {"method": "scan"}
        assert len(host.calls) == 20
        for method in ("scan", "index"):
            assert host.calls.count((-1, method)) == host.calls.count((0, method)) == 2


@pytest.mark.parametrize(
    ("replace", "reason"),
    [
        ('    assert total(-1,[1],method="index")==True', "answers differ"),
        ('    assert total(-1,[1],method="other")==1', "outside"),
        ("", "all settings"),
        ('    assert total(-1,(1,),method="index")==1', "all settings"),
    ],
)
def test_incomplete_contradictory_or_unregistered_test_rows_fail_before_collect(
    tmp_path, replace, reason
):
    updated = TABLE.replace('    assert total(-1,[1],method="index")==1', replace)
    host, project = _load(tmp_path, updated)
    with pytest.raises(ValueError, match=reason):
        capture(host.total, project=project)
    with pytest.raises(NoEligibleControls) as caught:
        scout(project, host.workflow, allow=[host.total], match_tests=True)
    assert caught.value.skipped == {"ledger:total": "incompatible-project-tests"}
    assert not host.calls


def test_stripping_a_control_loses_no_freshness_fence_or_override_check(tmp_path):
    host, project = _load(tmp_path)
    regular = [Case.call((i, [i]), expected=i) for i in range(6)]
    with pytest.raises(ValueError, match="project regression"):
        prepare(host.total, [*regular, Case.call((-1, [1]), expected=1)], project=project)
    with pytest.raises(ValueError, match="select a tuning parameter"):
        prepare(
            host.total,
            [*regular, Case.call((88, [88]), {"method": "scan"}, expected=88)],
            project=project,
        )
    assert not host.calls


def test_default_test_counts_as_one_of_the_settings_and_double_counts_are_avoided(tmp_path):
    implicit = TABLE.replace(',method="scan"', "")
    host, project = _load(tmp_path, implicit)
    trial = prepare(
        host.total, [Case.call((i, [i]), expected=i) for i in range(1, 7)], project=project
    )
    assert trial.plan["regression_cases"] == 2
    assert trial.plan["regression_matrix"]["assertions"] == 3 and not host.calls


def test_correcting_the_goal_reuses_the_unopened_window_without_new_calls(tmp_path):
    host, project = _load(tmp_path)
    window = capture(host.total, project=project)
    window.collect(host.workflow)
    before = window.summary()
    with pytest.raises(ValueError, match="measure="):
        window.prepare(objective="minimize visits")
    with pytest.raises(ValueError, match="direction"):
        window.prepare(measure=_charge(host))
    with pytest.raises(ValueError, match="direction"):
        window.prepare(objective="be faster")
    with pytest.raises(TypeError):
        invalid: Any = lambda: {}  # noqa: E731
        window.prepare(objective="minimize visits", measure=invalid)
    with pytest.raises(ValueError, match="fresh verification"):
        window.prepare(verification=[])
    assert before == window.summary() and before["retained"] == 6
    trial = window.prepare(objective="minimize visits", measure=_charge(host))
    assert len(host.calls) == 6 and not window.summary()["retained"]
    assert trial.run().config == {"method": "index"}


def test_all_skipped_controls_report_reason_before_profiling(tmp_path):
    host, project = _load(tmp_path)
    with pytest.raises(NoEligibleControls, match="eligible controls") as caught:
        scout(project, host.workflow, allow=[host.helper])
    assert not host.calls and caught.value.skipped == {"ledger:helper": "no-literal-controls"}
