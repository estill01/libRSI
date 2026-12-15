"""Independently price and score the published D6 aggregate. Standard library only."""

import argparse
import ast
import hashlib
import json
import math
import statistics
from copy import deepcopy
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECEIPT = "d1b2f8ff1a502e693a96acd78577ab3e74bd592bb80a760938c9f030e7d3f832"
DESIGN = "0ea222147dc154ff459fc7264cde7b68c1eca3bbcd156a9c03d6eb0502fd3b31"
PLAN = "6c74aadee1f288018cc66467a82a712826a4a3962ce5eb7452045463cde89560"
# SHA-256 of the original terminal, hypothesis request and response roots in order.
NATIVE = {
    "direct": "e98d96d5823e17183cdfecd72826a90ce31f04396f157ce42867384f35617596",
    "model": "f58119f60de9319d7735192dd53b5750c45585d81fab7aa9cf246c811f3fb8c2",
}
TRAIN = (2, 4, 6, 8)
TESTS = {"historical": TRAIN, "forward-shadow": (3, 5, 5, 7), "verification": (1, 6, 4, 9)}
BASE = (1, 0)


def need(ok, label):
    if not ok:
        raise ValueError(label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(value):
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def root(kind, /, **data):
    return digest(dict(record_type=kind, schema_version=1, data=dict(lineage=[], **data)))


METRIC = root("metric", metric_id="loss", role="objective", unit="points", direction="decrease")
TARGET = root("target", kind="adaptive-strategy", target_id="synthetic-dispatch", locator={})


def snapshot(pair):
    ref = {"$schema": "librsi.ref/v1", "record_type": "target", "root": TARGET}
    state = dict(base=pair[0], boost=pair[1])
    return root("target_snapshot", state=state, target=ref, revision=digest(state), components=[])


def losses(pair, panel):
    quiet, boost = pair
    slots = (quiet, quiet, quiet + boost, quiet + boost)
    return [2 * max(0, n - s) + max(0, s - n) for n, s in zip(panel, slots, strict=True)]


def gate(row, stage, panel, ordinal, pair):
    before, after = losses(BASE, panel), losses(pair, panel)
    diffs = [x - y for x, y in zip(before, after, strict=True)]
    gain = statistics.mean(diffs)
    # Separate +/- 1 SE ranges. Subtract opposite endpoints. Pair signs are descriptive.
    width = sum(statistics.stdev(side) / math.sqrt(len(side)) for side in (before, after))
    low, high = gain - width, gain + width
    expected = dict(
        stage=stage,
        ordinal=ordinal,
        candidate_root=snapshot(pair),
        role="objective",
        metric_root=METRIC,
        metric_index=1,
        direction="decrease",
        threshold=0.5,
        method="student-standard-error",
        units=4,
        baseline=statistics.mean(before),
        candidate=statistics.mean(after),
        wins=sum(d > 0 for d in diffs),
        ties=diffs.count(0),
        losses=sum(d < 0 for d in diffs),
        decision="passed" if low >= 0.5 else "failed",
    )
    need(all(row[k] == v for k, v in expected.items()), "gate outcome")
    need(
        abs(row["effect_lower"] - low) < 1e-12 and abs(row["effect_upper"] - high) < 1e-12,
        "effect bounds",
    )
    return low


def external(pair):
    results = {}
    for mode in ("ordinary", "shifted"):
        idle = missed = excess = 0
        for demand in range(1, 10):
            # Demand five occurs once under each forecast. Count both.
            flags = (0, 1) if demand == 5 else (int(demand > 5),)
            for flag in flags:
                requested = pair[0] + pair[1] * (flag ^ (mode == "shifted"))
                for cap in (3, 6, 10):
                    billed = min(requested, cap)
                    excess += requested > cap
                    missed += max(demand - billed, 0)
                    idle += max(billed - demand, 0)
        results[mode] = dict(
            batches=30,
            raw_overflows=excess,
            guard_violations=0,
            missed=missed,
            idle=idle,
            loss=2 * missed + idle,
        )
    return results


def arm(row, name):
    ids = [row[k] for k in ("result_root", "request_root", "proposal_root")]
    need(digest(ids) == NATIVE[name], "native binding")
    settings = [BASE]
    for proposal in row["proposals"]:
        cfg = proposal["configuration"]
        pair = cfg["base"], cfg["boost"]
        need(
            len(cfg) == 2
            and all(type(n) is int for n in pair)
            and snapshot(pair) == proposal["root"],
            "configuration",
        )
        need(proposal["external"] == external(pair), "proposal capacity")
        settings.append(pair)
    _, fixed, busy = settings
    need(2 <= fixed[0] <= 9 and fixed[1] == 0 and all(1 <= n <= 9 for n in busy), "policy families")
    if name == "direct":
        # The fixed panel's third pooled, second quiet and second busy order statistics.
        need(fixed == (TRAIN[2], 0) and busy == (TRAIN[1], TRAIN[3] - TRAIN[1]), "direct quantiles")
        need(not row["receipts"], "direct billed")
    for i, (setting, record) in enumerate(zip(settings, row["training"], strict=True)):
        need(
            record
            == dict(
                direction="decrease",
                metric_root=METRIC,
                ordinal=i,
                expected=4,
                failed=0,
                successful=4,
                stage="training-scores",
                strategy_root=snapshot(setting),
                mean=statistics.mean(losses(setting, TRAIN)),
            ),
            "training",
        )
    checks = row["gate_criteria"]
    lower = [gate(checks[i - 1], "training", TRAIN, i, settings[i]) for i in (1, 2)]
    winner = lower.index(max(lower)) + 1
    if max(lower) < 0.5:
        need(len(checks) == 2 and row["review"] is row["verification"] is None, "held proposal")
        active, decision = BASE, "no-useful-improvement"
    else:
        active, decision = settings[winner], "verified"
        for (stage, panel), check in zip(TESTS.items(), checks[2:], strict=True):
            need(gate(check, stage, panel, winner, active) >= 0.5, "later gate")
        need(
            sum(active) <= 12 and row["review"] == "accepted" and row["verification"] == "verified",
            "review",
        )
    calls = len(TRAIN) * len(settings) + 2 * len(TRAIN) * (len(checks) - 2)
    need(
        row["development"] == 4
        and row["adapter_calls"] == calls
        and row["review_calls"] == int(active != BASE)
        and row["replay_new_evaluations"] == 0
        and row["external_batches"] == 60 * len(settings),
        "arm counts",
    )
    need(
        row["decision"] == decision
        and not row["rollback"]
        and row["after_root"] == snapshot(active)
        and row["active_simulation"] == dict(zip(("base", "boost"), active, strict=True)),
        "active strategy",
    )
    need(row["external"] == external(active), "active capacity")
    return active


def account(data):
    plan, model, pre = data["plan"], data["model"], data["tokenizer"]
    need(digest(plan) == data["authorization_root"] == PLAN, "authorization")
    pinned = plan["scripts"]
    raw = (HERE / "typed_worker.py").read_bytes()
    need(sha(raw) == pinned["typed_worker.py"], "changed worker")
    need(sha((HERE / "typed_study.py").read_bytes()) == pinned["typed_study.py"], "changed study")
    # Extract one literal without importing or executing either consumer.
    (grammar,) = (
        n.value
        for n in ast.parse(raw).body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "GRAMMAR" for t in n.targets)
    )
    need(sha(ast.literal_eval(grammar).encode()) == plan["grammar_sha256"], "grammar")
    (receipt,) = model["receipts"]
    (call,) = receipt["attempts"]
    used = receipt["usage"]
    need(
        receipt["request_root"] == model["request_root"] == plan["request_root"]
        and plan["feedback_root"] == model["feedback_root"] == data["direct"]["feedback_root"]
        and receipt["revision"] == plan["policy_revision"]
        and receipt["role"] == plan["role"]
        and call["requested"]["provider"] == digest("local-study")
        and call["requested"]["provider_revision"] == digest(plan["grammar_sha256"])
        and model["source"] == "local-gguf"
        and data["llama_cpp_python"] == plan["worker_library"]
        and receipt["status"] == "answer"
        and call["status"] == "proposed"
        and call["completion_status"] == "completed",
        "request binding",
    )
    for key, field, bound in (
        ("model", "model_id", "worker_model"),
        ("revision", "gguf_sha256", "worker_weights_sha256"),
    ):
        need(
            data[field] == plan[bound]
            and call["requested"][key] == call["reported"][key] == digest(data[field]),
            "model",
        )
    need(
        pre["calls"] == model["replay_new_sends"] == used["evaluations"] == 0
        and used["model_calls"] == plan["calls"] == receipt["eligibility"]["eligible"] == 1
        and used["compute_units"] == plan["routing_units"]
        and call["token_source"] == "measured"
        and pre["prompt_tokens"] + call["output_tokens"]
        == used["tokens"]
        == call["charged_tokens"]
        == call["tokens"]
        <= plan["ceiling"]
        and 0 < call["output_tokens"] <= plan["output"]
        and receipt["eligibility"]["token_ceiling"]
        == plan["ceiling"]
        == plan["prompt_bytes"] + 256 + plan["output"]
        <= plan["context"],
        "token accounting",
    )
    need(
        call["cost_source"] == "estimated"
        and call["cost_usd"] is None
        and call["priors"]["usd_per_million"]
        == call["charged_usd"]
        == used["cost_usd"]
        == plan["max_usd"]
        == 0,
        "price",
    )
    worker = data["worker"]
    need(
        0
        < worker["inference_elapsed_ns"]
        <= worker["transport_elapsed_ns"]
        <= plan["timeout_seconds"] * 10**9
        and 0 < used["seconds"] <= model["host_elapsed_ns"] / 10**9
        and min(worker.values()) > 0,
        "clock order",
    )


