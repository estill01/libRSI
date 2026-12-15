"""A finite routing investigation with two offline reader fixtures and a local parser."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter
from typing import Any

from ..discovery import routing
from ..identity import FrozenMap, digest
from ..resources import Budget, Ledger
from ..sessions.metrics import Criterion, Goal, Metric, assess
from .contracts import Context, Demo, Outcome

type Panel = tuple[tuple[routing.Request, int], ...]
type Row = dict[str, Any]

# Work units price the fixture independently of elapsed time. Count each dispatch, format
# check and expert attempt in the same ledger, with an extra unit for a split.
_CHECK = "integer-cents-v1"
_PARSER = routing.Expert("parser", "deterministic", invoice={"compute_units": 1, "evaluations": 1})
_READER = routing.Expert(
    "reader",
    "model",
    revision="receipt-v1",
    effort=1,
    invoice={"compute_units": 8, "model_calls": 1, "tokens": 24, "evaluations": 1},
)
_CAREFUL = routing.Expert(
    "careful",
    "model",
    revision="receipt-v1",
    effort=2,
    invoice={"compute_units": 15, "model_calls": 1, "tokens": 48, "evaluations": 1},
)
_ROUTES = (_PARSER, _READER, _CAREFUL)
_FEATURES = {"lines": 0, "total_marker": 0}
_SPLIT = {"compute_units": 2}
_ACCURACY_FLOOR = 1
_MAX_DRIFT = 0.25
_ACCURACY = Metric(
    "accuracy",
    "fraction",
    "maximize",
    "Cents match the transaction",
    "Every assigned receipt",
    "receipt-v1",
    "Original amount",
    aggregation="rate",
)
_COST = Metric(
    "compute_units",
    "units",
    "minimize",
    "Dispatch, reader and format check",
    "Every assigned receipt",
    "receipt-v1",
    "Careful reader",
)
_GOAL = Goal(
    (
        Criterion(_COST),
        Criterion(_ACCURACY, role="constraint", kind="level", scope="case", target=_ACCURACY_FLOOR),
    )
)
_LIMITS = {
    "evaluations": 96,
    "compute_units": 1200,
    "fixture_calls": 80,
    "fixture_tokens": 3000,
    "model_calls": 0,
    "tokens": 0,
    "cost_usd": 0,
}
_LIMITATION = "The examples and work prices are synthetic. No external model or service ran."


def _money(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def _panel(window: str) -> Panel:
    """Generate separate transactions. Only the evaluator gets the expected cents."""
    series = ("calibration", "development", "qualification", "compact", "recovery").index(window)
    rows = []
    for i in range(8):
        amount = 10000 * (series + 1) + 149 * (i + 1)
        if i < 4:
            text = f"{'TOTAL' if i % 2 else 'Paid'} {_money(amount)}"
        else:
            tax = 75 + i
            lines = [f"Items {_money(amount)}", f"Tax {_money(tax)}"]
            if i % 2:
                lines = [" ".join(lines)]
            amount += tax
            marker = "T0TAL" if window == "calibration" else "TOTAL"
            lines.append(f"{marker} {_money(amount)}")
            if i == 4:
                lines.append("Change 0.50")
            text = (" " if window in {"compact", "recovery"} else "\n").join(lines)
        request = routing.Request(
            f"{window}-{i}",
            {"lines": len(text.splitlines()), "total_marker": "TOTAL" in text},
            {"text": text},
            group="tax" if i >= 4 else "plain",
        )
        rows.append((request, amount))
    return tuple(rows)


def _identity(expert: routing.Expert) -> Row:
    return dict(
        provider="offline-fixture" if expert.kind == "model" else "local",
        model=expert.name,
        revision=expert.revision,
        effort=expert.effort,
    )


def _read(expert: routing.Expert, payload: FrozenMap, ledger: Ledger) -> routing.Reply:
    """Each binding sees only the unlabelled input. No provider connection exists."""
    text = payload["text"]
    if expert == _CAREFUL:
        text = text.replace("T0TAL", "TOTAL")
    if expert.kind == "model":
        text = text.rsplit("TOTAL", 1)[-1]
    match = re.search(r"(\d+)\.(\d{2})", text)
    if match is None:
        raise ValueError("missing receipt amount")
    return routing.Reply(
        {
            "cents": int(match[1]) * 100 + int(match[2]),
            "reported": _identity(expert),
        }
    )


def _valid(payload: FrozenMap, value: Any, ledger: Ledger) -> bool:
    # The independent evaluator checks accuracy *after* dispatch.
    return type(value["cents"]) is int and value["cents"] >= 0


def _fixed(name: str) -> routing.Router:
    return routing.Router(_ROUTES, (), name, name, mandatory=(_CHECK,))


def _measurements(arm: routing.Arm) -> list[Row]:
    return [
        {
            "_id": o.decision.case,
            "accuracy": int(o.correct is True),
            "compute_units": o.decision.usage["compute_units"],
        }
        for o in arm.outcomes
    ]


def _receipt(arm: routing.Arm) -> Row:
    rows = arm.outcomes
    decisions = [o.decision for o in rows]
    names = Counter(d.requested for d in decisions)
    return dict(
        policy=arm.policy.root,
        correct=sum(o.correct is True for o in rows),
        count=len(rows),
        units=sum(d.usage["compute_units"] for d in decisions),
        dispatch_units=arm.policy.dispatch["compute_units"] * len(rows),
        attempts=[
            dict(
                requested=_identity(arm.policy.expert(name)),
                count=names[name],
                correct=sum(o.correct is True for o in rows if o.decision.requested == name),
                units=sum(d.usage["compute_units"] for d in decisions if d.requested == name),
                reported=next(
                    d.output["reported"].to_dict() for d in decisions if d.requested == name
                ),
            )
            for name in names
            if name is not None
        ],
        traces=digest([[o.decision.root, o.correct] for o in rows]),
    )


class _Study:
    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx
        # Model calls and tokens inside this ledger are bounded fixture invoices.
        # No provider is configured. Expose these in separate simulated counters.
        self.ledger = Ledger(
            Budget(
                evaluations=_LIMITS["evaluations"],
                compute_units=_LIMITS["compute_units"],
                model_calls=_LIMITS["fixture_calls"],
                tokens=_LIMITS["fixture_tokens"],
                max_cost_usd=0,
            )
        )
        self.runtime = routing.Runtime(
            self.ledger,
            {e.root: _read for e in _ROUTES},
            checks={_CHECK: _valid},
            budget=Budget(
                evaluations=1, compute_units=18, model_calls=1, tokens=48, max_cost_usd=0
            ),
        )

    @property
    def usage(self) -> Row:
        invoice = self.ledger.usage
        return dict(
            evaluations=invoice["evaluations"],
            compute_units=invoice["compute_units"],
            fixture_calls=invoice["model_calls"],
            fixture_tokens=invoice["tokens"],
            model_calls=0,
            tokens=0,
            cost_usd=invoice["cost_usd"],
        )

    @contextmanager
    def _metered(self, title: str) -> Iterator[None]:
        before = self.usage
        try:
            yield
        except BaseException:
            # The host may stop between dispatches. Retain real invoices even
            # though we cannot report a complete comparison for the arm.
            if self.usage != before:
                self.ctx.emit(
                    "checkpoint",
                    f"Interrupted · {title}",
                    "Charges include the unfinished step. Its results cannot qualify a rule.",
                    usage=self.usage,
                    source="resources.Ledger",
                    disposition="incomplete",
                )
            raise

    def arm(
        self, panel: Panel, policy: routing.Router, title: str, *, phase: str = ""
    ) -> routing.Arm:
        outcomes = []
        with self._metered(title):
            for request, expected in panel:
                self.ctx.checkpoint()
                decision = self.runtime.run(policy, request)
                if not decision.served or decision.route is None or decision.fallback:
                    raise RuntimeError(
                        f"receipt fixture failed its assigned route ({decision.status})"
                    )
                if decision.output.get("reported") != _identity(policy.expert(decision.route)):
                    raise RuntimeError("fixture identity does not match its assigned route")
                outcomes.append(routing.Outcome(decision, decision.output["cents"] == expected))
        arm = routing.Arm(policy, outcomes)
        report = _receipt(arm)
        mean = report["units"] / len(panel)
        right = report["correct"]
        self.ctx.emit(
            "experiment",
            title,
            f"{right} of {len(panel)} correct at {mean:g} units per receipt.",
            source="discovery.routing.Runtime",
            usage=self.usage,
            evidence=report,
            sample={
                "label": title,
                "metric": "Work per receipt",
                "value": mean,
                "unit": "units",
                "direction": "min",
                "phase": phase,
            }
            if phase
            else None,
        )
        return arm

    def fallback(self) -> tuple[routing.Router, str]:
        panel = _panel("calibration")
        careful = _fixed("careful")
        ordinary = self.arm(panel, _fixed("reader"), "Read scanned totals")
        prior = self.arm(panel, careful, "Check a more careful reader")
        self.ctx.checkpoint()
        comparison = assess(
            Goal((Criterion(_ACCURACY, kind="level", target=_ACCURACY_FLOOR),)),
            _measurements(ordinary),
            _measurements(prior),
            alpha=0.01,
            census=True,
        )
        if not comparison["target_met"]:
            raise RuntimeError("the fallback did not meet the accuracy requirement")
        root = digest([comparison, _receipt(ordinary), _receipt(prior)])
        self.ctx.emit(
            "routing",
            "Keep a reliable fallback",
            "The careful reader recognizes a zero in place of the letter O in scanned labels.",
            source="sessions.metrics.assess",
            disposition=comparison["status"],
            usage=self.usage,
            evidence={
                "calibration": root,
                "accuracy": comparison["candidate"],
                "control": comparison["baseline"],
            },
        )
        return careful, root

    def learn(self) -> routing.Router:
        panel = _panel("development")
        arms = {
            expert.name: self.arm(panel, _fixed(expert.name), f"Train · {expert.name}")
            for expert in _ROUTES
        }
        traces = []
        for index, (request, _) in enumerate(panel):
            results = {}
            for name, arm in arms.items():
                outcome = arm.outcomes[index]
                results[name] = routing.Observation(
                    int(outcome.correct is True),
                    outcome.decision.usage["compute_units"],
                    outcome.correct,
                )
            traces.append(
                routing.Trace(request.case, request.features, results, group=request.group)
            )
        self.ctx.checkpoint()
        fitting = len(arms) * len(panel)
        with self._metered("Fit the rule"):
            self.ledger.charge(compute_units=fitting)
            start = perf_counter()
            policy = routing.learn_router(
                traces,
                features=_FEATURES,
                routes=_ROUTES,
                fallback="careful",
                cost_weight=0.01,
                split_cost=0.01,
                dispatch=_SPLIT,
                mandatory=(_CHECK,),
                min_support=2,
            )
            elapsed = perf_counter() - start
            if not policy.rules:
                raise RuntimeError("the paired training sample did not yield a split")
        rule = policy.rules[0]
        research = sum(
            o.decision.usage["compute_units"] for arm in arms.values() for o in arm.outcomes
        )
        self.ctx.emit(
            "routing",
            "Learn a rule from the paired trials",
            f"Try the {rule.route} on single lines and the {policy.default} on longer receipts. The best fixed alternative is the {policy.training['static']}.",
            source="discovery.routing.learn_router",
            disposition="proposed",
            usage=self.usage,
            evidence={
                "rule": policy.to_dict()["rules"][0],
                "policy": policy.root,
                "training": {
                    k: v for k, v in policy.training.items() if k not in {"cases", "clusters"}
                },
                "default": policy.default,
                "fallback": policy.fallback,
                "dispatch_units": policy.dispatch["compute_units"],
                "trial_units": research,
                "fitting_units": fitting,
                "fit_seconds": elapsed,
            },
            next_step="Compare every method on new transactions.",
        )
        return policy

    def qualify(self, policy: routing.Router, fallback: routing.Router) -> routing.Qualification:
        # Freeze the fixed and one-rule controls before observing any held-out result.
        fixed = _fixed(policy.training["static"])
        simple = routing.Router(
            _ROUTES,
            (routing.Rule("total_marker", "eq", True, "reader"),),
            "parser",
            "careful",
            _FEATURES,
            mandatory=(_CHECK,),
            dispatch=_SPLIT,
        )
        parser = _fixed("parser")
        panel = _panel("qualification")
        eligible = [r for r, _ in panel]
        self.ctx.emit(
            "stage",
            "Freeze the comparison before testing",
            "The keyword rule calls the reader whenever it sees TOTAL. Compare it with the learned rule, both fixed readers and the parser alone.",
            source="discovery.routing.Router",
            usage=self.usage,
            evidence={
                "goal": _GOAL.root,
                "cases": len(panel),
                "cohort": digest([r.case for r in eligible]),
                "inputs": digest([r.root for r in eligible]),
                "policies": {
                    "candidate": policy.root,
                    "incumbent": fallback.root,
                    "static": fixed.root,
                    "simple": simple.root,
                    "parser": parser.root,
                },
                "accuracy_floor": _ACCURACY_FLOOR,
                "max_drift": _MAX_DRIFT,
            },
            limitation="These eight transactions form the entire test set. No population claim follows.",
        )
        incumbent = self.arm(panel, fallback, "Careful reader", phase="baseline")
        static = self.arm(panel, fixed, "Fixed reader", phase="candidate")
        keyword = self.arm(panel, simple, "Keyword rule", phase="candidate")
        local = self.arm(panel, parser, "Parser only")
        self.ctx.checkpoint()
        rejected = assess(
            _GOAL, _measurements(incumbent), _measurements(local), alpha=0.01, census=True
        )
        if not rejected["metrics"]["accuracy"]["hard_failed"]:
            raise RuntimeError("the local parser passed the expected accuracy failure")
        self.ctx.emit(
            "finding",
            "The cheapest option misses tax",
            "Taking the first amount reads the subtotal on itemized receipts.",
            disposition=rejected["status"],
            source="sessions.metrics.assess",
            usage=self.usage,
            evidence={"contract": rejected["contract"], "metrics": rejected["metrics"]},
            limitation="This checks only the first-amount parser. Other deterministic rules may work.",
            next_step="Retain the parser only where the fresh checks support it.",
        )
        candidate = self.arm(panel, policy, "Learned rule", phase="qualification")
        self.ctx.checkpoint()
        result = routing.qualify(
            _GOAL,
            eligible,
            candidate=candidate,
            incumbent=incumbent,
            static=static,
            simple=keyword,
            alpha=0.01,
            census=True,
        )
        if not result.qualified:
            raise RuntimeError("the candidate failed independent qualification")
        best = min(result.comparisons, key=lambda key: result.comparisons[key]["gain"])
        comparison = result.comparisons[best]
        saving = comparison["gain"]
        # Price the entire exercise up to this point, including the failed option.
        paid = int(self.usage["compute_units"])
        above = int(paid // saving) + 1
        self.ctx.emit(
            "finding",
            "The learned rule passed on fresh receipts",
            f"The learned rule saved {saving:g} work units per receipt against the closest passing control. All {len(panel)} amounts matched.",
            source="discovery.routing.qualify",
            disposition="qualified",
            usage=self.usage,
            evidence={
                "qualification": result.root,
                "cohort": digest(result.cases),
                "cases": len(panel),
                "goal": result.goal.root,
                "census": result.census,
                "comparisons": {
                    name: {
                        "gain": row["gain"],
                        "status": row["status"],
                        "baseline": row["baseline"],
                        "candidate": row["candidate"],
                        "accuracy": row["metrics"]["accuracy"]["candidate"],
                    }
                    for name, row in result.comparisons.items()
                },
                "closest": best,
                "spent_units": paid,
                "forecast_receipts_to_exceed_spend": above,
            },
            limitation=f"At that rate, recovering {paid} research units would take {above} receipts for a positive return, before monitoring. This is a forecast.",
            next_step="Check how the rule behaves if the receipt layout changes.",
        )
        return result


def run(ctx: Context) -> Outcome:
    study = _Study(ctx)
    ctx.emit(
        "plan",
        "Read totals without losing a cent",
        "Compare a local number parser with two simulated model settings. Verify every answer against a separate transaction amount.",
        evidence={
            "experts": [e.to_dict() for e in _ROUTES],
            "dispatch_units": {"fixed": 1, "rule": 2},
            "format_check_units": 1,
            "fit_units_per_observation": 1,
            "usage_basis": "Fixed offline fixture invoices. Zero external model calls.",
        },
        source="discovery.routing.Expert",
        usage=study.usage,
        limitation=_LIMITATION,
        next_step="Check the fallback on scans before using it to protect the trial.",
    )
    fallback, prior = study.fallback()
    policy = study.learn()
    evidence = study.qualify(policy, fallback)
    path = ctx.workdir / "routing.sqlite"
    ctx.checkpoint()
    monitor = routing.RouteMonitor(path)
    registered = monitor.register(
        evidence,
        fallback_evidence=prior,
        accuracy_floor=_ACCURACY_FLOOR,
        max_drift=_MAX_DRIFT,
        spent_alpha=0.01,
    )
    ctx.emit(
        "checkpoint",
        "Watch the learned rule locally",
        "Suspend on any wrong total or a change in route shares over 25 percentage points.",
        evidence={
            "registration": registered["root"],
            "fallback_evidence": prior,
            "reference": registered["reference"]["traces"],
            "policy": monitor.current.root,
        },
        source="discovery.routing.RouteMonitor.register",
        usage=study.usage,
    )
    compact = _panel("compact")
    shifted = study.arm(compact, monitor.current, "Compact receipts")
    ctx.checkpoint()
    watch = monitor.observe([r for r, _ in compact], shifted.outcomes)
    if not watch["suspended"]:
        raise RuntimeError("unexpected result from the format change")
    lost = watch["summary"]
    ctx.emit(
        "finding",
        "A single line can contain several prices",
        f"Accuracy fell to {lost['accuracy']:.0%} when the printer put every amount on one line. The monitor suspended the learned rule.",
        source="discovery.routing.RouteMonitor.observe",
        disposition="withdrawn",
        usage=study.usage,
        evidence={
            "observation": watch["root"],
            "reasons": watch["reasons"],
            "accuracy": lost["accuracy"],
            "route_drift": lost["drift"],
            "traces": lost["traces"],
        },
        next_step="Reopen the journal and check the fallback on fresh compact receipts.",
        limitation="The changed layout was introduced deliberately.",
    )
    ctx.checkpoint()
    reopened = routing.RouteMonitor(path)
    current = reopened.current
    if current.root != fallback.root or reopened.latest["root"] != watch["root"]:
        raise RuntimeError("the local monitor did not restore the recorded fallback")
    restored = study.arm(_panel("recovery"), current, "Restored reader", phase="monitor")
    recovered = _receipt(restored)
    if recovered["correct"] != recovered["count"]:
        raise RuntimeError("the restored fallback failed the fresh checks")
    ctx.emit(
        "decision",
        "Keep the careful reader",
        "The suspension survived a restart. All fresh compact receipts now have the right total.",
        evidence={"fallback": current.root, "state": watch["root"], "traces": recovered["traces"]},
        source="discovery.routing.RouteMonitor.current",
        disposition="withdrawn",
        usage=study.usage,
    )

    def units(key: str) -> float:
        arm = evidence.summaries[key]
        return float(arm["costs"]["compute_units"] / arm["count"])

    return Outcome(
        title="A format change invalidated the shortcut",
        summary=f"The rule used {units('candidate'):g} units per receipt instead of {units('incumbent'):g} on the original layout. Accuracy fell to {lost['accuracy']:.0%} after the change, so the monitor restored the careful reader.",
        decision="withdrawn",
        limitation=_LIMITATION,
        next_step="Test a cue that distinguishes multiple amounts on one line, then qualify again on fresh receipts.",
        baseline=f"Careful reader · {units('incumbent'):g} units per receipt",
        observed="The parser cost least but missed itemized totals.",
        verified=f"Learned rule · {units('candidate'):g} units per receipt, {len(evidence.cases)} of {len(evidence.cases)} correct before the change",
        approved="Isolated monitoring only",
        active="Careful reader in the demonstration. No application changed.",
        usage=study.usage,
        source="discovery.routing.RouteMonitor",
        evidence={
            "qualification": evidence.root,
            "registration": registered["root"],
            "observation": watch["root"],
            "fallback_evidence": prior,
            "selected": current.root,
            "withdrawn": policy.root,
            "reasons": watch["reasons"],
            "recovered": recovered,
        },
    )


DEMO = Demo(
    key="routing",
    title="Choose how to read a receipt",
    summary="Try a simple parser and two simulated readers. See when a layout change calls for a fallback.",
    capability="Model selection",
    objective="Reduce work per receipt while preserving every exact total.",
    method="Learn from paired examples, compare against fixed and simpler routes, then monitor a format change.",
    constraints=("Correct to the cent", "Fresh checks for each decision", "No external inference"),
    limits=_LIMITS,
    workload="Synthetic receipts and offline reader fixtures. Work prices are illustrative.",
    run=run,
)
