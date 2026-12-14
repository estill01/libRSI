"""The session-to-research boundary preserves opaque source identities."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery.acquisition import Snapshot
from librsi.discovery.contracts import Action, DiscoverySpec
from librsi.discovery.decisions import learn
from librsi.discovery.diagnosis import Probe
from librsi.discovery.knowledge import Catalog
from librsi.discovery.learning import Episode, ResearchMemory, ResearchPolicy, ResearchTask
from librsi.discovery.lineage import development_root, research_key, research_marks
from librsi.identity import canonical_json, digest
from librsi.resources import Budget, Ledger
from librsi.sessions import Case, Cohort, Criterion, Goal, Request, Route, Sessions
from tests.test_dsc_information import _adapter, _inquiry
from tests.test_session_routes import _host

MENU = dict(direct=1, adaptive=1, reuse=1, learned=1)


def _development(name: str, entity: str = "source-user") -> Case:
    return Case(
        "record-" + name,
        {"document": "private body " + name},
        entity,
        ancestors=("origin-" + name,),
    )


def _run(
    path: Path, session_id: str, spec: DiscoverySpec, case: Case
) -> tuple[dict[str, Any], Cohort]:
    route = Route("learned", development_groups=1)
    host = _host((0.8, 0.95), (route,))
    panel = Cohort("train-" + session_id, (case, _development("unused", "untested-user")))
    host = replace(host, discovery=spec, cohorts=replace(host.cohorts, development=panel))
    with Sessions(path, host) as session:
        report = session.start(session_id, Request())
        assert report["round_count"] == 1 and report["audit_supported"]
        assert session.start(session_id, Request()) == report
        row = session.store.load(session_id)["state"]["rounds"][0]
    return row, host.route_cohort(route, panel, "search")


def _manual(key: str) -> Episode:
    return Episode(key, 0, "default", "generation", {}, MENU, "learned", 0.15, 1)


def _qualify(memory: ResearchMemory, task: ResearchTask) -> None:
    policy = ResearchPolicy.fit(memory.episodes(), scope="default", dependencies={})
    calls = []

    def evaluate(*args: Any) -> float:
        calls.append(args)
        return 0

    with pytest.raises(ValueError, match="independent"):
        memory.qualify(
            policy,
            [task],
            evaluation_id="attempt",
            evaluate=evaluate,
            ledger=Ledger(Budget(evaluations=20, compute_units=20)),
        )
    assert not calls


def test_session_training_uses_only_measured_development_members(tmp_path: Path) -> None:
    path = tmp_path / "profile.sqlite"
    first = _development("one")
    with (
        ResearchMemory(path, profile="default") as memory,
        Catalog(path, profile="default") as catalog,
    ):
        spec = DiscoverySpec("local", "owner", memory=memory, catalog=catalog)
        for name in ("one", "two", "three"):
            row, subset = _run(tmp_path / name, name, spec, _development(name))
            assert row["distribution"] == subset.root
            episode = memory.episodes()[-1]
            assert set(episode.lineage) == research_marks(subset)
            assert not episode.features and not episode.observation
            rendered = canonical_json([episode.to_dict(), catalog.history()[-1].to_dict()])
            assert all(
                secret not in rendered
                for secret in ("source-user", "origin-", "record-", "private body")
            )
            assert not set(episode.lineage).intersection(
                map(
                    research_key,
                    ("unused", "untested-user", "confirmation-0", "verification-0", "audit"),
                )
            )
        memory.record(_manual(first.case_id))
        assert len(memory.episodes()) == 4
    with ResearchMemory(path, profile="default") as reopened:
        policy = ResearchPolicy.fit(reopened.episodes(), scope="default", dependencies={})
        advice = policy.choose(
            stage="generation", features={}, alternatives=MENU, fallback="direct", budget=1
        )
        assert advice.estimates["learned"]["support"] == 1 and advice.abstained
        for alias in (
            first.case_id,
            first.group,
            *first.ancestors,
            first.root,
            digest(first.payload),
        ):
            _qualify(
                reopened,
                ResearchTask(
                    "new",
                    "other",
                    "generation",
                    {},
                    MENU,
                    "direct",
                    "adaptive",
                    "reuse",
                    1,
                    lineage=(alias,),
                ),
            )
        with reopened._db() as db:
            assert not reopened._overlaps(db, ["untested-user", "origin-unused", "record-unused"])
            assert reopened._overlaps(
                db, research_marks(Cohort("renamed", [Case("new-case", first.payload)]))
            )


def test_protected_exchange_panel_withholds_automatic_retraining(tmp_path: Path) -> None:
    path = tmp_path / "memory.sqlite"
    source = _development("panel")
    ids = research_marks(Cohort("private", [source]))
    with (
        ResearchMemory(path, profile="default") as memory,
        Catalog(path, profile="default") as catalog,
    ):
        with memory._db(write=True) as db:
            assert not memory._overlaps(db, ids)
            memory._append(
                db, "protected", "exchange:test", dict(ids=sorted(ids), request="request")
            )
        with pytest.raises(ValueError, match="protected"):
            memory.record(_manual(source.case_id))
        with pytest.raises(ValueError, match="protected"):
            catalog.observe(_manual(source.group), dependencies={})
        spec = DiscoverySpec("local", "owner", memory=memory, catalog=catalog)
        row, _ = _run(tmp_path / "reused", "session", spec, _development("renamed"))
        assert row["learning_withheld"] == "protected_overlap"
        assert not memory.episodes() and not catalog.history()
        _run(tmp_path / "fresh", "new", spec, _development("distinct", "fresh-user"))
        assert len(memory.episodes()) == len(catalog.history()) == 1
        _qualify(
            memory,
            ResearchTask(
                "source-user", "other", "generation", {}, MENU, "direct", "adaptive", "reuse", 1
            ),
        )


def test_learning_legacy_interrupted_append_keeps_exact_identity(tmp_path: Path) -> None:
    with ResearchMemory(profile="default") as current, ResearchMemory(profile="default") as legacy:
        spec = DiscoverySpec("local", "owner", memory=current)
        row, subset = _run(tmp_path / "run", "old", spec, _development("first"))
        latest = current.episodes()[0]
        old = replace(latest, lineage=(subset.root,), usage={})
        assert legacy.record(old) == old.root
        original = replace(spec, memory=legacy)
        token = {"session_id": "old"}
        for _ in range(2):
            learn(original, token, row, cohort=subset, usage=latest.usage)
        assert legacy.episodes() == (old,)
        with legacy._db() as db:
            assert legacy._overlaps(db, ["source-user"])
        with pytest.raises(PermissionError, match="cohort"):
            learn(original, token, row, cohort=Cohort("renamed", subset.cases))
        changed = {**row, "development_cost": 2 + row["development_cost"]}
        changed["development_root"] = development_root(changed)
        with pytest.raises(ValueError, match="conflicting"):
            learn(original, token, changed, cohort=subset)


def test_source_marks_align_legacy_claims_and_import_fingerprints(tmp_path: Path) -> None:
    raw = "discovery.research.id.v1:private name"
    panel = Cohort("development", [Case("example", {"value": 42}, entity=raw)])
    marks = research_marks(panel)
    assert raw not in canonical_json(sorted(marks))
    with (
        Catalog(profile="issuer", clock=lambda: 1) as owner,
        Catalog(tmp_path / "recipient", profile="default", clock=lambda: 1) as recipient,
        ResearchMemory(profile="default") as memory,
    ):
        memory.record(_manual(raw))
        with memory._db() as db:
            assert memory._overlaps(db, marks)
        item = owner.capture(
            kind="algorithm",
            family="example",
            run_id="example-record",
            method="fit",
            operations=("fit",),
            gain=0.2,
            cost=1,
            features={},
            lineage=tuple(marks),
            share_with=("default",),
            expires_at=5,
        )
        bundle = owner.export((item.root,), destination="default")
        recipient.import_bundle(bundle, owner=owner, expected_digest=digest(bundle))
        with recipient._db() as db:
            assert recipient._overlaps(db, [raw])
            assert recipient._overlaps(db, marks)
            assert not recipient._overlaps(db, ["independent"])
        with recipient._db(write=True) as db:
            recipient._append(
                db, "protected", "test:previous", dict(ids=["source-user"], request="prior")
            )
        spec = DiscoverySpec("local", "owner", memory=memory, catalog=recipient)
        row, _ = _run(tmp_path / "isolated", "trial", spec, _development("test"))
        assert row["learning_withheld"] == "protected_overlap"
        assert memory.episodes() == (_manual(raw),)


def test_weighted_probe_and_signed_episode_follow_the_agreed_goal(tmp_path: Path) -> None:
    quality_values = (0.8, 0.9, 0.7, 0.7, 0.95)
    routes = (
        Route("initial", expected_gain=0.9),
        Route("probe", expected_gain=0.8),
        Route("structural", expected_gain=0.01),
        Route("fallback", expected_gain=0.05),
    )
    base = _host(quality_values, routes)
    quality = base.metrics["quality"]
    delay = replace(
        quality, key="delay", direction="minimize", bounds=(0, 100), unit="ms", formula="mean delay"
    )
    goal = Goal((Criterion(quality), Criterion(delay)), weights={"quality": 1, "delay": 3})

    def measure(config, group):
        index = config["variant"]
        return [{"quality": quality_values[index], "delay": (90, 80, 40, 40, 100)[index]}]

    with (
        ResearchMemory(profile="default") as memory,
        ResearchMemory(profile="default") as legacy,
    ):
        spec = DiscoverySpec(
            "local",
            "owner",
            memory=memory,
            probes={"probe": Probe("probe", ("stage",))},
            actions={
                "initial": Action("search"),
                "probe": Action("probe", stage="diagnosis", diagnostic=True, requires=("initial",)),
                "structural": Action("invention", impact="probe", requires=("probe",)),
                "fallback": Action("search", requires=("probe",)),
            },
        )
        host = replace(
            base,
            goal=goal,
            discovery=spec,
            evaluate=measure,
            metrics={"quality": quality, "delay": delay},
        )
        with Sessions(tmp_path / "sessions", host) as session:
            result = session.start("weighted", Request())
            rows = session.store.load("weighted")["state"]["rounds"]
            assert result["audit_supported"] and result["recommended"] == {"variant": 3}
            assert [row["method"] for row in rows] == ["initial", "probe", "structural", "fallback"]
            # .35 expected normalized gain, minus the .10 already achieved.
            assert rows[2]["intent"]["predictions"]["structural"]["gain"] == pytest.approx(0.25)
            assert rows[2]["search"]["gain"] == pytest.approx(-0.1)
            assert rows[3]["search"]["gain"] == pytest.approx(0.15)
            assert rows[3]["gain"] == pytest.approx(0.35)
        episodes = memory.episodes()
        assert [episode.reward for episode in episodes] == pytest.approx([0.1, 0.35, 0.35, -0.0375])
        row = rows[2]
        old = replace(
            episodes[2], lineage=(row["distribution"],), reward=row["search"]["gain"], usage={}
        )
        legacy.record(old)
        learn(
            replace(spec, memory=legacy),
            {"session_id": "weighted"},
            row,
            cohort=host.cohorts.development,
            weighted_goal=goal,
            usage=episodes[2].usage,
        )
        assert legacy.episodes() == (old,)


@pytest.mark.parametrize("accepted", [True, False])
def test_episode_charges_acquisition_once_and_excludes_direct_checks(
    tmp_path: Path, accepted: bool
) -> None:
    snapshot = Snapshot(
        "owner",
        {"record-v1": "opaque-reference"} if accepted else {},
        {"dollars": 2, "tokens": 3, "memory_mb": 9},
    )
    inquiry = _inquiry(
        version=snapshot.version,
        maximum={"dollars": 3, "tokens": 5, "memory_mb": 10},
        handler=snapshot,
        operational=True,
    )
    base = _adapter(inquiry, [])
    assert base.discovery
    with ResearchMemory(profile="default") as memory:
        host = replace(
            base,
            discovery=replace(base.discovery, memory=memory),
            costs={
                **base.costs,
                "search": {"dollars": 2, "tokens": 4, "memory_mb": 6},
                "confirmation": {"dollars": 1, "tokens": 77, "memory_mb": 12},
            },
        )
        with Sessions(tmp_path, host, clock=lambda: 1) as session:
            report = session.start("job", Request())
        (episode,) = memory.episodes()
        if accepted:
            assert report["spent"]["tokens"] == 84 and report["spent"]["memory_mb"] == 12
            assert episode.usage == {"dollars": 4, "tokens": 7, "memory_mb": 9}
        else:
            assert episode.status == "failed" and episode.usage == snapshot.actual
        assert episode.cost == episode.usage["dollars"]


def test_zero_dollar_parallel_episode_uses_joined_development_bill(tmp_path: Path) -> None:
    base = _host((0.8, 0.95))
    with ResearchMemory(profile="default") as memory:
        host = replace(
            base,
            discovery=DiscoverySpec("local", "owner", memory=memory, parallelism=2),
            costs={
                **base.costs,
                "search": {"compute_units": 4, "memory_mb": 6},
                "audit": {"dollars": 1, "compute_units": 100},
            },
        )
        with Sessions(tmp_path, host) as session:
            report = session.start("test", Request())
            receipt = session.store.receipt("test", "search:0")
            assert receipt and receipt["result"]["child_cost"] == {
                "compute_units": 4,
                "memory_mb": 6,
            }
        (episode,) = memory.episodes()
        assert report["spent"]["compute_units"] == 104
        assert episode.cost == 0 and episode.usage == receipt["result"]["child_cost"]
