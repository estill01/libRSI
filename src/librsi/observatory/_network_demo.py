"""A local HTTP Exchange, two applications and one revocable lesson."""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..discovery.knowledge import Catalog
from ..exchange import Client, Contribution, Observation, Registry, assess, interval
from ..exchange.bridge import Measure, MeasurementProgress, MeasurementStatus
from ..exchange.portable import Fact, Knowledge, evaluate, replay
from ..exchange.recipient import Agent, Candidate, Grant, Impact, Policy
from ..exchange.watch import Watch
from ..resources import Budget, Ledger
from ..sessions import Batch, Case, Cohort, Cohorts, Host, Request, Sessions
from ._demo_session import interrupted
from ._packing import COST, GROUPS, SETTINGS, TASK, _loopback, contribute, observe, panel, register
from .contracts import Context, Demo, Outcome

_PILOT = 16
_SESSION_CASES = 12
_SESSION_LIMIT = 2 * _SESSION_CASES * 4
_A = "A · Packing lab"
_B = "B · Dispatch"
_RULE = "Pack the highest value first"
_LIMITATION = (
    "Generated orders, a simulated price schedule and two applications in one organization. "
    "The exact scores measure these cases only."
)
# The recipient requires a positive lower bound above five percentage points
# and charges for both its initial trial and the prespecified monitoring window.
_LOCAL = replace(SETTINGS, min_gain=0.05, uses=1800, min_groups=GROUPS)


def _meter(groups: int) -> Ledger:
    n = 2 * groups
    return Ledger(Budget(evaluations=n, max_cost_usd=n * COST, model_calls=0))


def _point(label: str, gain: float, phase: str) -> dict[str, Any]:
    return dict(
        label=label,
        metric="Gain in share of optimal value",
        value=100 * gain,
        unit="pp",
        direction="max",
        phase=phase,
    )


def _rule(package: str) -> Knowledge:
    """A bounded condition independently agreed on by both synthetic applications."""
    return Knowledge.from_dict(
        dict(
            schema=1,
            package=package,
            version=1,
            inputs={"capacity": {"type": "int", "unit": "weight", "definition": "capacity-v1"}},
            nodes={"fits": ["eq", "capacity", 24]},
            claims=[
                dict(
                    id="same-capacity",
                    kind="requirement",
                    node="fits",
                    statement="The recipient can pack 24 units of weight.",
                )
            ],
        )
    )


def _session_host(path: Path, ctx: Context) -> Host:
    """Meter the same host's local investigation independently of transfer trials."""
    host = register(path, "north")

    def evaluate_orders(config: Mapping[str, Any], cases: Cohort, *, ledger: Ledger) -> Batch:
        result = []
        for case in cases.cases:
            ctx.checkpoint()
            # Sessions retains the arm ledger even when no Batch returns.
            # The invoice below is inclusive of those per-order charges.
            ledger.charge(evaluations=1, cost_usd=COST)
            result.append({"quality": observe(config, case).value})
        return Batch(result, actual={"evaluations": len(result), "dollars": COST * len(result)})

    cap = {"evaluations": _SESSION_LIMIT, "dollars": COST * _SESSION_LIMIT}
    stages = {
        k: {"evaluations": 2 * _SESSION_CASES, "dollars": 2 * COST * _SESSION_CASES}
        for k in host.costs
    }
    return replace(
        host, evaluate=evaluate_orders, costs=stages, caps=cap, version="metered-packing-v1"
    )


def _fresh_cases(host: Host, phase: str) -> Host:
    """Independent, predeclared comparisons. The authorized host keeps its pinned panels."""

    def split(name: str) -> Cohort:
        return panel(f"{phase}-{name}", count=_SESSION_CASES, skew=phase == "fallback")

    return replace(
        host,
        cohorts=Cohorts(
            split("development"),
            (split("confirmation"),),
            (split("verification"),),
            (split("audit"),),
        ),
    )


def _displacement_cases(cohort: Cohort) -> int:
    """Describe a private input pattern without inspecting any scores."""
    capacity = TASK.features["capacity"]
    return sum(
        max(case.payload, key=lambda item: item[1])[0] == capacity
        and max(case.payload, key=lambda item: item[1] / item[0])[0] < capacity
        for case in cohort.cases
    )


