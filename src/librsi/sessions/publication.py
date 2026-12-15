"""Review sealed evidence, then publish through the native lifecycle gates."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ..autonomous.qualification import _Finalists
from ..comparison import CandidateReview
from ..facade import (
    AdaptiveLoop,
    LearningCase,
    LearningPolicy,
    LearningResult,
    TaskMeasurement,
)
from ..identity import FrozenMap, digest
from ..lifecycle import Lifecycle
from ..local import LocalLearningStore
from ..longitudinal import EffectivenessPolicy, Observation
from ..records import Metric
from ..rsi import make_review_result, review_command_from_action
from ..runtime import Action, ActionResult
from .execution import Data
from .metrics import assess
from .rounds import Investigation, _best, _outcome

_REVIEWER = "session:sealed-comparison:v1"


def _directory(run: Investigation) -> Path:
    assert run.store.path is not None
    return run.store.path.parent


class _Review:
    """Replay direct observations without reopening a cohort or a provider."""

    def __init__(self, run: Investigation, state: Data, best: Data):
        self.run, self.state, self.best = run, state, best
        self.adapter_id = digest([run.host.root, run.goal.root, best["config"]])
        self._weighted = bool(run.goal.weights) and all(
            c.scope == "aggregate" and c.metric.aggregation != "p95"
            for c in run.goal.criteria
            if c.role == "objective"
        )
        self.data = {}
        for stage in ("search", "confirmation", "verification"):
            receipt = run.store.receipt(run.session_id, best[stage + "_action"])
            if receipt is None or receipt["status"] != "settled":
                raise ValueError("missing paid measurement")
            if digest(receipt["result"]["report"]) != digest(best[stage]):
                raise ValueError("publication report differs from its original evidence")
            self.data[stage] = receipt["result"]["observations"]

    def accepts(self, stage: str) -> bool:
        data = self.data[stage]
        report = assess(
            self.run.goal,
            data[digest(self.state["baseline"])],
            data[digest(self.best["config"])],
            incumbent=data[digest(self.state["active"])],
            alpha=self.best[stage]["alpha"],
            census=self.run.host.census,
        )
        return bool(
            report["target_met"] and all(v == self.best[stage][k] for k, v in report.items())
        )

    def review(self, action: Action) -> ActionResult:
        command = review_command_from_action(action)
        passed = (
            digest(command.candidate.snapshot.state) == digest(self.best["config"])
            and command.candidate_author_id != _REVIEWER
            and command.evaluation.disposition == "passed"
            and self.accepts("confirmation")
        )
        return make_review_result(
            action=action,
            review=CandidateReview(
                review_id=action.action_id + ":measurement",
                reviewer_id=_REVIEWER,
                candidate=command.candidate,
                experiment=command.experiment,
                evaluation=command.evaluation,
                disposition="accepted" if passed else "rejected",
                findings=(
                    f"Contract {self.run.goal.root}, matched cohort {self.best['confirmation']['seal']}",
                ),
                lineage=(
                    command.candidate.ref,
                    command.experiment.ref,
                    command.evaluation.ref,
                ),
            ),
        )

    def cases(self, stage: str) -> tuple[LearningCase, ...]:
        rows = self.data[stage][digest(self.state["active"])]
        # Discovery panels can contain many events per independent entity.
        # For balanced additive panels one entity mean preserves both the
        # estimand and the pairing. The original per-event gates above still
        # apply to all observations, including quantiles and protections.
        if (
            self.run.host.discovery
            and not self._weighted
            and self.run.goal.primary.aggregation in ("mean", "rate")
        ):
            members: dict[str, list[int]] = {}
            for i, item in enumerate(rows):
                members.setdefault(item["_cluster"], []).append(i)
            sizes = {len(indices) for indices in members.values()}
            if len(members) >= 2 and len(sizes) == 1 and min(sizes) > 1:
                return tuple(
                    LearningCase(
                        digest([stage, [rows[i]["_id"] for i in indices]]),
                        {
                            "stage": stage,
                            "members": indices,
                            "cluster": digest(entity),
                            "seal": self.best[stage]["seal"],
                        },
                    )
                    for entity, indices in members.items()
                )
        return tuple(
            LearningCase(
                digest([stage, row["_id"]]),
                {
                    "stage": stage,
                    "index": i,
                    "cluster": digest(row["_cluster"]),
                    "seal": self.best[stage]["seal"],
                },
            )
            for i, row in enumerate(rows)
        )

    def validate_configuration(self, configuration: Mapping[str, Any]) -> None:
        self.run.host.scope.validate(configuration)
        if digest(configuration) not in self.data["search"]:
            raise ValueError("unmeasured candidate")

    def evaluate(self, configuration: Mapping[str, Any], case: LearningCase) -> TaskMeasurement:
        stage = case.payload["stage"]
        panel = self.data[stage][digest(configuration)]
        metric = self.run.goal.primary
        if "members" in case.payload:
            unit = [panel[i] for i in case.payload["members"]]
            return TaskMeasurement(
                {"observation": digest(unit), "contract": self.run.goal.root},
                metric.measure(unit)["value"],
            )
        row = panel[case.payload["index"]]
        value = self.run.goal.utility(row) if self._weighted else metric.measure([row])["value"]
        return TaskMeasurement({"observation": digest(row), "contract": self.run.goal.root}, value)

    def govern(self, pass_id: str) -> LearningResult | None:
        if not all(self.accepts(stage) for stage in ("confirmation", "verification")):
            return None
        primary = self.run.goal.primary
        metric = Metric(
            metric_id=primary.key,
            direction="increase" if primary.sign > 0 else "decrease",
            unit=primary.unit,
            role="objective",
        )
        if self._weighted:
            metric = Metric(
                metric_id="utility",
                direction="increase",
                unit="normalized",
                role="objective",
            )
        cases, shadow, fresh = (
            self.cases(stage) for stage in ("search", "confirmation", "verification")
        )
        if min(map(len, (cases, shadow, fresh))) < 2:
            return None
        policy = LearningPolicy(
            objective=f"Improve {primary.key} under {self.run.goal.root}",
            metric=metric,
            minimum_effect=1e-12,
            paired=True,
            alpha=self.run.goal.alpha,
            max_feedback=len(cases),
            max_cases=max(map(len, (cases, shadow, fresh))),
            max_candidates=2,
            group_key="cluster",
        )
        alternate = None
        for row in self.state["rounds"]:
            point = digest(row["config"])
            if (
                row.get("diagnostic")
                or point in self.data["search"]
                or "scores" not in row["search"]
            ):
                continue
            receipt = self.run.store.receipt(self.run.session_id, row["search_action"])
            if receipt is None or receipt["status"] != "settled":
                continue
            if row["search"]["cohort"] != self.best["search"]["cohort"]:
                continue
            self.data["search"][point] = receipt["result"]["observations"][point]
            alternate = FrozenMap(row["config"])
            break
        if alternate is None:
            return None
        points = (FrozenMap(self.best["config"]), alternate)
        with LocalLearningStore(
            _directory(self.run) / "native" / pass_id,
            profile_id=self.run.host.target_id,
            initial_configuration=self.state["active"],
            compress=True,
        ) as store:
            engine = AdaptiveLoop(
                store,
                adapter=self,
                proposer=_Finalists(points, metric),
                proposer_id="frozen:" + digest(points),
                reviewer_id=_REVIEWER,
                reviewer=self,
                policy=policy,
            )
            if store.pass_input(pass_id) is None:
                for case in cases:
                    engine.run_task(case)
            return engine.learn(
                pass_id, shadow_cases=shadow, verification_cases=fresh, activate=True
            )


def publish(run: Investigation, token: Data, best: Data) -> None:
    """Only a verified native proof can move the serving pointer.

    Adoption replays local, content-addressed operations only. A durable pass
    identity disambiguates a crash after successful CAS from a stale session.
    """
    state = token["state"]
    sid = run.session_id
    name = run.host.target_id
    key = digest([sid, token["binding"], state["best"]])
    # The audit never ranks candidates or feeds the search. A missing or
    # contradictory final result does not grant permission to change service.
    audit = state["audits"][-1] if state["audits"] else None
    if not audit or audit["round"] != state["best"] or not audit["result"].get("target_met"):
        state["publication"] = {"pass_id": key, "status": "audit_not_supported"}
        return
    if not any(
        not row.get("diagnostic")
        and row["config"] != best["config"]
        and row["config"] != state["active"]
        and "scores" in row["search"]
        for row in state["rounds"]
    ):
        state["publication"] = {
            "pass_id": key,
            "status": "insufficient_native_finalists",
        }
        return
    quote = run.host.costs.get("adoption", {})
    action = "adoption:" + key
    store = run.store
    if token["expired"]:
        # A local commit and the receipt live in separate databases. Recovery
        # after expiry may only finish accounting for a dispatch that already
        # took place. Never reserve, dispatch or start another native review.
        receipt = store.receipt(sid, action)
        if receipt is None or receipt["status"] in ("reserved", "released"):
            return
        if receipt["stage"] != "adoption" or receipt["request"] != {"pass_id": key}:
            raise ValueError("adoption receipt belongs to a different operation")
    else:
        receipt = store.reserve(
            sid,
            action,
            quote,
            stage="adoption",
            request={"pass_id": key},
            final=True,
            revision=token["revision"],
            lease=run.lease,
        )
    if receipt["status"] == "failed":
        state["publication"] = {"pass_id": key, "status": "failed"}
        return
    if receipt["status"] == "reserved" and not store.dispatch(
        sid, action, revision=token["revision"], lease=run.lease
    ):
        raise ValueError("publication dispatch was superseded")
    with Lifecycle(_directory(run) / "lifecycle.sqlite", compress=True) as registry:
        prior = registry.history(name)[-1]
        if receipt["status"] == "settled":
            recorded = receipt["result"]
            if recorded["pass_id"] != key or recorded["root"] != prior["root"]:
                raise ValueError("settled publication no longer matches the lifecycle")
            state.update(
                head=prior["root"],
                active=prior["state"]["active"],
                publication=recorded,
            )
            return
        result: LearningResult | None
        if prior.get("pass_id") == key:
            result = registry.adoption_result(name, pass_id=key)
        else:
            if state["head"] != prior["root"]:
                raise ValueError("stale publication")
            if token["expired"]:
                # The authoritative journal still points at the original head.
                # This fixed-price local attempt ended without activation.
                state["publication"] = {"pass_id": key, "status": "failed"}
                store.settle(sid, action, quote, result=state["publication"], failed=True)
                return
            result = _Review(run, state, best).govern(key)
            if result and result.adopted:
                if run.host.discovery:
                    # A local proof can take long enough for a data grant to change.
                    # Never invoke a host callback inside the SQLite write fence.
                    from ..discovery.acquisition import reference

                    reference(run, best, operational=True)
                with store.authorize(
                    sid, stage="adoption", revision=token["revision"], lease=run.lease
                ):
                    registry.adopt(
                        name,
                        expected=state["active"],
                        configuration=best["config"],
                        result=result,
                        authorized=True,
                        expected_head=state["head"],
                        context=run.goal.root,
                    )
        latest = registry.history(name)[-1]
        state.update(head=latest["root"], active=latest["state"]["active"])
        publication = {
            "pass_id": key,
            "status": "adopted" if latest.get("pass_id") == key else "native_rejected",
            "root": latest["root"],
            "proof": result.native.root if result else None,
        }
    store.settle(sid, action, quote, result=publication)
    state["publication"] = publication


def monitor(run: Investigation, token: Data) -> None:
    state = token["state"]
    index = len(state["monitoring"])
    best = _best(state)
    if (
        best is None
        or index >= len(run.host.cohorts.monitoring)
        or "monitoring" not in run.host.costs
    ):
        raise ValueError("monitoring requires a recommendation, fresh cohort and funded quote")
    name = run.host.target_id
    with Lifecycle(_directory(run) / "lifecycle.sqlite", compress=True) as registry:
        latest = registry.history(name)[-1]
        key = digest([run.session_id, "monitoring", index, run.goal.root])
        recovered = next(
            (v for v in latest.get("observations", ()) if v["evidence_id"] == key), None
        )
        if latest["root"] != state["head"] and not recovered:
            raise ValueError("stale monitored revision")
        receipt = run.sample(
            token,
            stage="monitoring",
            index=index,
            cohort=run.host.cohorts.monitoring[index],
            config=best["config"],
            incumbent=state["baseline"],
            quote=run.host.costs["monitoring"],
        )
        report = _outcome(receipt)
        state["looks"] += 1
        valid = receipt["status"] == "settled" and "metrics" in report
        explicit = state.get("application")
        if valid and "question_id" in best:
            from ..discovery.acquisition import reference

            # The receipt can be older than this attempt (a crash between
            # settlement and publication). Respect the release at the CAS.
            # If the CAS already committed, recover that exact observation.
            try:
                if recovered:
                    if recovered["stale"]:
                        raise PermissionError("source unavailable when monitoring committed")
                else:
                    reference(run, best, operational=True)
            except PermissionError:
                valid = False
                report = {
                    "error": "information_unavailable",
                    "qualified": False,
                    "inconclusive": True,
                    "measurement_root": digest(report),
                }
        if (
            state.get("publication", {}).get("status") == "adopted"
            and not recovered
            and (valid or explicit)
        ):
            tick = latest["now"] + 1
            passed = report.get("target_met", False)
            observation = Observation(
                evidence_id=key,
                subject=registry.subject(name),
                context=run.goal.root,
                observed_at=tick,
                disposition="accepted" if passed else "rejected" if valid else "inconclusive",
                stale=not valid,
                protected_failure=valid and not report.get("feasible", False),
                independent_review=True,
            )
            with run.store.authorize(
                run.session_id,
                stage="monitoring",
                revision=token["revision"],
                lease=run.lease,
            ):
                registry.monitor(
                    name,
                    observations=[observation],
                    policy=EffectivenessPolicy(max_age=1),
                    context=run.goal.root,
                    now=tick,
                    authorized=True,
                    expected_head=state["head"],
                )
            latest = registry.history(name)[-1]
        state["monitoring"].append(
            {
                "report": report,
                "action": "inconclusive"
                if not valid
                else latest["kind"]
                if run.automatic or explicit
                else "observation",
            }
        )
        state.update(head=latest["root"], active=latest["state"]["active"])
        if explicit:
            explicit.update(
                status="verified"
                if digest(state["active"]) == explicit["artifact_root"]
                else "rolled_back",
                observed_head=state["head"],
                monitoring=receipt["invoice"],
            )
        if run.lease:
            state["cycle_complete"] = True
        if state["phase"] == "post_application":
            state["phase"] = "stopped"
            run.save(token, status="completed", mandatory={})
        else:
            run.save(token)
