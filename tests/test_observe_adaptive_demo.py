"""Real adaptive passes, independent SQLite counts and host authority after restart."""

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from librsi import LocalLearningStore
from librsi.observatory import _adaptive_demo as demo
from librsi.observatory.contracts import Context, Document
from librsi.observatory.supervisor import Cancelled


@pytest.mark.slow
@pytest.mark.parametrize("mode", ["verified", "rolled-back", "activation-disabled"])
def test_writer_learns_from_failures_without_conflating_review_and_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    traces: list[list[str]] = []

    def connect(database: str) -> sqlite3.Connection:
        assert database == ":memory:"
        db = sqlite3.connect(database)
        traces.append([])
        db.set_trace_callback(traces[-1].append)
        return db

    monkeypatch.setattr(demo, "sqlite3", SimpleNamespace(connect=connect))
    events: list[Document] = []
    ctx = Context("adaptive", tmp_path, events.append, lambda: None)
    disabled = mode == "activation-disabled"
    rollback = mode == "rolled-back"
    if disabled:
        # Alter training gaps independently of the policy's six ms cutoff.
        monkeypatch.setattr(
            demo,
            "_TRAIN",
            (
                demo._case("other-a", 0, 2, 4, 30, 32, 35, 60, 62, 80, 82),
                demo._case("other-b", 0, 1, 3, 5, 41, 43, 60, 62, 64, 90),
            ),
        )
        result = demo.run(ctx, activate=False)
    elif rollback:
        # Identical training and review. Sparse arrivals defeat batching after application.
        result = demo.run(
            ctx,
            verification=(
                demo._case("sparse-a", *range(0, 100, 10)),
                demo._case("sparse-b", *range(0, 110, 11)),
            ),
        )
    else:
        result = demo.DEMO.run(ctx)

    assert result.decision == mode
    assert result.evidence["review"] == "accepted"
    assert result.approved == (
        "No application approval" if disabled else "Scratch application approved"
    )
    assert result.usage["reviews"] == 1
    assert result.usage["proposer_calls"] == 3
    assert result.usage["model_calls"] == result.usage["tokens"] == result.usage["cost_usd"] == 0
    assert result.usage["evaluations"] == len(traces) == (24 if disabled else 28)
    assert result.usage["sqlite_commits"] == sum(t.count("COMMIT") for t in traces)
    assert all(sum(q.startswith("INSERT INTO events") for q in t) == 10 for t in traces)
    for key, value in result.usage.items():
        totals = [e["usage"][key] for e in events if e["usage"]]
        assert totals == sorted(totals) and totals[-1] == value <= demo.DEMO.limits[key]

    data = [event["evidence"] for event in events]

    def stage(name: str) -> list[Document]:
        return [d for d in data if d.get("stage") == name]

    first, second = [e["evidence"]["decision"] for e in events if e["kind"] == "decision"]
    assert first["reason"] == "no-useful-improvement" and not first["active_changed"]
    assert not first["reflected"] and second["reflected"]
    assert first["input_root"] == stage("inputs")[1]["predecessor_input"]
    assert first["after_root"] == second["baseline_root"]
    assert second["activation_requested"] is not disabled
    assert second["active_changed"] is (mode == "verified")
    assert second["rolled_back"] is rollback
    for number in (1, 2):
        steps = [d["native_step"] for d in data if d.get("pass_number") == number]
        assert steps == list(range(1, len(steps) + 1))
    initial, retry = stage("hypothesis-generation")
    assert not initial["uses_reflection"] and retry["uses_reflection"]
    assert initial["configurations"] == [{"rows": 10, "timer": 0}, {"rows": 5, "timer": 0}]
    assert [c["timer"] for c in retry["configurations"]] == [1, 5 if disabled else 6]
    assert stage("reflection")[0]["result_root"]
    assert [
        d["decision"]
        for d in stage("training")
        if d["pass_number"] == 1 and d["role"] == "guardrail"
    ] == ["failed", "failed"]
    opening, retried = stage("investigation")
    assert [item["support"] for item in opening["hypotheses"]] == [2, 2]
    retired, supported = retried["hypotheses"]
    assert retired["status"] == "retired" and retired["retired_reason"] == "experiment-budget"
    assert retired["policy_score"] == pytest.approx(0.7)
    assert (retired["neutral"], retired["support"], retired["counterexamples"]) == (1, 1, 0)
    assert supported["status"] == "supported" and supported["observations"] == 2
    assert supported["policy_score"] == pytest.approx(0.9)
    assert stage("selection")[0]["selected"] == []
    assert stage("selection")[0]["basis"] == "none-accepted"
    assert all(
        not item["eligible"] and item["rank"] is None for item in stage("selection")[0]["rankings"]
    )
    assert stage("selection")[1]["rankings"] == [{"ordinal": 2, "eligible": True, "rank": 1}]
    assert stage("selection")[1]["selected"] == [retry["candidate_roots"][1]]
    assert all(d["verification_mode"] == "disjoint" for d in stage("inputs"))
    assert stage("historical") and stage("forward-shadow")
    assert all(d["decision"] == "passed" for d in stage("forward-shadow"))
    assert stage("governance")[0]["approval_root"] == result.evidence["approval_root"]
    assert bool(result.evidence["approval_root"]) is not disabled
    if disabled:
        assert not stage("application") and not stage("verification")
    else:
        assert stage("application")[0]["applied_root"] == retry["candidate_roots"][1]
        assert stage("verification")[0]["candidate"] == (10 if rollback else 3)
        assert stage("verification")[1]["candidate"] == 0
        assert bool(stage("effect")[0]["rollback_root"]) is rollback
        assert second["verification"] == ("rejected" if rollback else "verified")
        assert result.usage["sqlite_commits"] == (203 if rollback else 182)

    assert result.evidence["control"] == {"commits": 10, "late": 0}
    active = mode == "verified"
    assert result.evidence["ordinary"] == {"commits": 3 if active else 10, "late": 0}
    with LocalLearningStore(tmp_path / "writer", profile_id="scratch-writer") as saved:
        assert saved.pending_pass is None
        assert saved.active.state == ({"rows": 10, "timer": 6} if active else demo._BASE)
        assert saved.active.root == result.evidence["active_root"] == second["after_root"]
        assert saved.feedback(demo._NEXT.case_id)[0].root == result.evidence["ordinary_root"]
        for key, record, field in (
            ("rows", first, "first_result_root"),
            ("timers", second, "result_root"),
        ):
            native = saved.cached(key, "result")
            assert (
                native is not None
                and native.root == result.evidence[field] == record["result_root"]
            )
    body = json.dumps((events, result.to_dict()), allow_nan=False)
    for private in (str(tmp_path), "scratch-writer", '"times"', "native-", "sparse-a", "other-b"):
        assert private not in body
    assert {e["sample"]["metric"] for e in events if e["sample"]} == {"SQLite commits", "Late rows"}


