"""Blind review handoff and local comparison. None of these replies are external."""

import io
import json
import zipfile
from hashlib import sha256

import pytest

from docs.implementation.audit.compatibility.compare import reference_answers
from docs.implementation.audit.compatibility.packet import MAX_REPLY, packet, review
from docs.implementation.audit.compatibility.panels import PUBLISHED, panel
from docs.implementation.audit.compatibility.reference import canonical, pin


def test_blind_archive_reproduces_every_input_without_case_names_or_answers():
    data = packet()
    assert data == packet()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert sorted(archive.namelist()) == [
            "LICENSE",
            "README.md",
            "SHA256SUMS",
            "contract.md",
            "inputs.json",
            "source-notes.md",
        ]
        sums = archive.read("SHA256SUMS").decode()
        assert sums == "".join(
            f"{sha256(archive.read(name)).hexdigest()}  {name}\n"
            for name in sorted(archive.namelist())
            if name != "SHA256SUMS"
        )
        inputs = json.loads(archive.read("inputs.json"))
        assert b"## Read the verdict" in archive.read("contract.md")
    named = panel()
    assert len(inputs) == len(named) == 33
    assert inputs == {pin(value): value for value in named.values()}
    assert all(set(record) == {"namespace", "claim", "mapping"} for record in inputs.values())
    for symbol in [*named, PUBLISHED["mapping"], PUBLISHED["evaluation"], "expected", "floor"]:
        assert f'"{symbol}"'.encode() not in data
    assert (
        PUBLISHED["evaluation"].encode() not in data and PUBLISHED["mapping"].encode() not in data
    )
    for answer in reference_answers(named).values():
        if "ids" in answer:
            assert answer["ids"]["evaluation"].encode() not in data
        else:
            assert canonical(answer) not in data


def test_matching_all_cases_cannot_establish_independence_or_hide_disagreement():
    inputs = panel()
    answers = reference_answers(inputs)
    opaque = {pin(value): answers[key] for key, value in inputs.items()}
    reply = dict(packet_sha256=sha256(packet()).hexdigest(), answers=opaque)
    raw = canonical(reply) + b"\n"
    report = review(raw)
    assert report["criterion"] == "T-14" and report["status"] == "external"
    assert report["scope"] == [] and report["comparison"]["matches"] == 33
    assert report["submission_sha256"] == sha256(raw).hexdigest()
    assert not report["comparison"]["differences"]
    case = pin(inputs["threshold"])
    opaque[case]["evaluation"]["authorized"] = 0
    unsupported = pin(inputs["missing-failure"])
    opaque[unsupported] = {"unsupported": "No unknown value"}
    absent = pin(inputs["corrected-window"])
    del opaque[absent]
    refused = pin(inputs["wrong-unit"])
    opaque[refused] = {"refused": "claim_pin"}
    result = review(canonical(reply))["comparison"]
    assert result["matches"] == 29
    assert result["refused"][refused] == "claim_pin"
    assert result["unsupported"] == {unsupported: "No unknown value"}
    paths = {r["path"]: r for r in result["differences"]}
    assert paths[f"/{absent}"]["missing"] == "observed"
    assert paths[f"/{case}/evaluation/authorized"]["expected"] is False
    assert paths[f"/{refused}/refused"]["expected"] == "binding_measure"


@pytest.mark.parametrize(
    "raw,message",
    [
        (b"{}", "packet_sha256"),
        (b'{"packet_sha256":"stale","answers":{}}', "Different packet"),
        (b'{"answers":{"id":{},"id":{}}}', "Repeated answer"),
        (b'{"answers":NaN}', "Unsupported number"),
        (b'{"answers":1e10000}', "Unsupported number"),
        (b" " * (MAX_REPLY + 1), "exceeds"),
    ],
)
def test_refuse_wrong_packet_or_ambiguous_response(raw, message):
    with pytest.raises(ValueError, match=message):
        review(raw)
