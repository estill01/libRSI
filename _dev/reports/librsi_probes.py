"""Offline audit observations on libRSI 993129b. Run with the checkout's dev venv.

From /workspace/libRSI run
    .venv/bin/python /workspace/shared/librsi_probes.py
Add --workflows for the slower timing, application and timeout scenarios.
Add --scaling to measure local feedback cost. Timings depend on the host.
Add --storage for the numeric demo and a lossless size experiment.
The probes report behavior rather than asserting that known bugs persist.
Only temporary profiles are created. No credentials, external services or model calls.
"""

import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path.cwd()))
from librsi import ComparativeSelectionPolicy, LocalLearningStore
from tests.test_adaptive_loop import SHADOW, TRAIN, Ideas, case, loop
from tests.test_learning_followup import FRESH, FailedProvider


def verify_timeout():
    class TimeoutOnce(Ideas):
        remaining = 1
        verification_calls = 0

        def evaluate(self, configuration, item):
            if item.case_id == FRESH[0].case_id:
                self.verification_calls += 1
                if self.remaining:
                    self.remaining -= 1
                    raise TimeoutError("one verification timeout")
            return super().evaluate(configuration, item)

    adapter = TimeoutOnce()
    with TemporaryDirectory() as root:
        for i in range(2):
            with LocalLearningStore(
                root, profile_id="timeout", initial_configuration={"offsets": [1]}
            ) as store:
                engine = loop(store, adapter=adapter)
                if not i:
                    for item in TRAIN:
                        engine.run_task(item)
                try:
                    outcome = engine.learn(
                        "pass", shadow_cases=SHADOW, verification_cases=FRESH, activate=True
                    )
                    print("Result", outcome.disposition)
                except ValueError as error:
                    print("Attempt", i + 1, str(error))
                print(
                    "Pending",
                    store.pending_pass,
                    "active offsets",
                    store.active.state["offsets"],
                    "first verification case calls",
                    adapter.verification_calls,
                )
                try:
                    engine.run_task(case("new", 10, 20))
                    print("New work allowed")
                except RuntimeError as error:
                    print("New work blocked", str(error))


def timing_trial(milliseconds):
    from unittest.mock import patch

    from librsi import ReasoningResult

    class FixedIdeas:
        def respond(self, request):
            return ReasoningResult.propose(
                request=request,
                content={
                    "hypotheses": [
                        {
                            "statement": f"Try an offset of {offset}",
                            "causal_model": {"configuration": {"offsets": [offset]}},
                            "predictions": [{"loss": "decrease"}],
                            "confidence": 0.6,
                        }
                        for offset in (3, -10)
                    ]
                },
            )

    # Control only measurement telemetry. The scoring, workflows and store are real.
    def elapsed(start, *, scope):
        return dict(
            scope=scope,
            wall_seconds=milliseconds / 1000,
            process_cpu_seconds=0.0,
            provider_usage=None,
            child_cpu_seconds=None,
            additive=False,
        )

    with (
        TemporaryDirectory() as root,
        LocalLearningStore(
            root, profile_id="clock", initial_configuration={"offsets": [1]}
        ) as store,
        patch("librsi.facade.learning_host.elapsed", elapsed),
    ):
        engine = loop(store, proposer=FixedIdeas())
        for i, offset in enumerate((3, 3, 3, 3, 2, 2)):
            engine.run_task(case(f"t{i}", 100 * i, 100 * i + offset))
        result = engine.learn("fixed", shadow_cases=SHADOW, activate=False)
        print("Elapsed ms", milliseconds, result.disposition, flush=True)
        state = store.runtime.resume("fixed:investigate")
        from librsi.investigation.actions import investigation_batch_from_action_result

        for action_result in state.results:
            if action_result.action.kind == "investigation-experiment":
                batch = investigation_batch_from_action_result(action_result)
                from librsi.investigation import InvestigationPolicy

                b = batch.request.branch
                belief = InvestigationPolicy().belief(b.investigation, b.hypothesis, batch.evidence)
                print(
                    " ",
                    b.hypothesis.statement,
                    [item.evidence_type for item in batch.evidence],
                    belief.status,
                    round(belief.confidence, 3),
                    flush=True,
                )
        return result.disposition


