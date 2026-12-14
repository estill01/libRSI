"""Release acceptance for the measured workloads, including all unfavorable outcomes."""

from __future__ import annotations

import json
import socket
import subprocess
from copy import deepcopy
from dataclasses import replace
from statistics import fmean
from unittest.mock import Mock

import pytest

from benchmarks.discovery.archive import _collect, _Deadline, check, compare, prepare, raw, run
from benchmarks.discovery.evidence import Record, checksum, record
from benchmarks.discovery.field import Comparison, Permission
from benchmarks.discovery.protocol import (
    ABLATIONS,
    ARCHIVE,
    CAPS,
    DOMAINS,
    FAMILY,
    HORIZONS,
    PANELS,
    REGIMES,
    REGISTERED,
    assignment,
    freeze,
    read_protocol,
    stream_seed,
)
from benchmarks.discovery.research import WHEEL, SearchWorker
from benchmarks.discovery.results import PRICE, score
from benchmarks.discovery.sources import Source


@pytest.fixture(scope="module")
def retained():
    def offline(*args, **kwargs):
        raise AssertionError("network access during evidence replay")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket, "create_connection", offline)
        patch.setattr(socket.socket, "connect", offline)
        result = check()
    assert (
        result["complete"] and result["protocol"] == REGISTERED and result["scope"] == "registered"
    )
    assert result["field"] == "not-run"
    assert set(result["domains"]) == set(DOMAINS)
    return result


def test_dsc_082_run(retained):
    registration = read_protocol()["studies"]
    frozen = json.loads((ARCHIVE / "frozen.json").read_bytes())
    assert frozen["prior_wheel"] == WHEEL and frozen["limits"] == CAPS
    assert frozen["release"] == retained["release"] and not frozen["unavailable"]
    assert frozen["host"]["packages"]["scikit-learn"]["version"] == "1.10.0"
    for domain, design in DOMAINS.items():
        entry = retained["domains"][domain]
        assert entry["status"] == "completed" and entry["attempts"] > 0
        assert entry["evidence"] == ("fresh-local-model" if domain == "llm" else "offline")
        assert entry["study"] == registration[domain]["root"]
        assert set(entry["invoices"]) == set(design.arms)
        assert set(entry["panels"]) == set(PANELS)
        for bill in entry["invoices"].values():
            assert 0 < bill["preparation_seconds"] <= bill["total_seconds"] <= CAPS["seconds"]
            assert sum(bill["operations"].values()) + bill["history_trials"] <= CAPS["calls"]
            assert bill["operations"]["setup"] == bill["operations"]["selection"] == 1
        for panel in entry["panels"].values():
            for data in panel.values():
                assert data["n"] == data["primary"]["n"] == design.groups
                assert data["primary"]["alpha"] == pytest.approx(0.05 / FAMILY)
                for evidence in data["arms"].values():
                    assert evidence["n"] == design.groups * len(design.seeds)
                    assert evidence["censored"] + evidence["hit_count"] == evidence["n"]
                    assert evidence["failed"] <= evidence["censored"]
                    assert evidence["failed"] == evidence["measures"]["failures"]
                    if evidence["hit_count"]:
                        assert evidence["seconds_per_hit"] == pytest.approx(
                            (evidence["setup_seconds"] + evidence["serving_seconds"])
                            / evidence["hit_count"]
                        )
                    else:
                        assert evidence["seconds_per_hit"] is None
    # Re-hashing a tampered invoice cannot replace the lock made before exposure.
    original = raw(ARCHIVE, "llm")
    for change in ("missing", "removed", "replay"):
        data = deepcopy(original)
        actor = data["arms"]["expert"]
        if change == "missing":
            del data["arms"]["expert"]
        elif change == "removed":
            actor["ns"] -= actor["attempts"].pop(1)["ns"]
            actor["calls"] -= 1
        else:
            actor["attempts"][-1]["details"]["provider"] = "replay"
        with pytest.raises(ValueError):
            score(data, registration["llm"], {})


