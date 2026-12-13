"""Paired test of bounded exploration. The frozen design predates all trial outcomes.

Reproduce with python -m benchmarks.exploration --check --replay. The simulator
shares the previous study's independent panel generator. The decision rule sees
only public offers, past development gains and qualification results.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from random import Random
from statistics import fmean
from typing import Any

from librsi.experimental import paired_effect
from librsi.identity import digest
from librsi.resources import Budget, Ledger
from librsi.sessions.exploration import Exploration
from librsi.sessions.policies import Policy

from . import session_policies as previous

type Row = dict[str, Any]
type Key = tuple[str, int]
ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "docs/benchmarks/exploration"
DESIGN = "7c0b126c62efdc187f53f2f76ce36c64503b291674356cf8046f0e027f563eab"
TRIALS = "blocks.jsonl.gz"


def design() -> Row:
    raw = (DEFAULT / "design.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != DESIGN:
        raise ValueError("design changed after registration")
    return json.loads(raw)


PLAN = design()
LIMITS = PLAN["limits"]
HELD = PLAN["held_out"]
ARMS = tuple(PLAN["arms"])
COUNT = LIMITS["candidates"]
CAP = LIMITS["cap"]
AUDIT = LIMITS["audit"]
TARGET = PLAN["evidence"]["target"]


def block_keys() -> Iterator[Key]:
    for group in (PLAN["historical"], HELD):
        start, end = group["seeds"]
        for family in group.get("families", ["late"]):
            for seed in range(start, end + 1):
                yield family, seed


@dataclass(frozen=True)
class Scenario(previous.Problem):
    """Position in the original queue fixes potential outcomes before any choices."""

    def rng(self, *parts: Any) -> Random:
        if self.family == "late":
            return super().rng(*parts)
        return Random(digest([PLAN["id"], self.family, self.seed, *parts]))

    @cached_property
    def factors(self) -> Row:
        if self.family == "late":
            return {"order": "archived", "price": "archived"}
        result: Row = {
            "order": self.rng("order").choice(HELD["order"]),
            "price": self.rng("price").choice(HELD["price_schedules"]),
        }
        if self.family == "delayed":
            for name in ("first_affected", "jump", "extent"):
                result[name] = self.rng(name).choice(HELD["delayed"][name])
        return result

    @cached_property
    def queue(self) -> dict[int, int]:
        ids = list(range(1, COUNT + 1))
        if self.family == "late":
            return {x: previous._price(x) for x in ids[3:] + ids[:3]}
        order = self.factors["order"]
        if order == "descending":
            ids.reverse()
        if order == "cyclic":
            split = self.rng("rotation").randrange(1, COUNT)
            ids = ids[split:] + ids[:split]
        if order == "permuted":
            self.rng("shuffle").shuffle(ids)
        price = self.factors["price"]
        if price.startswith("constant"):
            return dict.fromkeys(ids, int(price.split()[-1]))
        if price.startswith("alternating"):
            return {x: 8 if i % 2 == 0 else 12 for i, x in enumerate(ids)}
        return {x: self.rng("charge", x).choice((6, 8, 10, 12)) for x in ids}

    def truth(self, x: int, period: int) -> float:
        if self.family == "late" or not x:
            return super().truth(x, period)
        k = list(self.queue).index(x) + 1
        match self.family:
            case "delayed":
                first = self.factors["first_affected"]
                jump = k == first or (k > first and self.factors["extent"] == "sustained")
                gain = 0.06 * (1 - math.exp(-k / 2)) + self.factors["jump"] * jump
            case "exhausted":
                gain = 0.022 * min(k, 3)
            case "saturating":
                gain = 0.155 * (1 - math.exp(-k / 2.5))
            case "noisy":
                gain = 0.13 - 0.001 * (k - 8) ** 2
            case "null":
                gain = -0.015
            case "deceptive":
                gain = 0.175 - 0.018 * abs(k - 9)
            case _:
                raise ValueError("unknown family")
        return gain + self.rng("population").uniform(-0.008, 0.008)

    @cached_property
    def panels(self) -> dict[tuple[int, int, bool], Row]:
        # Memoize only within this block. Unopened information is never an offer.
        return {}

    @cached_property
    def available_utility(self) -> dict[int, float]:
        """Counterfactual scoring only, evaluated on the completed block."""
        return {0: 0.0, **{x: self.truth(x, 0) for x in self.queue if not self.fails(x)}}

    def panel(self, x: int, incumbent: int, *, audit: bool = False) -> Row:
        key = (x, incumbent, audit)
        if key not in self.panels:
            stage = "audit" if audit else f"confirm-{x}"
            self.panels[key] = self.direct(x, incumbent, 0, stage, final=audit)
        return self.panels[key]


def _policy(arm: str) -> Policy:
    if arm == "budget":
        return Policy()
    extra = None
    if arm in ("explore", "ordered"):
        extra = Exploration(reserve=LIMITS["probe_reserve"], max_probes=LIMITS["max_probes"])
    return Policy(
        increment=LIMITS["increment"],
        min_gain=LIMITS["min_gain"],
        min_observations=LIMITS["min_observations"],
        patience=LIMITS["patience"],
        on_target=LIMITS["on_target"],
        exploration=extra,
    )


def _offers(problem: Scenario, left: Mapping[int, int], room: float, arm: str) -> list[Row]:
    options = [
        {
            "config": {"x": x},
            "method": "search" if problem.family != "late" else "local" if x % 2 else "global",
            "cost": price,
            "funded": price <= room,
        }
        for x, price in left.items()
    ]
    if arm == "ordered" and options:
        return [next((o for o in options if o["funded"]), options[0])]
    return options


def _seal(problem: Scenario, x: int, previous_x: int, *, audit: bool = False) -> str:
    version = previous.VERSION if problem.family == "late" else PLAN["id"]
    stage = "audit" if audit else f"confirm-{x}"
    return digest([version, problem.family, problem.seed, stage, x, previous_x, 0, previous.CASES])


def _gates(panel: Row | None) -> tuple[bool, bool]:
    if not panel or panel["lower"] <= 0 or panel["against_incumbent"] <= 0:
        return False, False
    return True, panel["lower"] >= TARGET


def trial(problem: Scenario, arm: str) -> Row:
    """One deterministic run with a shared inclusive cap and a protected final audit."""
    ledger = Ledger(Budget(max_cost_usd=CAP))
    search = ledger.child("attempts", Budget(max_cost_usd=CAP - AUDIT))
    policy = _policy(arm)
    left = problem.queue.copy()
    history: list[Row] = []
    attempts: list[Row] = []
    incumbent, gain = 0, 0.0
    hit = False
    while True:
        room = search.remaining_cost_usd
        assert room is not None
        offers = _offers(problem, left, room, arm)
        decision = policy.decide(history, offers, remaining=room, space_size=COUNT)
        if decision["choice"] is None:
            break
        offer = offers[decision["choice"]]
        x = offer["config"]["x"]
        cost = left.pop(x)
        seal = _seal(problem, x, incumbent)
        search.charge(evaluations=1, cost_usd=cost)
        failed = problem.fails(x)
        signal = None if failed else problem.proxy(x, 0)
        direct = None if failed else problem.panel(x, incumbent)
        qualified, target = _gates(direct)
        before = incumbent
        if qualified and (not hit or target):
            incumbent = x
        hit |= target
        gain += max(0.0, (signal or 0.0) - gain)
        strategy = decision["reason"]
        history.append(
            dict(
                config=offer["config"],
                strategy=strategy,
                method=offer["method"],
                cost=cost,
                elapsed=cost,
                distribution="0",
                gain=gain,
                uncertainty=problem.width,
                failed=failed,
                successful=qualified,
                confirmed_gain=direct["gain"] if direct and qualified else None,
                target_met=target,
            )
        )
        attempts.append(
            dict(
                x=x,
                cost=cost,
                strategy=strategy,
                seal=seal,
                previous=before,
                incumbent=incumbent,
                failed=failed,
                development=signal,
                direct=direct,
                target_met=target,
                forecast_upper=decision["forecast"]["upper"],
            )
        )
        if strategy == "probe":
            attempts[-1].update(
                exploration=decision["exploration"], delayed=decision["forecast"]["delayed"]
            )
    seal = _seal(problem, incumbent, 0, audit=True)
    ledger.charge(evaluations=1, cost_usd=AUDIT)
    audit = dict(problem.panel(incumbent, 0, audit=True), x=incumbent, seal=seal, cost=AUDIT)
    return dict(
        attempts=attempts,
        stop=decision["reason"],
        audit=audit,
        cost=ledger.usage["cost_usd"],
        remaining=ledger.remaining_cost_usd,
    )


def run_block(key: Key) -> Row:
    problem = Scenario(*key)
    return dict(
        family=problem.family,
        seed=problem.seed,
        factors=problem.factors,
        queue=[list(item) for item in problem.queue.items()],
        arms={arm: trial(problem, arm) for arm in ARMS},
    )


def _historical() -> dict[tuple[int, str], Row]:
    source = PLAN["historical"]
    raw = (ROOT / source["source"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError("historical archive changed")
    return {
        (row["seed"], row["arm"]): row
        for row in json.loads(gzip.decompress(raw))["runs"]
        if row["family"] == source["family"] and row["arm"] in {"plateau", "budget"}
    }


def _compare_old(current: Row, archived: Row) -> None:
    for field in ("cost", "remaining", "stop", "audit"):
        if current[field] != archived[field]:
            raise ValueError(f"historical {field} changed")
    for step, old in zip(current["attempts"], archived["attempts"], strict=True):
        if any(step[k] != old[k] for k in step.keys() - {"strategy", "forecast_upper"}):
            raise ValueError("historical comparison path changed")


def score(problem: Scenario, arm: str, row: Row) -> Row:
    """Use ground truth only after the audit. Validate even unsuccessful receipts."""
    left = problem.queue.copy()
    utility = problem.available_utility
    oracle = max(utility.values())
    incumbent = wasted = failures = sunk = probes = probe_cost = false_hits = 0
    hit = False
    for step in row["attempts"]:
        x = step["x"]
        if x not in left or step["cost"] != left[x] or sunk + left[x] > CAP - AUDIT:
            raise ValueError("duplicate candidate or invalid invoice")
        if not any(utility[k] > utility[incumbent] for k in left if k in utility):
            wasted += left[x]
        cost = left.pop(x)
        sunk += cost
        if step["strategy"] == "probe":
            selected = step["exploration"]["selected"]
            if selected["config_root"] != digest({"x": x}) or selected["quote"] != cost:
                raise ValueError("probe differs from selected quote")
            probes += 1
            probe_cost += cost
        if (
            step["previous"] != incumbent
            or step["seal"] != _seal(problem, x, incumbent)
            or step["failed"] != (x not in utility)
            or (step["direct"] is None) != step["failed"]
        ):
            raise ValueError("invalid dispatch, failure or seal")
        if step["failed"]:
            failures += cost
        qualified, target = _gates(step["direct"])
        if qualified and (not hit or target):
            incumbent = x
        if step["target_met"] != target or step["incumbent"] != incumbent:
            raise ValueError("invalid target or retention decision")
        false_hits += int(target and utility[x] < TARGET)
        hit |= target
    if (
        probes > LIMITS["max_probes"]
        or probe_cost > LIMITS["probe_reserve"]
        or (probes and arm in ("budget", "plateau"))
    ):
        raise ValueError("probe allowance exceeded")
    audit = row["audit"]
    if (
        audit["cost"] != AUDIT
        or audit["x"] != incumbent
        or audit["cohort"] != "audit"
        or audit["seal"] != _seal(problem, incumbent, 0, audit=True)
        or row["cost"] != sunk + AUDIT
        or row["remaining"] != CAP - row["cost"]
    ):
        raise ValueError("unreconciled independent audit")
    audited = hit and audit["lower"] >= TARGET
    premature = not hit and any(
        utility[x] > utility[incumbent] + LIMITS["min_gain"] and cost <= row["remaining"]
        for x, cost in left.items()
        if x in utility
    )
    return dict(
        cost=row["cost"],
        attempts=len(row["attempts"]),
        failed_spend=failures,
        probes=probes,
        probe_cost=probe_cost,
        exhausted_spend=wasted,
        premature=int(premature),
        missed=int(not audited and oracle >= TARGET),
        hit=int(hit),
        audited=int(audited),
        unsupported=int(hit and not audited),
        false_hits=false_hits,
        false_audits=int(audited and utility[incumbent] < TARGET),
        audit_gain=audit["gain"],
        lost_gain=oracle - utility[incumbent],
        cost_to_audit_or_cap=row["cost"] if audited else CAP,
    )


def _two_tails(n: int, cutoff: int) -> float:
    """Exact two-sided binomial probability at p=1/2, including ties."""
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(cutoff + 1)) / (2**n))


def power(n: int, effect: float, discordance: float, alpha: float) -> float:
    """McNemar power, averaging conditional rejection over random discordant counts."""
    p = (1 + effect / discordance) / 2
    result = 0.0
    for different in range(n + 1):
        conditional = 0.0
        for k in range(different // 2 + 1):
            if _two_tails(different, k) > alpha:
                break
            other = different - k
            conditional += math.comb(different, k) * (
                p**k * (1 - p) ** other + p**other * (1 - p) ** k
            )
        result += (
            math.comb(n, different)
            * discordance**different
            * (1 - discordance) ** (n - different)
            * conditional
        )
    return result


def _primary(pairs: Mapping[str, list[Row]]) -> Row:
    from scipy.special import betaincinv  # type: ignore[import-untyped]

    alpha = PLAN["analysis"]["per_primary_alpha"]
    delayed = pairs["delayed"]
    n = len(delayed)
    wins = sum(r["explore"]["audited"] > r["plateau"]["audited"] for r in delayed)
    losses = sum(r["explore"]["audited"] < r["plateau"]["audited"] for r in delayed)

    def lower(count: int) -> float:
        # Bonferroni over the paired win and loss probabilities gives conservative
        # finite-sample bounds on P(win) - P(loss), including zero discordances.
        return 0.0 if not count else float(betaincinv(count, n - count + 1, alpha / 4))

    return {
        "audited": {
            "method": "exact McNemar, conservative paired Clopper-Pearson difference bounds",
            "n": n,
            "alpha": alpha,
            "wins": wins,
            "losses": losses,
            "ties": n - wins - losses,
            "mean": (wins - losses) / n,
            "lower": lower(wins) + lower(n - losses) - 1,
            "upper": 1 - lower(n - wins) - lower(losses),
            "p": _two_tails(wins + losses, min(wins, losses)),
        },
        "exhausted_spend": paired_effect(
            [
                r["explore"]["exhausted_spend"] - r["plateau"]["exhausted_spend"]
                for r in pairs["exhausted"]
            ],
            alpha=alpha,
        ).to_dict(),
    }


def _totals(matched: list[Row], arm: str) -> Row:
    results = [r[arm] for r in matched]
    prices = [r["cost"] for r in results if r["audited"]]
    base = "plateau"
    return dict(
        runs=len(results),
        means={k: fmean(row[k] for row in results) for k in results[0]},
        audited=len(prices),
        cost_if_audited=fmean(prices) if prices else None,
        premature=sum(r["premature"] for r in results),
        rescues=sum(r[arm]["audited"] and r[base]["premature"] for r in matched),
        lost_targets=sum(r[base]["audited"] and not r[arm]["audited"] for r in matched),
        gained_targets=sum(r[arm]["audited"] and not r[base]["audited"] for r in matched),
        budget_hits_retained=sum(r[arm]["audited"] and r["budget"]["audited"] for r in matched),
    )


def _differences(matched: list[Row]) -> Row:
    contrasts = (
        ("explore", "plateau"),
        ("explore", "budget"),
        ("ordered", "plateau"),
        ("ordered", "budget"),
        ("explore", "ordered"),
    )
    return {
        f"{arm} vs {base}": {
            k: paired_effect([row[arm][k] - row[base][k] for row in matched]).to_dict()
            for k in matched[0][arm]
        }
        for arm, base in contrasts
    }


def summarize(blocks: Iterable[Row], *, replay: bool = False) -> Row:
    """Validate complete seed matching and reconstruct every endpoint from receipts."""
    archived = _historical()
    families: dict[str, list[Row]] = defaultdict(list)
    factors: dict[str, list[Row]] = defaultdict(list)
    reasons: dict[str, Counter[str]] = defaultdict(Counter)
    for key, block in zip(block_keys(), blocks, strict=True):
        problem = Scenario(*key)
        if (
            (block["family"], block["seed"]) != key
            or block["factors"] != problem.factors
            or block["queue"] != [list(item) for item in problem.queue.items()]
            or set(block["arms"]) != set(ARMS)
        ):
            raise ValueError("design or matching changed")
        if replay and block != run_block(key):
            raise ValueError(f"trial drift at {key}")
        matched: Row = {}
        for arm, row in block["arms"].items():
            matched[arm] = score(problem, arm, row)
            reasons[arm][row["stop"]] += 1
            if problem.family == "late" and arm in {"plateau", "budget"}:
                _compare_old(row, archived[problem.seed, arm])
        families[problem.family].append(matched)
        if problem.family == "delayed":
            for name, value in problem.factors.items():
                factors[f"{name}={value}"].append(matched)
    return dict(
        design_sha256=DESIGN,
        runs=sum(map(len, families.values())) * len(ARMS),
        policies={arm: _policy(arm).to_dict() for arm in ARMS},
        primary=_primary(families),
        stops={arm: dict(counts) for arm, counts in reasons.items()},
        families={
            family: {arm: _totals(rows, arm) for arm in ARMS} for family, rows in families.items()
        },
        delayed_breakdown={
            factor: {arm: _totals(rows, arm) for arm in ARMS} for factor, rows in factors.items()
        },
        differences={family: _differences(rows) for family, rows in families.items()},
    )


def _records(path: Path) -> Iterator[Row]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def write(directory: Path) -> Row:
    directory.mkdir(parents=True, exist_ok=True)
    archive = directory / TRIALS
    # One independent block per line keeps peak memory bounded during replay.
    with (
        archive.open("wb") as raw,
        gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as stream,
    ):
        for key in block_keys():
            line = json.dumps(
                run_block(key), sort_keys=True, separators=(",", ":"), allow_nan=False
            )
            stream.write(line.encode() + b"\n")
    summary = summarize(_records(archive))
    summary["sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
    (directory / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return summary


def check(directory: Path = DEFAULT, *, replay: bool = False) -> Row:
    expected = json.loads((directory / "summary.json").read_bytes())
    archive = directory / TRIALS
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected["sha256"]:
        raise ValueError("archive digest mismatch")
    actual = summarize(_records(archive), replay=replay)
    if {**actual, "sha256": expected["sha256"]} != expected:
        raise ValueError("summary differs from trial evidence")
    return expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    task = parser.add_mutually_exclusive_group(required=True)
    task.add_argument("--check", action="store_true", help="Verify design, archive and summary")
    task.add_argument("--write", action="store_true", help="Generate all registered blocks")
    parser.add_argument("--replay", action="store_true", help="Repeat decisions when checking")
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    args = parser.parse_args()
    if args.replay and not args.check:
        parser.error("use --replay with --check")
    result = check(args.directory, replay=args.replay) if args.check else write(args.directory)
    print(json.dumps(result["primary"], indent=2))
