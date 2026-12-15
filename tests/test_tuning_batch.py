"""Bounded advisory dispatch reads the project twice and never calls the operation."""

from types import ModuleType
from typing import Any

import pytest

from librsi.resources import Cancelled
from librsi.tuning import Case, Project, Route, prepare
from librsi.tuning.routing import Resolution


def _setup(tmp_path):
    source = """
from typing import Literal
calls = []
def lookup(site, keys, *, method:Literal["scan","index"]="scan"):
    calls.append(method)
    if method=="scan":return 300
    return 100 if len(keys)>2 else 800
"""
    program = tmp_path / "lookup.py"
    program.write_text(source)
    host = ModuleType("lookup")
    exec(compile(source, str(program), "exec", dont_inherit=True), vars(host))

    def orders(start):
        return [
            Case.call((site, [site] * n), group=str(site))
            for site in range(start, start + 4)
            for n in (1, 8)
        ]

    trial = prepare(
        host.lookup,
        orders(10),
        qualification=orders(20),
        route=Route("keys"),
        objective="minimize work",
        measure=lambda result, case: {"work": result},
        project=Project.inspect(tmp_path),
    )
    assert trial.run().config
    host.calls.clear()
    return trial, host, program


def test_batch_uses_the_same_frozen_advice_with_two_inventory_checks(tmp_path, monkeypatch):
    trial, host, _ = _setup(tmp_path)
    rows = [Case.call((site, [0] * n)) for n in (8, 1, 9, 8) for site in range(12)]
    expected = tuple(trial.choice_for(*row.arguments()[0]) for row in rows)
    reads = []
    check = Project.check

    def track(project):
        reads.append(project.directory)
        check(project)

    monkeypatch.setattr(Project, "check", track)
    result = trial.choices_for(rows)
    assert (
        result == expected
        and [r["method"] for r in result] == ["index"] * 12 + ["scan"] * 24 + ["index"] * 12
    )
    assert not host.calls and reads == [tmp_path, tmp_path]
    for inputs in [[], rows * 86]:
        with pytest.raises(ValueError, match="4096"):
            trial.choices_for(inputs)
    invalid: Any = [rows[1], object()]
    with pytest.raises(TypeError, match="Case"):
        trial.choices_for(invalid)


@pytest.mark.parametrize("stop", ["cancel", "source"])
def test_no_partial_advice_on_cancellation_or_source_change(tmp_path, monkeypatch, stop):
    trial, host, program = _setup(tmp_path)
    row = Case.call((40, [0] * 8))
    calls = []
    choice = Resolution.choice

    def interrupt(self, config, args, kwargs):
        answer = choice(self, config, args, kwargs)
        calls.append(answer)
        if len(calls) == 1:
            if stop == "source":
                program.write_text(program.read_text() + "# changed\n")
            else:
                trial.cancel()
        return answer

    monkeypatch.setattr(Resolution, "choice", interrupt)
    with pytest.raises(Cancelled if stop == "cancel" else ValueError):
        trial.choices_for([row] * 10)
    assert len(calls) == (1 if stop == "cancel" else 10)
    assert not host.calls
