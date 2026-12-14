"""Shareable decision records derived from session aggregates and settled invoices."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any

from ..identity import digest
from ..sessions.host import total
from .journal import charge

_PRIVATE = re.compile(
    r"prompt|instruction|secret|credential|^(?:evidence|observations)$|(?:^|_)(?:text|content|token|label|labels|raw|answer|answers|payload|features|rows|notes|metadata|reference_id|respondent)(?:_|$)",
    re.I,
)


_CONFIGS = {
    "dependencies",
    "config",
    "configuration",
    "proposal",
    "proposals",
    "baseline",
    "active",
    "recommended",
    "diff",
    "frontier",
    "space",
    "expanded",
    "extensions",
}


def _numeric(value: Any) -> bool:
    if isinstance(value, Mapping):
        return all(
            (k == "kind" and v in ("choice", "integer", "real")) or _numeric(v)
            for k, v in value.items()
        )
    if isinstance(value, (list, tuple)):
        return all(_numeric(v) for v in value)
    return type(value) in (int, float, bool, type(None))


def public(value: Any, role: str, *, local: bool = False) -> Any:
    """Redact before formatting. Only explicitly public registration data belongs here."""
    if isinstance(value, Mapping):
        output: dict[str, Any] = {}
        decision = {"parent", "candidate", "id"} <= value.keys() and isinstance(
            value.get("eligible"), (list, tuple)
        )
        for key, item in value.items():
            if role == "read" and key in ("checkpoint", "approval_id"):
                continue
            if _PRIVATE.search(key):
                # A sealed intent carries only an evidence digest. Its ID
                # must remain reproducible by the party reviewing the bill.
                sealed = (
                    decision
                    and key == "evidence"
                    and isinstance(item, str)
                    and re.fullmatch(r"[0-9a-f]{64}", item)
                )
                count = key in {"observations", "prompt_tokens", "prompt_calls"} and type(item) in (
                    int,
                    float,
                )
                if sealed or count:
                    output[key] = item
                continue
            if (
                key == "space"
                and {"plan", "contract", "risks", "checks", "alternatives"} <= value.keys()
                and isinstance(item, Mapping)
            ):
                # A scope review describes a public registered level. It has
                # no candidate material and must survive a remote round trip.
                from .invention import ChangeSpace

                level = ChangeSpace(**{k: v for k, v in item.items() if k != "schema"})
                if level.root != digest(item):
                    raise ValueError("unrecognized scope review")
                output[key] = level.to_dict()
            elif decision and key in ("predictions", "costs") and isinstance(item, Mapping):
                # These keys are public method names (e.g. "prompt-only").
                output[key] = {
                    name: public(estimate, role, local=local)
                    for name, estimate in item.items()
                    if name in value["eligible"]
                }
            elif (
                not local
                and key in _CONFIGS
                and isinstance(item, (Mapping, list, tuple))
                and not _numeric(item)
            ):
                # Proposed text and nested parameter objects may contain
                # confidential inputs even when the keys look innocuous.
                output[key] = {"root": digest(item)}
            else:
                output[key] = public(item, role, local=local)
        return output
    if isinstance(value, (list, tuple)):
        return [public(item, role, local=local) for item in value]
    return value


def decision_card(report: Mapping[str, Any]) -> dict[str, Any]:
    """Keep signed measurements, scale-adjusted gains, forecasts and unknowns separate."""
    receipts: dict[str, dict[str, Any]] = {}
    for row in report["receipts"]:
        if receipts.setdefault(row["action_id"], row) != row:
            raise ValueError("conflicting invoice")
    charges: dict[str, list[dict[str, float]]] = {}
    pending = []
    for key, row in receipts.items():
        stage = row["stage"]
        if row["status"] in ("settled", "failed"):
            charges.setdefault(stage, []).append(charge(row))
        elif row["status"] in ("reserved", "dispatched"):
            pending.append(key)
    by_stage = {stage: total(*bills) for stage, bills in charges.items()}
    spent = total(*(bill for bills in charges.values() for bill in bills))
    expected = report["spent"]
    if any(spent.get(k, 0) != expected.get(k, 0) for k in spent.keys() | expected.keys()):
        raise ValueError("receipt totals disagree")
    best = report["best"] or {}
    effects = {}
    for key, reading in best.get("metrics", {}).items():
        change = reading["candidate"] - reading["baseline"]
        gain = change if reading["direction"] == "maximize" else -change
        if not math.isclose(gain, reading["gain"], abs_tol=1e-12):
            raise ValueError("signed change disagrees with the registered outcome")
        effects[key] = {**reading, "change": change, "gain": gain}
    attempts = []
    for row in report["rounds"]:
        if row["qualified"]:
            continue
        stage = next(
            (key for key in ("verification", "confirmation", "search") if row.get(key)), None
        )
        measured = row.get(stage, {})
        attempts.append(
            {
                "method": row["method"],
                "stage": stage,
                "reason": measured.get("error")
                or measured.get("status")
                or "insufficient evidence",
                "protected_failures": [
                    key
                    for key, m in measured.get("metrics", {}).items()
                    if m["role"] == "constraint" and not m["feasible"]
                ],
            }
        )
    detail = report.get("discovery") or {}
    return {
        "evidence_class": "exploratory"
        if report["exploratory"]
        else "registered finite panel"
        if best.get("census")
        else "sampled independent groups"
        if best
        else "unconfirmed",
        "measured": effects,
        "subgroups": {k: m for k, m in effects.items() if m.get("subgroup") is not None},
        "milestone": {
            "met": report["target_met"],
            "first_round": report["first_hit_round"],
            "cost": report["first_hit_usage"],
        },
        "recommended_root": digest(report["recommended"])
        if report["recommended"] is not None
        else None,
        "rejected": attempts,
        "by_stage": by_stage,
        "spent": spent,
        "pending": pending,
        "diagnosis": detail.get("diagnosis") or {"status": "unknown"},
        "ceilings": detail.get("ceilings")
        or {"status": "unknown", "next": "Test a distinct strategy or review measurement power."},
        "outstanding": detail.get("questions", []),
        "hypothetical": {
            "forecast": report.get("forecast"),
            "continuations": report["options"],
            "actions": detail.get("next", []),
        },
    }


def explain(card: Mapping[str, Any]) -> str:
    lines = []
    if card["pending"]:
        lines.append("Reconcile pending operations before relying on the total charge.")
    lines.append(f"Evidence covers {card['evidence_class']}.")
    for row in card["rejected"]:
        names = ", ".join(row["protected_failures"])
        lines.append(
            f"{row['method']} did not qualify at {row['stage']} ({row['reason']})."
            + (f" Failed protections include {names}." if names else "")
        )
    for question in card["outstanding"]:
        lines.append(f"Question {question['id']} is {question['status']}.")
    diagnosis = card["diagnosis"]
    if diagnosis.get("recommended"):
        lines.append(f"The diagnostic comparison favors {diagnosis['recommended']}.")
    ceiling = card["ceilings"]
    if ceiling.get("status") in ("unknown", "insufficient_evidence"):
        lines.append("The performance ceiling remains unknown.")
    if ceiling.get("supported"):
        lines.append(f"Supported limits include {', '.join(ceiling['supported'])}.")
    if ceiling.get("unresolved"):
        lines.append(f"Unresolved limits include {', '.join(ceiling['unresolved'])}.")
    if ceiling.get("next_test"):
        lines.append(ceiling["next_test"])
    if card["hypothetical"]["actions"]:
        lines.append("The following prices and possible gains are estimates.")
    for option in card["hypothetical"]["actions"]:
        status = "funded" if option["funded"] else "unfunded"
        cost = ", ".join(f"{v:g} {k}" for k, v in option["cost"].items()) or "no incremental cost"
        if option.get("scope_plan") and option["funded"]:
            lines.append(
                f"{option['name']} is funded at {cost} including the final reserve. "
                "It requires explicit owner consent before execution."
            )
        else:
            lines.append(f"{option['name']} is {status} at {cost}.")
        if option.get("expected_gain") is not None:
            lines.append(f"Estimated gain is {option['expected_gain']:g} primary metric units.")
    return "\n".join(lines)
