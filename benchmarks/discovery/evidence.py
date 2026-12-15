"""Small, replayable invoices for investigations. No service or learner is called here."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from statistics import fmean
from typing import Any

from librsi.experimental import paired_effect
from librsi.identity import canonical_json, digest

from .protocol import ALPHA, CAPS, DEVELOPMENT, FAMILY, PANELS

type Record = dict[str, Any]
type View = Mapping[str, Any]


class RestrictedInput:
    """A private host binding for one source. Only the keyed commitments travel.

    Use a separate random secret per input. The host binds both callbacks to
    that source and the current authenticated principal. No path, callback,
    credential or access decision comes from a bundle.
    """

    __slots__ = ("_secret", "_permitted", "_read")

    def __init__(
        self, secret: bytes, permitted: Callable[[], bool], read: Callable[[], bytes]
    ) -> None:
        if type(secret) is not bytes or len(secret) < 32:
            raise ValueError("supply a host-held random key of at least 32 bytes")
        if not callable(permitted) or not callable(read):
            raise TypeError("supply host permission and input callbacks")
        self._secret = secret
        self._permitted = permitted
        self._read = read

    @property
    def identifier(self) -> str:
        return hmac.digest(self._secret, b"discovery.input.id.v1", "sha256").hex()

    def _load(self) -> bytes:
        if self._permitted() is not True:
            raise PermissionError("restricted input access denied")
        data = self._read()
        if type(data) is not bytes:
            raise TypeError("the host must supply exact input bytes")
        return data

    def _commitment(self, data: bytes) -> str:
        mac = hmac.new(self._secret, b"discovery.input.contents.v1\0", "sha256")
        mac.update(data)
        return mac.hexdigest()

    def commitment(self) -> str:
        return self._commitment(self._load())

    def resolve(self, references: Mapping[str, str]) -> bytes:
        expected = references.get(self.identifier)
        if expected is None:
            raise PermissionError("unregistered restricted input")
        data = self._load()
        if not hmac.compare_digest(self._commitment(data), expected):
            raise ValueError("restricted input changed")
        return data


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path: Path, body: Any) -> None:
    with path.open("x", encoding="utf8") as stream:
        stream.write(canonical_json(body) + "\n")


def manifest(path: Path) -> dict[str, str]:
    entries = {}
    for f in sorted(path.rglob("*")):
        if f.is_symlink():
            raise ValueError("links are not evidence bundle members")
        if f.is_file() and f != path / "manifest.json":
            entries[f.relative_to(path).as_posix()] = checksum(f)
    return entries


def verify(path: Path) -> None:
    actual = manifest(path)
    expected = json.loads((path / "manifest.json").read_bytes())
    if actual != expected:
        raise ValueError("incomplete or altered evidence bundle")


def record(
    arm: str,
    phase: str,
    method: str,
    ns: int,
    *,
    entity: str = "",
    seed: int = 0,
    score: float = 0,
    status: str = "ok",
    details: View | None = None,
    origin: str = "measurement",
) -> Record:
    """One charged invocation. Seconds are measured locally, inclusive costs reconciled later."""
    if origin not in ("measurement", "demonstration"):
        raise ValueError("unknown observation origin")
    row = dict(
        origin=origin,
        arm=arm,
        phase=phase,
        method=method,
        entity=entity,
        seed=seed,
        ns=ns,
        score=score,
        status=status,
        details=dict(details or {}),
    )
    return {**row, "receipt": digest(row)}


def _check_receipt(row: View) -> None:
    if digest({k: v for k, v in row.items() if k != "receipt"}) != row["receipt"]:
        raise ValueError("altered receipt")
    if type(row["ns"]) is not int or row["ns"] <= 0:
        raise ValueError("unpriced invocation")


def check_partitions(panels: Mapping[str, Sequence[str]]) -> None:
    """Reject an overlapping registration before fitting and again on replay."""
    members = [key for panel in panels.values() for key in panel]
    if len(members) != len(set(members)):
        raise ValueError("duplicate entity across study partitions")


def exclude_demonstrations(
    rows: Sequence[View], panels: Mapping[str, Sequence[str]]
) -> list[Record]:
    """Document supplemental controls separately. Never discard a registered attempt."""
    enrolled = {key for panel in panels.values() for key in panel}
    excluded = []
    seen = set()
    for row in rows:
        _check_receipt(row)
        if (
            row.get("origin") != "demonstration"
            or row["phase"] != "demonstration"
            or not row["entity"]
            or row["entity"] in enrolled
            or row["receipt"] in seen
        ):
            raise ValueError("only distinct demonstrations outside the study can be excluded")
        seen.add(row["receipt"])
        excluded.append(dict(reason="demonstration", receipt=row["receipt"], ns=row["ns"]))
    return excluded


def audit(
    arm: View,
    panels: Mapping[str, Sequence[str]],
    seeds: Sequence[int],
    *,
    baseline: str = "base",
    require_origin: bool = False,
) -> None:
    check_partitions(panels)
    if arm["limits"] != CAPS or arm["baseline"] != baseline or arm["access"] != digest(panels):
        raise ValueError("unmatched caps, shared baseline or evaluator access")
    attempts = arm["attempts"]
    history = arm.get("preparation", {}).get("history", [])
    if len(attempts) != arm["calls"] or len(attempts) + len(history) > CAPS["calls"]:
        raise ValueError("missing or excess invocation")
    if sum(r["ns"] for r in attempts) != arm["ns"] or arm["ns"] > CAPS["seconds"] * 10**9:
        raise ValueError("cost reconciliation failed")
    required = Counter(
        (stage, k, seed) for stage in PANELS for k in panels[stage] for seed in seeds
    )
    if not attempts or attempts[0]["phase"] != "setup":
        raise ValueError("missing setup invoice")
    locked = False
    for row in attempts:
        _check_receipt(row)
        if row.get("origin", None if require_origin else "measurement") != "measurement":
            raise ValueError("demonstration or missing measurement origin in a comparison")
        if row["arm"] != arm["name"]:
            raise ValueError("unmatched comparison arm")
        phase = row["phase"]
        if locked and phase not in (*PANELS, "teardown"):
            raise ValueError("attempted tuning after accessing final answers")
        if phase == "teardown" and (not locked or row is not attempts[-1]):
            raise ValueError("premature cleanup")
        if phase in ("setup", "selection", "teardown"):
            if row["entity"]:
                raise ValueError("setup cannot read evaluator answers")
        elif phase not in (*DEVELOPMENT, *PANELS) or row["entity"] not in panels.get(phase, ()):
            raise ValueError("unauthorized evaluator access")
        if phase in PANELS:
            locked = True
            required[(phase, row["entity"], row["seed"])] -= 1
            if row["method"] != arm["selected"]:
                raise ValueError("candidate changed after selection")
        if row["status"] not in ("ok", "timeout", "failed", "invalid") or (
            row["status"] != "ok" and row["score"] != 0
        ):
            raise ValueError("invalid failures must stay in the denominator")
        if not 0 <= row["score"] <= 1:
            raise ValueError("invalid quality observation")
    if any(required.values()) or not any(row["phase"] == "setup" for row in attempts):
        raise ValueError("unmatched panel, free setup or missing failure")


def paired(
    left: Sequence[View],
    right: Sequence[View],
    *,
    margin: float,
    comparisons: int = FAMILY,
) -> Record:
    """Difference of equal-weight cluster means. Repeated seeds never increase n."""

    def keyed(rows: Sequence[View]) -> dict[tuple[str, int], float]:
        out = {(r["entity"], r["seed"]): r["score"] for r in rows}
        if len(out) != len(rows):
            raise ValueError("duplicate measurement")
        return out

    treatment, control = keyed(left), keyed(right)
    if treatment.keys() != control.keys():
        raise ValueError("unmatched workload identity or seed")
    groups: dict[str, list[float]] = {}
    for key, value in treatment.items():
        groups.setdefault(key[0], []).append(value - control[key])
    effect = paired_effect(
        [fmean(x) for x in groups.values()], alpha=ALPHA, comparisons=comparisons
    )
    # With no empirical variance the t approximation has no support for
    # a population claim. Exact equality of artifacts is a different fact.
    if effect.upper == effect.lower:
        outcome = "insufficient evidence"
    elif effect.lower > margin:
        outcome = "benefit"
    elif effect.upper < -margin:
        outcome = "harm"
    elif -margin < effect.lower and effect.upper < margin:
        outcome = "practical equivalence"
    else:
        outcome = "insufficient evidence"
    return {**effect.to_dict(), "margin": margin, "outcome": outcome}


def quality(
    rows: Sequence[View], *, target: float, verified: bool, setup: float, horizon: int
) -> Record:
    if not rows or not math.isfinite(setup) or setup < 0 or horizon < 1:
        raise ValueError("need observations and a finite workload horizon")
    seconds = sum(r["ns"] for r in rows) * 1e-9
    score = fmean(r["score"] for r in rows)
    hits = sum(r["status"] == "ok" and r["score"] >= target and verified for r in rows)
    return dict(
        n=len(rows),
        quality=score,
        failed=sum(r["status"] != "ok" for r in rows),
        target_success=hits / len(rows),
        censored=len(rows) - hits,
        serving_seconds=seconds,
        setup_seconds=setup,
        net=score - 0.01 * (setup / horizon + seconds / len(rows)),
    )
