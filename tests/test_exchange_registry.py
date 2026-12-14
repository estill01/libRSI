from __future__ import annotations

import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from librsi.exchange.registry import ExchangeError, Identity, Page, Registry

from .exchange_fixtures import NOW, Network, evidence, workload


def test_private_membership_rechecked_on_rotation_expiry_backup_and_restart(tmp_path: Path) -> None:
    net = Network(tmp_path)
    db = net.db
    if os.name == "posix":
        assert db.path.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):
        Registry.create(db.path, name="overwrite")
    for token in (None, "not a key", "lx1_" + "x" * 43):
        with pytest.raises(ExchangeError) as refusal:
            db.connect(token).identity()
        assert refusal.value.status == 401
    with pytest.raises(ValueError):
        db.grant("north", organization="other", role="reader")
    with pytest.raises(ValueError):
        db.grant("operator", organization="one", role="reader")
    assert net.author.identity() == Identity.from_dict(net.author.identity().to_dict())
    assert db.info.destination.startswith("exchange.private.")
    for key in (net.curator, net.reader):
        with pytest.raises(ExchangeError) as denial:
            db.connect(key).submit(net.item, disclose=True)
        assert denial.value.status == 403
    assert db.revoke("reviewer", key_id="wrong") == 0
    observer = db.connect(net.reader)
    observer.browse()
    assert db.revoke("reviewer") == 1 and db.revoke("reviewer") == 0
    with pytest.raises(ExchangeError):
        observer.browse()
    assert net.reader not in db.path.read_bytes().decode(errors="ignore")
    rows = db.grants()
    assert len(rows) == 4 and len([r for r in rows if r["revoked"]]) == 1
    root = net.publish()
    head = db.verify_log()
    backup = tmp_path / "snapshot.db"
    db.backup(backup)
    restored = Registry(backup, clock=lambda: net.now)
    assert restored.info == db.info
    assert restored.verify_log(expected=head) == head and restored.events() == db.events()
    assert restored.connect(net.peer).get(root) == net.other.get(root)
    assert restored.events(after=1, limit=1) == restored.events()[1:2]
    with pytest.raises(ValueError):
        db.verify_log(expected="x" * 64)
    with sqlite3.connect(backup) as direct:
        direct.execute("UPDATE events SET actor='different' WHERE seq=2")
    with pytest.raises(ValueError):
        restored.verify_log()
    net.now += 30 * 86400
    with pytest.raises(ExchangeError):
        net.author.browse()


def test_public_catalog_prevents_unreviewed_read_and_self_approval(tmp_path: Path) -> None:
    net = Network(tmp_path, public=True)
    guest = net.db.connect()
    assert guest.identity().member is None and guest.browse().total == 0
    with pytest.raises(ValueError):
        net.author.submit(net.item, disclose=False)
    with pytest.raises(ValueError):
        net.author.submit(
            replace(net.item, destination="exchange.private." + "1" * 64), disclose=True
        )
    first = net.author.submit(net.item, disclose=True)
    assert first == net.author.submit(net.item, disclose=True)
    assert first.state == "pending"
    with pytest.raises(ExchangeError):
        net.author.submit(replace(net.item, version=2), disclose=True)
    for principal in (guest, net.other):
        with pytest.raises(ExchangeError) as hidden:
            principal.get(first.root)
        assert hidden.value.status == 404
        with pytest.raises(ExchangeError):
            principal.browse(view="pending")
        assert principal.browse().total == 0 and principal.versions("north", "shortlist") == []
        with pytest.raises(ExchangeError):
            principal.withdraw(first.root, reason="invalid")
    with pytest.raises(ExchangeError):
        guest.browse(view="mine")
    for actor in ("north", "same-team"):
        key = net.db.grant(actor, organization="upland", role="curator")
        with pytest.raises(ExchangeError):
            net.db.connect(key).review(first.root, approve=True, reason="self review")
    assert net.editor.browse(view="pending").items[0].root == first.root
    assert net.author.browse(view="mine").total == 1
    rejected = net.editor.review(first.root, approve=False, reason="weak documentation")
    assert rejected.state == "rejected"
    with pytest.raises(ExchangeError):
        net.editor.review(first.root, approve=True, reason="late")
    with pytest.raises(ExchangeError):
        net.author.withdraw(first.root, reason="late")
    with pytest.raises(ExchangeError):
        net.author.submit(replace(net.item, title="changed"), disclose=True)
    second = net.publish(replace(net.item, version=2))
    assert guest.get(second).state == "published"
    assert net.editor.review(second, approve=True, reason="retry").state == "published"
    assert [r["version"] for r in net.author.versions("north", "shortlist")] == [2, 1]
    assert [r["version"] for r in guest.versions("north", "shortlist")] == [2]


