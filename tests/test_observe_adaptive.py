"""Use native adaptive passes. No invented traces or network calls."""

import json
from dataclasses import replace

import pytest

from librsi import LocalLearningStore, TaskMeasurement
from librsi.observatory import Observatory
from librsi.observatory.journal import Conflict
from librsi.observatory.native import Native
from librsi.observatory.reports import report
from librsi.observatory.service import Service
from librsi.providers.connections import Completion

from .test_adaptive_loop import SHADOW, TRAIN, Ideas, Reviewer, case, loop
from .test_learning_followup import (
    FRESH,
    failed,
)
from .test_learning_model_receipts import (
    _ACCOUNT,
    _MODEL,
    _PROPOSAL,
    _completion,
    _session,
)
from .test_learning_objectives import POLICY, VERIFY, VectorAdapter
from .test_learning_objectives import engine as vector_loop
from .test_observe_native import _files

_PRIVATE = "private-workspace-marker"


def _keys(native):
    index = native.view()
    assert not index["issues"]
    assert _PRIVATE not in json.dumps(index)
    return [r["id"] for r in index["journals"] if r["kind"] == "learning"]


def _public(data):
    body = json.dumps(data, allow_nan=False)
    for term in (
        _PRIVATE,
        _ACCOUNT,
        _MODEL,
        "reviewer-v1",
        "offsets",
        "task-a",
        "shadow-b",
        "Reduce idea error",
        "private-provider",
    ):
        assert term not in body
    return body


def _pass(path, *, activate=True, reject=False, verification=None, compress=True):
    with LocalLearningStore(
        path,
        profile_id=_PRIVATE,
        initial_configuration={"offsets": [1]},
        compress=compress,
        indexed=compress,
    ) as owner:
        engine = loop(owner, reviewer=Reviewer(reject=reject))
        for example in TRAIN:
            engine.run_task(example)
        result = engine.learn(
            _PRIVATE, shadow_cases=SHADOW, verification_cases=verification, activate=activate
        )
        (attempt,) = engine.history()
        assert result and attempt.result == result
        return attempt


def _decision(view):
    return view["events"][-1]["evidence"]["decision"]


def _screen(view):
    (event,) = (e for e in view["events"] if e["evidence"].get("stage") == "selection")
    return event


@pytest.mark.slow
@pytest.mark.parametrize(
    "order,equal,basis,winner",
    [
        ((), False, "unresolved", None),
        (("cost", "quality"), False, "priorities", 2),
        (("cost", "quality"), True, "priority-tie", None),
    ],
)
def test_training_front_is_distinct_from_nomination_and_handoff(
    tmp_path, monkeypatch, order, equal, basis, winner
):
    if equal:
        evaluate = VectorAdapter.evaluate

        def tie(self, configuration, case):
            if tuple(configuration["offsets"]) == (4,):
                configuration = {"offsets": [3, 4]}
            return evaluate(self, configuration, case)

        monkeypatch.setattr(VectorAdapter, "evaluate", tie)
    with LocalLearningStore(
        tmp_path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}
    ) as store:
        engine = vector_loop(store, replace(POLICY, objective_priorities=order))
        for example in TRAIN:
            engine.run_task(example)
        result = engine.learn(
            _PRIVATE, shadow_cases=SHADOW, verification_cases=VERIFY, activate=True
        )
        screen = store.cached(_PRIVATE, "screening")
        assert screen.disposition == "pareto"
        handoff = result.native.request.improvement.handoff if winner else result.native.handoff
        assert result.disposition == ("rolled-back" if winner else "pareto")
    native = Native(tmp_path)
    (key,) = _keys(native)
    view = native.read(key)
    body = _public(view)
    event = _screen(view)
    evidence = event["evidence"]
    assert {r["ordinal"] for r in evidence["rankings"] if r["eligible"] and r["rank"] == 1} == {
        1,
        2,
    }
    assert evidence["basis"] == basis and evidence["winner"] == winner
    assert evidence["objective_order"] == ([2, 1] if order else [])
    assert evidence["screen_root"] == screen.root and evidence["handoff_root"] == handoff.root
    assert len(evidence["selected"]) == (1 if winner else 2)
    assert set(evidence["selected"]) == {
        a.batch.candidate.snapshot.root
        for a in handoff.selection.assessments
        if a.candidate_ref in handoff.selection.selected
    }
    if winner:
        assert _decision(view)["after_root"] not in evidence["selected"]
    elif order:
        assert "still left a tie" in event["detail"]
    else:
        assert "supplied no objective priority order" in event["detail"]
    for private in (
        '"quality"',
        '"cost"',
        '"coverage"',
        "Generate ideas",
        *[r.root for r in screen.selected],
    ):
        assert private not in body
    earlier = _public(native.read(key, through=event["seq"] - 1))
    assert all(
        term not in earlier for term in ("rankings", "objective_order", screen.root, handoff.root)
    )
    shown = native.read(key, through=event["seq"])
    assert shown["events"][-1] == event and result.native.root not in _public(shown)


