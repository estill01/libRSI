"""A bounded view of one existing learning pass. No owner, adapter or effect port."""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from .._storage import _MAGIC, decompress_bytes
from ..facade.learning_history import LearningAttempt, attempt
from ..facade.learning_inputs import _records
from ..improvement import ImprovementResult
from ..investigation import InvestigationResult, InvestigationWorkflow
from ..local.artifacts import _digest
from ..local.learning import _bound_record, _strategy_snapshot, _validate_bindings
from ..records import (
    ArtifactRef,
    Observation,
    Outcome,
    SemanticRecord,
    TargetRef,
    TargetSnapshot,
    record_from_dict,
)
from ..rsi import RSIResult
from ..runtime import RunState
from ..runtime.sqlite import _RuntimeReader
from ._native_bounds import MAX_EXPANDED, _host_types, builtin_records, runtime_scope
from .contracts import Document, require

_ARTIFACT = re.compile(r"records/[a-z0-9_-]+/[a-f0-9]{64}(?:\.[a-f0-9]{64})?\.json(?:\.zlib)?")
_MAX_FILES = 1024


def profile(content: bytes) -> Document:
    """Check bindings first. Sorting may inspect inputs. Selection verifies the full pass."""
    state = json.loads(content)
    require(isinstance(state, dict) and state.get("schema") in (1, 2), "Invalid profile")
    _validate_bindings(state, state["schema"], None)
    for key, row in state["passes"].items():
        require(
            0 < len(key) <= 4096
            and key == key.strip()
            and isinstance(row, dict)
            and set(row) == {"input", "records"}
            and isinstance(row["records"], dict),
            "Missing pass bindings",
        )
        key.encode()
    return state


