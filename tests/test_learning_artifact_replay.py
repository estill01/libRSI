"""An action can be reused only after independently replaying and matching its bytes."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from librsi import (
    Action,
    ActionResult,
    ArtifactRef,
    Goal,
    LocalLearningStore,
    Run,
    RuntimeEngine,
    record_from_dict,
    serialize_record,
)
from librsi._storage import decompress_bytes
from librsi.local import learning


@pytest.mark.parametrize("compressed", [False, True])
def test_learning_copy_verifies_replayed_result_without_decoding_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, compressed: bool
) -> None:
    run = Run(run_id="work", intent=Goal(statement="Check sample").ref)
    start = RuntimeEngine.start(run)
    action = Action(run=run.ref, action_id="a", kind="sample")
    request = RuntimeEngine.request(start.state, action)
    result = ActionResult(
        action=action,
        disposition="succeeded",
        payload={"report": "verified" * 1024},
        metadata={"observer": "one"},
    )
    paid = RuntimeEngine.submit(request.state, result)
    assert start.transition and request.transition and paid.transition
    with LocalLearningStore(
        tmp_path, profile_id="sample", initial_configuration={"gain": 0}, compress=compressed
    ) as store:
        store.runtime.append_batch((start.transition, request.transition, paid.transition))
        ref = record_from_dict(store._save(result))
        assert isinstance(ref, ArtifactRef) and ref.artifact_id.endswith(".zlib") == compressed
    with LocalLearningStore(tmp_path, profile_id="sample") as reopened:
        state = reopened.runtime.resume("work")
        assert state is not None
        (expected,) = state.results
        raw = reopened.artifacts.get(ref)
        content = decompress_bytes(raw) if compressed else raw
        assert content == serialize_record(expected).encode()
        assert learning._bound_record(ref, content) == expected

    def unexpected_decode(_: str) -> None:
        pytest.fail("a second full decode is unnecessary after exact replay")

    monkeypatch.setattr(learning, "deserialize_record", unexpected_decode)
    assert learning._bound_record(ref, content, expected=expected) is expected
    changed = replace(expected, metadata={"observer": "two"})
    assert changed.root == expected.root
    for altered in (content + b" ", serialize_record(changed).encode()):
        with pytest.raises(ValueError, match="bytes"):
            learning._bound_record(ref, altered, expected=expected)

    stem = f"records/action_result/{expected.root}"
    wrong_name = replace(ref, artifact_id=f"{stem}.{'0' * 64}.json")
    with pytest.raises(ValueError, match="name"):
        learning._bound_record(wrong_name, content, expected=expected)
    if not compressed:
        digest = hashlib.sha256(content).hexdigest()
        tagged = replace(ref, artifact_id=f"{stem}.{digest}.json")
        assert learning._bound_record(tagged, content, expected=expected) is expected
