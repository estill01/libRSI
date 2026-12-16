"""Replay the v1 metered inference controls with the installed libRSI package.

All requests, labels, prices and permissions are synthetic. No external calls.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from librsi.discovery import Action, DiscoverySpec
from librsi.discovery.knowledge import Catalog
from librsi.exchange import Observation, Profile, Registry, Source, Workload
from librsi.exchange.contracts import decode
from librsi.exchange.contributions import Contribution
from librsi.exchange.portable import (
    Fact,
    Knowledge,
    Publication,
    Receipt,
    counterexample,
    replay,
    scoped,
)
from librsi.exchange.recipient import Agent, Candidate, Grant, Impact, Policy
from librsi.identity import digest
from librsi.intelligence.selection import Offer, Selection, choose
from librsi.intelligence.understanding import capture, review
from librsi.resources import Budget, Ledger
from librsi.sessions import Case, Cohort, Cohorts, Criterion, Goal, Host, Metric, Route, Scope

type Row = dict[str, Any]

VECTORS_SHA256 = "07ec23f31208d36206f8f487bead11fa4bfc85fe1338f0bc9e404127e5c2b526"
PUBLICATION_SHA256 = "554b18a958185db420505b881ac632d66c4a12976584f24559557e4cf32f9513"


def _check(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _fixture(name: str, expected: str) -> Row:
    raw = Path(__file__).with_name(name).read_bytes().replace(b"\r\n", b"\n")
    _check(hashlib.sha256(raw).hexdigest() == expected, f"Changed fixture {name}")
    return decode(raw)


_VECTORS = _fixture("vectors-v1.json", VECTORS_SHA256)
NOW = 1_800_000_000
MICRO = 1_000_000
GROUPS = 64
PAIR_COST = 1_000
OVERHEAD = 100
EXPIRES = NOW + 3600
METRIC = Metric(
    "fees",
    "microUSD",
    "minimize",
    "Sum of metered fees per batch",
    "1000 requests and 500 to 750 forwarded",
    "meter-v1",
    "direct",
    bounds=(9000, 12000),
)
WORKLOAD = Workload.from_metric(
    METRIC,
    family="inference",
    baseline="direct",
    dependencies={"tariff": "linear-v1", "rubric": "exact-v1"},
    features={"batch": 1000, "floor": 950},
)


def claim() -> scoped.Claim:
    return scoped.Claim.from_dict(_VECTORS["claim"])


def mapping(name: str = "source") -> scoped.Mapping:
    return scoped.Mapping.from_dict(_VECTORS["cases"][name]["mapping"])


def graph() -> Knowledge:
    return Knowledge.from_dict(_VECTORS["graph"])


def facts(name: str = "source") -> dict[str, Fact]:
    return {key: Fact.from_dict(row) for key, row in _VECTORS["cases"][name]["facts"].items()}


def check_vectors() -> dict[str, str]:
    """Replay every independent pair of documents, including failures."""
    _check(_VECTORS["schema"] == "librsi.metered.v1" and _VECTORS["now"] == NOW, "Version")
    rule, standalone = claim(), graph()
    _check(standalone.package is None, "Standalone graph cannot name a release")
    outcomes = {}
    for name, case in _VECTORS["cases"].items():
        observations, local = mapping(name), facts(name)
        expected = case["expected"]
        result = review(rule, observations, expected_root=_VECTORS["claim_id"], now=NOW)
        scoped_result = result.receipt
        if not isinstance(scoped_result, scoped.Evaluation):
            raise TypeError("Expected a scoped result")
        target = expected["scoped"]
        _check(
            result.verdict == target["review"]
            and scoped_result.id == target["evaluation_id"]
            and scoped.replay(rule, observations, target["evaluation"])
            and not scoped_result.authorized
            and scoped_result.effectiveness == scoped_result.benefit == "unmeasured",
            f"Scoped replay failed for {name}",
        )
        screen = review(standalone, local, expected_root=_VECTORS["graph_root"], now=NOW)
        receipt = screen.receipt
        if not isinstance(receipt, Receipt):
            raise TypeError("Expected a graph receipt")
        target = expected["graph"]
        values = {f.id: f.value for f in receipt.findings}
        _check(
            screen.verdict == target["review"]
            and receipt.root == target["receipt_root"]
            and receipt.verdict == target["verdict"]
            and dict(receipt.issues) == target["issues"]
            and values == target["values"]
            and replay(standalone, local, receipt.to_dict(), now=NOW),
            f"Graph replay failed for {name}",
        )
        if values["reduction"] is not None:
            trace = {item.id: item.value for item in scoped_result.trace}
            _check(
                (trace["direct"], trace["cascade"], trace["gross"])
                == (values["before"], values["after"], values["reduction"]),
                f"In-scope fees disagree for {name}",
            )
        if name == "falsifying_fees":
            witness = counterexample(standalone, local, receipt, claim="saves", now=NOW)
            _check(screen.excludes("saves") and witness["first"].value == 5, "Lost witness")
        outcomes[name] = scoped_result.conclusion
    return outcomes


def forecast() -> dict[str, int]:
    """Price the source point estimate at an illustrative recipient, in microUSD."""
    source = scoped.evaluate(claim(), mapping())
    _check(source.conclusion == "true", "No supported source calculation")
    gross = next(t.value for t in source.trace if t.id == "gross")
    if type(gross) is not int:
        raise ValueError("Missing gross reduction")
    batches, setup, acquisition = 1000, 1_600_000, 100_000
    evaluation = GROUPS * PAIR_COST
    net = batches * (gross - OVERHEAD) - setup - evaluation - acquisition
    offer = Offer(
        "cascade",
        "knowledge",
        ("meter-v1",),
        benefit=batches * gross / MICRO,
        cost=acquisition / MICRO,
        verification=evaluation / MICRO,
        implementation=(setup + batches * OVERHEAD) / MICRO,
    )
    plan = choose([offer], available=2, context={"batches": batches, "currency": "USD"})
    _check(
        Selection.verify(plan.to_dict(), expected=plan.root) == plan
        and plan.estimates["cascade"]["net"] == net / MICRO
        and plan.choice is None,
        "Acquisition comparison disagrees with the point forecast",
    )
    amounts = dict(
        batches=batches,
        gross_per_batch=gross,
        ongoing_per_batch=OVERHEAD,
        setup=setup,
        evaluation=evaluation,
        acquisition=acquisition,
        net=net,
    )
    _check(amounts == _VECTORS["adverse_forecast"], "Changed point forecast")
    return amounts


def panel(name: str, *, forwarded: int = 620, correct: int = 955, size: int = GROUPS) -> Cohort:
    """Each ID seeds its own generated batch. Even panels balance the two cutoffs."""
    return Cohort(
        name,
        tuple(
            Case(
                f"{name}-{i}",
                {
                    "seed": f"{name}-{i}",
                    "cutoff": forwarded + (2 if i % 2 else -2),
                    "correct": correct,
                },
            )
            for i in range(size)
        ),
    )


def _run_batch(method: str, case: Case) -> tuple[Observation, int, int]:
    """Run local stand-ins and count each charge. Independently check all 1,000 labels."""
    if method not in ("direct", "cascade"):
        raise ValueError("Unregistered route")
    batch = case.payload
    labels = hashlib.shake_256(batch["seed"].encode()).digest(1000)
    calls = fees = correct = overhead = 0
    for rank, label in enumerate(labels):
        # Generate two signals. The coarse one has errors just beyond the cutoff.
        encoded = label ^ 1
        coarse = label ^ int(0 <= rank - batch["cutoff"] < 1000 - batch["correct"])
        if method == "cascade":
            fees += 3
            overhead += int(rank % 10 == 0)
        if method == "direct" or rank < batch["cutoff"]:
            calls += 1
            fees += 12
            answer = encoded ^ 1
        else:
            answer = coarse
        correct += int(answer == label)
    # Operating overhead is a separate delta. The primary metric already includes fees.
    observation = Observation(fees, overhead / MICRO, 0, correct < WORKLOAD.features["floor"])
    return observation, calls, correct


def measure(config: Mapping[str, Any], case: Case) -> Observation:
    """Host callback for a single arm of a generated pair."""
    return _run_batch(config["method"], case)[0]


def prepare(catalog: Catalog, destination: str) -> Contribution:
    """One permitted contribution from measured, disjoint synthetic development batches."""
    roots = []
    task = graph()
    base = facts()
    for case in panel("producer", forwarded=600, correct=960).cases:
        before = measure({"method": "direct"}, case)
        after, forwarded, correct = _run_batch("cascade", case)
        _check(not before.breach and not after.breach, "Producer quality breach")
        observed = {key: replace(fact, revision=case.case_id) for key, fact in base.items()}
        observed["forwarded"] = replace(observed["forwarded"], value=forwarded)
        observed["correct"] = replace(observed["correct"], value=correct)
        report = review(
            task,
            observed,
            expected_root=_VECTORS["graph_root"],
            now=NOW,
            dependencies=WORKLOAD.dependencies,
        )
        gain = before.value - after.value
        _check(
            isinstance(report.receipt, Receipt)
            and report.verdict == "supported"
            and report.receipt.findings[-1].value == gain
            and after.cost_usd - before.cost_usd == OVERHEAD / MICRO,
            "Measured development pair disagrees with the linear tariff",
        )
        finding = capture(
            catalog,
            report,
            workload=WORKLOAD,
            stage="generation",
            run_id=case.group,
            method="cascade",
            operations=("first-pass", "forward", "audit-labels"),
            gain=gain,
            uncertainty=0,
            cost=PAIR_COST / MICRO,
            comparison_root=digest([case.root, before.to_dict(), after.to_dict()]),
            share_with=(destination,),
            expires_at=EXPIRES,
            disclose=True,
            contribute=True,
        )
        roots.append(finding.root)
    return Contribution.prepare(
        catalog,
        roots,
        destination=destination,
        name="batch-meter",
        version=1,
        title="Meter a first pass before full inference",
        summary="Pay for the first pass on all requests and forward the uncertain ones.",
        limitations="Generated batches, linear prices and one audit rubric. Check quality locally.",
        terms="internal",
        method="cascade",
        stage="generation",
        workload=WORKLOAD,
        measured_at=NOW,
        basis="generated",
        extra_cost=OVERHEAD / MICRO,
        latency_ms=0,
        breaches=0,
        expires_at=EXPIRES,
    )


def publish(directory: Path) -> tuple[Publication, str]:
    """Exercise native review in a fresh, private, temporary registry."""
    registry = Registry.create(directory / "registry.sqlite", name="Batch study", clock=lambda: NOW)
    writer = registry.connect(registry.grant("author", organization="origin", role="contributor"))
    editor = registry.connect(registry.grant("curator", organization="review", role="curator"))
    with Catalog(profile="origin", clock=lambda: NOW) as catalog:
        contribution = prepare(catalog, registry.info.destination)
        submission = contribution.submit(catalog, writer, disclose=True)
        root = contribution.package.root("author")
        _check(submission.root == root and submission.state == "pending", "Package submission")
        editor.review(root, approve=True, reason="Checked synthetic aggregate and terms")
        release = editor.get(root)
        _check(release.package == contribution.package, "Wrong parent")
        attached = replace(graph(), package=root)
        writer.submit_knowledge(attached, disclose=True)
        pending = editor.knowledge(root, expected_root=attached.root, pending=True)
        _check(pending.state == "pending" and pending.knowledge == attached, "Graph submission")
        editor.review_knowledge(root, attached.root, approve=True, reason="Checked fee calculation")
        published = editor.knowledge(root, expected_root=attached.root)
        _check(published.matches(release, attached.root), "Published graph does not match release")
        return published, registry.grant("reader", organization="recipient", role="reader")


def local_host(catalog: Catalog) -> Host:
    methods = ("direct", "cascade")
    registration = DiscoverySpec(
        "local",
        "owner",
        profile=catalog.profile,
        catalog=catalog,
        actions={method: Action("search") for method in methods},
        family=WORKLOAD.family,
        features=WORKLOAD.features,
        dependencies=WORKLOAD.dependencies,
    )

    def run(config: Mapping[str, Any], batch: Cohort) -> list[dict[str, float]]:
        rows = [measure(config, case) for case in batch.cases]
        _check(not any(row.breach for row in rows), "Host quality floor")
        return [{METRIC.key: row.value} for row in rows]

    return Host(
        "meter-v1",
        {"method": "direct"},
        Scope({"method": list(methods)}),
        Cohorts(
            panel("dev", size=2),
            (panel("confirm", size=2),),
            (panel("verify", size=2),),
            (panel("audit", size=2),),
        ),
        run,
        {METRIC.key: METRIC},
        {"checks": 4},
        {name: {"checks": 1} for name in ("search", "confirmation", "verification", "audit")},
        goal=Goal((Criterion(METRIC, kind="absolute", target=11000),)),
        discovery=registration,
        census=True,
        max_rounds=1,
        candidates=tuple({"method": method} for method in methods),
        routes=tuple(Route(method) for method in methods),
    )


def publication_checks(published: Publication, *, adverse: bool = False) -> Row:
    """Review the exact package, evidence and graph snapshot together."""
    release = published.release
    approved = replace(graph(), package=release.root)
    local = facts("recipient")
    report = review(
        published.knowledge,
        local,
        expected_root=approved.root,
        now=NOW,
        release=release,
        publication=published,
    )
    receipt = report.receipt
    if not isinstance(receipt, Receipt):
        raise TypeError("Expected a published graph receipt")
    _check(
        report.kind == "published"
        and report.verdict == ("unresolved" if adverse else "supported")
        and receipt.verdict == ("violated" if adverse else "clear")
        and receipt.release_issues == (("adverse",) if adverse else ())
        and not receipt.issues
        and replay(approved, local, receipt.to_dict(), release=release, now=NOW),
        "Published graph replay failed",
    )
    return {
        "package_root": release.package.root(release.publisher),
        "release_sha256": digest(release.to_dict()),
        "attached_root": approved.root,
        "publication_sha256": digest(published.to_dict()),
        "recipient_receipt_root": receipt.root,
    }


def terms(published: Publication, *, max_screens: int = 3) -> tuple[Profile, Policy, Candidate]:
    """Rebuild the recipient's own policy for the exact publication."""
    amounts = forecast()
    release = published.release
    profile = Profile(
        workload=WORKLOAD,
        stage="generation",
        publishers=("author",),
        terms=("internal",),
        methods=("cascade",),
        bases=("generated",),
        min_groups=GROUPS,
        uses=amounts["batches"],
        value_per_unit=1 / MICRO,
        trial_cost=amounts["evaluation"] / MICRO,
        max_extra_cost=OVERHEAD / MICRO,
    )
    policy = Policy(
        destination=release.package.destination,
        expires_at=EXPIRES,
        max_screens=max_screens,
        max_cost_usd=2,
        max_monitors=0,
    )
    # Independently pinned local document and fresh facts. Only a live registration suffices.
    candidate = Candidate(
        knowledge=published.knowledge,
        expected_root=replace(graph(), package=release.root).root,
        registered=True,
        facts=facts("recipient"),
        setup_usd=0.05,
        success_probability=1,
    )
    return profile, policy, candidate