def intake_floor():
    from librsi import record_from_dict
    from tests.test_goal_intake import IntakeRequest, observed, service

    floors = []

    def collect(request):
        initial = observed()
        floors.append(0.05 if not floors else 0.2)
        return replace(initial, metrics=(replace(initial.metrics[0], minimum_effect=floors[-1]),))

    with TemporaryDirectory() as root, service(Path(root), collect=collect) as host:
        receipt = host.intake(IntakeRequest("audit", "Improve accuracy"))["data"]
        contract = record_from_dict(receipt["criteria"])
        print(
            "Collector minimum effects",
            floors,
            "run",
            receipt["disposition"],
            "accepted floor",
            contract.objectives[0].minimum_effect,
        )


def feedback_window():
    with (
        TemporaryDirectory() as root,
        LocalLearningStore(
            root, profile_id="backlog", initial_configuration={"offsets": [1]}
        ) as store,
    ):
        engine = loop(store, proposer=FailedProvider(), max_feedback=2)
        # Two valid tasks followed by two repetitions with distinct job IDs.
        for item in (*TRAIN, case("repeat-1", 43, 55), case("repeat-2", 43, 55)):
            engine.run_task(item)
        try:
            engine.learn("batch", shadow_cases=SHADOW)
        except ValueError as exc:
            print("4 unused tasks, 3 unique payloads, batch of 2", str(exc))
        print("Passes recorded", store.pass_ids)


def verification_reuse():
    from librsi import (
        ApplicationWorkflow,
        improve,
        make_application_success,
        make_verification_result,
    )
    from tests.block14_support import comparison_context
    from tests.block15_support import DeterministicCycleProvider, improvement_request
    from tests.block16_support import application_registry
    from tests.test_block16_application_lifecycle import application_request

    context = comparison_context()
    baseline = context.baseline_snapshot
    improvement = improve(
        improvement_request(context),
        provider=DeterministicCycleProvider(context, (True,)),
        current_snapshot=baseline,
    )
    request = application_request(improvement)
    selection = request.handoff.selection
    batch = next(a.batch for a in selection.assessments if a.candidate_ref == selection.selected[0])
    workflow = ApplicationWorkflow(
        application_registry(
            apply_posture="external", verify_posture="external", rollback_posture="external"
        )
    )
    step = workflow.start(request, current_snapshot=baseline).progress
    current = batch.candidate.snapshot
    applied = make_application_success(
        action=step.state.pending_actions[0], produced_snapshot=current
    )
    step = workflow.submit(
        step, applied, prior_snapshot=baseline, current_snapshot=current, authority="external"
    ).progress
    # No execution after the receipt. Reuse the exact batch from selection.
    reused = make_verification_result(
        action=step.state.pending_actions[0], observed_snapshot=current, batch=batch
    )
    result = workflow.submit(
        step, reused, prior_snapshot=current, current_snapshot=current, authority="external"
    ).progress.result
    print(
        "Pre-application batch reused",
        result.verification.assessment.batch.root == batch.root,
        "application",
        result.disposition,
    )


def paired_measurements():
    from librsi.comparison.statistics import favorable_effect, mean_interval

    # A paired, noise-free improvement of 3 on four items of different difficulty.
    before = (4.0, 14.0, 24.0, 34.0)
    after = tuple(x - 3 for x in before)

    def interval(values):
        return mean_interval(values, confidence_multiplier=1.0)

    effect = favorable_effect(interval(before), interval(after), direction="decrease")
    paired = interval([x - y for x, y in zip(before, after, strict=True)])
    print(
        "Separate bounds",
        round(effect.lower, 3),
        round(effect.upper, 3),
        "paired bounds",
        paired.lower,
        paired.upper,
    )


