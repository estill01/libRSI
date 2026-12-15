"""Publish only verified native revisions and govern their continued use."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any, Self

from ..components import ComponentObservation, Direction
from ..facade.learning_results import LearningResult
from ..identity import FrozenMap, digest
from ..longitudinal import EffectivenessDecision, EffectivenessPolicy, Observation
from ..records import deserialize_record, serialize_record
from ..resources import Ledger
from ..rsi import RSIResult
from .components import (
    Simplification,
    _interaction_report,
    _measure_interaction,
    investigate_components,
)
from .journal import Journal


class RequalificationRequired(RuntimeError):
    """An unavailable revision has no usable fallback under current dependencies."""


def _name(value: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("provide a normalized nonempty lifecycle name")
    return value


def _config(value: Mapping[str, Any]) -> FrozenMap:
    if not isinstance(value, Mapping) or not value:
        raise ValueError("a configuration must be a nonempty JSON object")
    return FrozenMap(value)


def _fallback(
    history: list[dict[str, Any]],
    decision: EffectivenessDecision,
    paired: Observation | None,
    violations: list[str],
    authorized: bool,
    unbound: set[str],
) -> dict[str, Any]:
    """Apply unresolved protected failures to this adoption's exact fallback."""
    state = history[-1]["state"]
    if state["fallback"] is None:
        return {}
    revision = digest(state["fallback"])
    details: dict[str, Any] = {}
    if paired is not None:
        details["fallback_check"] = {
            "configuration": revision,
            "evidence_id": paired.evidence_id,
            "violations": violations,
        }

    if authorized and not violations:
        # Recommendations persist across intervening events and restarts. A
        # positive recheck must postdate the failure and still be in scope.
        current = set(decision.evidence_ids) - unbound
        clean = (
            (paired.observed_at, paired.evidence_id)
            if paired is not None and paired.evidence_id in current
            else None
        )
        for event in reversed(history[state["epoch"] :]):
            if event.get("fallback_clearance", {}).get("configuration") == revision:
                break
            review = event.get("fallback_review")
            if review and review["configuration"] == revision:
                if review["withdrawn"]:
                    break
                if clean is not None and clean[0] > event["now"]:
                    details["fallback_clearance"] = {
                        "configuration": revision,
                        "review": event["root"],
                        "evidence_id": clean[1],
                    }
                    break
                violations = review["violations"]
                details["fallback_review_source"] = event["root"]
                break
            check = event.get("fallback_check")
            if (
                clean is None
                and check
                and check["configuration"] == revision
                and not check["violations"]
                and check["evidence_id"] in current
            ):
                clean = (event["now"], check["evidence_id"])

    if violations:
        details["fallback_review"] = {
            "configuration": revision,
            "violations": violations,
            "withdrawn": authorized,
        }
        if authorized:
            if digest(state["active"]) == revision:
                state["active"] = None
            state["withdrawn_fallback"] = state["fallback"]
            state["fallback"] = None
    return details


def _native(
    proof: str,
    *,
    name: str,
    expected: Mapping[str, Any],
    configuration: Mapping[str, Any],
) -> LearningResult:
    # Reconstruct the complete native governance and application projections.
    # A caller-provided status or comparison alone never grants publication.
    result = deserialize_record(proof)
    if not isinstance(result, RSIResult) or result.disposition != "verified":
        raise ValueError("publication requires a verified native result")
    baseline = result.request.declaration.target_snapshot
    applied = result.authoritative_snapshot
    if (
        baseline.target.target_id != name
        or applied is None
        or applied.target != baseline.target
        or digest(baseline.state) != digest(expected)
        or digest(applied.state) != digest(configuration)
    ):
        raise ValueError("native result belongs to a different target or configuration")
    if (
        result.application is None
        or result.application.verification is None
        or result.application.verification.binding_version != 2
        or result.application.verification.assessment is None
        or result.governance.independent_review is None
        or result.governance.independent_review.disposition != "accepted"
    ):
        raise ValueError("publication requires independent review and receipt-bound verification")
    return LearningResult(result.request.rsi_id, result, applied)


