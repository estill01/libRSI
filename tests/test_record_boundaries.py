"""The record reader must keep the same evidence distinctions as the writer."""

from __future__ import annotations

import json
from copy import deepcopy

import pytest

from librsi import (
    ArtifactRef,
    Claim,
    Evidence,
    Outcome,
    deserialize_record,
    record_from_dict,
    serialize_record,
)
from librsi.identity import canonical_json


def outcome() -> Outcome:
    item = ArtifactRef(artifact_id="one", uri="memory://one")
    return Outcome(intent=Claim(statement="Report").ref, status="supported", artifacts=(item, item))


def test_duplicate_record_members_fail_before_a_later_equal_value_can_win() -> None:
    saved = serialize_record(outcome())
    assert saved.count('"artifact_id":"one"') == 2
    for prefix in ('"artifact_id":"two"', '"artifact_id":"one"', '"artif\\u0061ct_id":"two"'):
        changed = saved.replace('"artifact_id":"one"', prefix + ',"artifact_id":"one"', 1)
        assert json.loads(changed) == json.loads(saved)
        with pytest.raises(ValueError, match="duplicate"):
            deserialize_record(changed)
    assert serialize_record(deserialize_record(saved)) == saved


def test_nested_version_is_an_integer_and_later_copies_are_rechecked() -> None:
    original = outcome().to_dict()
    for alias in (True, 1.0):
        data = deepcopy(original)
        data["data"]["artifacts"][1]["schema_version"] = alias
        assert data == original
        with pytest.raises(ValueError, match="version"):
            record_from_dict(data)
        with pytest.raises(ValueError, match="version"):
            deserialize_record(canonical_json(data))


def test_unknown_envelope_members_cannot_disappear_when_reading_a_record() -> None:
    item = outcome().to_dict()
    evidence = Evidence(evidence_type="metrics", data={"bytes": 4}).to_dict()
    for record, inner in (
        (item, item),
        (item, item["data"]["intent"]),
        (item, item["data"]["artifacts"][1]),
        (evidence, evidence["data"]["data"]),
    ):
        inner["extra_measurement"] = -1
        with pytest.raises(ValueError, match="unexpected"):
            record_from_dict(record)
        del inner["extra_measurement"]
        assert serialize_record(record_from_dict(record)) == canonical_json(record)


def test_non_string_mapping_keys_cannot_collapse_on_a_valid_root() -> None:
    original = Evidence(evidence_type="metric", data={"2": "last"}).to_dict()
    for fields in ({2: "first", "2": "last"}, {2: "last"}):
        document = deepcopy(original)
        document["data"]["data"]["items"] = fields
        with pytest.raises(TypeError, match="string keys"):
            record_from_dict(document)


def test_record_cache_keeps_python_metadata_distinct_even_when_ascii_escapes_match() -> None:
    doc = outcome().to_dict()
    values = ("\U0001f3b2", "\ud83c\udfb2")
    assert json.dumps(values[0]) == json.dumps(values[1]) and values[0] != values[1]
    for artifact, text in zip(doc["data"]["artifacts"], values, strict=True):
        artifact["metadata"] = {"note": text}
    loaded = record_from_dict(doc)
    assert isinstance(loaded, Outcome)
    assert tuple(item.metadata["note"] for item in loaded.artifacts) == values
    assert loaded.to_dict() == doc


def test_old_absent_metadata_and_data_schema_markers_remain_readable() -> None:
    saved = outcome().to_dict()
    saved.pop("metadata")
    assert record_from_dict(saved) == outcome()
    tagged = Evidence(
        evidence_type="report",
        data={"$schema": "librsi.ref/v1", "record_type": "report", "unrestricted": 3},
    )
    assert deserialize_record(serialize_record(tagged)) == tagged
