"""Exact installed examples and adverse control observations on the same build."""

from copy import deepcopy
from pathlib import Path

import pytest

from docs.implementation.audit import candidate
from docs.implementation.audit import installed_candidate as installed


@pytest.fixture(scope="module")
def reports() -> installed.Row:
    return installed.verify()


def test_installed_qualification_preserves_refusals_bills_and_artifacts(
    reports: installed.Row,
) -> None:
    assert len(reports["ranges"]["results"]) == 5
    example = reports["examples"]
    assert len(example["matrix"]) == 3
    assert example["transfer"]["monitor"] == "withdraw"
    assert example["sessions"]["accuracy"]["after_decision"]["status"] == "completed"
    assert example["sessions"]["combined"]["after_decision"]["status"] == "cancelled"
    report = reports["discovery-runtime"]
    assert report["guided"]["comparisons"] == report["manual"]["comparisons"]
    assert report["guided"]["comparisons"]["candidate"] == 17
    assert not report["guided"]["callbacks"]
    assert report["consumer"]["cli_completed"]
    assert not reports["exchange-runtime"]["browser"]["errors"]
    assert len(reports["exchange-times"]["summary"]) == 24


def test_installed_timing_and_decision_cannot_be_substituted(reports: installed.Row) -> None:
    for field, change, reason in (
        ("digits", {"active": {"method": "lookup:vectorized"}}, "activation"),
        ("stockroom", {"calls": 119}, "exposure"),
        ("digits", {"decision": "rejected"}, "recommendation"),
    ):
        altered = deepcopy(reports["examples"])
        altered["matrix"]["3.12.14"][field].update(change)
        with pytest.raises(ValueError, match=reason):
            installed.examples(altered, candidate.DIGESTS[candidate.WHEEL], 365)
    altered = deepcopy(reports["examples"])
    altered["matrix"]["3.13.5"]["stockroom"]["verification"]["deltas"][0] += 1000
    with pytest.raises(ValueError, match="statistic"):
        installed.examples(altered, candidate.DIGESTS[candidate.WHEEL], 365)


def test_first_build_rejects_mixed_or_partial_installed_results(reports: installed.Row) -> None:
    for name, field, new, match in (
        ("exchange-runtime", "temporary_kit", {"measurements": []}, "restored kit"),
        ("examples", "suites", {}, "missing transport"),
        ("exchange-times", "candidate", {"wheel_sha256": "replaced"}, "different measurements"),
    ):
        record = deepcopy(reports)
        record[name][field] = new
        with pytest.raises(ValueError, match=match):
            installed.validate(record, candidate)


def test_a_skipped_installed_transport_cannot_be_counted(tmp_path: Path) -> None:
    path = tmp_path / "report.xml"
    name = installed.TRANSPORT["transport"][0]
    path.write_text(
        f'<testsuites><testsuite errors="0" failures="0" skipped="0" tests="1" timestamp="0"><testcase name="{name}" time="0"><skipped/></testcase></testsuite></testsuites>'
    )
    with pytest.raises(ValueError, match="installed tests"):
        installed.junit(path, "transport")