def test_dsc_083_increments(retained):
    domains = retained["domains"]
    assert set(domains["retrieval"]["invoices"]) >= set(ABLATIONS)
    for name, entry in domains.items():
        target = "learner" if name == "self" else "discovery"
        assert entry["invoices"][target]["path"] == "discovery"
        for phase in PANELS:
            for panel in entry["panels"][phase].values():
                table = panel["arms"]
                assert set(panel["comparisons"]) == set(table) - {target}
                for other, evidence in panel["comparisons"].items():
                    assert evidence["effect"]["mean"] == pytest.approx(
                        table[target]["quality"] - table[other]["quality"]
                    )
                    assert evidence["setup_delta_seconds"] == pytest.approx(
                        table[target]["setup_seconds"] - table[other]["setup_seconds"]
                    )
                    for h in HORIZONS:
                        assert evidence["net"][str(h)]["mean"] == pytest.approx(
                            table[target]["net"][str(h)] - table[other]["net"][str(h)]
                        )
                if name == "retrieval":
                    topics = panel["topics"]
                    assert set(topics) == {"seen", "unseen", "unmapped"}
                    assert sum(t["n"] for t in topics.values()) == panel["n"]
                    assert not set(topics["unseen"]["headings"]) & set(topics["seen"]["headings"])
                    expected = sum(
                        sign * table[k]["quality"]
                        for sign, k in (
                            (1, target),
                            (-1, "without_diagnosis"),
                            (-1, "without_invention"),
                            (1, "without_diagnosis_invention"),
                        )
                    )
                    assert panel["interaction"]["mean"] == pytest.approx(expected)
    controls = json.loads((ARCHIVE / "controls.json").read_bytes())
    assert controls["null"]["adjusted"] < 500 and not controls["stale"]
    assert controls["plateau"] != "benefit" and controls["misleading"]["direct"] == "harm"


def test_dsc_084_replicate(retained):
    raw_data = raw(ARCHIVE, "self")
    release = json.loads((ARCHIVE / "frozen.json").read_bytes())
    assert raw_data["arms"]["prior"]["preparation"]["wheel"] == WHEEL
    assert not set(release["streams"][PANELS[0]].values()) & set(
        release["streams"][PANELS[1]].values()
    )
    for phase in PANELS:
        for seed in DOMAINS["self"].seeds:
            assert release["streams"][phase][str(seed)] == stream_seed(phase, seed)
    benchmark = retained["domains"]["self"]
    for method in ("transfer", "frozen", "learner", "without_transfer"):
        assert benchmark["invoices"][method]["history_trials"] > 0
        assert benchmark["invoices"][method]["historical_seconds"] > 0
    for phase, series in benchmark["panels"].items():
        assert set(series) == set(REGIMES)
        for regime, panel in series.items():
            rows = raw_data["arms"]["learner"]["attempts"]
            sample = [
                r for r in rows if r["phase"] == phase and r["details"].get("regime") == regime
            ]
            learner = panel["arms"]["learner"]
            assert learner["quality"] == pytest.approx(fmean(r["score"] for r in sample))
            assert len(learner["measures"]["generations"]) == 3
            assert learner["measures"]["recovery_seconds"] > 0
            evaluation = panel["comparisons"]["adaptive"]
            for checkpoint in ("early", "late"):
                assert evaluation[checkpoint]["n"] == DOMAINS["self"].groups
            slope = evaluation["marginal_net"]
            horizon = evaluation["supported_crossover"]
            if horizon is None:
                assert slope["lower"] <= 0 or slope["lower"] == slope["upper"]
            else:
                cost = evaluation["setup_delta_seconds"] * PRICE
                assert horizon * slope["lower"] > cost
                assert horizon == 1 or (horizon - 1) * slope["lower"] <= cost
            # An unqualified learner retains the same adaptive investigation.
            # Shared decisions must earn the same verified outcomes.
            if benchmark["invoices"]["learner"]["declined"]:
                assert learner["quality"] == panel["arms"]["adaptive"]["quality"]
                assert learner["hit_count"] == panel["arms"]["adaptive"]["hit_count"]


