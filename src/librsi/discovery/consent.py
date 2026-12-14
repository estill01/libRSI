"""Scope-only decisions, bound to the selected offer and existing account."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..identity import digest
from ..sessions.controller import _checkpoint
from ..sessions.rounds import Investigation, _best
from ._spaces import Authority, ChangeSpace
from .journal import invoice
from .records import label

if TYPE_CHECKING:
    from ..sessions.controller import Sessions

type Data = dict[str, Any]


def _authority(run: Investigation, token: Data, revision: int) -> Authority:
    state = token["state"]
    best = _best(state)
    ledger = invoice(token, run.store.receipts(run.session_id))
    if not ledger["complete"]:
        raise ValueError("reconcile outstanding work before changing scope")
    return Authority(
        plan=run.plan.root,
        goal=run.goal.root,
        evaluator=run.host.evaluator_id,
        checkpoint=digest([run.session_id, revision, state["head"], state["pending"]["intent"]]),
        ledger_root=ledger["root"],
        permitted=(),
        incumbent=digest(best["config"] if best else state["baseline"]),
        protected=tuple(c.metric.key for c in run.goal.criteria if c.role == "constraint"),
    )


def _offer(run: Investigation, token: Data, authority: Authority, cost: Data) -> Data:
    spec = run.host.discovery
    assert spec is not None
    row = token["state"]["pending"]
    action = spec.actions[row["method"]]
    request = authority.request(
        ChangeSpace(
            action.level,
            size=1,
            entry=cost.get("dollars", 0),
            version=digest(
                [
                    spec.revision,
                    row["method"],
                    action.to_dict(),
                    row["config"],
                    row["intent"]["id"],
                    cost,
                    token["mandatory"],
                ]
            ),
        ),
        risks=action.review_risks,
        checks=action.review_checks,
        alternatives=("retain-incumbent", "decline-investigation"),
    )
    return dict(
        request.to_dict(),
        method=row["method"],
        candidate_root=digest(row["config"]),
        cost=cost,
        final_reserve=token["mandatory"],
    )


def request_review(run: Investigation, token: Data, selected: Data) -> bool:
    """Pause before dispatch, without releasing the closing audit reserve."""
    spec = run.host.discovery
    assert spec is not None
    action = spec.actions.get(selected["method"])
    if not action or not action.review_risks:
        return False
    auth = _authority(run, token, token["revision"])
    offer = _offer(run, token, auth, selected["quote"])
    token["state"].update(scope_review=offer, reason="scope_review", scope_parent=token["revision"])
    run.save(token, status="paused")
    return True


def fresh_scope(run: Investigation, token: Data) -> bool:
    """Recheck the exact pending route without generating offers or reserving cases.

    Scope review may have paused on a diagnostic whose value depends on
    later direct measurements. Validate those panels at their actual offsets.
    Linked routes are uniquely identified by method in the frozen menu.
    """
    state = token["state"]
    pending = state["pending"]
    path = pending["intent"].get("path")
    if not path:
        return bool(run._fresh_options(state, [pending]))
    spec = run.host.discovery
    assert spec is not None
    routes = {route.method: (index, route) for index, route in enumerate(run.host.routes)}
    steps = [pending]
    for method in path["steps"][1:]:
        index, route = routes[method]
        steps.append(
            {
                "route_index": index,
                "method": method,
                "confirmation_groups": route.confirmation_groups,
                "diagnostic": spec.actions[method].diagnostic,
            }
        )
    return run._fresh_path(token, steps, {})


def decide_review(
    controller: Sessions, sid: str, *, checkpoint: str, plan: str, approval_id: str, accept: bool
) -> None:
    """Restart-safe approval. Never reset a comparison, ledger or grant."""
    if type(accept) is not bool or not controller.host.discovery:
        raise ValueError("a scope decision needs an explicit boolean on a discovery plan")
    label(approval_id)
    label(plan)
    token, contract = controller._open(sid)
    state = token["state"]
    identity = digest(["scope", checkpoint, plan, accept])
    previous = state["approvals"].get(approval_id)
    if previous is not None:
        if previous != identity:
            raise ValueError("approval already used for another decision")
        return
    if (
        token["status"] != "paused"
        or token["open"]
        or checkpoint != _checkpoint(token)
        or state.get("scope_review", {}).get("plan") != plan
    ):
        raise ValueError("stale or incorrect scope decision")
    controller._current(token)
    run = controller._worker(sid, contract)
    if accept and not fresh_scope(run, token):
        raise ValueError("scope approval requires a current route with fresh independent evidence")
    offer = state.pop("scope_review")
    authority = _authority(run, token, state.pop("scope_parent"))
    if digest(offer) != digest(_offer(run, token, authority, offer["cost"])):
        raise ValueError("changed candidate, price or scope requires fresh review")
    request = {
        k: offer[k]
        for k in ("parent", "contract", "space", "risks", "checks", "alternatives", "plan")
    }
    granted = authority.decide(request, approval_id=approval_id, plan=plan, accept=accept)
    state.setdefault("scope_decisions", []).append(
        dict(
            plan=plan,
            accepted=accept,
            method=offer["method"],
            candidate_root=offer["candidate_root"],
            action=state["pending"]["intent"]["id"],
            authority=granted.root,
            previous=authority.root,
            cost=offer["cost"],
            level=offer["space"]["level"],
        )
    )
    state["approvals"][approval_id] = identity
    if accept:
        state["pending"].update(scope_plan=plan, started=run.clock())
        state["reason"] = None
    else:
        state.pop("pending")
        best = _best(state)
        state.update(
            reason="scope_declined",
            phase="audit"
            if best and not state["review"] and state["audit_index"] < len(run.host.cohorts.audits)
            else "finish",
        )
    # Omitting the increment preserves the original account's allowance,
    # including a smaller continuation grant, down to each individual meter.
    run.store.resume(sid, revision=token["revision"], approval_id=approval_id, state=state)
    if not run.host.schedule:
        run.run()
