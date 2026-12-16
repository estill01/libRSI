"""Native comparison lineage, portability and owner-controlled withdrawal."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.knowledge import Catalog
from librsi.exchange import Contribution, requirements
from librsi.exchange.portable import Fact
from librsi.identity import digest
from librsi.intelligence.understanding import Projection, capture, measurement_screen, review

from .exchange_fixtures import DESTINATION, NOW, workload
from .test_intelligence_understanding import _facts, _model


def _trial(**changes: Any) -> dict[str, Any]:
    profile = workload()
    graph = _model()
    assessment = review(
        graph, _facts(), now=NOW, expected_root=graph.root, dependencies=profile.dependencies
    )
    return (
        dict(
            report=assessment,
            workload=profile,
            stage="experiment",
            method="batch",
            operations=("combine",),
            run_id="trial-1",
            gain=-0.123,
            uncertainty=0.01,
            cost=9.5,
            comparison_root=digest(["private labels", "measurements"]),
            lineage=("private ancestor",),
        )
        | changes
    )


def test_real_owner_and_recipient_keep_the_loss_and_recheck_access_after_restart(
    tmp_path: Path,
) -> None:
    grants = dict(share_with=("remote",), expires_at=NOW + 40, disclose=True, contribute=True)
    profile = workload()
    trial = _trial(**grants)
    with Catalog(tmp_path / "owner", profile="owner", clock=lambda: NOW) as owner:
        for missing in ({"disclose": False}, {"contribute": False}, {"disclose": 1}):
            with pytest.raises(PermissionError):
                capture(owner, **(trial | missing))
        with pytest.raises(ValueError, match="retention"):
            capture(owner, **(trial | {"expires_at": NOW}))
        assert not owner.history()
        finding = capture(owner, **trial)
        assert capture(owner, **trial).root == finding.root
        assert len(owner.history()) == 1 and finding.status == "observed"
        assert finding.discovery.gain == -0.123 and finding.discovery.cost == 9.5
        assert trial["report"].verdict == "supported" and not finding.discovery.promising
        assert {trial["report"].root, trial["comparison_root"]} <= finding.parents
        with pytest.raises(ValueError, match="conflicting replay"):
            capture(owner, **(trial | {"comparison_root": digest("other")}))
        payload = owner.export((finding.root,), destination="remote")
        assert "private ancestor" not in payload and "private labels" not in payload
        assert "Cost per job" not in payload
    with (
        Catalog(tmp_path / "owner", profile="owner", clock=lambda: NOW + 1) as owner,
        Catalog(
            tmp_path / "remote", profile="remote", clock=lambda: NOW + 1, owners=(owner,)
        ) as recipient,
    ):
        (root,) = recipient.import_bundle(payload, owner=owner, expected_digest=digest(payload))
        assert root == finding.root
        assert recipient.vetoed(
            family=profile.family,
            features=profile.features,
            dependencies=profile.dependencies,
            alternatives=("batch",),
            comparison=requirements(profile, stage="experiment"),
        ) == {"batch"}
        graph = measurement_screen(
            owner, root, workload=profile, destination="remote", stage="experiment", scale=100
        )
        assert graph.package is None and graph.nodes["above"] == ("gt", -14, "minimum")
        assert "private ancestor" not in graph.to_bytes().decode()
        facts = {
            k: Fact(
                value=v,
                unit=graph.inputs[k]["unit"],
                definition=graph.inputs[k]["definition"],
                status="observed",
                revision="day2",
            )
            for k, v in (("applicable", True), ("minimum", 0))
        }
        result = review(graph, facts, now=NOW + 1, expected_root=graph.root)
        assert result.verdict == "refuted" and result.excludes("gain")
        with pytest.raises(ValueError, match="exact measured"):
            measurement_screen(
                owner, root, workload=replace(profile, unit="other"), stage="experiment", scale=100
            )
        owner.revoke(root, destination="remote")
        assert not recipient.history()
        with pytest.raises(PermissionError):
            measurement_screen(
                owner, root, workload=profile, stage="experiment", scale=100, destination="remote"
            )
        assert owner.change_dependency("ranker", "v2") == (root,)
        with pytest.raises(PermissionError):
            measurement_screen(owner, root, workload=profile, stage="experiment", scale=100)


def test_source_gain_and_native_contributions_keep_charges_separate() -> None:
    with Catalog(profile="owner", clock=lambda: NOW) as owner:
        measured = capture(owner, **_trial(gain=0.30))
        with pytest.raises(PermissionError):
            owner.export((measured.root,), destination="remote")
        graph = measurement_screen(
            owner, measured.root, workload=workload(), stage="experiment", scale=100
        )
        assert graph.nodes["above"] == ("gt", 29, "minimum")
        shared = capture(
            owner,
            **_trial(
                share_with=(DESTINATION,),
                expires_at=NOW + 80,
                disclose=True,
                contribute=True,
                run_id="trial-2",
                method="alternate",
            ),
        )
        offer = Contribution.prepare(
            owner,
            (shared.root,),
            destination=DESTINATION,
            name="test",
            version=1,
            title="Measured loss",
            summary="Loses quality on this family.",
            limitations="One development cohort only.",
            terms="internal",
            method="alternate",
            stage="experiment",
            workload=workload(),
            measured_at=NOW,
            basis="simulated",
            extra_cost=1.5,
            latency_ms=2,
            breaches=0,
            expires_at=NOW + 50,
        )
        effect = offer.package.evidence
        assert effect.groups == 1 and effect.gain == -0.123 and effect.uncertainty == 0.01
        assert effect.cost == 9.5 and effect.extra_cost == 1.5
        assert shared.root in offer.roots


def test_unmeasured_failure_is_counted_without_a_fictitious_effect() -> None:
    with Catalog(profile="owner", clock=lambda: NOW) as owner:
        for invalid in (
            {"source": "verification"},
            {"uncertainty": -1},
            {"gain": 1.2},
            {"gain": None},
            {"failure": "timeout"},
            {"workload": workload(dependencies={"ranker": "v2"})},
        ):
            with pytest.raises(ValueError):
                capture(owner, **_trial(**invalid))
        assert not owner.history()
        failed = capture(owner, **_trial(gain=None, uncertainty=None, failure="timeout"))
        assert failed.status == "invalid" and failed.discovery.cost == 9.5
        assert failed.discovery.gain is None
        with pytest.raises(ValueError, match="exact measured"):
            measurement_screen(
                owner, failed.root, workload=workload(), stage="experiment", scale=100
            )


def test_representing_an_import_preserves_the_issuer_restrictions() -> None:
    with (
        Catalog(profile="issuer", clock=lambda: NOW) as owner,
        Catalog(profile="peer", clock=lambda: NOW + 1, owners=(owner,)) as peer,
    ):
        grant = dict(expires_at=NOW + 30, disclose=True, contribute=True)
        original = capture(owner, **_trial(share_with=("peer",), **grant))
        payload = owner.export((original.root,), destination="peer")
        (root,) = peer.import_bundle(payload, owner=owner, expected_digest=digest(payload))
        graph = measurement_screen(peer, root, workload=workload(), stage="experiment", scale=100)
        link = Projection(
            schema="discovery.v1",
            source=root,
            mapping=digest(["threshold", 100]),
            document=graph.root,
            omissions=(),
        )
        screen = review(
            graph,
            {},
            expected_root=graph.root,
            now=NOW + 1,
            projection=link,
            dependencies=workload().dependencies,
        )
        assert screen.verdict == "unresolved"
        # A measurement may stand on its own even when a model withheld
        # its prediction. A local grant cannot broaden the issuer's scope.
        derivative = capture(
            peer,
            **_trial(
                report=screen,
                run_id="replication-1",
                method="alternative",
                gain=0.1,
                lineage=("new-source",),
                comparison_root=digest("local comparison"),
                share_with=("third-party",),
                **grant,
            ),
        )
        assert {item.root for item in peer.history()} == {root, derivative.root}
        with pytest.raises(PermissionError):
            peer.export((derivative.root,), destination="third-party")
        owner.revoke(root, destination="peer")
        assert peer.history() == ()
        with pytest.raises(PermissionError):
            measurement_screen(
                peer, derivative.root, workload=workload(), stage="experiment", scale=100
            )
