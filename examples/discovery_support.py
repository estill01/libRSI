"""Finite offline support investigation through the public discovery client.

The program being inspected runs in the same isolated interpreter used for
project onboarding. Independent references stay with the evaluator. Resource
prices, request clocks and populations here are controlled fixture inputs.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
from collections.abc import Mapping, Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from librsi.discovery.acquisition import Inquiry, Snapshot
from librsi.discovery.client import Discovery
from librsi.discovery.contracts import Action, Development, DiscoverySpec, Proposal
from librsi.discovery.diagnosis import Probe
from librsi.discovery.handoff import open_handoff
from librsi.discovery.invention import compose
from librsi.discovery.isolation import IsolatedPython
from librsi.discovery.onboarding import DiscoveryTarget, inspect_project
from librsi.identity import digest
from librsi.sessions import (
    Batch,
    Case,
    Cohort,
    Cohorts,
    Host,
    Metric,
    Policy,
    Route,
    Scope,
)

REQUEST = (
    "Here is my application. Increase accuracy by at least 10% relative to the current version. "
    "Preserve existing behavior, per-request operating cost and p95 latency. "
    "Keep investigating after the target until sustained diminishing returns. "
    "Explain what another round could buy and wait for my decision."
)

# Read-only application fixture. Only messages and the proposed configuration
# cross the interpreter boundary. No stage has access to a reference table.
APP = """def retrieve(words, mode):
    records = {"invoice":"billing", "parcel":"delivery", "password":"account",
               "statement":"billing"}
    if mode in ("expanded","full"):
        records.update({"fee":"billing","tracking":"delivery","login":"account"})
        if mode=="expanded":
            del records["statement"]
    if mode=="full":
        records.update({"debit":"billing","courier":"delivery","credential":"account"})
    return [(i,records[word]) for i,word in enumerate(words) if word in records]


def reason(words, hits, method):
    for index, topic in hits:
        if method=="context" and index>0 and words[index-1]=="not":
            continue
        return topic
    return None


def main(payload):
    config=payload["configuration"]
    premium=config["index"]=="full"
    results=[]
    for message in payload["tickets"]:
        text=message["message"]
        # Formatting hints can change a prompt without changing the available facts.
        if config["style"]==1:
            text=text.lower()
        elif config["style"]==2:
            text=text.strip()
        elif config["style"]>2:
            text=" ".join(text.split()[:config["style"]+2])
        words=text.lower().split()
        hits=retrieve(words,config["index"])
        result=reason(words,hits,config["reason"])
        results.append({"ticket":message["ticket"],"destination":result,
                        "lookup":"hit" if hits else "miss",
                        "decision":"route" if result else "abstain",
                        "calls":2 if premium else 1,
                        "elapsed":20+len(words)+(10 if premium else 0)})
    return results