def test_dsc_085_recurring(retained):
    before = checksum(ARCHIVE / "manifest.json")
    assert not compare(retained, retained)["regressions"]
    adjusted = deepcopy(retained)
    adjusted["release"] = "planted regression"
    changed = adjusted["domains"]["retrieval"]["panels"]["replication"]["all"]["arms"]["discovery"]
    changed["failed"] += 1
    assert compare(retained, adjusted)["regressions"] == ["retrieval/replication/all"]
    data = raw(ARCHIVE, "retrieval")
    study = read_protocol()["studies"]["retrieval"]
    design = DOMAINS["retrieval"]
    new = freeze(
        design,
        assignment(design, data["strata"], 991),
        seed=991,
        inputs=data["inputs"],
        original=study["root"],
    )
    assert new["exploratory"] and new["root"] != study["root"]
    with pytest.raises(ValueError):
        compare(retained, {**retained, "protocol": new["root"]})
    with pytest.raises(ValueError, match="overwrite"):
        run(ARCHIVE)
    with pytest.raises(ValueError, match="immutable"):
        prepare(ARCHIVE, seed=991)
    assert checksum(ARCHIVE / "manifest.json") == before


def test_dsc_086_field():
    writes = []
    rollbacks: list[str] = []
    outcomes: dict[str, tuple[float, float, float]] = {}
    ids = [str(i) for i in range(6)]
    spec: Record = dict(
        population="test",
        baseline="base",
        candidate="new",
        reference="independent",
        seed=12,
        due=10,
        simulation=True,
    )
    grant = Permission(
        "test",
        "independent",
        14,
        lambda e, m: True,
        lambda op, entity, m: writes.append((op, m)),
        rollbacks.append,
        outcomes.get,
    )
    shadow = Comparison(ids, permission=grant, **spec)
    for key in ids:
        left, right = shadow.expose(key, when=1, measure=lambda op, m: 1.0)
        for op in (left, right):
            shadow.respond(op, when=6, source="independent", outcome=float(op == right))
    assert not shadow.report(now=0)["exposed"]
    with pytest.raises(ValueError, match="contradictory"):
        shadow.respond(right, when=6, source="independent", outcome=0)
    assert not writes and not shadow.report(now=5)["responses"]
    report = shadow.report(now=10)
    assert report["pairs"] == 6 and not report["customer_benefit"] and report["actual_cost"] == 12
    with pytest.raises(PermissionError):
        shadow.restore("never serves")
    with pytest.raises(PermissionError):
        Comparison(ids, mode="controlled", **spec)
    with pytest.raises(PermissionError):
        Comparison(ids, mode="controlled", permission=replace(grant, expires_at=5), **spec)
    trial = Comparison(ids, mode="controlled", permission=grant, minimum_baseline=0.5, **spec)
    for e in ids:
        (op,) = trial.expose(e, when=1, measure=lambda op, m: 2.0)
        assert trial.expose(e, when=1, measure=lambda op, m: 2.0) == [op]
        if e == "5":
            continue
        with pytest.raises(PermissionError, match="independent"):
            trial.respond(op, when=4, source="independent", outcome=1)
        outcomes[op] = 4.0, float(writes[-1][1] == "new"), 0.5
        trial.respond(op, when=4, source="independent", outcome=outcomes[op][1], charge=0.5)
    assert len(writes) == 6 and trial.report(now=3)["actual_cost"] == 12
    assert all({m for _, m in writes[i : i + 2]} == {"base", "new"} for i in (0, 2, 4))
    final = trial.report(now=10)
    assert final["drift"] and final["pairs"] == 2 and final["effect"] is None
    assert final["actual_cost"] == 14.5 and not final["customer_benefit"]
    assert max(final["attrition"].values()) == pytest.approx(1 / 3)
    trial.restore("drift")
    trial.restore("drift")
    assert len(rollbacks) == 1 and trial.report(now=11)["reverted"]
    uncertain = Comparison(ids[::-1], mode="controlled", permission=grant, **spec)
    with pytest.raises(ValueError):
        uncertain.expose("0", when=1, measure=lambda op, m: -1.0)
    assert uncertain.report(now=2)["unsettled"] and uncertain.reverted
    assert uncertain.report(now=2)["actual_cost"] is None
    unpriced = Comparison(ids, **spec)
    with pytest.raises(ValueError, match="charges"):
        unpriced.expose("2", when=1, measure=lambda op, m: -1)
    assert not unpriced.reverted and unpriced.report(now=2)["actual_cost"] is None


