"""Recompute the scorecard from protected observations without running any candidate."""

from __future__ import annotations

import math
from collections import Counter
from statistics import fmean

from librsi.identity import digest

from .evidence import Record, View, audit, exclude_demonstrations, paired, quality
from .measurements import (
    MEASUREMENT_VERSION,
    Rows,
    diagnostics,
    match,
    verify_observation,
    verify_training,
)
from .protocol import (
    DOMAINS,
    FAMILY,
    HORIZONS,
    PANELS,
    REGIMES,
    Design,
    assignment,
    freeze,
)
from .research import WHEEL

# At most 13 arms including the candidate, with one interaction and up to
# eight secondary endpoints in each primary stratum. No pooling after drift.
SECONDARY = FAMILY * 13 * 8
PRICE = 0.01


def _check_selection(design: Design, arm: View, panels: View) -> None:
    """Reconcile invoices preceding the selection seal against actual gate reports."""
    records = [r for r in arm["attempts"] if r["phase"] not in (*PANELS, "teardown")]
    before = records[1:-1]
    choice = arm["selection"]
    match(records[-1]["phase"], "selection")
    match(records[-1]["method"], arm["selected"])
    match(choice["root"], digest({k: v for k, v in choice.items() if k != "root"}))
    match(choice["invoices"], digest([r["receipt"] for r in records]))
    match(choice["prepared"], digest(arm["preparation"]))
    if any(r["seed"] != design.seeds[0] for r in before):
        raise ValueError("unauthorized evaluation seed")
    cursor = 0
    used: set[tuple[str, str]] = set()

    def billed(phase: str, method: str, expected: float, units: list[str]) -> None:
        nonlocal cursor
        actual = before[cursor : cursor + len(units)]
        if [(r["phase"], r["method"], r["entity"]) for r in actual] != [
            (phase, method, k) for k in units
        ]:
            raise ValueError("missing failure or extra scorer access")
        match(fmean(r["score"] for r in actual), float(expected))
        cursor += len(units)

    def gate(stage: str, report: View, candidate: str | None) -> None:
        nonlocal cursor
        entities = panels[stage]
        if stage in ("confirmation", "verification"):
            offset = entities.index(before[cursor]["entity"])
            if offset % 3 or (stage, entities[offset]) in used:
                raise ValueError("reused qualification batch")
            used.add((stage, entities[offset]))
            entities = entities[offset : offset + 3]
        billed(stage, "base", report["baseline"], entities)
        billed(stage, candidate or before[cursor]["method"], report["candidate"], entities)

    if "rounds" in choice:
        match(choice["spent"]["evaluations"], len(before))
        if not choice["rounds"] or len(choice["rounds"]) > 4 or choice["spent"]["dollars"]:
            raise ValueError("invalid session or paid provider")
        for trial in choice["rounds"]:
            method = trial["config"]["method"]
            gate("development", trial["search"], method)
            for phase in ("confirmation", "verification"):
                if phase in trial:
                    gate(phase, trial[phase], method)
        if choice["audit"]:
            gate("audit", choice["audit"], choice["candidate"])
        qualified = bool(choice["candidate"] and choice["audit"] and choice["audit"]["qualified"])
        match(choice["verified"], qualified)
        match(choice["declined"], not qualified)
        match(arm["selected"], choice["candidate"] if qualified else "base")
    else:
        # A canonical JSON object has sorted keys. The charged invocation order
        # recovers the preregistered deterministic tie break between equal scores.
        scores = choice["development"]
        order = []
        for _ in scores:
            option = before[cursor]["method"]
            billed("development", option, scores[option], panels["development"])
            order.append(option)
        if set(order) != scores.keys():
            raise ValueError("unmatched development tournament")
        match(arm["selected"], max(order, key=lambda k: scores[k]))
        billed("audit", arm["selected"], choice["audit_score"], panels["audit"])
    if len(before) != cursor:
        raise ValueError("extra evaluator access")


def _success(r: View, target: float) -> bool:
    if r["status"] != "ok" or r["score"] < target:
        return False
    generations = r["details"].get("generations")
    return generations is None or fmean(g["verified_target"] for g in generations) >= target


def _arm(design: Design, actor: View, rows: Rows, *, measurement_version: int) -> Record:
    setup = [r for r in actor["attempts"] if r["phase"] not in PANELS]
    seconds = sum(r["ns"] for r in setup) * 1e-9
    hits = [r for r in rows if _success(r, design.target)]
    amounts = {
        str(n): quality(rows, target=design.target, verified=True, setup=seconds, horizon=n)
        for n in HORIZONS
    }
    output = amounts[str(HORIZONS[0])].copy()
    output.pop("net")
    output.update(
        hit_count=len(hits),
        target_success=len(hits) / len(rows),
        censored=len(rows) - len(hits),
        # Full cost of a fresh investigation for each successful response.
        mean_hit_seconds=seconds + 1e-9 * fmean(r["ns"] for r in hits) if hits else None,
        # One reused deployment over this panel with every miss still billed.
        seconds_per_hit=(seconds + output["serving_seconds"]) / len(hits) if hits else None,
        net={n: r["net"] for n, r in amounts.items()},
        measures=diagnostics(design.domain, rows, measurement_version=measurement_version),
    )
    return output