class _Study:
    """The demonstration observes both applications. Only the registry connects them."""

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx
        self.origin = _meter(_PILOT + GROUPS)
        self.origin_returned = 0
        self.north = _meter(2 * GROUPS)
        self.decisions: dict[str, dict[str, Any]] = {}
        self.windows: dict[str, dict[str, Any]] = {}
        self._window: (
            tuple[MeasurementProgress, Callable[[MeasurementStatus], None], int | float] | None
        ) = None

    def usage(self) -> dict[str, int | float]:
        a, b = self.origin.usage, self.north.usage
        bills = [row["charges"] for row in self.decisions.values()]
        return dict(
            evaluations=a["evaluations"] + b["evaluations"] + sum(r["evaluations"] for r in bills),
            scenario_usd=round(a["cost_usd"] + b["cost_usd"] + sum(r["dollars"] for r in bills), 2),
            cost_usd=0,
            model_calls=0,
        )

    def progress(self, name: str) -> MeasurementProgress:
        def report(status: MeasurementStatus) -> None:
            at_exit = status.stage in ("settled", "stopped")
            if not at_exit and (
                status.entered % 256 or status.entered == status.prepaid_evaluations
            ):
                return
            public = status.to_dict()
            public["prepaid_scenario_usd"] = public.pop("cost_usd")
            if at_exit:
                self._window = None
                self.windows[name] = public
            self.ctx.emit(
                "stage",
                f"B · {name} measurements · {status.stage}",
                f"{status.prepaid_evaluations} calls prepaid. {status.returned} returned, "
                f"{status.failed} failed and {status.suppressed} were suppressed. "
                "Eligibility and withdrawal are checked separately after measurement.",
                actor=_B,
                source="MeasurementProgress",
                evidence={"window": name, **public},
                usage=self.usage(),
            )

        progress = MeasurementProgress(on_update=report)
        self._window = progress, report, self.north.usage["evaluations"]
        return progress

    def report_stop(self) -> None:
        # Cancellation during a progress notification detaches that observer.
        # The native window still records its final suppressed callback count.
        if self._window is not None:
            progress, report, prior = self._window
            status = progress.cached()
            if status.stage == "stopped":
                report(status)
            elif status.stage == "waiting":
                # A debit can survive a failed reservation commit. No callback
                # gets dispatched until after that commit opens the window.
                prepaid = self.north.usage["evaluations"] - prior
                self.report_prepayment(_B, "B stopped before measurements began", prepaid, 0)

    def report_prepayment(
        self, actor: str, title: str, prepaid: int | float, returned: int
    ) -> None:
        if prepaid:
            self.ctx.emit(
                "checkpoint",
                title,
                f"{prepaid} evaluations prepaid at simulated rates. "
                f"{returned} returned before the stop.",
                actor=actor,
                source="Ledger.usage",
                evidence=dict(prepaid_evaluations=prepaid, returned=returned),
                usage=self.usage(),
                disposition="hold",
            )

    def compare(self, config: Mapping[str, Any], case: Case) -> Observation:
        self.ctx.checkpoint()
        return observe(config, case)

    def plan(self, directory: Path, host: Host, phase: str) -> None:
        from .native import Native

        self.ctx.checkpoint()
        profile = directory / phase
        with Sessions(profile, host) as sessions:
            try:
                report = sessions.start("packing", Request())
                history = sessions.replay("packing")
                [trial] = history["decisions"]
                method = trial["chosen"]
                expected = "density" if phase == "advised" else "value"
                used = (trial.get("policy") or {}).get("source") == "exchange"
                if (
                    method != expected
                    or used != (phase == "advised")
                    or report["active"] != report["baseline"]
                ):
                    raise RuntimeError(
                        "The observed choice or deployment differs from the authorized scope"
                    )
                reader = Native(profile)
                [record] = reader.view()["journals"]
                decision = reader.read(record["id"])["events"][-1]["evidence"]["decision"]
                charges = decision["invoice"]["spent"]
                if not decision["invoice"]["complete"] or charges != history["invoice"]["spent"]:
                    raise RuntimeError("Unresolved or inconsistent session charge")
            except BaseException:
                interrupted(self.ctx, sessions, "packing", f"B · {phase} session", self.usage())
                raise
        self.decisions[phase] = dict(
            method=method,
            exchange_advice=used,
            charges=charges,
            audit_supported=decision["audit_supported"],
            reason=decision["reason"],
        )
        titles = {
            "control": "Before permission, B tests the local value rule",
            "advised": "The approved lesson changes B’s next experiment",
            "fallback": "After withdrawal, B returns to the local search order",
        }
        detail = (
            "The value-first rule heads the menu again. On these shifted orders the original "
            "input order already fills the box optimally, so the requested gain is infeasible."
            if phase == "fallback"
            else "The host tests value per unit weight first under the local lease."
            if used
            else "The unaided planner ranks value first under its registered prior."
        )
        self.ctx.emit(
            "decision",
            titles[phase],
            detail + " The local experiment compares against input order. "
            f"{charges['evaluations']} evaluations cost ${charges['dollars']:.2f} at simulated rates.",
            actor=_B,
            source="Sessions.replay · Discovery",
            disposition=decision["reason"],
            evidence={"phase": phase, "decision": decision, **self.decisions[phase]},
            usage=self.usage(),
            limitation="Each session has fresh orders. The paired trial measures the difference between methods.",
        )

    def observe_panel(self, actor: str, phase: str) -> Measure:
        count = 0

        def measure(config: Mapping[str, Any], case: Case) -> Observation:
            nonlocal count
            if count % 256 == 0:
                self.ctx.emit(
                    "stage",
                    phase,
                    f"{count // 2} of {GROUPS} pairs complete. The full panel is prepaid.",
                    actor=actor,
                    source="Ledger.usage",
                    usage=self.usage(),
                    evidence={"completed_pairs": count // 2, "planned_pairs": GROUPS},
                )
            self.ctx.checkpoint()
            result = observe(config, case)
            count += 1
            self.origin_returned += 1
            return result

        return measure

    def hold(self, summary: str) -> Outcome:
        return Outcome(
            title="Keep the current packing rule",
            summary=summary,
            decision="hold",
            baseline=_RULE,
            active="No deployment",
            limitation=_LIMITATION,
            next_step="Review the failed check before requesting a new study.",
            usage=self.usage(),
        )

    def investigate(self, catalog: Catalog, writer: Client) -> Contribution | None:
        ctx = self.ctx
        # Screen on a pilot. Only fresh, independently generated development
        # observations receive expiring grants to the local private registry.
        pilot = panel("origin-pilot", count=_PILOT)
        results = {}
        for rule in ("value", "density"):
            ctx.checkpoint()
            self.origin.charge(evaluations=_PILOT, cost_usd=_PILOT * COST)
            values = []
            for case in pilot.cases:
                ctx.checkpoint()
                values.append(observe({"rule": rule}, case).value)
                self.origin_returned += 1
            results[rule] = statistics.mean(values)
        gain = results["density"] - results["value"]
        ctx.emit(
            "experiment",
            "A compares two ways to fill a box",
            f"Sorting by value per unit weight changed the share of optimal value "
            f"by {100 * gain:+.1f} percentage points in {_PILOT} pilot orders.",
            actor=_A,
            source="Exact integer packing solver",
            evidence={"pilot": results, "groups": _PILOT},
            sample=_point("A pilot", gain, "candidate"),
            usage=self.usage(),
            disposition="observed",
        )
        if gain <= 0:
            return None
        self.origin.charge(evaluations=2 * GROUPS, cost_usd=2 * GROUPS * COST)
        lesson = contribute(
            catalog,
            writer,
            int(time.time()),
            measure=self.observe_panel(_A, "A checks the idea on fresh orders"),
        )
        study = lesson.package.evidence
        lower, upper = interval(study, TASK.span)
        passed = lower > 0.1 and not study.failures and not study.breaches
        ctx.emit(
            "finding",
            "A measures the gain on a separate set of orders",
            f"{100 * study.gain:+.1f} percentage points across {study.groups} orders. "
            "A requires the lower confidence bound to exceed 10 points.",
            actor=_A,
            source="Contribution.prepare · interval",
            evidence={"study": study.to_dict(), "lower": lower, "upper": upper, "threshold": 0.1},
            sample=_point("A check", study.gain, "qualification"),
            usage=self.usage(),
            disposition="verified" if passed else "hold",
            limitation="The test covers ordinary orders. One very valuable item may change the result.",
            next_step="Request a publication review." if passed else "Keep this result local.",
        )
        return lesson if passed else None

    def share(self, catalog: Catalog, writer: Client, editor: Client, lesson: Contribution) -> None:
        ctx = self.ctx
        request = lesson.submit(catalog, writer, disclose=True)
        if request.state != "pending" or editor.get(request.root).package != lesson.package:
            raise RuntimeError("The review copy did not match the submitted lesson")
        ctx.emit(
            "network",
            "A sends a summary for review",
            "Only the method, comparison, limitations and aggregate cross the loopback connection. "
            "The original orders, individual scores and local grants stay with A.",
            actor=_A,
            source="Contribution.submit · Client.get",
            disposition=request.state,
            evidence={"package": request.root, "terms": lesson.package.terms},
        )
        editor.review(request.root, approve=True, reason="Authorized synthetic packing comparison")
        knowledge = _rule(request.root)
        ctx.checkpoint()
        writer.submit_knowledge(knowledge, disclose=True)
        review = editor.knowledge(request.root, pending=True, expected_root=knowledge.root)
        if review.knowledge != knowledge:
            raise RuntimeError("The submitted applicability rule changed")
        ctx.checkpoint()
        result = editor.review_knowledge(
            request.root, knowledge.root, approve=True, reason="Checked capacity definition"
        )
        ctx.emit(
            "network",
            "The registry publishes a reviewed result and a capacity check",
            "A separate curator approves this generated example. No executable code is exchanged.",
            actor="Exchange",
            source="Client.review · Client.review_knowledge",
            disposition=result.state,
            evidence={"package": request.root, "rule": result.root},
        )

    def receive(self, directory: Path, reader: Client, watch: Watch) -> Outcome | Impact:
        ctx = self.ctx
        if watch.poll(reader).status != "complete":
            raise RuntimeError("Could not complete the initial registry scan")
        incoming = watch.pending()
        if not incoming:
            return self.hold("No current result met B’s local screening rules.")
        root = incoming[0].package
        # B obtains the release through its own network client. The expected
        # graph is derived from B's local contract, never trusted on first use.
        publication = reader.knowledge(root, expected_root=_rule(root).root)
        fact = Fact(
            value=TASK.features["capacity"],
            unit="weight",
            definition="capacity-v1",
            revision="v1",
            status="observed",
        )
        candidate = Candidate(
            knowledge=publication.knowledge,
            expected_root=_rule(root).root,
            registered=True,
            success_probability=0.8,
            facts={"capacity": fact},
        )
        release = reader.get(root)
        knowledge = publication.knowledge
        mismatch = {"capacity": replace(fact, definition="other-capacity-v1")}
        refused = evaluate(knowledge, mismatch, release=release)
        matched = evaluate(knowledge, {"capacity": fact}, release=release)
        if (
            refused.verdict != "inapplicable"
            or matched.verdict != "clear"
            or not replay(knowledge, mismatch, refused, release=release)
            or not replay(knowledge, {"capacity": fact}, matched, release=release)
        ):
            return self.hold(
                "The recipient could not reproduce the rule's applicability conditions."
            )
        ctx.emit(
            "network",
            "B finds the publication over HTTP",
            "B checks the rule against its own equipment. The registry learns the query family "
            "and requested package. Local facts, targets, budgets and orders stay with B.",
            actor=_B,
            source="Watch.pending · Client.knowledge",
            evidence={"package": root, "rule": publication.root, "changes": incoming[0].causes},
        )
        path = directory / "study.db"
        host = _session_host(path, ctx)
        ctx.emit(
            "decision",
            "The same number needs the same definition",
            "Changing only the meaning of capacity made the published condition inapplicable. "
            "B replayed both checks privately and kept the matching definition.",
            actor=_B,
            source="Knowledge · evaluate · replay",
            disposition=matched.verdict,
            evidence={
                "changed_definition": refused.verdict,
                "registered_definition": matched.verdict,
                "replayed": True,
            },
        )
        self.plan(directory, _fresh_cases(host, "control"), "control")
        policy = Policy(
            destination=reader.destination,
            expires_at=int(time.time()) + 3600,
            max_cost_usd=2 * _LOCAL.trial_cost,
            max_screens=1,
            max_monitors=1,
            monitor_cost_usd=_LOCAL.trial_cost,
        )
        args = reader, host, _LOCAL
        with Agent(path, profile="north") as agent:
            decision = agent.screen(
                *args, study_id="packing", policy=policy, candidates=[candidate]
            )
            ctx.emit(
                "decision",
                "B decides whether a private trial is worth the cost",
                "B requires a gain above five points and enough projected value to fund a "
                "trial and a follow-up. The 80% success assumption is illustrative.",
                actor=_B,
                source="Agent.screen",
                disposition=decision.action,
                evidence={
                    "decision": decision.root,
                    "rule_verdict": decision.options[-1].verdict,
                    "reasons": decision.options[-1].reasons,
                    "forecast_net_scenario_usd": decision.net_usd,
                    "limit_scenario_usd": policy.max_cost_usd,
                    "min_gain": _LOCAL.min_gain,
                },
            )
            if decision.action != "trial":
                return self.hold("B declined a local trial under its current policy.")

            def grant(action: str, cohort: Cohort | None = None) -> Grant:
                return Grant(
                    action=action,
                    decision=decision.root,
                    expires_at=policy.expires_at,
                    panel=cohort.root if cohort else None,
                    basis="generated" if cohort else None,
                )

            fresh = panel("north-trial")
            trial = agent.trial(
                *args,
                study_id="packing",
                grant=grant("trial", fresh),
                candidate=candidate,
                panel=fresh,
                ledger=self.north,
                measure=self.compare,
                progress=self.progress("trial"),
            )
            ctx.emit(
                "finding",
                "B measures the result independently",
                f"{100 * trial.observed.gain:+.1f} percentage points on "
                f"{trial.observed.groups} fresh orders. The result stays local.",
                actor=_B,
                source="Agent.trial",
                evidence=trial.to_dict(),
                sample=_point("B trial", trial.observed.gain, "qualification"),
                usage=self.usage(),
                disposition=trial.status,
                limitation="Dollar values are conditional projections using simulated prices.",
                next_step="Check for drift before further use."
                if trial.status == "eligible"
                else "Keep the original rule.",
            )
            if trial.status != "eligible":
                return self.hold("B's independent comparison did not qualify the method.")
            bound = agent.bind(
                *args, study_id="packing", current=lambda: candidate, grant=grant("advise")
            )
            if not bound.discovery or not bound.discovery.advice:
                raise RuntimeError("No advice lease was returned")
            advice = bound.discovery.advice
            if not advice.permitted():
                return self.hold("The local advice grant is no longer valid.")
            ctx.emit(
                "decision",
                "B permits advice for future research",
                "This separate local grant can change the order of future experiments. "
                "It grants no deployment authority.",
                actor=_B,
                source="Agent.bind · MethodAdvice.permitted",
                disposition="approved",
                evidence={"advice_permitted": True, "deployed": False},
            )
            self.plan(directory, bound, "advised")
            shifted = panel("north-shift", skew=True)
            drift = agent.monitor(
                *args,
                study_id="packing",
                window_id="large-item",
                grant=grant("monitor", shifted),
                candidate=candidate,
                panel=shifted,
                ledger=self.north,
                measure=self.compare,
                progress=self.progress("monitor"),
            )
            allowed = advice.permitted()
            renewal_denied = False
            if drift.status == "withdraw":
                try:
                    agent.bind(
                        *args, study_id="packing", current=lambda: candidate, grant=grant("advise")
                    )
                except PermissionError:
                    renewal_denied = True
        # Verify the observed consequence in a freshly reopened journal.
        with Agent(path, profile="north") as reopened:
            audit = reopened.audit("packing")
        revoked = bool(audit["revocation"])
        if audit["impact"] != trial.to_dict() or audit["monitors"][0]["impact"] != drift.to_dict():
            raise RuntimeError("Study evidence did not survive reopening")
        ordinary, changed = _displacement_cases(fresh), _displacement_cases(shifted)
        ctx.emit(
            "finding",
            "A change in order mix tests B’s advice",
            f"{100 * drift.observed.gain:+.1f} percentage points. A dense, lighter item could "
            f"displace a box-filling highest-value item in {changed} of {GROUPS} orders, "
            f"up from {ordinary} of {GROUPS}. The capacity still matches.",
            actor=_B,
            source="Agent.monitor · Agent.audit",
            evidence={
                **drift.to_dict(),
                "advice_permitted": allowed,
                "renewal_denied": renewal_denied,
                "revoked": revoked,
                "possible_displacement": {"trial": ordinary, "monitor": changed},
            },
            sample=_point("B drift", drift.observed.gain, "monitor"),
            usage=self.usage(),
            disposition=drift.status,
            limitation="This input pattern suggests a narrower condition. It needs a fresh test.",
            next_step="Report the aggregate if the adverse evidence is confirmed.",
        )
        if drift.status != "withdraw" or drift.observed.gain >= 0:
            return self.hold("The new order mix did not establish the expected counterexample.")
        if allowed or not revoked or not renewal_denied:
            raise RuntimeError("Advice remained active after withdrawal")
        self.plan(directory, _fresh_cases(host, "fallback"), "fallback")
        receipt = reader.replicate(root, drift.observed, disclose=True)
        ctx.emit(
            "network",
            "B shares the counterexample",
            "B’s publication grant covers only the follow-up aggregate. "
            "The earlier positive trial and both sets of orders remain private.",
            actor=_B,
            source="Client.replicate",
            evidence={"package": receipt.root, "report": drift.observed.to_dict()},
            disposition=receipt.state,
        )
        return trial

    def finish(
        self,
        writer: Client,
        reader: Client,
        watch: Watch,
        catalog: Catalog,
        lesson: Contribution,
        trial: Impact,
    ) -> Outcome:
        ctx = self.ctx
        root = lesson.package.root("origin")
        current = writer.get(root)
        review = assess(current, SETTINGS)
        if (
            watch.poll(reader).status != "complete"
            or review.decision != "hold"
            or len(current.replications) != 1
            or current.replications[0].actor != "north"
        ):
            raise RuntimeError("Could not confirm the contradictory evidence")
        ctx.emit(
            "decision",
            "A reconsiders the publication",
            "B’s adverse report blocks further recommendations. It counts as evidence from "
            "another application within the same organization.",
            actor=_A,
            source="Client.get · assess",
            evidence=review.to_dict(),
            disposition=review.decision,
        )
        catalog.revoke(lesson.roots[0], destination=writer.destination)
        ctx.checkpoint()
        retired = lesson.reconcile(catalog, writer, root=root)
        if not retired or retired.state != "withdrawn":
            raise RuntimeError("The registry did not acknowledge withdrawal")
        # Missing from one page does not imply withdrawal. Watch confirms the
        # previous root against the server in a separate verification pass.
        scan = watch.poll(reader)
        if scan.reason == "verify":
            scan = watch.poll(reader)
        changes = [reason for change in watch.pending() for reason in change.causes]
        if scan.status != "complete" or "withdrawn" not in changes:
            raise RuntimeError("B did not confirm the withdrawal")
        ctx.emit(
            "network",
            "B confirms that A withdrew the lesson",
            "A explicitly propagates the revoked grant. Historical evidence remains available "
            "locally and no deployment took place.",
            actor=_B,
            source="Contribution.reconcile · Watch.poll",
            evidence={"package": root, "changes": changes},
            disposition=retired.state,
        )
        return Outcome(
            title="A useful packing rule failed after the order mix changed",
            summary="B verified A’s finding and used the rule to guide one experiment. "
            "The follow-up reversed the gain. B denied renewal and restored its local search "
            "order. A withdrew the publication.",
            decision="withdrawn",
            limitation=_LIMITATION,
            next_step="Test a narrower condition for orders with one dominant item.",
            baseline=_RULE,
            observed=f"A measured {100 * lesson.package.evidence.gain:+.1f} percentage points.",
            verified=(
                f"B measured {100 * trial.observed.gain:+.1f} points initially and "
                f"{100 * current.replications[0].evidence.gain:+.1f} after the change."
            ),
            approved="Research advice only, subsequently revoked",
            active="Original rule unchanged",
            usage=self.usage(),
            evidence={
                "transport": "loopback HTTP",
                "package": root,
                "watch_changes": changes,
                "publisher": lesson.package.evidence.to_dict(),
                "recipient_local_trial": trial.observed.to_dict(),
                "reported": [item.evidence.to_dict() for item in current.replications],
                "internal_reports": review.internal_reports,
                "external_reports": review.external_reports,
                "shared_state": retired.state,
                "local_investigations": self.decisions,
                "measurement_windows": self.windows,
                "deployed": False,
            },
            source="Exchange · Agent.audit · Watch.pending",
        )


def run(ctx: Context) -> Outcome:
    ctx.checkpoint()
    lab, dispatch = ctx.workdir / "lab", ctx.workdir / "dispatch"
    lab.mkdir()
    dispatch.mkdir()
    registry = Registry.create(ctx.workdir / "registry.db", name="Packing lab")
    study = _Study(ctx)
    with _loopback(registry) as origin, Catalog(lab / "catalog.db", profile="origin") as catalog:

        def client(actor: str, role: str = "contributor") -> Client:
            token = registry.grant(actor, organization="packing-lab", role=role)
            return Client(origin, token=token, destination=registry.info.destination)

        writer, reader, editor = client("origin"), client("north"), client("editor", "curator")
        watch = Watch.create(dispatch / "watch.db", destination=reader.destination, profile=_LOCAL)
        ctx.emit(
            "plan",
            "Two applications connect to a private local registry",
            "A wants more value in each box. B requires evidence on its own orders before "
            "using a suggestion. Scores come from exact solutions of generated problems.",
            actor="Exchange",
            source="Registry.create · Registry.grant",
            evidence={
                "transport": "loopback HTTP",
                "instances": ["origin", "north"],
                "curator": "editor",
                "models": [],
                "outbound": "method, workload, condition, aggregates",
                "private": "orders, individual scores, budgets, local decisions",
            },
        )
        try:
            lesson = study.investigate(catalog, writer)
        except BaseException:
            study.report_prepayment(
                _A,
                "A stopped during the packing comparison",
                study.origin.usage["evaluations"],
                study.origin_returned,
            )
            raise
        if lesson is None:
            return study.hold("A did not verify a sufficient improvement on generated orders.")
        study.share(catalog, writer, editor, lesson)
        try:
            result = study.receive(dispatch, reader, watch)
        except BaseException:
            study.report_stop()
            raise
        outcome = (
            result
            if isinstance(result, Outcome)
            else study.finish(writer, reader, watch, catalog, lesson, result)
        )
        registry.verify_log()
        return outcome


DEMO = Demo(
    key="network",
    title="Share a discovery between two applications",
    summary="Watch a packing shortcut travel over HTTP, succeed locally and fail after orders change.",
    capability="Network",
    objective="Improve the share of optimal value packed without exceeding the box capacity.",
    method="Compare packing rules, publish a reviewed aggregate, retest privately and monitor drift.",
    constraints=("Loopback only", "Separate local budgets", "Research advice only"),
    limits={
        "evaluations": 2 * (_PILOT + 3 * GROUPS) + 3 * _SESSION_LIMIT,
        "scenario_usd": (2 * (_PILOT + 3 * GROUPS) + 3 * _SESSION_LIMIT) * COST,
        "cost_usd": 0,
        "model_calls": 0,
    },
    workload="Synthetic orders, measured outcomes and simulated prices",
    run=run,
    requires=("uvicorn", "fastapi"),
)
