"""Cross-check a local demo recording against its exports, without running libRSI."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ORIGINAL = {
    "archive",
    "discovery",
    "context",
    "economics",
    "network",
    "recursion",
    "recovery",
    "routing",
}

KEYS = ORIGINAL | {"adaptive", "matching", "cartons", "reuse"}
STUDIES = {
    "workers": "d1b2f8ff1a502e693a96acd78577ab3e74bd592bb80a760938c9f030e7d3f832",
    "retrieval": "813e77b95731e8b80a8f1d1959cf7f96811d04705b94bdeb3633cdc783acdd05",
}


def unique(pairs):
    row = dict(pairs)
    require(len(row) == len(pairs), "duplicate key")
    return row


def read(raw):
    return json.loads(raw, object_pairs_hook=unique)


def canonical(data):
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def require(valid: bool, where: str) -> None:
    if not valid:
        raise ValueError(f"Recording mismatch at {where}")


def digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def check_events(row: dict[str, Any], capture: dict[str, Any], key: str) -> None:
    events = row["events"]
    require(row["mode"] == "demo" and row["state"] == "completed", key)
    require(0 < row["seq"] == len(events) == len(capture["frames"]), key)
    require([canonical(e).decode() for e in events] == capture["events"], key)
    require(capture["id"] == row["id"] and row["plan"]["key"] == key, key)
    # The builder always submits once with the catalog key and no private
    # binding. This first digest is reconstructible for these recordings.
    head = {k: row[k] for k in ("id", "schema", "mode", "started", "plan")}
    require(head["schema"] == "librsi.observatory/v1", key)
    binding = digest(canonical([head["plan"], None]))
    previous = digest(canonical([head, digest(canonical(key)), binding]))
    usage = {}
    for i, (event, header) in enumerate(zip(events, capture["frames"], strict=True), 1):
        where = f"{key} event {i}"
        require(
            type(event["seq"]) is int and event["seq"] == i and event["previous"] == previous, where
        )
        body = {k: v for k, v in event.items() if k != "revision"}
        previous = digest(canonical(body))
        require(previous == event["revision"], where)
        usage.update(event.get("usage", {}))
        expected_frame = dict(
            **head,
            seq=i,
            outcome=event.get("outcome"),
            revision=previous,
            state=event["state"],
            updated=event["at"],
            usage=usage,
        )
        require(canonical(expected_frame).decode() == header, where)
        require(
            event["state"]
            == ("queued" if i == 1 else "completed" if i == len(events) else "running"),
            where,
        )
        if i < len(events):
            require("outcome" not in event, where)
        else:
            require(canonical(dict(expected_frame, events=events)) == canonical(row), where)
            require(event["outcome"] == row["outcome"] and event["usage"] == row["usage"], where)
    usage = row["usage"]
    require(usage["cost_usd"] == usage["model_calls"] == 0, key)
    for meter, ceiling in row["plan"]["limits"].items():
        require(0 <= usage[meter] <= ceiling, f"{key} {meter}")


def verify(directory: Path, receipt: Path | None) -> dict[str, Any]:
    """Check today's catalog by default. Require a pinned receipt for an older set."""
    html = (directory / "observatory.html").read_bytes()
    expected = read(receipt.read_bytes()) if receipt else None
    summary: dict[str, Any] = dict(offline_replay_sha256=digest(html), demos={})
    keys = KEYS
    if expected is not None:
        require(
            summary["offline_replay_sha256"] == expected["offline_replay_sha256"], "HTML digest"
        )
        if set(expected["demos"]) == ORIGINAL:
            keys = ORIGINAL
        require(set(expected["demos"]) == keys, "receipt inventory")
    marker = b'<script id="recordings" type="application/json">'
    require(html.count(marker) == 1, "embedded data")
    recordings = read(html.split(marker)[1].split(b"</script>")[0])
    info = recordings["info"]
    require(info["readonly"] is True and not any(info["features"].values()), "read-only")
    inventory = {item["key"]: item for item in info["demos"]}
    require(len(inventory) == len(info["demos"]) and set(inventory) == keys, "visible catalog")
    if keys == KEYS:
        require(set(info["guidance"]) == keys, "methods")
        require(set(recordings) == {"runs", "info", *STUDIES}, "study inventory")
        studies = {k: digest(recordings[k].encode()) for k in STUDIES}
        require(studies == STUDIES, "study data")
        summary["studies_sha256"] = studies
        if expected is not None:
            require(studies == expected["studies_sha256"], "study receipt")
    runs = {entry["id"]: entry for entry in recordings["runs"]}
    require(len(runs) == len(recordings["runs"]) == len(keys), "catalog")
    for key in sorted(keys):
        raw = (directory / f"{key}.json").read_bytes()
        text = (directory / f"{key}.txt").read_bytes()
        row = read(raw)
        require(raw == canonical(row) + b"\n", key)
        require(canonical(row["plan"]) == canonical(inventory[key]), key)
        if key == "archive":
            require(info["recording"] == row["id"], key)
        require(row["id"] in runs, key)
        check_events(row, runs.pop(row["id"]), key)
        require(row["revision"] in text.decode() and row["outcome"]["title"] in text.decode(), key)
        entry = dict(
            json_sha256=digest(raw),
            text_sha256=digest(text),
            revisions={"wheel": row["revision"]},
            events=row["seq"],
            usage=row["usage"],
            decision=row["outcome"]["decision"],
            limits=row["plan"]["limits"],
            title=row["outcome"]["title"],
        )
        if expected is not None:
            pin = expected["demos"][key]
            for k, v in entry.items():
                require(
                    (k == "revisions" and v["wheel"] == pin[k]["wheel"])
                    or canonical(v) == canonical(pin[k]),
                    f"{key} {k}",
                )
        summary["demos"][key] = entry
        print(key, row["seq"], row["usage"]["evaluations"], row["outcome"]["decision"])
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    options = cli.add_mutually_exclusive_group()
    options.add_argument("--receipt", type=Path, help="Compare against a previously trusted file")
    options.add_argument(
        "--save-receipt",
        type=Path,
        help="Store the observed hashes in a new file after checking the current catalog",
    )
    args = cli.parse_args()
    result = verify(args.directory, args.receipt)
    if args.save_receipt:
        with args.save_receipt.open("x", encoding="utf-8") as file:
            json.dump(result, file, sort_keys=True, indent=2, ensure_ascii=False)
            file.write("\n")
