"""Recalculate installed decisions and sensitivity to host preparation, with stdlib only."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RAW = HERE / "evidence/applications-c5d2660.json"
PIN = "fb255262ba07401ea656fb188a6c81bd43e4f21cb0b85caf31669ad60b6d8546"
BUILD = "a59cda8feed863613da01e69f9da6a5a7f31094fcbbbd2a298e39b3dda6b1870"
PYTHONS = ("3.12.14", "3.13.5", "3.14.10")
APPS = {"stockroom": ("bulk",), "shift": ("bulk", "single"), "digits": ("all",)}
type Row = dict[str, Any]


def require(good: object, reason: str) -> None:
    if not good:
        raise ValueError(reason)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def root(impact: Row) -> str:
    body = {k: v for k, v in impact.items() if k != "root"}
    return sha(json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def checked(path: Path, pin: str) -> Row:
    raw = path.read_bytes()
    require(sha(raw) == pin, "unreviewed observation")
    return json.loads(raw)


@cache
def critical(n: int, alpha: float) -> float:
    require(n in {4, 8} and alpha in {0.025, 0.05}, "unexpected confidence design")
    return even_critical(n, alpha)


@cache
def even_critical(n: int, alpha: float) -> float:
    """Invert the Student density via x=sqrt(df)*tan(theta), avoiding a library quantile."""
    require(n >= 2 and n % 2 == 0 and 0 < alpha < 1, "expected even sample and tail probability")

    def integral(t: float) -> float:
        # The density in theta is proportional to cos(theta)**(df - 1).
        value = t
        for power in range(2, n, 2):
            value = (math.sin(t) * math.cos(t) ** (power - 1) + (power - 1) * value) / power
        return value

    lo, hi = 0.0, math.pi / 2
    target = integral(hi) * (1 - alpha)
    for _ in range(64):
        mid = (lo + hi) / 2
        if integral(mid) < target:
            lo = mid
        else:
            hi = mid
    return math.sqrt(n - 1) * math.tan((lo + hi) / 2)


def exact(r: Row, k: str) -> Fraction:
    pair = r.get("ratios", {}).get(k)
    value = Fraction(*pair) if pair else Fraction(str(r[k]))
    require(float(value) == r[k], "inconsistent displayed bound")
    return value


def compare(row: Row, n: int, alpha: float) -> Row:
    m = row["metrics"]["elapsed_ns"]
    xs = m["deltas"]
    require(
        m["method"] == "student"
        and m["n"] == len(xs) == n
        and m["alpha"] == alpha
        and m["threshold"] == 1e-9
        and not row["violations"]
        and all(type(x) in (float, int) and x == int(x) for x in xs),
        "incorrect panel or measurements",
    )
    mean = Fraction(sum(map(int, xs)), n)
    se = math.sqrt(sum((x - mean) ** 2 for x in map(int, xs)) / (n * (n - 1)))
    radius = critical(n, alpha) * se
    require(
        mean == exact(m, "mean") == exact(m, "baseline") - exact(m, "candidate")
        and math.isclose(float(exact(m, "lower")), float(mean) - radius, rel_tol=1e-8)
        and math.isclose(float(exact(m, "upper")), float(mean) + radius, rel_tol=1e-8)
        and m["wins"] == sum(x > 0 for x in xs)
        and m["losses"] == sum(x < 0 for x in xs)
        and m["ties"] == xs.count(0),
        "nonreproducible paired interval or sign counts",
    )
    mix = row["request_mix"]
    traffic = mix["metrics"]["elapsed_ns"]
    require(
        mix["requests"] == mix["distinct"] == n
        and traffic["threshold"] == m["threshold"]
        and all(traffic[key] == m[key] for key in ("baseline", "candidate", "mean"))
        and mean == Fraction(*traffic["ratio"])
        and mix["accepted"] is traffic["accepted"] is (mean >= Fraction(1, 10**9))
        and row["accepted"] is (float(mean) - radius >= 1e-9 and mix["accepted"]),
        "unjustified traffic or acceptance decision",
    )
    return m


def first(amount: Fraction, gain: Fraction) -> int | None:
    return amount // gain + 1 if gain > 0 else None


def review(name: str, example: Row) -> Row:
    labels = APPS[name]
    calls = {"digits": 132, "stockroom": 120, "shift": 168}[name]
    old = {"method": "current" if name == "digits" else "scan"}
    candidate = {"method": "lookup:vectorized" if name == "digits" else "index"}
    horizon = 200000 if name == "digits" else 50000
    clock = example["elapsed_ns"]
    require(
        set(clock) == {"total", "preparation", "trial"}
        and all(type(v) is int and v > 0 for v in clock.values())
        and clock["preparation"] + clock["trial"] == clock["total"],
        "incorrect host clock",
    )
    impact = example["impact"]
    require(impact["root"] == root(impact), "changed impact receipt")
    require(
        impact["metric"] == "elapsed_ns"
        and impact["direction"] == -1
        and impact["configurations"] == 2
        and impact["baseline"] == example["active"] == old
        and impact["candidate"] == candidate
        and impact["panels"].keys() == set(labels)
        and example.get("replay_examples", example.get("captured")) == 12
        and example["maximum_calls"] == example["calls"] == calls
        and not example.get("checks")
        and example.get("verified_groups", len(labels) * 8) == len(labels) * 8
        and (name != "digits" or example["regression_cases"] == 2),
        "wrong comparison or call budget",
    )
    require(
        impact["policy"]
        == dict(
            schema="librsi.impact/v1",
            uses=horizon,
            value_per_unit=1e-9,
            cost_per_second=1,
            controls={},
            compute_unit_cost=0,
            setup_cost=0,
            per_use_cost=0,
            minimum_net=0,
            max_case_loss=None,
            panels=[[label, 8] for label in labels],
        ),
        "changed prices, volume or panels",
    )
    paid = impact["charged_through_measurement"]
    seconds = paid["seconds"]
    require(
        paid["evaluations"] == 6
        and paid["compute_units"] == calls
        and paid["cost_usd"] == paid["tokens"] == paid["model_calls"] == 0
        and 0 < seconds <= clock["trial"] / 1e9
        and impact["costs"] == dict(elapsed=seconds, reported=0, compute=0, other=0)
        and impact["total_cost"] == seconds
        and not impact.get("cost_ratios"),
        "unreconciled charges",
    )
    compare(example["qualification"], 4, 0.05)
    require(example["qualification"]["accepted"], "ineligible finalist")
    billed = Fraction(str(seconds)) * 10**9
    host = Fraction(clock["total"])
    reasons = []
    all_positive = True
    panels = {}
    for label in labels:
        pair = impact["panels"][label]["baseline"]
        contrast = pair["comparison"]
        metric = compare(contrast, 8, 0.05 / len(labels))
        require(
            not pair["control_violations"]
            and pair["worst_gain"] == min(metric["deltas"])
            and (len(labels) > 1 or example["verification"] == metric),
            "invalid control, summary or worst gain",
        )
        lower = exact(metric, "lower")
        projected = {
            out: float((horizon * exact(metric, key) - billed) / 10**9)
            for out, key in (("net", "mean"), ("lower", "lower"), ("upper", "upper"))
        }
        positive = horizon * lower > billed
        require(
            pair["projection"]
            == dict(
                uses=horizon,
                **projected,
                first_passing_use=first(billed, lower),
                clears_net=positive,
            ),
            "unsupported projection",
        )
        all_positive &= positive
        for key, failed in (
            ("request-mix", not contrast["request_mix"]["accepted"]),
            ("insufficient-effect", lower < Fraction(1, 10**9)),
            ("net", not positive),
        ):
            if failed:
                reasons.append(dict(panel=label, control="baseline", reason=key))
        panels[label] = dict(
            mean_ns=metric["mean"],
            lower_ns=metric["lower"],
            upper_ns=metric["upper"],
            wins=metric["wins"],
            losses=metric["losses"],
            first_billed=first(billed, lower),
            first_host=first(host, lower),
            host_net_lower_seconds=float((horizon * lower - host) / 10**9),
        )
    require(
        impact["reasons"] == reasons
        and impact["accepted"] is (not reasons)
        and example["decision"] == ("impact-hold" if reasons else "qualified")
        and example["net_positive"] is all_positive
        and example["suggested"] == (old if reasons else candidate),
        "decision disagrees with panels",
    )
    return dict(
        panels=panels,
        host_ns=clock["total"],
        billed_seconds=seconds,
        decision=example["decision"],
        calls=calls,
    )


def verify() -> Row:
    doc = checked(RAW, PIN)
    build = checked(HERE / "evidence/build-c5d2660.json", BUILD)
    require(
        doc["revision"] == build["revision"]
        and doc["archive"] == build["archive"]
        and doc["wheel"] == build["artifacts"]["librsi-0.3.0-py3-none-any.whl"]
        and doc["protocol_sha256"] == sha((HERE / "application-scope.md").read_bytes())
        and doc["runner_sha256"] == sha((HERE / "measure_apps.sh").read_bytes())
        and doc["matrix"].keys() == set(PYTHONS),
        "different protocol, build or matrix",
    )
    times = [datetime.fromisoformat(t) for pair in doc["utc_windows"] for t in pair]
    require(len(times) == 6 and times == sorted(times), "unordered execution windows")
    result = {}
    for version in PYTHONS:
        raw = doc["matrix"][version]
        env, smoke = raw["base"], raw["check"]
        for key in ("base", "check", *APPS):
            original = (json.dumps(raw[key], sort_keys=True, allow_nan=False) + "\n").encode()
            require(sha(original) == raw["raw_sha256"][key], "different raw output")
        packages = {k.lower(): v for k, v in env["packages"].items()}
        require(
            env["python"] == version
            and env["wheel"] == doc["wheel"]
            and env["members"] == smoke["verified_members"] == build["members"]
            and env["system"] == "Linux"
            and env["machine"] == "x86_64"
            and len(smoke["backend_versions"]) == 10
            and all(packages[k] == v for k, v in smoke["backend_versions"].items())
            and smoke["recommendation"] == "qualified",
            "inconsistent base environment",
        )
        result[version] = {name: review(name, raw[name]) for name in APPS}
    return result


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
