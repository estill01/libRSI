"""Recheck the two offline adapters against an installed libRSI using only public APIs.

Run with python -I tools/qualify_sessions.py from an unpacked source distribution.
No credentials, provider calls, running services or development dependencies are needed.
"""

from __future__ import annotations

import argparse
import json
import math
import runpy
import tempfile
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import z3  # type: ignore[import-untyped]

from librsi.sessions import Request, Sessions

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
Report = dict[str, Any]


def check(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def account(report: Report) -> None:
    receipts = report["receipts"]
    check(len({r["action_id"] for r in receipts}) == len(receipts), "duplicate charge")
    check(all(r["status"] == "settled" for r in receipts), "unsettled activity")
    check(not any(report["reserved"].values()), "unreleased hold")
    for meter, cap in report["caps"].items():
        charges = [Decimal(str(r["actual"].get(meter, 0))) for r in receipts]
        for charge, receipt in zip(charges, receipts, strict=True):
            maximum = Decimal(str(receipt["maximum"].get(meter, 0)))
            check(0 <= charge <= maximum, f"out of bounds {meter} charge")
        paid = Decimal(str(report["spent"][meter]))
        check(sum(charges) == paid, f"{meter} invoice mismatch")
        check(0 <= paid <= cap, f"{meter} cap exceeded")
        check(paid + Decimal(str(report["remaining"][meter])) == cap, f"{meter} balance")
    check(report["active_version"] == report["baseline_version"], "unexpected adoption")
    check(report["active"] == report["baseline"] and not report["publication"], "serving changed")


def evidence(report: Report) -> Report:
    account(report)
    result = {
        key: report[key]
        for key in (
            "status",
            "reason",
            "session_id",
            "plan_root",
            "goal_root",
            "policy_root",
            "outcome_root",
            "baseline_version",
            "active_version",
            "recommended_version",
            "recommended",
            "diff",
            "caps",
            "spent",
            "remaining",
            "first_hit_cost",
            "first_hit_round",
            "round_count",
            "target_met",
            "audit_supported",
            "checkpoint",
        )
    }
    result["receipts_reconciled"] = len(report["receipts"])
    if not report["recommended"]:
        check(not report["target_met"] and not report["audit"], "unqualified result")
        check(report["recommendation_current"] is None, "absent recommendation marked current")
        return result
    check(report["target_met"] and report["audit_supported"], "unsupported recommendation")
    check(report["recommended_version"] != report["active_version"], "unversioned change")
    independent = [
        row[stage]["cohort"]
        for row in report["rounds"]
        for stage in ("confirmation", "verification")
        if stage in row
    ] + [audit["result"]["cohort"] for audit in report["audits"]]
    check(len(set(independent)) == len(independent), "reused evidence")
    check(
        not {r["search"]["cohort"] for r in report["rounds"]}.intersection(independent),
        "development cases reused",
    )
    result["independent_cohorts"] = len(independent)
    result["audit_seals"] = [audit["result"]["seal"] for audit in report["audits"]]
    result["audit"] = {
        name: {
            key: metric[key]
            for key in (
                "n",
                "method",
                "unit",
                "role",
                "baseline",
                "candidate",
                "lower",
                "upper",
                "gain",
                "threshold",
                "relative",
                "feasible",
            )
        }
        for name, metric in report["audit"]["metrics"].items()
    }
    check(all(metric["feasible"] for metric in result["audit"].values()), "unsafe recommendation")
    return result


def scenario(module: Report, goal: str, name: str, **settings: bool) -> Report:
    """Plan in one process scope and reopen twice with independently constructed hosts."""
    request = Request(module[goal])
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp) / "profile"
        with Sessions(directory, module["registration"](**settings)) as service:
            plan = service.plan(request)
            check(not directory.exists(), "preview changed profile")
            if name == "missing_survey":
                refused = service.start(name, request)
                check(refused == plan and plan["status"] == "needs-information", "missing labels")
                check(plan["questions"] and not directory.exists(), "unsupported charge")
                return {"status": plan["status"], "questions": plan["questions"]}
            check(plan["ready"], f"{name} plan refused")
        request = replace(request, expected_plan=plan["root"])
        with Sessions(directory, module["registration"](**settings)) as service:
            report = service.start(name, request)
            check(report["plan_root"] == plan["root"], "plan substitution")
            result = evidence(report)
        with Sessions(directory, module["registration"](**settings)) as service:
            check(service.start(name, request) == report, "start replay changed the result")
            if name in {"accuracy", "combined"}:
                review(report, result)
                amount = 13 if name == "accuracy" else 0
                key = (name, report["checkpoint"], "decision-1", amount)
                new = service.resume(*key)
                check(service.resume(*key) == new, "replayed approval had an effect")
                check(new["spent"]["dollars"] == 83 + amount, "incorrect continuation cost")
                check(new["round_count"] == 8 + int(bool(amount)), "incorrect continuation work")
                check(new["recommended"] == report["recommended"], "lost milestone")
                check(new["audits"][:1] == report["audits"], "lost earlier independent audit")
                check(len(new["audits"]) == 1 + int(bool(amount)), "missing fresh audit")
                check(
                    new["status"] == ("completed" if amount else "cancelled"),
                    "decision did not close",
                )
                result["authorized_increment"] = amount
                result["after_decision"] = evidence(new)
                check(service.start(name, request) == new, "start bypassed decision")
        if name == "slow_tail":
            search = report["rounds"][0]["search"]["metrics"]
            check(
                search["satisfaction"]["gain"] > 0 and search["latency"]["upper"] < 0,
                "expected a tempting regression",
            )
            check(not report["recommended"] and not search["latency"]["feasible"], "p95 bypass")
            result["rejected_p95_ms"] = search["latency"]["candidate"]
        if name in {"support", "combined"}:
            metrics = result["audit"]
            sat, latency = metrics["satisfaction"], metrics["latency"]
            expected = (7, 16, 20) if name == "support" else (36, 41, 50)
            before, after, n = expected
            check(
                (sat["baseline"], sat["candidate"], sat["n"]) == (before / n, after / n, n),
                "survey census mismatch",
            )
            check(
                (latency["baseline"], latency["candidate"]) == (204, 169) and latency["lower"] >= 0,
                "latency regression",
            )
            if name == "support":
                check(
                    report["spent"]["dollars"] == 13
                    and report["recommended"] == {"dictionary_depth": 1},
                    "support result",
                )
        if goal == "GOAL":
            verify_rewrite(report, result, name == "overfit")
        return result


