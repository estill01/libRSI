"""Cross-check a local demo recording against its exports, without running libRSI."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

KEYS = {
    "archive",
    "discovery",
    "context",
    "economics",
    "network",
    "recursion",
    "recovery",
    "routing",
}


def require(valid: bool, where: str) -> None:
    if not valid:
        raise ValueError(f"Recording mismatch at {where}")


def digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def check_events(row: dict[str, Any], capture: dict[str, Any], key: str) -> None:
    events = row["events"]
    require(row["mode"] == "demo" and row["state"] == "completed", key)
    require(0 < row["seq"] == len(events) == len(capture["frames"]), key)
    require([json.loads(e) for e in capture["events"]] == events, key)
    require(capture["id"] == row["id"] and row["plan"]["key"] == key, key)
    previous = events[0]["previous"]
    for i, (event, header) in enumerate(zip(events, capture["frames"], strict=True), 1):
        where = f"{key} event {i}"
        require(event["seq"] == i and event["previous"] == previous, where)
        body = {k: v for k, v in event.items() if k != "revision"}
        previous = digest(
            json.dumps(
                body, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode()
        )
        require(previous == event["revision"], where)
        frame = json.loads(header)
        require(frame["seq"] == i and frame["revision"] == previous, where)
        require("events" not in frame and frame["id"] == row["id"], where)
        require(frame["state"] == event["state"] and frame["plan"] == row["plan"], where)
        if i < len(events):
            require(frame["outcome"] is None and "outcome" not in event, where)
        else:
            require(dict(frame, events=events) == row, where)
            require(event["outcome"] == row["outcome"] and event["usage"] == row["usage"], where)
    usage = row["usage"]
    require(usage["cost_usd"] == usage["model_calls"] == 0, key)
    for meter, ceiling in row["plan"]["limits"].items():
        require(0 <= usage[meter] <= ceiling, f"{key} {meter}")


def verify(directory: Path, receipt: Path | None) -> None:
    """Read local data only. Supplying a receipt pins the original run bytes."""
    html = (directory / "observatory.html").read_bytes()
    expected = json.loads(receipt.read_bytes()) if receipt else None
    if expected is not None:
        require(digest(html) == expected["offline_replay_sha256"], "HTML digest")
    marker = b'<script id="recordings" type="application/json">'
    require(html.count(marker) == 1, "embedded data")
    recordings = json.loads(html.split(marker)[1].split(b"</script>")[0])
    runs = {entry["id"]: entry for entry in recordings["runs"]}
    require(len(runs) == len(recordings["runs"]) == len(KEYS), "catalog")
    for key in sorted(KEYS):
        raw = (directory / f"{key}.json").read_bytes()
        text = (directory / f"{key}.txt").read_bytes()
        row = json.loads(raw)
        check_events(row, runs.pop(row["id"]), key)
        require(row["revision"] in text.decode() and row["outcome"]["title"] in text.decode(), key)
        if expected is not None:
            pin = expected["demos"][key]
            require(pin["json_sha256"] == digest(raw) and pin["text_sha256"] == digest(text), key)
            require(pin["revisions"]["wheel"] == row["revision"], key)
            require(pin["events"] == row["seq"] and pin["usage"] == row["usage"], key)
            require(pin["decision"] == row["outcome"]["decision"], key)
            require(pin["limits"] == row["plan"]["limits"], key)
        print(key, row["seq"], row["usage"]["evaluations"], row["outcome"]["decision"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--receipt", type=Path)
    args = cli.parse_args()
    verify(args.directory, args.receipt)
