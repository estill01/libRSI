"""Run 'python -I examples/recipient_study.py' or add '--benchmark' or '--sensitivity'.

All tickets are constructed, classifiers execute locally, USD amounts are
illustrative and the temporary registry disappears when the script exits.
"""

from __future__ import annotations

import argparse
import json
import random
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from librsi.discovery import Action, DiscoverySpec
from librsi.discovery.knowledge import Catalog
from librsi.exchange import (
    Access,
    Evidence,
    Observation,
    Package,
    Profile,
    Registry,
    Workload,
    interval,
)
from librsi.exchange.portable import Fact, Knowledge
from librsi.exchange.recipient import Agent, Alternative, Candidate, Grant, Policy, Protection
from librsi.resources import Budget, Ledger
from librsi.sessions import (
    Case,
    Cohort,
    Cohorts,
    Criterion,
    Goal,
    Host,
    Metric,
    Request,
    Route,
    Scope,
    Sessions,
)

NOW = 1_800_000_000
N = 384
USES = 512
PAIR_COST = 0.01
CHECK_COST = N * PAIR_COST
VALUE = 0.5
SETUP = {"default": 0.0, "keyword": 0.25, "code": 0.50}
METRIC = Metric(
    "accuracy",
    "fraction",
    "maximize",
    "correct queue",
    "ticket",
    "oracle-v1",
    "intended queue",
    bounds=(0, 1),
    aggregation="rate",
)
TASK = Workload.from_metric(
    METRIC,
    family="triage",
    baseline="default",
    dependencies={"router": "v1"},
    features={"has-code": True},
)
PROFILE = Profile(
    workload=TASK,
    stage="generation",
    methods=("keyword", "code"),
    publishers=("origin",),
    terms=("internal",),
    uses=USES,
    value_per_unit=VALUE,
    trial_cost=CHECK_COST,
    min_groups=N,
    bases=("generated",),
)


@dataclass(frozen=True)
class Project:
    name: str
    schema: int
    before: float
    after: float


@dataclass(frozen=True)
class Design:
    groups: int
    uses: int
    prefix: str

    @property
    def cost(self) -> float:
        return self.groups * PAIR_COST

    def panel(self, name: str, reliability: float, *, final: bool = False) -> Cohort:
        return tickets(self.prefix + name, reliability, self.uses if final else self.groups)


PRIMARY = Design(N, USES, "")
# Exploratory sensitivity after observing the holds on the original smaller design.
# Separate random streams keep all outcome panels disjoint across designs.
SENSITIVITY = Design(2048, 4096, "larger-")


# Select these regimes and the two competing rules before evaluating any projects.
PROJECTS = (
    Project("stable-a", 2, 0.96, 0.96),
    Project("stable-b", 2, 0.93, 0.93),
    Project("old-a", 1, 0.07, 0.07),
    Project("old-b", 1, 0.12, 0.12),
    Project("hidden-error", 2, 0.10, 0.10),
    Project("shift", 2, 0.96, 0.08),
    Project("exception", 1, 0.95, 0.95),
)
POLICIES = ("local", "blanket", "context")


def intended(case_id: str) -> bool:
    """Hidden oracle, independent of the generated input noise."""
    return bool(random.Random("oracle-" + case_id).getrandbits(1))


def tickets(name: str, reliability: float, n: int = N) -> Cohort:
    def make(i: int) -> Case:
        key = f"{name}-{i}"
        truth = intended(key)
        rng = random.Random("signals-" + key)
        keyword = truth if rng.random() < 0.74 else not truth
        code = truth if rng.random() < reliability else not truth
        return Case(
            key,
            dict(id=key, text="invoice" if keyword else "password", code="B" if code else "S"),
            stratum="urgent" if i % 2 else "regular",
        )

    return Cohort(name, tuple(make(i) for i in range(n)))


