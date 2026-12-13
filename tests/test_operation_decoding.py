from dataclasses import replace

import pytest

from librsi import TargetRef
from librsi._operation import action_record, decoding_scope
from librsi.identity import FrozenMap


def test_only_exact_frozen_payloads_are_shared_inside_a_single_dispatch() -> None:
    record = TargetRef(target_id="item")
    payload = FrozenMap(record.to_dict())
    mutable = record.to_dict()
    with decoding_scope():
        first = action_record(payload)
        assert action_record(payload) is first
        assert action_record(mutable) is not first
        mutable["data"]["target_id"] = "another"
        with pytest.raises(ValueError, match="root"):
            action_record(mutable)
        with pytest.raises(ValueError, match="root"):
            action_record(FrozenMap(mutable))
        other = replace(record, metadata={"source": "changed"})
        assert other.root == record.root
        assert action_record(FrozenMap(other.to_dict())).metadata == other.metadata
        with decoding_scope():
            assert action_record(payload) is not first
        assert action_record(payload) is first
    assert action_record(payload) is not first