def verify(data):
    account(data)
    active = {k: arm(data[k], k) for k in ("model", "direct")}
    need(data["unchanged"] == external(BASE), "unchanged capacity")
    comparison = {}
    for mode, values in data["unchanged"].items():
        loss = data["model"]["external"][mode]["loss"]
        comparison[mode] = dict(
            saved_vs_direct=data["direct"]["external"][mode]["loss"] - loss,
            saved_vs_unchanged=values["loss"] - loss,
            guard_violations=0,
        )
    advantage = active["model"] != BASE and all(
        v["saved_vs_direct"] > 0 and v["saved_vs_unchanged"] > 0 for v in comparison.values()
    )
    need(
        data["comparison"] == comparison
        and data["model_advantage"] is advantage
        and data["deployed"] is False,
        "treatment",
    )
    return active


def tamper(data):
    # Bypass the byte pin deliberately. Exercise independent semantic checks.
    tests = [
        ("plan.output", 321),
        ("model.receipts.0.attempts.0.tokens", 2700),
        ("model.gate_criteria.0.effect_lower", 2.0),
        ("model.gate_criteria.1.wins", 3),
        ("direct.gate_criteria.4.direction", "increase"),
        ("direct.training.0.mean", 7),
        ("model.proposals.1.external.shifted.loss", 144),
        ("direct.external.ordinary.guard_violations", 1),
        ("model.active_simulation.base", 3),
        ("model.replay_new_sends", 1),
        ("model_advantage", True),
        ("model.proposal_root", "invalid"),
    ]
    for path, replacement in tests:
        changed = deepcopy(data)
        obj = changed
        *keys, last = path.split(".")
        for key in keys:
            obj = obj[int(key) if key.isdigit() else key]
        obj[last] = replacement
        try:
            verify(changed)
        except ValueError:
            continue
        raise ValueError(f"undetected edit to {path}")
    return len(tests)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, nargs="?", default=HERE / "typed-result.json")
    parser.add_argument(
        "--self-test", action="store_true", help="Also check altered in-memory receipts"
    )
    args = parser.parse_args()
    raw = args.receipt.read_bytes()
    need(
        sha(raw) == RECEIPT and sha((HERE / "typed-protocol.md").read_bytes()) == DESIGN,
        "changed publication",
    )
    data = json.loads(raw)
    print("Recomputed active (base, boost)", verify(data))
    for arm_name in ("model", "direct"):
        row = data[arm_name]
        print(
            arm_name,
            row["decision"],
            "gate lower bounds",
            [round(c["effect_lower"], 3) for c in row["gate_criteria"]],
        )
        print("  Guarded losses", {key: r["loss"] for key, r in row["external"].items()})
    print("Provider tokens", data["model"]["receipts"][0]["usage"]["tokens"])
    if args.self_test:
        print("Altered records rejected", tamper(data))
