"""Record projections must retain the precise reference bytes and reject invalid inputs."""

from __future__ import annotations

import json
from collections import UserDict
from dataclasses import replace
from typing import Any

import pytest

from librsi import (
    Action,
    ActionResult,
    Claim,
    Goal,
    Outcome,
    RecordRef,
    Run,
    RuntimeEngine,
    SemanticRecord,
    deserialize_record,
    identity,
    records,
    serialize_record,
)
from librsi.identity import FrozenMap, canonical_json


def trace() -> list[SemanticRecord]:
    run = Run(run_id="thermal", intent=Goal(statement="Reduce absolute error").ref)
    started = RuntimeEngine.start(run)
    action = Action(
        action_id="review",
        run=run.ref,
        kind="review",
        payload={
            "trace": [
                {"ref": str(i), "value": [True, 1, 1.0, 0.0, -0.0, 10**33, "Δ"]} for i in range(128)
            ]
        },
        metadata={"line": 4, "names": ["hello", {"label": "élève"}]},
    )
    issued = RuntimeEngine.request(started.state, action)
    settled = RuntimeEngine.submit(
        issued.state,
        ActionResult(action=action, disposition="succeeded", payload={"report": action.payload}),
    )
    closed = RuntimeEngine.complete(settled.state, Outcome(intent=run.intent, status="validated"))
    result: list[SemanticRecord] = [run]
    for update in (started, issued, settled, closed):
        step = update.transition
        assert step
        result.extend([step.event, step.next_state, step])
    return result


def test_projection_bytes_match_an_independent_json_encoder_without_revalidating_each_subtree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = trace()
    expected = [
        json.dumps(
            r.to_dict(), ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
        )
        for r in rows
    ]
    assert all(serialize_record(deserialize_record(s)) == s for s in expected)
    visits = 0
    original = identity._json_value

    def count(value: Any, *args: Any) -> Any:
        nonlocal visits
        if value == "Δ":
            visits += 1
        return original(value, *args)

    monkeypatch.setattr(identity, "_json_value", count)
    encoder = records._RecordEncoder()
    actual = [encoder.serialize(r) for r in rows]
    assert actual == expected
    assert visits <= 128


def test_overridden_record_and_reference_writers_receive_normal_validation() -> None:
    class Custom(Claim):
        def to_dict(self) -> dict[str, Any]:
            return {"custom": UserDict({"key": "converted"}), "payload": FrozenMap({"count": 2})}

    class Invalid(Claim):
        def to_dict(self) -> dict[str, Any]:
            return {"measurement": {4: 12}}

    class BadRef(RecordRef):
        def to_dict(self) -> Any:
            return {"payload": {5: 4}}

    class CustomRef(RecordRef):
        def to_dict(self) -> Any:
            return {"payload": UserDict({"key": "kept"})}

    assert (
        serialize_record(Custom(statement="label"))
        == '{"custom":{"key":"converted"},"payload":{"count":2}}'
    )
    with pytest.raises(TypeError, match="string keys"):
        serialize_record(Invalid(statement="label"))
    ref = Goal(statement="test").ref
    item = Outcome(intent=ref, status="done")
    custom = replace(item, intent=CustomRef(ref.record_type, ref.root))
    assert serialize_record(custom) == canonical_json(custom.to_dict())
    object.__setattr__(ref, "to_dict", lambda: {"value": {1: "invalid"}})
    with pytest.raises(TypeError, match="string keys"):
        serialize_record(item)
    object.__setattr__(item, "intent", BadRef(ref.record_type, ref.root))
    with pytest.raises(TypeError, match="string keys"):
        serialize_record(item)


def test_composed_records_do_not_hide_non_text_keys_in_maps_or_metadata() -> None:
    class Unchecked(FrozenMap):
        def items(self) -> Any:
            return [(1, "result")]

        def to_dict(self) -> dict[str, Any]:
            return {"value": {1: "lost"}}

    for field in ("metadata", "payload"):
        action = Action(action_id="a", run=RecordRef("run", "1" * 64), kind="test")
        object.__setattr__(action, field, Unchecked({"test": 1}))
        with pytest.raises(TypeError, match="string keys"):
            serialize_record(action)


def test_nonfinite_and_deep_custom_outputs_use_checked_encoding() -> None:
    class Export(Claim):
        def to_dict(self) -> dict[str, Any]:
            return output

    item = Export(statement="deep custom document")
    output: dict[str, Any] = {"value": [None, True, 1.0, -0.0, "ok"]}
    for _ in range(1200):
        output = {"next": output}
    assert serialize_record(item) == canonical_json(output)
    output = {"value": float("nan")}
    with pytest.raises(ValueError, match="finite"):
        serialize_record(item)
    output = {"value": {}}
    output["value"]["cycle"] = output
    with pytest.raises(ValueError, match="cycle"):
        serialize_record(item)
