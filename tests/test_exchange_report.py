"""A replay is about the pinned comparison, including negative and missing estimates."""

from __future__ import annotations

from dataclasses import replace

import pytest

from librsi.exchange.portable.report import MAX_BYTES, Report
from librsi.identity import canonical_json, digest

from .exchange_fixtures import NOW, evidence, profile, release, workload


def test_typed_report_replays_loss_and_incompatible_baseline() -> None:
    original = Report(release=release(), profile=profile(), now=NOW)
    financial = replace(original, local=evidence("local", extra_cost=5))
    mismatch = replace(financial, profile=profile(workload=workload(baseline="different")))
    assert original.assessment.decision == "trial"
    assert financial.assessment.decision == "hold"
    assert financial.assessment.conservative_net is not None
    assert financial.assessment.conservative_net < 0
    assert mismatch.assessment.decision == "incompatible"
    assert mismatch.assessment.conservative_net is None
    for item in (original, financial, mismatch):
        assert Report.from_json(item.to_bytes(), expected_id=item.id) == item
        assert item.id == digest(item.to_dict())
    with pytest.raises(ValueError):
        Report.from_json(financial.to_bytes(), expected_id=original.id)


def test_report_requires_pinned_version_types_and_all_attribution() -> None:
    item = Report(release=release(), profile=profile(), now=NOW, namespace="partner")
    assert Report.from_json(item.to_bytes(), namespace="partner") == item
    with pytest.raises(ValueError):
        Report.from_json(item.to_bytes())
    row = item.to_dict()
    for other in [
        {**row, "extra": True},
        {**row, "profile": {**row["profile"], "trial_cost": 20}},
        {**row, "now": NOW + 31 * 86400},
        {**row, "assessment": {**row["assessment"], "conservative_net": 5.0}},
        {**row, "assessment": {**row["assessment"], "external_reports": False}},
        {**row, "schema_version": "partner.exchange-report.v2"},
    ]:
        with pytest.raises(ValueError):
            Report.from_json(canonical_json(other).encode(), namespace="partner")
    for raw in [b'{"now":0,"now":0}', b'{"now":NaN}', b" " * (MAX_BYTES + 1), b"\x81"]:
        with pytest.raises(ValueError):
            Report.from_json(raw, namespace="partner")