def review(report: Report, result: Report) -> None:
    check(
        report["status"] == "paused" and report["reason"] == "diminishing_returns",
        "plateau did not pause",
    )
    check(report["first_hit_cost"] == 10 and report["first_hit_round"] == 1, "target milestone")
    first = report["rounds"][0]["verification"]["metrics"]["accuracy"]
    last = result["audit"]["accuracy"]
    check(first["candidate"] == 44 / 50 and first["threshold"] == 44 / 50, "relative target")
    check((last["baseline"], last["candidate"], last["n"]) == (40 / 50, 45 / 50, 50), "accuracy")
    check(
        report["available"]["dollars"] == 0 and report["remaining"]["dollars"] == 17,
        "unapproved spending",
    )
    plateau = report["decision"]["plateau"]
    check(
        len(plateau["checks"]) == 2
        and all(c["upper"] < plateau["minimum"] for c in plateau["checks"]),
        "unsubstantiated pause",
    )
    forecast = report["forecast"]
    check(forecast["ceiling"] is None and forecast["calibration"] > 0, "unsupported ceiling")
    stop, more, costly = report["options"]
    check(
        stop["authorized"]
        and not stop["price"]
        and not more["authorized"]
        and more["funded"]
        and more["total_to_authorize"] == 13
        and more["price"] == 10
        and not costly["funded"],
        "unsafe continuation quote",
    )
    result["plateau"] = plateau
    result["forecast"] = {
        k: forecast[k] for k in ("lower", "upper", "increment", "calibration", "ceiling_message")
    }
    result["options"] = [
        {
            k: option[k]
            for k in ("price", "mandatory_cost", "total_to_authorize", "funded", "authorized")
        }
        for option in report["options"]
    ]


def verify_rewrite(report: Report, result: Report, negative: bool) -> None:
    proof = (report["rounds"][0]["search"] if negative else report["audit"])["evidence"]
    check(proof["domain"] == "all exact reals" and proof["certificate"], "unbound domain")
    result["proof"] = proof
    x = z3.Real("x")
    solver = z3.Solver()
    solver.set(timeout=2000)
    difference = (x + 1) ** 2 - (x * x + 2 * x + 1)
    if negative:
        check(
            proof["status"] == "counterexample"
            and proof["counterexample"]
            and not proof["procedure"]
            and not report["recommended"],
            "overfit accepted",
        )
        check(proof["matched"] == proof["checked"] == 9, "training fit")
        product = math.prod(x - i for i in range(-4, 5))
        solver.add(x == 5, difference + product != 0)
        check(solver.check() == z3.sat, "missing counterexample at five")
        result["counterexample_at_five"] = {"original": 36, "candidate": 36 + math.factorial(9)}
        return
    check(
        proof["status"] == "verified"
        and proof["procedure"]
        and proof["expression"] == "(x + 1)**2"
        and proof["operations"] == [4, 2],
        "unverified procedure",
    )
    solver.add(difference != 0)
    check(solver.check() == z3.unsat, "independent solver found a difference")
    check(
        proof["matched"] == proof["checked"] == 64
        and all(x * x + 2 * x + 1 == (x + 1) ** 2 for x in range(11, 75)),
        "failed new inputs",
    )
    check(proof["binary64"]["near_cancellation_matches"] is False, "missing rounding caveat")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args()
    support = runpy.run_path(str(EXAMPLES / "session_support.py"))
    math_example = runpy.run_path(str(EXAMPLES / "session_math.py"))
    results = {
        "scope": "Offline finite customer simulations and exact polynomial arithmetic",
        "support": scenario(support, "SUPPORT", "support"),
        "missing_survey": scenario(support, "SUPPORT", "missing_survey", surveys=False),
        "slow_tail": scenario(support, "SUPPORT", "slow_tail", slow_tail=True),
        "accuracy": scenario(support, "ACCURACY", "accuracy", accuracy=True),
        "combined": scenario(support, "COMBINED", "combined", combined=True),
        "quadratic": scenario(math_example, "GOAL", "quadratic"),
        "overfit": scenario(math_example, "GOAL", "overfit", negative_control=True),
    }
    if args.check:
        check(results == json.loads(args.check.read_text(encoding="utf-8")), "outcome drift")
        return
    text = json.dumps(results, sort_keys=True, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
