"""Reprice archived cache trials. No application, model or selector is run."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from importlib.resources import files

from .contracts import Context, Demo, Document, Outcome, require

_PIN = "61fe811b0980e29385af1917a32b27a6e22f9c27c84b022cd79a2d4e76d5cc29"
_DIRECT = ("expert", "leader", "pair", "cover", "nearest", "neighbors", "neighbors3")
_ARMS = ("recursive", "original", "reinvest", *_DIRECT)
_ZERO = dict(evaluations=0, model_calls=0, tokens=0, cost_usd=0)
# Integer billionths of a hit preserve nanosecond prices until display.
_HIT = 10**9
_CHECK = _HIT // 8
_REVISION = _HIT // 1000
_MARGIN = _HIT // 4
_REGIMES = ("ordinary", "shifted")


def _load() -> Document:
    resource = files("librsi.observatory").joinpath("static", "reuse.json")
    with resource.open("rb") as handle:
        raw = handle.read(32_769)
    require(hashlib.sha256(raw).hexdigest() == _PIN, "Changed cache study statistics")
    data: Document = json.loads(raw)
    require(
        data["schema"] == "librsi.cache-streams/v1"
        and tuple(data["arms"]) == _ARMS
        and len(data["streams"]) == 24,
        "Unsupported cache study",
    )
    return data


def _training(plan: Document, stream: Document) -> tuple[int, int]:
    calls = plan["training"] + plan["qualification"] + plan["confirmation"]
    cost = calls * _CHECK + plan["proposals"] * _REVISION + 8 * stream["clocks_ns"]["recursive"][0]
    return calls, cost


def _history(data: Document) -> Document:
    streams = data["streams"]
    plan = data["per_stream"]
    accepted = declined_calls = declined_cost = total_cost = total_calls = 0
    for stream in streams:
        calls, cost = _training(plan, stream)
        total_calls += calls
        total_cost += cost
        if min(stream["panels"]) > 0:
            accepted += 1
        else:
            declined_calls += calls
            declined_cost += cost
            for regime in _REGIMES:
                require(
                    stream[regime][0] == stream[regime][1],
                    "A declined strategy changed the fallback",
                )
    return dict(
        streams=len(streams),
        jobs=len(streams) * plan["jobs"],
        adopted=accepted,
        declined=len(streams) - accepted,
        setup_calls=total_calls,
        proposal_attempts=plan["proposals"] * len(streams),
        declined_setup_calls=declined_calls,
        declined_proposals=plan["proposals"] * (len(streams) - accepted),
        setup_points=total_cost / _HIT,
        declined_setup_points=declined_cost / _HIT,
    )


def _assess(ctx: Context, data: Document, regime: str) -> Document:
    from ..reuse import ReuseOutcome, assess_reuse

    ctx.checkpoint()
    plan = data["per_stream"]
    horizon = plan["jobs"]
    scope = f"cache-streams/v1/{regime}"
    totals: dict[str, Counter[str]] = {name: Counter() for name in _ARMS}
    roster = {}
    receipts = []
    for index, stream in enumerate(data["streams"]):
        ctx.checkpoint()
        # The matched observation is the entire stream. No per-job gain
        # can be inferred from this sum. Never invent a per-job allocation.
        key = f"stream-{index}"
        block = f"batch-{index}"
        roster[key] = (block,)
        for arm, row in zip(_ARMS, stream[regime], strict=True):
            probes, gain, switches, restores, losses, cpu, adverse = row
            setup = _training(plan, stream)[0] if arm == "recursive" else 0
            proposals = plan["proposals"] if arm == "recursive" else 0
            clock = stream["clocks_ns"].get("pair" if arm == "leader" else arm, [0, 0])
            cpu += clock[0]
            adverse += max(clock)
            # A switch buys a reference check. A tie or loss restores LRU.
            review = (_HIT // 16) * (switches + restores) + _CHECK * switches
            other = review + proposals * _REVISION
            calls = setup + probes
            units = calls * _CHECK + other
            nominal = units + 8 * cpu
            stress = 3 * units + 24 * adverse
            receipts.append(
                ReuseOutcome(
                    scope=scope,
                    stream=key,
                    arm=arm,
                    changes={block: gain * _HIT},
                    evaluations=calls,
                    setup=setup,
                    other_cost=other + 8 * cpu,
                    stress_cost=stress - nominal,
                    job_evaluations={block: probes} if arm in _DIRECT else None,
                )
            )
            totals[arm].update(
                switches=switches, restorations=restores, first_losses=losses, cpu_ns=cpu
            )
    ctx.checkpoint()
    scale = horizon * _HIT
    result = assess_reuse(
        receipts,
        scope=scope,
        assignments=roster,
        price=_CHECK,
        direct_controls=_DIRECT,
        settings=4,
        alpha=0.05,
        minimum_net=horizon * _MARGIN,
        include_accounting=True,
    )
    # Preserve the original 80-comparison allocation, including the separate
    # ungated question outside this demonstration. Display effects per job.
    effects = {}
    for arm, effect in result.effects.items():
        contrasts = {}
        for scenario, row in (("nominal", effect), ("stress", effect["stress_effect"])):
            contrasts[scenario] = {
                **{k: row[k] / scale for k in ("mean", "lower", "upper")},
                **{k: row[k] for k in ("wins", "ties", "losses", "n")},
            }
        effects[arm] = contrasts
    jobs = horizon * len(roster)
    # Native billing treats one whole stream as a paired unit. Convert
    # hit-equivalent nanounits per stream to points per actual job here.
    account = result.accounting
    if account is None:
        raise ValueError("Missing pilot accounting")
    arms = {}
    for arm, counted in totals.items():
        bill = account["arms"][arm]
        arms[arm] = dict(
            **counted,
            setup=bill["setup"],
            calls=bill["evaluations"],
            gross=bill["gross"] / scale,
            cost=bill["cost"] / scale,
            stress_cost=bill["stress_cost"] / scale,
            net=bill["net"] / scale,
            stress=bill["stress_net"] / scale,
        )
    free = account["zero_cost"]
    return dict(
        regime=regime,
        jobs=jobs,
        independent_streams=len(roster),
        archive_root=data["source"]["original_roots"][regime],
        aggregate_root=result.evidence_root,
        minimum_net_per_job=_MARGIN / _HIT,
        arms=arms,
        zero_cost=dict(
            evidence_root=free["evidence_root"],
            upper={k: amount / scale for k, amount in free["upper"].items()},
            blockers=list(free["blockers"]),
        ),
        contrasts=effects,
        reasons=list(result.reasons),
    )


def _point(label: str, value: float, phase: str) -> Document:
    return dict(
        label=label,
        metric="Learned search minus alternative",
        unit="points/job",
        phase=phase,
        direction="max",
        value=value,
    )


def _estimate(effect: Document) -> str:
    return f"{effect['mean']:+.2f} points per job, adjusted interval [{effect['lower']:+.2f}, {effect['upper']:+.2f}]"


def run(ctx: Context) -> Outcome:
    ctx.checkpoint()
    data = _load()
    history = _history(data)
    used = dict(_ZERO, assessments=0)
    ctx.emit(
        "plan",
        "Recalculate an archived cache comparison",
        f"The original study measured {history['jobs']:,} generated jobs in {history['streams']} "
        "independent histories. Each job tried cache policies on earlier reads. Each extra hit "
        "on later reads earns one point. This run only recomputes comparisons from recorded totals.",
        source="Archived cache study",
        usage=used,
        disposition="archived",
        evidence=dict(
            projection_sha256=_PIN,
            **data["source"],
            per_stream=data["per_stream"],
            points=dict(
                hit=1,
                check=_CHECK / _HIT,
                proposal=_REVISION / _HIT,
                switch=1 / 16,
                monitor=_CHECK / _HIT,
                restore=1 / 16,
                cpu_second=8,
                stress_multiple=3,
                minimum_advantage=_MARGIN / _HIT,
            ),
            stress_clock="Larger of CPU and elapsed time at each step",
        ),
        limitation="Generated workloads, illustrative prices and recorded clocks. No new measurements.",
        next_step="Include the cost of proposals that never passed both checks.",
    )
    ctx.emit(
        "stage",
        f"{history['adopted']} histories used the learned strategy",
        f"Each history tested {data['per_stream']['proposals']} ways to choose two probes from "
        f"past results and recent reads. {history['declined']} histories "
        f"kept ordinary search after a failed check. Those attempts still cost "
        f"{history['declined_setup_calls']} evaluations and {history['declined_setup_points']:.2f} points, "
        "including proposal scoring and CPU.",
        source="Archived qualification and confirmation",
        disposition="archived",
        usage=used,
        evidence=history,
        next_step="Compare with spending the entire setup budget on one more ordinary probe per job.",
    )
    results = {}
    for regime in _REGIMES:
        study = _assess(ctx, data, regime)
        results[regime] = study
        used = dict(_ZERO, assessments=len(results))
        changed = regime == "shifted"
        controls = study["contrasts"]
        arms = study["arms"]
        proposed = arms["recursive"]
        title = "After traffic changed" if changed else "With similar traffic"
        ctx.emit(
            "stage",
            f"{title}, the learned approach netted {proposed['net']:.2f} points per job",
            f"Gross gain over least-recently-used eviction was {proposed['gross']:.2f}. "
            f"Setup, search, monitoring, reversals and CPU cost {proposed['cost']:.2f} per job. "
            f"Restoring the original policy after a first-window tie or loss affected "
            f"{proposed['restorations']:,} of {proposed['switches']:,} switches.",
            source="assess_reuse",
            usage=used,
            evidence=study,
            disposition="recomputed",
            limitation="Both traffic scenarios use the same archived tuning decisions.",
        )
        reinvest = controls["reinvest"]["nominal"]
        require(reinvest["lower"] > study["minimum_net_per_job"], "Reinvestment result changed")
        ctx.emit(
            "finding",
            "The learned strategy beat three ordinary probes per job",
            f"Both approaches used {proposed['calls']:,} archived evaluations. "
            f"The advantage of learning to choose two probes was {_estimate(reinvest)}.",
            source="assess_reuse",
            usage=used,
            disposition="recomputed",
            sample=_point(
                "Shift vs three probes" if changed else "Vs three probes",
                reinvest["mean"],
                "monitor" if changed else "candidate",
            ),
            evidence=dict(control="reinvest", regime=regime, **controls["reinvest"]),
            next_step="Check a simpler rule with the same historical scores.",
        )
        rival = "leader" if changed else "cover"
        comparison = controls[rival]["nominal"]
        require(
            study["reasons"]
            and comparison["mean"] < 0
            and (comparison["upper"] < 0 if changed else comparison["upper"] > 0),
            "The historical control comparison changed",
        )
        ctx.emit(
            "finding",
            "One remembered choice won after the shift"
            if changed
            else "The cheaper pair led on average, with an uncertain margin",
            (
                "Try only the best historical policy. "
                if changed
                else "Try the historical leader, then the option that added most to it. "
            )
            + f"That rule used {arms[rival]['calls']:,} evaluations. Learned search minus this rule "
            f"was {_estimate(comparison)}.",
            source="assess_reuse",
            usage=used,
            disposition="hold",
            sample=_point(
                "Shift vs one choice" if changed else "Vs remembered pair",
                comparison["mean"],
                "monitor" if changed else "qualification",
            ),
            evidence=dict(control=rival, regime=regime, **controls[rival]),
            limitation="The direct rule received existing history free of acquisition charges.",
        )
    shifted = results["shifted"]
    leader = shifted["contrasts"]["leader"]
    return Outcome(
        title="Keep the existing search policy",
        summary=f"Learning beat extra adaptive probes. Under changed traffic, one remembered choice "
        f"earned {-leader['nominal']['mean']:.2f} more points per job than learning. "
        "Neither scenario cleared the required 0.25 points per job against every alternative.",
        decision="hold",
        baseline="Ordinary adaptive search with two probes",
        observed=f"{history['setup_calls']:,} archived setup evaluations, including declined attempts.",
        verified="Recomputed paired bounds at the original and stressed prices from 24 archived histories.",
        approved="No deployment or new experiments",
        active="No live change. The simulation restored least-recently-used eviction on a tie or loss.",
        limitation="One cache simulator. Benefits elsewhere require independent replication.",
        next_step="Compare with the best cheap history rule on fresh host traffic before changing search.",
        source="assess_reuse",
        usage=used,
        evidence=dict(
            projection_sha256=_PIN,
            archived_observations=True,
            accounting=history,
            assessments={k: r["aggregate_root"] for k, r in results.items()},
            blocked_by={k: r["reasons"] for k, r in results.items()},
            shifted_vs_leader=leader,
            shifted_restorations=shifted["arms"]["recursive"]["restorations"],
        ),
    )


DEMO = Demo(
    key="reuse",
    title="Did learning how to search pay?",
    capability="Comparative effectiveness",
    summary="Reprice an archived cache study and see when one remembered choice beat a learned search.",
    objective="Check whether learning to choose experiments earned more than using past results directly.",
    method="Recalculate paired net gains from archived stream totals at two price levels.",
    constraints=("Archived observations", "No new cache trials", "No deployment"),
    limits={**_ZERO, "assessments": 2},
    workload="Archived cold-cache simulations with ordinary and changed traffic",
    run=run,
)
