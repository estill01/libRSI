"""Plan, authorize, execute, inspect and continue one registered investigation."""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Self

from ..autonomous import journal
from ..autonomous.contracts import Target
from ..identity import digest
from ..lifecycle import Lifecycle
from ..resources import BudgetExceeded
from .execution import Data, UncertainCharge
from .host import Host, amounts, final_reserve, total
from .opportunities import report as exploration_report
from .planning import Plan, Request, admit, plan
from .rounds import Investigation, _best, _funded
from .store import SessionStore


def _checkpoint(token: Data) -> str:
    return digest(
        [
            token[k]
            for k in (
                "session_id",
                "binding",
                "revision",
                "status",
                "spent",
                "reserved",
            )
        ]
    )


def _difference(before: Data, after: Data) -> Data:
    return {
        k: {"before": before.get(k), "after": after.get(k)}
        for k in sorted(before.keys() | after.keys())
        if k not in before or k not in after or digest(before[k]) != digest(after[k])
    }


def continuation_amount(amount: float | Mapping[str, float]) -> dict[str, float]:
    """Validate an approval before it can open a profile or change an account."""
    if isinstance(amount, Mapping):
        increment = dict(amounts(amount))
        if not any(increment.values()):
            raise ValueError("supply a positive increment or numeric zero to decline")
        return increment
    dollars = amounts({"dollars": amount})
    return dict(dollars) if amount else {}


