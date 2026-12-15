"""Focused checks for native intake, scoped execution and durable case reservations."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier

import pytest

from examples.observatory_batch import register
from librsi import LearningCase
from librsi.intake import IntakeNeedsInformation
from librsi.observatory.contracts import Context
from librsi.observatory.goals import DEMO, Goals


def _context(path, events, *, name="first", check=lambda: None):
    return Context(name, path / name, events.append, check)


def _live(host, request):
    view = host.preview(request)
    assert view["ready"] and len(view["root"]) == 64 and not view["questions"]
    return {**request, "root": view["root"]}


def _unexpected(*_):
    pytest.fail("Scorer invoked without a matching plan")


def _batch():
    return dict(target="batch", goal=register().example)


def test_demo_uses_native_screen_and_sealed_pairs(tmp_path):
    events: list[dict] = []
    report = DEMO.run(_context(tmp_path, events))
    result = report.to_dict()
    assert report.source == "ImprovementResult" and result["decision"] == "qualified"
    assert report.usage == DEMO.limits
    assert "rule lookups per message changed from 8 to 1" in report.summary
    assert report.approved == "Proposal only." and "unchanged" in report.active
    assert report.evidence["candidate"] == "Index rules by tag"
    criteria = report.evidence["criteria"]
    assert [c["pairs"] for c in criteria] == [3, 3]
    assert all(c["method"] == "paired-finite" for c in criteria)
    assert criteria[0]["baseline"] == 8 and criteria[0]["candidate"] == 1
    assert criteria[0]["effect"] == [7, 7]
    assert criteria[1]["candidate"] == 1 and criteria[1]["disposition"] == "passed"
    assert len(report.evidence["result_root"]) == 64
    hypotheses = [e for e in events if e["disposition"] == "proposed"]
    assert len(hypotheses) == 2
    rejected = next(e for e in events if e["disposition"] == "rejected")
    assert rejected["evidence"]["counterexamples"] == 3
    assert rejected["evidence"]["means"] == {"accuracy": 0.25, "cost": 0}
    assert [e["usage"]["evaluations"] for e in events if e["usage"]] == list(range(1, 19))
    assert [e["sample"]["value"] for e in events if e["sample"]][-2:] == [8, 1]
    assert "restock" not in json.dumps([result, events])


def test_example_explains_the_actual_unit_before_approving_work(tmp_path):
    host = Goals(tmp_path)
    unclear = host.preview(dict(goal="Make my app better."))
    assert not unclear["ready"] and "rule lookups" in unclear["questions"][0]
    assert "metric_id" not in str(unclear)
    stronger = host.preview(dict(goal=DEMO.objective.replace("98%", "99%")))
    assert not stronger["ready"] and "98%" in stronger["questions"][0]
    ready = host.preview(dict(goal=DEMO.objective))
    assert ready["measurements"] == ["8 rule lookups per message", "100% accuracy at baseline"]
    assert len([c for c in ready["constraints"] if "98%" in c]) == 1
    assert not list(tmp_path.iterdir())


def test_preview_keeps_a_small_effect_and_a_precise_constraint(tmp_path):
    target = register()
    ctx = target.observe()
    metric = replace(ctx.metrics[0], minimum_effect=0.000000123456781)
    guard = replace(ctx.guardrails[0], allowed_regression=0.123456789)
    edited = replace(ctx, metrics=(metric,), guardrails=(guard,))
    host = Goals(tmp_path, targets=(replace(target, observe=lambda: edited),))
    assert not host.preview(_batch())["ready"]  # The suggested goal forbids all regressions.
    view = host.preview(dict(target="batch", goal="Reduce time."))
    assert view["ready"] and "1.23456781e-07" in view["objective"]
    assert "0.123456789" in str(view["constraints"])


def test_preview_clarifies_missing_authority_without_scoring(tmp_path):
    host = Goals(tmp_path, targets=(replace(register(), measure=_unexpected),))
    valid = host.preview(_batch())
    assert valid["ready"] and valid["mode"] == "live"
    assert valid["limits"]["model_calls"] == valid["limits"]["tokens"] == 0
    assert "time" in valid["objective"] and "memory_requirements" in str(valid["constraints"])
    assert len(valid["measurements"]) == len(valid["alternatives"]) == 2
    for override in (
        {"target": ""},
        {"target": "other"},
        {"goal": ""},
        {"goal": "Deploy this"},
        {"goal": "Reduce time for private-transaction-123"},
        {"reflect": True},
        {"max_units": True},
        {"max_units": 14},
        {"max_units": 16},
        {"root": "invented"},
        {"factory": "arbitrary:code"},
        {"path": str(tmp_path)},
        {"apply": True},
    ):
        response = host.preview({**_batch(), **override})
        assert not response["ready"] and response["questions"] and not response["root"], override
        assert "private-transaction" not in str(response) and str(tmp_path) not in str(response)
    assert not list(tmp_path.iterdir())


def test_factory_runs_live_and_protects_fresh_cases_on_reopen(tmp_path):
    host = Goals(tmp_path, factory="examples.observatory_batch:register")
    request = _live(host, _batch())
    events: list[dict] = []
    result = host.run(request, _context(tmp_path, events))
    metrics = result.evidence["criteria"]
    assert result.usage["compute_units"] == result.usage["evaluations"] == 15
    assert result.decision == "qualified" and metrics[0]["baseline"] == 19
    assert metrics[0]["candidate"] == pytest.approx(41 / 3)
    assert metrics[1]["candidate"] == metrics[1]["baseline"] == 8
    assert result.evidence["candidate"] == "Pack jobs into bounded waves"
    assert (tmp_path / "goals" / "profiles").is_dir() and not (tmp_path / "first").exists()
    assert not any(
        word in json.dumps([events, result.to_dict()])
        for word in ("inventory", "delivery", "fulfilment")
    )
    reopened = Goals(tmp_path, targets=(register(),))
    blocked = reopened.preview(_batch())
    assert not blocked["ready"] and "fresh" in blocked["questions"][0]
    with pytest.raises(ValueError, match="fresh"):
        reopened.run(request, _context(tmp_path, [], name="new"))


def test_held_out_regression_is_never_approved(tmp_path):
    target = register()

    def adversarial(config, case):
        values = dict(target.measure(config, case))
        if case in target.qualification and config["mode"] == "waves":
            values["memory_requirements"] += 1
        return values

    host = Goals(tmp_path, targets=(replace(target, measure=adversarial, scorer_id="drift-v1"),))
    result = host.run(_live(host, _batch()), _context(tmp_path, []))
    assert result.evidence["disposition"] == "no-useful-improvement"
    checks = result.evidence["criteria"]
    assert checks[0]["disposition"] == "passed" and checks[1]["disposition"] != "passed"
    assert checks[1]["candidate"] == 9 and checks[1]["effect"] == [-1, -1]
    assert result.decision == "hold" and "unchanged" in result.active


def test_mismatched_approval_stops_before_a_callback(tmp_path):
    target = replace(register(), measure=_unexpected)
    host = Goals(tmp_path, targets=(target,))
    request = _live(host, _batch())
    for tampered in (dict(root=""), dict(root="f" * 64), dict(goal="Reduce time")):
        with pytest.raises(ValueError):
            host.run({**request, **tampered}, _context(tmp_path, []))
    for modified in (
        replace(target, scorer_id="other"),
        replace(target, qualification=tuple(reversed(target.qualification))),
        replace(
            target, observe=lambda: replace(target.observe(), facts={"input_version": "changed"})
        ),
    ):
        with pytest.raises(ValueError, match="changed"):
            Goals(tmp_path, targets=(modified,)).run(request, _context(tmp_path, []))
    assert not list(tmp_path.iterdir())


def test_missing_observer_and_overlapping_families_are_redacted(tmp_path):
    def fail():
        raise IntakeNeedsInformation("/operator-private/missing.csv")

    target = register()
    invalid = replace(target, observe=fail)
    answer = Goals(tmp_path, targets=(invalid,)).preview(_batch())
    assert "refresh" in str(answer["questions"]) and "operator-private" not in str(answer)
    copied = LearningCase("new-case", {"source": "orders", "jobs": [(1, 1)]})
    overlap = replace(target, qualification=(copied, *target.qualification[1:]))
    bad = Goals(tmp_path, targets=(overlap,)).preview(_batch())
    assert not bad["ready"] and "disjoint" in str(bad["questions"])


def test_drift_stops_measurements_and_preserves_earlier_costs(tmp_path):
    calls: list[int] = []
    target = register()

    def observe():
        return replace(target.observe(), facts={"state": "changed"} if calls else {})

    def score(config, case):
        calls.append(1)
        return target.measure(config, case)

    host = Goals(tmp_path, targets=(replace(target, observe=observe, measure=score),))
    result = host.run(_live(host, _batch()), _context(tmp_path, []))
    assert result.decision == "hold" and result.source == "ActionResult"
    assert len(calls) == 1 and result.usage["evaluations"] == 2
    assert "changed" in result.summary


def test_cancellation_retires_exposed_holdout_and_prevents_another_call(tmp_path):
    class Cancel(BaseException):
        pass

    events: list[dict] = []
    calls: list[int] = []
    target = register()

    def score(config, case):
        calls.append(1)
        return target.measure(config, case)

    def stop():
        if calls:
            raise Cancel

    host = Goals(tmp_path, targets=(replace(target, measure=score),))
    with pytest.raises(Cancel):
        host.run(_live(host, _batch()), _context(tmp_path, events, check=stop))
    assert len(calls) == 1 and events[-1]["usage"]["evaluations"] == 1
    assert not Goals(tmp_path, targets=(target,)).preview(_batch())["ready"]


def test_two_launches_share_one_atomic_reservation_even_on_failure(tmp_path):
    calls: list[int] = []
    ready = Barrier(2)

    def score(*_):
        calls.append(1)
        raise RuntimeError("private host diagnostic")

    target = replace(register(), measure=score)
    host = Goals(tmp_path, targets=(target,))
    request = _live(host, _batch())

    def start(run_id):
        events: list[dict] = []

        def emit(event):
            events.append(event)
            if event["title"] == "Remeasure the registered baseline":
                ready.wait(timeout=10)

        try:
            result = host.run(request, Context(run_id, tmp_path / run_id, emit, lambda: None))
        except IntakeNeedsInformation:
            return "blocked"
        assert result.usage["evaluations"] == 1
        assert "private host diagnostic" not in json.dumps([result.to_dict(), events])
        return result.decision

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(start, ["one", "two"])) == ["blocked", "hold"]
    assert calls == [1]
