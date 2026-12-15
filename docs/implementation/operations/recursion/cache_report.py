"""Settle retained cache trials in billionths of a hit, preserving integer clocks."""

from __future__ import annotations

import json
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from statistics import fmean

from docs.implementation.operations.recursion import cache_collect as run
from docs.implementation.operations.recursion import cache_screen as c
from librsi.reuse import ReuseOutcome, assess_reuse

UNIT = 10**9
RATE = int(c.PRICE * UNIT)
MARGIN = int(c.MARGIN * UNIT)
CONTROLS = ("original", "reinvest", *c.DIRECT)
VIEWS = ("gated", "ungated")


def action(row, baseline, arm):
    names = [k for k, _ in row["trials"]]
    count = 1 if arm == "leader" else 3 if arm in ("neighbors3", "reinvest") else 2
    c.insist(len(names) == count == len(set(names)) and set(names) <= set(c.MENU), "wrong probes")
    policy, score = max(row["trials"], key=lambda item: item[1])
    c.insist(row["action"] == (policy if score > baseline else "lru"), "wrong action")
    return row["action"], max(0, score - baseline)


def gate(setup):
    advantages = {}
    calls = 0
    stream = setup["stream"]
    history = setup["history"]
    c.insist(len(history) == c.HISTORY, "missing training row")
    for i, row in enumerate(history):
        c.insist(
            row["label"] == f"{stream}/history/{i}"
            and [name for name, _ in row["trials"]] == list(c.MENU),
            "incomplete history",
        )
        calls += 1 + len(row["trials"])
    c.insist(setup["meta"] == c.revision(stream, history), "wrong proposal")
    for panel in run.PANELS:
        rows = setup["panels"][panel]
        c.insist(len(rows) == c.PANEL, "missing qualification")
        effect = 0
        for i, row in enumerate(rows):
            label = f"{stream}/{panel}/{i}"
            c.insist(label == row["label"], "reused qualification")
            arms = row["arms"]
            c.insist(list(arms) == run.sequence(label, ["original", "challenger"]), "wrong order")
            effect += action(arms["challenger"], row["baseline"], "challenger")[1]
            effect -= action(arms["original"], row["baseline"], "original")[1]
            calls += 1 + sum(len(r["trials"]) for r in arms.values())
        advantages[panel] = effect
    accepted = all(x > 0 for x in advantages.values())
    c.insist(advantages == setup["advantages"] and accepted is setup["accepted"], "wrong adoption")
    c.insist(calls == c.SETUP, "setup charge mismatch")
    return accepted


def observed(row, regime, reference):
    trial = row[regime]
    readings = trial["observed"]
    switch = int(row["action"] != "lru")
    if switch:
        c.insist(readings and len(readings) <= 2, "missing or extra service")
        rollback = readings[0] <= reference[0]
        c.insist(len(readings) == 2 - int(rollback), "service after rollback or incomplete")
    else:
        c.insist(not readings and trial["clocks_ns"] == [0, 0], "unearned service")
        rollback = False
    c.insist(trial["rollback"] is rollback, "wrong restoration")
    return sum(v - reference[i] for i, v in enumerate(readings)), switch, int(rollback)


