"""Incremental catalog decoding without caching eligibility or skipping integrity checks."""

import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pytest

from librsi.discovery import _journal, knowledge
from librsi.discovery.knowledge import Catalog, Finding
from librsi.identity import digest


def capture(
    catalog: Catalog,
    run: str,
    *,
    gain: float = 1,
    parent: str | None = None,
    share: tuple[str, ...] = (),
    expires: float | None = None,
) -> Finding:
    return catalog.capture(
        kind="optimization",
        family="curve",
        run_id=run,
        method="fit",
        operations=("measure",),
        gain=gain,
        cost=1,
        features={},
        lineage=() if parent is None else (parent,),
        share_with=share,
        expires_at=expires,
    )


def screen(catalog: Catalog) -> tuple[tuple[str, ...], frozenset[str]]:
    return catalog.screen(family="curve", features={}, dependencies={}, alternatives=("fit",))


def test_screen_rechecks_every_event_but_decodes_only_new_findings(tmp_path: Path) -> None:
    path = tmp_path / "profile.sqlite"
    with Catalog(path, profile="owner") as writer, Catalog(path, profile="owner") as reader:
        saved = [capture(writer, str(i)) for i in range(8)]
        with (
            patch.object(Finding, "from_dict", wraps=Finding.from_dict) as decode,
            patch.object(_journal, "_root", wraps=_journal._root) as verify,
        ):
            assert screen(reader) == (("fit",), frozenset())
            assert decode.call_count == verify.call_count == 8
            decode.reset_mock()
            verify.reset_mock()
            assert writer.retain(saved[0]) == saved[0].root
            assert screen(reader)[0] == ("fit",)
            assert decode.call_count == 0 and verify.call_count == 8
            adverse = capture(writer, "contrary", gain=-1)
            verify.reset_mock()
            assert screen(reader) == ((), frozenset({"fit"}))
            assert decode.call_count == 1 and verify.call_count == 9
            writer.withdraw(adverse.root, reason="invalidated")
            verify.reset_mock()
            assert screen(reader) == (("fit",), frozenset())
            assert decode.call_count == 1 and verify.call_count == 10
        assert reader.history() == tuple(saved)


def test_screen_rechecks_expiry_and_detaches_public_reads(tmp_path: Path) -> None:
    now = [1]
    with Catalog(tmp_path / "profile.sqlite", profile="owner", clock=lambda: now[0]) as catalog:
        parent = capture(catalog, "original", expires=3)
        capture(catalog, "derived", parent=parent.root)
        assert screen(catalog)[0] == ("fit",)
        exposed = catalog.history()
        object.__setattr__(exposed[0].discovery, "gain", -1)
        object.__setattr__(exposed[1], "status", "failed")
        assert screen(catalog) == (("fit",), frozenset())
        assert catalog.history()[0] == parent
        now[0] = 3
        assert screen(catalog) == ((), frozenset())
        assert len(catalog.history(historical=True)) == 2


def test_shared_screen_rechecks_issuer_and_descendants(tmp_path: Path) -> None:
    path = tmp_path / "shared.sqlite"
    with (
        Catalog(path, profile="owner", clock=lambda: 1) as issuer,
        Catalog(path, profile="owner", clock=lambda: 2) as writer,
        Catalog(path, profile="reader", clock=lambda: 3) as reader,
    ):
        parent = capture(issuer, "original", share=("reader",), expires=4)
        grant = issuer.export((parent.root,), destination="reader")
        reader.import_bundle(grant, owner=issuer, expected_digest=digest(grant))
        capture(reader, "local", parent=parent.root)
        assert screen(reader)[0] == ("fit",)
        writer.revoke(parent.root, destination="reader")
        assert screen(reader) == ((), frozenset())


def test_screen_checks_replaced_file_and_interior_corruption(tmp_path: Path) -> None:
    path = tmp_path / "profile.sqlite"
    replacement = tmp_path / "replacement.sqlite"
    with Catalog(path, profile="owner") as reader:
        capture(reader, "old")
        assert screen(reader)[0] == ("fit",)
        with Catalog(replacement, profile="owner") as writer:
            capture(writer, "new", gain=-1)
            capture(writer, "last")
        replacement.replace(path)
        assert screen(reader) == ((), frozenset({"fit"}))
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE discovery_events SET body='{}' WHERE seq=1")
        with pytest.raises(ValueError, match="integrity"):
            screen(reader)


def test_screen_bound_and_incomplete_chain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "profile.sqlite"
    monkeypatch.setattr(knowledge, "_SCREEN_ROWS", 2)
    with Catalog(path, profile="owner") as reader:
        for i in range(5):
            capture(reader, str(i))
        with patch.object(Finding, "from_dict", wraps=Finding.from_dict) as decode:
            assert screen(reader) == screen(reader)
            assert decode.call_count == 5 + 3
            reader.close()
            assert screen(reader)[0] == ("fit",)
            assert decode.call_count == 5 + 3 + 5
            monkeypatch.setattr(knowledge, "_SCREEN_BYTES", 1)
            assert screen(reader)[0] == ("fit",)
            assert not reader._screen_cache
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DELETE FROM discovery_events WHERE seq=5")
        with pytest.raises(ValueError, match="head mismatch"):
            screen(reader)


@pytest.mark.parametrize("change", ["profile", "identity"])
def test_mismatched_catalog_entry_cannot_be_memoized(change: str) -> None:
    with Catalog(profile="other" if change == "profile" else "owner") as source:
        item = capture(source, "record")
    with Catalog(profile="owner") as reader:
        with reader._db(write=True) as db:
            reader._append(
                db, "catalog", "wrong" if change == "identity" else item.root, item.to_dict()
            )
        with pytest.raises(ValueError, match="identity or profile"):
            screen(reader)
        assert not reader._screen_cache
