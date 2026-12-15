"""Inspect one matched Discovery diagnosis without generating a new hypothesis or ranking."""

from __future__ import annotations

from math import isclose

from ..discovery.diagnosis import Observation, Panel, Probe, _contrast, _panel, _root
from ..identity import digest
from ..sessions._account import meters, number
from ..sessions._trials import ARMS
from ..sessions.host import total
from ._native_records import _count
from .contracts import Document, require


def _close(left: float | None, right: float | None) -> bool:
    if left is None or right is None:
        return left is right
    return type(left) in (int, float) and isclose(left, right, rel_tol=1e-10, abs_tol=1e-14)


def _cost(row: Document, actions: dict[str, Document]) -> float:
    """Check a serial or parallel development invoice without counting the join twice."""
    key = row["search_action"]
    receipt = actions[key]
    data = receipt["result"]
    if "children" not in data:
        require(meters(row["quote"]) == meters(receipt["maximum"]), "Changed probe maximum")
        return number(receipt["actual"].get("dollars", 0))
    from ..discovery.parallel import _split

    children = [actions[f"{key}:{arm}"] for arm in ARMS]
    require(
        all(
            meters(child["maximum"]) == meters(part)
            for child, part in zip(children, _split(row["quote"]), strict=True)
        ),
        "Changed parallel probe maximum",
    )
    paid = total(*(child["actual"] for child in children)).get("dollars", 0)
    require(paid == data["child_cost"].get("dollars", 0), "Inconsistent parallel probe invoice")
    return number(paid)


def _matched(
    base: Panel,
    panel: Panel,
    row: Document,
    saved: Document,
    *,
    primary: str,
    census: bool,
    comparisons: int,
    cost: float,
) -> Document:
    """Recount only a matched contrast. No cluster discovery or recommendation is run."""
    # Recover the documented diagnostic restriction. Exact label access is
    # unknown for kinds that are intrinsically diagnostic and is never shown.
    probe = Probe(
        row["method"],
        tuple(saved["stages"]),
        saved["kind"],
        cost=cost,
        label_assisted=saved["diagnostic_only"],
    )
    check = _contrast(base, panel, probe, primary, census, comparisons)
    require(
        all(
            check[k] == saved[k]
            for k in (
                "measurement",
                "fixed",
                "broken",
                "diagnostic_only",
                "feasible",
                "protected_failures",
                "cost",
            )
        )
        and type(saved["gain"]) in (int, float)
        and saved["gain"] == check["gain"]
        and saved["intervals"].keys() == check["intervals"].keys()
        and all(
            _close(a, b)
            for k, values in check["intervals"].items()
            for a, b in zip(saved["intervals"][k], values, strict=True)
        ),
        "Probe differs from its measurement",
    )
    diagnostic = row.get("diagnostic") is True
    require(diagnostic or not probe.diagnostic_only, "Invalid diagnostic role")
    lower, upper = saved["intervals"][primary]
    return dict(
        round=_count(row["index"]) + 1,
        kind=probe.kind,
        diagnostic=diagnostic,
        gain=saved["gain"],
        lower=lower,
        upper=upper,
        fixed=check["fixed"],
        broken=check["broken"],
        feasible=check["feasible"],
        cost_dollars=cost,
    )


