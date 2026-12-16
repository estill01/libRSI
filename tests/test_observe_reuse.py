"""The packaged reanalysis must preserve all registered controls and observed costs."""

import hashlib
import json
from pathlib import Path

import pytest

from docs.implementation.operations.recursion import demo_data, verify
from librsi import reuse
from librsi.observatory import Context, Observatory
from librsi.observatory import _reuse_demo as demo
from librsi.observatory.contracts import Document
from librsi.observatory.supervisor import Cancelled


def test_regenerate_from_full_archives_without_shipping_query_or_trial_rows():
    raw = demo_data.render(demo_data.project())
    assert len(raw) < 32768 and raw == demo_data.OUT.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == demo._PIN
    content = json.loads(raw)
    assert len(content["streams"]) == 24
    assert all(
        name not in raw for name in (b'"trials"', b'"observed"', b'"history"', b'"reference"')
    )


def test_native_prices_and_all_paired_intervals_survive_aggregation(tmp_path: Path):
    from docs.implementation.operations.recursion import sensitivity

    archive = json.loads((verify.ROOT / "report.json").read_bytes())
    fixed = sensitivity.run()
    assert fixed == json.loads(sensitivity.RECEIPT.read_bytes())
    with Observatory(tmp_path) as observer:
        key = observer.submit(demo.DEMO, submission="cache", mode="demo")
        run = observer.wait(key, timeout=20)
        assert run["state"] == "completed" and observer.history(mode="live") == []
        assert observer.submit(demo.DEMO, submission="cache", mode="demo") == key
        result = run["outcome"]
        assert result["decision"] == "hold" and "No live change" in result["active"]
        assert (
            run["usage"]
            == result["usage"]
            == dict(evaluations=0, model_calls=0, tokens=0, cost_usd=0, assessments=2)
        )
        accounting = result["evidence"]["accounting"]
        assert (accounting["adopted"], accounting["declined"]) == (21, 3)
        assert accounting["setup_calls"] == 4032 and accounting["proposal_attempts"] == 432
        assert accounting["declined_setup_calls"] == 504 and accounting["declined_proposals"] == 54
        assert accounting["declined_setup_points"] == pytest.approx(64.559497488)
        events = [e for e in run["events"] if e.get("evidence", {}).get("aggregate_root")]
        assert len(events) == 2
        first = observer.read(key, through=events[0]["seq"])
        assert first["outcome"] is None and first["usage"]["assessments"] == 1
        assert all(e.get("evidence", {}).get("regime") != "shifted" for e in first["events"])
    with Observatory(tmp_path, readonly=True) as viewer:
        assert viewer.read(key) == run

    checked = 0
    for event, regime in zip(events, ("ordinary", "shifted"), strict=True):
        data = event["evidence"]
        expected = archive["results"]["gated"][regime]
        assert data["regime"] == regime and data["independent_streams"] == 24
        observed = fixed["results"][regime]
        assert observed["adopted"] == 21 and observed["declined"] == 3
        assert observed["jobs"] == 4032
        assert observed["fixed_decision_ceiling_nano_total"] < 0
        assert all(x < 0 for x in observed["alternate_fallback_minus_cover"])
        for name, value in observed["free_minus_stressed"].items():
            assert data["zero_cost"]["upper"][name] == pytest.approx(value, abs=1e-12)
        assert "cover" in data["zero_cost"]["blockers"]
        assert data["archive_root"] == expected["evidence_root"] != data["aggregate_root"]
        assert result["evidence"]["assessments"][regime] == data["aggregate_root"]
        assert data["reasons"] == expected["reasons"] and data["reasons"]
        assert data["arms"].keys() == expected["arms"].keys()
        for name, bill in expected["arms"].items():
            fresh = data["arms"][name]
            for field in ("calls", "setup", "restorations", "switches"):
                assert fresh[field] == bill[field]
            for field in ("gross", "net", "stress"):
                assert fresh[field] == pytest.approx(bill[field], abs=1e-11)
            assert fresh["cost"] == pytest.approx(bill["gross"] - bill["net"], abs=1e-11)
            assert fresh["stress_cost"] == pytest.approx(bill["gross"] - bill["stress"], abs=1e-11)
            if name != "recursive":
                upper = expected["arms"]["recursive"]["gross"] - bill["stress"]
                assert data["zero_cost"]["upper"][name] == pytest.approx(upper, abs=1e-11)
                assert (name in data["zero_cost"]["blockers"]) == (upper <= 0.25)
        for name, values in expected["contrasts"].items():
            for price, interval in values.items():
                assert data["contrasts"][name][price] == pytest.approx(interval, abs=1e-11)
                checked += 1
    assert checked == 40
    assert [e["sample"]["value"] for e in run["events"] if e.get("sample")] == pytest.approx(
        [7.32555, -2.67884, 3.84057, -4.23138], abs=1e-5
    )
    assert events[-1]["evidence"]["arms"]["recursive"]["first_losses"] == 886
    assert result["evidence"]["shifted_restorations"] == 1049
    assert result["evidence"]["shifted_vs_leader"]["stress"]["upper"] < 0


def test_cancellation_prevents_the_second_native_decision(tmp_path: Path, monkeypatch):
    events: list[Document] = []
    calls = []
    assess = reuse.assess_reuse

    def counted(*args, **kwargs):
        calls.append(kwargs["scope"])
        return assess(*args, **kwargs)

    def boundary():
        if events and events[-1]["usage"]["assessments"]:
            raise Cancelled

    monkeypatch.setattr(reuse, "assess_reuse", counted)
    with pytest.raises(Cancelled):
        demo.DEMO.run(Context("cancel", tmp_path, events.append, boundary))
    assert calls == ["cache-streams/v1/ordinary"] and events[-1]["usage"]["assessments"] == 1


def test_receipt_tampering_stops_before_publishing_and_declines_cannot_change_action(
    tmp_path: Path, monkeypatch
):
    data = demo._load()
    declined = next(row for row in data["streams"] if min(row["panels"]) <= 0)
    declined["shifted"][0][1] += 1
    with pytest.raises(ValueError, match="declined"):
        demo._history(data)
    folder = tmp_path / "static"
    folder.mkdir()
    (folder / "reuse.json").write_bytes(demo_data.render(data))
    monkeypatch.setattr(demo, "files", lambda _: tmp_path)
    events = []
    with pytest.raises(ValueError, match="Changed cache study"):
        demo.DEMO.run(Context("tamper", tmp_path, events.append, lambda: None))
    assert not events