class PassReader:
    """Exact pass bindings and six canonical child runs on one read transaction.

    Decoding a semantic record can cause nested records to be constructed.
    Gate the complete wire document before passing it to the native decoder.
    """

    def __init__(
        self,
        db: sqlite3.Connection,
        state: Document,
        directory: Path,
        read: Callable[[Path, int], bytes],
    ) -> None:
        self.db = db
        self.state = state
        self.target = TargetRef(target_id=state["profile_id"], kind="adaptive-strategy")
        self.directory = directory
        self.read = read
        self.remaining = MAX_EXPANDED
        self.files = 0
        self.runs: dict[str, RunState] = {}
        self._cache: dict[tuple[str, str], SemanticRecord] = {}

    @property
    def runtime(self) -> PassReader:
        return self

    def snapshot(self, configuration: Mapping[str, Any]) -> TargetSnapshot:
        return _strategy_snapshot(self.target, configuration)

    def resume(self, run_id: str) -> RunState | None:
        if run_id in self.runs:
            return self.runs[run_id]
        if not self.db.execute("SELECT 1 FROM runtime_runs WHERE run_id=?", (run_id,)).fetchone():
            return None
        self.remaining = runtime_scope(self.db, run_id, self.remaining)
        history = _RuntimeReader(self.db)._read_snapshot(run_id)
        if history is None:
            raise ValueError("Missing learning history")
        self.runs[run_id] = history.state
        return history.state

    def _blob(self, value: Document) -> tuple[ArtifactRef, bytes]:
        self.files += 1
        require(self.files <= _MAX_FILES, "Too many profile records")
        builtin_records(value)
        ref = record_from_dict(value)
        if not isinstance(ref, ArtifactRef) or not _ARTIFACT.fullmatch(ref.artifact_id):
            raise ValueError("Expected a canonical learning artifact")
        path = self.directory / "artifacts" / ref.artifact_id
        require(ref.uri == path.as_uri(), "Unexpected learning artifact location")
        raw = self.read(path, self.remaining)
        require(_digest(raw) == ref.content_digest, "Stale learning artifact")
        stored = len(raw)
        if ref.artifact_id.endswith(".zlib"):
            size = int.from_bytes(raw[len(_MAGIC) : len(_MAGIC) + 4])
            require(size <= self.remaining, "Learning record is too large")
            raw = decompress_bytes(raw)
        self.remaining -= max(stored, len(raw))
        require(self.remaining >= 0, "Learning history is too large")
        return ref, raw

    def _load(self, value: Document) -> SemanticRecord:
        ref, raw = self._blob(value)
        if external := _host_types():
            builtin_records(json.loads(raw), external)
        return _bound_record(ref, raw)

    def cached(self, pass_id: str, key: str) -> SemanticRecord | None:
        records = self.state["passes"][pass_id]["records"]
        if key not in records:
            return None
        if (pass_id, key) not in self._cache:
            self._cache[pass_id, key] = self._load(records[key])
        return self._cache[pass_id, key]

    def inputs(self, key: str) -> Observation:
        row = self._load(self.state["passes"][key]["input"])
        if (
            not isinstance(row, Observation)
            or row.kind != "learning.pass"
            or row.value["pass_id"] != key
            or row.target_snapshot is None
            or row.target_snapshot.target != self.target
            or self.snapshot(row.target_snapshot.state) != row.target_snapshot
        ):
            raise ValueError("Different pass or profile")
        version = row.value.get("learning_version")
        sequence = row.value.get("sequence")
        if version is not None or sequence is not None:
            require(
                (version is None or (type(version) is int and version in (2, 3)))
                and type(sequence) is int
                and sequence > 0,
                "Unsupported learning pass",
            )
        configuration = row.value["configuration"]
        allowance = configuration["policy"]["max_candidates"]
        require(
            type(allowance) is int
            and 2 <= allowance <= 128
            and len(row.value["training"]) * (allowance + 1) <= _MAX_FILES
            and len(row.value.get("history", ())) <= 128
            and type(configuration["activate"]) is bool
            and type(configuration["policy"]["minimum_effect"]) in {int, float}
            and type(row.value.get("follow_up_depth", 0)) is int
            and row.value["shadow"] == configuration["shadow"]
            and row.value["verification"] == configuration["verification"],
            "Unsupported learning input shape",
        )
        return row

    def predecessor(self, inputs: Observation) -> Observation | None:
        """Only a frozen follow-up with matching source references establishes a link."""
        key = inputs.value["configuration"].get("follow_up_to")
        if key is None:
            return None
        prior = self.inputs(key)
        feedback = _records(inputs, "history")[-1]
        result = self.cached(key, "result")
        require(
            key != inputs.value["pass_id"]
            and prior.target_snapshot == inputs.target_snapshot
            and isinstance(feedback, Observation)
            and feedback.kind == "learning.attempt-feedback"
            and feedback.value["pass_id"] == key
            and feedback.ref in inputs.source_refs
            and result is not None
            and feedback.source_refs[:2] == (prior.ref, result.ref)
            and prior.value["training"] == inputs.value["training"]
            and prior.value.get("sequence", 0) < inputs.value["sequence"],
            "Unbound predecessor",
        )
        return prior

    def inspect(self, key: str) -> LearningAttempt:
        active = self._load(self.state["active"])
        require(
            isinstance(active, TargetSnapshot) and active.target == self.target, "Wrong profile"
        )
        inputs = self.inputs(key)
        row = attempt(self, inputs)
        for action in row.operations:
            name = f"action:{action.action.root}"
            records = self.state["passes"][key]["records"]
            # Reuse the replayed result. Re-decoding the same action can be
            # expensive. Compare the entire canonical envelope, including metadata.
            recovery = name + ":verification-v2"
            ref, raw = self._blob(records[recovery if recovery in records else name])
            _bound_record(ref, raw, expected=action)

        if row.result is None:
            require(self.state["pending_pass"] == key, "Missing pass result")
            return row
        native = row.result.native
        if isinstance(native, Outcome):
            # learning_result already checked the failed reflection or proposal.
            return row
        require(row.proposal is not None, "Missing originating proposal")

        def completed(suffix: str, result: SemanticRecord, settled: RunState | None = None) -> None:
            state = self.runs[f"{key}:{suffix}"]
            if isinstance(result, InvestigationResult):
                # A failed runtime binds the action and failure, not a completed
                # investigation result. Rebuild the exact terminal settlement.
                require(state.status in {"completed", "failed", "cancelled"}, "Unsettled run")
                restored = InvestigationWorkflow().resume(result.investigation, state)
                require(
                    not restored.transitions and restored.progress.result == result,
                    "Investigation settlement differs from replay",
                )
                return
            if settled is not None:
                # A failed governance or application run has no run-completed
                # outcome. Its terminal frontier must equal the state already
                # replayed by the native result decoder, including the failure.
                if state.status == "failed":
                    require(state == settled, "Failed action differs from replay")
                    return
                _same_actions(state, settled)
            require(
                state.outcome is not None and result.ref in state.outcome.lineage,
                "Terminal result differs from replay",
            )

        if isinstance(native, RSIResult):
            completed("governance", native.request, native.governance.settled_state)
            if native.application is not None:
                completed(
                    "activation:application",
                    native.application.request,
                    native.application.settled_state,
                )
        improvement = native.request.improvement if isinstance(native, RSIResult) else native
        if isinstance(improvement, ImprovementResult):
            completed("improvement", improvement)
            for iteration in improvement.iterations:
                completed("investigate", iteration.proposal.investigation)
        elif isinstance(improvement, InvestigationResult):
            completed("investigate", improvement)
        return row


def _same_actions(current: RunState, settled: RunState) -> None:
    # A settled state precedes the workflow's final run-completed event.
    require(
        current.run == settled.run and current.results == settled.results,
        "Decision and recorded actions differ",
    )
