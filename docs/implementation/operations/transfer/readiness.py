"""Reproduce synthetic field capacity, blind packet and replay controls. No enrollment."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))

from docs.implementation.audit.compatibility import packet, subgroup, subgroup_reader
from docs.implementation.audit.compatibility.compare import panel, reader
from docs.implementation.audit.compatibility.reference import canonical, pin
from docs.implementation.audit.field_plan import demo, scenario
from librsi.exchange.portable import scoped

HERE = Path(__file__).resolve().parent
type Row = dict[str, Any]


def field_check() -> Row:
    original = scenario(demo())
    proposal = demo(sensitivity=True)
    sensitivity = scenario(proposal)
    # Check the adjacent balanced allocations, including the protected cell.
    sizes = {}
    for size in (1026, 1028):
        proposal["cells"][0].update(families=size, selected=size // 2)
        result = scenario(proposal)
        if result["authorized"] or result["scope"]:
            raise ValueError("A feasibility calculation cannot open a panel")
        sizes[str(size)] = dict(
            possible=result["possible"],
            reservation=result["reservation"],
            groups=result["groups"],
            projection=result["projection"],
        )
    if (
        original["possible"]
        or original["first_size"] is not None
        or sensitivity["possible"]
        or sensitivity["first_size"]["families"] != 1028
        or sizes["1026"]["possible"]
        or not sizes["1028"]["possible"]
    ):
        raise ValueError("Revisit the asymmetric limits or power calculation")
    return dict(original=original, sensitivity=sensitivity, adjacent=sizes)


def _score(protocol: Any, reply: Row) -> Row:
    scored = protocol.review(canonical(reply))
    result = scored["comparison"]
    if scored["scope"] or scored["status"] != "external" or result["differences"]:
        raise ValueError("Review differences before relying on the local reader")
    return dict(
        packet_sha256=scored["packet_sha256"],
        local_reply_sha256=scored["submission_sha256"],
        matches=result["matches"],
        refusals=dict(Counter(result["refused"].values())),
    )


def expression_check() -> Row:
    items = panel()
    answers = {name: reader(row) for name, row in items.items()}
    reply = dict(
        packet_sha256=packet.digest(packet.packet()),
        answers={pin(row): answers[name] for name, row in items.items()},
    )
    checks = _score(packet, reply)
    previous = canonical(answers["published-cooling"]["evaluation"])
    replay = {}
    for name, row in items.items():
        if "refused" in answers[name]:
            continue
        claim = scoped.Claim.from_json(canonical(row["claim"]), namespace=row["namespace"])
        mapping = scoped.Mapping.from_json(canonical(row["mapping"]), namespace=row["namespace"])
        replay[name] = scoped.replay(claim, mapping, previous)
    if [k for k, match in replay.items() if match] != ["published-cooling"]:
        raise ValueError("Old receipt replayed on a different mapping or failed on its own input")
    return dict(**checks, original_receipt_replays=replay)


def report() -> Row:
    # Each check goes through the reader under test and the separate reference
    # checker. Both implementations are local. Neither can attest to consent.
    return dict(
        kind="synthetic",
        field=field_check(),
        scoped=expression_check(),
        subgroup=_score(subgroup, subgroup_reader.submission(subgroup.packet())),
        gates={
            "T-13": "external",
            "T-14": "external",
            "T-15": "awaiting T-13 and T-14",
        },
        authorized=False,
        scope=[],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Require the published local readings")
    args = parser.parse_args()
    result = report()
    output = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.check:
        if (HERE / "readiness.json").read_bytes() != output.encode():
            parser.error("Changed local transfer evidence")
        print(f"Local controls match {pin(result)}. Independent evidence remains outstanding.")
    else:
        sys.stdout.write(output)


if __name__ == "__main__":
    main()
