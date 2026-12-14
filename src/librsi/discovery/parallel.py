"""Opt-in concurrent development arms on the existing session account.

Only trusted, thread-safe evaluators may use this path. Both reservations land
before the first call. Unknown effects keep their original dispatch identity
and cannot be retried. The compare step is entirely local and reproducible.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from ..identity import digest
from ..resources import BudgetExceeded, Ledger
from ..sessions._trials import ARMS, join
from ..sessions.execution import (
    Actions,
    Data,
    InadequateEvidence,
    UncertainCharge,
    _budget,
    _Invoices,
)
from ..sessions.host import Config, Cost, total
from ..sessions.inputs import Cohort
from ..sessions.metrics import measure


def _split(quote: Cost) -> tuple[Cost, Cost]:
    """Partition every maximum, including memory. Never round authority up."""
    left: dict[str, float] = {}
    right: dict[str, float] = {}
    for meter, amount in quote.items():
        if meter in ("evaluations", "model_calls", "tokens"):
            left[meter] = int(amount) // 2
            right[meter] = int(amount) - left[meter]
        else:
            maximum = Decimal(str(amount))
            left[meter] = float(maximum / 2)
            right[meter] = float(maximum - Decimal(str(left[meter])))
            if Decimal(str(left[meter])) + Decimal(str(right[meter])) != maximum:
                raise ValueError("use an exactly divisible parallel quote")
    return left, right


def pending_cost(run: Actions, row: Data) -> tuple[Cost, bool]:
    """A paused account already excludes held and invoiced slices from headroom."""
    due = []
    failed = False
    for arm, price in zip(ARMS, _split(row["quote"]), strict=True):
        receipt = run.store.receipt(run.session_id, f"search:{row['index']}:{arm}")
        if not receipt or receipt["status"] == "released":
            due.append(price)
        elif receipt["status"] == "failed":
            failed = True
    return (row["quote"] if len(due) == 2 else total(*due)), failed


def trial(
    run: Actions,
    token: Data,
    *,
    action: str,
    request: Data,
    quote: Cost,
    cohort: Cohort,
    protect: Cost | None,
    observe: Callable[[str, Config, Ledger, str, _Invoices], tuple[list[Data], Config]],
    baseline_error: Callable[[list[Data]], Data | None],
    summarize: Callable[[Data, Data], Data],
) -> Data:
    spec = run.host.discovery
    assert spec is not None and spec.parallelism == 2
    row = token["state"]["pending"]
    request = {**request, "plan": run.plan.root, "decision": row["intent"]["id"]}
    if run.plan.policy.exploration is not None and row["strategy"] == "probe":
        request["probe_round"] = row["index"] + 1
    points = (request["baseline"], request["configuration"])
    refs = tuple(map(digest, points))
    if refs[0] == refs[1] or digest(request["incumbent"]) != refs[0]:
        raise ValueError("parallel development requires two distinct arms and a fixed baseline")
    # Bind both child reservations before exposing a case to either worker.
    holds = []
    try:
        for arm, price in zip(ARMS, _split(quote), strict=True):
            child = run._reserve(
                token,
                f"{action}:{arm}",
                "search",
                price,
                {**request, "parallel_trial": action, "arm": arm},
                protect=protect,
                group=cohort,
            )
            if child["maximum"] != price:
                raise ValueError("changed parallel maximum")
            holds.append(child)
    except (BudgetExceeded, InadequateEvidence):
        for held in holds:
            if held["status"] == "reserved":
                run.store.release(run.session_id, held["action_id"])
        raise
    if any(r["status"] == "dispatched" for r in holds):
        raise UncertainCharge(action)

    account = Ledger(_budget(quote))
    fields = {metric.key for metric in run.goal.metrics}
    if row["method"] in spec.probes:
        fields.add("_stages")

    def evaluate(index: int) -> Data:
        def execute(ledger: Ledger, key: str, invoices: _Invoices) -> Data:
            rows, evidence = observe(refs[index], points[index], ledger, key, invoices)
            # Check units, bindings and case identities before projecting the
            # retry data. Only development measurements enter the local receipt.
            measure(run.goal, rows)
            return {
                "rows": [{k: r[k] for k in fields if k in r} for r in rows],
                "evidence": evidence if index else {},
            }

        return run._execute_reserved(token, holds[index], execute, parent=account)

    with ThreadPoolExecutor(max_workers=spec.parallelism, thread_name_prefix="development") as pool:
        futures = [pool.submit(evaluate, i) for i in range(len(holds))]
        children = tuple(f.result() for f in futures)

    # Compare in arm order independently of callback completion order. Failed
    # trials retain all charges. Nothing here calls the evaluator again.
    failure = next((c for c in children if c["status"] == "failed"), None)
    failed = failure is not None
    if failure:
        result = {"error": (failure["result"] or {}).get("error", "failed")}
    else:
        observations = {
            ref: cohort.rows(c["result"]["rows"]) for ref, c in zip(refs, children, strict=True)
        }
        try:
            result = baseline_error(observations[refs[0]]) or summarize(
                observations, {refs[1]: children[1]["result"]["evidence"]}
            )
        except (TypeError, ValueError, ArithmeticError) as exc:
            failed = True
            result = {"error": type(exc).__name__}
    return join(
        run.store,
        token,
        action=action,
        request=request,
        children=children,
        result=result,
        failed=failed,
        lease=run.lease,
    )