@pytest.mark.slow
def test_tied_single_objective_has_a_stable_nominee_before_any_handoff(tmp_path, monkeypatch):
    class Tied(Ideas):
        def evaluate(self, configuration, case):
            return TaskMeasurement({}, 2 if tuple(configuration["offsets"]) == (1,) else 0)

    with LocalLearningStore(
        tmp_path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}
    ) as store:
        engine = loop(store, adapter=Tied())
        for example in TRAIN:
            engine.run_task(example)
        original = store.remember

        def stop_after_screen(pass_id, key, record):
            original(pass_id, key, record)
            if key == "screening":
                raise KeyboardInterrupt

        monkeypatch.setattr(store, "remember", stop_after_screen)
        with pytest.raises(KeyboardInterrupt):
            engine.learn(_PRIVATE, shadow_cases=SHADOW)
        screen = store.cached(_PRIVATE, "screening")
        native = Native(tmp_path)
        (key,) = _keys(native)
        view = native.read(key)
        entry = _screen(view)
        data = entry["evidence"]
        roots = next(
            e["evidence"]["candidate_roots"]
            for e in view["events"]
            if e["evidence"].get("candidate_roots")
        )
        best = min(screen.assessments, key=lambda a: a.candidate_ref.root)
        assert data["basis"] == "stable-tie" and "no measured advantage" in entry["detail"]
        assert data["winner"] == roots.index(best.batch.candidate.snapshot.root) + 1
        assert (
            _decision(view)["pending"] and data["handoff_root"] is None and data["selected"] == []
        )
        monkeypatch.setattr(store, "remember", original)
        engine.learn(_PRIVATE, shadow_cases=SHADOW)
        completed = _screen(native.read(key))["evidence"]
        assert completed["winner"] == data["winner"]
        assert completed["selected"] == [best.batch.candidate.snapshot.root]
        assert completed["handoff_root"]


