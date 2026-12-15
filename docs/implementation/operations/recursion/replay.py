"""Check native adaptive orders against archived feedback and reproduce the report."""

import json

from docs.implementation.operations.recursion.cache_report import report
from docs.implementation.operations.recursion.cache_screen import MENU
from docs.implementation.operations.recursion.verify import PINS, ROOT, key, need, raw
from librsi.resources import Budget, Ledger
from librsi.search import search


def replay_task(row, arm):
    expected = row["arms"][arm]["trials"]
    observed = []

    def recorded_score(config):
        policy, score = expected[len(observed)]
        need(config["policy"] == policy, "adaptive policy proposed a different point")
        observed.append(policy)
        return (score,)

    calls = 3 if arm == "reinvest" else 2
    ledger = Ledger(Budget(evaluations=calls, model_calls=0))
    search(
        {"policy": MENU},
        recorded_score,
        baseline=(row["baseline"],),
        ledger=ledger,
        seed=key(row["label"]),
    )
    need(calls == len(observed) == len(expected) == ledger.usage["evaluations"], "short replay")
    return calls


def replay():
    result = report(
        ROOT / "setup.jsonl.gz",
        PINS["setup.jsonl.gz"],
        ROOT / "terminal.jsonl.gz",
        PINS["terminal.jsonl.gz"],
    )
    rendered = (json.dumps(result, sort_keys=True, allow_nan=False, indent=2) + "\n").encode()
    need(rendered == (ROOT / "report.json").read_bytes(), "report changed")
    groups, _ = raw("setup", "screen.json.gz")
    targets, _ = raw("terminal", "setup.jsonl.gz")
    qualification = [
        replay_task(task, "original")
        for g in groups
        for panel in g["panels"].values()
        for task in panel
    ]
    terminal = [replay_task(task, name) for task in targets for name in ("original", "reinvest")]
    orders = qualification + terminal
    print(f"Report reproduced. {len(orders)} adaptive searches, {sum(orders)} proposals.")


if __name__ == "__main__":
    replay()