def test_publication_replacement_seek_filters_and_expiry(tmp_path: Path) -> None:
    net = Network(tmp_path)
    root = net.publish()
    new = replace(net.item, version=2, expires_at=NOW + 90)
    net.author.submit(new, disclose=True)
    assert net.other.get(root).state == "published"
    current = net.publish(new)
    assert net.other.get(root).state == "superseded" and net.other.browse().total == 1
    assert [v["version"] for v in net.other.versions("north", "shortlist", before=2)] == [1]
    with pytest.raises(ExchangeError):
        net.other.replicate(root, evidence("new"), disclose=True)
    for i in range(5):
        net.publish(replace(net.item, name=f"alt-{i}", workload=workload(family="second")))
    page = net.author.browse(limit=3)
    assert page == Page.from_dict(page.to_dict())
    assert page.total == 6 and page.families == ("routing", "second") and page.publishers == 1
    net.publish(replace(net.item, name="later"))
    tail = net.author.browse(limit=3, before=page.before)
    assert len(set(i.root for i in (*page.items, *tail.items))) == 6 and tail.before is None
    assert net.other.browse(q="SHORTList", family="second", publisher="north").total == 5
    assert net.other.browse(q="%").total == 0
    assert net.other.browse(q="alt-3").total == 1
    with pytest.raises(ValueError):
        net.other.browse(limit=0)
    net.now += 90
    with pytest.raises(ExchangeError) as ended:
        net.other.get(current)
    assert ended.value.status == 410
    assert all(row.root != root for row in net.other.browse().items)
    next_item = replace(net.item, version=3, expires_at=net.now + 30)
    net.author.submit(next_item, disclose=True)
    net.now += 30
    assert net.editor.browse(view="pending").total == 0
    new_root = net.publish(replace(net.item, version=4))
    assert net.author.withdraw(new_root, reason="no longer supported").state == "withdrawn"
    assert net.editor.withdraw(new_root, reason="retry").state == "withdrawn"
    with pytest.raises(ExchangeError):
        net.other.get(new_root)


def test_report_origin_disagreement_withdrawal_and_duplicate_controls(tmp_path: Path) -> None:
    net = Network(tmp_path)
    root = net.publish()
    negative = evidence("other", gain=-0.1)
    with pytest.raises(ExchangeError):
        net.author.replicate(root, negative, disclose=True)
    with pytest.raises(ExchangeError):
        net.other.replicate(root, net.item.evidence, disclose=True)
    with pytest.raises(ValueError):
        net.other.replicate(root, replace(negative, measured_at=NOW - 5), disclose=True)
    receipt = net.other.replicate(root, negative, disclose=True)
    assert receipt.state == "replicated" and receipt == net.other.replicate(
        root, negative, disclose=True
    )
    assert net.editor.get(root).replications[0].evidence.gain == -0.1
    assert net.author.browse().items[0].adverse == 1
    for org, trial in (("valley", evidence("different")), ("hills", negative)):
        key = net.db.grant(f"{org}-lab", organization=org, role="contributor")
        with pytest.raises(ExchangeError):
            net.db.connect(key).replicate(root, trial, disclose=True)
    with pytest.raises(ExchangeError):
        net.author.retract(root, actor="south", reason="suppressed")
    with pytest.raises(ExchangeError):
        net.editor.retract(root, actor="north", reason="unknown report")
    assert net.other.retract(root, actor="south", reason="invalid study").state == "retracted"
    assert net.author.browse().replications == 0
    assert net.author.get(root).retracted == 1 and not net.author.get(root).replications
    assert net.other.replicate(root, negative, disclose=True).state == "retracted"
    assert len([row for row in net.db.events() if row["action"] == "replicate"]) == 1


def test_concurrent_publishers_and_reviewers_preserve_one_head(tmp_path: Path) -> None:
    net = Network(tmp_path)

    def submit(value: int) -> str:
        try:
            return net.author.submit(
                replace(net.item, title=f"Selection {value}"), disclose=True
            ).root
        except ExchangeError as exc:
            assert exc.status == 409
            return ""

    with ThreadPoolExecutor(max_workers=5) as pool:
        roots = list(filter(bool, pool.map(submit, range(10))))
        assert len(roots) == 1
        assert all(
            pool.map(
                lambda num: net.editor.review(roots[0], approve=True, reason=f"check {num}"),
                range(6),
            )
        )
    assert net.author.browse().total == 1
    assert len([event for event in net.db.events() if event["action"] == "published"]) == 1
    assert net.db.verify_log() == net.db.events()[-1]["root"]


