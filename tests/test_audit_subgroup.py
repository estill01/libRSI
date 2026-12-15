"""The subgroup protocol is separate from the scoped claim wire exercise."""

import io
import json
from collections import Counter
from zipfile import ZipFile

import pytest

from docs.implementation.audit.compatibility import subgroup as sg
from docs.implementation.audit.compatibility.packet import packet as scoped
from docs.implementation.audit.compatibility.subgroup_reader import submission


def test_full_receipts_match_enumeration_and_original_controls():
    bundle = sg.packet()
    with ZipFile(io.BytesIO(bundle)) as data:
        assert set(data.namelist()) == {"inputs.json", "SHA256SUMS", "README.md", "LICENSE"}
        extracted = json.loads(data.read("inputs.json"))
    assert extracted == sg.challenge()
    graph, cases = sg.controls()
    assert extracted == {"graph": graph, "cases": {sg.pin(row): row for row in cases.values()}}
    assert not any(
        key in bundle for key in (b'"expected"', b'"reuses"', b'"verdict"', b'"findings"')
    )
    submitted = submission(bundle)
    review = sg.review(sg.canonical(submitted))
    assert review["scope"] == [] and review["status"] == "external"
    comparison = review["comparison"]
    assert comparison["expected_sha256"] == comparison["observed_sha256"] == sg.ANSWERS
    assert comparison["matches"] == 23 and not comparison["differences"]
    answers = {key: submitted["answers"][sg.pin(case)] for key, case in cases.items()}
    assert Counter(v["receipt"]["verdict"] for v in answers.values()) == {
        "clear": 8,
        "violated": 5,
        "inapplicable": 5,
        "unresolved": 3,
        "stale": 2,
    }
    for panel in sg.fixture("panels.json"):
        result = answers[panel["id"]]
        assert result["receipt"]["findings"][-1]["value"] == panel["floor"]
        assert result["receipt"]["findings"][1]["value"] is panel["expected"]
        assert result["changed"] is result["replays_previous"] is None
    for edit in sg.fixture("contexts.json")["mutations"]:
        result = answers[edit["id"]]
        assert result["receipt"]["verdict"] == edit["verdict"]
        assert result["receipt"]["findings"][-1]["value"] == edit["floor"]
        assert result["has_forecast"] is edit["forecast"]
        assert result["replays_previous"] is edit["reuses"]


def test_revised_scope_invalidates_unchanged_arithmetic_and_withholds_bad_counts():
    answers = submission(sg.packet())["answers"]
    _, cases = sg.controls()
    revised = answers[sg.pin(cases["renegotiated"])]
    assert revised["receipt"]["findings"][2]["value"] == 9
    assert revised["receipt"]["verdict"] == "violated"
    assert "floor" not in revised["changed"]
    assert revised["changed_findings"] == ["bounds", "guarantee", "lower"]
    invalid = answers[sg.pin(cases["revised-denominator"])]["receipt"]
    assert [item["value"] for item in invalid["findings"]] == [False, None, None]
    assert invalid["verdict"] == "inapplicable"
    clock = answers[sg.pin(cases["clock-precedence"])]["receipt"]
    assert clock["verdict"] == "stale"
    assert clock["issues"] == {"correct": "expired", "urgent": "contract", "minimum": "missing"}


def test_compare_changed_dependencies_even_when_receipt_id_matches():
    stated = submission(sg.packet())
    _, cases = sg.controls()
    case = sg.pin(cases["forecast"])
    stated["answers"][case]["changed_findings"] = []
    checked = sg.review(sg.canonical(stated))
    assert checked["comparison"]["matches"] == 22
    assert len(checked["comparison"]["differences"]) == 3
    assert all(
        change["path"].startswith(f"/{case}/changed_findings/")
        for change in checked["comparison"]["differences"]
    )
    asserted = {**stated, "packet_sha256": sg.digest(scoped())}
    with pytest.raises(ValueError, match="Different packet"):
        sg.review(sg.canonical(asserted))
    with pytest.raises(ValueError, match="frozen"):
        submission(scoped())