class Sessions:
    """A local profile, registered adapter and one durable account per request ID."""

    def __init__(
        self,
        directory: str | Path,
        host: Host,
        *,
        clock: Callable[[], float] = time.time,
    ):
        self.directory = Path(directory).expanduser().resolve()
        self.host, self.clock = host, clock
        self.store = SessionStore(self.directory / "sessions.sqlite", clock=clock)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.store.close()

    def plan(self, request: Request) -> Data:
        return plan(self.host, request).to_dict()

    def _open(self, sid: str) -> tuple[Data, Plan]:
        token = self.store.load(sid)
        return token, self._contract(token)

    def _contract(self, token: Data) -> Plan:
        if token["target"] != self.host.target_id:
            raise ValueError("session belongs to a different registered target")
        contract = admit(self.host, Request.from_dict(token["state"]["request"]), token["binding"])
        return contract

    def _worker(self, sid: str, contract: Plan, lease: str | None = None) -> Investigation:
        return Investigation(self.store, sid, self.host, contract, clock=self.clock, lease=lease)

    def _create(self, sid: str, contract: Plan) -> None:
        """Reserve registered panels before a new session becomes resumable.

        Only hosts sharing a durable discovery catalog and owner profile
        coordinate exchange exclusions. The registration is conservative.
        An interruption between the catalog and session commits leaves the
        declared panels reserved for session use, without spending the grant.
        """
        host = self.host
        journal.bind(
            self.directory,
            Target(
                host.target_id,
                host.initial,
                host.scope.domain,
                version=host.target_root,
            ),
        )
        with Lifecycle(self.directory / "lifecycle.sqlite", compress=True) as registry:
            active = registry.initialize(host.target_id, host.initial)
            head = registry.history(host.target_id)[-1]["root"]
        assert contract.goal is not None
        state = {
            "request": contract.request.to_dict(),
            "progress_unit": "normalized utility"
            if contract.goal.weights
            else contract.goal.primary.unit,
            "weighted_progress": bool(contract.goal.weights),
            "head": head,
            "active": active,
            "baseline": active,
            "proposals": host.candidates,
            "rounds": [],
            "looks": 0,
            "after_review": 0,
            "confirmation": 0,
            "verification": 0,
            "audit_index": 0,
            "audits": [],
            "monitoring": [],
            "approvals": {},
            "phase": "prepare" if host.prepare else "rounds",
            "first_hit_cost": None,
            "first_hit_round": None,
            "accounted": 0,
            "best": None,
            "review": False,
            "frontier": [],
            "reason": None,
        }
        if host.outcome_source:
            # Identical IDs and plans in two profiles must not share receipts.
            state["outcome_nonce"] = secrets.token_hex(16)
        split_roles = None
        if host.discovery is not None:
            from ..discovery.lineage import partitions, projection_root

            split_roles = partitions(host.cohorts)
            if host.discovery.catalog is not None:
                from ._account import number

                expires = host.schedule.expires_at if host.schedule else host.expires_at
                if expires is not None and number(self.clock()) >= number(expires):
                    raise BudgetExceeded("session grant expired")
                host.discovery.catalog._reserve_session(host.cohorts)
            state.update(
                registration=digest(host.discovery.to_dict()),
                discovery_schema=1,
                open_proposals=host.discovery.propose is not None,
            )
            state["projection_root"] = projection_root(state)
        settings = host.schedule.to_dict() if host.schedule else {"expires_at": host.expires_at}
        self.store.create(
            sid,
            target=host.target_id,
            binding=contract.root,
            state=state,
            caps=dict(contract.caps),
            mandatory=final_reserve(host, contract.mode),
            partitions=split_roles,
            **settings,
        )

    def _current(self, token: Data) -> None:
        with Lifecycle(self.directory / "lifecycle.sqlite", compress=True) as registry:
            head = registry.history(self.host.target_id)[-1]
        state = token["state"]
        if state["head"] != head["root"]:
            # Local publication can have committed immediately before a crash.
            if state["phase"] in ("finish", "application") and head.get("pass_id") == digest(
                [token["session_id"], token["binding"], state["best"]]
            ):
                return
            raise ValueError("stale serving revision, start a new plan")

    def start(self, session_id: str, request: Request) -> Data:
        contract = plan(self.host, request)
        if not contract.ready:
            return contract.to_dict()
        contract = admit(self.host, request)
        with journal.owner(self.directory, self.host.target_id):
            try:
                token = self.store._load_running(session_id, binding=contract.root)
            except KeyError:
                self._create(session_id, contract)
                token = self.store.load(session_id)
            if token is not None and not self.host.schedule and token["status"] == "running":
                if token["state"]["phase"] in ("application", "post_application", "withdrawal"):
                    raise PermissionError(
                        "resume the exact application approval to recover this operation"
                    )
                self._current(token)
                self._worker(session_id, contract).run()
        return self.report(session_id)

    def status(self, session_id: str) -> Data:
        token, contract = self._open(session_id)
        if contract.policy.exploration is None:
            return self._status(token, contract)
        token, receipts = self.store.snapshot(session_id)
        return self._status(token, contract, receipts)

    def _status(self, token: Data, contract: Plan, receipts: Sequence[Data] = ()) -> Data:
        state = token["state"]
        result = {
            k: token[k]
            for k in (
                "session_id",
                "target",
                "status",
                "caps",
                "remaining",
                "spent",
                "reserved",
                "available",
                "expires_at",
                "expired",
                "next_at",
            )
        }
        result.update(
            checkpoint=_checkpoint(token),
            plan_root=contract.root,
            mode=contract.mode,
            goal_root=contract.goal.root if contract.goal else None,
            policy_root=digest(contract.policy.to_dict()),
            reason=state["reason"],
            round_count=len(state["rounds"]),
            phase=state["phase"],
        )
        if contract.policy.exploration is not None:
            result["exploration"] = exploration_report(
                token, receipts, self.host.scope.domain, contract.policy.exploration
            )
        if token["status"] in ("paused", "cancelled") or token["expired"]:
            # A remainder is not authorization to start more work.
            result["available"] = dict.fromkeys(token["available"], 0)
        if token["status"] == "cancelled":
            result["reason"] = "cancelled"
        elif token["status"] == "paused":
            result["reason"] = state["reason"] or "user_pause"
        elif token["expired"]:
            result["reason"] = "expired"
        elif token["now"] < token.get("defer_until", 0):
            result["reason"] = "awaiting_renewal"
            result["next_at"] = max(token["next_at"] or 0, token["defer_until"])
        elif token["open"]:
            result["reason"] = "pending_receipt"
        return result

    def public_report(self, session_id: str, *, prices: Sequence[float] = (0, 10, 25)) -> Data:
        """Return the same redacted, read-only report as a registered session client."""
        from ..service.sessions import _public_result

        if self.host.discovery is not None:
            raise ValueError("use the registered discovery service for a public discovery report")
        return _public_result(self.report(session_id, prices=prices), "read")

    def report(self, session_id: str, *, prices: Sequence[float] = (0, 10, 25)) -> Data:
        """Inspect an operator report, including private preparation and evaluator metadata."""
        token, receipts = self.store.snapshot(session_id)
        contract = self._contract(token)
        state = token["state"]
        result = self._status(token, contract, receipts)
        best = None if state["review"] else _best(state)
        recommendation = best["config"] if best else None
        decision = state.get("decision", {})
        remaining = token["remaining"].get("dollars", 0)
        target_gain = None
        assert contract.goal is not None
        if (
            not self.host.discovery
            and len(contract.goal.objectives) == 1
            and not state.get("weighted_progress")
        ):
            for row in state["rounds"]:
                report = row.get("verification", row.get("confirmation", {}))
                if "metrics" in report:
                    stat = report["metrics"][contract.goal.primary.key]
                    if stat["target"] is not None and stat["threshold"] is not None:
                        target_gain = contract.goal.primary.sign * (
                            stat["threshold"] - stat["baseline"]
                        )
                    break
        history = state["rounds"]
        if self.host.discovery:
            from ..discovery.decisions import trajectory

            history = trajectory(history)
            # Use only a development baseline to estimate distance to target.
            target_gain = None
            if len(contract.goal.objectives) == 1 and not state.get("weighted_progress"):
                for row in state["rounds"]:
                    key = contract.goal.primary.key
                    stat = row.get("search", {}).get("metrics", {}).get(key, {})
                    if stat.get("threshold") is not None:
                        target_gain = contract.goal.primary.sign * (
                            stat["threshold"] - stat["baseline"]
                        )
                        break
        quotes = contract.policy.preview(
            history, prices, remaining=remaining, target_gain=target_gain
        )
        # Compare complete, still possible continuations under every cap.
        runner = self._worker(session_id, contract)
        required = (
            {}
            if token.get("resume_status") == "completed"
            else token["mandatory"]
            if state["phase"] in ("audit", "finish")
            else final_reserve(self.host, contract.mode)
        )
        may_resume = (
            token["status"] == "paused"
            and not token["expired"]
            and not state["review"]
            and not state.get("scope_review")
        )
        attempts = (
            runner.preview_attempts(token)
            if may_resume and any(0 < quote["price"] <= remaining for quote in quotes)
            else ()
        )
        for quote in quotes:
            quote["sunk"] = token["spent"].get("dollars", 0)
            quote["mandatory_cost"] = required.get("dollars", 0) if quote["price"] else 0
            quote["total_to_authorize"] = total(
                {"dollars": quote["mandatory_cost"]}, {"dollars": quote["price"]}
            )["dollars"]
            quote["dollars_funded"] = quote["total_to_authorize"] <= remaining
            quote["funded"] = not quote["price"]
            if quote["price"] and quote["dollars_funded"] and may_resume:
                try:
                    runner.continuation(
                        token, {"dollars": quote["total_to_authorize"]}, preview=attempts
                    )
                except (BudgetExceeded, ValueError):
                    pass
                else:
                    quote["funded"] = True
            quote["requires_approval"] = bool(quote["price"])
            quote["authorized"] = not quote["price"]
            if quote["net"] is not None:
                quote["net"] -= quote["mandatory_cost"]
        if "evidence_warning" in state:
            result["evidence_warning"] = state["evidence_warning"]
        audits = state["audits"]
        active = state["active"]
        current_head = False
        if (self.directory / "lifecycle.sqlite").exists():
            with Lifecycle(self.directory / "lifecycle.sqlite", compress=True) as registry:
                active = registry.active(self.host.target_id).to_dict()
                if self.host.outcome_source:
                    current_head = (
                        registry.history(self.host.target_id)[-1]["root"] == state["head"]
                    )
        result.update(
            baseline=state["baseline"],
            active=active,
            recommended=recommendation,
            baseline_version=digest([self.host.target_root, state["baseline"]]),
            active_version=digest([self.host.target_root, active]),
            recommended_version=digest([self.host.target_root, recommendation])
            if recommendation is not None
            else None,
            progress_unit=state.get("progress_unit", contract.goal.primary.unit),
            diff=_difference(state["baseline"], recommendation) if recommendation else {},
            best=best["verification"] if best else None,
            target_met=bool(best and best["target_met"]),
            first_hit_cost=state["first_hit_cost"],
            first_hit_round=state["first_hit_round"],
            first_hit_usage=state.get("first_hit_usage"),
            rounds=state["rounds"],
            decision=decision,
            forecast=decision.get("forecast"),
            options=quotes,
            looks=state["looks"],
            exploratory=self.host.exploratory,
            plan=contract.to_dict(),
            preparation=state.get("preparation"),
            frontier=[state["rounds"][i]["config"] for i in state["frontier"]],
            audit=audits[-1]["result"] if audits else None,
            audit_supported=bool(
                audits
                and best
                and audits[-1]["round"] == best["index"]
                and audits[-1]["result"].get("target_met")
            ),
            recommendation_current=(
                not state["monitoring"]
                or state["monitoring"][-1]["report"].get("target_met", False)
            )
            if best
            else None,
            audits=audits,
            monitoring=state["monitoring"],
            publication=state.get("publication"),
            receipts=[
                {
                    **{
                        key: r[key] for key in ("action_id", "stage", "status", "actual", "maximum")
                    },
                    **(
                        {"probe_round": r["request"]["probe_round"]}
                        if isinstance(r.get("request"), Mapping) and r["request"].get("probe_round")
                        else {}
                    ),
                    **(
                        {"minimum": r["minimum"]}
                        if r["status"] == "dispatched" and "minimum" in r
                        else {}
                    ),
                    **({"peak_mb": r["peak_mb"]} if "peak_mb" in r else {}),
                    **({"lifetime_hold": r["lifetime_hold"]} if "lifetime_hold" in r else {}),
                    **({"meter": "ledger"} if "preparation_revision" in r else {}),
                }
                for r in receipts
            ],
        )
        if self.host.operating_cost_metric is not None:
            name = self.host.operating_cost_metric
            metric = next(m for m in contract.goal.metrics if m.key == name)
            result["operating_cost"] = {
                "metric": name,
                "unit": metric.unit,
                "verified": best["verification"]["metrics"][name] if best else None,
                "audit": result["audit"].get("metrics", {}).get(name)
                if result["audit"] and best and audits[-1]["round"] == best["index"]
                else None,
            }
        if self.host.discovery:
            from ..discovery.insights import describe

            if "application" in state:
                from ..discovery.application import check

                check(runner, state)
            result["discovery"] = describe(runner, token, receipts)
            if best and "question_id" in best:
                from ..discovery.acquisition import reference

                try:
                    reference(runner, best, operational=True)
                except PermissionError:
                    result["recommendation_current"] = False
                    result["discovery"]["source_unavailable"] = True
            if "application" in state:
                result["discovery"]["application_current"] = bool(
                    state["application"]["status"] == "verified"
                    and result["recommendation_current"]
                    and digest(active) == state["application"]["artifact_root"]
                )
        source = self.host.outcome_source
        if self.host.discovery is None:
            # An evaluator's private evidence is never authority for this claim.
            audit = result["audit"] or {}
            proof = audit.get("service_outcome")
            survey = audit.get("metrics", {}).get(contract.goal.primary.key, {})
            result["live_claim"] = bool(
                source
                and proof
                and proof["reference"] == source.reference
                and current_head
                and token["status"] in ("completed", "paused")
                and state["phase"] == "stopped"
                and not token["open"]
                and not token["expired"]
                and result["recommendation_current"]
                and result["target_met"]
                and result["audit_supported"]
                # A weighted win on a different metric cannot certify the survey.
                and (survey.get("lower") or 0) > 0
                and (survey.get("increment_lower") or 0) > 0
                and 0 <= token["now"] - proof["observed_at"] < source.max_age
            )
        result["outcome_root"] = digest(
            [
                contract.root,
                result["status"],
                result["reason"],
                recommendation,
                active,
                result["target_met"],
                result["best"],
                result["spent"],
                result["audit"],
                *([result["live_claim"]] if source else []),
            ]
        )
        return result

    def replay(self, session_id: str) -> Data:
        """Read decisions and the reconciled invoice without executing the host."""
        from ..discovery.journal import replay

        token, receipts = self.store.snapshot(session_id)
        self._contract(token)
        return replay(token, receipts)

    def decline(self, session_id: str, *, checkpoint: str) -> Data:
        return self.resume(session_id, checkpoint, digest(["decline", checkpoint]), 0)

    def pause(self, session_id: str) -> Data:
        self._open(session_id)
        self.store.pause(session_id)
        return self.status(session_id)

    def cancel(self, session_id: str) -> Data:
        self._open(session_id)
        self.store.cancel(session_id)
        return self.report(session_id)

    def resume(
        self,
        session_id: str,
        checkpoint: str,
        approval_id: str,
        amount: float | Mapping[str, float],
    ) -> Data:
        """Approve dollars or a complete per-meter increment. Numeric zero declines."""
        increment = continuation_amount(amount)
        with journal.owner(self.directory, self.host.target_id):
            token, contract = self._open(session_id)
            state = token["state"]
            if state["phase"] in ("application", "post_application", "withdrawal"):
                raise PermissionError("recover the previously approved application or withdrawal")
            identity = digest([checkpoint, amount])
            previous = state["approvals"].get(approval_id)
            if previous is not None:
                if previous != identity:
                    raise ValueError("approval id already used for another decision")
            else:
                if token["status"] != "paused" or checkpoint != _checkpoint(token):
                    raise ValueError("stale or unpaused checkpoint")
                self._current(token)
                if isinstance(amount, Mapping) and set(increment) != set(token["caps"]):
                    raise ValueError("include exactly the session's capped meters")
                if not increment:
                    if not isinstance(approval_id, str) or not approval_id.strip():
                        raise ValueError("supply a decision id")
                    state["approvals"][approval_id] = identity
                    self.store.cas(
                        session_id,
                        token["revision"],
                        state,
                        status="cancelled",
                        mandatory={},
                    )
                    return self.report(session_id)
                if state.get("scope_review"):
                    raise PermissionError("review the proposed scope before spending")
                if state["review"]:
                    raise ValueError("a new plan must resolve the trade-off before spending")
                if state["phase"] == "stopped" and token["resume_status"] != "completed":
                    proxy_only = self.host.exploratory and contract.policy.exploration is not None
                    if not proxy_only and not self._worker(session_id, contract)._has_evidence(
                        state
                    ):
                        raise ValueError("need fresh confirmation, verification and audit cohorts")
                    state.update(
                        phase="rounds",
                        after_review=len(state["rounds"]),
                        reason=None,
                        accounted=token["spent"].get("dollars", 0),
                    )
                mandatory = self._worker(session_id, contract).continuation(token, increment)
                state["approvals"][approval_id] = identity
                token = self.store.resume(
                    session_id,
                    revision=token["revision"],
                    approval_id=approval_id,
                    state=state,
                    increment=increment,
                    mandatory=mandatory,
                    defer_to_renewal=contract.policy.exploration is not None
                    and self.host.schedule is not None,
                )
            if not previous and not self.host.schedule and token["status"] == "running":
                self._worker(session_id, contract).run()
        return self.report(session_id)

    def review_scope(
        self, session_id: str, *, checkpoint: str, plan: str, approval_id: str, accept: bool
    ) -> Data:
        """Approve one disclosed change in scope without granting additional spending."""
        from ..discovery.consent import decide_review

        with journal.owner(self.directory, self.host.target_id):
            decide_review(
                self,
                session_id,
                checkpoint=checkpoint,
                plan=plan,
                approval_id=approval_id,
                accept=accept,
            )
        return self.report(session_id)

    def answer(
        self,
        session_id: str,
        question_id: str,
        *,
        source: str,
        version: str,
        respondent: str,
        reference: str | None,
        actual: Mapping[str, float],
        disposition: str = "accepted",
    ) -> Data:
        """Settle a delayed, owner-attested answer and resume only existing authority."""
        from ..discovery.acquisition import Answer, settle

        with journal.owner(self.directory, self.host.target_id):
            token, contract = self._open(session_id)
            if self.host.discovery is None:
                raise ValueError("the plan has no information authority")
            receipt = settle(
                self.store,
                session_id,
                question_id,
                source=source,
                version=version,
                answer=Answer(respondent, reference, actual, disposition),
                inquiries=self.host.discovery.inquiries,
            )
            if (
                receipt["status"] != "dispatched"
                and token["state"]["phase"] == "rounds"
                and not self.host.schedule
                and token["status"] == "running"
            ):
                self._current(token)
                self._worker(session_id, contract).run()
        return self.report(session_id)

    def reconcile(self, session_id: str, action_id: str, actual: Mapping[str, float]) -> Data:
        """Record a known bill without trusting a caller-provided assessment."""
        with journal.owner(self.directory, self.host.target_id):
            self._open(session_id)
            receipt = self.store.receipt(session_id, action_id)
            if receipt is None:
                raise KeyError(action_id)
            if receipt["stage"] == "adoption":
                raise ValueError("recover local adoption through its native proof")
            self.store.settle(
                session_id,
                action_id,
                dict(actual),
                result={"error": "reconciled_without_result"},
                failed=True,
            )
        return self.status(session_id)

    def apply(
        self, session_id: str, *, artifact_root: str, target_root: str, approval_id: str
    ) -> Data:
        """Apply an exact audited proposal locally and verify on unused cases."""
        from ..discovery.application import approve

        with journal.owner(self.directory, self.host.target_id):
            approve(
                self,
                session_id,
                artifact_root=artifact_root,
                target_root=target_root,
                approval_id=approval_id,
            )
        return self.report(session_id)

    def rollback(self, session_id: str, *, artifact_root: str, approval_id: str) -> Data:
        """Explicitly withdraw a local activation, including recovery after interruption."""
        from ..discovery.application import withdraw

        with journal.owner(self.directory, self.host.target_id):
            withdraw(self, session_id, artifact_root=artifact_root, approval_id=approval_id)
        return self.report(session_id)

    def monitor(self, session_id: str) -> Data:
        with journal.owner(self.directory, self.host.target_id):
            token, contract = self._open(session_id)
            if self.host.schedule or token["status"] != "completed":
                raise ValueError("manual monitoring requires a completed unscheduled session")
            self._monitor(self._worker(session_id, contract), token)
        return self.report(session_id)

    @staticmethod
    def _monitor(runner: Investigation, token: Data) -> None:
        from .publication import monitor

        if "application" in token["state"]:
            from ..discovery.application import check

            check(runner, token["state"])
            if (
                token["state"]["application"]["status"] != "verified"
                or token["state"]["phase"] != "stopped"
            ):
                raise ValueError("no active application to monitor")
        try:
            monitor(runner, token)
        except UncertainCharge:
            # Like a disputed search operation, the durable hold must remain
            # visible for explicit reconciliation before new dispatch.
            return

    def trigger(self, session_id: str, trigger_id: str) -> Data:
        self._open(session_id)
        if not self.host.schedule:
            raise ValueError("no schedule authorized")
        self.store.trigger(session_id, trigger_id)
        return self.status(session_id)

    def run_due(self, session_id: str, *, worker: str, ttl: float = 300) -> Data:
        """Run at most one scheduled slot, using fresh evidence at every invocation."""
        _, contract = self._open(session_id)
        lease = self.store.claim_due(session_id, worker=worker, ttl=ttl)
        if not lease and contract.mode == "automatic_if_qualified":
            # Expiry prevents a new lease. The interrupted worker may already
            # have published, so recover its receipt under the target lock.
            token = self.store.load(session_id)
            if token["expired"] and token["state"]["phase"] == "finish":
                with journal.owner(self.directory, self.host.target_id):
                    runner = self._worker(session_id, contract)
                    runner.finish_expired(runner.load())
        if lease:
            with journal.owner(self.directory, self.host.target_id):
                runner = self._worker(session_id, contract, lease["token"])
                token = runner.load()
                state = token["state"]
                if state["phase"] in ("application", "post_application", "withdrawal"):
                    raise PermissionError(
                        "recover the previously approved application or withdrawal"
                    )
                if state.get("slot") != lease["run_id"]:
                    state.update(slot=lease["run_id"], cycle_complete=False)
                    token = runner.save(
                        token,
                        mandatory=final_reserve(self.host, contract.mode)
                        if token["status"] == "running"
                        else {},
                    )
                if not state.get("cycle_complete") or state["phase"] in (
                    "finish",
                    "audit",
                ):
                    if token["status"] == "completed":
                        if _best(state) and len(state["monitoring"]) < len(
                            self.host.cohorts.monitoring
                        ):
                            quote = self.host.costs.get("monitoring")
                            index = len(state["monitoring"])
                            receipt = self.store.receipt(session_id, f"monitoring:{index}")
                            # An existing hold or paid result has already
                            # reduced available funds. Recover it even when
                            # it consumed the final dollar of the grant.
                            paid_or_held = receipt is not None and receipt["status"] != "released"
                            if quote is not None and (
                                paid_or_held or _funded(quote, token["available"])
                            ):
                                self._monitor(runner, token)
                    else:
                        self._current(token)
                        runner.run()
                latest = runner.load()
                if (
                    not latest["expired"]
                    and not latest["open"]
                    and latest["status"] not in ("paused", "cancelled")
                ):
                    self.store.finish(session_id, lease["token"])
        return self.report(session_id)
