"""Offline, synthetic controls for the public metered inference reference."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from docs.implementation.operations.intelligence.metered import reference as meter
from librsi.discovery.knowledge import Catalog
from librsi.exchange import Registry
from librsi.exchange.contributions import Contribution
from librsi.exchange.portable import Publication, counterexample, evaluate, replay, scoped
from librsi.exchange.recipient import Candidate
from librsi.intelligence.understanding import review

HERE = Path(meter.__file__).resolve().parent


def wire_sha256(value: object) -> str:
    """An independent encoder for the data types present in the fixtures."""
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def test_cross_implementation_metered_vectors() -> None:
    document = json.loads((HERE / "vectors-v1.json").read_bytes())
    assert wire_sha256(document["claim"]) == document["claim_id"]
    assert document["graph"]["package"] is None
    assert wire_sha256(["librsi.exchange.portable.v1", document["graph"]]) == document["graph_root"]
    for record in document["cases"].values():
        expected = record["expected"]["scoped"]
        result = expected["evaluation"]
        assert wire_sha256(record["mapping"]) == result["mapping"]
        assert record["mapping"]["claim"] == result["claim"] == document["claim_id"]
        assert wire_sha256(result) == expected["evaluation_id"]
        assert result["authorized"] is False
        assert result["effectiveness"] == result["benefit"] == "unmeasured"
    assert meter.check_vectors() == {
        "source": "true",
        "missing_forwarded": "unknown",
        "missing_quality": "unknown",
        "changed_audit": "inapplicable",
        "minimum_charge": "inapplicable",
        "conflict": "contradictory",
        "quality_breach": "false",
        "falsifying_fees": "false",
        "break_even": "false",
        "recipient": "true",
    }


def test_metered_scope_witnesses_and_fresh_recipient() -> None:
    rule, graph = meter.claim(), meter.graph()
    source = scoped.evaluate(rule, meter.mapping())
    assert not scoped.replay(rule, meter.mapping("recipient"), source)
    assert not scoped.replay(rule, meter.mapping(), {**source.to_dict(), "authorized": True})
    before = evaluate(graph, meter.facts(), now=meter.NOW)
    assert not replay(graph, meter.facts("recipient"), before, now=meter.NOW)
    for name, expected in (
        ("source", 1800),
        ("recipient", 1560),
        ("falsifying_fees", -200),
        ("break_even", 0),
        ("quality_breach", 1800),
    ):
        readings = {v.node: v.value for v in meter.mapping(name).observations}
        direct = readings["requests"] * readings["full"]
        combined = (
            readings["requests"] * readings["first"] + readings["forwarded"] * readings["full"]
        )
        assert direct - combined == expected
        receipt = evaluate(graph, meter.facts(name), now=meter.NOW)
        outputs = {f.id: f.value for f in receipt.findings}
        assert (outputs["before"], outputs["after"], outputs["reduction"]) == (
            direct,
            combined,
            expected,
        )
        assert outputs["qualityFloor"] is (readings["correct"] >= 950)
        assert outputs["saves"] is (expected > 0)
    assert scoped.evaluate(rule, meter.mapping("quality_breach")).failures == ("qualityFloor",)
    assert scoped.evaluate(rule, meter.mapping("conflict")).conflicts == ("forwarded",)
    for name in (
        "missing_forwarded",
        "missing_quality",
        "conflict",
        "changed_audit",
        "minimum_charge",
    ):
        local = meter.facts(name)
        receipt = evaluate(graph, local, now=meter.NOW)
        assert all(f.value is None for f in receipt.findings if f.kind == "effect")
        with pytest.raises(ValueError, match="no concrete counterexample"):
            counterexample(graph, local, receipt, claim="saves", now=meter.NOW)
    projected = meter.facts("falsifying_fees")
    projected["first"] = replace(projected["first"], status="forecast")
    report = review(graph, projected, now=meter.NOW, expected_root=graph.root)
    assert report.verdict == "forecast" and not report.excludes("saves")


def test_metered_snapshot_requires_the_exact_release_and_publication() -> None:
    saved = json.loads((HERE / "publication-v1.json").read_bytes())
    publication = Publication.from_dict(saved["publication"])
    release = publication.release
    expected = saved["expected"]
    assert wire_sha256(saved["publication"]) == expected["publication_sha256"]
    assert wire_sha256(saved["publication"]["release"]) == expected["release_sha256"]
    assert (
        wire_sha256(["librsi.exchange.package.v1", release.publisher, release.package.to_dict()])
        == release.root
    )
    assert release.root == publication.knowledge.package == expected["package_root"]
    assert publication.knowledge.root != meter.graph().root
    with pytest.raises(ValueError, match="must name its package"):
        Candidate(
            knowledge=meter.graph(),
            expected_root=meter.graph().root,
            facts=meter.facts(),
            success_probability=1,
        )
    local = meter.facts("recipient")
    with pytest.raises(ValueError, match="exact release"):
        evaluate(publication.knowledge, local, now=meter.NOW)
    with pytest.raises(ValueError, match="exact release"):
        evaluate(meter.graph(), local, release=release, now=meter.NOW)
    current = evaluate(publication.knowledge, local, release=release, now=meter.NOW)
    assert current.root == expected["recipient_receipt_root"]
    assert not replay(
        publication.knowledge, local, current, release=release, now=release.package.expires_at
    )
    with pytest.raises(ValueError, match="matching release"):
        review(
            publication.knowledge,
            local,
            release=replace(release, retracted=1),
            publication=publication,
            expected_root=publication.root,
            now=meter.NOW,
        )


def test_metered_contribution_rechecks_local_disclosure_and_grants(tmp_path: Path) -> None:
    registry = Registry.create(tmp_path / "issuer.db", name="Meter", clock=lambda: meter.NOW)
    author = registry.connect(registry.grant("writer", organization="host", role="contributor"))
    with Catalog(profile="owner", clock=lambda: meter.NOW) as catalog:
        prepared = meter.prepare(catalog, registry.info.destination)
        assert isinstance(prepared, Contribution) and len(set(prepared.roots)) == meter.GROUPS
        evidence = prepared.package.evidence
        assert (evidence.gain, evidence.groups, evidence.cost) == (1800, 64, 0.064)
        assert not set(prepared.roots).intersection(
            json.dumps(prepared.package.to_dict()).split('"')
        )
        with pytest.raises(ValueError, match="rights to share"):
            prepared.submit(catalog, author, disclose=False)
        catalog.revoke(prepared.roots[0], destination=registry.info.destination)
        with pytest.raises(PermissionError):
            prepared.submit(catalog, author, disclose=True)


def test_metered_stops_or_measures_once_under_a_hard_quality_floor(tmp_path: Path) -> None:
    # The verifier must find both its installed library and its sibling fixtures from elsewhere.
    (tmp_path / "librsi.py").write_text("raise RuntimeError('untrusted working directory')")
    result = subprocess.run(
        [sys.executable, "-IB", str(HERE / "reference.py")],
        cwd=tmp_path,
        check=True,
        text=True,
        capture_output=True,
    )
    output = json.loads(result.stdout)
    assert output["real_world_effectiveness"] == "unmeasured"
    assert (
        output["adverse_forecast_microUSD"]["net"] == 1000 * (1800 - 100) - 1600000 - 64000 - 100000
    )
    fresh, shift = (output["recipient"][key] for key in ("fresh", "shift"))
    assert fresh["observed"]["cohort"] != shift["observed"]["cohort"]
    assert fresh["status"] == "eligible" and fresh["observed"]["breaches"] == 0
    assert shift["status"] == "hold" and shift["reasons"] == ["breaches"]
    assert shift["observed"]["breaches"] == 64
    for trial in (fresh, shift):
        assert trial["expensive_reasons"] == ["net_value"]
        assert trial["veto_reasons"] == ["operating_cost"]
        assert trial["action"] == "trial" and trial["comparator"] == "direct"
        assert trial["evaluations"] == 128 and trial["trial_cost_usd"] == 0.064
        assert trial["forecast_gain"] == 1800 and trial["observed"]["gain"] == 1560
        assert trial["conditional_net_microUSD"] == 104457
        assert trial["advice_granted"] is False
