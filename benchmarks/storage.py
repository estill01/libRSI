"""Measure replay, append, cold SQLite resume and task profile growth separately."""

from __future__ import annotations

import argparse
import inspect
import json
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

from librsi import (
    Action,
    ActionResult,
    Goal,
    LocalLearningStore,
    Observation,
    Run,
    RuntimeEngine,
    SQLiteRuntimeStore,
    Transition,
)


def _workload() -> tuple[Run, list[Transition]]:
    run = Run(run_id="measure", intent=Goal(statement="test").ref)
    started = RuntimeEngine.start(run)
    assert started.transition is not None
    steps = [started.transition]
    state = started.state
    payload = [{"case": x, "value": x * 3, "text": "a" * 80} for x in range(120)]
    for i in range(4):
        action = Action(run=run.ref, kind="measure", action_id=str(i), payload={"rows": payload})
        requested = RuntimeEngine.request(state, action)
        submitted = RuntimeEngine.submit(
            requested.state, ActionResult(action=action, disposition="succeeded")
        )
        assert requested.transition is not None and submitted.transition is not None
        steps.extend([requested.transition, submitted.transition])
        state = submitted.state
    return run, steps


def _runtime(root: Path, repeats: int, **options: bool) -> dict[str, Any]:
    run, steps = _workload()
    events = [step.event for step in steps]
    append, resume, replay = [], [], []
    root.mkdir()
    for index in range(repeats):
        path = root / f"trial-{index}.sqlite"
        started = time.process_time()
        with SQLiteRuntimeStore(path, **options) as db:
            for step in steps:
                db.append(step)
        append.append(1000 * (time.process_time() - started))
        started = time.process_time()
        with SQLiteRuntimeStore(path, **options) as db:
            materialized = db.resume(run.run_id)
        resume.append(1000 * (time.process_time() - started))
        started = time.process_time()
        reconstructed = RuntimeEngine.replay(run, events)
        replay.append(1000 * (time.process_time() - started))
        if reconstructed != materialized or reconstructed != steps[-1].next_state:
            raise RuntimeError("inconsistent replay")
    return dict(
        transitions=len(steps),
        median_append_cpu_ms=statistics.median(append),
        median_resume_cpu_ms=statistics.median(resume),
        median_replay_cpu_ms=statistics.median(replay),
        sqlite_bytes=(root / "trial-0.sqlite").stat().st_size,
        state=steps[-1].next_state.root,
    )


def _profile(root: Path, tasks: int, **options: bool) -> dict[str, Any]:
    samples = []
    with LocalLearningStore(
        root, profile_id="growth", initial_configuration={"x": 1}, **options
    ) as store:
        for i in range(tasks):
            start = time.process_time()
            snapshot = store.active
            row = Observation(
                kind="learning.feedback",
                target_snapshot=snapshot,
                source_refs=(snapshot.ref,),
                value={"task_id": str(i), "output": "x"},
            )
            if store.feedback(str(i)) or store.pending_pass:
                raise RuntimeError("duplicate task or pending pass")
            store.record_feedback(row)
            samples.append((time.process_time() - start) * 1000)
        if len(store.feedback()) != tasks:
            raise RuntimeError("lost feedback")
    return dict(
        median_first_twenty_cpu_ms=statistics.median(samples[:20]),
        median_last_twenty_cpu_ms=statistics.median(samples[-20:]),
        profile_bytes=(root / "profile.json").stat().st_size,
        index_bytes=sum(path.stat().st_size for path in root.glob("tasks-*.sqlite")),
    )


def measure(*, repeats: int = 5, tasks: int = 400) -> dict[str, Any]:
    if repeats < 1 or tasks < 20:
        raise ValueError("provide at least one repeat and twenty tasks")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        report: dict[str, Any] = dict(
            repeats=repeats,
            tasks=tasks,
            plain=_runtime(root / "plain", repeats),
            embedded=_profile(root / "embedded", tasks),
        )
        # The same script runs against installed releases predating both options.
        if "compress" in inspect.signature(SQLiteRuntimeStore).parameters:
            report["compressed"] = _runtime(root / "compressed", repeats, compress=True)
            if report["plain"]["state"] != report["compressed"]["state"]:
                raise RuntimeError("record encoding changed semantic identities")
        if "indexed" in inspect.signature(LocalLearningStore).parameters:
            report["indexed"] = _profile(root / "indexed", tasks, indexed=True)
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--tasks", type=int, default=400)
    args = parser.parse_args()
    print(json.dumps(measure(repeats=args.repeats, tasks=args.tasks), indent=2))
