"""Receipt-bound execution. No external callback runs before durable dispatch."""

from __future__ import annotations

import inspect
from collections import deque
from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any

from ..experimental import EvidenceLedger
from ..identity import FrozenMap, digest
from ..resources import Budget, BudgetExceeded, Ledger
from ._account import accounting
from .host import Batch, Config, Cost, Host, amounts, total
from .inputs import Cohort
from .metrics import Goal, assess, look_alpha, measure, progress, thresholds
from .planning import Plan
from .store import SessionStore

type Data = dict[str, Any]


class UncertainCharge(RuntimeError):
    """An external operation may have incurred cost. Reconcile before retry."""


class InadequateEvidence(RuntimeError):
    """No unused appropriate cohort remains for this comparison."""


def _budget(quote: Cost) -> Budget:
    return Budget(
        evaluations=int(quote.get("evaluations", 0)),
        model_calls=int(quote.get("model_calls", 0)),
        tokens=int(quote.get("tokens", 0)),
        max_cost_usd=quote.get("dollars", 0),
        seconds=quote.get("seconds"),
        compute_units=quote.get("compute_units", 0),
        memory_mb=quote.get("memory_mb", 0),
    )


def _invoke(
    callback: Callable[..., Any],
    *args: Any,
    ledger: Ledger,
    key: str,
    information: Config | None = None,
) -> Any:
    try:
        params = dict(inspect.signature(callback).parameters)
    except (TypeError, ValueError):
        params = {}
    keywords = {k: v for k, v in {"ledger": ledger, "operation_id": key}.items() if k in params}
    if information is not None:
        if "information" not in params:
            raise TypeError("the registered evaluator must explicitly accept information")
        keywords["information"] = information
    ledger.check()
    return callback(*args, **keywords)


def _inclusive(actual: Cost, ledger: Ledger, quote: Cost) -> dict[str, float]:
    """Keep an inclusive provider invoice at least as high as recorded work."""
    bill = dict(actual)
    for key, n in ledger.usage.items():
        name = "dollars" if key == "cost_usd" else key
        if n and (key != "seconds" or key in quote):
            bill[name] = max(n, bill.get(name, 0))
    return bill


def _observed(actual: Cost | None) -> tuple[Cost, bool]:
    """A malformed meter leaves the bill disputed without erasing valid charges."""
    if actual is None:
        return {}, True
    if not isinstance(actual, Mapping):
        return {}, False
    valid = {}
    for key, value in actual.items():
        try:
            amounts({key: value})
        except (TypeError, ValueError, OverflowError):
            continue
        valid[key] = value
    return valid, len(valid) == len(actual)


class _Invoices:
    """Capture invoices before scoring so failed observations cannot erase costs."""

    def __init__(
        self, token: Data, quote: Cost, save: Callable[[Cost], None], *, metered: bool = False
    ):
        self.quote = quote
        self.save = save
        self.constrained = {"dollars", *token["caps"], *token["period_caps"]}
        # A declined metered preparation can genuinely cost zero dollars.
        self.metered = metered
        self.known: Cost = dict.fromkeys(quote, 0) if metered else {}
        self.active: Ledger | None = None
        self.itemized = False
        self.fixed = False
        self.pending = False

    @accounting
    def begin(self, account: Ledger, key: str) -> Ledger:
        # A provider's external charges may exceed its local ledger entries.
        # Limit each subsequent arm to what remains of the shared quote.
        room = {
            k: limit
            if k == "memory_mb"
            else max(0, float(Decimal(str(limit)) - Decimal(str(self.known.get(k, 0)))))
            for k, limit in self.quote.items()
        }
        self.active = account.child(key, _budget(room))
        self.pending = self.itemized
        return self.active

    def record(self, actual: Cost | None, arm: Ledger) -> None:
        observed, complete = _observed(actual)
        try:
            bill = _inclusive(observed, arm, self.quote)
            self.known = amounts(total(self.known, bill))
        except (TypeError, ValueError, OverflowError) as exc:
            raise UncertainCharge("invalid arm invoice") from exc
        # Persist the floor before consuming observations or calling another arm.
        self.active = None
        self.pending = True
        self.save(self.known)
        self.pending = False
        if not complete:
            raise UncertainCharge("invalid arm invoice")
        if actual is None:
            if self.itemized:
                raise UncertainCharge("missing arm invoice")
            self.fixed = True
            return
        if self.fixed or (self.quote.get("dollars", 0) and "dollars" not in actual):
            raise UncertainCharge("incomplete arm invoices")
        self.itemized = True
        if any(self.known.get(k, 0) > self.quote.get(k, 0) for k in self.constrained):
            raise BudgetExceeded("provider exceeded the reserved maximum")

    def checkpoint(self, ledger: Ledger) -> None:
        """Retain observed usage in an interrupted arm in addition to prior invoices."""
        bill = self.known
        if self.active is not None:
            bill = total(bill, _inclusive({}, self.active, self.quote))
        self.save(_inclusive(bill, ledger, self.quote))

    def actual(self, ledger: Ledger) -> Cost:
        if self.metered:
            actual = _inclusive(self.known, ledger, self.quote)
            # Preserve the floor across a crash between charging a provider
            # and committing a result. This never adds a second debit.
            self.save(actual)
            return actual
        # Unitemized work, including a failed fixed-price call, costs the quote.
        bill = self.known if self.itemized else self.quote
        return _inclusive(bill, ledger, self.quote)