def trial(
    path: Path, source: Source, published: Publication, *, drift: bool, max_screens: int = 3
) -> Row:
    """Measure one private panel over embedded or remote Exchange access."""
    profile, policy, candidate = terms(published, max_screens=max_screens)
    amounts = forecast()
    release = published.release
    owner = "shift" if drift else "recipient"
    with Catalog(path, profile=owner, clock=lambda: NOW) as catalog:
        host = local_host(catalog)
        agent = Agent(path, profile=owner, clock=lambda: NOW)
        expensive = replace(
            candidate,
            setup_usd=amounts["setup"] / MICRO,
            access_usd=amounts["acquisition"] / MICRO,
        )
        adverse = agent.screen(
            source,
            host,
            profile,
            study_id="expensive",
            candidates=[expensive],
            policy=policy,
        )
        veto = agent.screen(
            source,
            host,
            replace(profile, max_extra_cost=0),
            study_id="veto",
            candidates=[candidate],
            policy=policy,
        )
        for decision, reason in ((adverse, "net_value"), (veto, "operating_cost")):
            _check(
                decision.action == "unchanged"
                and decision.options[-1].verdict == "clear"
                and reason in decision.options[-1].reasons,
                f"Missing local refusal for {reason}",
            )
        selected = agent.screen(
            source,
            host,
            profile,
            study_id="local",
            candidates=[candidate],
            policy=policy,
        )
        _check(selected.action == "trial" and selected.selected == release.root, "Trial withheld")
        # These are new groups, different from both the prior audit and the source batches.
        batch = panel(owner, correct=949 if drift else 955)
        grant = Grant(
            action="trial",
            decision=selected.root,
            panel=batch.root,
            basis="generated",
            expires_at=NOW + 600,
        )
        ledger = Ledger(Budget(evaluations=2 * GROUPS, max_cost_usd=profile.trial_cost))
        calls: set[tuple[str, str]] = set()

        def instrument(config: Mapping[str, Any], case: Case) -> Observation:
            key = case.group, config["method"]
            if key in calls:
                raise PermissionError("Replayed evaluation")
            calls.add(key)
            return measure(config, case)

        def compare(agent: Agent) -> Impact:
            return agent.trial(
                source,
                host,
                profile,
                study_id="local",
                candidate=candidate,
                grant=grant,
                panel=batch,
                measure=instrument,
                ledger=ledger,
            )

        impact = compare(agent)
        reopened = Agent(path, profile=owner, clock=lambda: NOW)
        audit = reopened.audit("local")
        _check(
            audit["impact"] == impact.to_dict()
            and not audit["approvals"]
            and reopened.history() == {"expensive": adverse, "veto": veto, "local": selected}
            and not reopened.audit("expensive")["trial"]
            and not reopened.audit("veto")["trial"],
            "Journal differs after restart",
        )
        if drift:
            _check(impact.status == "hold" and "breaches" in impact.reasons, "Quality gate")
        else:
            _check(impact.status == "eligible" and compare(reopened) == impact, "Trial replay")
        measured = impact.observed
        if impact.conditional_net_usd is None:
            raise ValueError("Missing conditional projection")
        _check(
            measured.cohort != release.package.evidence.cohort
            and measured.groups == GROUPS
            and len(calls) == ledger.usage["evaluations"] == 2 * GROUPS
            and ledger.usage["cost_usd"] == measured.cost == profile.trial_cost,
            "Unreconciled local comparison",
        )
        return dict(
            expensive_reasons=list(adverse.options[-1].reasons),
            veto_reasons=list(veto.options[-1].reasons),
            action=selected.action,
            status=impact.status,
            reasons=list(impact.reasons),
            comparator=impact.comparator,
            observed=measured.to_dict(),
            forecast_gain=impact.forecast_gain,
            gain_error=impact.gain_error,
            evaluations=len(calls),
            trial_cost_usd=measured.cost,
            forecast_net_microUSD=round(impact.forecast_net_usd * MICRO),
            conditional_net_microUSD=round(impact.conditional_net_usd * MICRO),
            advice_granted=bool(audit["approvals"]),
        )


