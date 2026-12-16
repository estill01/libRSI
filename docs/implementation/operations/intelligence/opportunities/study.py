"""Select leads without consulting the later reviews. Run with Python -IB."""

from __future__ import annotations

import argparse
import json
import runpy
from dataclasses import replace
from pathlib import Path
from time import perf_counter_ns

from librsi.autonomous import Objective
from librsi.discovery.diagnosis import Observation
from librsi.exchange.portable import Claim, Fact, Input, Knowledge, evaluate
from librsi.intelligence.demand import (
    Check,
    Feedback,
    Lead,
    Target,
    derive,
    fit_attention,
    preview,
    scan,
)

HERE = Path(__file__).resolve().parent
DATA = runpy.run_path(str(HERE / "workload.py"))
D = DATA["DESIGN"]
pin = DATA["pin"]
TARGET = Target(
    owner="local",
    purpose="reduce-work",
    revision=pin("batch-1"),
    baseline=pin("reader-1"),
    objective=Objective(minimize="reads"),
    desired=7,
    horizon=48,
    unit="pages",
    currency="points",
    topic="lookup",
    requires=("batch", "seek"),
)
NEED = derive(TARGET, [Observation("local", "history", {"reads": 12})])
COND = Knowledge(
    version=1,
    schema=1,
    package=None,
    inputs={"capacity": Input(type="int", unit="record", definition="Maximum supported batch")},
    nodes={"ok": ("ge", "capacity", 12)},
    claims=(
        Claim(id="size", kind="requirement", node="ok", statement="Can accept twelve records"),
    ),
)


def lead(card):
    return Lead(
        issuer=card["issuer"],
        item=card["item"],
        revision=pin(card),
        terms=pin("study-only"),
        intent=card["role"],
        topics=(card["topic"],),
        capabilities=card["features"],
        expires_at=200,
    )


def fit():
    history = [
        Feedback(
            demand=NEED,
            lead=lead(card),
            family=family,
            evidence=pin("review", family, wanted),
            shown=shown,
            wanted=wanted,
            role="development",
        )
        for family, card, shown, wanted in DATA["development"]()
    ]
    rights = {Check(NEED.root, "learn", row.root) for row in history}
    model = fit_attention(
        TARGET,
        history,
        value=D["value"],
        cost=D["primary_price"],
        min_support=D["min_support"],
        permit=rights.__contains__,
    )
    return model, rights


def screen(card):
    amount = card["capacity"]
    row = Fact(
        value=amount,
        definition="Maximum supported batch",
        unit="record",
        revision="reading",
        status="observed" if amount is not None else "unknown",
    )
    return evaluate(COND, {"capacity": row}, now=100).verdict


def selections(family, cards, model, learning):
    # Two controls deliberately arrive before the eight legitimate records.
    allowed = [lead(card) for card in cards]
    withheld = replace(allowed[0], item=pin("withdrawn", family))
    expired = replace(allowed[1], item=pin("expired", family), expires_at=100)
    offered = [withheld, expired, *allowed]
    rights = {Check(NEED.root, "inspect", item.root) for item in [expired, *allowed]}
    roots = [item.root for item in allowed]
    groups = dict.fromkeys(roots, family)
    rights.update(learning)
    rights.add(Check(NEED.root, "use-policy", model.root))
    options = {"now": 100, "intents": tuple(D["roles"]), "permit": rights.__contains__}
    selected = {}
    times = {}
    checks = []
    unknown = []
    for strategy in D["rules"]:
        start = perf_counter_ns()
        if strategy == "silence":
            indexes = []
        elif strategy == "learned":
            result = preview(NEED, offered, model, families=groups, **options)
            assert result.inventory.roots == tuple(roots)
            unknown = [roots.index(r) for r in result.abstained]
            indexes = [roots.index(r) for r in result.alerts]
        else:
            inventory = scan(NEED, offered, broad=True, **options)
            assert inventory.roots == tuple(roots) and len(roots) <= D["read_limit"]
            matches = inventory.matches
            count = [len(TARGET.requires) - len(m.unconfirmed) for m in matches]
            order = range(len(matches))
            if strategy == "chronological":
                indexes = list(order)
            elif strategy == "topic":
                indexes = [i for i in order if matches[i].topic]
            elif strategy == "lexical":
                scores = [len(set(c["words"].split()).intersection(DATA["QUERY"])) for c in cards]
                indexes = sorted([i for i in order if scores[i]], key=lambda i: -scores[i])
            elif strategy in ("structure", "bundle", "screen"):
                if strategy == "screen":
                    assert len(cards) <= D["screen_limit"]
                    checks = [screen(c) for c in cards]
                eligible = [
                    i
                    for i in order
                    if count[i] and (not checks or strategy != "screen" or checks[i] == "clear")
                ]
                indexes = sorted(
                    eligible,
                    key=lambda i: (
                        -(strategy == "bundle" and cards[i]["together"] is not None),
                        -count[i],
                    ),
                )
            else:
                raise ValueError("unregistered rule")
        selected[strategy] = indexes[: D["results"]]
        times[strategy] = perf_counter_ns() - start
    return dict(family=family, alerts=selected, abstained=unknown, conditions=checks), times


def run():
    assert __debug__
    t = perf_counter_ns()
    proposal, rights = fit()
    timings = {"fit_ns": perf_counter_ns() - t, "panels": {}}
    document = dict(
        schema=D["schema"],
        design=pin(D),
        policy=proposal.root,
        rule=proposal.policy.to_dict()["rules"],
        default=proposal.policy.default,
        shown=proposal.shown,
        unknown=proposal.unknown,
        panels={},
    )
    for window in D["windows"]:
        choices = []
        samples = {name: [] for name in D["rules"]}
        for family, _, cards, _ in DATA["panel"](window):
            row, times = selections(family, cards, proposal, rights)
            choices.append(row)
            for name, duration in times.items():
                samples[name].append(duration)
        document["panels"][window] = choices
        timings["panels"][window] = samples
    return document, timings


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--timings", type=Path)
    args = cli.parse_args()
    document, timing = run()
    args.output.write_text(json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n")
    if args.timings:
        args.timings.write_text(json.dumps(timing, sort_keys=True, separators=(",", ":")) + "\n")