def _keys(target: str, group: Cohort) -> list[str]:
    return sorted(
        {
            digest([target, kind, key])
            for case in group.cases
            for kind, key in (
                ("payload", case.payload),
                ("entity", case.group),
                *(("id", item) for item in (case.case_id, *case.ancestors)),
            )
        }
    )


def evidence_keys(host: Host, group: Cohort) -> list[str]:
    keys = _keys(host.target_id, group)
    if host.discovery:
        from ..discovery.lineage import identifiers

        keys.extend(sorted(identifiers(group)))
    return keys


class Actions:
    def __init__(
        self,
        store: SessionStore,
        session_id: str,
        host: Host,
        plan: Plan,
        *,
        lease: str | None = None,
    ) -> None:
        self.store, self.session_id, self.host, self.plan = store, session_id, host, plan
        self.lease = lease
        # The host and its cohorts are immutable for this worker. Reuse the
        # fingerprints across previews and reservations, never a grant result.
        self._panels: deque[tuple[Cohort, tuple[str, ...]]] = deque(maxlen=8)
        assert plan.goal is not None
        self.goal: Goal = plan.goal

    def _evidence_keys(self, group: Cohort) -> tuple[str, ...]:
        for panel, keys in self._panels:
            if panel is group:
                return keys
        keys = tuple(evidence_keys(self.host, group))
        self._panels.append((group, keys))
        return keys

    def _dispatch(
        self,
        token: Data,
        action: str,
        stage: str,
        quote: Cost,
        request: Data,
        run: Callable[[Ledger, str, _Invoices], Data],
        *,
        protect: Cost | None = None,
        final: bool = False,
        group: Cohort | None = None,
    ) -> Data:
        receipt = self._reserve(
            token, action, stage, quote, request, protect=protect, final=final, group=group
        )
        return self._execute_reserved(token, receipt, run)

    def _reserve(
        self,
        token: Data,
        action: str,
        stage: str,
        quote: Cost,
        request: Data,
        *,
        protect: Cost | None = None,
        final: bool = False,
        group: Cohort | None = None,
    ) -> Data:
        store, sid = self.store, self.session_id
        request = {**request, "plan": self.plan.root}
        lifetime_hold = 0.0
        exploration = self.plan.policy.exploration
        if exploration is not None:
            if stage == "preparation":
                lifetime_hold = exploration.reserve
            elif stage in {"search", "confirmation", "verification"}:
                pending = token["state"]["pending"]
                lifetime_hold = pending["exploration"]["held"]
                if pending["strategy"] == "probe":
                    request["probe_round"] = pending["index"] + 1
        receipt = store.receipt(sid, action)
        if receipt is not None and digest(receipt["request"]) != digest(request):
            raise ValueError("operation changed after reservation")
        if receipt is None or receipt["status"] == "released":
            keys = self._evidence_keys(group) if group else ()
            try:
                receipt = store.reserve(
                    sid,
                    action,
                    dict(quote),
                    stage=stage,
                    request=request,
                    protect=protect,
                    lifetime_hold=lifetime_hold,
                    revision=token["revision"],
                    lease=self.lease,
                    final=final,
                    evidence=keys if stage != "search" else [],
                    development=keys if stage == "search" else [],
                )
            except ValueError as err:
                if "evidence" in str(err).lower():
                    raise InadequateEvidence("evidence already exposed") from err
                raise
        return receipt

    def _execute_reserved(
        self,
        token: Data,
        receipt: Data,
        run: Callable[[Ledger, str, _Invoices], Data],
        *,
        parent: Ledger | None = None,
    ) -> Data:
        if receipt["status"] in {"settled", "failed"}:
            return receipt
        store, sid = self.store, self.session_id
        action, request, quote = receipt["action_id"], receipt["request"], receipt["maximum"]
        if not store.dispatch(sid, action, revision=token["revision"], lease=self.lease):
            raise UncertainCharge(action)
        ledger = Ledger(_budget(quote)) if parent is None else parent.child(action, _budget(quote))
        invoices = _Invoices(
            token,
            quote,
            lambda costs: store._record_minimum(sid, action, costs),
            metered=receipt["stage"] == "preparation" and self.host.preparation_meter == "ledger",
        )
        try:
            result = FrozenMap(run(ledger, digest([sid, action, request]), invoices)).to_dict()
        except (UncertainCharge, TimeoutError, ConnectionError) as exc:
            invoices.checkpoint(ledger)
            raise UncertainCharge(action) from exc
        except Exception as exc:
            if invoices.pending:
                # A subsequent itemized arm returned no bill at all.
                invoices.checkpoint(ledger)
                raise UncertainCharge(action) from exc
            # Keep the bill even if protected observations cannot be scored.
            # Do not persist exceptions containing private data or credentials.
            return store.settle(
                sid,
                action,
                invoices.actual(ledger),
                result={"error": type(exc).__name__},
                failed=True,
            )
        except BaseException:
            invoices.checkpoint(ledger)
            raise
        return store.settle(sid, action, invoices.actual(ledger), result=result)

    def prepare(self, token: Data) -> Data:
        callback = self.host.prepare
        assert callback is not None
        quote = self.host.costs["preparation"]
        metered = self.host.preparation_meter == "ledger"

        def execute(account: Ledger, key: str, invoices: _Invoices) -> Data:
            value = _invoke(callback, ledger=account, key=key)
            if metered:
                account.check()
            self.plan.validate_proposal(value)
            points = self.host.scope.freeze(value.get("candidates", ()))
            if points and self.host.candidates:
                raise ValueError("preparation cannot replace supplied candidates")
            spec = self.host.discovery
            if points and spec and spec.actions and "search" not in spec.actions:
                raise ValueError("preparation candidates require a declared search operation")
            return {"candidates": points, "notes": value.get("notes")}

        request = {"preparation_meter": "ledger"} if metered else {}
        return self._dispatch(token, "preparation", "preparation", quote, request, execute)

    def sample(
        self,
        token: Data,
        *,
        stage: str,
        index: int,
        cohort: Cohort,
        config: Config,
        incumbent: Config,
        quote: Cost,
        protect: Cost | None = None,
    ) -> Data:
        state = token["state"]
        dev = stage == "search"
        action = f"{stage}:{index}"
        host, goal = self.host, self.goal
        baseline = state["baseline"]
        arms = {digest(point): point for point in (baseline, config, incumbent)}
        evidence = EvidenceLedger()
        evidence.reserve(cohort.name, cohort.cases, families=cohort.groups, protected=not dev)
        seal = evidence.seal(
            cohort.name, candidates=list(arms), scorer=digest([goal.root, host.root])
        )
        look = None if dev else state["looks"] + 1
        alpha = goal.alpha if look is None else look_alpha(goal.alpha, look)
        request = {
            "configuration": config,
            "baseline": baseline,
            "incumbent": incumbent,
            "cohort": cohort.root,
            "seal": seal,
            "look": look,
            "alpha": alpha,
        }
        source = host.outcome_source if stage == "audit" else None
        authenticated: dict[str, tuple[float, str]] = {}
        if source:
            request["outcome_nonce"] = state["outcome_nonce"]

        evaluator = host.development if dev and host.development else host.evaluate

        def expose() -> None:
            evidence.expose(
                cohort.name,
                "optimizer" if dev else "independent-evaluator",
                purpose="development" if dev else "audit" if stage == "audit" else "assessment",
            )

        def observe(
            ref: str, point: Config, account: Ledger, key: str, invoices: _Invoices
        ) -> tuple[list[Data], Config]:
            executed = host.scope.execute(point)
            pointer = None
            if self.host.discovery and ref == digest(config):
                trial = state.get("pending")
                if stage in {"audit", "monitoring"} and state.get("best") is not None:
                    trial = state["rounds"][state["best"]]
                if trial and "question_id" in trial:
                    from ..discovery.acquisition import reference

                    pointer = reference(self, trial, operational=not dev)
            arm = invoices.begin(account, ref)
            operation = digest([key, ref])
            data = _invoke(
                evaluator,
                executed,
                cohort,
                ledger=arm,
                key=operation,
                information=pointer,
            )
            batch = data if isinstance(data, Batch) else Batch(data)
            invoices.record(batch.actual, arm)
            # A permission can expire during a paid observation. Retain
            # the invoice but do not admit the result after revocation.
            if pointer is not None and reference(self, trial, operational=not dev) != pointer:
                raise PermissionError("the measured source changed")
            metadata = FrozenMap(batch.evidence)
            if metadata.get("live_claim", False) is not False:
                raise ValueError("evaluator metadata cannot certify a live outcome")
            measurements = batch.rows
            if source:
                # Freeze once so scoring consumes exactly what was signed.
                measurements = tuple(FrozenMap(row) for row in measurements)
                receipt = self.store.receipt(self.session_id, action)
                if not receipt or receipt["status"] != "dispatched":
                    raise ValueError("live audit requires an outstanding dispatch")
                authenticated[ref] = source.authenticate(
                    batch.outcome,
                    operation_id=operation,
                    configuration=executed,
                    cohort=cohort,
                    rows=measurements,
                    dispatched_at=receipt["dispatched_at"],
                    now=self.store.clock(),
                )
            rows = (
                host.study.validate(executed, cohort, measurements)
                if host.study and not dev
                else cohort.rows(measurements)
            )
            return rows, metadata

        def baseline_error(rows: list[Data]) -> Data | None:
            try:
                thresholds(goal, measure(goal, rows))
            except ValueError as exc:
                if "impossible" in str(exc) or "unstable" in str(exc):
                    return {
                        "error": "infeasible" if "impossible" in str(exc) else "unstable_baseline"
                    }
                raise
            return None

        def summarize(observations: Data, metadata: Data) -> Data:
            control = observations[digest(baseline)]
            challenge = observations[digest(config)]
            previous = observations[digest(incumbent)]
            report = assess(
                goal, control, challenge, incumbent=previous, alpha=alpha, census=dev or host.census
            )
            if dev:
                width = None
                if host.census and cohort.root == host.cohorts.development.root:
                    width = 0.0
                else:
                    sample = assess(
                        goal, control, challenge, incumbent=previous, alpha=alpha, census=False
                    )
                    if state.get("weighted_progress", False):
                        lower = progress(goal, sample, "lower")
                        upper = progress(goal, sample, "upper")
                        gain = progress(goal, sample)
                    else:
                        primary = sample["metrics"][goal.primary.key]
                        lower, upper, gain = primary["lower"], primary["upper"], primary["gain"]
                    if lower is not None and upper is not None and gain is not None:
                        width = max(upper - gain, gain - lower)
                report["uncertainty"] = width
            report.update(
                evidence=metadata[digest(config)],
                seal=seal,
                cohort=cohort.root,
                exposure=evidence.to_dict()["root"],
                look=look,
                alpha=alpha,
                source="development" if dev else "direct",
            )
            if source:
                if authenticated.keys() != arms.keys():
                    raise ValueError("each audit arm needs independent outcomes")
                report["service_outcome"] = {
                    "reference": source.reference,
                    "observed_at": min(time for time, _ in authenticated.values()),
                    "receipt_root": digest(authenticated),
                }
            # Only retain private case observations for native governance if
            # application was authorized. Reports always expose aggregates only.
            private = (
                observations
                if (
                    self.plan.mode == "automatic_if_qualified"
                    or (host.discovery is not None and host.allow_adoption)
                )
                and stage in ("search", "confirmation", "verification")
                else {}
            )
            result = {"report": report, "observations": private}
            if dev and host.discovery and state["pending"]["method"] in host.discovery.probes:
                from ..discovery.insights import panel

                result["panel"] = {
                    "reference": panel(goal, control),
                    "trial": panel(goal, challenge, failed=not report["feasible"]),
                }
            return result

        if dev and host.discovery and host.discovery.parallelism == 2 and len(arms) == 2:
            from ..discovery.parallel import trial

            expose()
            return trial(
                self,
                token,
                action=action,
                request=request,
                quote=quote,
                cohort=cohort,
                protect=protect,
                observe=observe,
                baseline_error=baseline_error,
                summarize=summarize,
            )

        def execute(account: Ledger, key: str, invoices: _Invoices) -> Data:
            expose()
            observations: Data = {}
            metadata: Data = {}
            for ref, point in arms.items():
                if observations:
                    # A prior external call could outlive a grant or lease.
                    # Release the short transaction before any provider code.
                    with self.store.authorize(
                        self.session_id, revision=token["revision"], stage=stage, lease=self.lease
                    ):
                        pass
                observations[ref], metadata[ref] = observe(ref, point, account, key, invoices)
                if dev and ref == digest(baseline):
                    error = baseline_error(observations[ref])
                    if error:
                        return error
            return summarize(observations, metadata)

        return self._dispatch(
            token,
            action,
            stage,
            quote,
            request,
            execute,
            protect=protect,
            final=stage == "audit",
            group=cohort,
        )
