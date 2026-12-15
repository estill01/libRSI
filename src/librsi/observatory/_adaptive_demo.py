"""A disposable event writer learns when to commit. The existing AdaptiveLoop owns all gates."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from contextlib import closing, suppress
from itertools import combinations
from typing import Any

from .. import (
    Action,
    ActionResult,
    AdaptiveLoop,
    CandidateReview,
    LearningCase,
    LearningPolicy,
    LearningResult,
    LocalLearningStore,
    Metric,
    ReasoningRequest,
    ReasoningResult,
    TaskMeasurement,
    make_review_result,
    review_command_from_action,
)
from .contracts import Context, Demo, Document, Outcome, require
from .native import Native

_MAX_WAIT = 6
_BASE = {"rows": 1, "timer": 0}
_POLICY = LearningPolicy(
    objective="Reduce SQLite commits per stream without increasing late writes",
    metric=Metric(metric_id="commits", direction="decrease", unit="transactions"),
    minimum_effect=1,
    guardrails=(
        (Metric(metric_id="late", direction="decrease", role="guardrail", unit="rows"), 0),
    ),
    max_candidates=2,
    max_cases=2,
    max_feedback=2,
    history_limit=1,
    reflect_on_failure=True,
    max_followups=1,
    change_class="resource-allocation",
)


def _case(key: str, *times: int) -> LearningCase:
    return LearningCase(key, {"times": times})


_TRAIN = (
    _case("a", 0, 2, 4, 30, 32, 34, 36, 70, 72, 74),
    _case("b", 0, 1, 3, 5, 41, 43, 60, 62, 64, 66),
)
_SHADOW = (
    _case("c", 0, 2, 4, 6, 31, 33, 35, 60, 62, 64),
    _case("d", 0, 1, 30, 31, 33, 35, 59, 60, 62, 64),
)
_VERIFY = (
    _case("e", 0, 1, 3, 40, 42, 44, 46, 60, 61, 62),
    _case("f", 0, 2, 4, 6, 15, 17, 18, 20, 92, 94),
)
_RETRY_SHADOW = (
    _case("g", 0, 2, 3, 5, 21, 23, 25, 43, 45, 47),
    _case("h", 0, 2, 4, 31, 33, 35, 68, 70, 72, 74),
)
_RETRY_VERIFY = (
    _case("i", 0, 3, 6, 28, 29, 30, 33, 63, 64, 66),
    _case("j", 0, 1, 2, 3, 52, 53, 56, 58, 75, 78),
)
_NEXT = _case("k", 0, 1, 3, 26, 29, 32, 42, 44, 46, 48)


class _Writer:
    adapter_id = "demo-event-writer-v1"

    def __init__(self, ctx: Context):
        self.ctx = ctx
        self.usage = dict.fromkeys(DEMO.limits, 0)

    def validate_configuration(self, configuration: Mapping[str, Any]) -> None:
        require(
            set(configuration) == {"rows", "timer"}
            and all(type(v) is int for v in configuration.values())
            and 1 <= configuration["rows"] <= 10
            and 0 <= configuration["timer"] <= _MAX_WAIT,
            "Invalid write policy",
        )

    def evaluate(self, configuration: Mapping[str, Any], case: LearningCase) -> TaskMeasurement:
        self.validate_configuration(configuration)
        self.ctx.checkpoint()
        require(self.usage["evaluations"] < DEMO.limits["evaluations"], "Evaluation limit")
        times = case.payload["times"]
        require(
            1 <= len(times) <= 10
            and all(type(t) is int and 0 <= t < 1_000 for t in times)
            and tuple(sorted(set(times))) == tuple(times),
            "Invalid stream",
        )
        size, timer = configuration["rows"], configuration["timer"]
        self.usage["evaluations"] += 1
        commits = self.usage["sqlite_commits"]
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute(
                "CREATE TABLE events (id INTEGER PRIMARY KEY, arrival INTEGER, saved INTEGER)"
            )
            pending: list[int] = []

            def flush(tick: int) -> None:
                with db:
                    db.executemany(
                        "INSERT INTO events(arrival, saved) VALUES (?, ?)",
                        [(t, tick) for t in pending],
                    )
                self.usage["sqlite_commits"] += 1
                pending.clear()

            for tick in times:
                if pending and timer and pending[0] + timer < tick:
                    flush(pending[0] + timer)
                pending.append(tick)
                if len(pending) == size:
                    flush(tick)
            if pending:
                flush(times[-1])  # The host closes each stream.
            rows = db.execute("SELECT arrival, saved - arrival FROM events ORDER BY id").fetchall()
        require(tuple(row[0] for row in rows) == tuple(times), "Writes lost or reordered")
        waits = [row[1] for row in rows]
        n = self.usage["sqlite_commits"] - commits
        return TaskMeasurement(
            {"rows": len(rows), "max_wait": max(waits)},
            {"commits": n, "late": sum(w > _MAX_WAIT for w in waits)},
        )


class _Proposer:
    def __init__(self, writer: _Writer):
        self.writer = writer
        self.ideas: list[Document] = []
        self.reflection: ReasoningResult | None = None
        self.proposal: ReasoningResult | None = None

    def respond(self, request: ReasoningRequest) -> ReasoningResult:
        self.writer.ctx.checkpoint()
        require(
            self.writer.usage["proposer_calls"] < DEMO.limits["proposer_calls"], "Proposal limit"
        )
        self.writer.usage["proposer_calls"] += 1
        inputs = request.context
        n = min(item["output"]["rows"] for item in inputs["feedback"])
        misses = [
            row
            for previous in inputs.get("history", ())
            for row in previous["trials"]
            if row["status"] == "measured" and row["value"]["late"] > 0
        ]
        if misses:
            longest = max(row["output"]["max_wait"] for row in misses)
            observation = (
                f"{len(misses)} training runs missed the {_MAX_WAIT} ms limit. "
                f"The longest simulated wait was {longest} ms. Row counts alone cannot limit waiting across gaps."
            )
            if request.kind == "reflection":
                self.reflection = ReasoningResult.propose(
                    request=request,
                    content={
                        "summary": "Try a timer as well as a row limit.",
                        "observations": [observation],
                        "open_questions": [
                            "Can a timer save commits without late writes on new streams?"
                        ],
                    },
                )
                return self.reflection
            require(inputs["reflection"]["observations"] == (observation,), "Missing reflection")
            # Derive both timers from failed training runs. No shadow or verification stream is available here.
            spans = {
                b - a
                for row in misses
                for a, b in combinations(row["case"]["times"], 2)
                if 0 < b - a <= _MAX_WAIT
            }
            require(len(spans) >= 2, "Two different observed time spans are required")
            self.ideas = [{"rows": n, "timer": window} for window in (min(spans), max(spans))]
        else:
            self.ideas = [{"rows": size, "timer": 0} for size in (n, n // 2)]
        self.proposal = ReasoningResult.propose(
            request=request,
            content={
                "hypotheses": [
                    {
                        "statement": f"Reduce transactions by batching {_describe(idea)}",
                        "causal_model": {"configuration": idea},
                        "predictions": [{"commits": "decrease"}],
                        "confidence": 0.5,
                    }
                    for idea in self.ideas
                ]
            },
        )
        return self.proposal


def _describe(idea: Mapping[str, Any]) -> str:
    if idea["rows"] == 1:
        return "one row per commit"
    return f"up to {idea['rows']} rows" + (
        f" or {idea['timer']} ms" if idea["timer"] else " without a timer"
    )


class _Reviewer:
    def __init__(self, writer: _Writer):
        self.writer = writer

    def review(self, action: Action) -> ActionResult:
        self.writer.ctx.checkpoint()
        require(self.writer.usage["reviews"] < DEMO.limits["reviews"], "Review limit")
        self.writer.usage["reviews"] += 1
        command = review_command_from_action(action)
        # A sampled stream cannot establish a worst-case wait. Require a hard timer too.
        timer = command.candidate.snapshot.state["timer"]
        passed = command.evaluation.disposition == "passed" and 0 < timer <= _MAX_WAIT
        return make_review_result(
            action=action,
            review=CandidateReview(
                review_id=f"{action.action_id}:review",
                reviewer_id="event-review-v1",
                candidate=command.candidate,
                experiment=command.experiment,
                evaluation=command.evaluation,
                disposition="accepted" if passed else "rejected",
                findings=("A passing evaluation and a bounded timer are both required.",),
                lineage=(command.candidate.ref, command.experiment.ref, command.evaluation.ref),
            ),
        )


def _engine(store: LocalLearningStore, writer: _Writer, proposer: _Proposer) -> AdaptiveLoop:
    return AdaptiveLoop(
        store,
        adapter=writer,
        proposer=proposer,
        proposer_id="arrival-window-v1",
        reviewer=_Reviewer(writer),
        reviewer_id="event-review-v1",
        policy=_POLICY,
    )


def _publish_pass(
    proposer: _Proposer,
    store: LocalLearningStore,
    watch: Native,
    seen: set[str],
    result: LearningResult,
    before: dict[str, int],
) -> Document:
    """Use the same validated history as ordinary hosts. Keep scratch handles private."""
    writer = proposer.writer
    writer.ctx.checkpoint()
    index = watch.view()
    require(not index["issues"], "Incomplete learning catalog")
    (handle,) = (
        j["id"] for j in index["journals"] if j["kind"] == "learning" and j["id"] not in seen
    )
    seen.add(handle)
    view = watch.read(handle)
    decision = view["events"][-1]["evidence"]["decision"]
    require(
        decision["result_root"] == result.native.root
        and decision["reason"] == result.disposition
        and decision["after_root"] == result.strategy_after.root == store.active.root
        and decision["provider_attempts"] == 0
        and decision["reasoning_calls"] == writer.usage["proposer_calls"] - before["proposer_calls"]
        and view["usage"]["adapter_calls"] == writer.usage["evaluations"] - before["evaluations"],
        "Native records disagree with the writer",
    )
    settings = {store.snapshot(c).root: c for c in [_BASE, *proposer.ideas]}
    approval_root = None
    for event in view["events"]:
        evidence = event["evidence"]
        evidence.pop("predecessor", None)
        if child := evidence.get("child"):
            child.pop("journal", None)
        evidence.update(
            pass_number=decision["sequence"], native_step=event["seq"], pass_usage=event["usage"]
        )
        stage = evidence.get("stage")
        title, detail, actor = event["title"], event["detail"], "AdaptiveLoop"
        sample = event["sample"]
        if stage == "reflection":
            actor = "Local proposer"
            reflection = proposer.reflection
            if reflection is None or reflection.root != evidence["result_root"]:
                raise ValueError("Missing reflection receipt")
            detail = reflection.content["observations"][0] + " " + reflection.content["summary"]
        elif stage == "hypothesis-generation":
            actor = "Local proposer"
            require(
                proposer.proposal and proposer.proposal.root == evidence["result_root"],
                "Missing proposal receipt",
            )
            ideas = [settings[root] for root in evidence["candidate_roots"]]
            evidence["configurations"] = ideas
            rationale = (
                "Try the shortest and longest spans within the deadline from failed training runs."
                if evidence["uses_reflection"]
                else "Try the smallest measured stream length and half of it."
            )
            detail = (
                rationale
                + " "
                + " ".join(f"Candidate {i} batches {_describe(c)}." for i, c in enumerate(ideas, 1))
            )
        elif stage == "investigation":
            detail = (
                " ".join(
                    f"Candidate {h['ordinal']} was {h['status']}." for h in evidence["hypotheses"]
                )
                + " Each candidate still needs to clear both the savings target and the deadline check."
            )
        elif stage == "selection":
            selected = [_describe(settings[root]) for root in evidence["selected"]]
            detail = (
                f"Check {', '.join(selected)} on the training cases and fresh shadow streams before approval."
                if selected
                else "Neither candidate cleared all requirements. Keep one commit per arrival."
            )
        elif stage == "governance":
            actor = "Local rule-based reviewer"
            approval_root = evidence["approval_root"]
            detail = "Review requires a passing shadow check and a timer no longer than 6 ms. " + (
                "The host approved a temporary change. The next receipt shows whether it took effect."
                if approval_root
                else "The host issued no application approval."
            )
        elif stage == "training-scores":
            setting = _describe(settings[evidence["strategy_root"]])
            detail = f"The writer batches {setting}. " + detail
            if sample:
                sample["label"] = setting
        elif "candidate_root" in evidence and evidence.get("role") == "guardrail":
            detail = (
                f"Late rows per stream went from {evidence['baseline']:g} to {evidence['candidate']:g}. "
                "No increase is allowed."
            )
        if evidence.get("ordinal") and evidence.get("candidate_root"):
            title = title.replace(
                f"Candidate {evidence['ordinal']}", _describe(settings[evidence["candidate_root"]])
            )
        if sample:
            primary = evidence["metric_root"] == _POLICY.metric.root
            sample.update(
                metric="SQLite commits" if primary else "Late rows",
                unit="transactions/stream" if primary else "rows/stream",
            )
        writer.ctx.emit(
            event["kind"],
            _named(title),
            _named(detail),
            source=event["source"],
            actor=actor,
            evidence=evidence,
            usage=writer.usage,
            sample=sample,
            disposition=event["disposition"],
            limitation=(
                "Checked pass history. All reasoning calls used the local deterministic proposer."
                if event["kind"] == "decision"
                else event["limitation"]
            ),
        )
    return dict(decision, approval_root=approval_root)


def _named(text: str) -> str:
    return text.replace("Objective 1", "SQLite commits").replace("Guardrail 2", "Late rows")


def _investigate(
    writer: _Writer, *, activate: bool, verification: tuple[LearningCase, ...]
) -> Outcome:
    ctx = writer.ctx
    ctx.emit(
        "plan",
        "Can fewer commits preserve the 6 ms deadline?",
        "The host supplies bursty test streams, scoring rules and a two-pass limit. A deterministic local proposer "
        "uses measured feedback. AdaptiveLoop tests and selects settings. Only the temporary writer can change. "
        "Counts are real SQLite commits. Waits use a simulated clock. No model service is called.",
        source="Demo host",
        evidence={"activate": activate, "deadline_ms": _MAX_WAIT, "limits": DEMO.limits},
    )
    cases = (*_TRAIN, *_SHADOW, *_VERIFY, *_RETRY_SHADOW, *verification, _NEXT)
    require(
        len(verification) == 2
        and len({case.case_id for case in cases}) == len(cases)
        and len({tuple(case.payload["times"]) for case in cases}) == len(cases),
        "Reserve separate streams for each check",
    )
    path = ctx.workdir / "writer"
    path.mkdir(mode=0o700)
    proposer = _Proposer(writer)
    watch = Native(path)
    seen: set[str] = set()
    with LocalLearningStore(
        path, profile_id="scratch-writer", initial_configuration=_BASE
    ) as store:
        loop = _engine(store, writer, proposer)
        training = [loop.run_task(case) for case in _TRAIN]
        plan = loop.preflight(activate=activate)
        require(plan.due, "Insufficient ordinary feedback")
        ctx.emit(
            "stage",
            "Ordinary writes triggered a learning opportunity",
            f"One commit per arrival. The host requests the first pass using {plan.selected} training streams. "
            "After each pass, the timeline reconstructs checked stages. Cost totals include all work through that pass.",
            evidence={
                "feedback_roots": [t.root for t in training],
                "maximum_adapter_calls": plan.adapter_calls,
            },
            source="Writer host",
            usage=writer.usage,
        )
        before = writer.usage.copy()
        first = loop.learn(
            "rows", shadow_cases=_SHADOW, verification_cases=_VERIFY, activate=activate
        )
        if first is None:
            raise ValueError("First pass did not run")
        failed = _publish_pass(proposer, store, watch, seen, first, before)
        require(
            failed["reason"] == "no-useful-improvement" and not failed["active_changed"],
            "Retry requires a failed first pass",
        )
        ctx.emit(
            "stage",
            "The host requests one follow-up",
            "Check the rejected training runs for a cause. Reuse training feedback, reserve new shadow "
            "and verification streams, and leave the previous strategy active until approval.",
            source="Writer host",
            evidence={"predecessor_result_root": first.native.root},
            usage=writer.usage,
        )
        before = writer.usage.copy()
        second = loop.learn(
            "timers",
            follow_up_to=first.pass_id,
            shadow_cases=_RETRY_SHADOW,
            verification_cases=verification,
            activate=activate,
        )
        if second is None:
            raise ValueError("Follow-up did not run")
        final = _publish_pass(proposer, store, watch, seen, second, before)

    # Check actual authority after reopening. This stream was never used to select or verify the setting.
    with LocalLearningStore(path, profile_id="scratch-writer") as reopened:
        require(reopened.active == second.strategy_after, "Writer strategy changed on reopen")
        control = writer.evaluate(_BASE, _NEXT).scores(_POLICY.metric_ids)
        ordinary = _engine(reopened, writer, proposer).run_task(_NEXT)
        current = ordinary.value["value"]
        require(
            ordinary.target_snapshot == reopened.active, "Ordinary work used an unexpected setting"
        )
    active = _describe(second.strategy_after.state)
    counts = f"{current['commits']:g} commits versus {control['commits']:g} originally, with {current['late']:g} late rows"
    evidence = dict(
        first_result_root=first.native.root,
        result_root=second.native.root,
        active_root=second.strategy_after.root,
        review=final["independent_review"],
        approval_root=final["approval_root"],
        ordinary_root=ordinary.root,
        control=dict(control),
        ordinary=dict(current),
        rolled_back=final["rolled_back"],
    )
    ctx.emit(
        "checkpoint",
        "Reopened writer checked on one new stream",
        f"The persisted setting ({active}) used {counts}.",
        evidence=evidence,
        source="Writer host",
        usage=writer.usage,
    )
    return Outcome(
        title=(
            "Temporary change verified"
            if second.adopted
            else "Temporary change rolled back"
            if final["rolled_back"]
            else "Initial writer retained"
        ),
        summary=f"After reopening, one new stream used {counts}. "
        f"The whole demonstration used {writer.usage['sqlite_commits']} SQLite workload commits across "
        f"{writer.usage['evaluations']} evaluations.",
        decision=second.disposition,
        source="AdaptiveLoop",
        evidence=evidence,
        usage=writer.usage,
        baseline="One row per commit",
        observed=counts,
        verified=final["verification"] or "No verification",
        approved="Scratch application approved"
        if final["approval_root"]
        else "No application approval",
        active=f"Scratch only · {active}",
        limitation="Generated streams and simulated waits cannot establish disk latency or production savings. "
        "No provider charges. Counts exclude bookkeeping and local compute cost.",
        next_step="Inspect both pass decisions and the fresh check. Re-evaluate with realistic timing before any application change.",
    )


def run(
    ctx: Context, *, activate: bool = True, verification: tuple[LearningCase, ...] = _RETRY_VERIFY
) -> Outcome:
    writer = _Writer(ctx)
    try:
        return _investigate(writer, activate=activate, verification=verification)
    except BaseException:
        # Context.emit may raise the cancellation signal again after publishing.
        with suppress(BaseException):
            ctx.emit(
                "checkpoint",
                "Writer stopped",
                "Last confirmed host totals. No ordinary application was changed.",
                usage=writer.usage,
                source="Writer host",
            )
        raise


DEMO = Demo(
    key="adaptive",
    title="Batch database writes without missing deadlines",
    capability="Adaptive learning",
    summary="Test a row limit, learn from delays and check a revised writer on new streams.",
    objective="Save at least one SQLite commit per stream with no extra rows waiting over 6 ms.",
    method="Measure two row limits. If both fail, derive timer settings from observed bursts. "
    "Require shadow checks, local review and verification after application in a scratch profile.",
    constraints=("Two passes at most", "No external model", "Temporary writer only"),
    limits=dict(
        evaluations=40,
        sqlite_commits=400,
        proposer_calls=3,
        reviews=2,
        model_calls=0,
        tokens=0,
        cost_usd=0,
    ),
    workload="Generated arrivals, real in-memory SQLite commits and simulated queue waits",
    run=run,
)
