"""Independently price the registered pilot and its direct alternatives from file records."""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import statistics
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from docs.implementation.audit import candidate
from docs.implementation.audit.application_costs import critical, exact, root
from docs.implementation.audit.routing.assemble import require, unique

type Row = dict[str, Any]
type Record = tuple[str, str, int, bool]
type Files = dict[Record, Row]
TARGET = candidate.TARGETS["61d6206"]
RAW = candidate.HERE / "evidence/pilot-61d6206.json.gz"
PIN = "b59bac0e5d7828e7819c596998981987c15b00c91ebfdc1f1a5ebc3f475c347c"
NAMES = ("summary", "trace")
SCENARIOS = ((16, 4, 400), (48, 3, 400), (16, 4, 40), (16, 4, 1))
LIMIT = 32 * 1024**2
EXAMPLE = "examples/tune_runtime.py"


def read() -> Row:
    require(candidate.sha(RAW) == PIN, "unreviewed pilot archive")
    doc: Row = json.loads(gzip.decompress(RAW.read_bytes()), object_pairs_hook=unique)
    return doc


def sequence(counts: Row, ready: bool, selected: str | None) -> list[Record]:
    # Both independent trials reached qualification on this frozen dataset.
    # Check the outcomes below before crediting either of them.
    records: list[Record] = []
    off_on = (False, True)
    for k in NAMES:
        records.extend(("profile", k, i, False) for i in range(counts[k]))
    if ready:
        for k in NAMES:
            for i in range(100, 104):
                records.extend(("pilot", k, i, b) for b in (off_on[::-1] if i % 2 else off_on))
    for k in sorted(NAMES, key=lambda k: k != selected):
        for indices in (range(200, 208), range(208, 212)):
            for b in off_on:
                records.extend(("main", k, i, b) for i in indices)
        for i in range(300, 306):
            records.extend(("confirmation", k, i, b) for b in (off_on[::-1] if i % 2 else off_on))
    for i in range(400, 424):
        for k in NAMES[::-1] if i % 2 else NAMES:
            order = off_on[::-1] if (i // 2) % 2 else off_on
            records.extend(("evaluation", k, i, b) for b in order)
    return records


def files(s: int, run: Row, seen: set[bytes], used: set[str]) -> Files:
    counts = run["counts"]
    plan = run["plan"]
    seq = sequence(counts, plan["ready"], run["pilot"]["selected"])
    logs = run["files"]
    keys = [(r["phase"], r["name"], r["index"], r["compressed"]) for r in logs]
    require(keys == seq, "missing, repeated or reordered database call")
    result = dict(zip(seq, logs, strict=True))
    require(len(result) == len(seq) and run["schema"] == 86016, "changed schema or repetition")
    digests = {}
    # The trial cases and pilot cases are generated even on a preflight hold.
    for i in {i for _, _, i, _ in seq} | set(range(100, 104)):
        block = hashlib.shake_256(f"librsi.pilot.v1/{s}/{i}".encode("ascii")).digest(30)
        raw = bytes((b % 103) + 1 for b in block)
        require(raw not in seen, "reused input vector")
        seen.add(raw)
        digests[str(i)] = hashlib.sha256(raw).hexdigest()
    require(digests == run["order_digests"], "different generated order sets")
    for (phase, k, i, b), row in result.items():
        first = result[phase, k, i, False]
        require(
            row["compressed"] is b
            and type(row["index"]) is int
            and row["intact"] is True
            and row["root"] == first["root"]
            and row["restored"] == row["payload"] == first["payload"]
            and all(re.fullmatch("[a-f0-9]{64}", row[key]) for key in ("root", "payload"))
            and all(
                type(row[key]) is int and row[key] > 0 for key in ("size", "write_ns", "reopen_ns")
            )
            and row["size"] >= run["schema"]
            and row["size"] % 4096 == 0,
            "database content, integrity or length",
        )
        if not b:
            for name in ("root", "payload"):
                require(row[name] not in used, "repeated database content")
                used.add(row[name])
    return result


def sizes(data: Files, phase: str, k: str, indices: range, b: bool = False) -> list[int]:
    return [data[phase, k, i, b]["size"] for i in indices]


def interval(result: Row, before: list[int], after: list[int], alpha: float) -> Fraction:
    deltas = [a - b for a, b in zip(before, after, strict=True)]
    measurement = result["metrics"]["work"]
    mean = statistics.mean(deltas)
    radius = critical(4, alpha) * statistics.stdev(deltas) / math.sqrt(4)
    lower, upper = (exact(measurement, key) for key in ("lower", "upper"))
    require(
        len(deltas) == measurement["n"] == 4
        and measurement["method"] == "student"
        and measurement["alpha"] == alpha
        and measurement["threshold"] == 1e-9
        and measurement["deltas"] == deltas
        and measurement["wins"] == sum(x > 0 for x in deltas)
        and measurement["ties"] == deltas.count(0)
        and measurement["losses"] == sum(x < 0 for x in deltas)
        and measurement["baseline"] == statistics.mean(before)
        and measurement["candidate"] == statistics.mean(after)
        and exact(measurement, "mean") == mean
        and math.isclose(float(lower), mean - radius, rel_tol=1e-9)
        and math.isclose(float(upper), mean + radius, rel_tol=1e-9)
        and not result["violations"]
        and not result.get("baseline_violations")
        and result["accepted"] is True
        and mean - radius >= 1e-9,
        "paired comparison or acceptance did not reproduce",
    )
    return lower


def choose(report: Row, values: dict[str, Fraction]) -> str | None:
    # This registered comparison has a unique optimum, with no cost tie to resolve.
    best = max(values, key=lambda k: values[k]) if values and max(values.values()) > 0 else None
    require(report["selected"] == best, "selected the wrong trial")
    for k in NAMES:
        label = (
            "held"
            if k not in values
            else ("selected" if k == best else "alternative" if values[k] > 0 else "low-value")
        )
        require(report["trials"][k]["decision"] == label, "ranking differs")
    return best


def forecasts(run: Row, data: Files) -> Row:
    ordinary, plan, pilot = run["ordinary"], run["plan"], run["pilot"]
    for record, schema in (
        (ordinary, "trial-decision"),
        (plan, "pilot-plan"),
        (pilot, "pilot-decision"),
    ):
        require(
            record["root"] == root(record)
            and record["schema"] == f"librsi.{schema}/v1"
            and record["evidence_root"] == plan["evidence_root"]
            and record["deployment_authorized"] is False
            and record["unit"] == "work"
            and set(record["trials"]) == set(NAMES),
            "decision identity or scope",
        )
    require(
        plan["policy"]
        == ordinary["policy"]
        == dict(
            initial_fraction=0.1,
            periods=run["periods"],
            minimum_net=0.0,
            window=4,
            patience=3,
            depth_discount=1.0,
        )
        and plan["focus"] == ordinary["focus"] == "work"
        and plan["available"] == ordinary["available"] == LIMIT
        and plan["order"] == list(NAMES)
        and plan["comparisons"] == 2
        and plan["persistence"] is False
        and plan["pilot_calls"] == 16
        and plan["maximum_calls"] == 40
        and ordinary["maximum_calls"] == 24
        and plan["root"] == pilot["plan_root"],
        "different policy, decision or budget",
    )
    prior: dict[str, Fraction] = {}
    upper = {}
    estimates = {}
    for k in NAMES:
        n = run["counts"][k]
        profile = sizes(data, "profile", k, range(n))
        cap = sum(profile) // n - run["schema"]
        uses = n * run["periods"]
        main = max(profile) * 36
        fee = max(profile) * 8
        upper[k] = uses * cap - main
        prior[k] = Fraction(uses * cap, 10) - main
        direct, offer, decision = (doc["trials"][k] for doc in (ordinary, plan, pilot))
        obs = offer["observed"]
        require(
            obs == direct["observed"]
            and obs["calls"] == n
            and obs["work"] == sum(profile)
            and obs["elapsed_ns"]
            == sum(
                r["write_ns"] + r["reopen_ns"]
                for (phase, name, _, _), r in data.items()
                if phase == "profile" and name == k
            )
            and obs["failed"] == 0
            and direct["declared_ceiling"] == offer["declared_ceiling"] == cap
            and offer["ceiling_ratio"] == [cap, 1]
            and offer["upper_ratio"] == [upper[k], 1]
            and offer["future_uses"] == direct["future_uses"] == uses
            and offer["next_cost"] == direct["next_cost"] == decision["next_cost"] == main
            and offer["pilot_cost"] == fee
            and offer["maximum_calls"] == direct["maximum_calls"] == 24
            and offer["pilot_calls"] == 8
            and offer["requests"] == offer["groups"] == 4
            and offer["plan"] == direct["plan"] == decision["plan"]
            and direct["expected_net"] == float(prior[k])
            and direct["marginal_gain_per_use"] == cap / 10
            and offer["baseline"]["compress"] is False
            and offer["challenger"]["compress"] is True
            and offer["primary"] == "work"
            and offer["value_per_unit"] == 1
            and offer["objective"]["constraints"] == ["intact == 1"]
            and offer["objective"]["minimize"] == ["work"]
            and offer["objective"]["alpha"] == 0.05,
            "different workload, forecast or quote",
        )
        estimates[k] = dict(uses=uses, cap=cap, main=main, pilot=fee, prior=float(prior[k]))
    first = choose(ordinary, prior)
    quoted = sum(r["pilot"] for r in estimates.values())
    ready = max(upper.values()) > quoted
    fee_paid = quoted if ready else 0
    usage = pilot["resource_usage"]
    require(
        quoted + max(r["main"] for r in estimates.values()) <= LIMIT
        and plan["pilot_cost"] == quoted
        and plan["pilot_ratio"] == [quoted, 1]
        and plan["ready"] is ready
        and pilot["reasons"] == plan["reasons"] == ([] if ready else [dict(reason="low-value")])
        and pilot["state"] == ("completed" if ready else "held")
        and pilot["pilot_quote"] == fee_paid
        and pilot["pilot_ratio"] == [fee_paid, 1]
        and set(pilot["observations"]) == (set(NAMES) if ready else set())
        and usage["compute_units"] == (16 if ready else 0)
        and usage["evaluations"] == (4 if ready else 0),
        "incorrect pilot authorization or charge",
    )
    scores: dict[str, Fraction] = {}
    for k, sample in pilot["observations"].items():
        row = pilot["trials"][k]
        before, after = (sizes(data, "pilot", k, range(100, 104), b) for b in (False, True))
        require(
            sample
            == dict(
                groups=list(range(4)),
                baseline=[dict(work=x, intact=1) for x in before],
                challenger=[dict(work=x, intact=1) for x in after],
            ),
            "inconsistent pilot observations",
        )
        lower = interval(row["comparison"], before, after, 0.025)
        offer = estimates[k]
        scores[k] = min(lower, Fraction(offer["cap"])) * offer["uses"] - offer["main"] - fee_paid
        require(
            scores[k] == Fraction(*row["net_ratio"]) and float(scores[k]) == row["screened_net"],
            "missing pilot cost or different net",
        )
        offer.update(lower=float(lower), screened_net=float(scores[k]))
    return dict(ordinary=first, pilot=choose(pilot, scores), quotes=estimates, ready=ready)


def scenario(s: int, run: Row, seen: set[bytes], used: set[str]) -> Row:
    short, long, periods = SCENARIOS[s]
    require(
        run["scenario"] == s
        and run["counts"] == dict(summary=short, trace=long)
        and run["periods"] == periods
        and set(run["trials"]) == set(NAMES),
        "different scenario",
    )
    data = files(s, run, seen, used)
    forecast = forecasts(run, data)

    def volume(*phases: str, name: str | None = None) -> int:
        return sum(
            r["size"]
            for (phase, k, _, _), r in data.items()
            if phase in phases and name in (None, k)
        )

    panel = {}
    gross = {}
    costs = {}
    for k in NAMES:
        trial = run["trials"][k]
        require(
            trial["result"] == "qualified"
            and trial["suggested"]["compress"] is True
            and trial["active"]["compress"] is False
            and trial["calls"] == 24,
            "unexpected qualification, active setting or charges",
        )
        interval(
            trial["qualification"],
            sizes(data, "main", k, range(208, 212)),
            sizes(data, "main", k, range(208, 212), True),
            0.05,
        )
        a, b = (sizes(data, "evaluation", k, range(400, 424), setting) for setting in (False, True))
        delta = [x - y for x, y in zip(a, b, strict=True)]
        quote = forecast["quotes"][k]
        fee = volume("pilot", name=k)
        costs[k] = volume("main", "confirmation", name=k)
        gross[k] = Fraction(sum(delta) * quote["uses"], 24)
        panel[k] = dict(
            wins=sum(x > 0 for x in delta),
            ties=delta.count(0),
            losses=sum(x < 0 for x in delta),
            grew=[400 + i for i, x in enumerate(delta) if x < 0],
            before=sum(a),
            after=sum(b),
            saving=sum(delta),
            mean=sum(delta) / 24,
            main=costs[k],
            pilot=fee,
            main_over=max(0, costs[k] - quote["main"]),
            pilot_over=max(0, fee - quote["pilot"]),
        )
    setup = run["schema"] + volume("profile")
    pilot = volume("pilot")
    alternatives = {
        "ordinary": forecast["ordinary"],
        "pilot": forecast["pilot"],
        "summary": "summary",
        "trace": "trace",
    }
    net = {
        policy: gross.get(k, Fraction())
        - setup
        - costs.get(k, 0)
        - (pilot if policy == "pilot" else 0)
        for policy, k in alternatives.items()
    }
    net["nothing"] = Fraction()
    best = max(NAMES, key=lambda k: net[k])
    require(
        sum(costs.values()) + setup + pilot + volume("evaluation")
        == run["schema"] + sum(r["size"] for r in run["files"]),
        "unpriced files",
    )
    return dict(
        scenario=s,
        forecast=forecast,
        setup=setup,
        pilot=pilot,
        files=len(data) + 1,
        evaluation=volume("evaluation"),
        panel=panel,
        net={k: float(v) for k, v in net.items()},
        differences={k: float(net["pilot"] - v) for k, v in net.items() if k != "pilot"},
        best_direct=best,
        vs_best_direct=float(net["pilot"] - net[best]),
    )


def review(raw: Row) -> list[Row]:
    inputs = {
        EXAMPLE: candidate.reviewed(TARGET)["inputs"][EXAMPLE],
        "docs/implementation/audit/pilot-protocol.md": "fdbaa222c75bf5361d747de50010bf14fc2082274b79de5c64b5ef96e5a4a9c7",
        "docs/implementation/audit/pilot_observe.py": "05f54b5025689363576ced7a0ac158a0af6125e82fb00073b5a5aab1ee3a461f",
    }
    require(
        raw["schema"] == "librsi.storage-pilot/v1"
        and raw["completed"] is True
        and raw["revision"] == TARGET.revision
        and raw["wheel"] == TARGET.digests[candidate.WHEEL]
        and raw["python"] == "3.12.14"
        and raw["sqlite"] == "3.53.1"
        and raw["modules"] == 244
        and raw["inputs"] == inputs
        and len(raw["scenarios"]) == len(SCENARIOS),
        "different observation design or incomplete evidence",
    )
    previous = {bytes(1 + ((j + 17) * (i + 3)) % 103 for j in range(30)) for i in range(103)}
    used: set[str] = set()
    return [scenario(s, row, previous, used) for s, row in enumerate(raw["scenarios"])]


if __name__ == "__main__":
    print(json.dumps(review(read()), indent=2, sort_keys=True, allow_nan=False))