"""

_POPULATION = "Complete finite panel of independently referenced support tickets"
_METRICS = (
    Metric(
        "accuracy",
        "fraction",
        "maximize",
        "correct destinations / all requests, including abstentions",
        _POPULATION,
        "routes-v1",
        "private ticket destinations",
        "rate",
        "zero",
    ),
    Metric(
        "behavior",
        "fraction",
        "maximize",
        "same ticket identifier and one valid response per request",
        _POPULATION,
        "contract-v1",
        "request schema",
        "rate",
    ),
    Metric(
        "operating_cost",
        "USD/request",
        "minimize",
        "mean simulated price across all retrieval calls",
        _POPULATION,
        "tariff-v1",
        "fixture tariff",
        bounds=(0, 0.1),
    ),
    Metric(
        "p95_latency",
        "ms",
        "minimize",
        "nearest-rank p95 from receipt to final response on simulated host",
        _POPULATION,
        "trace-v1",
        "fixture clock",
        "p95",
        bounds=(0, 100),
    ),
)
_INITIAL = {"style": 0, "index": "base", "reason": "first", "probe": "off"}
_DEPARTMENTS = ("billing", "delivery", "account")
_EXACT = ("invoice", "parcel", "password")
_ALIASES = ("fee", "tracking", "login")
_RARE = ("debit", "courier", "credential")
type Data = dict[str, Any]


def _panels(cause: str, seed: int) -> tuple[Cohorts, dict[str, str]]:
    # The stage responsible for most of the lost responses is invisible to
    # the chooser. The enrollment list and destination labels are independent
    # of the implementation of both stages.
    alias_count, negated_count = {"index": (9, 2), "reason": (2, 9), "exhausted": (0, 0)}[cause]
    truth = {}

    def batch(name: str) -> Cohort:
        rng = random.Random(digest([seed, name]))
        cases = []
        for i in range(100):
            case_id = digest([name, i, seed])
            department = rng.randrange(3)
            if i == 0:
                department = 0
                message = "statement"
            elif i < 80:
                message = _EXACT[department]
            elif i < 80 + alias_count:
                message = _ALIASES[department]
            elif i < 80 + alias_count + negated_count:
                message = f"not {_EXACT[(department + 1) % 3]} {_EXACT[department]}"
            else:
                message = _RARE[department]
            truth[case_id] = _DEPARTMENTS[department]
            # Each independent account supplies a fixed block of ten events.
            # All cases remain in the denominator of every direct comparison.
            cases.append(
                Case(
                    case_id,
                    {"ticket": case_id, "message": f"help {message} please"},
                    entity=f"{name}-account-{i % 10}",
                )
            )
        rng.shuffle(cases)
        return Cohort(name, cases)

    return Cohorts(
        batch("development"),
        tuple(batch(f"confirm-{k}") for k in range(22)),
        tuple(batch(f"verify-{k}") for k in range(22)),
        tuple(batch(f"audit-{k}") for k in range(3)),
        (batch("post"), batch("drift")),
        seed=seed,
    ), truth


def _option(method: str, gain: float, **changes: Any) -> Proposal:
    return Proposal({**_INITIAL, **changes}, Route(method, expected_gain=gain))


def _generate(view: Development) -> Sequence[Proposal]:
    """Convert measured substitutions into new executable configurations."""
    options = []
    measurements = view.diagnosis.get("probes", {})
    if not measurements or view.diagnosis.get("confounded"):
        return ()
    by_method = {trial["method"]: trial for trial in view.history}
    if not {"index-test", "context-test", "irrelevant", "ideal"} <= by_method.keys():
        return ()
    for method in ("index-test", "context-test"):
        item = measurements[method]
        if item["feasible"] and item["gain"] > 0:
            executable = {**by_method[method]["config"], "probe": "off"}
            options.append(
                Proposal(executable, Route("build-" + method, expected_gain=item["gain"]))
            )
    if any(name.startswith("build-") for name in by_method):
        # Generate unseen compositions, then qualify them without the probe
        # instrumentation. No candidate is created by looking at an audit.
        for candidate in compose(view.baseline, view.history, fields=("index", "reason")):
            options.append(Proposal(candidate, Route("combine", expected_gain=0.02)))
    if "combine" in by_method:
        # The continuing search stays on the development incumbent.
        usable = [
            r for r in view.history if r["config"]["probe"] == "off" and r["search"].get("feasible")
        ]
        winner = max(usable, key=lambda r: r["search"]["gain"])
        style = 3 + sum(row["method"] == "refine" for row in view.history)
        if style <= 19:
            options.append(
                Proposal({**winner["config"], "style": style}, Route("refine", expected_gain=0.002))
            )
    return options


def registration(project: Path, *, cause: str = "index", seed: int = 13) -> DiscoveryTarget:
    """Inspect a disposable source tree, registering immutable execution pins."""
    project.mkdir(exist_ok=True, parents=True)
    path = project / "app.py"
    if not path.exists():
        path.write_text(APP, encoding="utf-8")
        (project / "test_app.py").write_text(
            'from app import main\n\ndef test_empty():\n    assert main({"configuration":{"index":"base"},"tickets":[]}) == []\n',
            encoding="utf-8",
        )
    inspection = inspect_project(project)
    if path.is_symlink() or "app:main" not in inspection.entry_points:
        raise ValueError("missing authorized support application")
    frozen_source = path.read_text(encoding="utf-8")
    if frozen_source != APP:
        raise ValueError("support source changed")

    def recheck() -> None:
        if inspect_project(project).root != inspection.root:
            raise ValueError("reinspect project dependencies")

    engine = IsolatedPython()
    panels, truth = _panels(cause, seed)

    def execute(
        config: Mapping[str, Any], data: Cohort, *, information: Mapping[str, Any] | None = None
    ) -> Batch:
        if config["probe"] != "off" and data.name != "development":
            raise PermissionError("diagnostic substitution cannot run on a protected panel")
        if config["probe"] == "extra" and not information:
            raise ValueError("a requested source is unavailable")
        outputs = engine.run(
            frozen_source, {"configuration": config, "tickets": [c.payload for c in data.cases]}
        )
        observations = []
        for case, output in zip(data.cases, outputs, strict=True):
            # The unshippable perfect stage is injected in the development
            # evaluator only. Application code never sees a reference answer.
            expected = truth[case.case_id]
            actual = expected if config["probe"] == "ideal" else output["destination"]
            valid = output["ticket"] == case.case_id and actual in (None, *_DEPARTMENTS)
            if data.name == "drift" and config["index"] == "expanded":
                valid = False
            observations.append(
                dict(
                    accuracy=int(actual == expected),
                    behavior=int(valid),
                    operating_cost=output["calls"] * 0.01,
                    p95_latency=output["elapsed"],
                    _stages={"index": output["lookup"], "reason": output["decision"]},
                )
            )
        return Batch(observations)

    methods = (
        _option("style", 0.03, style=1),
        _option("rewrite", 0.025, style=2),
        _option("irrelevant", 0.024, probe="distractor"),
        _option("ideal", 0.023, probe="ideal"),
        _option("index-test", 0.022, probe="test", index="expanded"),
        _option("context-test", 0.021, probe="test", reason="context"),
        _option("premium", 0.18, index="full", reason="context"),
        _option("consult", 0.01, probe="extra"),
    )
    initial = ("style", "rewrite")
    paired = ("index-test", "context-test", "irrelevant", "ideal")
    operations = {
        "style": Action("tuning"),
        "rewrite": Action("tuning", requires=("style",)),
        **{
            name: Action(
                "probe", stage="diagnosis", requires=initial, diagnostic=True, level="architecture"
            )
            for name in paired
        },
        "premium": Action("invention", level="architecture", requires=paired),
        "consult": Action(
            "acquisition",
            stage="experiment",
            requires=paired,
            source="lexicon",
            diagnostic=True,
            info={"prior": 9, "posterior": 11},
        ),
        "combine": Action("invention", level="architecture", requires=paired),
        "refine": Action("tuning", requires=("combine",)),
        **{
            "build-" + name: Action("invention", level="architecture", requires=paired, impact=name)
            for name in paired[:2]
        },
    }
    probes = {
        "style": Probe("style", ("template",)),
        "rewrite": Probe("rewrite", ("template",)),
        "irrelevant": Probe("irrelevant", ("format",), "negative"),
        "ideal": Probe("ideal", ("final",), "ideal", label_assisted=True),
        "index-test": Probe("index-test", ("index",)),
        "context-test": Probe("context-test", ("reason",)),
        "combine": Probe("combine", ("index", "reason"), "joint"),
    }
    snapshots = Snapshot("curator", {"terms": "supplement-v1"}, {"dollars": 12})
    inquiry = Inquiry(
        "lexicon",
        snapshots.version,
        "document",
        respondent="curator",
        permitted=True,
        handler=snapshots,
        maximum={"dollars": 12},
        retention=3600,
        expires_at=4102444800,
        fields={"document": "terms"},
        allow=("document",),
    )
    spec = DiscoverySpec(
        digest(engine.dependencies),
        "support-owner",
        actions=operations,
        probes=probes,
        propose=_generate,
        dependencies={"project": inspection.root},
        sources={"lexicon": snapshots.version},
        inquiries={"consult": inquiry},
        family="staged-routing",
    )
    host = Host(
        "ticket-agent",
        _INITIAL,
        Scope(
            {
                "style": list(range(20)),
                "index": ["base", "expanded", "full"],
                "reason": ["first", "context"],
                "probe": ["off", "test", "ideal", "distractor", "extra"],
            }
        ),
        panels,
        execute,
        {m.key: m for m in _METRICS},
        {"dollars": 140},
        {
            "search": {"dollars": 2},
            "confirmation": {"dollars": 1},
            "verification": {"dollars": 1},
            "audit": {"dollars": 1},
            "adoption": {"dollars": 1},
            "monitoring": {"dollars": 2},
        },
        policy=Policy(
            increment=4,
            min_gain=0.01,
            bound=0.20,
            patience=2,
            uses_per_period=1000,
            dollars_per_unit=1,
        ),
        routes=tuple(p.route for p in methods),
        candidates=tuple(p.config for p in methods),
        discovery=spec,
        max_rounds=28,
        allow_adoption=True,
        census=True,
        cases_id=digest([panels.root, truth]),
        evaluator_id="isolated-support-v1",
        operating_cost_metric="operating_cost",
    )
    return DiscoveryTarget(host, inspection, recheck=recheck)


def investigate(path: Path, *, cause: str = "index") -> tuple[Discovery, DiscoveryTarget, Data]:
    target = registration(path / "project", cause=cause)
    client = Discovery(path / "profile", {"support": target})
    preview = client.preview("support", REQUEST)
    if not preview["ready"]:
        raise ValueError(preview["questions"])
    record = client.run("support", REQUEST, request_id="case", plan_root=preview["root"])
    return client, target, record


def exercise(path: Path, *, activate: bool = True) -> Data:
    client, target, result = investigate(path)
    journal = client.replay("support", "case")
    exported = client.export("support", "case")
    # Read the manifest from its independently recorded identity, then
    # install into a disposable copy and restore the prior configuration.
    artifact = open_handoff(json.loads(json.dumps(exported)), expected_root=exported["root"])
    spec = target.host.discovery
    assert spec
    pins = dict(
        environment=spec.environment, goal=result["goal_root"], dependencies=spec.dependencies
    )
    copy = path / "sandbox"
    shutil.copytree(path / "project", copy)
    current = copy / "config.json"
    current.write_text(json.dumps(result["baseline"]), encoding="utf-8")
    before = current.read_bytes()
    installed = artifact.apply(json.loads(before), **pins)
    current.write_text(json.dumps(installed), encoding="utf-8")
    runner = IsolatedPython()
    sample = runner.run(
        (copy / "app.py").read_text(encoding="utf-8"),
        {
            "configuration": installed,
            "tickets": [{"ticket": "example", "message": "help tracking please"}],
        },
    )
    if sample[0]["destination"] != "delivery":
        raise ValueError("the exported application did not use the revised index")
    undone = artifact.undo(json.loads(current.read_bytes()), **pins)
    current.write_text(json.dumps(undone), encoding="utf-8")
    if current.read_bytes() != before:
        raise ValueError("restoration failed")

    # Only copy closed local databases in this offline exercise. These are
    # mutually exclusive decisions, never more allowance on a shared account.
    def branch(key: str) -> Discovery:
        checkpoint = path / key
        shutil.copytree(path / "profile", checkpoint)
        return Discovery(checkpoint, {"support": target})

    after_restart = Discovery(path / "profile", {"support": target})
    if after_restart.replay("support", "case") != journal:
        raise ValueError("inconsistent decision replay")
    declined = branch("refusal").decline("support", "case", checkpoint=result["checkpoint"])
    continued = branch("approval")
    increment = min(o["cost"]["dollars"] for o in result["discovery"]["next"] if o["funded"])

    def approve() -> Data:
        return continued.resume(
            "support",
            "case",
            checkpoint=result["checkpoint"],
            approval_id="one-increment",
            amount=increment,
        )

    followup = approve()
    if followup != approve():
        raise ValueError("a repeated decision changed the bill or evidence")
    publication = {}
    if activate:
        owner = branch("activation")
        applied = owner.apply(
            "support",
            "case",
            artifact_root=exported["artifact_root"],
            target_root=exported["target_root"],
            approval_id="local-only",
        )
        verified = owner.report("support", "case")
        if applied != verified or verified["discovery"]["application"]["status"] != "verified":
            raise RuntimeError("local activation did not acquire post-change evidence")
        reverted = owner.monitor("support", "case")
        if reverted["active"] != result["baseline"]:
            raise RuntimeError("protected regression did not restore the prior version")
        publication = dict(
            verified=verified["discovery"]["application"],
            withdrawn=reverted["discovery"]["application"],
            after_activation=verified["spent"],
            after_regression=reverted["spent"],
        )
    if not journal["invoice"]["complete"] or journal["invoice"]["spent"] != result["spent"]:
        raise ValueError("unreconciled investigation")
    hits = [r for r in result["rounds"] if r["target_met"]]
    return dict(
        evidence_class="finite offline simulation",
        plan=result["plan_root"],
        outcome=result["outcome_root"],
        artifact=exported["root"],
        restored=True,
        reason=result["reason"],
        status=result["status"],
        original=result["baseline"],
        active=result["active"],
        recommended=result["recommended"],
        milestone=dict(
            round=result["first_hit_round"],
            cost=result["first_hit_cost"],
            method=hits[0]["method"],
            accuracy=hits[0]["verification"]["candidate"],
        ),
        verified=result["best"]["metrics"],
        audit=result["audit"]["metrics"],
        controls=result["review"]["rejected"],
        analysis=result["discovery"],
        attempts=[
            dict(
                method=r["method"],
                gain=r["search"].get("gain"),
                cost=r["cost"],
                qualified=r["qualified"],
            )
            for r in result["rounds"]
        ],
        invoice=journal["invoice"],
        decline=declined["status"],
        increment=increment,
        continuation=dict(
            status=followup["status"],
            reason=followup["reason"],
            spent=followup["spent"],
            rounds=followup["round_count"],
        ),
        publication=publication,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--activation",
        action="store_true",
        help="also test local, disposable activation and withdrawal",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as location:
        result = exercise(Path(location), activate=args.activation)
    text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
