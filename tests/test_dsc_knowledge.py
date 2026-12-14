"""B44 tests use actual typed procedures with controlled, independent recipients."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from librsi.discovery import DiscoveryLibrary
from librsi.discovery.knowledge import KINDS, Catalog, Finding, Template
from librsi.identity import digest
from librsi.representations.procedure import Environment, Procedure
from librsi.resources import Budget, BudgetExceeded, Ledger

PINS = {"model": "v1"}
PUBLIC = {"uncertainty": True}


def record(catalog, family, **overrides):
    data = dict(
        kind="composition",
        family=family,
        run_id="dev-" + family,
        features=PUBLIC,
        cost=2,
        gain=0.3,
        uncertainty=0.01,
        operations=("predict", "conditional_verification"),
        method="host-" + family,
        parameters={"threshold": 2},
        dependencies=PINS,
    )
    return catalog.capture(**{**data, **overrides})


def test_dsc_053_catalog(tmp_path: Path) -> None:
    native_path = tmp_path / "original.sqlite"
    with DiscoveryLibrary(native_path, context="lab") as old:
        native = old.record(
            kind="opaque",
            run_id="r",
            family="prior",
            gain=0.01,
            procedure={"old": "implementation"},
        )
    path = tmp_path / "store.sqlite"
    with Catalog(path, profile="lab", clock=lambda: 1) as store:
        assert store.retain(Finding(native, "observed")) == native.root
        for i, kind in enumerate(KINDS):
            row = record(
                store,
                kind,
                kind=kind,
                share_with=("other",),
                expires_at=100,
                lineage=(f"source-{i}",),
            )
            assert row.root == store.retain(row)
        failed = record(store, "failed", status="failed", gain=-0.1, failure="regression")
        unresolved = record(store, "unknown", status="unresolved", gain=None)
        timeout = record(store, "timed", failure="timeout", gain=None)
        assert timeout.status == "invalid"
        with pytest.raises(ValueError, match="invalid"):
            record(store, "bad", failure="timeout", gain=-1)
        with pytest.raises(ValueError, match="nondevelopment"):
            record(store, "protected", source="confirmation")
        for field in ("private_label", "heldout_score", "future_win", "prompt"):
            with pytest.raises(ValueError, match="private"):
                record(store, "private", features={field: 1})
        with pytest.raises(ValueError, match="retention"):
            record(store, "unbounded", share_with=("other",))
    with Catalog(path, profile="lab", clock=lambda: 1) as store:
        rows = store.history()
        assert len(rows) == len(KINDS) + 4
        assert rows[0].discovery == native
        assert [r.discovery.kind for r in rows[1:-3]] == list(KINDS)
        assert rows[-3:] == (failed, unresolved, timeout)
        assert failed.discovery.cost == 2 and failed.discovery.features == PUBLIC
        assert not timeout.discovery.promising
        with Catalog(profile="other", clock=lambda: 2) as recipient:
            text = store.export([r.root for r in rows[1:-3]], destination="other")
            for _ in range(2):
                recipient.import_bundle(text, owner=store, expected_digest=digest(text))
            assert len(recipient.history()) == len(KINDS)
            assert {r.root for r in recipient.history()} == {r.root for r in rows[1:-3]}
    with DiscoveryLibrary(native_path, context="lab") as old:
        assert old.history() == (native,)


def test_dsc_054_abstract():
    with Catalog(profile="lab") as store:
        first = record(store, "one", lineage=("shared",), features={**PUBLIC, "depth": 2})
        record(store, "alias", lineage=("shared",), features={**PUBLIC, "depth": 3})
        assert store.principles(dependencies=PINS) == ()
        second = record(store, "two", parameters={"threshold": 3})
        (original,) = store.principles(dependencies=PINS)
        assert original.operations == ("predict", "conditional_verification")
        assert original.conditions == PUBLIC and original.parameters["threshold"] == (2, 3)
        assert original.applies("contrary", PUBLIC, PINS)
        counter = record(store, "contrary", gain=-0.3)
        invalid = record(store, "missing", failure="timeout", gain=None)
        (revised,) = store.principles(dependencies=PINS)
        assert {first.root, second.root, counter.root} <= set(revised.sources)
        assert revised.invalid == (invalid.root,) and revised.negatives == (counter.root,)
        assert not revised.applies("contrary", PUBLIC, PINS)
        assert not revised.applies("new", {"uncertainty": False}, PINS)
        assert revised.applies("new", PUBLIC, PINS)
        assert revised.root != original.root and revised.falsifiers
        assert revised.gain == pytest.approx(0.3) and revised.uncertainty >= 0.01
        assert store.principles(dependencies={"model": "v2"}) == ()


def template(store):
    record(store, "a", lineage=("ancestor",))
    record(store, "b", parameters={"threshold": 3})
    (pattern,) = store.principles(dependencies=PINS)
    return Template(
        pattern, "conditional", {"x": "number"}, {"y": "number"}, ("verify",), ("preserve",)
    )


def environment(visits):
    def conditional(program, inputs, ledger):
        visits.append(inputs["x"])
        x = inputs["x"]
        return {"y": abs(x) if x < program.config["threshold"] else x}

    return Environment(
        bindings={"conditional": conditional}, capabilities=frozenset({"verify"}), dependencies=PINS
    )


def target():
    return Procedure(
        "solve", "map", "original", {"x": "number"}, {"y": "number"}, capabilities=("verify",)
    )


def instantiate(tpl, env, **changes):
    data = dict(
        target=target(),
        family="recipient",
        features=PUBLIC,
        environment=env,
        parameters={"threshold": 2},
    )
    return tpl.instantiate(**{**data, **changes})


def test_dsc_055_instantiate():
    visits: list[int] = []
    env = environment(visits)
    with Catalog(profile="lab") as store:
        tpl = template(store)
        simple = instantiate(tpl, env)
        other = replace(target(), inputs={"value": "integer"}, outputs={"result": "number"})
        before = Procedure(
            "read",
            "map",
            "expression",
            other.inputs,
            {"x": "number"},
            config={"expressions": {"x": "value"}},
        )
        after = Procedure(
            "write",
            "map",
            "expression",
            {"y": "number"},
            other.outputs,
            config={"expressions": {"result": "y"}},
        )
        adapted = instantiate(
            tpl, env, target=other, before=before, after=after, parameters={"threshold": 3}
        )
        with pytest.raises(ValueError, match="signature"):
            instantiate(tpl, env, target=other)
        with pytest.raises(PermissionError, match="capabilities"):
            instantiate(
                tpl, env, target=other, before=replace(before, capabilities=("write",)), after=after
            )
        with pytest.raises(PermissionError):
            instantiate(tpl, replace(env, dependencies={}))
        with pytest.raises(PermissionError):
            instantiate(tpl, replace(env, bindings={}))
        with pytest.raises(ValueError, match="binding"):
            instantiate(tpl, env, parameters={"threshold": 4})
        assert not visits
        ledger = Ledger(Budget(compute_units=6))
        assert simple.run({"x": -4}, environment=env, ledger=ledger) == {"y": 4}
        assert adapted.run({"value": -5}, environment=env, ledger=ledger) == {"result": 5}
        assert visits == [-4, -5] and ledger.usage["compute_units"] == 6
        assert simple.root != adapted.root and adapted.parent == other.root
        assert adapted.config["discovery"]["template"] == tpl.root
        assert Procedure.from_dict(adapted.to_dict()).root == adapted.root


def _transfer(store, tpl, candidate, env, version, **overrides):
    def evaluate(case, arm, ledger):
        x = -int(case.split("-")[-1]) - 1
        if isinstance(arm, Procedure):
            result = arm.run({"x": x}, environment=env, ledger=ledger)["y"]
        else:
            result = x
        if version == "invalid":
            raise TimeoutError()
        return float(result == (x if version == "shift" else abs(x))), {
            "preserve": version != "unsafe"
        }

    args = dict(
        family="recipient",
        features=PUBLIC,
        dependencies=PINS,
        evaluation_id=version,
        cases=[f"{version}-{i}" for i in range(12)],
        evaluate=evaluate,
        ledger=Ledger(Budget(evaluations=36, compute_units=74)),
        quotes={"candidate": 2, "direct": 2, "reuse": 2},
        adaptation=2,
    )
    return store.replicate(tpl, candidate, **{**args, **overrides})


def test_dsc_056_replicate(tmp_path):
    visits: list[int] = []
    env = environment(visits)
    path = tmp_path / "local.sqlite"
    with Catalog(path, profile="lab") as store:
        tpl = template(store)
        candidate = instantiate(tpl, env)
        args: dict[str, Any] = dict(family="recipient", features=PUBLIC, dependencies=PINS)
        assert store.disposition(tpl, candidate, **args) == "provisional"
        decline = _transfer(store, tpl, candidate, env, "other", features={})
        assert decline["status"] == "declined" and not visits
        for bad in ({"family": "a"}, {"ancestors": ["ancestor"]}, {"cases": ["dev-b"]}):
            with pytest.raises(ValueError):
                _transfer(store, tpl, candidate, env, "bad", **bad)
        with pytest.raises(BudgetExceeded):
            _transfer(store, tpl, candidate, env, "short", ledger=Ledger(Budget(evaluations=35)))
        assert not visits
        ledger = Ledger(Budget(evaluations=36, compute_units=74))
        result = _transfer(store, tpl, candidate, env, "good", ledger=ledger)
        assert result["status"] == "supported" and result["qualified"]
        assert result["cost"] == ledger.usage["compute_units"] == 74
        assert set(result["effects"]) == {"direct", "reuse"}
        assert store.disposition(tpl, candidate, **args) == "supported"
        assert (
            store.disposition(tpl, candidate, **{**args, "features": {**PUBLIC, "other": 1}})
            == "restricted"
        )
    with Catalog(path, profile="lab") as store:
        assert _transfer(store, tpl, candidate, env, "good") == result
        assert len(visits) == 12
        with pytest.raises(ValueError, match="overlaps"):
            _transfer(store, tpl, candidate, env, "again", ancestors=["good-1"])
        loss = _transfer(store, tpl, candidate, env, "shift")
        assert loss["status"] == "rejected" and loss["effects"]["direct"]["harm"] == 12
        assert store.disposition(tpl, candidate, **args) == "rejected"
        assert not _transfer(store, tpl, candidate, env, "invalid")["valid"]
        assert not _transfer(store, tpl, candidate, env, "unsafe")["valid"]
        assert _transfer(store, tpl, candidate, env, "fresh")["qualified"]
        assert store.disposition(tpl, candidate, **args) == "supported"


def test_dsc_057_invalidate(tmp_path):
    now = [1]
    paths = [tmp_path / name for name in ("owner.sqlite", "reader.sqlite")]
    with Catalog(paths[0], profile="lab", clock=lambda: now[0]) as owner:
        tpl = template(owner)
        env = environment([])
        candidate = instantiate(tpl, env)
        assert _transfer(owner, tpl, candidate, env, "test")["qualified"]
        share = record(
            owner, "published", operations=("other",), share_with=("reader",), expires_at=10
        )
        stable = record(owner, "stable", dependencies={}, operations=("stable",))
        derived = record(
            owner, "derived", dependencies={}, lineage=(share.root,), operations=("derived",)
        )
        archive = owner.export((share.root,), destination="reader")
        root = digest(archive)
        with Catalog(paths[1], profile="reader", clock=lambda: now[0]) as reader:
            with pytest.raises(PermissionError, match="foreign"):
                reader.retain(share)
            with pytest.raises(ValueError, match="digest"):
                reader.import_bundle(archive + " ", owner=owner, expected_digest=root)
            with pytest.raises(PermissionError):
                owner.import_bundle(archive, owner=owner, expected_digest=root)
            reader.import_bundle(archive, owner=owner, expected_digest=root)
            assert reader.history() == (share,)
            assert reader.suggest(
                family="published",
                features=PUBLIC,
                dependencies=PINS,
                alternatives=("host-published",),
            ) == ("host-published",)
        with Catalog(paths[1], profile="reader") as offline:
            assert not offline.history()
        with Catalog(paths[1], profile="reader", clock=lambda: now[0], owners=(owner,)) as reader:
            assert reader.history() == (share,)
            owner.revoke(share.root, destination="reader")
            assert reader.history() == ()
            with pytest.raises(PermissionError):
                reader.import_bundle(archive, owner=owner, expected_digest=root)
        retired = owner.change_dependency("model", "v2")
        assert share.root in retired and owner.history() == (stable,)
        assert derived in owner.history(historical=True)
        assert (
            owner.disposition(
                tpl, candidate, family="recipient", features=PUBLIC, dependencies=PINS
            )
            == "restricted"
        )
        revised = record(owner, "new", operations=("fresh",), dependencies={}, expires_at=5)
        owner.withdraw(stable.root, reason="superseded", superseded_by=revised.root)
        assert owner.history() == (revised,)
        now[0] = 5
        assert not owner.history()


def test_interrupted_recipient_holds_and_contract_boundaries():
    with Catalog(profile="lab") as store:
        tpl = template(store)
        env = environment([])
        candidate = instantiate(tpl, env)
        args: dict[str, Any] = dict(family="recipient", features=PUBLIC, dependencies=PINS)
        assert _transfer(store, tpl, candidate, env, "initial")["qualified"]

        def fail(case, arm, ledger):
            raise KeyboardInterrupt()

        with pytest.raises(KeyboardInterrupt):
            _transfer(store, tpl, candidate, env, "lost", evaluate=fail)
        assert store.disposition(tpl, candidate, **args) == "provisional"
        assert store.assessments()["lost"]["maximum"] == 74
        with pytest.raises(ValueError, match="unresolved"):
            _transfer(store, tpl, candidate, env, "lost")
        with pytest.raises(ValueError, match="conflicting"):
            _transfer(store, tpl, candidate, env, "lost", adaptation=3)
        with pytest.raises(ValueError, match="maximum"):
            store.reconcile_transfer("lost", cost=75)
        store.reconcile_transfer("lost", cost=4)
        assert _transfer(store, tpl, candidate, env, "lost")["interrupted"]
        assert store.assessments()["lost"]["cost"] == 4
        with pytest.raises(ValueError, match="bound"):
            _transfer(store, tpl, target(), env, "unbound")
        with pytest.raises(ValueError, match="both direct"):
            _transfer(store, tpl, candidate, env, "control", quotes={"candidate": 1})
        with pytest.raises(ValueError, match="minimum tests"):
            replace(tpl, minimum_tests=())
        with pytest.raises(ValueError, match="already binds"):
            instantiate(tpl, env, target=candidate)
        with pytest.raises(ValueError, match="circular"):
            store.withdraw("missing", reason="unknown")


def test_only_curated_current_findings_can_leave_the_profile():
    with (
        DiscoveryLibrary(context="lab") as legacy,
        Catalog(profile="lab", clock=lambda: 1) as owner,
        Catalog(profile="reader", clock=lambda: 100) as late,
    ):
        opaque = legacy.record(
            kind="legacy",
            run_id="old",
            family="tested",
            procedure={"opaque": "code"},
            gain=0.5,
            share_with=("reader",),
        )
        owner.retain(Finding(opaque, "observed", expires_at=5))
        assert owner.principles(dependencies={}) == ()
        with pytest.raises(PermissionError, match="curated"):
            owner.export((opaque.root,), destination="reader")
        item = record(owner, "sample", share_with=("reader",), expires_at=5)
        text = owner.export((item.root,), destination="reader")
        with pytest.raises(PermissionError, match="expired"):
            late.import_bundle(text, owner=owner, expected_digest=digest(text))
        with pytest.raises(PermissionError):
            late.revoke(item.root, destination="lab")
        with pytest.raises(ValueError, match="empty"):
            owner.export((), destination="reader")
        with pytest.raises(ValueError, match="sequence"):
            record(owner, "empty", operations=())


def test_related_findings_are_one_observation():
    with Catalog(profile="lab") as catalog:
        first = record(catalog, "primary")
        direct = record(catalog, "direct", lineage=(first.root,))
        # A different intermediate implementation does not turn its
        # descendant into an independent experimental unit.
        bridge = record(catalog, "other", operations=("translate",), lineage=(direct.root,))
        record(catalog, "grandchild", lineage=(bridge.root,))
        native = replace(
            first.discovery, family="native", run_id="copy", parent=first.discovery.record.ref
        )
        catalog.retain(Finding(native, "observed"))
        assert not catalog.principles(dependencies=PINS)
        record(catalog, "independent")
        (principle,) = catalog.principles(dependencies=PINS)
        assert principle.support == 2
        assert first.root in principle.source_ids and direct.root in principle.source_ids
        catalog.withdraw(first.root, reason="invalid reference")
        assert [r.discovery.family for r in catalog.history()] == ["independent"]
        assert len(catalog.history(historical=True)) == 6

    with Catalog(profile="lab") as catalog:
        tpl = template(catalog)
        visits: list[Any] = []
        env = environment(visits)
        candidate = instantiate(tpl, env)
        for ancestor in (tpl.principle.sources[0], tpl.principle.root, tpl.root):
            with pytest.raises(ValueError, match="overlap"):
                _transfer(catalog, tpl, candidate, env, "related", ancestors=(ancestor,))
        assert not visits and catalog.assessments() == {}

        def retire(case, arm, ledger):
            catalog.withdraw(tpl.principle.sources[0], reason="retired during transfer")
            return float(isinstance(arm, Procedure)), {"preserve": True}

        late = _transfer(catalog, tpl, candidate, env, "late", evaluate=retire)
        assert late["status"] == "restricted" and not late["qualified"]
        assert late["cost"] == 74


def test_import_dependencies_and_local_harm(tmp_path):
    def clock():
        return 1

    def advice(catalog):
        return catalog.suggest(
            family="published", features=PUBLIC, dependencies=PINS, alternatives=("host-published",)
        )

    path = tmp_path / "recipient.sqlite"
    with Catalog(profile="issuer", clock=clock) as owner:
        parent = record(owner, "published", share_with=("reader",), expires_at=10)
        bundle = owner.export([parent.root], destination="reader")
        with Catalog(path, profile="reader", clock=clock) as reader:
            reader.import_bundle(bundle, owner=owner, expected_digest=digest(bundle))
            assert advice(reader) == ("host-published",)
            local = record(
                reader,
                "published",
                run_id="local-failure",
                status="failed",
                gain=-0.1,
                failure="observed regression",
            )
            assert not advice(reader)
            child = record(
                reader, "derived", lineage=(parent.root,), share_with=("third",), expires_at=9
            )
            grandchild = record(
                reader, "below", lineage=(child.root,), share_with=("third",), expires_at=8
            )
            by_alias = record(reader, "alias", lineage=(parent.discovery.run_id,))
            unrelated = record(reader, "independent", share_with=("third",), expires_at=8)
            assert parent in reader.history() and grandchild in reader.history()
            assert by_alias in reader.history() and reader.export(
                [unrelated.root], destination="third"
            )
            with pytest.raises(PermissionError):
                reader.export([grandchild.root], destination="third")
        with Catalog(path, profile="reader", clock=clock) as offline:
            assert offline.history() == (local, unrelated)
            assert not advice(offline)
        with Catalog(path, profile="reader", clock=clock, owners=(owner,)) as reader:
            assert parent in reader.history() and not advice(reader)
            # Only explicit supersession removes the local counterevidence.
            fresh = record(reader, "published", run_id="fresh-local")
            assert not advice(reader)
            reader.withdraw(local.root, reason="fresh measurement", superseded_by=fresh.root)
            assert advice(reader) == ("host-published",)
            owner.revoke(parent.root, destination="reader")
            assert reader.history() == (unrelated, fresh)
            assert child not in reader.history(historical=True)
            with pytest.raises(PermissionError):
                reader.export([child.root], destination="third")

        too_long = record(
            owner, "retained", lineage=(parent.root,), share_with=("reader",), expires_at=20
        )
        with pytest.raises(PermissionError):
            owner.export([too_long.root], destination="reader")


def test_supersession_requires_a_surviving_successor(tmp_path: Path) -> None:
    path = tmp_path / "history.sqlite"
    with Catalog(path, profile="local", clock=lambda: 4) as store:
        origin = record(store, "source")
        expired = record(store, "old", expires_at=3)
        derived = record(store, "child", lineage=(origin.discovery.run_id,))
        grandchild = record(store, "grandchild", lineage=(derived.root,))
        successor = record(store, "fresh")
        for unsuitable in (origin, expired, derived, grandchild):
            with pytest.raises(ValueError, match="replacement"):
                store.withdraw(origin.root, reason="corrected", superseded_by=unsuitable.root)
        assert origin in store.history()
        store.withdraw(origin.root, reason="corrected", superseded_by=successor.root)
    with Catalog(path, profile="local", clock=lambda: 5) as store:
        assert store.history() == (successor,)
        with pytest.raises(ValueError, match="replacement"):
            store.withdraw(successor.root, reason="cycle", superseded_by=origin.root)
        store.withdraw(successor.root, reason="new evidence")
        store.withdraw(origin.root, reason="corrected", superseded_by=successor.root)
        assert not store.history()
        assert set(r.root for r in store.history(historical=True)) == {
            r.root for r in (origin, expired, derived, grandchild, successor)
        }