def route(rule: str, text: str, code: str) -> bool:
    if rule == "code":
        return code == "B"
    if rule == "keyword":
        return "invoice" in text
    return False


def observe(config: Mapping[str, Any], case: Case) -> Observation:
    prediction = route(config["rule"], case.payload["text"], case.payload["code"])
    return Observation(float(prediction == intended(case.case_id)), PAIR_COST / 2, 1, False)


def execute(config: Mapping[str, Any], batch: Cohort) -> list[dict[str, float]]:
    return [{"accuracy": observe(config, c).value} for c in batch.cases]


def pairs(batch: Cohort, method: str, baseline: str = "default") -> list[tuple[str, float, float]]:
    return [
        (c.group, observe({"rule": baseline}, c).value, observe({"rule": method}, c).value)
        for c in batch.cases
    ]


def evidence(rows: list[tuple[str, float, float]]) -> Evidence:
    return Evidence.from_pairs(
        TASK,
        rows,
        measured_at=NOW,
        basis="generated",
        cost=len(rows) * PAIR_COST,
        extra_cost=0,
        latency_ms=0,
        failures=0,
        breaches=0,
    )


def rule(root: str, *, context: bool) -> Knowledge:
    # Two explicit, independently pinned hypotheses for the benchmark.
    return Knowledge.from_dict(
        dict(
            schema=1,
            package=root,
            version=1,
            inputs={"format": {"type": "int", "unit": "version", "definition": "intake-v1"}},
            nodes={"ok": ["eq", "format", 2] if context else ["gt", "format", 0]},
            claims=[
                dict(
                    id="format-fit",
                    kind="requirement",
                    node="ok",
                    statement="Uses schema 2" if context else "Has a schema",
                )
            ],
        )
    )


def publish(directory: Path, register: bool, design: Design = PRIMARY) -> tuple[Access, str]:
    registry = Registry.create(directory / "registry.db", name="Study", clock=lambda: NOW)
    writer = registry.connect(registry.grant("origin", organization="source", role="contributor"))
    editor = registry.connect(registry.grant("review", organization="editor", role="curator"))
    package = Package(
        destination=registry.info.destination,
        name="intake",
        version=1,
        title="Route by intake code",
        summary="Read the B or S intake field.",
        limitations="The code may have different semantics at other sites.",
        terms="internal",
        method="code",
        stage="generation",
        workload=TASK,
        evidence=evidence(pairs(design.panel("publisher", 0.97), "code")),
        expires_at=NOW + 86400,
    )
    root = writer.submit(package, disclose=True).root
    editor.review(root, approve=True, reason="Reviewed generated evidence")
    if register:
        k = rule(root, context=True)
        writer.submit_knowledge(k, disclose=True)
        editor.review_knowledge(root, k.root, approve=True, reason="Reviewed schema requirement")
    return registry.connect(registry.grant("reader", organization="recipient", role="reader")), root


def register(path: Path, project: Project) -> Host:
    def split(stage: str) -> Cohort:
        return tickets(f"{project.name}-{stage}", project.before, 16)

    methods = tuple(SETUP)
    profile = project.name
    spec = DiscoverySpec(
        "local",
        profile,
        profile=profile,
        family=TASK.family,
        features=TASK.features,
        dependencies=TASK.dependencies,
        catalog=Catalog(path, profile=profile, clock=lambda: NOW),
        actions={name: Action("search") for name in methods},
    )
    return Host(
        profile,
        {"rule": "initial"},
        Scope({"rule": ["initial", *methods]}),
        Cohorts(split("dev"), (split("confirm"),), (split("verify"),), (split("audit"),)),
        execute,
        {"accuracy": METRIC},
        {"checks": 4},
        {name: {"checks": 1} for name in ("search", "confirmation", "verification", "audit")},
        goal=Goal((Criterion(METRIC, kind="absolute", target=0.5),)),
        census=True,
        max_rounds=1,
        discovery=spec,
        candidates=tuple({"rule": m} for m in methods),
        routes=(
            Route("default", expected_gain=0.3),
            Route("keyword", expected_gain=0.2),
            Route("code", expected_gain=0.1),
        ),
    )