@pytest.mark.slow
def test_verified_receipts_match_all_phases_without_writes_or_early_disclosure(
    tmp_path, monkeypatch
):
    path = tmp_path / "host"
    attempt = _pass(path)
    old = _files(path)
    watcher = Native(path)
    (key,) = _keys(watcher)
    with Observatory(tmp_path / "viewer", readonly=True) as user:
        service = Service(user, native=watcher)
        run = service.read(key)
        body = _public(run)
        decision = _decision(run)
        assert run["outcome"]["decision"] == decision["reason"] == attempt.disposition == "verified"
        assert run["outcome"]["active"].startswith(attempt.result.strategy_after.root[:12])
        assert decision["baseline_root"] == attempt.inputs.target_snapshot.root
        assert decision["result_root"] == attempt.result.native.root
        assert decision["after_root"] == attempt.result.strategy_after.root
        assert decision["active_changed"] and decision["historical_only"]
        assert decision["independent_review"] == "accepted"
        assert run["outcome"]["approved"] == "Application approval recorded"
        assert decision["repeated_cases"] == 2
        assert decision["reasoning_calls"] == 1 and decision["provider_attempts"] == 0
        assert "no model receipt" in run["limitation"] and "repeated 2 shadow" in report(run)
        assert run["usage"] == {"adapter_calls": 18}
        direct = service.read(key, through=1, include_count=True)
        assert direct.pop("event_count") == run["seq"]
        assert direct == service.read(key, through=1)
        assert direct["outcome"] is None and decision["result_root"] not in _public(direct)
        assert "no-supported-revision" not in body
        events = run["events"]
        selection = _screen(run)
        assert "1 revision reached" in selection["detail"]
        assert selection["evidence"]["basis"] == "sole-leader"
        assert selection["evidence"]["winner"] == 1
        assert {r["ordinal"]: r["rank"] for r in selection["evidence"]["rankings"]} == {1: 1, 2: 2}
        checks = [e["evidence"] for e in events if "threshold" in e["evidence"]]
        assert [row["stage"] for row in checks] == [
            "training",
            "training",
            "historical",
            "forward-shadow",
            "verification",
        ]
        winner = [row for row in checks if row["candidate_root"] == decision["after_root"]]
        for actual, expected in zip(winner, attempt.report()["criteria"], strict=True):
            for name in (
                "threshold",
                "effect_lower",
                "effect_upper",
                "candidate",
                "decision",
                "wins",
                "losses",
                "ties",
                "units",
            ):
                assert actual[name] == expected[name]
        assert (winner[-1]["baseline"], winner[-1]["candidate"]) == (4.5, 1.5)
        children = [e["evidence"]["child"]["journal"] for e in events if e["evidence"].get("child")]
        assert len(set(children)) == 5 and set(children) == {
            r["id"] for r in watcher.view()["journals"] if r["kind"] == "runtime"
        }

        # The historical reader caches only public aggregates. Callers cannot
        # inject into another prefix and no checked history needs a second decode.
        events[0]["title"] = _PRIVATE
        from librsi.observatory import _native_learning

        def unexpected(*args):
            pytest.fail("unmodified journal replayed again")

        monkeypatch.setattr(_native_learning, "learning", unexpected)
        for i in range(1, run["seq"]):
            prefix = service.read(key, through=i, revision=run["revision"])
            assert prefix["outcome"] is None
            assert prefix["usage"] == prefix["events"][-1]["usage"]
            assert "after_root" not in _public(prefix)
            assert decision["result_root"] not in report(prefix)
            assert not any("outcome" in e for e in prefix["events"])
        with pytest.raises(Conflict):
            service.read(key, revision="stale")
        assert watcher.read(key)["events"][0]["title"] != _PRIVATE
        monkeypatch.undo()
    reopened = Native(path)
    assert _keys(reopened) == [key]
    assert _decision(reopened.read(key)) == decision and _files(path) == old


@pytest.mark.slow
@pytest.mark.parametrize("code", ["rolled-back", "governance-rejected", "activation-disabled"])
def test_a_completed_child_cannot_report_adoption(tmp_path, code):
    path = tmp_path / "host"
    verification = (
        (case("separate-a", 50, 51), case("separate-b", 60, 61)) if code == "rolled-back" else None
    )
    attempt = _pass(
        path,
        activate=code != "activation-disabled",
        reject=code == "governance-rejected",
        verification=verification,
        compress=False,
    )
    watcher = Native(path)
    view = watcher.read(_keys(watcher)[0])
    _public(view)
    receipt = _decision(view)
    assert receipt["reason"] == code == attempt.disposition
    assert receipt["rolled_back"] == (code == "rolled-back")
    assert not receipt["active_changed"]
    assert receipt["baseline_root"] == receipt["after_root"]
    assert bool(view["approved"]) is (code == "rolled-back")
    if not verification:
        assert "No verification measurements are recorded" in view["limitation"]
        assert "pairs in both panels" not in view["limitation"]
    if code == "activation-disabled":
        assert "Review the shadow evidence" in view["next_step"]
        assert receipt["independent_review"] == "accepted"
        assert not any(e["evidence"].get("approval_root") for e in view["events"])
    assert any(e["evidence"].get("child", {}).get("status") == "completed" for e in view["events"])
    if verification:
        (applied,) = [
            e["evidence"]["applied_root"]
            for e in view["events"]
            if e["evidence"].get("stage") == "application"
        ]
        assert applied != receipt["after_root"] and receipt["repeated_cases"] == 0
        assert receipt["verification"] != "verified"
    elif code == "governance-rejected":
        assert receipt["independent_review"] == "rejected"
        assert receipt["verification"] is None


