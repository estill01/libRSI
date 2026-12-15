"""Host adapters for the public discovery workflow and its independent controls."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from types import MappingProxyType
from typing import Any, Never

from librsi.discovery.acquisition import Inquiry, Snapshot
from librsi.discovery.client import Discovery
from librsi.discovery.contracts import Action, Development, DiscoverySpec, Proposal
from librsi.discovery.diagnosis import Observation, Probe, diagnose
from librsi.identity import digest
from librsi.sessions import (
    Batch,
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

from .applications import Application, Completion, Predictive, Retrieval
from .computation import Kernel, Software
from .evidence import Record, audit, check_partitions, record
from .protocol import ABLATIONS, CAPS, DEVELOPMENT, DOMAINS, PANELS, REGIMES, stream_seed
from .research import DEFAULT_WHEEL, Research
from .scheduling import JobShop
from .sources import Source

APPLICATIONS: dict[str, type[Application]] = {
    "retrieval": Retrieval,
    "math": Kernel,
    "llm": Completion,
    "ml": Predictive,
    "software": Software,
    "operations": JobShop,
}


def registration(task: Application, arm: str) -> DiscoverySpec:
    """Compare structural and routing proposals after a matched development probe."""
    omitted = {
        "without_diagnosis": {"probe"},
        "without_invention": {"fusion"},
        "without_information": {"expand"},
        "without_routing": {"route"},
        "without_diagnosis_invention": {"probe", "fusion"},
    }.get(arm, set())
    options = [name for name in task.methods if name != "base" and name not in omitted]
    probe = len(options) > 1 and "probe" not in omitted
    actions = {}
    if probe:
        actions["probe"] = Action("probe", stage="diagnosis", diagnostic=True)
    for name in options:
        if name == task.design:
            action = Action("invention", level="architecture")
        elif name == task.routing:
            action = Action("routing", level="implementation")
        elif name == "expand":
            action = Action("acquisition", source="descriptions")
        else:
            action = Action("tuning")
        actions[name] = action

    def propose(context: Development) -> list[Proposal]:
        tried = {row["method"] for row in context.history}
        if probe and not tried:
            return [Proposal({"method": "probe"}, Route("probe", expected_gain=0.1))]
        scores = [
            float(row["search"]["candidate"])
            for row in context.history
            if row["method"] != "probe" and "candidate" in row["search"]
        ]
        # The empirical ceiling is only a development stopping rule.
        if scores and max(scores) >= 0.95 and arm != "without_ceiling":
            return []
        informed = False
        if probe and context.history:
            finding = context.history[0]["search"].get("evidence", {}).get("probe")
            if finding:
                informed = finding["gain"] > 0 and finding["fixed"] > 0 and not finding["broken"]
        # A poor standalone replacement suggests a gated architecture. A
        # promising one motivates a direct combination with the incumbent.
        priority = [task.design, task.routing] if informed else [task.routing, task.design]
        if "expand" in options:
            priority.insert(1, "expand")
        ranking = [
            k for k in dict.fromkeys([*priority, *options]) if k in options and k not in tried
        ]
        return [
            Proposal({"method": key}, Route(key, expected_gain=0.1 / (i + 1)))
            for i, key in enumerate(ranking)
        ]

    inquiries = {}
    if "expand" in options:
        snapshot = Snapshot("scipy", {"descriptions": digest(task.shared)}, {"dollars": 0})
        inquiries["expand"] = Inquiry(
            "descriptions",
            snapshot.version,
            "document",
            respondent="scipy",
            maximum={"dollars": 0, "seconds": 1},
            expires_at=4102444800,
            retention=86400,
            fields={"document": "descriptions"},
            allow=("document",),
            permitted=True,
            operational=True,
            handler=snapshot,
        )
    return DiscoverySpec(
        "offline-v1",
        "study",
        actions=actions,
        propose=propose,
        probes={"probe": Probe("probe", ("stage",))} if probe else {},
        sources={"descriptions": inquiries["expand"].version} if inquiries else {},
        inquiries=inquiries,
    )


class Investigation:
    def __init__(
        self,
        domain: str,
        name: str,
        source: Source,
        panels: dict[str, list[str]],
        *,
        wheel: Path = DEFAULT_WHEEL,
    ):
        self.domain, self.name, self.source = domain, name, source
        self.panels = MappingProxyType({key: tuple(values) for key, values in panels.items()})
        check_partitions(self.panels)
        self.design = DOMAINS[domain]
        self.seeds = self.design.seeds
        training = {k: source.records[k] for k in self.panels["training"]}
        start = perf_counter_ns()
        self.app: Application = (
            Research(training, None, arm=name, wheel=wheel, isolated=True)
            if domain == "self"
            else APPLICATIONS[domain](training, source.shared)
        )
        self.attempts = [
            record(
                name,
                "setup",
                "prepare",
                perf_counter_ns() - start,
                details={"training": digest(self.panels["training"])},
            )
        ]
        self.selection: Record = {}
        self.evidence: Record = {}
        self.selected = "base"
        self._locked: str | None = None
        self._invalid = False
        self._held = iter(
            [
                (stage, key, seed)
                for stage in PANELS
                for key in self.panels[stage]
                for seed in self.seeds
            ]
        )

    def _invalidate(self, reason: str) -> Never:
        self._invalid = True
        raise ValueError(reason)

    def _ready(self, method: str, phase: str = "development") -> None:
        if isinstance(self.app, Predictive):
            seeds = self.seeds if phase in PANELS else self.seeds[:1]
            self.app.prepare(method, [stream_seed(phase, s) for s in seeds])
        if isinstance(self.app, (Software, Retrieval)):
            self.app.prepare(method)

    def _regime(self, phase: str, entity: str) -> str:
        pos = self.panels[phase].index(entity)
        return REGIMES[pos % len(REGIMES)]

    def observe(self, phase: str, entity: str, method: str, seed: int) -> Record:
        # Reject requests before reading the case, preparing a model or calling
        # the evaluator. A caller cannot catch the refusal and export a valid run.
        if self._invalid or type(seed) is not int:
            self._invalidate("invalid investigation or seed")
        if phase in PANELS:
            if self._locked is None:
                self._invalidate("final measurements require sealed selection")
            if (
                method != self._locked
                or self.selected != self._locked
                or (phase, entity, seed) != next(self._held, None)
            ):
                self._invalidate("unauthorized or repeated final exposure")
        elif self._locked is not None:
            self._invalidate("attempted tuning after selection")
        elif phase not in DEVELOPMENT or entity not in self.panels[phase] or seed != self.seeds[0]:
            self._invalidate("unauthorized measurement")
        if (
            len(self.attempts) + len(self.app.preparation.get("history", [])) >= CAPS["calls"]
            or sum(r["ns"] for r in self.attempts) >= CAPS["seconds"] * 1e9
        ):
            raise RuntimeError("predeclared resource cap exhausted")
        item = self.source.records[entity]
        if self.domain == "self":
            item = self._regime(phase, entity), item
        start = perf_counter_ns()
        op = self.app.alternative[0] if method == "probe" else method
        try:
            self._ready(op, phase)
            outcome = self.app.evaluate(op, entity, item, stream_seed(phase, seed))
            outcome["stream_seed"] = stream_seed(phase, seed)
            score = outcome.pop("score")
            status = "ok"
        except (TimeoutError, ArithmeticError, ValueError) as exc:
            status = "timeout" if isinstance(exc, TimeoutError) else "invalid"
            outcome = {"error": type(exc).__name__}
            score = 0.0
        row = record(
            self.name,
            phase,
            method,
            perf_counter_ns() - start,
            entity=entity,
            seed=seed,
            status=status,
            score=score,
            details=outcome,
        )
        self.attempts.append(row)
        return row

    def _measure(self, method: str, phase: str) -> float:
        return fmean(
            self.observe(phase, x, method, self.seeds[0])["score"] for x in self.panels[phase]
        )

    def static(self) -> None:
        """Fixed strategy or a predeclared development tournament. Audit never chooses."""
        options: tuple[str, ...]
        if self.domain == "self":
            options = (self.name,)
        elif self.name == "incumbent":
            options = ("base",)
        else:
            options = self.app.expert if self.name == "expert" else self.app.alternative
        scores = {m: self._measure(m, "development") for m in options}
        self.selected = max(scores, key=lambda key: scores[key])
        audit_score = self._measure(self.selected, "audit")
        self.selection = {
            "path": "fixed" if len(options) == 1 else "tuned",
            "development": scores,
            "audit_score": audit_score,
            "verified": audit_score >= self.design.target,
            "candidate": self.selected,
            "declined": False,
        }

    def _evaluate(
        self,
        config: Mapping[str, Any],
        cohort: Cohort,
        *,
        information: Mapping[str, Any] | None = None,
    ) -> Batch:
        phase = cohort.name.split("-")[0]
        if config["method"] == "expand" and self.name in (*ABLATIONS, "discovery"):
            if not information or information["reference"] != digest(self.app.shared):
                raise PermissionError("unavailable description snapshot")
            self.evidence["acquired"] = dict(information)
        observed = [
            self.observe(phase, case.case_id, config["method"], self.seeds[0])
            for case in cohort.cases
        ]
        evidence = {}
        if phase == "development" and config["method"] == "probe":
            reference = [r for r in self.attempts if r["phase"] == phase and r["method"] == "base"][
                -len(observed) :
            ]

            def observations(rows: list[Record]) -> list[Observation]:
                return [
                    Observation(
                        key.case_id,
                        key.case_id,
                        {"quality": row["score"]},
                        failure=row["score"] < self.design.target,
                    )
                    for key, row in zip(cohort.cases, rows, strict=True)
                ]

            alternate = (
                observed[1:] + observed[:1] if self.name == "shuffled_diagnosis" else observed
            )
            assessment = diagnose(
                observations(reference),
                probes=[Probe("replace", ("stage",))],
                results={"replace": observations(alternate)},
                census=True,
            )
            evidence["probe"] = assessment["probes"]["replace"]
            self.evidence.update(evidence)
        return Batch(
            [{"quality": r["score"], "valid": int(r["status"] == "ok")} for r in observed],
            actual={"evaluations": len(observed), "dollars": 0},
            evidence=evidence,
        )

    def host(self) -> Host:
        def cohort(key: str, n: int = 0) -> Cohort:
            ids = self.panels[key]
            cases = ids if key in ("development", "audit") else ids[n * 3 : n * 3 + 3]
            return Cohort(f"{key}-{n}", tuple(Case(k, {"input": digest(k)}) for k in cases))

        cohorts = Cohorts(
            cohort("development"),
            tuple(cohort("confirmation", i) for i in range(3)),
            tuple(cohort("verification", i) for i in range(3)),
            (cohort("audit"),),
            seed=self.seeds[0],
        )
        metric = Metric(
            "quality",
            "score",
            "maximize",
            self.design.metric,
            self.domain,
            "independent",
            "v1",
            bounds=(0, 1),
        )
        valid = Metric(
            "valid",
            "fraction",
            "maximize",
            "complete & valid",
            self.domain,
            "checker",
            "v1",
            bounds=(0, 1),
        )
        goal = Goal(
            (Criterion(metric), Criterion(valid, role="constraint", kind="level", target=1))
        )
        discovery = (
            registration(self.app, self.name)
            if self.name in (*ABLATIONS, "discovery", "learner", "without_transfer")
            else None
        )
        probe = bool(discovery and "probe" in discovery.actions)
        choices = list(self.app.methods) + (["probe"] if probe else [])
        costs = {
            stage: {"dollars": 0, "seconds": 12, "evaluations": 24}
            for stage in ("search", "confirmation", "verification", "audit")
        }
        return Host(
            "study-" + self.domain,
            {"method": "base"},
            Scope({"method": choices}),
            cohorts,
            self._evaluate,
            {"quality": metric, "valid": valid},
            {"dollars": 0, "evaluations": CAPS["calls"], "seconds": CAPS["seconds"]},
            costs,
            goal=goal,
            census=True,
            discovery=discovery,
            max_rounds=3 + int(probe),
            cases_id=self.source.root,
            evaluator_id=self.domain + "-v1",
            search="adaptive" if self.name == "adaptive" else "grid",
        )

    def session(self) -> None:
        host = self.host()
        request = Request()
        with TemporaryDirectory() as temp:
            if host.discovery:
                client = Discovery(temp, {"host": host}, role="mutate")
                preview = client.preview("host", request)
                if not preview["ready"]:
                    raise ValueError(preview["questions"])
                result = client.run("host", request, request_id="trial", plan_root=preview["root"])
                # Public reports identify the host's registered artifacts by
                # digest. Resolve only our own finite, non-secret method catalog.
                catalog = {
                    digest({"method": key}): {"method": key} for key in (*self.app.methods, "probe")
                }
                for ref in ("active", "recommended"):
                    if result[ref]:
                        result[ref] = catalog[result[ref]["root"]]
                for row in result["rounds"]:
                    row["config"] = catalog[row["config"]["root"]]
            else:
                with Sessions(temp, host) as controller:
                    preview = controller.plan(request)
                    if not preview["ready"]:
                        raise ValueError(preview["questions"])
                    result = controller.start("trial", Request(expected_plan=preview["root"]))
        if result["active"] != host.initial or result["status"] != "completed":
            raise ValueError("unexpected live change or incomplete investigation")
        candidate = result["recommended"]
        accepted = bool(candidate and result["audit"] and result["audit"]["qualified"])
        self.selected = candidate["method"] if accepted else "base"
        self.selection = dict(
            path="discovery" if host.discovery else self.name,
            candidate=candidate["method"] if candidate else None,
            verified=accepted,
            declined=not accepted,
            development_evidence=self.evidence,
            plan=preview["root"],
            stop=result["reason"],
            spent=result["spent"],
            audit=result["audit"],
            rounds=[
                {
                    k: r[k]
                    for k in (
                        "method",
                        "config",
                        "search",
                        "confirmation",
                        "verification",
                        "qualified",
                    )
                    if k in r
                }
                for r in result["rounds"]
            ],
        )

    def select(self) -> None:
        if self._invalid or self._locked is not None:
            self._invalidate("invalid or repeated selection")
        start = perf_counter_ns()
        if self.name in (*ABLATIONS, "discovery", "learner", "without_transfer", "grid") or (
            self.name == "adaptive" and self.domain != "self"
        ):
            self.session()
        else:
            self.static()
        for phase in PANELS:
            self._ready(self.selected, phase)
        if isinstance(self.app, Predictive):
            self.app.seal()
        overhead = perf_counter_ns() - start - sum(r["ns"] for r in self.attempts[1:])
        self.attempts.append(record(self.name, "selection", self.selected, overhead))
        self.selection["invoices"] = digest([r["receipt"] for r in self.attempts])
        self.selection["prepared"] = digest(self.app.preparation)
        self.selection["root"] = digest(self.selection)
        self._locked = self.selected

    def export(self) -> Record:
        if self._invalid or self._locked != self.selected:
            raise ValueError("invalid investigation or changed selection")
        row = dict(
            name=self.name,
            baseline="base",
            selected=self.selected,
            selection=self.selection,
            access=digest(self.panels),
            limits=CAPS,
            calls=len(self.attempts),
            attempts=self.attempts,
            preparation=self.app.preparation,
            ns=sum(r["ns"] for r in self.attempts),
        )
        audit(row, self.panels, self.seeds, require_origin=True)
        return row

    def close(self) -> None:
        if isinstance(self.app, Research):
            self.app.close()
