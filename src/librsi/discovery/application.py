"""Individually approved local activation, verification and withdrawal.

The host's external deployment remains separate. An owner can interrupt at
each boundary and retry the same approval against the same reviewed bytes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..identity import digest
from ..lifecycle import Lifecycle
from ..longitudinal import EffectivenessPolicy, Observation
from ..resources import BudgetExceeded
from ..sessions.execution import InadequateEvidence, UncertainCharge, evidence_keys
from ..sessions.host import total
from ..sessions.publication import _directory, monitor, publish
from ..sessions.rounds import Investigation, _best
from .acquisition import reference
from .records import label

if TYPE_CHECKING:
    from ..sessions.controller import Sessions

type Data = dict[str, Any]


def _binding(state: Data, plan: str) -> str:
    approval = state["application"]
    return digest(
        [
            "local-application-v1",
            plan,
            approval["artifact_root"],
            approval["target_root"],
            approval["approval_id"],
            approval["prior_head"],
        ]
    )


def check(run: Investigation, state: Data) -> None:
    """Reject an altered pass, selected artifact or deployment receipt."""
    approval = state["application"]
    best = _best(state)
    if (
        not best
        or approval["intent"] != _binding(state, run.plan.root)
        or digest(best["config"]) != approval["artifact_root"]
        or digest([run.host.target_root, state["baseline"]]) != approval["target_root"]
    ):
        raise ValueError("application no longer matches the approved decision")
    if "receipt" in approval:
        receipt = run.store.receipt(run.session_id, "adoption:" + state["publication"]["pass_id"])
        if (
            not receipt
            or receipt["status"] != "settled"
            or receipt["result"] != state["publication"]
            or approval["receipt"]
            != digest([approval["intent"], receipt["invoice"], receipt["result"]])
        ):
            raise ValueError("application receipt no longer matches the publication")


def approve(
    controller: Sessions, sid: str, *, artifact_root: str, target_root: str, approval_id: str
) -> None:
    """Start or recover an exact, owner-approved revision. No budget increase."""
    token, plan = controller._open(sid)
    host = controller.host
    if not host.discovery or not host.allow_adoption or host.schedule:
        raise PermissionError("no manual application grant")
    run = controller._worker(sid, plan)
    state = token["state"]
    requested = dict(
        artifact_root=label(artifact_root),
        target_root=label(target_root),
        approval_id=label(approval_id),
    )
    if "application" in state:
        if any(state["application"][key] != value for key, value in requested.items()):
            raise ValueError("application approval already bound to another decision")
        check(run, state)
    else:
        if approval_id in state["approvals"]:
            raise ValueError("approval already used")
        controller._current(token)
        best = _best(state)
        if (
            not best
            or state["review"]
            or not best["target_met"]
            or not state["audits"]
            or state["audits"][-1]["round"] != best["index"]
            or not state["audits"][-1]["result"].get("target_met")
            or (state["monitoring"] and not state["monitoring"][-1]["report"].get("target_met"))
        ):
            raise ValueError("application requires the independently supported final artifact")
        if artifact_root != digest(best["config"]) or target_root != digest(
            [host.target_root, state["active"]]
        ):
            raise ValueError("the exact artifact and observed target are required")
        if "monitoring" not in host.costs or len(state["monitoring"]) >= len(
            host.cohorts.monitoring
        ):
            raise ValueError("reserve fresh post-application observations")
        if "adoption" not in host.costs:
            raise ValueError("the owner must quote local adoption")
        reference(run, best, operational=True)
        state["application"] = {
            **requested,
            "prior_head": state["head"],
            "status": "approved",
            "scope": "local",
        }
        state["application"]["intent"] = _binding(state, plan.root)
        state["approvals"][approval_id] = state["application"]["intent"]
        state["phase"] = "application"
        token = run.store.begin_application(
            sid,
            revision=token["revision"],
            approval_id=approval_id,
            state=state,
            mandatory=total(host.costs["adoption"], host.costs["monitoring"]),
            monitoring=evidence_keys(host, host.cohorts.monitoring[len(state["monitoring"])]),
        )
    if state["phase"] in ("application", "post_application") or (
        state["phase"] == "withdrawal" and state.get("automatic_restore")
    ):
        run.run()


def _blocked(run: Investigation, token: Data, best: Data) -> str | None:
    if token["expired"]:
        return "expired"
    if token["status"] != "running":
        return str(token["status"])
    try:
        reference(run, best, operational=True)
    except PermissionError:
        return "revoked"
    return None


def _unwind(run: Investigation, token: Data, best: Data, reason: str) -> None:
    """Account for a local attempt even if it outlived the original approval.

    The target lock is held by the caller. The lifecycle is authoritative for
    whether this exact local compare-and-swap committed. Never run a fresh
    proof or dispatch a new action on expired authority.
    """
    sid, state = run.session_id, token["state"]
    key = digest([sid, token["binding"], state["best"]])
    action = "adoption:" + key
    receipt = run.store.receipt(sid, action)
    with Lifecycle(_directory(run) / "lifecycle.sqlite", compress=True) as registry:
        prior = registry.history(run.host.target_id)[-1]
    committed = prior.get("pass_id") == key
    if committed or receipt and receipt["status"] == "settled":
        if not receipt or receipt["status"] not in ("dispatched", "settled"):
            raise ValueError("missing activation dispatch for the recorded application")
        # publish recognizes both a committed pass and a settled invoice.
        publish(run, token, best)
        return
    if receipt:
        if receipt["status"] == "reserved":
            run.store.release(sid, action)
        elif receipt["status"] == "dispatched":
            # This is the host's fixed local proof fee, not an estimate of
            # an uncertain external bill.
            run.store.settle(sid, action, receipt["maximum"], result={"error": reason}, failed=True)
    state["publication"] = {"pass_id": key, "status": reason}


def advance(run: Investigation, token: Data) -> None:
    state = token["state"]
    check(run, state)
    if state["phase"] == "withdrawal":
        if not state.get("automatic_restore"):
            raise PermissionError("recover by repeating the exact withdrawal")
        _restore(run, token)
        return
    best = _best(state)
    assert best is not None
    reason = _blocked(run, token, best)
    if state["phase"] == "application":
        if not reason:
            try:
                publish(run, token, best)
            except (BudgetExceeded, PermissionError):
                token = run.load()
                state = token["state"]
                reason = _blocked(run, token, best) or "authorization_lost"
        if reason:
            _unwind(run, token, best, reason)
        record = state["publication"]
        approval = state["application"]
        if record["status"] != "adopted":
            approval["status"] = record["status"]
            state["phase"] = "stopped"
            run.save(token, status="completed", mandatory={})
            return
        receipt = run.store.receipt(run.session_id, "adoption:" + record["pass_id"])
        if not receipt or receipt["status"] != "settled":
            raise ValueError("application requires a settled adoption receipt")
        approval.update(
            status="applied", receipt=digest([approval["intent"], receipt["invoice"], record])
        )
        state["phase"] = "post_application"
        token = run.save(token, mandatory={})
        reason = reason or _blocked(run, token, best)
    if not reason:
        try:
            monitor(run, token)
            return
        except UncertainCharge:
            # The only allowed next step for an ambiguous provider bill is
            # reconciliation. Pending effects also block sibling applications.
            return
        except (BudgetExceeded, InadequateEvidence, PermissionError) as exc:
            token = run.load()
            reason = _blocked(run, token, best) or type(exc).__name__
    _restore_unverified(run, token, reason)


def _restore_unverified(run: Investigation, token: Data, reason: str) -> None:
    """Undo an unverified activation with no new paid or external effects."""
    state = token["state"]
    index = len(state["monitoring"])
    action = f"monitoring:{index}"
    receipt = run.store.receipt(run.session_id, action)
    if receipt and receipt["status"] == "reserved":
        run.store.release(run.session_id, action)
        token = run.load()
        state = token["state"]
    if token["open"]:
        return
    if receipt and receipt["status"] in ("failed", "settled"):
        key = digest([run.session_id, "monitoring", index, run.goal.root])
        with Lifecycle(_directory(run) / "lifecycle.sqlite", compress=True) as registry:
            prior = registry.history(run.host.target_id)[-1]
        if any(item["evidence_id"] == key for item in prior.get("observations", ())):
            # Crash after an authorized monitoring CAS, before checkpoint.
            # Reconstruct its result without a new observation or invoice.
            monitor(run, token)
            return
    approval = state["application"]
    approval["interrupted_by"] = reason
    state.update(
        phase="withdrawal",
        automatic_restore=True,
        restore_intent=digest(["unverified", approval["intent"], reason]),
    )
    _restore(run, run.save(token))


def withdraw(controller: Sessions, sid: str, *, artifact_root: str, approval_id: str) -> None:
    """Withdraw consent using a stale-evidence marker, never a fabricated test."""
    token, plan = controller._open(sid)
    state = token["state"]
    approval = state.get("application")
    if (
        not controller.host.discovery
        or not approval
        or approval["artifact_root"] != artifact_root
        or token["open"]
    ):
        raise ValueError("withdrawal requires this exact settled activation")
    run = controller._worker(sid, plan)
    check(run, state)
    key = digest(["withdraw", approval["intent"], label(approval_id)])
    previous = state["approvals"].get(approval_id)
    if previous is not None:
        if previous != key:
            raise ValueError("withdrawal approval already used")
        if approval["status"] == "rolled_back":
            return
    else:
        controller._current(token)
        if (
            approval["status"] not in ("verified", "applied")
            or digest(state["active"]) != artifact_root
            or state["phase"] not in ("stopped", "post_application")
        ):
            raise ValueError("no active, settled artifact to withdraw")
        state.update(phase="withdrawal", restore_intent=key)
        state["approvals"][approval_id] = key
        token = run.save(token)
    _restore(run, token)


def _restore(run: Investigation, token: Data) -> None:
    state = token["state"]
    key = state["restore_intent"]
    name = run.host.target_id
    with Lifecycle(_directory(run) / "lifecycle.sqlite", compress=True) as registry:
        prior = registry.history(name)[-1]
        if not any(item["evidence_id"] == key for item in prior.get("observations", ())):
            with run.store.restoring(run.session_id, token["revision"], key):
                now = prior["now"] + 1
                registry.monitor(
                    name,
                    observations=[
                        Observation(
                            key,
                            registry.subject(name),
                            run.goal.root,
                            now,
                            "inconclusive",
                            stale=True,
                        )
                    ],
                    policy=EffectivenessPolicy(max_age=1),
                    context=run.goal.root,
                    now=now,
                    authorized=True,
                    expected_head=state["head"],
                )
        latest = registry.history(name)[-1]
        if digest(latest["state"]["active"]) != digest(state["baseline"]):
            raise ValueError("withdrawal did not restore the approved baseline")
        state.update(head=latest["root"], active=latest["state"]["active"], phase="stopped")
        state["application"].update(
            status="rolled_back", observed_head=latest["root"], withdrawal=key
        )
    if token["status"] == "running":
        run.save(token, status="completed", mandatory={})
    else:
        # Restoring consent is free even if the account is cancelled
        # with a negative balance. Preserve that status and all charges.
        run.save(token)