class Lifecycle:
    """Durable configuration registry with explicit publication and rollback authority.

    Calling code authenticates reviewers, observation sources and authorization.
    Changes affect this serving registry only, never external application effects.
    """

    def __init__(self, path: str | Path = ":memory:", *, compress: bool = False) -> None:
        self._journal = Journal(path, compress=compress)

    def __enter__(self) -> Self:
        return self

    def close(self) -> None:
        self._journal.close()

    def __exit__(self, *args: object) -> None:
        self.close()

    def _history(self, name: str) -> list[dict[str, Any]]:
        items = self._journal.read(_name(name))
        if not items:
            raise KeyError(name)
        return items

    def history(self, name: str) -> tuple[FrozenMap, ...]:
        with self._journal.transaction():
            return tuple(FrozenMap(row) for row in self._history(name))

    def _active(self, name: str) -> FrozenMap:
        state = self._history(name)[-1]["state"]
        config = state["active"]
        if config is None or state["rebind"]:
            raise RequalificationRequired(f"{name} has no qualified revision")
        return FrozenMap(config)

    def active(self, name: str) -> FrozenMap:
        with self._journal.transaction():
            return self._active(name)

    def subject(self, name: str) -> str:
        """Exact monitored revision, even after rollback to a serving fallback."""
        with self._journal.transaction():
            return self._history(name)[-1]["state"]["subject"]

    def _dependencies(self, name: str, requested: Mapping[str, str]) -> set[str]:
        if not isinstance(requested, Mapping):
            raise TypeError("dependencies must name configuration digests")
        pending = list(requested)
        seen = set()
        while pending:
            component = _name(pending.pop())
            if component == name:
                raise ValueError("cyclic lifecycle dependency")
            if component in seen:
                continue
            seen.add(component)
            pending.extend(self._history(component)[-1]["state"]["dependencies"])
        for component, version in requested.items():
            if digest(self._active(component)) != version:
                raise RequalificationRequired(f"{component} dependency has changed")
        return seen

    def _review_pins(
        self, name: str, state: Mapping[str, Any], requested: Mapping[str, str]
    ) -> FrozenMap:
        """Validate the exact live configuration of every declared parent."""
        if not isinstance(requested, Mapping):
            raise TypeError("dependencies must name configuration digests")
        pins = FrozenMap(requested)
        if set(pins) != set(state["dependencies"]):
            raise ValueError("requalification cannot change the component graph")
        self._dependencies(name, pins)
        return pins

    def review_guard(
        self, name: str, *, expected_head: str, dependencies: Mapping[str, str]
    ) -> Callable[[], None]:
        """Check parent revisions before a review, including a suspended component.

        Invoke the returned check before each callback while this registry is
        open. It detects intervening decisions without holding a transaction
        over user code. Submit the same head and pins to monitor for publication.
        """
        with self._journal.transaction():
            head = self._history(name)[-1]
            if head["root"] != expected_head:
                raise ValueError("monitoring evidence was superseded before publication")
            self._review_pins(name, head["state"], dependencies)

        def check() -> None:
            # Parent changes update every affected dependent head atomically.
            self._journal.check_head(name, expected_head)

        return check

    def _cascade(self, changed: str, now: int) -> None:
        """Suspend stale dependents within the same transaction as the change."""
        pending = [changed]
        seen = {changed}
        while pending:
            component = pending.pop()
            for name in self._journal.names():
                if name in seen:
                    continue
                latest = self._history(name)[-1]
                state = latest["state"]
                if component not in state["dependencies"]:
                    continue
                seen.add(name)
                tick = max(now, latest["now"])
                if state["rebind"]:
                    # A parent can change again while this component awaits review.
                    # Inactive approvals must strictly postdate this boundary. A
                    # new review at the parent's recovery tick can count, but no
                    # approval already recorded while it was unavailable can.
                    state["evidence_since"] = max(latest["now"], tick - 1)
                else:
                    status = "retired" if state["status"] == "retired" else "inactive"
                    state.update(active=None, status=status, since=tick, rebind=True)
                    state.pop("evidence_since", None)
                    pending.append(name)
                self._journal.append(
                    name,
                    latest,
                    kind="dependency-changed",
                    now=tick,
                    state=state,
                    dependency=component,
                )

    def initialize(
        self,
        name: str,
        configuration: Mapping[str, Any],
        dependencies: Mapping[str, str] | None = None,
    ) -> FrozenMap:
        """Register an externally authorized baseline once and return the serving revision."""
        name = _name(name)
        config = _config(configuration)
        original = {} if dependencies is None else dependencies
        with self._journal.transaction(write=True):
            history = self._journal.read(name)
            if history:
                initial = history[0]["state"]
                if digest(initial["tracked"]) != digest(config):
                    raise ValueError("lifecycle seed differs from initial configuration")
                latest = history[-1]["state"]
                if latest["rebind"]:
                    raise RequalificationRequired("changed dependencies require fresh review")
                if dependencies is not None and latest["dependencies"] != dependencies:
                    raise ValueError("current dependency pins differ")
                return self._active(name)
            self._dependencies(name, original)
            self._journal.append(
                name,
                None,
                now=0,
                kind="initialized",
                state={
                    "active": config,
                    "tracked": config,
                    "subject": digest((name, config)),
                    "status": "active",
                    "since": 0,
                    "context": None,
                    "fallback": None,
                    "dependencies": original,
                    "rebind": False,
                    "epoch": 0,
                },
            )
            return config

    def adopt(
        self,
        name: str,
        *,
        expected: Mapping[str, Any],
        configuration: Mapping[str, Any],
        result: LearningResult,
        authorized: bool = False,
        dependencies: Mapping[str, str] | None = None,
        context: str = "default",
        now: int | None = None,
        expected_head: str | None = None,
    ) -> FrozenMap:
        """Promote a verified revision against the baseline and optional lifecycle head."""
        if authorized is not True:
            raise PermissionError("publication requires explicit authority")
        _name(name)
        _name(context)
        expected, configuration = _config(expected), _config(configuration)
        if (
            not isinstance(result, LearningResult)
            or not isinstance(result.native, RSIResult)
            or not result.adopted
        ):
            raise ValueError("publication requires an adopted LearningResult")
        if (
            result.pass_id != result.native.request.rsi_id
            or result.strategy_after != result.native.authoritative_snapshot
        ):
            raise ValueError("learning result is not its native projection")
        proof = serialize_record(result.native)
        verified = _native(proof, name=name, expected=expected, configuration=configuration)
        if verified != result or digest(configuration) == digest(expected):
            raise ValueError("result does not describe the requested change")
        native = verified.native
        assert isinstance(native, RSIResult) and native.application is not None
        report = native.application.verification
        assert report is not None and report.assessment is not None
        with self._journal.transaction(write=True):
            history = self._history(name)
            prior = history[-1]
            last = prior["state"]
            pins = last["dependencies"] if dependencies is None else dependencies
            tick = prior["now"] if now is None else now
            previous = next((row for row in history if row.get("native_root") == native.root), None)
            if previous is not None:
                if (
                    previous["sequence"] == last["epoch"]
                    and last["status"] == "active"
                    and pins == last["dependencies"]
                    and context == last["context"]
                    and self._journal.proof(previous) == proof
                ):
                    return self._active(name)
                raise ValueError(
                    "a retired or suspended result cannot authorize another activation"
                )
            if expected_head is not None and expected_head != prior["root"]:
                raise ValueError("lifecycle head is stale")
            if any(row.get("pass_id") == result.pass_id for row in history):
                raise ValueError("pass id already names a different lifecycle decision")
            if digest(self._active(name)) != digest(expected):
                raise ValueError("lifecycle baseline is stale")
            self._dependencies(name, pins)
            subject = verified.strategy_after.root
            approval = Observation(
                evidence_id=report.assessment.batch.evaluation.root,
                subject=subject,
                context=context,
                observed_at=tick,
                disposition="accepted",
                independent_review=True,
            )
            # Only a prior revision qualified under the same dependencies is a safe fallback.
            fallback = expected if pins == last["dependencies"] else None
            state = {
                "active": configuration,
                "tracked": configuration,
                "subject": subject,
                "status": "active",
                "since": tick,
                "context": context,
                "fallback": fallback,
                "dependencies": pins,
                "rebind": False,
                "epoch": len(history),
            }
            self._journal.append(
                name,
                prior,
                now=tick,
                kind="adopted",
                state=state,
                proof=proof,
                native_root=native.root,
                baseline=expected,
                pass_id=result.pass_id,
                observations=[asdict(approval)],
                authorized=True,
            )
            self._cascade(name, tick)
            return FrozenMap(configuration)

    def adoption_result(self, name: str, *, pass_id: str) -> LearningResult:
        """Reconstruct a verified activation from its retained native proof."""
        with self._journal.transaction():
            event = next(
                (row for row in self._history(name) if row.get("pass_id") == pass_id), None
            )
            if event is None:
                raise KeyError(pass_id)
            proof = self._journal.proof(event)
        result = _native(
            proof, name=name, expected=event["baseline"], configuration=event["state"]["tracked"]
        )
        if result.native.root != event["native_root"] or result.pass_id != pass_id:
            raise ValueError("lifecycle proof belongs to another decision")
        return result

    def _interaction_binding(self, history: list[dict[str, Any]], request: FrozenMap) -> FrozenMap:
        """Resolve the serving revision and its control from a verified adoption."""
        head = history[-1]
        name, state = head["name"], head["state"]
        event = history[state["epoch"]]
        if (
            event["kind"] != "adopted"
            or event["pass_id"] != request["adoptions"][name]
            or request["now"] < head["now"]
            or state["context"] != request["context"]
            or state["context"] != event["state"]["context"]
            or state["status"] != "active"
            or state["rebind"]
            or digest(state["active"]) != digest(event["state"]["tracked"])
            or digest(state["fallback"]) != digest(event["baseline"])
            or state["dependencies"] != event["state"]["dependencies"]
        ):
            raise RequalificationRequired(f"{name} requires an active adoption and its baseline")
        result = _native(
            self._journal.proof(event),
            name=name,
            expected=state["fallback"],
            configuration=state["active"],
        )
        if (
            result.native.root != event["native_root"]
            or result.pass_id != event["pass_id"]
            or result.strategy_after.root != state["subject"]
        ):
            raise ValueError("interaction proof belongs to another adoption")
        assert isinstance(result.native, RSIResult)
        return FrozenMap(
            dict(
                head=head["root"],
                adoption=event["root"],
                native_root=event["native_root"],
                subject=state["subject"],
                baseline_root=result.native.request.declaration.target_snapshot.root,
                baseline=state["fallback"],
                configuration=state["active"],
                dependencies=state["dependencies"],
            )
        )

    def _interaction(self, name: str, study_id: str, *, current: bool) -> FrozenMap:
        """Recompute both receipts and every contrast in the caller's transaction."""
        history = self._history(name)
        event = next((e for e in history if e.get("interaction_id") == study_id), None)
        if event is None:
            raise KeyError(study_id)
        study = FrozenMap(event["study"])
        request = study["request"]
        if name not in request["adoptions"] or request["id"] != study_id:
            raise ValueError("inconsistent interaction identity")
        bindings = {}
        for component in request["adoptions"]:
            items = history if component == name else self._history(component)
            other = next((e for e in items if e.get("interaction_id") == study_id), None)
            if (
                other is None
                or other["kind"] != "interaction"
                or other["now"] != request["now"]
                or other["sequence"] == 0
                or digest(other["state"]) != digest(items[other["sequence"] - 1]["state"])
                or digest(other["study"]) != digest(study)
            ):
                raise ValueError("missing or inconsistent paired interaction")
            if current and other["root"] != items[-1]["root"]:
                raise ValueError("interaction belongs to superseded lifecycle heads")
            bindings[component] = self._interaction_binding(items[: other["sequence"]], request)
        recomputed = _interaction_report(
            request,
            FrozenMap(bindings),
            tuple(ComponentObservation(**row) for row in study["trials"]),
        )
        if digest(recomputed) != digest(study):
            raise ValueError("interaction evidence does not match the recorded analysis")
        return recomputed

    def interaction_result(self, name: str, *, study_id: str) -> FrozenMap:
        """Replay an archived joint comparison even after either adoption is suspended."""
        with self._journal.transaction():
            return self._interaction(_name(name), _name(study_id), current=False)

    def investigate_adoptions(
        self,
        adoptions: Mapping[str, str],
        *,
        study_id: str,
        evaluator_revision: str,
        cases: Sequence[Mapping[str, Any]],
        evaluate: Callable[[FrozenMap, FrozenMap], tuple[float, bool]],
        ledger: Ledger,
        now: int,
        context: str = "default",
        direction: Direction = "increase",
    ) -> FrozenMap:
        """Measure two independent active adoption passes on a common panel.

        The evaluator sees both component configurations in all four arms.
        A complete study is committed to both histories without changing service.
        """
        if not isinstance(adoptions, Mapping) or len(adoptions) != 2:
            raise ValueError("provide exactly two distinct components and adoption pass IDs")
        names = {_name(name): _name(pass_id) for name, pass_id in adoptions.items()}
        if type(now) is not int or now < 0 or direction not in ("increase", "decrease"):
            raise ValueError("invalid interaction time or direction")
        samples = tuple(FrozenMap(case) for case in cases)
        keys = tuple(digest(case) for case in samples)
        if not keys or len(set(keys)) != len(keys):
            raise ValueError("interaction requires distinct cases")
        request = FrozenMap(
            dict(
                id=_name(study_id),
                evaluator_revision=_name(evaluator_revision),
                adoptions=names,
                context=_name(context),
                direction=direction,
                now=now,
                cases=keys,
            )
        )
        with self._journal.transaction():
            histories = {name: self._history(name) for name in names}
            for name, history in histories.items():
                if any(e.get("interaction_id") == study_id for e in history):
                    stored = self._interaction(name, study_id, current=False)
                    if digest(stored["request"]) != digest(request):
                        raise ValueError("interaction ID already refers to another study")
                    return stored
                if self._dependencies(name, history[-1]["state"]["dependencies"]) & names.keys():
                    raise ValueError("the two adoptions must be independent")
            bindings = FrozenMap(
                {name: self._interaction_binding(rows, request) for name, rows in histories.items()}
            )

        def check_heads() -> None:
            for component, pin in bindings.items():
                if self._history(component)[-1]["root"] != pin["head"]:
                    raise ValueError("revision changed during adoption interaction")

        def guard() -> None:
            with self._journal.transaction():
                check_heads()

        study = _measure_interaction(
            request, bindings, samples=samples, evaluate=evaluate, ledger=ledger, guard=guard
        )
        with self._journal.transaction(write=True):
            check_heads()
            for name, history in histories.items():
                prior = history[-1]
                self._journal.proof(history[prior["state"]["epoch"]])
                self._journal.append(
                    name,
                    prior,
                    now=now,
                    state=prior["state"],
                    kind="interaction",
                    interaction_id=study_id,
                    study=study,
                )
        return study

    def monitor(
        self,
        name: str,
        *,
        observations: Sequence[Observation] = (),
        policy: EffectivenessPolicy,
        now: int,
        context: str = "default",
        authorized: bool = False,
        dependencies: Mapping[str, str] | None = None,
        expected_head: str | None = None,
        fallback_violations: Sequence[str] = (),
        fallback_checked: bool = False,
        interaction_id: str | None = None,
    ) -> EffectivenessDecision:
        """Persist evidence, optionally requiring an unchanged head since sampling.

        A report of protected failures on the fallback identifies the exact
        sampled head. An authorized withdrawal also covers a serving fallback.
        To attest a fresh paired assessment, supply fallback_checked=True,
        the sampled head and one new observation from the same tick.
        The rejected revision remains available as a measurement reference.
        An interaction ID requests a separate authorized rollback using the
        paired evidence while both original lifecycle heads are still current.
        """
        if type(policy) is not EffectivenessPolicy or type(authorized) is not bool:
            raise TypeError(
                "monitoring requires an effectiveness policy and explicit boolean authority"
            )
        if type(fallback_checked) is not bool:
            raise TypeError("fallback_checked must be boolean")
        if isinstance(fallback_violations, str):
            raise TypeError("supply the violated fallback metrics as a sequence")
        violations = sorted({_name(metric) for metric in fallback_violations})
        with self._journal.transaction(write=True):
            history = self._history(name)
            prior = history[-1]
            if expected_head is not None and expected_head != prior["root"]:
                raise ValueError("monitoring evidence was superseded before publication")
            state = prior["state"]
            if (violations or fallback_checked) and (
                expected_head is None or state["fallback"] is None
            ):
                raise ValueError("fallback evidence requires the exact monitored head and revision")
            if interaction_id is not None:
                if not authorized:
                    raise PermissionError("interaction rollback requires explicit authority")
                if observations or violations or fallback_checked or dependencies is not None:
                    raise ValueError("assess the paired interaction separately")
                study = self._interaction(name, _name(interaction_id), current=True)
                measured = study["request"]["now"]
                if (
                    not study["protected_failures"]
                    or context != study["request"]["context"]
                    or type(now) is not int
                    or not 0 <= now - measured < policy.max_age
                ):
                    raise ValueError("a fresh joint protected failure is required")
                observations = (
                    Observation(
                        study["root"],
                        state["subject"],
                        context,
                        measured,
                        "rejected",
                        protected_failure=True,
                    ),
                )
            # A successful review made while suspended must identify the
            # versions it measured. A later authorization may supply matching
            # pins but cannot attach them retroactively to an older sample.
            pins = None if state["rebind"] else state["dependencies"]
            if dependencies is not None:
                pins = self._review_pins(name, state, dependencies)
            known = {}
            unbound: set[str] = set()
            for event in history[state["epoch"] :]:
                index = event["sequence"]
                suspended = index > 0 and history[index - 1]["state"]["rebind"]
                for item in event.get("observations", ()):
                    known[item["evidence_id"]] = Observation(**item)
                    if suspended and (pins is None or event.get("review_dependencies") != pins):
                        unbound.add(item["evidence_id"])
            new = []
            if state["context"] not in (None, context):
                new.append(
                    Observation(
                        evidence_id=digest(("context-change", prior["root"], context)),
                        subject=state["subject"],
                        context=context,
                        observed_at=now,
                        disposition="inconclusive",
                        stale=True,
                    )
                )
            submitted = tuple(observations)
            for row in submitted:
                if type(row) is not Observation:
                    raise TypeError("monitoring requires longitudinal observations")
                if row.evidence_id in known:
                    if row != known[row.evidence_id]:
                        raise ValueError("conflicting monitoring evidence")
                    continue
                new.append(row)
            paired = None
            if fallback_checked:
                if (
                    len(submitted) != 1
                    or submitted[0].evidence_id in known
                    or submitted[0].observed_at != now
                    or submitted[0].context != context
                    or submitted[0].stale
                    or submitted[0].disposition == "inconclusive"
                ):
                    raise ValueError("a paired fallback check requires one fresh observation")
                paired = submitted[0]
            if pins is None:
                if fallback_checked or (
                    authorized
                    and any(
                        row.independent_review
                        and row.disposition == "accepted"
                        and not row.protected_failure
                        and not row.stale
                        for row in new
                    )
                ):
                    raise RequalificationRequired("fresh dependency pins required")
                unbound.update(row.evidence_id for row in new)
            # Preserve raw observations and adverse evidence. Unbound reviews
            # cannot supply a positive confirmation or fallback clearance.
            decision = policy.assess(
                [
                    replace(row, independent_review=False) if row.evidence_id in unbound else row
                    for row in (*known.values(), *new)
                ],
                subject=state["subject"],
                context=context,
                status=state["status"],
                now=now,
                since=state.get("evidence_since", state["since"]),
            )
            previous = digest(state["active"])
            state["context"] = context
            details = _fallback(history, decision, paired, violations, authorized, unbound)
            if state["rebind"] and pins is not None and new:
                details["review_dependencies"] = pins
            if interaction_id is not None:
                if study["root"] not in decision.failure_ids:
                    raise ValueError("joint failure does not govern this decision")
                details["interaction_review"] = interaction_id
            if authorized and decision.action != "retain":
                if decision.action == "reactivate":
                    if pins is None:
                        raise RequalificationRequired("fresh dependency pins required")
                    if dependencies is None:
                        self._dependencies(name, pins)
                    if pins != state["dependencies"]:
                        state["fallback"] = None
                        state.pop("withdrawn_fallback", None)
                    state.update(active=state["tracked"], dependencies=pins, rebind=False)
                    # Keep the entire qualifying set until each review expires.
                    # The status transition itself still occurs at the current tick.
                    approvals = set(decision.confirmation_ids)
                    state["evidence_since"] = min(
                        row.observed_at
                        for row in (*known.values(), *new)
                        if row.evidence_id in approvals
                    )
                else:
                    state["active"] = None if state["rebind"] else state["fallback"]
                    state.pop("evidence_since", None)
                state.update(status=decision.status, since=now)
            self._journal.append(
                name,
                prior,
                now=now,
                state=state,
                kind=decision.action if authorized else "recommendation",
                observations=[asdict(row) for row in new],
                authorized=authorized,
                decision=decision.to_dict(),
                policy=asdict(policy),
                **details,
            )
            if previous != digest(state["active"]):
                self._cascade(name, now)
            return decision

    def investigate(
        self,
        name: str,
        *,
        components: Sequence[str],
        cases: Sequence[Mapping[str, Any]],
        evaluate: Callable[[FrozenMap, FrozenMap], tuple[float, bool]],
        ledger: Ledger,
        direction: Direction = "increase",
        costs: Mapping[str, float] | None = None,
        tolerance: float = 0.0,
        exhaustive: bool = False,
    ) -> Simplification:
        """Measure possible removals on the monitored revision, even when suspended."""
        with self._journal.transaction():
            observed = self._history(name)[-1]
        study = investigate_components(
            observed["state"]["tracked"],
            components=components,
            cases=cases,
            evaluate=evaluate,
            ledger=ledger,
            direction=direction,
            costs=costs,
            tolerance=tolerance,
            exhaustive=exhaustive,
        )
        with self._journal.transaction(write=True):
            prior = self._history(name)[-1]
            if observed["root"] != prior["root"]:
                raise ValueError("revision changed during simplification study")
            self._journal.append(
                name,
                prior,
                now=prior["now"],
                state=prior["state"],
                kind="investigated",
                study=study.to_dict(),
            )
        return study