def test_interrupted_receipts_survive_cleanup_failure(tmp_path, monkeypatch):
    # No application data or policy is necessary for this recovery control.
    design = DOMAINS["software"]
    fake = Source({}, {"controls": [f"f-{i}" for i in range(120)]}, "control")
    protocol = freeze(design, fake.panels("software", 12), seed=12, inputs=fake.root)
    actor = Mock(attempts=[record("incumbent", "setup", "mock", 1)])
    actor.select.side_effect = _Deadline()
    actor.close.side_effect = RuntimeError("failed close")
    monkeypatch.setattr("benchmarks.discovery.archive.Investigation", lambda *a, **kw: actor)
    result = _collect(
        "software",
        fake,
        protocol,
        {"scope": "public-regression", "root": "control"},
        tmp_path / "unavailable",
        tmp_path,
    )
    assert result["blocked"] == "_Deadline"
    assert result["failure"]["status"] == "timeout" and result["failure"]["ns"] > 0
    assert result["partial"]["incumbent"][-1]["status"] == "failed"
    process = Mock()
    process.communicate.side_effect = subprocess.TimeoutExpired("child", 15)
    process.poll.return_value = None
    worker = SearchWorker.__new__(SearchWorker)
    worker.process = process
    with pytest.raises(subprocess.TimeoutExpired):
        worker.close()
    process.kill.assert_called_once()
    process.wait.assert_called_once()


def test_field_withdrawn_authority_and_delayed_responses():
    ids = [f"u{i}" for i in range(40)]
    valid = True
    observed: dict[str, tuple[float, float, float]] = {}
    spec: Record = dict(
        population="test",
        reference="survey",
        baseline="a",
        candidate="b",
        seed=17,
        due=12,
        simulation=True,
    )
    grant = Permission(
        "test",
        "survey",
        20,
        lambda e, m: valid,
        lambda op, e, m: observed.update({op: (8.0, float(m == "b"), 0.0)}),
        lambda key: None,
        observed.get,
    )
    with pytest.raises(ValueError):
        Comparison(["1", "1", "2", "3"], **spec)
    with pytest.raises(ValueError):
        Comparison(ids, mode="live", **spec)
    with pytest.raises(ValueError):
        Comparison(ids, max_attrition=1, **spec)
    trial = Comparison(ids, permission=grant, mode="controlled", **spec)
    malformed: Record = {"authorized": "self-approved"}
    with pytest.raises(TypeError):
        replace(grant, **malformed)
    unsupported = Comparison(
        ids, permission=replace(grant, observe=None), mode="controlled", **spec
    )
    assert not unsupported.report(now=10)["authority_current"]
    for entity in ids:
        (op,) = trial.expose(entity, when=1, measure=lambda op, m: 0.0)
        if entity == ids[0]:
            assert trial.report(now=1)["exposed"] in ({"a": 1}, {"b": 1})
        with pytest.raises(PermissionError):
            trial.respond(op, when=8, source="self", outcome=1)
        with pytest.raises(ValueError):
            trial.respond(op, when=0, source="survey", outcome=1)
        trial.respond(op, when=8, source="survey", outcome=observed[op][1])
    assert trial.report(now=7)["pairs"] == 0
    summary = trial.report(now=12)
    assert summary["authority_current"] and not summary["customer_benefit"]
    assert summary["effect"]["lower"] > 0
    with pytest.raises(ValueError):
        trial.expose(ids[0], when=1, measure=lambda op, m: 1.0)
    previous = observed.pop(op)
    assert not trial.report(now=13)["authority_current"]
    observed[op] = previous
    valid = False
    assert not trial.report(now=14)["authority_current"]
    revoked = Comparison(ids, permission=grant, mode="controlled", **spec)
    with pytest.raises(PermissionError):
        revoked.expose(ids[0], when=1, measure=lambda op, m: 0.0)
    assert not trial.report(now=20)["authority_current"]


