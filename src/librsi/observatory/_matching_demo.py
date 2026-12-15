"""Show how the existing Discovery controller follows matched development evidence."""

from __future__ import annotations

from ..identity import digest
from ..sessions import Request, Sessions
from ._demo_session import interrupted
from ._matching import CAP, CASES, PROBES, QUOTE, TARGET, Catalog
from .contracts import Context, Costs, Demo, Document, Outcome, require
from .native import Native

_MIXES = {
    "aliases": ("Supplier codes", "Most missing prices involve supplier codes."),
    "format": ("Formatting", "Most missing prices involve spaces or letter case."),
    "unreadable": ("Damaged codes", "Some identifiers have lost characters."),
    "shift": ("Changed mix", "Repeat the first batch with a different closing panel."),
}
_METHODS = {"aliases": "Supplier index", "normalize": "Format cleanup", "none": "No new trial"}
_KEY = "matching"


def _read(
    ctx: Context, mix: str, catalog: Catalog, plan: Document, session: Sessions, report: Document
) -> Document:
    bill = session.replay(_KEY)["invoice"]
    reader = Native(ctx.workdir / mix)
    [item] = reader.view()["journals"]
    decision = reader.read(item["id"])["events"][-1]["evidence"]["decision"]
    spent = bill["spent"]
    require(
        bill["complete"]
        and spent == decision["invoice"]["spent"]
        and spent["evaluations"] == catalog.evaluations
        and report["active"] == report["baseline"],
        "Inconsistent session bill or unauthorized application",
    )
    diagnosis = report["discovery"]["diagnosis"]
    rows = report["rounds"]
    diagnostics = {row["method"]: row["search"] for row in rows if row["diagnostic"]}
    _, receipts = session.store.snapshot(_KEY)
    actions = {row["search_action"] for row in rows if row["diagnostic"]}
    charges = [r["actual"] for r in receipts if r["action_id"] in actions]
    require(
        diagnostics.keys() == set(PROBES.values())
        and not diagnosis["confounded"]
        and charges == [{"evaluations": 2 * CASES}] * len(PROBES),
        "No matched development comparison",
    )
    probes: Document = {}
    baseline = diagnostics["preview"]["metrics"]["correct"]["baseline_numerator"]
    for method, probe in PROBES.items():
        signal = diagnosis["probes"][probe]
        score = diagnostics[probe]["metrics"]["correct"]
        require(
            score["baseline_numerator"] == baseline
            and score["denominator"] == CASES
            and score["numerator"] == baseline + signal["fixed"] - signal["broken"]
            and signal["gain"] == (score["numerator"] - baseline) / CASES,
            "Diagnosis disagrees with the comparison",
        )
        probes[method] = dict(gain=signal["gain"], correct=score["numerator"])

    trials = [r["method"] for r in rows if not r["diagnostic"]]
    require(len(trials) <= 1, "Unexpected additional trial")
    method = trials[0] if trials else "none"
    audit = catalog.check_audit(method)
    if audit:
        closing = report["audit"]["metrics"]["correct"]
        require(
            (audit["baseline"], audit["correct"], audit["cases"], audit["supported"])
            == (
                closing["baseline_numerator"],
                closing["numerator"],
                closing["denominator"],
                decision["audit_supported"],
            ),
            "Recount differs from the recorded closing audit",
        )
    else:
        require(report["audit"] is None, "No individual outcomes for the reported audit")

    spec = session.host.discovery
    assert spec is not None
    acquired = [row for row in receipts if row["stage"] == "acquisition"]
    if method == "aliases":
        [receipt] = acquired
        require(
            spec.inquiries[method].usable(receipt, 2, operational=True)
            and receipt["result"]["reference"] == catalog.index,
            "The supplier table was unavailable",
        )
    else:
        require(not acquired, "The host acquired an unused table")
    return dict(
        mix=mix,
        method=method,
        probes=probes,
        probe_evaluations=sum(r["evaluations"] for r in charges),
        baseline_correct=baseline,
        cases=CASES,
        audit=audit,
        decision=decision,
        adopted=False,
        evaluations=catalog.evaluations,
        scenario_usd=spent.get("dollars", 0),
        acquisition=dict(checked=True, entries=catalog.index_size) if acquired else None,
        provenance=dict(
            plan=plan["root"],
            menu=digest(spec.to_dict()),
            invoice=bill["root"],
            development=catalog.cohorts.development.root,
            closing=catalog.cohorts.audits[0].root,
        ),
    )


def _investigate(ctx: Context, mix: str, previous: Costs) -> Document:
    catalog = Catalog(mix, ctx.checkpoint)
    # Fixed simulation clock for the local inquiry's validity and retention.
    with Sessions(ctx.workdir / mix, catalog.registration(), clock=lambda: 2) as session:
        plan = session.plan(Request())
        require(plan["ready"] and not catalog.evaluations, "Invalid preview")
        try:
            report = session.start(_KEY, Request(expected_plan=plan["root"]))
            return _read(ctx, mix, catalog, plan, session, report)
        except BaseException:
            interrupted(ctx, session, _KEY, _MIXES[mix][0], previous)
            raise


