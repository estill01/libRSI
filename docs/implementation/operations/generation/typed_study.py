"""One bounded two-arm synthetic AdaptiveLoop study. No model runs by default."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path

from docs.implementation.operations.generation import typed_worker
from librsi import (
    Action,
    AdaptiveLoop,
    CandidateReview,
    LearningCase,
    LearningPolicy,
    LocalLearningStore,
    Metric,
    ReasoningRequest,
    ReasoningResult,
    TaskMeasurement,
    make_review_result,
    review_command_from_action,
)
from librsi.identity import digest
from librsi.observatory.native import Native
from librsi.providers.connections import Completion, Connections, Inference, Provider
from librsi.reasoning.prompt import reasoning_prompt
from librsi.resources import Budget, Ledger

ROLE = "hypothesis-generation"
PROFILE = "synthetic-dispatch"
PASS = "reserve-workers"
BASE = {"base": 1, "boost": 0}
AUTHORITY = "dispatch-check-v1"
POLICY = LearningPolicy(
    objective=(
        "Minimize loss by reserving workers before demand is known. "
        "Reserve base workers plus boost if busy. Each worker serves one job. "
        "Loss = twice the unserved jobs plus idle workers. "
        "Each configuration has two integers, base and boost. "
        "First propose a constant base 2 through 9 with zero boost. "
        "Then propose a base and a positive boost, each 1 through 9. "
        "Use measured demands. Predict the direction of loss."
    ),
    metric=Metric(metric_id="loss", direction="decrease", unit="points"),
    minimum_effect=0.5,
    min_new_feedback=4,
    max_feedback=4,
    max_cases=4,
    max_candidates=2,
    max_followups=0,
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def cases(stage, demands):
    return tuple(
        LearningCase(f"{stage}-{i}", {"busy": i >= 2, "demand": n}) for i, n in enumerate(demands)
    )


DEVELOPMENT = cases("development", (2, 4, 6, 8))
PANELS = dict(
    shadow_cases=cases("shadow", (3, 5, 5, 7)),
    verification_cases=cases("verification", (1, 6, 4, 9)),
    activate=True,  # A disposable local simulation profile only.
)


class Dispatch:
    adapter_id = "synthetic-dispatch-v1"

    def __init__(self):
        self.calls = 0
        self.limit = len(DEVELOPMENT)

    def validate_configuration(self, configuration):
        require(
            isinstance(configuration, Mapping)
            and set(configuration) == {"base", "boost"}
            and all(type(n) is int for n in configuration.values())
            and 1 <= configuration["base"] <= 9
            and 0 <= configuration["boost"] <= 9,
            "Invalid worker counts",
        )

    def evaluate(self, configuration, case):
        require(self.calls < self.limit, "Evaluation limit")
        self.calls += 1
        slots = configuration["base"] + (configuration["boost"] if case.payload["busy"] else 0)
        gap = slots - case.payload["demand"]
        return TaskMeasurement({"reserved": slots}, max(gap, -2 * gap))


class Review:
    """Reject even a passing shadow result if a policy can reserve over 12 workers."""

    def __init__(self):
        self.calls = 0

    def review(self, action: Action):
        require(self.calls == 0, "Review limit")
        self.calls += 1
        check = review_command_from_action(action)
        state = check.candidate.snapshot.state
        ok = check.evaluation.disposition == "passed" and state["base"] + state["boost"] <= 12
        return make_review_result(
            action=action,
            review=CandidateReview(
                review_id=f"{action.action_id}:review",
                reviewer_id=AUTHORITY,
                candidate=check.candidate,
                experiment=check.experiment,
                evaluation=check.evaluation,
                disposition="accepted" if ok else "rejected",
                findings=("Require a passing shadow test and at most twelve workers.",),
                lineage=(check.candidate.ref, check.experiment.ref, check.evaluation.ref),
            ),
        )


class Direct:
    """The smallest two-thirds empirical quantile minimizes this asymmetric loss."""

    def __init__(self):
        self.calls = 0

    def respond(self, request):
        require(self.calls == 0, "Only one direct proposal")
        self.calls += 1
        rows = request.context["feedback"]

        def quantile(busy=None):
            demands = sorted(
                r["case"]["demand"] for r in rows if busy is None or r["case"]["busy"] is busy
            )
            return demands[(2 * len(demands) - 1) // 3]

        quiet = quantile(False)
        proposals = (dict(base=quantile(), boost=0), dict(base=quiet, boost=quantile(True) - quiet))
        return ReasoningResult.propose(
            request=request,
            content={
                "hypotheses": [
                    dict(
                        statement=f"Use the {group} empirical quantile",
                        causal_model=dict(configuration=setting),
                        predictions=[{"loss": "decrease"}],
                        confidence=0.5,
                    )
                    for setting, group in zip(proposals, ("pooled", "conditional"), strict=True)
                ]
            },
        )


def measure(action):
    """Host clocks exclude worker CPU, include waiting and journal inspection."""
    start, cpu = time.monotonic_ns(), time.process_time_ns()
    result = action()
    return dict(
        **result,
        host_elapsed_ns=time.monotonic_ns() - start,
        host_cpu_ns=time.process_time_ns() - cpu,
    )


def independent(setting):
    """Count actual assignments on finite synthetic panels independently of Dispatch."""
    panels = {}
    for shifted in (False, True):
        rows = []
        for busy, demands in ((False, range(1, 6)), (True, range(5, 10))):
            for demand in demands:
                for free in (3, 6, 10):
                    flagged = busy != shifted
                    requested = setting["base"]
                    if flagged:
                        requested += setting["boost"]
                    reserved = 0
                    # The host blocks concurrent over-allocation before dispatch.
                    for _ in range(requested):
                        if reserved < free:
                            reserved += 1
                    served = sum(1 for i in range(demand) if i < reserved)
                    rows.append(
                        (requested > free, reserved > free, demand - served, reserved - served)
                    )
        blocked, violations, missing, idle = map(sum, zip(*rows, strict=True))
        panels["shifted" if shifted else "ordinary"] = dict(
            batches=len(rows),
            raw_overflows=blocked,
            guard_violations=violations,
            missed=missing,
            idle=idle,
            loss=2 * missing + idle,
        )
    return panels


class Paused(BaseException):
    """Inspect the exact native request before a metered proposer is installed."""


class Preview:
    def respond(self, request: ReasoningRequest):
        self.request = request
        raise Paused


class Arm:
    def __init__(self, path, proposer_id):
        self.path, self.proposer_id = path, proposer_id
        self.adapter, self.reviewer = Dispatch(), Review()
        stop = Preview()
        with LocalLearningStore(
            path, profile_id=PROFILE, initial_configuration=BASE, compress=True
        ) as store:
            loop = self.engine(store, stop)
            feedback = tuple(loop.run_task(case) for case in DEVELOPMENT)
            self.plan = loop.preflight(shadow_count=4, verification_count=4, activate=True)
            require(
                self.plan.due and self.plan.selected == 4 and self.plan.adapter_calls == 36,
                "Plan drift",
            )
            self.adapter.limit += self.plan.adapter_calls
            try:
                loop.learn(PASS, **PANELS)
            except Paused:
                self.request = stop.request
            else:
                raise ValueError("Preview did not pause")
            self.feedback = digest(self.request.context["feedback"])
            require(
                [r["feedback"] for r in self.request.context["feedback"]]
                == [o.root for o in feedback]
                and self.request.kind == ROLE
                and not self.request.context["history"]
                and self.request.context["follow_up_to"] is None
                and set(self.request.context)
                == {
                    "configuration",
                    "policy",
                    "adapter_id",
                    "proposer_id",
                    "feedback",
                    "history",
                    "follow_up_to",
                },
                "Unexpected proposal context",
            )

    def engine(self, store, proposer):
        return AdaptiveLoop(
            store,
            adapter=self.adapter,
            proposer=proposer,
            proposer_id=self.proposer_id,
            reviewer=self.reviewer,
            reviewer_id=AUTHORITY,
            policy=POLICY,
        )

    def run(self, proposer):
        with LocalLearningStore(self.path, profile_id=PROFILE, compress=True) as store:
            engine = self.engine(store, proposer)
            result = engine.learn(PASS, **PANELS)
            require(result is not None, "Missing learning result")
            active = dict(store.active.state)
            before = self.adapter.calls, self.reviewer.calls
        with LocalLearningStore(self.path, profile_id=PROFILE, compress=True) as store:
            replay = self.engine(store, proposer)
            require(replay.learn(PASS, **PANELS) == result, "Terminal result changed on replay")
            (attempt,) = replay.history()
            require(
                attempt.result == result
                and store.active == result.strategy_after
                and before == (self.adapter.calls, self.reviewer.calls),
                "Replay changed state or repeated work",
            )
            report = attempt.report().to_dict()
            proposal = attempt.proposal
            settings = []
            if proposal:
                require(proposal.request == self.request, "Proposal answered different request")
                for hypothesis in proposal.content["hypotheses"]:
                    setting = dict(hypothesis["causal_model"]["configuration"])
                    settings.append(
                        dict(
                            configuration=setting,
                            root=store.snapshot(setting).root,
                            external=independent(setting),
                        )
                    )
        watcher = Native(self.path)
        index = watcher.view()
        require(not index["issues"], "Unresolved journal")
        (handle,) = (j["id"] for j in index["journals"] if j["kind"] == "learning")
        view = watcher.read(handle)
        decision = view["events"][-1]["evidence"]["decision"]
        require(
            decision["result_root"] == result.native.root
            and decision["after_root"] == result.strategy_after.root
            and decision["reason"] == result.disposition
            and decision["repeated_cases"] == report["repeated_cases"] == 0
            and decision["provider_attempts"] == len(report["model_receipts"])
            and decision["training_measurements"] == len(attempt.measurements)
            and view["usage"].get("adapter_calls", 0) == self.adapter.calls - len(DEVELOPMENT),
            "Observatory and host disagree",
        )
        return dict(
            request_root=self.request.root,
            feedback_root=self.feedback,
            proposal_root=proposal.root if proposal else None,
            proposals=settings,
            decision=result.disposition,
            result_root=result.native.root,
            after_root=result.strategy_after.root,
            active_simulation=active,
            development=len(DEVELOPMENT),
            adapter_calls=view["usage"].get("adapter_calls", 0),
            review_calls=self.reviewer.calls,
            replay_new_evaluations=0,
            training=[
                e["evidence"]
                for e in view["events"]
                if e["evidence"].get("stage") == "training-scores"
            ],
            gate_criteria=[e["evidence"] for e in view["events"] if "threshold" in e["evidence"]],
            review=decision["independent_review"],
            verification=report["verification"],
            rollback=report["rolled_back"],
            receipts=report["model_receipts"],
            external_batches=60 * (len(settings) + 1),
            external=independent(active),
        )


def sha(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


class GGUF:
    """One optional isolated local worker. No service, inherited keys, or provider SDK."""

    def __init__(self, python: Path, weights: Path):
        self.python = python.absolute()  # Preserve a virtual environment's executable symlink.
        self.weights = weights.resolve(strict=True)
        require(self.python.is_file() and self.weights.is_file(), "Invalid local worker paths")
        self.metrics: dict[str, int] = {}
        self.sent = False

    def _worker(self, mode, prompt, ceiling, timeout):
        payload = dict(prompt=prompt, ceiling=ceiling)
        if mode == "send":
            payload["permit"] = sha(typed_worker.chatml(prompt))
        response = subprocess.run(
            [self.python, "-IB", typed_worker.__file__, mode, self.weights],
            input=json.dumps(payload).encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=True,
            env={"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "3", "LC_ALL": "C.UTF-8"},
        )
        return json.loads(response.stdout)

    def preflight(self, prompt, ceiling):
        report = self._worker("tokenize", prompt, ceiling, 20)
        require(
            report["calls"] == 0 and report["prompt_tokens"] + typed_worker.OUTPUT <= ceiling,
            "Invalid tokenizer preflight",
        )
        return report

    def __call__(self, call: Inference):
        require(not self.sent, "Worker already dispatched")
        self.sent = True
        start = time.monotonic_ns()
        try:
            answer = self._worker(
                "send", call.prompt, call.token_ceiling, min(call.timeout_seconds, 30)
            )
        finally:
            self.metrics["transport_elapsed_ns"] = time.monotonic_ns() - start
        self.metrics.update(
            {k: answer[k] for k in ("worker_cpu_ns", "peak_rss_kib", "inference_elapsed_ns")}
        )
        return Completion(
            answer["text"],
            model=answer["model"],
            revision=answer["revision"],
            status="completed" if answer["reason"] == "stop" else "incomplete",
            tokens=answer["usage"]["total_tokens"],
            output_tokens=answer["usage"]["completion_tokens"],
        )


class Study:
    def __init__(self, path: Path, transport: Callable[[Inference], Completion]):
        path.mkdir(mode=0o700, exist_ok=False)
        self.path = path
        self.transport = transport
        self.calls = 0
        self.arm = Arm(path / "model", "typed-local-v1")
        self.prompt = reasoning_prompt(self.arm.request)
        provider = Provider(
            "local-study",
            "Local study",
            self._send,
            local=True,
            typed_only=True,
            fixed_model=typed_worker.MODEL,
            revision=sha(typed_worker.GRAMMAR),
        )
        self.book = Connections(path / "models.sqlite", providers={provider.id: provider})
        item = self.book.update(
            dict(action="add", provider=provider.id, revision=self.book.view()["revision"])
        )
        state = self.book.update(
            dict(
                action="configure",
                revision=item["revision"],
                policy=dict(
                    mode="manual",
                    preference="local",
                    calls=1,
                    escalate=False,
                    output_tokens=typed_worker.OUTPUT,
                    tokens=typed_worker.CONTEXT,
                    max_usd=0,
                    models=[
                        dict(
                            provider=provider.id,
                            model=typed_worker.MODEL,
                            revision=typed_worker.SHA256,
                            context=typed_worker.CONTEXT,
                            usd_per_million=0,
                        )
                    ],
                ),
            )
        )
        self.revision = state["revision"]
        review = self.book.preview_reasoning(self.arm.request, revision=self.revision)
        require(review["choices"] == [0] and review["fallback"] is None, "Unexpected provider menu")
        self.ceiling = review["token_ceiling"]
        self.plan = dict(
            schema="librsi.synthetic-workers/v1",
            request_root=self.arm.request.root,
            feedback_root=self.arm.feedback,
            grammar_sha256=sha(typed_worker.GRAMMAR),
            prompt_sha256=sha(self.prompt),
            prompt_bytes=len(self.prompt.encode()),
            chatml_sha256=sha(typed_worker.chatml(self.prompt)),
            policy_revision=self.revision,
            role=ROLE,
            ceiling=self.ceiling,
            context=typed_worker.CONTEXT,
            output=typed_worker.OUTPUT,
            worker_model=typed_worker.MODEL,
            worker_weights_sha256=typed_worker.SHA256,
            worker_library=typed_worker.VERSION,
            limits=asdict(self.arm.plan),
            calls=1,
            routing_units=2,
            max_usd=0,
            timeout_seconds=30,
            cpu_threads=typed_worker.THREADS,
            seed=typed_worker.SEED,
            temperature=0,
            scripts={
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in (Path(__file__), Path(typed_worker.__file__))
            },
        )
        self.identity = digest(self.plan)

    def _send(self, call):
        require(
            self.calls == 0
            and call.request == self.arm.request
            and call.prompt == self.prompt
            and call.model == typed_worker.MODEL
            and call.revision == typed_worker.SHA256
            and call.token_ceiling == self.ceiling
            and call.output_tokens == typed_worker.OUTPUT
            and call.cost_ceiling_usd == 0
            and 0 < call.timeout_seconds <= 30,
            "Unreviewed or repeated call",
        )
        self.calls += 1
        return self.transport(call)

    def run_model(self, *, expect: str, authorize: bool):
        if expect != self.identity or authorize is not True:
            raise PermissionError("Review and explicitly authorize this exact local call")
        ledger = Ledger(
            Budget(model_calls=1, tokens=self.ceiling, max_cost_usd=0, compute_units=2, seconds=60)
        )
        session = self.book.session(
            ledger,
            roles=(ROLE,),
            disclosure=True,
            revision=self.revision,
            allowed_choices=(0,),
        )
        # Persist intent even across a process death before the native journal can settle.
        with (self.path / "intent").open("x") as mark:
            mark.write(self.identity)
            mark.flush()
            os.fsync(mark.fileno())
        result = measure(lambda: self.arm.run(session))
        receipts = result["receipts"]
        require(
            self.calls == len(session.receipts) == len(receipts) == ledger.usage["model_calls"] == 1
            and receipts[0]["request_root"] == self.arm.request.root
            and receipts[0]["usage"] == session.receipts[0]["usage"]
            and all(
                ledger.usage[k] == receipts[0]["usage"][k]
                for k in ("model_calls", "tokens", "compute_units", "cost_usd")
            ),
            "Unsettled or repeated dispatch",
        )
        return dict(
            **result,
            replay_new_sends=0,
            source="local-gguf" if isinstance(self.transport, GGUF) else "offline-fixture",
        )

    def compare(self, *, expect: str, authorize: bool):
        if expect != self.identity or authorize is not True:
            raise PermissionError("Review and explicitly authorize this exact local call")
        control = Arm(self.path / "direct", "empirical-v1")
        require(control.feedback == self.arm.feedback, "Control had different information")
        rule = Direct()
        direct = measure(lambda: control.run(rule))
        require(
            rule.calls == 1 and not direct["receipts"],
            "Direct control used a model or repeated work",
        )
        model = self.run_model(expect=expect, authorize=authorize)
        original = independent(BASE)
        differences = {}
        for name, base in original.items():
            observed = model["external"][name]
            differences[name] = dict(
                saved_vs_unchanged=base["loss"] - observed["loss"],
                saved_vs_direct=direct["external"][name]["loss"] - observed["loss"],
                guard_violations=observed["guard_violations"],
            )
        return dict(
            plan=self.plan,
            authorization_root=self.identity,
            model=model,
            direct=direct,
            unchanged=original,
            comparison=differences,
            deployed=False,
            model_advantage=model["decision"] == "verified"
            and all(
                row["saved_vs_unchanged"] > 0
                and row["saved_vs_direct"] > 0
                and row["guard_violations"] == 0
                for row in differences.values()
            ),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker-python", type=Path)
    parser.add_argument("--gguf", type=Path)
    parser.add_argument("--send", type=Path, metavar="NEW_DIRECTORY")
    parser.add_argument("--expect")
    args = parser.parse_args()
    if bool(args.worker_python) != bool(args.gguf):
        parser.error("Supply both the worker interpreter and the GGUF")
    if bool(args.send) != bool(args.expect) or (args.send and not args.gguf):
        parser.error("A send needs the exact preview digest and local worker")
    worker = GGUF(args.worker_python, args.gguf) if args.worker_python else None

    def deny(call):
        raise PermissionError("Preview only")

    with tempfile.TemporaryDirectory() as scratch:
        folder = args.send or Path(scratch) / "preview"
        study = Study(folder, worker or deny)
        result = dict(plan=study.plan, authorization_root=study.identity)
        if worker:
            result["tokenizer"] = worker.preflight(study.prompt, study.ceiling)
        if args.send and worker:
            measured = study.compare(expect=args.expect, authorize=True)
            result.update(
                measured,
                worker=worker.metrics,
                model_id=typed_worker.MODEL,
                gguf_sha256=typed_worker.SHA256,
                llama_cpp_python=typed_worker.VERSION,
            )
            with (folder / "receipt.json").open("x") as handle:
                json.dump(result, handle, sort_keys=True, indent=2, allow_nan=False)
                handle.write("\n")
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
