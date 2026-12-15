"""Require the same candidate and separate, independently checked binding costs."""

import json
from pathlib import Path

import pytest

from docs.implementation.audit.installed_results import check_discovery, check_ranges

EVIDENCE = Path(__file__).parents[1] / "docs/implementation/audit/evidence"
HASH = "7eaa171c4c71c2ae9f4ccaef7c2d91df315780eb95667184d3cae1d4be3731c3"


def test_lower_bounds_check_every_backend_and_keep_distinct_resolutions():
    receipt = json.loads((EVIDENCE / "ranges-15e7674.json").read_bytes())
    check_ranges(receipt, wheel_hash=HASH, members=356)
    old = receipt["results"].pop(0)
    with pytest.raises(ValueError, match="missing interpreter"):
        check_ranges(receipt, wheel_hash=HASH, members=356)
    old["backend_versions"]["numpy"] = "2.6"
    receipt["results"].append(old)
    with pytest.raises(ValueError, match="backend version"):
        check_ranges(receipt, wheel_hash=HASH, members=356)


def test_guided_and_manual_binding_compare_same_work_and_independent_undo():
    receipt = json.loads((EVIDENCE / "discovery-runtime-15e7674.json").read_bytes())
    check_discovery(receipt, wheel_hash=HASH, members=356)
    assert receipt["guided"]["comparisons"]["baseline"] == 54.25
    assert receipt["guided"]["comparisons"]["candidate"] == 17
    receipt["consumer"]["undo"]["checks"][-1]["saved"] -= 1
    with pytest.raises(ValueError, match="independent"):
        check_discovery(receipt, wheel_hash=HASH, members=356)


def test_incomplete_services_different_artifacts_and_unaccounted_resume_are_rejected():
    receipt = json.loads((EVIDENCE / "discovery-runtime-15e7674.json").read_bytes())
    with pytest.raises(ValueError, match="unverified"):
        check_discovery(receipt, wheel_hash="0" * 64, members=356)
    q = receipt["qualification"]
    q["resumed"]["amount"] += 1
    with pytest.raises(ValueError, match="invoice"):
        check_discovery(receipt, wheel_hash=HASH, members=356)
    q["resumed"]["amount"] -= 1
    q["service"].pop("mcp")
    with pytest.raises(ValueError, match="consumer paths"):
        check_discovery(receipt, wheel_hash=HASH, members=356)