def recipient(directory: Path, reader: str, package: str, snapshot: str) -> Row:
    """Refresh current records from the embedded registry in the reader process."""
    source = Registry(directory / "registry.sqlite", clock=lambda: NOW).connect(reader)
    member = source.identity().member
    _check(member is not None and member.role == "reader", "Require reader access")
    release = source.get(package)
    pin = replace(graph(), package=release.root).root
    published = source.knowledge(release.root, expected_root=pin)
    _check(
        published.matches(release, pin)
        and publication_checks(published)["publication_sha256"] == snapshot,
        "Changed publication",
    )
    return {
        "fresh": trial(directory / "fresh.sqlite", source, published, drift=False),
        "shift": trial(directory / "shift.sqlite", source, published, drift=True),
    }


def verify() -> Row:
    cases = check_vectors()
    saved = _fixture("publication-v1.json", PUBLICATION_SHA256)
    _check(saved["schema"] == "librsi.metered.publication.v1", "Publication version")
    historical = Publication.from_dict(saved["publication"])
    _check(publication_checks(historical) == saved["expected"], "Historical publication")
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        live, reader = publish(directory)
        # New registry IDs deliberately change audience-bound fingerprints.
        original = historical.release.package
        fresh = live.release.package
        _check(replace(fresh, destination=original.destination) == original, "Package drift")
        # The temporary reader grant stays on a local pipe, outside arguments and receipts.
        request = {
            "reader": reader,
            "package": live.release.root,
            "snapshot": digest(live.to_dict()),
        }
        child = subprocess.run(
            [sys.executable, "-IB", str(Path(__file__).resolve()), "--recipient", str(directory)],
            input=json.dumps(request).encode(),
            stdout=subprocess.PIPE,
            check=True,
        )
        results = decode(child.stdout)
        _check(results == saved["recipient"], "Changed local comparison")
    return {
        "scoped": cases,
        "adverse_forecast_microUSD": forecast(),
        "recipient": results,
        "snapshot": saved["expected"],
        "real_world_effectiveness": "unmeasured",
    }


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--recipient":
        message = decode(sys.stdin.buffer.read(4096))
        output = recipient(
            Path(sys.argv[2]), message["reader"], message["package"], message["snapshot"]
        )
    elif len(sys.argv) == 1:
        output = verify()
    else:
        raise SystemExit("Run python -IB reference.py")
    print(json.dumps(output, indent=2, sort_keys=True))