def cost(calls, proposals, switches, restorations, clocks):
    c.insist(
        all(len(pair) == 2 and all(type(n) is int and n >= 0 for n in pair) for pair in clocks),
        "invalid clock",
    )
    cpu = sum(pair[0] for pair in clocks)
    maximum = sum(max(pair) for pair in clocks)
    revision = proposals * int(c.REVISION * UNIT)
    changes = (switches * 3 + restorations) * (RATE // 2)
    other = 8 * cpu + revision + changes
    stress = 24 * maximum - 8 * cpu + 2 * (calls * RATE + revision + changes)
    return other, stress


def invoice(setup, jobs, regime, view, arm):
    recursive = arm == "recursive"
    chosen = (
        ("challenger" if view == "ungated" or setup["accepted"] else "original")
        if recursive
        else arm
    )
    setup_calls = c.SETUP if recursive else 0
    proposals = len(c.RULES) if recursive else 0
    clocks = []
    if arm in ("recursive", "pair", "cover", "leader"):
        clocks.append(setup["clocks_ns"]["pair" if arm == "leader" else arm])
    values = {}
    counts = {}
    switches = restorations = 0
    for job in jobs:
        label = job["label"]
        row = job["arms"][chosen]
        action(row, job["baseline"], chosen)
        counts[label] = len(row["trials"])
        gain, changed, restored = observed(row, regime, job["reference"][regime])
        values[label] = gain * UNIT
        switches += changed
        restorations += restored
        clocks.extend((row["clocks_ns"], row[regime]["clocks_ns"]))
    calls = setup_calls + sum(counts.values())
    other, stress = cost(calls, proposals, switches, restorations, clocks)
    receipt = ReuseOutcome(
        scope=f"cache-v1/{view}/{regime}",
        stream=setup["stream"],
        arm=arm,
        changes=values,
        evaluations=calls,
        setup=setup_calls,
        other_cost=other,
        stress_cost=stress,
        job_evaluations=counts if arm in c.DIRECT else None,
    )
    return receipt, dict(switches=switches, restorations=restorations)


def summarize(rows, details):
    return dict(
        setup=sum(row.setup for row in rows),
        calls=sum(row.evaluations for row in rows),
        other=sum(row.other_cost for row in rows) / UNIT,
        stress_extra=sum(row.stress_cost for row in rows) / UNIT,
        gross=fmean(sum(row.changes.values()) / len(row.changes) for row in rows) / UNIT,
        net=fmean(r.value(RATE) for r in rows) / UNIT,
        stress=fmean(r.value(RATE, stress=True) for r in rows) / UNIT,
        switches=sum(d["switches"] for d in details),
        restorations=sum(d["restorations"] for d in details),
    )


def contrast(setups, by_stream, regime, view):
    rows = []
    summary = {}
    conditional = {}
    for arm in ("recursive", *CONTROLS):
        entries = [invoice(s, by_stream[s["stream"]], regime, view, arm) for s in setups]
        rows.extend(r for r, _ in entries)
        summary[arm] = summarize(*zip(*entries, strict=True))
        adopted = [e for s, e in zip(setups, entries, strict=True) if s["accepted"]]
        conditional[arm] = summarize(*zip(*adopted, strict=True)) if adopted else None
    decision = assess_reuse(
        rows,
        scope=f"cache-v1/{view}/{regime}",
        assignments={key: [job["label"] for job in jobs] for key, jobs in by_stream.items()},
        price=RATE,
        direct_controls=c.DIRECT,
        settings=4,
        alpha=0.05,
        minimum_net=MARGIN,
    )
    clean = {}
    for arm, values in decision.to_dict()["effects"].items():
        effects = {}
        for prices, result in (("nominal", values), ("stress", values["stress_effect"])):
            effects[prices] = {
                **{k: result[k] / UNIT for k in ("mean", "lower", "upper")},
                **{k: result[k] for k in ("n", "wins", "ties", "losses")},
            }
        clean[arm] = effects
    return dict(
        arms=summary,
        among_adopters=conditional,
        contrasts=clean,
        reasons=list(decision.reasons),
        evidence_root=decision.evidence_root,
    )


def disagreement(setups, by_stream, view):
    table = {}
    for arm in CONTROLS:
        probes = actions = 0
        for setup in setups:
            key = "challenger" if view == "ungated" or setup["accepted"] else "original"
            for job in by_stream[setup["stream"]]:
                left, right = job["arms"][key], job["arms"][arm]
                probes += {p for p, _ in left["trials"]} != {p for p, _ in right["trials"]}
                actions += left["action"] != right["action"]
        table[arm] = dict(probe_sets=probes, actions=actions)
    return table


def estimate(setups, jobs):
    c.insist(len(setups) == c.STREAMS and len(jobs) == c.STREAMS * c.HORIZON, "incomplete trial")
    accepted = [s["stream"] for s in setups if gate(s)]
    by_stream = {}
    for i, s in enumerate(setups):
        name = f"trial/{i}"
        c.insist(name == s["stream"], "stream mismatch")
        block = jobs[i * c.HORIZON : (i + 1) * c.HORIZON]
        for j, job in enumerate(block):
            label = f"{name}/job/{j}"
            c.insist(
                job["label"] == label and list(job["arms"]) == run.sequence(label, run.ARMS),
                "wrong terminal roster",
            )
        by_stream[name] = block
    results = {
        "streams": c.STREAMS,
        "jobs_per_stream": c.HORIZON,
        "proposal_attempts": len(c.RULES) * c.STREAMS,
        "chosen_rules": dict(sorted(Counter(s["meta"]["rule"] for s in setups).items())),
        "accepted": accepted,
        "qualification_wins": {p: sum(s["advantages"][p] > 0 for s in setups) for p in run.PANELS},
        "simultaneous_intervals": 4 * 2 * (1 + len(CONTROLS)),
        "minimum": float(c.MARGIN),
        "disagreements": {view: disagreement(setups, by_stream, view) for view in VIEWS},
        "results": {
            view: {regime: contrast(setups, by_stream, regime, view) for regime in run.REGIMES}
            for view in VIEWS
        },
    }
    return results


def report(setup_path, setup_root, terminal_path, terminal_root):
    run.prerequisite()
    setups, first = run.load(setup_path, setup_root, "setup", run.SCREEN_ROOT)
    jobs, second = run.load(terminal_path, terminal_root, "terminal", setup_root)
    return dict(
        screen=run.SCREEN_ROOT,
        setup=setup_root,
        terminal=terminal_root,
        setup_ns=first,
        terminal_ns=second,
        **estimate(setups, jobs),
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("setup", type=Path)
    parser.add_argument("expected_setup")
    parser.add_argument("terminal", type=Path)
    parser.add_argument("expected_terminal")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = report(args.setup, args.expected_setup, args.terminal, args.expected_terminal)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(result, out, sort_keys=True, allow_nan=False, indent=2)
        out.write("\n")