def test_cancel_preserves_confirmed_cost_and_prevents_more_work(tmp_path: Path) -> None:
    events: list[Document] = []

    def stop_after_feedback() -> None:
        if events and events[-1]["usage"].get("evaluations") == 2:
            raise Cancelled

    with pytest.raises(Cancelled):
        demo.DEMO.run(Context("adaptive", tmp_path, events.append, stop_after_feedback))
    assert events[-1]["usage"]["sqlite_commits"] == 20
    assert events[-1]["usage"]["proposer_calls"] == 0
    assert not any(e["kind"] == "decision" for e in events)


def test_never_reuse_a_profile_or_relabel_a_held_out_stream(tmp_path: Path) -> None:
    ctx = Context("adaptive", tmp_path, lambda event: None, lambda: None)
    duplicate = demo._case("new-name", *demo._NEXT.payload["times"])
    with pytest.raises(ValueError, match="separate streams"):
        demo.run(ctx, verification=(duplicate, demo._RETRY_VERIFY[0]))
    existing = tmp_path / "writer"
    existing.mkdir()
    with pytest.raises(FileExistsError):
        demo.DEMO.run(ctx)
    assert list(existing.iterdir()) == []


@pytest.mark.slow
def test_demo_playback_cannot_change_an_application_or_repeat_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from librsi.observatory import Observatory

    with Observatory(tmp_path) as observer:
        key = observer.submit(demo.DEMO, submission="writer", mode="demo")
        record = observer.wait(key, timeout=90)
        assert record["state"] == "completed"
        assert observer.history(mode="live") == []
        assert not list((tmp_path / "demo").glob("work-*"))
        assert observer.submit(demo.DEMO, submission="writer", mode="demo") == key

    def no_work(*args: object, **kwargs: object) -> None:
        pytest.fail("Reading the timeline must never dispatch work")

    monkeypatch.setattr(demo._Writer, "evaluate", no_work)
    decisions = [e for e in record["events"] if e["kind"] == "decision"]
    assert [e["disposition"] for e in decisions] == ["no-useful-improvement", "verified"]
    with Observatory(tmp_path, readonly=True) as replay:
        first = replay.read(key, through=decisions[0]["seq"])
        assert first.get("outcome") is None
        assert first["events"][-1] == decisions[0]
        assert first["usage"]["evaluations"] == 8
        assert record["outcome"]["evidence"]["result_root"] not in json.dumps(first)
        assert replay.read(key)["outcome"] == record["outcome"]
        from librsi.observatory.reports import report

        initial = report(first)
        latest = report(record)
        assert (
            "Screen  basis none-accepted" in initial and "Screen  basis sole-leader" not in initial
        )
        assert "Approval root" not in initial and "Approval root" in latest
        assert "Screen  basis sole-leader" in latest and "Pass  sequence 2" in latest
        assert "active changed no" in initial and "active changed yes" in latest
        assert "retired reason experiment-budget" not in initial
        assert "retired reason experiment-budget · policy score 0.7" in latest
