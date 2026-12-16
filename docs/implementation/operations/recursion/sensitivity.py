"""Post-hoc price and fallback sensitivity. No new cases or hypothesis tests."""

from __future__ import annotations

import argparse
import hashlib
import json
import math

from . import verify

UNIT = 10**9
STREAMS = 24
HORIZON = 168
GATE = UNIT // 4
RECEIPT = verify.ROOT / "sensitivity.json"


def diagnostic(groups, jobs, original, regime):
    """Use all assigned histories, including failed proposals and the original fallback."""
    screened = original["results"]["gated"][regime]
    totals = {name: [0, 0, 0] for name in ("recursive", "original", "cover", "leader")}
    changed = [0, 0]
    accepted = 0
    for i, group in enumerate(groups):
        block = jobs[HORIZON * i : HORIZON * (i + 1)]
        name = f"trial/{i}"
        verify.need(
            group["stream"] == name
            and all(row["label"] == f"{name}/job/{j}" for j, row in enumerate(block)),
            "changed assignments",
        )
        verify.need(group["accepted"] == (name in original["accepted"]), "changed adoption")
        accepted += int(group["accepted"])
        bills = {}
        for arm, cost in totals.items():
            rule = (
                ("challenger" if group["accepted"] else "original") if arm == "recursive" else arm
            )
            bills[arm] = verify.bill(group, block, regime, arm, rule)
            for k in range(3):
                cost[k] += bills[arm][k]
        # For a declined history the gated rule used exactly the original
        # actions. Replace their entire bill by the paid greedy ranking and
        # actions, retaining the separately incurred cost of the failed setup.
        for k in range(2):
            gated = bills["recursive"][k]
            if group["accepted"]:
                changed[k] += gated
            else:
                sunk = bills["original"][k] - gated
                verify.need(
                    sunk > 0 and bills["recursive"][2:] == bills["original"][2:], "changed fallback"
                )
                changed[k] += bills["cover"][k] - sunk

    denominator = UNIT * len(jobs)
    for arm, bill in totals.items():
        for i, metric in enumerate(("net", "stress", "gross")):
            value = bill[i] * (UNIT if i == 2 else 1) / denominator
            verify.need(
                math.isclose(value, screened["arms"][arm][metric], rel_tol=0, abs_tol=1e-11),
                "different bill",
            )
    cover = totals["cover"]
    actual = totals["recursive"]
    waived = actual[2] * UNIT
    verify.need(waived >= actual[0] >= actual[1], "invalid price order")
    return dict(
        scope=regime,
        adopted=accepted,
        declined=STREAMS - accepted,
        jobs=len(jobs),
        recursive_gross=waived / denominator,
        cover_stress=cover[1] / denominator,
        free_minus_stressed={
            name: (waived - totals[name][1]) / denominator for name in ("cover", "leader")
        },
        additional_gross_to_tie_required_margin=(cover[1] + GATE * len(jobs) - waived)
        / denominator,
        fixed_decision_ceiling_nano_total=waived - cover[1],
        observed_minus_cover=[(actual[k] - cover[k]) / denominator for k in range(2)],
        alternate_fallback_minus_cover=[(changed[k] - cover[k]) / denominator for k in range(2)],
    )


def run():
    for path, pin in verify.PINS.items():
        verify.need(
            hashlib.sha256((verify.ROOT / path).read_bytes()).hexdigest() == pin,
            f"changed file {path}",
        )
    groups, _ = verify.raw("setup", "screen.json.gz")
    jobs, _ = verify.raw("terminal", "setup.jsonl.gz")
    verify.need(len(groups) == STREAMS and len(jobs) == STREAMS * HORIZON, "wrong roster")
    original = json.loads((verify.ROOT / "report.json").read_bytes())
    return dict(
        schema="librsi.cache-sensitivity/v1",
        analysis="exploratory, fixed observed choices and traffic",
        rates=["nominal", "stress"],
        units="hit-equivalent points per job except counts and exact nano totals",
        margin=GATE / UNIT,
        protocol_sha256=verify.PINS["protocol.md"],
        terminal_sha256=verify.PINS["terminal.jsonl.gz"],
        report_sha256=verify.PINS["report.json"],
        streams=STREAMS,
        jobs_per_stream=HORIZON,
        results={regime: diagnostic(groups, jobs, original, regime) for regime in verify.REGIMES},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    text = json.dumps(run(), indent=2, sort_keys=True) + "\n"
    if parser.parse_args().check:
        verify.need(RECEIPT.read_text() == text, "changed sensitivity result")
        print("Checked the fixed-decision bounds and both fallback prices on both panels")
    else:
        print(text, end="")
