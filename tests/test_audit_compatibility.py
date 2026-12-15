"""Portable scoped v1 checks independent of any external provider or site data."""

from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy

from docs.implementation.audit.compatibility.compare import (
    EVIDENCE,
    HERE,
    REFERENCE_ID,
    compare,
    differences,
    recheck,
    reference_answers,
)
from docs.implementation.audit.compatibility.panels import PUBLISHED, panel
from docs.implementation.audit.compatibility.reference import canonical, pin
from librsi.exchange.portable.scoped import Claim, Mapping, replay


def test_complete_public_wire_vectors_and_refusal_codes():
    audit = recheck()
    assert canonical(audit) == canonical(json.loads(EVIDENCE.read_bytes()))
    assert audit["status"] == "external" and audit["criterion"] == "T-14"
    comparison = audit["comparison"]
    assert comparison["matches"] == audit["count"] == 33 and audit["normalized"] == 27
    assert comparison["observed_sha256"] == comparison["expected_sha256"] == REFERENCE_ID
    assert comparison["differences"] == []
    assert comparison["refused"] == {
        "excessive-expansion": "expansion",
        "unsupported-version": "version",
        "unsupported-operation": "operation",
        "stale-mapping": "claim_pin",
        "wrong-unit": "binding_measure",
        "wrong-scale": "binding_measure",
    }
    assert audit["vectors"]["published-cooling"]["ids"] == PUBLISHED
    for entry in audit["vectors"].values():
        if "ids" in entry:
            claim = audit["claims"][entry["ids"]["claim"]]
            for kind, doc in (
                ("claim", claim),
                ("mapping", entry["mapping"]),
                ("evaluation", entry["evaluation"]),
            ):
                assert pin(doc) == entry["ids"][kind]
            result = entry["evaluation"]
            assert result["authorized"] is False
            assert result["effectiveness"] == result["benefit"] == "unmeasured"


def test_correction_replaces_one_source_and_old_answers_do_not_replay():
    values = reference_answers(panel())
    old = values["adverse-short-window"]
    corrected = values["corrected-window"]
    assert old["evaluation"]["conclusion"] == "false"
    assert corrected["evaluation"]["conclusion"] == "true"
    before, after = old["mapping"]["observations"], corrected["mapping"]["observations"]
    assert [x["node"] for x, y in zip(before, after, strict=True) if x != y] == ["closes"]
    assert after[1]["evidence"] == pin(
        ["west", "2", before[1]["evidence"], {"node": "closes", "unit": "clock", "value": 515}]
    )
    claim = Claim.from_dict(old["claim"])
    assert replay(claim, Mapping.from_dict(old["mapping"]), old["evaluation"])
    assert not replay(claim, Mapping.from_dict(corrected["mapping"]), old["evaluation"])
    original = values["threshold"]
    for name in (
        "same-values-new-revision",
        "different-source-same-values",
        "reordered-observations",
    ):
        changed = values[name]
        assert changed["ids"]["claim"] == original["ids"]["claim"]
        assert changed["evaluation"]["conclusion"] == original["evaluation"]["conclusion"]
        assert changed["ids"]["mapping"] != original["ids"]["mapping"]
        assert not replay(claim, Mapping.from_dict(changed["mapping"]), original["evaluation"])
    assert values["rebound-mapping"]["ids"]["claim"] != original["ids"]["claim"]


def test_adverse_and_disputed_reports_preserve_gate_precedence():
    results = {k: v["evaluation"] for k, v in reference_answers(panel()).items() if "ids" in v}
    assert results["adverse-damaged"]["failures"] == ["breakage"]
    assert results["adverse-two-failures"]["failures"] == ["breakage", "replacementRecord"]
    assert results["confirming-source"]["conclusion"] == "true"
    assert results["sources-disagree"]["conflicts"] == ["closes"]
    conflict = results["conflict-overrides-exclusion"]
    assert conflict["applicability"] == conflict["conclusion"] == "contradictory"
    assert conflict["unresolved"] == conflict["conflicts"] == ["closes", "signed"]
    excluded = results["excluded-missing-assumption"]
    assert excluded["applicability"] == "inapplicable" and excluded["failures"] == []
    assert excluded["unresolved"] == ["signed"]
    assert results["true-failure-missing-goal"]["conclusion"] == "false"
    assert results["failed-goal-missing-failure"]["conclusion"] == "false"
    assert results["missing-failure"]["conclusion"] == "unknown"
    assert results["wide-intermediate"]["conclusion"] == "true"
    assert results["overflow"]["overflow"] == ["product3"]


def test_subgroup_translation_matches_enumeration_for_each_recipient():
    outcomes = reference_answers(panel())
    for name, answer in outcomes.items():
        if name.startswith("subgroup-"):
            values = {o["node"]: o["value"] for o in answer["mapping"]["observations"]}
            possible = [
                n
                for n in range(values["urgent"] + 1)
                if 0 <= values["correct"] - n <= values["total"] - values["urgent"]
            ]
            assert (
                answer["evaluation"]["conclusion"]
                == str(min(possible) >= values["minimum"]).lower()
            )
    assert sum(name.startswith("subgroup-") for name in outcomes) == 5


def test_disagreements_preserve_types_missing_fields_and_unsupported_answers(tmp_path):
    path = tmp_path / "inputs.json"
    path.write_bytes(canonical(panel()))
    # -I -S excludes the checkout, installed packages and user site imports.
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(HERE / "reference.py"), str(path)],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        timeout=10,
    )
    expected = json.loads(result.stdout)
    assert pin(expected) == REFERENCE_ID
    submitted = deepcopy(expected)
    submitted["threshold"]["evaluation"]["authorized"] = 0
    del submitted["corrected-window"]["evaluation"]["conditions"][1]["value"]
    submitted["adverse-damaged"] = {"unsupported": "recipient lacks local evidence"}
    report = compare(expected, submitted)
    assert report["matches"] == 30
    assert report["unsupported"] == {"adverse-damaged": "recipient lacks local evidence"}
    paths = {item["path"] for item in report["differences"]}
    assert "/threshold/evaluation/authorized" in paths
    assert "/corrected-window/evaluation/conditions/1/value" in paths
    assert "/adverse-damaged/unsupported" in paths
    assert differences({"a/b~": False}, {"a/b~": 0}) == [
        {"path": "/a~1b~0", "expected": False, "observed": 0}
    ]