def test_field_immutable_consent_and_concurrent_retry():
    from concurrent.futures import ThreadPoolExecutor
    from dataclasses import FrozenInstanceError
    from threading import Event

    from librsi.discovery.field import Comparison, Permission

    received = Event()
    resume = Event()
    authorized = True
    operations = []
    outcomes: dict[str, tuple[float, float, float]] = {}

    def change(op, entity, method):
        operations.append(op)
        received.set()
        assert resume.wait(timeout=5)

    def permitted(entity, method):
        if not authorized:
            raise ConnectionError("private authority failure")
        return True

    grant = Permission("demo", "survey", 30, permitted, change, operations.append, outcomes.get)
    study = Comparison(
        ("a", "b", "c", "d"),
        population="demo",
        baseline="old",
        candidate="new",
        reference="survey",
        seed=11,
        due=20,
        mode="controlled",
        simulation=True,
        permission=grant,
    )
    for field, value in (("simulation", False), ("due", 31), ("mode", "shadow")):
        with pytest.raises(FrozenInstanceError):
            setattr(study, field, value)

    def deliver():
        return study.expose("a", when=1, measure=lambda *_: 1)

    with ThreadPoolExecutor(max_workers=1) as pool:
        sent = pool.submit(deliver)
        try:
            assert received.wait(timeout=5)
            with pytest.raises(RuntimeError, match="in progress"):
                deliver()
        finally:
            resume.set()
        (op,) = sent.result(timeout=5)
    assert deliver() == operations == [op]
    outcomes[op] = (10, 1, 0)
    authorized = False
    with pytest.raises(PermissionError, match="permission"):
        study.respond(op, when=10, source="survey", outcome=1)
    assert not study.report(now=11)["responses"]
    authorized = True
    outcomes[op] = (10, True, 0)
    with pytest.raises(PermissionError, match="independent"):
        study.respond(op, when=10, source="survey", outcome=1)
    outcomes[op] = (10, 1, 0)
    study.respond(op, when=10, source="survey", outcome=1)
    assert study.report(now=11)["authority_current"]
    authorized = False
    report = study.report(now=21)
    assert not report["authority_current"] and not report["customer_benefit"]
    assert report["actual_cost"] == 1
    with pytest.raises(ValueError, match="reason"):
        study.restore(" ")
    study.restore("consent withdrawn")
    assert study.reverted


def test_field_interruption_leaves_unsettled_exposure():
    rollbacks: list[str] = []

    def lost(*args):
        raise KeyboardInterrupt

    grant = Permission("demo", "survey", 30, lambda *_: True, lost, rollbacks.append)
    study = Comparison(
        ("a", "b", "c", "d"),
        population="demo",
        baseline="old",
        candidate="new",
        reference="survey",
        seed=17,
        due=20,
        mode="controlled",
        simulation=True,
        permission=grant,
    )
    with pytest.raises(KeyboardInterrupt):
        study.expose("a", when=2, measure=lambda *_: 0)
    assert len(study.unsettled) == len(rollbacks) == 1
    report = study.report(now=20)
    assert report["reverted"] and not report["customer_benefit"] and report["actual_cost"] is None
    with pytest.raises(ValueError, match="rolled back"):
        study.expose("a", when=2, measure=lambda *_: 0)