def _adjust(rows: Rows, key: str, *, target: float = 0) -> list[Record]:
    def value(r: View) -> float:
        if key == "success":
            return float(_success(r, target))
        if key == "variable_net":
            return r["score"] - PRICE * r["ns"] * 1e-9
        if r["status"] != "ok":
            return 0.0
        index = 0 if key == "early" else -1
        return float(r["details"]["generations"][index]["quality"])

    return [dict(entity=r["entity"], seed=r["seed"], score=value(r)) for r in rows]


def _contrast(design: Design, left: Rows, right: Rows, setup: float, *, primary: bool) -> Record:
    effect = paired(left, right, margin=design.margin, comparisons=FAMILY if primary else SECONDARY)
    slope = paired(
        _adjust(left, "variable_net"),
        _adjust(right, "variable_net"),
        margin=0,
        comparisons=SECONDARY,
    )
    net = {}
    for n in HORIZONS:
        net[str(n)] = {k: slope[k] - PRICE * setup / n for k in ("mean", "lower", "upper")}
    # The setup is measured once. The conservative crossover holds conditional
    # on that invoice and on the independent task and t-interval assumptions.
    crossing = None
    if slope["lower"] > 0 and slope["lower"] < slope["upper"]:
        crossing = max(1, math.floor(PRICE * setup / slope["lower"]) + 1)
    responses = [_adjust(block, "success", target=design.target) for block in (left, right)]
    # These counts include every task-seed pair, even unsuccessful challengers.
    changes = Counter(a["score"] - b["score"] for a, b in zip(*responses, strict=True))
    report = dict(
        effect=effect,
        target_effect=paired(responses[0], responses[1], margin=0, comparisons=SECONDARY),
        new_hits=changes[1],
        lost_hits=changes[-1],
        protected_failures=sum(
            a["status"] != "ok" and b["status"] == "ok" for a, b in zip(left, right, strict=True)
        ),
        setup_delta_seconds=setup,
        marginal_net=slope,
        net=net,
        supported_crossover=crossing,
    )
    if design.domain == "self":
        for key in ("early", "late"):
            report[key] = paired(
                _adjust(left, key), _adjust(right, key), margin=design.margin, comparisons=SECONDARY
            )
    return report


def _panel(
    design: Design, actors: View, phase: str, entities: list[str], *, measurement_version: int
) -> Record:
    members = set(entities)
    rows = {
        k: [r for r in v["attempts"] if r["phase"] == phase and r["entity"] in members]
        for k, v in actors.items()
    }
    target, control = (
        ("learner", "adaptive") if design.domain == "self" else ("discovery", "expert")
    )
    table = {
        k: _arm(design, actors[k], r, measurement_version=measurement_version)
        for k, r in rows.items()
    }
    entry = "adaptive" if design.domain == "self" else "incumbent"
    for key, summary in table.items():
        summary["checkpoints"] = {
            "entry": {"quality": table[entry]["quality"], "additional_investigation_seconds": 0.0},
            "cap": {"quality": summary["quality"], "actual_seconds": actors[key]["ns"] * 1e-9},
        }
    contrasts = {
        k: _contrast(
            design,
            rows[target],
            rows[k],
            table[target]["setup_seconds"] - table[k]["setup_seconds"],
            primary=k == control,
        )
        for k in actors
        if k != target
    }
    result: Record = dict(
        n=len(members),
        unit=design.sampling_unit,
        target=target,
        control=control,
        arms=table,
        comparisons=contrasts,
        primary=contrasts[control]["effect"],
    )
    if design.domain == "retrieval":
        difference = []
        for a, b, c, d in zip(
            rows[target],
            rows["without_diagnosis"],
            rows["without_invention"],
            rows["without_diagnosis_invention"],
            strict=True,
        ):
            difference.append({**a, "score": a["score"] - b["score"] - c["score"] + d["score"]})
        result["interaction"] = paired(
            difference,
            [{**r, "score": 0} for r in difference],
            margin=design.margin,
            comparisons=SECONDARY,
        )
    return result


