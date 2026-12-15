"""Bound work in the wire reader without conflating metadata or untrusted mappings."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest

from librsi import (
    ArtifactRef,
    Claim,
    Evidence,
    Outcome,
    SemanticRecord,
    deserialize_record,
    records,
    serialize_record,
)


def test_large_parsed_measurement_does_not_hash_each_bin(monkeypatch: pytest.MonkeyPatch) -> None:
    series = Evidence(
        evidence_type="measurements",
        data={"bins": [{"n": i, "value": 0.25 * i} for i in range(4096)]},
    )
    document = serialize_record(series)
    calls = 0

    def counted(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        return hashlib.sha256(*args, **kwargs)

    monkeypatch.setattr(records, "hashlib", SimpleNamespace(sha256=counted))
    reader = records._DecodeCache()
    first = reader.deserialize(document)
    second = reader.deserialize(document)
    assert second is first
    assert serialize_record(second) == document
    assert reader.fingerprints == {}
    assert calls < 16


def test_exact_parsed_content_can_repeat_but_a_claimed_root_cannot_hide_a_changed_row() -> None:
    item = ArtifactRef(artifact_id="sample", uri="memory://stored", metadata={"name": "café"})
    document = Outcome(
        intent=Claim(statement="calibration").ref, status="supported", artifacts=(item, item)
    ).to_dict()
    reader = records._DecodeCache()
    original = reader.deserialize(json.dumps(document))
    assert isinstance(original, Outcome)
    assert original.artifacts[0] is original.artifacts[1]
    assert original is reader.deserialize(json.dumps(document, sort_keys=True, ensure_ascii=False))
    nested = document["data"]["artifacts"][1]
    nested["metadata"]["name"] = "cafe\u0301"
    changed = reader.deserialize(json.dumps(document))
    assert isinstance(changed, Outcome)
    assert changed.artifacts[1].root == original.artifacts[0].root
    assert changed.artifacts[1].metadata["name"] != original.artifacts[0].metadata["name"]
    nested["data"]["uri"] = "memory://elsewhere"
    with pytest.raises(ValueError, match="root does not match"):
        reader.deserialize(json.dumps(document))
    assert reader.deserialize(serialize_record(original)) is original


def test_public_read_skips_only_the_one_use_outer_fingerprint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = []
    ordinary = records._ParsedCache.fingerprint

    def observe(cache: records._ParsedCache, value: Any) -> bytes:
        if isinstance(value, dict) and value.get("$schema") == "librsi.record/v1":
            seen.append(value["record_type"])
        return ordinary(cache, value)

    monkeypatch.setattr(records._ParsedCache, "fingerprint", observe)
    artifact = ArtifactRef(artifact_id="log", uri="memory://stored", metadata={"epoch": 1})
    source = Outcome(
        intent=Claim(statement="sample").ref,
        status="supported",
        artifacts=(artifact, artifact),
    ).to_dict()
    wire = json.dumps(source)
    result = deserialize_record(wire)
    assert isinstance(result, Outcome) and result.artifacts[0] is result.artifacts[1]
    assert seen == [artifact.record_type, artifact.record_type]
    reader = records._DecodeCache()
    cached = reader.deserialize(wire)
    assert reader.deserialize(wire) is cached
    assert seen.count("outcome") == 2

    second = source["data"]["artifacts"][1]
    second["metadata"]["epoch"] = True
    changed = deserialize_record(json.dumps(source))
    assert isinstance(changed, Outcome) and changed.root == result.root
    assert type(changed.artifacts[0].metadata["epoch"]) is int
    assert changed.artifacts[1].metadata["epoch"] is True
    second["data"]["uri"] = "memory://different"
    with pytest.raises(ValueError, match="root does not match"):
        deserialize_record(json.dumps(source))
    with pytest.raises(ValueError, match="root does not match"):
        deserialize_record(wire.replace(result.root, "0" * 64))


def test_parser_reuse_does_not_weaken_validation_for_caller_owned_mappings() -> None:
    reader = records._DecodeCache()
    value = Evidence(evidence_type="report", data={"1": 9})
    assert reader.deserialize(serialize_record(value)) == value
    mapping = value.to_dict()
    mapping["data"]["data"]["items"] = {1: 9}
    assert json.loads(json.dumps(mapping)) == value.to_dict()
    with pytest.raises(TypeError, match="string keys"):
        reader.decode(mapping)
    mapping["data"]["data"]["items"] = {"1": 9}
    assert reader.decode(mapping) == value
    mapping["data"]["data"]["items"]["1"] = 10
    with pytest.raises(ValueError, match="root does not match"):
        reader.decode(mapping)


def test_deep_record_chains_bound_repeated_json_work_and_validate_the_leaf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @dataclass(frozen=True, kw_only=True)
    class Branch(SemanticRecord):
        RECORD_TYPE: ClassVar[str] = "test-branch"
        child: SemanticRecord

    monkeypatch.setitem(records._RECORD_TYPES, "test-branch", Branch)
    tree: SemanticRecord = Claim(statement="α" * 40_000)
    for _ in range(48):
        tree = Branch(child=tree)
    document = serialize_record(tree)
    size = 0
    write = records._dump_prepared

    def count(value: Any) -> str:
        nonlocal size
        text = write(value)
        size += len(text)
        return text

    monkeypatch.setattr(records, "_dump_prepared", count)
    result = deserialize_record(document)
    assert result == tree
    assert size <= 8 * len(document)
    with pytest.raises(ValueError, match="root does not match"):
        deserialize_record(document.replace("α", "β", 1))