def run(
    directory: Path,
    source: Access,
    root: str,
    project: Project,
    arm: str,
    *,
    demo: bool = False,
    design: Design = PRIMARY,
) -> dict[str, Any]:
    """Select a method before opening the final panel. Use isolated journals per arm."""
    path = directory / f"{project.name}-{arm}.db"
    agent = Agent(path, profile=project.name, clock=lambda: NOW)
    host = register(path, project)
    profile = replace(PROFILE, uses=design.uses, min_groups=design.groups, trial_cost=design.cost)
    args = source, host, profile
    cap = (2 + int(demo)) * design.cost + SETUP["code"]
    meter = Ledger(Budget(evaluations=(2 + int(demo)) * 2 * design.groups, max_cost_usd=cap))
    # Give every policy the same independent local comparator and its full cost.
    meter.charge(evaluations=2 * design.groups, cost_usd=design.cost)
    prior = design.panel(project.name + "-prior", project.before)
    local = pairs(prior, "keyword")
    strata: tuple[tuple[str, Evidence], ...] = ()
    if demo:
        urgent = [pair for pair, c in zip(local, prior.cases, strict=True) if c.stratum == "urgent"]
        strata = (("urgent", evidence(urgent)),)
    alternative = Alternative(
        method="keyword",
        workload=TASK,
        evidence=evidence(local),
        setup_usd=SETUP["keyword"],
        strata=strata,
    )
    policy = Policy(
        destination=source.identity().registry.destination,
        expires_at=NOW + 3600,
        max_screens=2,
        max_monitors=int(demo),
        monitor_cost_usd=design.cost,
        max_cost_usd=(1 + int(demo)) * design.cost + SETUP["code"],
        protections=(Protection(stratum="urgent", min_groups=design.groups // 2, floor=0),)
        if demo
        else (),
    )
    k = rule(root, context=arm == "context")
    candidate = Candidate(
        knowledge=k,
        expected_root=k.root,
        registered=demo,
        success_probability=0.8,
        setup_usd=SETUP["code"],
        facts={
            "format": Fact(
                value=project.schema,
                unit="version",
                definition="intake-v1",
                revision="v1",
                status="observed",
            )
        },
    )
    decision = agent.screen(
        *args,
        study_id="routing",
        policy=policy,
        alternatives=[alternative],
        candidates=[] if arm == "local" else [candidate],
    )

    def grant(action: str, panel: Cohort | None = None) -> Grant:
        return Grant(
            action=action,
            decision=decision.root,
            expires_at=NOW + 200,
            panel=panel.root if panel else None,
            basis="generated" if panel else None,
        )

    result: dict[str, Any] = dict(
        action=decision.action,
        trial=None,
        forecast_net_usd=decision.net_usd,
        forecast_increment_usd=decision.increment_usd,
        study_groups=design.groups,
        uses=design.uses,
        screen_reasons=decision.options[-1].reasons,
    )
    method = decision.method
    if decision.action == "trial":
        panel = design.panel(project.name + "-trial", project.before)
        measured = agent.trial(
            *args,
            study_id="routing",
            candidate=candidate,
            grant=grant("trial", panel),
            panel=panel,
            measure=observe,
            ledger=meter,
        )
        result["trial"] = measured.status
        result["trial_reasons"] = measured.reasons
        result["trial_interval"] = [measured.lower, measured.upper]
        result["observed_gain"] = measured.observed.gain
        result["comparator"] = measured.comparator
        result["local_upper_usd"] = measured.local_upper_usd
        result["increment_lower_usd"] = measured.increment_lower_usd
        if measured.status == "hold":
            method = decision.chosen.fallback or "default"
    meter.charge(cost_usd=SETUP[method])
    if demo and result["trial"] == "eligible":
        bound = agent.bind(
            *args, study_id="routing", current=lambda: candidate, grant=grant("advise")
        )

        def first(name: str) -> str:
            with Sessions(directory / name, bound) as sessions:
                return str(sessions.start(name, Request())["rounds"][0]["method"])

        result["first_before"] = first("before")
        follow = design.panel(project.name + "-monitor", project.after)
        agent.monitor(
            *args,
            study_id="routing",
            window_id="shift",
            candidate=candidate,
            grant=grant("monitor", follow),
            panel=follow,
            measure=observe,
            ledger=meter,
        )
        result["first_after"] = first("after")
        audit = agent.audit("routing")
        result.update(
            options=audit["decision"]["options"],
            impact=audit["impact"],
            followup=audit["monitors"][0]["impact"],
            revoked=bool(audit["revocation"]),
        )
    result.update(
        method=method,
        cap_usd=cap,
        spent_usd=meter.usage["cost_usd"],
        evaluations=meter.usage["evaluations"],
    )
    return result


def benchmark(
    directory: Path, projects: Sequence[Project] = PROJECTS, *, design: Design = PRIMARY
) -> dict[str, Any]:
    """Evaluate frozen choices on common held-out problems. No feedback to selection."""
    if not 1 <= len(projects) <= 64 or len({p.name for p in projects}) != len(projects):
        raise ValueError("supply 1 to 64 distinct projects")
    source, root = publish(directory, register=False, design=design)
    choices = {
        p.name: {arm: run(directory, source, root, p, arm, design=design) for arm in POLICIES}
        for p in projects
    }
    # Only now materialize the final tickets and oracle outcomes for each project.
    for project in projects:
        panel = design.panel(project.name + "-final", project.after, final=True)
        rows = choices[project.name]
        for row in rows.values():
            final = pairs(panel, row["method"], baseline=rows["local"]["method"])
            study = evidence(final)
            low, high = interval(study, 1, comparisons=2 * len(projects))
            if row["method"] == rows["local"]["method"]:
                low, high = 0.0, 0.0
            diff = row["spent_usd"] - rows["local"]["spent_usd"]
            row.update(
                gain_vs_local=study.gain,
                wins=sum(candidate > baseline for _, baseline, candidate in final),
                losses=sum(candidate < baseline for _, baseline, candidate in final),
                net_vs_local_usd=study.gain * design.uses * VALUE - diff,
                gain_interval=[low, high],
                net_interval_usd=[end * design.uses * VALUE - diff for end in (low, high)],
            )
    summary = {}
    for arm in POLICIES:
        items = [rows[arm] for rows in choices.values()]
        summary[arm] = dict(
            trials=sum(r["action"] == "trial" for r in items),
            held=sum(r["trial"] == "hold" for r in items),
            spent_usd=round(sum(r["spent_usd"] for r in items), 2),
            net_vs_local_usd=round(sum(r["net_vs_local_usd"] for r in items), 2),
            net_interval_usd=[
                round(sum(r["net_interval_usd"][i] for r in items), 2) for i in (0, 1)
            ],
        )
    return dict(
        projects=choices,
        summary=summary,
        groups_per_project=design.uses,
        study_groups=design.groups,
        exploratory=design != PRIMARY,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--benchmark", action="store_true", help="Original seven-project design")
    mode.add_argument("--sensitivity", action="store_true", help="Exploratory larger design")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        if options.benchmark or options.sensitivity:
            report = benchmark(path, design=SENSITIVITY if options.sensitivity else PRIMARY)
        else:
            source, root = publish(path, register=True, design=SENSITIVITY)
            report = run(
                path,
                source,
                root,
                Project("demo", 2, 0.97, 0.07),
                "context",
                demo=True,
                design=SENSITIVITY,
            )
        print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
