"""Exercise lossless checks and interruption with small, deterministic log files."""

import random
import zlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from librsi.observatory import _archive_demo as archive
from librsi.observatory.contracts import Context


def _log(day: int) -> bytes:
    rng = random.Random(day)
    return f"{day:04} ".encode() + b"".join(
        rng.choice((b"apple", b"banana", b"coconut")) for _ in range(1000)
    )


@pytest.mark.parametrize("fault", ["one_alternative", "every_alternative", "fresh", "baseline"])
def test_archive_decode_failures_remain_bound_to_the_measured_arm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    attempts: list[tuple[int, int]] = []

    def compress(data: bytes, level: int) -> bytes:
        day = int(data[:4])
        attempts.append((level, day))
        if fault == "one_alternative" and day == 0 and level == 2:
            return zlib.compress(b"wrong bytes", level)
        if fault == "every_alternative" and day == 0 and level != 1:
            return b"invalid stream"
        if fault == "fresh" and day == 20 and level != 1:
            return b"invalid stream"
        if fault == "baseline" and day >= 20 and level == 1:
            return b""  # No valid denominator for a percentage.
        return zlib.compress(data, level)

    monkeypatch.setattr(archive, "_log", _log)
    monkeypatch.setattr(
        archive,
        "zlib",
        SimpleNamespace(
            compress=compress,
            decompress=zlib.decompress,
            error=zlib.error,
            ZLIB_RUNTIME_VERSION=zlib.ZLIB_RUNTIME_VERSION,
        ),
    )
    events: list[dict[str, Any]] = []
    result = archive.DEMO.run(Context("archive", tmp_path, events.append, lambda: None))
    arms = [event for event in events if event["kind"] == "experiment"]
    failed = [e["evidence"] for e in arms if e["disposition"] == "failed"]
    assert result.active == "Level 1"
    assert "memory_mb" not in result.usage
    assert result.usage["compute_units"] == len(attempts)
    assert result.usage["evaluations"] == len(arms)
    assert sum(e["evidence"]["decoded"] for e in arms) == result.evidence["decoded"]
    assert arms[-1]["evidence"]["lossless_so_far"] == result.evidence["decoded"]
    assert (
        f"{result.evidence['decoded']} of {len(attempts)} files decoded exactly" in result.summary
    )
    assert f"All {result.evidence['decoded']} of" not in result.summary
    if fault == "every_alternative":
        assert len(failed) == 8 and len(attempts) == 90
        assert all(day < 10 for _, day in attempts)
        assert result.decision == "no-eligible-proposal" and "qualification" not in result.evidence
    elif fault == "one_alternative":
        assert result.decision == "qualified" and len(attempts) == 106
        assert len(failed) == 1 and failed[0]["level"] == 2 and failed[0]["decoded"] == 9
        assert all(e["disposition"] == "observed" for e in arms[2:])
        assert result.evidence["decoded"] == 105
    else:
        assert result.decision == "rejected" and len(attempts) == 106
        assert len(failed) == 1 and failed[0]["panel"] == "qualification"
        assert failed[0]["decoded"] == (7 if fault == "fresh" else 0)
        assert not result.evidence["qualification"]["accepted"] and "%" not in result.title
        assert "failed to decode" in result.next_step


def test_archive_records_partial_measurements_on_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Stop(BaseException):
        pass

    days: list[int] = []
    events: list[dict[str, Any]] = []

    def log(day: int) -> bytes:
        days.append(day)
        return _log(day)

    def checkpoint() -> None:
        if len(days) == 3:
            raise Stop

    monkeypatch.setattr(archive, "_log", log)
    with pytest.raises(Stop):
        archive.DEMO.run(Context("stop", tmp_path, events.append, checkpoint))
    partial = events[-1]
    assert partial["kind"] == "checkpoint" and partial["evidence"]["decoded"] == 3
    assert partial["usage"] == {"evaluations": 1, "compute_units": 3}
    assert "lower bound" in partial["limitation"]
    assert not any(e["kind"] == "finding" for e in events)
