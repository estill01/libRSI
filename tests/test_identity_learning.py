"""Preserve canonical payloads on repeated, hostile-to-rounding host input."""

from __future__ import annotations

import json
from collections import UserDict
from dataclasses import replace

import pytest

from librsi import ArtifactRef, Claim, Outcome, record_from_dict, records, serialize_record
from librsi.identity import FrozenMap, canonical_json, freeze, thaw


def test_nested_frozen_payloads_and_custom_mappings_preserve_native_json():
    class Inspect(FrozenMap):
        def __getitem__(self, key):
            return "through the subclass" if key == "value" else super().__getitem__(key)

    class AlternateDict(dict):
        def items(self):
            raise AssertionError("use the registered mapping protocol on a subclass")

    raw = {"z": True, "a": -0.0, "b": [None, 1, 1.0, 2**63, "🌐", "café", 1e-120, {}, []]}
    actual = {
        "m": UserDict(raw),
        "a": AlternateDict(raw),
        "j": freeze(raw),
        "repeat": raw,
        "nested": (raw,),
    }
    expected = dict.fromkeys(("m", "a", "j", "repeat"), raw)
    expected["nested"] = [raw]
    assert canonical_json(actual) == json.dumps(
        expected, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    frozen = freeze(actual)
    assert canonical_json(frozen) == canonical_json(thaw(frozen)) == canonical_json(expected)
    assert list(frozen.items()) == [(k, frozen[k]) for k in sorted(expected)]
    assert dict(Inspect(dict(value="original")).items()) == {"value": "through the subclass"}
    raw["b"].append("later mutation")
    assert "later mutation" not in canonical_json(frozen)
    assert "later mutation" in canonical_json(actual)
    with pytest.raises(TypeError, match="string keys"):
        freeze([{"a": {1: "wrong"}}])
    with pytest.raises(ValueError, match="finite"):
        freeze([0, False, {"a": float("inf")}])
    nested = {"a": []}
    nested["a"].append(nested)
    with pytest.raises(ValueError, match="cycle"):
        canonical_json([actual, nested])


def test_one_use_mapping_skips_only_outer_fingerprint_and_keeps_nested_integrity(monkeypatch):
    artifact = ArtifactRef(artifact_id="blob", uri="memory://kept", metadata={"n": 0.0})
    other = replace(artifact, metadata={"n": -0.0})
    sample = Outcome(
        intent=Claim(statement="local").ref,
        status="supported",
        artifacts=(artifact, artifact, other),
    )
    wire = serialize_record(sample)
    seen = []
    method = records._DecodeCache.fingerprint

    def count(self, value):
        if type(value) is dict and value.get("$schema") == "librsi.record/v1":
            seen.append(value["record_type"])
        return method(self, value)

    monkeypatch.setattr(records._DecodeCache, "fingerprint", count)
    payload = json.loads(wire)
    first = record_from_dict(payload)
    assert seen == ["artifact"] * 3
    assert isinstance(first, Outcome)
    assert first.artifacts[0] is first.artifacts[1] and first.artifacts[1] is not first.artifacts[2]
    assert serialize_record(first) == wire
    payload["data"]["artifacts"][1]["data"]["uri"] = "memory://changed"
    with pytest.raises(ValueError, match="root does not match"):
        record_from_dict(payload)
    payload = json.loads(wire)
    payload["metadata"][0] = "not a field"
    with pytest.raises(TypeError, match="string keys"):
        record_from_dict(payload)
    payload = json.loads(wire)
    payload["root"] = "0" * 64
    with pytest.raises(ValueError, match="root does not match"):
        record_from_dict(payload)