def local_recovery():
    from unittest.mock import patch

    with TemporaryDirectory() as root:
        real_replace = Path.replace

        def interrupt(source, destination):
            if source.name.startswith(".") and source.name.endswith(".json.tmp"):
                raise InterruptedError("simulated stop before artifact rename")
            return real_replace(source, destination)

        with (
            LocalLearningStore(
                root, profile_id="recovery", initial_configuration={"offsets": [1]}
            ) as store,
            patch.object(Path, "replace", interrupt),
        ):
            engine = loop(store)
            try:
                engine.run_task(TRAIN[0])
            except InterruptedError as error:
                print(str(error))
        with LocalLearningStore(root, profile_id="recovery") as recovered:
            try:
                loop(recovered).run_task(TRAIN[0])
                print("Task recovered")
            except ValueError as exc:
                print("Artifact retry", str(exc))


def comparison_lanes():
    from librsi import CandidateTrialBatch, ExperimentEvaluator, record_from_dict

    sys.path.insert(0, str(Path.cwd() / "examples"))
    from stateless_comparison import request_payload

    payload = request_payload()

    def lane(index, before, after):
        source = record_from_dict(payload["batches"][index])
        results = []
        for row in source.results:
            value = before if row.trial.role == "baseline" else after
            observed = replace(row.observations[0], value=value)
            measurement = replace(
                row.measurements[0], value=value, observation_refs=(observed.ref,)
            )
            results.append(
                ExperimentEvaluator.record_result(
                    source.experiment,
                    trial=row.trial,
                    disposition="valid",
                    observations=(observed,),
                    measurements=(measurement,),
                )
            )
        return CandidateTrialBatch.create(
            contract=source.contract,
            candidate=source.candidate,
            experiment=source.experiment,
            results=results,
        )

    # Synthetic repeated measurements in two batches. Lower is better.
    batches = [lane(0, 10, 6), lane(1, 4, 1)]
    decision = ComparativeSelectionPolicy.select(
        selection_id="lanes",
        contract=batches[0].contract,
        batches=batches,
        risk_policy=record_from_dict(payload["risk_policy"]),
    )
    for label, batch in zip(("10 to 6", "4 to 1"), batches, strict=True):
        print("Error", label, "selected", batch.candidate.ref in decision.selected)


def local_scaling():
    import statistics
    import time

    with (
        TemporaryDirectory() as root,
        LocalLearningStore(
            root, profile_id="growth", initial_configuration={"offsets": [1]}
        ) as store,
    ):
        engine = loop(store)
        timings = []
        file = Path(root) / "profile.json"
        for i in range(1, 401):
            start = time.process_time()
            engine.run_task(case(f"task-{i}", i, i + 5))
            timings.append(1000 * (time.process_time() - start))
            if i in {20, 100, 200, 400}:
                print(
                    i,
                    "tasks, profile bytes",
                    file.stat().st_size,
                    "last 20 median CPU ms",
                    round(statistics.median(timings[-20:]), 2),
                )


