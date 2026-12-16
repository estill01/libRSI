"""Generate a small host receipt file from actual, reversible packet encodings.

Two traffic conditions share histories and deployment choices. Counts are per
policy, with separate training for each history. Bytes are measured. The prices
are illustrative. This fixture is never loaded by an ordinary Observatory.
"""

from __future__ import annotations

import json
import random
import zlib

OPTIONS = ("raw-1", "raw-9", "delta-1", "delta-9")
ROSTER = {f"device-{i}": [f"channel-{i}-{j}" for j in range(4)] for i in range(12)}
PRICE = 2
FIXED = "fixed/delta-9"
N = 2048


def packet(key, shifted=False):
    rng = random.Random(key)
    # A byte counter with occasional increments, or an uncorrelated field.
    if shifted:
        return rng.randbytes(N)
    current = rng.randrange(256)
    raw = bytearray()
    for _ in range(N):
        current = (current + rng.choice([0, 0, 0, 0, 1, 2, 3])) % 256
        raw.append(current)
    return bytes(raw)


def length(raw, choice):
    transform, level = choice.split("-")
    if transform == "delta":
        data = bytes((v - (raw[i - 1] if i else 0)) % 256 for i, v in enumerate(raw))
    else:
        data = raw
    encoded = zlib.compress(data, int(level))
    decoded = bytearray(zlib.decompress(encoded))
    if transform == "delta":
        for i in range(1, len(decoded)):
            decoded[i] = (decoded[i - 1] + decoded[i]) % 256
    if decoded != raw:
        raise ValueError("Packet failed to round trip")
    return len(encoded) + 1  # one byte for the decoder mode


def panel(shifted, learned):
    scope = f"counter/{int(shifted)}/{zlib.ZLIB_RUNTIME_VERSION}"
    summary = ", ".join(
        f"{option} on {sum(v == option for v in learned.values())}" for option in OPTIONS
    )
    terms = dict(
        scope=scope,
        assignments=ROSTER,
        unit="bytes",
        price=PRICE,
        panel="Uncorrelated bytes" if shifted else "Counter packets",
        public_arms={
            "original": "Fast encoding",
            "recursive": "Best past encoding",
            "reinvest": "Try two compression levels",
            FIXED: "Always difference at level 9",
            "unchanged": "Send raw bytes",
        },
        valuation=f"Generated packets, zlib {zlib.ZLIB_RUNTIME_VERSION}. Bytes saved after a mode byte. "
        "Budget 2 bytes per encoding or 6 under stress. Expansion vetoes adoption. "
        "Learn the smallest of four encodings on a separate packet per history. "
        f"Both panels share these choices across histories. {summary}.",
        direct_controls=[FIXED],
        settings=2,
        minimum_net=1,
    )
    rows = []
    for stream, jobs in ROSTER.items():
        policies = {
            "recursive": [learned[stream]],
            "original": ["raw-1"],
            "reinvest": ["raw-1", "raw-9"],
            FIXED: ["delta-9"],
        }
        for arm, choices in policies.items():
            changes = {}
            for job in jobs:
                raw = packet(job, shifted)
                changes[job] = len(raw) - min(length(raw, c) for c in choices)
            setup = len(OPTIONS) if arm == "recursive" else 0
            calls = setup + len(jobs) * len(choices)
            rows.append(
                dict(
                    scope=scope,
                    stream=stream,
                    arm=arm,
                    changes=changes,
                    evaluations=calls,
                    setup=setup,
                    violations=[j for j, v in changes.items() if v < 0],
                    stress_cost=(6 - PRICE) * calls,
                    job_evaluations=dict.fromkeys(jobs, 1) if arm == FIXED else None,
                )
            )
    return dict(terms=terms, outcomes=rows)


def sample():
    learned = {stream: min(OPTIONS, key=lambda c: length(packet(stream), c)) for stream in ROSTER}
    return [panel(shifted, learned) for shifted in (False, True)]


if __name__ == "__main__":
    print(json.dumps(sample(), indent=2))