@pytest.mark.slow
def test_followup_links_frozen_predecessor_and_separates_scoped_model_debits(tmp_path):
    def generate(call):
        if call.request.kind == "reflection":
            return Completion(_PROPOSAL, tokens=19)
        if call.model == _MODEL:
            return Completion("invalid", tokens=17)
        return _completion(call)

    ledger, session = _session(tmp_path, generate, calls=3, escalate=True)
    with LocalLearningStore(
        tmp_path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}
    ) as owner:
        failed(owner, reflect_on_failure=True)
        engine = loop(owner, proposer=session, reflect_on_failure=True)
        engine.learn("0-first-in-lexical-order", follow_up_to="first", shadow_cases=FRESH)
        first, second = engine.history()
    old = _files(tmp_path)
    native = Native(tmp_path)
    by_sequence = {}
    for key in _keys(native):
        view = native.read(key)
        _public(view)
        by_sequence[_decision(view)["sequence"]] = view
    v1, v2 = by_sequence[1], by_sequence[2]
    assert _decision(v1)["reason"] == first.disposition == "failed"
    assert _decision(v2)["reason"] == second.disposition
    assert _decision(v2)["reflected"] and _decision(v2)["training_measurements"] == 6
    opening = v2["events"][0]["evidence"]
    assert opening["predecessor"] == v1["id"] and opening["predecessor_input"] == first.inputs.root
    assert opening["input_root"] == second.inputs.root
    routes = [e for e in v2["events"] if e["kind"] == "routing"]
    assert [e["evidence"]["role"] for e in routes] == ["reflection", "hypothesis-generation"]
    assert [len(e["evidence"]["attempts"]) for e in routes] == [1, 2]
    assert routes[0]["detail"].startswith("1 provider attempt.")
    assert routes[1]["detail"].startswith("2 provider attempts.")
    assert [e["usage"]["tokens"] for e in routes] == [19, 164]
    assert _decision(v2)["reasoning_calls"] == 2 and _decision(v2)["provider_attempts"] == 3
    for meter in ("tokens", "model_calls", "compute_units", "cost_usd"):
        assert v2["usage"][meter] == pytest.approx(ledger.usage[meter])
    assert any(e["evidence"].get("uses_reflection") for e in v2["events"])
    assert len(session.receipts) == 2 and _files(tmp_path) == old


def test_ambiguous_provider_charge_is_retained_but_never_declared_measured(tmp_path):
    def lost_response(call):
        raise RuntimeError(_PRIVATE)

    ledger, session = _session(tmp_path, lost_response)
    with LocalLearningStore(
        tmp_path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}
    ) as owner:
        engine = loop(owner, proposer=session)
        for example in TRAIN:
            engine.run_task(example)
        assert engine.learn(_PRIVATE, shadow_cases=SHADOW).disposition == "failed"
    native = Native(tmp_path)
    view = native.read(_keys(native)[0])
    _public(view)
    (bill,) = [e["evidence"] for e in view["events"] if e["kind"] == "routing"]
    assert view["usage"]["tokens"] == ledger.usage["tokens"] > 0
    assert _decision(view)["unknown_charges"] == 1
    assert bill["attempts"][0]["status"] == "unconfirmed"
    assert bill["attempts"][0]["cost_source"] == "unknown"
    assert _decision(view)["hypotheses"] == 0
    # The saved result is not a receipt that a useful solution was found.
    assert _decision(view)["reason"] == "failed"


def test_terminal_write_does_not_acknowledge_a_pending_pass(tmp_path, monkeypatch):
    native = Native(tmp_path)
    with LocalLearningStore(
        tmp_path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}
    ) as store:
        finish = store.finish_pass

        def stop(key, result):
            store.remember(key, "result", result)
            raise KeyboardInterrupt

        monkeypatch.setattr(store, "finish_pass", stop)
        with pytest.raises(KeyboardInterrupt):
            failed(store)
        (key,) = _keys(native)
        pending = native.read(key)
        assert pending["state"] == "waiting" and pending["active"] == ""
        assert _decision(pending)["after_root"] is None and _decision(pending)["pending"]
        result = store.cached("first", "result")
        assert result
        finish("first", result)
    closed = native.read(key)
    assert _decision(closed)["reason"] == "failed" and not _decision(closed)["pending"]
    assert closed["revision"] != pending["revision"]


