"""Single-owner application bindings for adaptive strategies and task feedback.

Workflow status stays in the ordinary RuntimeStore. This file owns only the
consumer's current configuration and immutable input/output references.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Collection, Iterator, Mapping
from pathlib import Path
from typing import Any

from .._storage import compress_bytes, decompress_bytes
from ..identity import canonical_json, digest
from ..records import (
    ArtifactRef,
    Observation,
    RecordRef,
    SemanticRecord,
    TargetRef,
    TargetSnapshot,
    deserialize_record,
    record_from_dict,
    serialize_record,
)
from ..runtime import SQLiteRuntimeStore
from .artifacts import LocalArtifactStore, _artifact_path
from .task_index import Binding, TaskIndex


def _text(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{label} must be nonempty normalized text")
    return value


def _timing_independent(content: bytes, record: SemanticRecord) -> str:
    """Compare interrupted writes without ignoring arbitrary record metadata."""
    payload = json.loads(content)
    field = "learning_operation" if record.record_type == "action_result" else "operation"
    expected_scope = "host-action-inclusive" if field == "learning_operation" else "adapter-call"
    metadata = payload.get("metadata", {})
    timing = metadata.get(field)
    if (
        (
            field == "learning_operation"
            or (
                isinstance(record, Observation)
                and record.kind in {"learning.measurement", "learning.measurement-failure"}
            )
        )
        and isinstance(timing, dict)
        and timing.get("scope") == expected_scope
        and all(
            type(timing.get(k)) in (float, int) and timing[k] >= 0
            for k in ("wall_seconds", "process_cpu_seconds")
        )
    ):
        del timing["wall_seconds"], timing["process_cpu_seconds"]
    return canonical_json(payload)


def _strategy_snapshot(target: TargetRef, configuration: Mapping[str, Any]) -> TargetSnapshot:
    if not isinstance(configuration, Mapping) or not configuration:
        raise ValueError("strategy configuration must be a nonempty JSON object")
    return TargetSnapshot(
        target=target,
        revision=digest(configuration),
        state=configuration,
    )


def _bound_record(
    ref: ArtifactRef, content: bytes, *, expected: SemanticRecord | None = None
) -> SemanticRecord:
    """Check a verified, expanded artifact against its name and optional replay.

    Supply expected only from an independently verified native history. Reuse
    that record after comparing every byte, including non-identity metadata.
    """
    compressed = ref.artifact_id.endswith(".zlib")
    if expected is None:
        record = deserialize_record(content.decode("utf-8"))
    else:
        if serialize_record(expected).encode("utf-8") != content:
            raise ValueError("learning artifact bytes differ from runtime replay")
        record = expected
    stem = f"records/{record.record_type}/{record.root}"
    name = f"{stem}.json.zlib" if compressed else f"{stem}.json"
    if (
        ref.artifact_id != name
        and ref.artifact_id != f"{stem}.{hashlib.sha256(content).hexdigest()}.json"
    ):
        raise ValueError("profile artifact does not name its canonical record")
    return record


def _validate_bindings(value: dict[str, Any], schema: int, index_scope: str | None) -> None:
    """Shared profile contract for the durable owner and read-only inspection."""
    fields = {
        "schema",
        "profile_id",
        "initial",
        "active",
        "last_effect",
        "feedback",
        "passes",
        "pending_pass",
    }
    if schema == 2:
        fields.add("task_admissions")
    if isinstance(value, dict) and "task_index" in value:
        fields.add("task_index")
        RecordRef(record_type="observation", root=value["task_index"])
        if value.get("feedback") or value.get("task_admissions"):
            raise ValueError("profile cannot mix indexed and embedded task bindings")
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or (index_scope is not None and value.get("task_index") != index_scope)
        or type(value["schema"]) is not int
        or value["schema"] != schema
        or not isinstance(value["passes"], dict)
        or not isinstance(value["feedback"], list)
        or not isinstance(value.get("task_admissions", {}), dict)
    ):
        raise ValueError("unsupported learning profile bindings")
    pending = value["pending_pass"]
    if pending is not None and (not isinstance(pending, str) or pending not in value["passes"]):
        raise ValueError("pending learning pass lost its input binding")


class LocalLearningStore:
    """Persist one consumer profile; callers serialize all use of its directory.

    Reopening with a different profile or initial configuration rejects. Completed
    records are immutable. An external host effect interrupted before its result
    is recorded may execute again; this adapter does not promise exactly-once I/O.
    """

    _schema = 1

    def __init__(
        self,
        directory: str | Path,
        *,
        profile_id: str,
        initial_configuration: Mapping[str, Any] | None = None,
        compress: bool = False,
        indexed: bool = False,
    ) -> None:
        if type(indexed) is not bool:
            raise TypeError("indexed must be a boolean")
        self._index: TaskIndex | None = None
        if type(compress) is not bool:
            raise TypeError("compress must be a boolean")
        self._compress = compress
        self._closed = False
        self._durable_directories: set[Path] = set()
        self._profile_sync_pending = True
        self.profile_id = _text(profile_id, "profile id")
        self.directory = Path(directory).expanduser().resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.target = TargetRef(target_id=profile_id, kind="adaptive-strategy")
        self.artifacts = LocalArtifactStore(self.directory / "artifacts")
        self._path = self.directory / "profile.json"
        if self._path.exists():
            state = self._read()
            if initial_configuration is not None:
                seed = self._load(state["initial"])
                if seed != self.snapshot(initial_configuration):
                    raise ValueError("profile initial configuration has changed")
        else:
            if initial_configuration is None:
                raise ValueError("a new profile requires an initial configuration")
            initial = self._save(self.snapshot(initial_configuration))
            self._write(
                {
                    "schema": self._schema,
                    **({"task_admissions": {}} if self._schema == 2 else {}),
                    "profile_id": profile_id,
                    "initial": initial,
                    "active": initial,
                    "last_effect": None,
                    "feedback": [],
                    "passes": {},
                    "pending_pass": None,
                }
            )
            state = self._read()
        self.runtime = SQLiteRuntimeStore(self.directory / "runtime.sqlite", compress=compress)
        try:
            if "task_index" in state:
                self._index = TaskIndex(
                    self.directory, state["task_index"], self.profile_id, self._schema
                )
            elif indexed:
                self._migrate_index(state)
        except BaseException:
            self.close()
            raise

    @property
    def indexed(self) -> bool:
        return self._index is not None

    def _bindings(self, state: Mapping[str, Any]) -> Iterator[Binding]:
        rows = self._feedback(state, None)
        for entry, row in zip(state["feedback"], rows, strict=True):
            yield "feedback", entry["task_id"], row.root, entry["record"]

    def _migrate_index(self, state: dict[str, Any]) -> None:
        """Flush and verify a complete index before publishing the profile reference."""
        index = TaskIndex(
            self.directory,
            digest(state),
            self.profile_id,
            self._schema,
            seed=tuple(self._bindings(state)),
        )
        try:
            with index.path.open("rb") as stream:
                os.fsync(stream.fileno())
            self._sync_directories(index.path.parent)
            state.update(task_index=index.scope, feedback=[])
            if self._schema == 2:
                state["task_admissions"] = {}
            self._write(state)
            self._index = index
        except BaseException:
            index.close()
            raise

    def _require_open(self) -> None:
        if self._closed:
            raise RuntimeError("learning store is closed")

    def __enter__(self) -> LocalLearningStore:
        self._require_open()
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        self.runtime.close()
        if self._index is not None:
            self._index.close()
        self._closed = True

    def snapshot(self, configuration: Mapping[str, Any]) -> TargetSnapshot:
        return _strategy_snapshot(self.target, configuration)

    def _sync_directories(self, directory: Path) -> None:
        """Persist entries through the first already-durable ancestor.

        The immediate parent is always synced after a rename. Newly created
        directory chains also require their parent entries to reach storage.
        Directory fsync must be supported by the selected local filesystem.
        """
        synced = []
        while True:
            already_durable = directory in self._durable_directories
            descriptor = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            synced.append(directory)
            if already_durable or directory.parent == directory:
                break
            directory = directory.parent
        self._durable_directories.update(synced)

    def _save(self, record: SemanticRecord) -> dict[str, Any]:
        """Publish immutable bytes before adding the reference to the profile."""
        content = serialize_record(record).encode("utf-8")
        name = f"records/{record.record_type}/{record.root}.json"
        # Reopening with another storage setting must not bypass conflicts, or
        # recompress an existing artifact using a different zlib version.
        for suffix in ("", ".zlib"):
            existing = _artifact_path(self.artifacts.directory, name + suffix)
            if not existing.exists():
                continue
            data = existing.read_bytes()
            previous = decompress_bytes(data) if suffix else data
            if previous != content:
                # A crash between the artifact and profile renames can leave
                # an unbound measurement. Retain both envelopes iff only the
                # clocks changed. Never overwrite the original's bytes.
                decoded = deserialize_record(previous.decode("utf-8"))
                if serialize_record(decoded).encode("utf-8") != previous or _timing_independent(
                    previous, record
                ) != _timing_independent(content, record):
                    raise ValueError("artifact id already names different content")
                name = f"records/{record.record_type}/{record.root}.{hashlib.sha256(content).hexdigest()}.json"
                data = content
            else:
                name += suffix
            break
        else:
            data = compress_bytes(content) if self._compress else content
            if data is not content:
                name += ".zlib"
        path = _artifact_path(self.artifacts.directory, name)
        if path != self.artifacts.directory / name:
            raise ValueError("learning record path must not be aliased")
        # The serialized caller or the concurrent owner's lock excludes all
        # other writers here. Only discard a temp file for this exact path.
        temporary = path.with_name(f".{path.name}.tmp")
        temporary.unlink(missing_ok=True)
        ref = self.artifacts.put(
            name,
            data,
            media_type="application/zlib" if name.endswith(".zlib") else "application/json",
        )
        with path.open("rb") as stream:
            os.fsync(stream.fileno())
        self._sync_directories(path.parent)
        return ref.to_dict()

    def _load(self, value: Mapping[str, Any]) -> SemanticRecord:
        ref = record_from_dict(dict(value))
        if not isinstance(ref, ArtifactRef):
            raise ValueError("profile binding must reference an immutable artifact")
        content = self.artifacts.get(ref)
        compressed = ref.artifact_id.endswith(".zlib")
        if compressed:
            content = decompress_bytes(content)
        return _bound_record(ref, content)

    def _read_state(self) -> tuple[dict[str, Any], TargetSnapshot]:
        self._require_open()
        if self._profile_sync_pending:
            # A prior rename may have succeeded without a confirmed directory
            # sync. Acknowledge neither reads nor retries until it is durable.
            with self._path.open("rb") as stream:
                os.fsync(stream.fileno())
            self._sync_directories(self._path.parent)
            self._profile_sync_pending = False
        value = json.loads(self._path.read_text(encoding="utf-8"))
        _validate_bindings(value, self._schema, self._index.scope if self._index else None)
        if value["profile_id"] != self.profile_id:
            raise ValueError("learning directory belongs to another profile")
        active = self._load(value["active"])
        if not isinstance(active, TargetSnapshot) or active.target != self.target:
            raise ValueError("active strategy belongs to another profile")
        return value, active

    def _read(self) -> dict[str, Any]:
        return self._read_state()[0]

    def _write(self, value: dict[str, Any]) -> None:
        self._require_open()
        temporary = self._path.with_suffix(".tmp")
        temporary.unlink(missing_ok=True)
        with temporary.open("x", encoding="utf-8") as stream:
            # This private index contains plain JSON loaded above and exact
            # artifact dictionaries. Avoid refreezing its entire history.
            stream.write(
                json.dumps(
                    value,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                    allow_nan=False,
                )
            )
            stream.flush()
            os.fsync(stream.fileno())
        self._profile_sync_pending = True
        temporary.replace(self._path)
        self._sync_directories(self._path.parent)
        self._profile_sync_pending = False

    @property
    def active(self) -> TargetSnapshot:
        return self._read_state()[1]

    @property
    def pending_pass(self) -> str | None:
        return self._read()["pending_pass"]

    @property
    def pass_ids(self) -> tuple[str, ...]:
        return tuple(self._read()["passes"])

    def feedback(self, task_id: str | None = None) -> tuple[Observation, ...]:
        return self._feedback(self._read(), task_id)

    def unused_feedback(self, consumed: Collection[str]) -> tuple[Observation, ...]:
        """Exclude exact scored roots while preserving recorded feedback order."""
        return self._feedback(self._read(), None, consumed=consumed)

    def _feedback(
        self, state: Mapping[str, Any], task_id: str | None, *, consumed: Collection[str] = ()
    ) -> tuple[Observation, ...]:
        if self._index is None:
            entries = state["feedback"]
        else:
            entries = [
                {"task_id": key, "record": reference, "root": root}
                for _, key, root, reference in self._index.entries(
                    "feedback", task_id, consumed=consumed
                )
            ]
        result = []
        for entry in entries:
            key = entry["task_id"]
            if task_id is not None and key != task_id:
                continue
            record = self._load(entry["record"])
            if (
                not isinstance(record, Observation)
                or record.kind != "learning.feedback"
                or record.target_snapshot is None
                or record.target_snapshot.target != self.target
                or record.value["task_id"] != key
                or (self._index is not None and record.root != entry["root"])
            ):
                raise ValueError("feedback is not bound to its task and profile")
            if record.root not in consumed:
                result.append(record)
        return tuple(result)

    def _append_feedback(self, state: dict[str, Any], task_id: str, row: Observation) -> None:
        ref = self._save(row)
        if self._index is not None:
            self._index.append(("feedback", task_id, row.root, ref))
        else:
            state["feedback"].append({"task_id": task_id, "record": ref})
            self._write(state)

    def record_feedback(self, observation: Observation) -> Observation:
        state, active = self._read_state()
        return self._record_feedback(state, active, observation)

    def _record_feedback(
        self, state: dict[str, Any], active: TargetSnapshot, observation: Observation
    ) -> Observation:
        if not isinstance(observation, Observation) or observation.kind != "learning.feedback":
            raise ValueError("expected measured learning feedback")
        task_id = _text(observation.value["task_id"], "task id")
        existing = self._feedback(state, task_id)
        if existing:
            if len(existing) != 1 or serialize_record(existing[0]) != serialize_record(observation):
                raise ValueError("task id already names different feedback")
            return existing[0]
        if state["pending_pass"] is not None:
            raise RuntimeError("resume the pending learning pass before ordinary tasks")
        if observation.target_snapshot != active:
            raise ValueError("task feedback was measured under a stale strategy")
        if active.ref not in observation.source_refs:
            raise ValueError("feedback must retain its producing strategy")
        self._append_feedback(state, task_id, observation)
        return observation

    def pass_input(self, pass_id: str) -> Observation | None:
        state = self._read()
        return self._pass_input(state, pass_id) if pass_id in state["passes"] else None

    def _pass_input(self, state: Mapping[str, Any], pass_id: str) -> Observation:
        record = self._load(state["passes"][pass_id]["input"])
        if (
            not isinstance(record, Observation)
            or record.kind != "learning.pass"
            or record.value["pass_id"] != pass_id
            or record.target_snapshot is None
            or record.target_snapshot.target != self.target
        ):
            raise ValueError("learning pass input identity has changed")
        return record

    def begin_pass(self, inputs: Observation) -> None:
        if not isinstance(inputs, Observation) or inputs.kind != "learning.pass":
            raise ValueError("expected learning pass input binding")
        pass_id = _text(inputs.value["pass_id"], "pass id")
        state, active = self._read_state()
        if pass_id in state["passes"]:
            existing = self._pass_input(state, pass_id)
            if existing != inputs:
                raise ValueError("pass id already names different inputs")
            return
        if state["pending_pass"] is not None:
            raise RuntimeError("another learning pass is pending")
        if inputs.target_snapshot != active:
            raise ValueError("learning pass baseline is stale")
        state["passes"][pass_id] = {"input": self._save(inputs), "records": {}}
        state["pending_pass"] = pass_id
        self._write(state)

    def cached(self, pass_id: str, key: str) -> SemanticRecord | None:
        entry = self._read()["passes"][pass_id]["records"].get(key)
        return None if entry is None else self._load(entry)

    def remember(self, pass_id: str, key: str, record: SemanticRecord) -> None:
        state = self._read()
        records = state["passes"][pass_id]["records"]
        if key in records:
            if serialize_record(self._load(records[key])) != serialize_record(record):
                raise ValueError("completed learning work cannot be replaced")
            return
        if state["pending_pass"] != pass_id:
            raise RuntimeError("learning pass is not pending")
        records[key] = self._save(record)
        self._write(state)

    def finish_pass(self, pass_id: str, result: SemanticRecord) -> None:
        # The caller supplies the terminal result derived by the native workflows.
        self.remember(pass_id, "result", result)
        state = self._read()
        if state["pending_pass"] not in {None, pass_id}:
            raise RuntimeError("another learning pass is pending")
        state["pending_pass"] = None
        self._write(state)

    def apply_snapshot(
        self,
        *,
        expected: TargetSnapshot,
        replacement: TargetSnapshot,
        effect_root: str,
    ) -> TargetSnapshot:
        """Host-side compare-and-swap; the runner owns native application authority.

        The current data and exact effect identity are written together, allowing
        a repeated native action to recover after an interrupted runtime append.
        """
        state, active = self._read_state()
        effect_root = RecordRef(record_type="action", root=effect_root).root
        if state["pending_pass"] is None:
            raise RuntimeError("strategy application requires a pending learning pass")
        if expected.target != self.target or replacement.target != self.target:
            raise ValueError("strategy effect belongs to another profile")
        if state["last_effect"] == effect_root:
            if active != replacement:
                raise ValueError("recorded strategy effect has drifted")
            return active
        if active != expected:
            raise ValueError("strategy effect baseline is stale")
        state["active"] = self._save(replacement)
        state["last_effect"] = _text(effect_root, "effect root")
        self._write(state)
        return replacement