def benchmark():
    import gzip
    import hashlib
    import json
    import math
    import statistics

    from librsi import record_from_dict

    root = Path("docs/benchmarks/recursive-search")
    files = json.loads((root / "evidence-manifest.json").read_text())["files"]
    for name, meta in files.items():
        raw = (root / name).read_bytes()
        assert len(raw) == meta["bytes"]
        assert hashlib.sha256(raw).hexdigest() == meta["sha256"], name
        if name.endswith(".gz"):
            raw = gzip.decompress(raw)
        assert hashlib.sha256(raw).hexdigest() == meta["uncompressed_sha256"], name
    print("Verified manifest files", len(files))
    report = json.loads((root / "report.json").read_text())
    for stage in report["stages"]:
        data = json.loads(
            gzip.decompress((root / (stage["name"] + "-evidence.json.gz")).read_bytes())
        )
        result = record_from_dict(data["native_result"])
        assert result.root == stage["native_result_root"]
        print(
            stage["name"], "native result matches", result.disposition, "adopted", stage["adopted"]
        )
    for name, arm in report["scores"].items():
        data = json.loads(gzip.decompress((root / (name + "-test-evidence.json.gz")).read_bytes()))
        observations = [record_from_dict(row) for row in data["observations"]]
        values = []
        for row, obs in zip(arm["results"], observations, strict=True):
            queries = row["per_query"]
            assert len(queries) == len({q["id"] for q in queries}) == 300
            mrr = statistics.mean(q["reciprocal_rank"] for q in queries)
            assert math.isclose(mrr, row["mrr_at_5"], abs_tol=1e-12)
            assert math.isclose(mrr, obs.value["value"], abs_tol=1e-12)
            values.append(mrr)
        assert len(values) == 5
        mean = statistics.mean(values)
        assert math.isclose(mean, arm["mrr_at_5"]["mean"], abs_tol=1e-12)
        distinct = len({o.value["output"]["ranking_digest"] for o in observations})
        print(
            name,
            "sample key",
            arm["sample_key"][:8],
            "mean MRR x100",
            round(mean * 100, 3),
            "distinct ranking digests",
            distinct,
        )


def partial_overlap():
    with (
        TemporaryDirectory() as root,
        LocalLearningStore(
            root, profile_id="overlap", initial_configuration={"offsets": [1]}
        ) as store,
    ):
        backend = FailedProvider()
        engine = loop(store, proposer=backend)
        for item in TRAIN:
            engine.run_task(item)
        # Stop on purpose at the proposer. This only measures admission.
        result = engine.learn(
            "test", shadow_cases=SHADOW, verification_cases=(SHADOW[0], FRESH[1]), activate=True
        )
        print(
            "Partial overlap admitted",
            store.pass_input("test") is not None,
            "proposal calls",
            len(backend.calls),
            "intentional failure",
            result.disposition,
        )


def storage():
    import sqlite3
    import zlib
    from contextlib import closing

    from examples.adaptive_strategy import run_demo

    with TemporaryDirectory() as directory:
        root = Path(directory)
        first, second = run_demo(root), run_demo(root)
        assert first.pop("resumed_saved_pass") and not second.pop("resumed_saved_pass")
        assert first == second
        print(
            "Adoption and replay",
            first["native_disposition"],
            "next error",
            first["next_task_error"],
        )
        with closing(
            sqlite3.connect((root / "runtime.sqlite").as_uri() + "?mode=ro", uri=True)
        ) as db:
            rows = [
                s.encode() if isinstance(s, str) else s
                for table in ("runs", "events", "states", "transitions")
                for (s,) in db.execute(f"SELECT serialized FROM runtime_{table}")
            ]
        artifacts = [p.read_bytes() for p in (root / "artifacts").rglob("*.json")]
        for name, batch in (("SQLite payloads", rows), ("artifacts", artifacts)):
            compressed = [zlib.compress(b, 1) for b in batch]
            assert all(zlib.decompress(c) == b for b, c in zip(batch, compressed, strict=True))
            print(
                name,
                len(batch),
                "raw bytes",
                sum(map(len, batch)),
                "compressed bytes",
                sum(map(len, compressed)),
            )


if __name__ == "__main__":
    from argparse import ArgumentParser

    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workflows",
        action="store_true",
        help="Run two full dry runs, an external verification and an activated timeout scenario.",
    )
    parser.add_argument(
        "--scaling", action="store_true", help="Append 400 tasks to a disposable local profile."
    )
    parser.add_argument(
        "--storage", action="store_true", help="Measure raw and compressed demo sizes."
    )
    args = parser.parse_args()
    benchmark()
    paired_measurements()
    comparison_lanes()
    intake_floor()
    feedback_window()
    partial_overlap()
    local_recovery()
    if args.workflows:
        timing_trial(1)
        timing_trial(5)
        verification_reuse()
        verify_timeout()
    if args.scaling:
        local_scaling()
    if args.storage:
        storage()