def test_mutation_alias_substitution_and_changed_source_never_publish_cached_pass(
    tmp_path, monkeypatch
):
    path = tmp_path / "host"
    with LocalLearningStore(
        path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}
    ) as store:
        failed(store)
    native = Native(path)
    (key,) = _keys(native)
    saved = native.read(key)
    profile = path / "profile.json"
    state = json.loads(profile.read_bytes())
    records = state["passes"]["first"]["records"]
    action = next(k for k in records if k.startswith("action:"))
    artifact = path / "artifacts" / records[action]["data"]["artifact_id"]
    content = artifact.read_bytes()
    artifact.write_bytes(content.replace(b"private-provider", b"changed-provider"))
    assert artifact.read_bytes() != content
    with pytest.raises(ValueError, match="unavailable") as error:
        native.read(key)
    assert _PRIVATE not in str(error.value)
    artifact.write_bytes(content)
    assert native.read(key) == saved
    outside = tmp_path / "outside"
    outside.write_bytes(content)
    artifact.unlink()
    artifact.symlink_to(outside)
    with pytest.raises(ValueError, match="unavailable"):
        native.read(key)
    artifact.unlink()
    artifact.write_bytes(content)
    pristine = profile.read_bytes()
    records["result"] = records[action]
    profile.write_text(json.dumps(state))
    with pytest.raises(ValueError, match="unavailable"):
        native.read(key)
    profile.write_bytes(pristine)

    from librsi.observatory import _native_learning

    original = _native_learning.learning

    def competing(*args):
        result = original(*args)
        profile.write_bytes(pristine)
        return result

    monkeypatch.setattr(_native_learning, "learning", competing)
    with pytest.raises(ValueError, match="unavailable"):
        Native(path).read(key)


def test_callback_failure_has_no_invented_score_or_private_diagnostics(tmp_path):
    from .test_adaptive_loop import Ideas
    from .test_learning_history import Unproductive

    class Broken(Ideas):
        def evaluate(self, configuration, case):
            if configuration["offsets"][0] < 0:
                raise RuntimeError(_PRIVATE)
            return super().evaluate(configuration, case)

    with LocalLearningStore(
        tmp_path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}
    ) as store:
        engine = loop(store, adapter=Broken(), proposer=Unproductive())
        for item in TRAIN:
            engine.run_task(item)
        engine.learn("fault", shadow_cases=SHADOW)
        (row,) = engine.history()
    native = Native(tmp_path)
    view = native.read(_keys(native)[0])
    _public(view)
    assert _decision(view)["reason"] == row.disposition
    assert _decision(view)["training_failures"] > 0
    missing = [e for e in view["events"] if e["evidence"].get("failed")]
    assert missing and all(e["sample"] is None and e["evidence"]["mean"] is None for e in missing)


def test_only_operator_approved_labels_for_visible_roots_and_handles(tmp_path):
    with LocalLearningStore(
        tmp_path, profile_id=_PRIVATE, initial_configuration={"offsets": [1]}
    ) as owner:
        engine = failed(owner)
        (attempt,) = engine.history()
    native = Native(tmp_path)
    (key,) = _keys(native)
    original = native.read(key)
    later = next(
        e["evidence"]["action_status"]
        for e in original["events"]
        if "action_status" in e["evidence"]
    )
    assert later == "failed"
    labels = {
        key: "Search quality",
        attempt.inputs.root: "Reduce answer error",
        attempt.inputs.target_snapshot.root: "Original ranker",
        attempt.result.native.root: "Should remain absent at step one",
    }
    approved = Native(tmp_path, labels=labels)
    labels[key] = _PRIVATE
    first = approved.read(key, through=1)
    assert first["title"] == "Search quality"
    assert first["events"][0]["captions"] == {
        "input": "Reduce answer error",
        "baseline": "Original ranker",
    }
    assert "Should remain absent" not in _public(first)
    assert first["revision"] != original["revision"]
    assert original["events"][0].get("captions") is None
    for wrong in ({"path": "oops"}, {key: "\0"}, {key: "x" * 161}):
        with pytest.raises(ValueError):
            Native(tmp_path, labels=wrong)
