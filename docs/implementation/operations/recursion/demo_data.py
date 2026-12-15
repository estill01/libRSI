"""Reduce the published gated trial to per-stream sums for a wheel-only reanalysis.

Execute as a module from the checkout. No new cache evaluations. This reader
uses the pinned observations independently of the original pricing code.
"""

from __future__ import annotations

import hashlib
import json
from argparse import ArgumentParser

from docs.implementation.operations.recursion import verify

OUT = verify.ROOT.parents[3] / "src/librsi/observatory/static/reuse.json"
ARMS = ("recursive", "original", "reinvest", *verify.CHEAP)
PROBES = (2, 2, 3, 2, 1, 2, 2, 2, 2, 3)


def summarize(stream, block, arm, count, regime):
    """Keep exact clock sums. Maxima must be taken before summing."""
    name = arm
    if arm == "recursive":
        name = "challenger" if stream["accepted"] else "original"
    calls = gain = switches = losses = restores = 0
    clocks = []
    for job in block:
        row = job["arms"][name]
        verify.need(len(row["trials"]) == count, "inconsistent probes")
        calls += len(row["trials"])
        window = row[regime]
        clocks.extend((row["clocks_ns"], window["clocks_ns"]))
        measured = window["observed"]
        base = job["reference"][regime]
        if row["action"] == "lru":
            verify.need(not measured and not window["rollback"], "unearned service")
            continue
        switches += 1
        revert = measured[0] <= base[0]
        verify.need(
            revert is window["rollback"] and len(measured) == (1 if revert else 2),
            "service mismatch",
        )
        restores += int(revert)
        losses += int(measured[0] < base[0])
        gain += sum(measured) - sum(base[: len(measured)])
    return [
        calls,
        gain,
        switches,
        restores,
        losses,
        sum(x for x, _ in clocks),
        sum(map(max, clocks)),
    ]


def project():
    for name, pin in verify.PINS.items():
        verify.need(
            hashlib.sha256((verify.ROOT / name).read_bytes()).hexdigest() == pin,
            f"changed archive input {name}",
        )
    groups, _ = verify.raw("setup", "screen.json.gz")
    jobs, _ = verify.raw("terminal", "setup.jsonl.gz")
    report = json.loads((verify.ROOT / "report.json").read_text())
    verify.need(len(groups) == 24 and len(jobs) == 24 * 168, "incomplete trial")
    streams = []
    for i, group in enumerate(groups):
        name = f"trial/{i}"
        block = jobs[168 * i : 168 * (i + 1)]
        verify.need(
            group["stream"] == name
            and all(r["label"] == f"{name}/job/{j}" for j, r in enumerate(block)),
            "unmatched jobs",
        )
        panels = [group["advantages"][phase] for phase in ("qualification", "confirmation")]
        verify.need(
            (min(panels) > 0) is group["accepted"]
            and group["accepted"] == (name in report["accepted"]),
            "gate mismatch",
        )
        verify.need(
            len(group["history"]) == 12
            and len(group["meta"]["scores"]) == 18
            and all(len(rows) == 6 for rows in group["panels"].values()),
            "changed training budget",
        )
        row = {"panels": panels, "clocks_ns": group["clocks_ns"]}
        for regime in verify.REGIMES:
            row[regime] = [
                summarize(group, block, arm, n, regime) for arm, n in zip(ARMS, PROBES, strict=True)
            ]
        streams.append(row)
    return dict(
        schema="librsi.cache-streams/v1",
        source=dict(
            revision="8bff336f7d81633f36a1338158f36cb7425f81b0",
            files={
                k: verify.PINS[k]
                for k in ("protocol.md", "setup.jsonl.gz", "terminal.jsonl.gz", "report.json")
            },
            original_roots={
                k: report["results"]["gated"][k]["evidence_root"] for k in verify.REGIMES
            },
        ),
        per_stream=dict(jobs=168, training=108, qualification=30, confirmation=30, proposals=18),
        arms=list(ARMS),
        columns=[
            "probes",
            "gain",
            "switches",
            "restorations",
            "first_losses",
            "cpu_ns",
            "sum_max_ns",
        ],
        streams=streams,
    )


def render(data):
    return (
        json.dumps(data, allow_nan=False, separators=(",", ":"), sort_keys=True) + "\n"
    ).encode()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    raw = render(project())
    if args.check:
        verify.need(OUT.read_bytes() == raw, "stale cache summary")
    else:
        OUT.write_bytes(raw)
    print(OUT.name, len(raw), hashlib.sha256(raw).hexdigest())