def diagnosis(account: Document, receipts: list[Document], limit: int) -> Document | None:
    """Use the last common development panel only. Never expose an individual case."""
    state = account["state"]
    report = state.get("diagnosis")
    if not report or state.get("discovery_schema") != 1:
        return None
    rows = state["rounds"]
    if report == {"status": "requires_distributional_contrast"}:
        if any("learning_withheld" in row for row in rows):
            return None
        require(
            any(
                r["stage"] == "search"
                and r["status"] == "settled"
                and "panel" in r["result"]
                and (trial := r["result"]["report"])["source"] == "development"
                and trial["metrics"][trial["primary"]]["aggregation"] == "p95"
                for r in receipts
            ),
            "Missing quantile comparison",
        )
        return dict(status="requires_distributional_contrast")
    measured = report["probes"]
    links = state["probes"]
    require(
        measured and links.keys() == measured.keys() and len(links) <= len(rows),
        "Missing probe records",
    )
    selected = [row for row in rows if links.get(row["method"]) == row["search_action"]]
    require(
        len(selected) == len(links) and {r["method"] for r in selected} == links.keys(),
        "Missing probe comparison",
    )
    if any("learning_withheld" in row for row in selected):
        return None
    actions = {r["action_id"]: r for r in receipts}
    primary = report["primary"]
    census = report["uncertainty"] == "finite census"
    require(
        census or report["uncertainty"] == "paired Student on independent group means",
        "Unsupported diagnostic method",
    )
    base: Panel = {}
    failures: set[str] = set()
    repaired: set[str] = set()
    probes = []
    recommended = None
    confounded = False
    for row in selected:
        name = row["method"]
        receipt = actions[row["search_action"]]
        data = receipt["result"]
        trial = data["report"]
        reference = data["panel"]["reference"]
        require(
            row["search_action"] == f"search:{row['index']}"
            and receipt["stage"] == "search"
            and receipt["status"] == "settled"
            and receipt["request"]["plan"] == account["binding"]
            and digest(receipt["request"]["configuration"]) == row["intent"]["candidate"]
            and trial["source"] == "development"
            and trial["look"] is None
            and trial["primary"] == primary
            and trial["cohort"] == row["distribution"]
            and digest([row["distribution"], reference]) == state["panel_root"],
            "Unmatched development evidence",
        )
        if not base:
            base = _panel([Observation.from_dict(item) for item in reference])
            failures = {k for k, item in base.items() if item.failure or item.protected}
            require(
                _root(base) == report["scope"]
                and len(base) == _count(report["cases"])
                and len({item.group for item in base.values()}) == _count(report["groups"])
                and len(failures) == _count(report["failures"])
                and sum(item.failure is None for item in base.values())
                == _count(report["unknown"]),
                "Inconsistent development baseline",
            )
        panel = _panel([Observation.from_dict(item) for item in data["panel"]["trial"]])
        result = _matched(
            base,
            panel,
            row,
            measured[name],
            primary=primary,
            census=census,
            comparisons=len(links) * len(next(iter(base.values())).scores),
            cost=_cost(row, actions),
        )
        if result["kind"] == "negative":
            confounded |= any(
                low is not None and high is not None and (low > 0 or high < 0)
                for low, high in measured[name]["intervals"].values()
            )
        if result["feasible"]:
            repaired.update(
                k for k in failures if panel[k].failure is False and not panel[k].protected
            )
        if name == report["recommended"]:
            require(
                result["feasible"] and result["lower"] is not None and result["lower"] > 0,
                "Ineligible diagnostic recommendation",
            )
            recommended = result
        probes.append(result)
    require(
        len(repaired) == _count(report["distinct_fixes"])
        and len(failures - repaired) == _count(report["unknown_loss"])
        and report["confounded"] is confounded
        and (report["recommended"] is None or (recommended and not confounded)),
        "Inconsistent diagnostic summary",
    )
    recent = probes[-limit:]
    if recommended and recommended not in recent:
        recent = [recommended, *recent[1:]]
    # A continuous score need not identify which cases failed. Do not
    # interpret absent failure labels as a perfect baseline.
    known = report["unknown"] == 0
    if not known:
        for item in recent:
            item.update(fixed=None, broken=None)
    return dict(
        status="confounded" if confounded else "matched",
        cases=len(base),
        groups=report["groups"],
        failures=len(failures) if known else None,
        distinct_fixes=len(repaired) if known else None,
        unknown_loss=len(failures - repaired) if known else None,
        uncertainty="census" if census else "paired",
        probe_count=len(probes),
        recommended_round=recommended["round"] if recommended else None,
        probes=recent,
    )
