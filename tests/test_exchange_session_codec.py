"""Check keyed session persistence against the original canonical digest."""

import hashlib
import json
import math
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from librsi.identity import FrozenMap, canonical_json, digest
from librsi.sessions import _session_db
from librsi.sessions.store import SessionStore

SID = 'run,"[S]λ'
ACTION = 'a],\\b"☃'


def test_session_envelope_is_byte_compatible() -> None:
    body: dict[str, Any] = {
        "z": (True, False, None, 1, 1.0, -0.0, 1e-200, -1e210, 2**103),
        "a": FrozenMap({"quoted": 'é] ],[\\ " \n Ω', "null": "\0"}),
        "nested": [{}, [1, 2], {"b": 2, "a": 1}],
    }
    for keys in [(SID,), (SID, ACTION)]:
        expected = (canonical_json(body), digest([*keys, body]))
        assert _session_db._encoded(body, *keys) == expected
        decoded = json.loads(expected[0])
        assert _session_db.checked(expected, *keys) == decoded
        assert _session_db.checked((json.dumps(decoded, indent=4), expected[1]), *keys) == decoded
        with pytest.raises(ValueError, match="integrity"):
            _session_db.checked(expected, *keys, "wrong")
        with pytest.raises(ValueError, match="integrity"):
            _session_db.checked((expected[0].replace("-0.0", "0.0"), expected[1]), *keys)
    with pytest.raises(TypeError, match="string keys"):
        _session_db._encoded({"bad": {1: 1}}, SID)


def test_session_envelope_checks_the_decoded_commitment() -> None:
    # A hash of raw, noncanonical JSON must not pass a canonical value check.
    for raw in ['{"x":0,"x":1}', '{ "x":1 }', '{"x":1e0}']:
        raw_hash = hashlib.sha256(f'["s",{raw}]'.encode()).hexdigest()
        with pytest.raises(ValueError, match="integrity"):
            _session_db.checked((raw, raw_hash), "s")
        decoded = json.loads(raw)
        assert _session_db.checked((raw, digest(["s", decoded])), "s") == decoded


def test_session_envelope_rejects_nonfinite_inputs() -> None:
    for value in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError, match="finite"):
            _session_db._encoded({"n": value}, SID)
    for bad in ("Infinity", "-Infinity", "NaN", "-1e9999", "1E9999"):
        raw = '{"n":' + bad + "}"
        with pytest.raises(ValueError, match="finite"):
            _session_db.checked((raw, digest([SID, {"n": 1}])), SID)


def test_session_envelope_uses_deep_encoding_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    body: dict[str, Any] = {"leaf": "☃"}
    for _ in range(sys.getrecursionlimit() + 20):
        body = {"deep": body}
    assert _session_db._encoded(body, SID) == (canonical_json(body), digest([SID, body]))

    # The native encoder and decoder may have different recursion thresholds.
    # Simulate an encoder limit after the parser has already succeeded.
    def limited(*args: Any, **kwargs: Any) -> str:
        raise RecursionError

    monkeypatch.setattr(_session_db, "json", SimpleNamespace(loads=json.loads, dumps=limited))
    value = {"state": [{"round": 2, "paid": True}]}
    assert _session_db.checked((canonical_json(value), digest([SID, value])), SID) == value


def test_session_envelope_previous_account_and_receipt_resume(tmp_path: Path) -> None:
    path = tmp_path / "sessions.sqlite"
    invoice = {"dollars": 0.1}
    result = {"score": 1e-10, "marker": "✔"}
    with SessionStore(path, clock=lambda: 1) as store:
        store.create(
            SID, target="rank", binding="v1", state={"stage": "trial"}, caps={"dollars": 0.3}
        )
        store.reserve(SID, ACTION, invoice, stage="trial")
        assert store.dispatch(SID, ACTION)
        store.settle(SID, ACTION, invoice, result=result)
        expected = store.snapshot(SID)
    # Rebuild the previous writer's keyed roots independently. Read legacy
    # whitespace and escapes using those roots, then retry the exact invoice.
    with closing(sqlite3.connect(path)) as db, db:
        for table, keys in (("session_accounts", (SID,)), ("session_receipts", (SID, ACTION))):
            text, root = db.execute(f"SELECT body,root FROM {table}").fetchone()
            decoded = json.loads(text)
            legacy = digest([*keys, decoded])
            assert text == canonical_json(decoded) and root == legacy
            db.execute(
                f"UPDATE {table} SET body=?, root=?", (json.dumps(decoded, indent=2), legacy)
            )
    with SessionStore(path, clock=lambda: 1) as reopened:
        assert reopened.snapshot(SID) == expected
        assert reopened.settle(SID, ACTION, invoice, result=result) == expected[1][0]
        assert reopened.snapshot(SID) == expected
        assert reopened.load(SID)["remaining"] == {"dollars": 0.2}
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE session_receipts SET action='moved'")
    with SessionStore(path) as altered, pytest.raises(ValueError, match="integrity"):
        altered.snapshot(SID)