def _invoice(actor: View) -> Record:
    prep = actor["preparation"]
    selection = actor["selection"]
    counts = dict(Counter(r["phase"] for r in actor["attempts"]))
    result = dict(
        selected=actor["selected"],
        proposal=selection["candidate"],
        path=selection["path"],
        declined=selection["declined"],
        gate_verified=selection["verified"],
        qualification_failures=sum(
            not r["qualified"] for r in selection.get("rounds", []) if r["method"] != "probe"
        ),
        technical_failures=sum(r["status"] != "ok" for r in actor["attempts"]),
        total_seconds=actor["ns"] * 1e-9,
        operations=counts,
        preparation_seconds=actor["attempts"][0]["ns"] * 1e-9,
        history_trials=len(prep.get("history", [])),
        historical_seconds=1e-9 * sum(r["usage"]["elapsed_ns"] for r in prep.get("history", [])),
        fit_seconds=1e-9
        * (prep.get("fit_ns", 0) + sum(r["ns"] for r in prep.get("fits", {}).values())),
        build_seconds=1e-9 * sum(r["elapsed_ns"] for r in prep.get("builds", {}).values()),
        compile_seconds=1e-9 * prep.get("compile_ns", 0),
        bm25_index_seconds=1e-9 * prep.get("bm25_index_ns", 0),
        char_index_seconds=1e-9 * prep.get("character_index_ns", 0),
    )
    if "model" in prep:
        result.update(
            inference_calls=sum(r["details"].get("calls", 0) for r in actor["attempts"]),
            inference_tokens=sum(r["details"].get("tokens", 0) for r in actor["attempts"]),
        )
    return result


def _topics(raw: View, panels: View, stage: str) -> Record:
    headings = raw["topics"]
    known = {headings.get(k) for phase, keys in panels.items() if phase not in PANELS for k in keys}
    strata: dict[str, list[str]] = {"seen": [], "unseen": [], "unmapped": []}
    for key in panels[stage]:
        topic = headings.get(key)
        group = "unmapped" if topic is None else "seen" if topic in known else "unseen"
        strata[group].append(key)
    result = {}
    for group, keys in strata.items():
        measures = {}
        for name, arm in raw["arms"].items():
            rows = [r for r in arm["attempts"] if r["phase"] == stage and r["entity"] in keys]
            if rows:
                measures[name] = dict(
                    ndcg_10=fmean(r["score"] for r in rows),
                    recall_10=fmean(r["details"].get("recall", 0) for r in rows),
                    no_hits=sum(r["details"].get("no_hit", True) for r in rows),
                )
        result[group] = dict(
            n=len(keys),
            headings=sorted({headings[k] for k in keys if k in headings}),
            arms=measures,
        )
    return result


def score(raw: View, study: View, jobs: View) -> Record:
    """Validate access, accounting and panel identity before looking at effects."""
    version = raw.get("measurement_version", 1)
    if type(version) is not int or version not in (1, MEASUREMENT_VERSION):
        raise ValueError("unsupported discovery measurement version")
    name = raw["domain"]
    design = DOMAINS[name]
    panels = assignment(design, raw["strata"], study["seed"])
    bound = freeze(design, panels, seed=study["seed"], inputs=raw["inputs"])
    match(bound["root"], study["root"])
    match(raw["study"], study["root"])
    exclusions = exclude_demonstrations(raw.get("demonstrations", ()), panels)
    actors = raw["arms"]
    if set(actors) != set(design.arms):
        raise ValueError("missing comparator or extra arm")
    held = [(phase, k, s) for phase in PANELS for k in panels[phase] for s in design.seeds]
    for arm, actor in actors.items():
        match(arm, actor["name"])
        audit(actor, panels, design.seeds, require_origin=version >= 2)
        _check_selection(design, actor, panels)
        verify_training(name, actor, panels["training"], raw["strata"])
        if name == "self":
            match(actor["preparation"]["isolated"], True)
        match(actor["attempts"][-1]["phase"], "teardown")
        if arm == "prior":
            match(actor["preparation"]["wheel"], WHEEL)
        if [
            (r["phase"], r["entity"], r["seed"]) for r in actor["attempts"] if r["phase"] in PANELS
        ] != held:
            raise ValueError("missing or unordered observation")
        for row in actor["attempts"]:
            verify_observation(name, row, jobs)
            if name == "self" and row["details"].get("regime"):
                i = panels[row["phase"]].index(row["entity"])
                match(row["details"]["regime"], REGIMES[i % len(REGIMES)])
    match(raw["locked"], digest({k: v["selection"]["root"] for k, v in actors.items()}))
    phases = {}
    for stage in PANELS:
        keys = panels[stage]
        phases[stage] = (
            {
                k: _panel(
                    design, actors, stage, keys[i :: len(REGIMES)], measurement_version=version
                )
                for i, k in enumerate(REGIMES)
            }
            if name == "self"
            else {"all": _panel(design, actors, stage, keys, measurement_version=version)}
        )
        if name == "retrieval":
            phases[stage]["all"]["topics"] = _topics(raw, panels, stage)
    return dict(
        status="completed",
        reason=None,
        evidence="fresh-local-model" if name == "llm" else "offline",
        attempts=sum(a["calls"] for a in actors.values()),
        panels=phases,
        invoices={k: _invoice(v) for k, v in actors.items()},
        exclusions=exclusions,
        study=study["root"],
        locked=raw["locked"],
    )