def _publish(ctx: Context, row: Document, usage: Costs) -> None:
    name = _MIXES[row["mix"]][0]
    method, audit = row["method"], row["audit"]
    probes = row["probes"]
    base, size = row["baseline_correct"], row["cases"]
    ctx.emit(
        "experiment",
        f"{name} · Two tests on the same {size} invoice lines",
        f"Exact codes priced {base} lines correctly. The supplier preview priced "
        f"{probes['aliases']['correct']} and formatting cleanup priced "
        f"{probes['normalize']['correct']}. The two tests used {row['probe_evaluations']} "
        "lookups including both baselines and cost no scenario dollars. Neither can "
        "qualify a change.",
        source="Discovery · matched development probes",
        evidence=dict(probes=probes, baseline_correct=base, evaluations=row["probe_evaluations"]),
        limitation="Reported after the session. Cumulative usage includes any follow-up trial.",
        usage=usage,
    )
    if method == "none":
        detail = (
            "Neither test improved the original lookup. The host offered no further "
            "method. Discovery exhausted the menu without opening the closing panel."
        )
    else:
        detail = (
            f"The larger measured gain favored a local table of {row['acquisition']['entries']} "
            f"aliases. It translates codes into catalog IDs, with no prices or answers. "
            f"The simulated charge was ${row['scenario_usd']:g}."
            if method == "aliases"
            else "The larger measured gain favored uppercasing codes and replacing spaces with "
            "hyphens. The full supplier table remained unused."
        )
        if audit:
            detail += (
                f" Closing check against the original invoices found {audit['correct']} of {size} "
                f"correct prices versus {audit['baseline']} before."
            )
            if not audit["supported"]:
                detail += " The change failed the closing target despite earlier qualification."
    supported = bool(audit and audit["supported"] and row["decision"]["target_met"])
    ctx.emit(
        "finding",
        f"{name} · {_METHODS[method]}",
        detail,
        source="Sessions.replay · Discovery · invoice recount",
        evidence=row,
        usage=usage,
        disposition="audit-supported" if supported else "hold",
        sample=dict(
            label=name,
            metric=f"Extra correct prices on {size} closing orders",
            value=audit["correct"] - audit["baseline"],
            unit="orders",
            phase="qualification",
            direction="max",
        )
        if audit
        else None,
        limitation="Generated invoices. The entire batch invoice is included in cumulative usage.",
        next_step="Check other order mixes before authorizing any change."
        if supported
        else "Keep exact lookup and review unsupported code formats.",
    )


def run(ctx: Context) -> Outcome:
    usage = dict.fromkeys(DEMO.limits, 0.0)
    ctx.emit(
        "plan",
        "Which missing prices can we recover?",
        "Test a supplier code preview and a formatting rule. Offer only improvements. "
        f"Require at least {100 * TARGET:g} percentage points of gain on fresh invoices. "
        "The controller ranks the offers. The host requires the closing check too.",
        source="DiscoverySpec · four sessions",
        evidence=dict(target=TARGET, cases=CASES, simulated_quote=QUOTE, model_calls=0),
        limitation="Same registered methods throughout. Each session has a separate budget.",
    )
    results: Document = {}
    for mix, (name, setup) in _MIXES.items():
        ctx.emit("stage", f"Start batch · {name}", setup, source="Generated catalog", usage=usage)
        row = _investigate(ctx, mix, usage)
        for meter in ("evaluations", "scenario_usd"):
            usage[meter] += row[meter]
        _publish(ctx, row, usage)
        results[mix] = {k: v for k, v in row.items() if k not in ("decision", "provenance")}
    audited = [r["audit"] for r in results.values() if r["audit"]]
    supported = sum(a["supported"] for a in audited)
    skipped = len(results) - len(audited)
    return Outcome(
        title="The right lookup depends on the input",
        summary=f"{supported} of {len(results)} batches passed the closing target. "
        f"{skipped} had no closing trial. The original rule remains active.",
        decision="hold",
        baseline="Exact catalog codes",
        observed=f"{usage['evaluations']:g} price lookups across {len(results)} sessions",
        verified=f"{supported} of {len(audited)} closing comparisons supported their targets",
        approved="Evaluation only",
        active="Exact catalog codes",
        source="Sessions · Discovery · generated invoices",
        evidence=dict(runs=results, adopted=False),
        usage=usage,
        limitation="These finite batches share a generated catalog. Scenario dollars are simulated.",
        next_step="Investigate a combined method on a fresh mix before changing the application.",
    )


DEMO = Demo(
    key=_KEY,
    title="Recover unmatched catalog entries",
    summary="Watch two probes change the next experiment, then see a final check reverse a gain.",
    capability="Autonomous discovery",
    objective="Recover correct prices on at least 30 percentage points more invoice lines.",
    method="Measure two possible causes, rank eligible remedies and recount withheld prices.",
    constraints=("Local generated invoices", "Simulated prices", "No deployment"),
    limits=dict(
        evaluations=CAP * len(_MIXES), scenario_usd=QUOTE * len(_MIXES), cost_usd=0, model_calls=0
    ),
    workload="Four batches of generated catalog codes. No external services or model.",
    run=run,
)
