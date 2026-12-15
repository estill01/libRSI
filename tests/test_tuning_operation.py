"""Exercise a non-Python operation through the ordinary study and holdout path."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest

from librsi.autonomous import RSI, Budget, ImpactPolicy
from librsi.resources import BudgetExceeded, Cancelled
from librsi.search import Choice, Integer
from librsi.tuning import Activity, Case, operation, prepare_operation, select, study, workspace


def _reply(request: bytes, output: Any) -> bytes:
    return json.dumps(
        {
            "schema": "librsi.operation.result/v1",
            "request_sha256": hashlib.sha256(request).hexdigest(),
            "output": output,
        }
    ).encode()


def _metric(answer, case):
    return {"work": answer - case.value}


def _trial(invoke, **overrides):
    options = dict(
        name="telemetry",
        version="v1",
        invoke=invoke,
        space={"width": [1, 2]},
        initial={"width": 1},
        cases=[Case(i, group=f"tenant-{i}") for i in range(4)],
        objective="minimize work",
        measure=_metric,
    )
    return prepare_operation(**{**options, **overrides})


def test_workspace_ranking_delivers_only_the_validated_point_and_a_fresh_input(tmp_path):
    manifest = tmp_path / "package.json"
    manifest.write_text('{"name":"web","scripts":{"test":"never execute this"}}')
    report = workspace(tmp_path, python=False)
    name = report.targets[0]["id"]
    activity = Activity()
    assert activity.record_total(name, calls=8, elapsed_ns=99)
    assert report.rank(activity)[0].component == name == "node:.:script:test"
    sent = []
    measured = []

    def transport(raw):
        assert type(raw) is bytes
        document = json.loads(raw.decode("utf-8"))
        assert set(document) == {"operation", "schema", "version", "input", "config"}
        assert document["operation"] == name and document["version"] == "v1"
        assert document["schema"] == "librsi.operation/v1"
        n = document["input"]["samples"][0]
        config = document["config"]
        assert config in ({"fast": False}, {"fast": True, "width": 2}, {"fast": True, "width": 3})
        size = config.get("width", 1)
        sent.append((n, size))
        return _reply(raw, {"packages": n + 6 - size})

    def measure(out, case):
        original = case.value["samples"].pop()
        assert case.group == f"private-{original}"
        measured.append(original)
        return {"work": out["packages"] - original}

    rows = [Case({"samples": [i]}, group=f"private-{i}") for i in range(4)]
    trial = _trial(
        transport,
        name=name,
        cases=rows[:2],
        qualification=rows[2:],
        measure=measure,
        workspace=report,
        initial={"fast": False},
        space={"fast": [False, True], "width": Integer(2, 3, when={"fast": True})},
    )
    rows[0].value["samples"].clear()
    assert not sent and not measured
    assert trial.plan["project_root"] == report.root and trial.plan["maximum_calls"] == 10
    assert select(activity, [trial], application=report, maximum_calls=9) is None
    manifest.write_text('{"name":"web","scripts":{"test":"other metadata"}}')
    with pytest.raises(ValueError, match="same inspected"):
        select(activity, [trial], application=workspace(tmp_path, python=False))
    with pytest.raises(ValueError, match="target ID"):
        _trial(transport, name="other", workspace=report)
    lead = select(activity, [trial], application=report)
    assert lead is not None and not sent
    result = lead.run()
    assert result.config == {"fast": True, "width": 3}
    assert result.fallback == {"fast": False} and not result.result.adopted
    assert sorted((n, width) for n, width in sent if n >= 2) == [(2, 1), (2, 3), (3, 1), (3, 3)]
    assert [n for n, _ in sent] == measured
    assert result.result.resource_usage["compute_units"] == len(sent) == 10
    assert trial.run() is result and len(sent) == 10


def test_hidden_answers_and_groups_block_wrong_faster_holdout_output(monkeypatch):
    ticks = 0
    sent = []

    class Clock:
        @staticmethod
        def perf_counter_ns():
            return ticks

    monkeypatch.setattr(study, "time", Clock)

    def invoke(raw):
        nonlocal ticks
        sent.append(raw)
        request = json.loads(raw)
        i = request["input"]
        fast = request["config"]["width"] == 2
        ticks += 1 if fast else 10
        return _reply(raw, {"private-answer": True if fast and i == 3 else 1})

    rows = [Case(i, {"private-answer": 1}, group=f"private-team-{i}") for i in range(4)]
    trial = _trial(invoke, cases=rows, measure=None, objective=None, repeats=1)
    rows[-1].expected["private-answer"] = True
    result = trial.run()
    assert all(b"private" not in raw for raw in sent)
    assert result.config is None and trial.choice() == {"width": 1}
    assert result.result.improvements["qualification"]["violations"] == ("matches_reference",)


def test_request_digest_refuses_a_crossed_reply_before_the_judge_sees_it():
    sent = []
    judged = []

    def invoke(raw):
        sent.append(raw)
        return _reply(sent[0], 1)

    def judge(value, case):
        judged.append(case.value)
        return {"work": 1}

    trial = _trial(invoke, measure=judge)
    with pytest.raises(ValueError, match="does not match"):
        trial.run()
    assert len(sent) == 2 and sent[0] != sent[1] and len(judged) == 1
    with pytest.raises(RuntimeError, match="complete"):
        trial.choice()


def test_wire_rejects_ambiguous_nonportable_oversized_and_extra_fields():
    request = b"example"
    reply = _reply(request, 1)
    assert operation._output(reply, request) == 1
    for malformed in (
        b"null",
        b"\xff",
        reply.decode(),
        reply + b"{}",
        b" " * 1048577,
        reply.replace(b"/v1", b"/v2"),
        reply[:-1] + b', "score": 100}',
        reply[:-1] + b', "output": 1}',
        reply.replace(b'"output": 1', b'"output":{"x":1,"x":2}'),
        _reply(request, float("nan")),
        _reply(request, 2**53),
        _reply(request, "\udfff"),
        reply.replace(b'"output": 1', b'"output":1e900'),
        reply.replace(b'"output": 1', b'"output":' + b"[" * 33 + b"]" * 33),
    ):
        with pytest.raises(ValueError, match="operation|1 MiB"):
            operation._output(malformed, request)


def test_invalid_registration_and_insufficient_budget_do_not_invoke_transport():
    def forbidden(request):
        pytest.fail("planning invoked transport")

    async def asynchronous(raw):
        return raw

    for value in (b"raw", (1,), -(2**53), "\u2602" * 180000):
        with pytest.raises((TypeError, ValueError)):
            _trial(forbidden, cases=[Case(i) for i in range(3)] + [Case(value)])
    for options in (
        {"version": ""},
        {"initial": None},
        {"initial": {"width": True}},
        {"space": {"width": [1, 2**53]}},
        {"space": {"width": list(range(257))}},
        {"space": {"width": Choice([1, 2**53])}},
        {"space": {"width": Integer(1, 2**53)}},
        {"space": {f"p{i}": [1, 2] for i in range(33)}},
        {"cases": [Case(i) for i in range(3)] + [Case.call([3])]},
        {"invoke": asynchronous},
    ):
        with pytest.raises((TypeError, ValueError)):
            _trial(**{"invoke": forbidden, **options})
    trial = _trial(forbidden, budget=Budget(evaluations=4, compute_units=7))
    with pytest.raises(BudgetExceeded):
        trial.run()
    trial = _trial(forbidden)
    trial.cancel()
    with pytest.raises(Cancelled):
        trial.run()


def test_persistent_binding_rejects_changed_transport_protocol_and_host_version(
    tmp_path, monkeypatch
):
    calls = []

    def invoke(raw, amount=10):
        payload = json.loads(raw)
        calls.append(payload)
        return _reply(raw, payload["input"] + amount - payload["config"]["width"])

    def other(raw):
        pytest.fail("changed implementation was dispatched")

    settings = dict(profile=RSI.open(tmp_path), run_id="example", case_key=b"secret-key" * 4)
    trial = _trial(invoke, **settings)
    report = trial.run()
    assert report.config == {"width": 2}
    assert _trial(invoke, **settings).run().result == report.result
    assert len(calls) == 8
    for changed in (_trial(other, **settings), _trial(invoke, version="v2", **settings)):
        assert trial.plan["revision"] != changed.plan["revision"]
        with pytest.raises(ValueError, match="revision"):
            changed.run()
    monkeypatch.setattr(operation, "_REQUEST", "librsi.operation/v2")
    with pytest.raises(ValueError, match="revision"):
        _trial(invoke, **settings).run()
    invoke.__defaults__ = (9,)
    with pytest.raises(ValueError, match="changed"):
        trial.choice()
    assert len(calls) == 8
    for file in tmp_path.rglob("*"):
        if file.is_file():
            assert b"tenant-" not in file.read_bytes() and b"secret-key" not in file.read_bytes()


def test_verification_charges_fixed_control_and_preserves_hidden_panels():
    sent = []

    def invoke(raw):
        doc = json.loads(raw)
        assert set(doc) == {"schema", "operation", "version", "config", "input"}
        assert b"private" not in raw
        width = doc["config"]["width"]
        sent.append((doc["input"], width))
        return _reply(raw, doc["input"] + 10 - width)

    policy = ImpactPolicy(
        uses=100,
        value_per_unit=1,
        compute_unit_cost=1,
        setup_cost=5,
        controls={"private-control": {"width": 3}},
    )
    with pytest.raises(ValueError, match="together"):
        _trial(invoke, impact=policy)
    with pytest.raises(ValueError, match="disjoint"):
        _trial(invoke, impact=policy, verification=[Case(4, group="tenant-0"), Case(5)])
    with pytest.raises(TypeError, match="one JSON"):
        _trial(
            invoke,
            impact=policy,
            verification=[Case(4), Case(b"not-json")],
            space={"width": [1, 2, 3]},
        )
    panels = {"private-first": [Case(4), Case(5)], "private-second": [Case(6), Case(7)]}
    trial = _trial(invoke, impact=policy, verification=panels, trials=1, space={"width": [1, 2, 3]})
    assert not sent and trial.plan["maximum_calls"] == 20
    result = trial.run()
    assert result.config is None and trial.choice() == {"width": 1}
    impact = result.impact
    assert impact is not None and not impact["accepted"]
    assert (
        impact["total_cost"] == 25
        and result.result.resource_usage["compute_units"] == len(sent) == 20
    )
    assert sorted(sent[8:]) == [(n, b) for n in range(4, 8) for b in range(1, 4)]
    for panel in panels:
        controls = impact["panels"][panel]
        assert controls["baseline"]["projection"]["clears_net"]
        assert not controls["private-control"]["projection"]["clears_net"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is optional")
def test_fixed_javascript_encoder_qualifies_after_independent_round_trip():
    from examples.operation_tuning import invoke, run

    guide = Path(__file__).resolve().parents[1] / "docs/tuning-operation.md"
    request, response = re.findall(rb"```json\n([^\n]+)\n```", guide.read_bytes())
    assert json.loads(invoke(request)) == json.loads(response)
    assert operation._output(response, request) == [[4, 2], [1, 1]]

    assert run() == {
        "calls": 8,
        "decision": "qualified",
        "choice": {"merge": True},
        "bytes_saved_per_log": 84,
    }