def test_unchanged_comparison_cannot_erase_unfavorable_reports(tmp_path: Path) -> None:
    from librsi.exchange.scoring import assess

    from .exchange_fixtures import profile

    net = Network(tmp_path)
    root = net.publish(replace(net.item, expires_at=NOW + 30))
    study = evidence("unfavorable", gain=-0.02)
    net.other.replicate(root, study, disclose=True)
    net.now += 5
    revised = net.publish(replace(net.item, title="Renamed only", version=2))
    item = net.author.get(revised)
    assert item.replications[0].origin == root
    assert item.replications[0].expires_at == NOW + 30
    assert assess(item, profile(), now=net.now).decision == "hold"
    page = net.other.browse()
    assert page.replications == 1 and page.items[0].adverse == 1
    alias = net.publish(replace(net.item, name="alias"))
    assert net.author.get(alias).replications == item.replications
    assert net.author.browse().replications == 1
    with pytest.raises(ExchangeError):
        net.other.replicate(alias, evidence("again", measured_at=net.now), disclose=True)
    with pytest.raises(ExchangeError, match="cannot reuse"):
        net.publish(replace(net.item, name="another", evidence=study))
    net.now += 25
    for current in (alias, revised):
        result = net.author.get(current)
        assert not result.replications and result.retracted == 1
        assert "retracted_report" in assess(result, profile(), now=net.now).reasons
    changed = net.publish(
        replace(net.item, version=3, workload=workload(dependencies={"ranker": "v2"}))
    )
    corrected = net.author.get(changed)
    assert not corrected.replications and corrected.retracted == 0
    assert assess(corrected, profile(), now=net.now).decision == "incompatible"


def test_expired_pending_history_and_backup_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    net = Network(tmp_path)
    row = net.author.submit(replace(net.item, expires_at=NOW + 1), disclose=True)
    net.now += 1
    net.publish(replace(net.item, version=2))
    assert net.author.versions("north", net.item.name)[-1]["state"] == "expired"
    assert any(e["action"] == "expired" and e["subject"] == row.root for e in net.db.events())
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError):
        net.db.backup(":memory:")
    assert not (tmp_path / ":memory:").exists()


def test_private_siblings_share_results_without_claiming_independent_replication(
    tmp_path: Path,
) -> None:
    from librsi.exchange import assess

    from .exchange_fixtures import profile

    net = Network(tmp_path)
    root = net.publish()
    north_a, north_b = (
        net.db.connect(net.db.grant(name, organization="upland", role="contributor"))
        for name in ("north-a", "north-b")
    )
    positive = evidence("local-a")
    receipt = north_a.replicate(root, positive, disclose=True)
    assert receipt == north_a.replicate(root, positive, disclose=True)
    for sibling, trial in ((north_a, evidence("again")), (north_b, positive)):
        with pytest.raises(ExchangeError):
            sibling.replicate(root, trial, disclose=True)
    assert net.other.get(root).external_reports == 0
    support = profile(min_replications=1)
    partial = assess(net.author.get(root), support, now=NOW)
    assert (partial.external_reports, partial.internal_reports, partial.reasons) == (
        0,
        1,
        ("replications",),
    )
    net.other.replicate(root, evidence("independent"), disclose=True)
    assert assess(net.author.get(root), support, now=NOW).decision == "trial"
    north_b.replicate(root, evidence("local-b", gain=-0.01), disclose=True)
    blocked = assess(net.author.get(root), support, now=NOW)
    assert (blocked.external_reports, blocked.internal_reports, blocked.decision) == (1, 2, "hold")
    assert net.author.browse().items[0].adverse == 1
    # A related publisher should see its team's observations even if it
    # also reported on a previous package for this exact comparison.
    alias = north_a.submit(replace(net.item, name="another"), disclose=True)
    net.editor.review(alias.root, approve=True, reason="cross reference")
    assert net.author.get(alias.root).replications == net.author.get(root).replications
    assert net.author.browse().replications == 3
    north_b.retract(alias.root, actor="north-b", reason="inputs changed")
    assert assess(net.author.get(root), support, now=NOW).reasons == ("retracted_report",)
    public = Network(tmp_path / "open", public=True)
    sibling = public.db.connect(
        public.db.grant("north-a", organization="upland", role="contributor")
    )
    with pytest.raises(ExchangeError) as refusal:
        sibling.replicate(public.publish(), positive, disclose=True)
    assert refusal.value.status == 403
