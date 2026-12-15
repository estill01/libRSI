"""One submission may decode an envelope once. Each later decision starts fresh."""

from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import replace
from typing import Any

import pytest

from librsi import RSICapabilityError, RSIWorkflow, TargetRef, records
from librsi._operation import action_record, decoding_scope
from librsi.identity import FrozenMap, thaw
from tests.block14_support import comparison_context
from tests.block17_support import (
    DeterministicGovernanceProvider,
    self_change_registry,
    self_change_request,
)


def test_an_interrupted_owner_cannot_leave_a_reusable_context() -> None:
    payload = FrozenMap(TargetRef(target_id="owner").to_dict())
    with pytest.raises(TimeoutError), decoding_scope():
        before = action_record(payload)
        saved = copy_context()
        assert action_record(payload) is before
        raise TimeoutError
    first = saved.run(action_record, payload)
    assert first == before and first is not before
    assert saved.run(action_record, payload) is not first


def test_a_copied_context_in_another_thread_cannot_read_or_seed_the_owner() -> None:
    own = FrozenMap(TargetRef(target_id="own").to_dict())
    other = FrozenMap(TargetRef(target_id="other").to_dict())
    with ThreadPoolExecutor(1) as pool, decoding_scope():
        entry = action_record(own)
        saved = copy_context()
        one, two = pool.submit(
            saved.run, lambda: (action_record(own), action_record(other))
        ).result()
        assert entry == one and entry is not one
        assert action_record(own) is entry
        assert action_record(other) is not two


@pytest.mark.slow
def test_external_submission_reuses_its_own_evaluation_and_revalidates_on_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = comparison_context(target_kind="improvement-policy-bundle")
    provider = DeterministicGovernanceProvider(context)
    workflow = RSIWorkflow(self_change_registry(provider, governance_posture="external"))
    snapshot = context.baseline_snapshot
    original = workflow.start(self_change_request(context), current_snapshot=snapshot).progress
    result = provider.experiment(original.state.pending_actions[0])
    evaluation = result.payload["evaluation"]
    decoded: list[records.SemanticRecord] = []
    read = records.record_from_dict

    def observed(data: Mapping[str, Any]) -> records.SemanticRecord:
        record = read(data)
        if record.root == evaluation["root"]:
            decoded.append(record)
        return record

    monkeypatch.setattr(records, "record_from_dict", observed)

    def submit(answer: Any, authority: str = "external") -> Any:
        return workflow.submit(
            original,
            answer,
            prior_snapshot=snapshot,
            current_snapshot=snapshot,
            authority=authority,
        )

    with pytest.raises(RSICapabilityError, match="authority"):
        submit(result, "automatic")
    assert not decoded
    accepted = submit(result)
    assert accepted.progress.state.pending_actions[0].kind == "evaluate-self-change-shadow"
    assert len(decoded) == 1
    assert submit(result) == accepted
    assert len(decoded) == 2 and decoded[0] is not decoded[1]
    changed = thaw(evaluation)
    changed["data"]["stage"] = "forward-shadow"
    with pytest.raises(ValueError):
        submit(replace(result, payload={"evaluation": changed}))
    assert submit(result) == accepted and len(decoded) == 3
    assert len(provider.experiment_actions) == 1
