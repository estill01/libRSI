"""One-process durable bindings for concurrent serving and serialized learning.

The native application pointer may temporarily name an unverified candidate.
Serving instead pins the pending pass's baseline until its native terminal result
is committed. A separate SQLite ownership fence prevents a second local owner;
short in-process locks protect profile mutations without enclosing model calls.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

from ..facade.learning_records import LearningCase, TaskMeasurement, metric_binding
from ..facade.learning_results import LearningTerminal, learning_result
from ..identity import digest, thaw
from ..records import (
    Metric,
    Observation,
    RecordRef,
    SemanticRecord,
    TargetSnapshot,
    record_from_dict,
)
from .learning import LocalLearningStore, _text
from .task_index import Binding


class LocalConcurrentLearningStore(LocalLearningStore):
    """One local owner, many serving threads, and one learning operation at a time.

    Use a dedicated profile directory on an unsynchronized local filesystem. This
    backend uses schema 2 and intentionally does not migrate serialized schema-1
    profiles. All request/learning calls must share this instance; it is not a
    distributed queue. Drain request executions before closing the store.

    Task execution can be repeated after an interruption or concurrent duplicate
    submission. Admission pins its original inputs and snapshot, and exact repeated
    completions are idempotent. Hosts own idempotency for external effects.
    """

    _schema = 2

    def __init__(
        self,
        directory: str | Path,
        *,
        profile_id: str,
        initial_configuration: Mapping[str, Any] | None = None,
        compress: bool = False,
        indexed: bool = False,
    ) -> None:
        self._state_lock = threading.RLock()
        self._learning_lock = threading.Lock()
        root = Path(directory).expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        self._ownership = sqlite3.connect(root / "owner.sqlite", timeout=0, check_same_thread=False)
        try:
            self._ownership.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as error:
            self._ownership.close()
            self._closed = True
            raise RuntimeError("learning profile already has an owner") from error
        try:
            super().__init__(
                root,
                profile_id=profile_id,
                initial_configuration=initial_configuration,
                compress=compress,
                indexed=indexed,
            )
        except BaseException:
            self._ownership.close()
            self._closed = True
            raise

    def __enter__(self) -> LocalConcurrentLearningStore:
        self._require_open()
        return self

    @contextmanager
    def learning_owner(self) -> Iterator[None]:
        """Fence learning and runtime-history access without blocking serving."""
        with self._state_lock:
            self._require_open()
            if not self._learning_lock.acquire(blocking=False):
                raise RuntimeError("another learning operation owns this profile")
        try:
            yield
        finally:
            self._learning_lock.release()

    def close(self) -> None:
        with self._state_lock:
            if self._closed:
                return
            if not self._learning_lock.acquire(blocking=False):
                raise RuntimeError("cannot close a profile with active learning")
            try:
                super().close()
                self._ownership.close()
                self._closed = True
            finally:
                self._learning_lock.release()

    def _serving_snapshot(self, state: Mapping[str, Any], active: TargetSnapshot) -> TargetSnapshot:
        pending = state["pending_pass"]
        snapshot: SemanticRecord | None
        if pending is not None:
            snapshot = self._pass_input(state, pending).target_snapshot
        else:
            snapshot = active
        if not isinstance(snapshot, TargetSnapshot) or snapshot.target != self.target:
            raise ValueError("serving strategy belongs to another profile")
        return snapshot

    @property
    def serving_snapshot(self) -> TargetSnapshot:
        with self._state_lock:
            return self._serving_snapshot(*self._read_state())

    @property
    def active(self) -> TargetSnapshot:
        with self._state_lock:
            return super().active

    @property
    def pending_pass(self) -> str | None:
        with self._state_lock:
            return super().pending_pass

    @property
    def pass_ids(self) -> tuple[str, ...]:
        with self._state_lock:
            return super().pass_ids

    def pass_input(self, pass_id: str) -> Observation | None:
        with self._state_lock:
            return super().pass_input(pass_id)

    def begin_pass(self, inputs: Observation) -> None:
        with self._state_lock:
            super().begin_pass(inputs)

    def cached(self, pass_id: str, key: str) -> SemanticRecord | None:
        with self._state_lock:
            return super().cached(pass_id, key)

    def remember(self, pass_id: str, key: str, record: SemanticRecord) -> None:
        with self._state_lock:
            super().remember(pass_id, key, record)

    def apply_snapshot(
        self,
        *,
        expected: TargetSnapshot,
        replacement: TargetSnapshot,
        effect_root: str,
    ) -> TargetSnapshot:
        with self._state_lock:
            return super().apply_snapshot(
                expected=expected, replacement=replacement, effect_root=effect_root
            )

    def finish_pass(self, pass_id: str, result: SemanticRecord) -> None:
        """Atomically retain a native terminal result and publish its verified state."""
        with self._state_lock:
            state, active = self._read_state()
            inputs = self._pass_input(state, pass_id)
            records = state["passes"][pass_id]["records"]
            existing = records.get("result")
            if existing is not None:
                if self._load(existing) != result:
                    raise ValueError("completed learning work cannot be replaced")
                if state["pending_pass"] != pass_id:
                    # Historical retries cannot republish an older snapshot or
                    # clear the identity of a newer in-flight learning pass.
                    return
            if state["pending_pass"] != pass_id:
                raise RuntimeError("learning pass is not pending")
            terminal = learning_result(self, inputs, cast(LearningTerminal, result))
            if not terminal.adopted and terminal.strategy_after != inputs.target_snapshot:
                raise ValueError("unverified strategy cannot be published for serving")
            if active != terminal.strategy_after:
                raise RuntimeError("active strategy does not match the native terminal result")
            records["result"] = self._save(result)
            state["pending_pass"] = None
            self._write(state)

    def _admission(self, value: Mapping[str, Any], task_id: str) -> Observation:
        record = self._load(value)
        fields = {"task_id", "case", "adapter_id"}
        if (
            not isinstance(record, Observation)
            or record.kind != "learning.task-admission"
            or record.target_snapshot is None
            or record.target_snapshot.target != self.target
            or not isinstance(record.value, Mapping)
            or set(record.value)
            not in (fields | {"metric_id", "metric_root"}, fields | {"metric_roots"})
            or record.value["task_id"] != task_id
        ):
            raise ValueError("task admission is not bound to its task and profile")
        case_record = record_from_dict(thaw(record.value["case"]))
        if not isinstance(case_record, Observation) or case_record.kind != "learning.case":
            raise ValueError("task admission must retain its exact learning case")
        case = LearningCase(case_record.value["case_id"], case_record.value["payload"])
        if case.case_id != task_id or case.record != case_record:
            raise ValueError("task admission must retain its exact learning case")
        _text(record.value["adapter_id"], "adapter id")
        if "metric_roots" in record.value:
            roots = record.value["metric_roots"]
            if not isinstance(roots, Mapping) or len(roots) < 2:
                raise ValueError("task admission requires distinct metric ids")
            for metric_id, root in roots.items():
                _text(metric_id, "metric id")
                RecordRef(record_type="metric", root=root)
        else:
            _text(record.value["metric_id"], "metric id")
            RecordRef(record_type="metric", root=record.value["metric_root"])
        if record.source_refs != (case_record.ref, record.target_snapshot.ref):
            raise ValueError("task admission must retain its producing strategy")
        return record

    def _bindings(self, state: Mapping[str, Any]) -> Iterator[Binding]:
        for key, reference in state["task_admissions"].items():
            admission = self._admission(reference, key)
            yield "admission", key, admission.root, reference
        yield from super()._bindings(state)

    def _saved_admission(self, state: Mapping[str, Any], key: str) -> Observation | None:
        if self._index is None:
            entry = state["task_admissions"].get(key)
            return None if entry is None else self._admission(entry, key)
        rows = self._index.entries("admission", key)
        if not rows:
            return None
        _, _, root, reference = rows[0]
        admission = self._admission(reference, key)
        if admission.root != root:
            raise ValueError("task admission index root has changed")
        return admission

    def admit_task(
        self, case: LearningCase, *, adapter_id: str, metric: Metric | tuple[Metric, ...]
    ) -> Observation:
        """Durably pin a task before execution; retries retain the original snapshot."""
        if not isinstance(case, LearningCase):
            raise TypeError("ordinary tasks require LearningCase")
        _text(case.case_id, "task id")
        adapter_id = _text(adapter_id, "adapter id")
        binding = metric_binding(metric)
        with self._state_lock:
            state, active = self._read_state()
            admission = self._saved_admission(state, case.case_id)
            if admission is not None:
                if (
                    digest(admission.value["case"]) != digest(case.record.to_dict())
                    or admission.value["adapter_id"] != adapter_id
                    or any(admission.value.get(k) != v for k, v in binding.items())
                ):
                    raise ValueError("task id already names different inputs or scoring")
                return admission
            if self._feedback(state, case.case_id):
                raise ValueError("task id already has feedback without a concurrent admission")
            snapshot = self._serving_snapshot(state, active)
            admission = Observation(
                kind="learning.task-admission",
                target_snapshot=snapshot,
                value={
                    "task_id": case.case_id,
                    "case": case.record.to_dict(),
                    "adapter_id": adapter_id,
                    **binding,
                },
                source_refs=(case.record.ref, snapshot.ref),
            )
            ref = self._save(admission)
            if self._index is not None:
                self._index.append(("admission", case.case_id, admission.root, ref))
            else:
                state["task_admissions"][case.case_id] = ref
                self._write(state)
            return admission

    @staticmethod
    def _task_feedback(admission: Observation, measured: TaskMeasurement) -> Observation:
        measured.scores(admission.value.get("metric_roots") or (admission.value["metric_id"],))
        return Observation(
            kind="learning.feedback",
            target_snapshot=admission.target_snapshot,
            value={
                **dict(admission.value),
                "output": measured.output,
                "value": measured.value,
            },
            source_refs=(*admission.source_refs, admission.ref),
        )

    def complete_task(self, admission: Observation, measurement: TaskMeasurement) -> Observation:
        """Retain actual producing lineage even after a newer strategy is published."""
        if not isinstance(admission, Observation) or admission.kind != "learning.task-admission":
            raise ValueError("completion requires an exact task admission")
        if not isinstance(measurement, TaskMeasurement):
            raise TypeError("learning adapter must return TaskMeasurement")
        task_id = _text(admission.value["task_id"], "task id")
        with self._state_lock:
            state = self._read()
            if self._saved_admission(state, task_id) != admission:
                raise ValueError("completion does not match a recorded task admission")
            observation = self._task_feedback(admission, measurement)
            existing = self._feedback(state, task_id)
            if existing:
                if existing != (observation,):
                    raise ValueError("task id already names different feedback")
                return existing[0]
            self._append_feedback(state, task_id, observation)
            return observation

    def feedback(self, task_id: str | None = None) -> tuple[Observation, ...]:
        with self._state_lock:
            return super().feedback(task_id)

    def unused_feedback(self, consumed: Collection[str]) -> tuple[Observation, ...]:
        with self._state_lock:
            return super().unused_feedback(consumed)

    def _feedback(
        self, state: Mapping[str, Any], task_id: str | None, *, consumed: Collection[str] = ()
    ) -> tuple[Observation, ...]:
        observations = super()._feedback(state, task_id, consumed=consumed)
        for observation in observations:
            admission = self._saved_admission(state, observation.value["task_id"])
            if admission is None:
                continue
            expected = self._task_feedback(
                admission,
                TaskMeasurement(observation.value["output"], observation.value["value"]),
            )
            if observation != expected:
                raise ValueError("task feedback does not match its exact admission")
        return observations

    def record_feedback(self, observation: Observation) -> Observation:
        """Keep the serialized feedback contract; admitted tasks use complete_task."""
        with self._state_lock:
            state, active = self._read_state()
            if isinstance(observation, Observation) and isinstance(observation.value, Mapping):
                task_id = observation.value.get("task_id")
                if isinstance(task_id, str) and self._saved_admission(state, task_id) is not None:
                    existing = self._feedback(state, task_id)
                    if existing == (observation,):
                        return observation
                    raise ValueError("admitted task feedback requires complete_task")
            return self._record_feedback(state, active, observation)
