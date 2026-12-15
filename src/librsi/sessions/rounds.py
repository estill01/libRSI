"""Durable decision boundaries for a bounded investigation."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from decimal import Decimal, localcontext
from fractions import Fraction

from ..identity import digest
from ..resources import Budget, BudgetExceeded, Ledger
from ..resources.allocation import _price
from ..resources.ledger import _ACCOUNTING
from ..search import SearchSession
from .execution import Actions, Data, InadequateEvidence, UncertainCharge
from .host import Config, Cost, Host, Route, _closing_prices, final_reserve, period_need, total
from .metrics import progress, select
from .opportunities import alternatives, approved_room, review_room, space_size
from .planning import Plan
from .policies import _Offer
from .store import SessionStore

type _Claims = dict[tuple[str, int, int | None], bool]


def _amount_due(*stages: Cost) -> Fraction:
    return sum((_price(row.get("dollars", 0)) for row in stages), Fraction())


def _funded(quote: Cost, available: Cost, dollars: Fraction | None = None) -> bool:
    return all(
        dollars <= _price(limit)
        if k == "dollars" and dollars is not None
        else quote.get(k, 0) <= limit
        for k, limit in available.items()
    )


def _dollars(data: Data) -> float:
    return data["spent"].get("dollars", 0)


def _outcome(receipt: Data) -> Data:
    if receipt["status"] == "failed":
        return {"error": (receipt.get("result") or {}).get("error", "failed"), "qualified": False}
    return receipt["result"].get("report", receipt["result"])


def _best(state: Data) -> Data | None:
    index = state.get("best")
    return state["rounds"][index] if index is not None else None


def _select(actions: Actions, state: Data) -> None:
    # Once a goal is reached only eligible replacements may supersede it.
    pool = {
        str(i): r["verification"]
        for i, r in enumerate(state["rounds"])
        if r["qualified"] and (r["target_met"] or state["first_hit_cost"] is None)
    }
    frontier = select(actions.goal, pool)
    state["frontier"] = [int(k) for k in frontier["frontier"]]
    state["review"] = frontier["status"] == "review"
    if frontier["winner"] is not None:
        winner = int(frontier["winner"])
        prior = _best(state)
        if (
            prior is None
            or prior["verification"]["scores"] != pool[str(winner)]["scores"]
            or str(state["best"]) not in pool
        ):
            state["best"] = winner


class Investigation(Actions):
    """A restart resumes a frozen round or makes a new development-only choice."""

    def __init__(
        self,
        store: SessionStore,
        session_id: str,
        host: Host,
        plan: Plan,
        *,
        clock: Callable[[], float],
        lease: str | None = None,
    ) -> None:
        super().__init__(store, session_id, host, plan, lease=lease)
        self.clock = clock
        self.automatic = plan.mode == "automatic_if_qualified"

    def _price(self, row: Data, stage: str) -> Cost:
        if stage == "search":
            return row["quote"]
        if stage == "confirmation" and "confirmation_cost" in row:
            return row["confirmation_cost"]
        return self.host.costs[stage]

    def _check_prices(self, row: Data) -> tuple[Cost, ...]:
        if self.host.exploratory or row.get("diagnostic"):
            return ()
        return self._price(row, "confirmation"), self._price(row, "verification")

    def _checks(self, row: Data) -> Cost:
        return total(*self._check_prices(row))

    def _attempt(self, option: Data) -> Cost:
        return total(option["search_cost"], option.get("acquisition", {}), self._checks(option))

    def save(
        self, token: Data, *, status: str | None = None, mandatory: Cost | None = None
    ) -> Data:
        return self.store.cas(
            self.session_id,
            token["revision"],
            token["state"],
            status=status,
            mandatory=mandatory,
            lease=self.lease,
        )

    def load(self) -> Data:
        return self.store.load(self.session_id, binding=self.plan.root)

    def _options(
        self, token: Data, *, preview: bool = False, include_paths: bool = False
    ) -> tuple[Sequence[Config], list[Data]]:
        state = token["state"]
        history = state["rounds"]
        excluded = [state["baseline"], *(row["config"] for row in history)]
        seen = {digest(c) for c in excluded}
        points: Sequence[Config] = state["proposals"]
        exploration = self.plan.policy.exploration
        generated = not points
        methods: list[str] = []
        if generated and not (self.host.discovery and self.host.discovery.propose):
            # Search never receives a shadow, verification, or final audit row.
            observations = [
                (r["config"], r["search"]["scores"]) for r in history if "scores" in r["search"]
            ]
            if self.host.search == "adaptive" and len(observations) == len(history):
                # A diversity probe is not an observation of a native search
                # ticket. Start a fresh, deterministic search segment after it.
                offset = 0
                if exploration is not None:
                    offset = max(
                        (i + 1 for i, trial in enumerate(history) if trial["method"] != "adaptive"),
                        default=0,
                    )
                chooser = SearchSession(
                    self.host.scope.domain,
                    ledger=Ledger(Budget(evaluations=self.host.max_rounds)),
                    max_trials=self.host.max_rounds,
                    seed=self.host.cohorts.seed + offset,
                    exclude=excluded[: offset + 1],
                )
                for trial in history[offset:]:
                    ticket = chooser.ask()
                    if ticket is None or digest(ticket.config) != digest(trial["config"]):
                        raise ValueError("development search trajectory changed")
                    development = trial["search"]
                    chooser.tell(ticket, (int(development["feasible"]), *development["scores"]))
                next_ticket = chooser.ask()
                points = (next_ticket.config,) if next_ticket else ()
                if points:
                    methods.append("adaptive")
            if not points and (
                exploration is not None
                or self.host.search != "adaptive"
                or len(observations) != len(history)
            ):
                points = self.host.scope.proposals(1, exclude=excluded, development=observations)
                if points:
                    methods.append("grid")
            if exploration is not None:
                extra = alternatives(
                    self.host.scope.domain,
                    seen | {digest(p) for p in points},
                    seed=self.host.cohorts.seed + len(history),
                    grid=self.host.search == "grid",
                )
                points = (*points, *(p for p, _ in extra))
                methods.extend(method for _, method in extra)
        routes = self.host.routes
        if self.host.discovery:
            from ..discovery.decisions import allowed, extend

            if not preview:
                points, routes = extend(self.host, state, points)
        options = []
        available = []
        setup = self.host.costs["preparation"] if state["phase"] == "prepare" else {}
        priced = self.plan.policy.economic or self.plan.policy.least_cost
        overhead = token["mandatory"].get("dollars", 0) if priced and not _best(state) else 0
        exact = priced and not self.host.discovery
        closing_cost = _price(overhead)
        if exact and overhead:
            closing = _closing_prices(self.host, self.plan.mode)
            if total(*closing) == token["mandatory"]:
                closing_cost = _amount_due(*closing)
        completed: set[str] = set()
        pending: dict[int, Data] = {}
        linked = bool(
            include_paths
            and self.host.discovery
            and self.host.discovery.propose is None
            and self.host.routes
            and any(a.requires for a in self.host.discovery.actions.values())
        )
        if linked:
            completed = {r["method"] for r in history if "scores" in r["search"]}
        if len(history) < self.host.max_rounds:
            for i, config in enumerate(points):
                if digest(config) in seen:
                    continue
                route = (
                    routes[i]
                    if routes
                    else Route(
                        methods[i]
                        if generated
                        and exploration is not None
                        and not (self.host.discovery and self.host.discovery.actions)
                        else "search"
                    )
                )
                search = (
                    self.host.costs["search"] if route.search_cost is None else route.search_cost
                )
                features = route.to_dict()
                if self.host.discovery:
                    spec = self.host.discovery
                    if not allowed(spec, route.method, history):
                        if not linked:
                            continue
                        features["requires"] = tuple(
                            k for k in spec.actions[route.method].requires if k not in completed
                        )
                    inquiry = spec.inquiries.get(route.method)
                    if inquiry:
                        if not inquiry.available(token["now"]):
                            continue
                        features["acquisition"] = dict(inquiry.maximum)
                    operation = spec.actions.get(route.method)
                    # extend() only appends. A duplicate proposed by the hook
                    # retains the original slot, origin and route permissions.
                    if spec.propose and i >= len(state["proposals"]):
                        origin = "proposal"
                    elif generated:
                        origin = "search"
                    else:
                        # Preparation cannot replace a host-supplied menu.
                        origin = "supplied" if self.host.candidates else "preparation"
                    features["origin"] = origin
                    features["level"] = operation.level if operation else "parameter"
                    if operation and operation.diagnostic:
                        features["diagnostic"] = True
                if route.development_groups is not None or route.confirmation_groups is not None:
                    features["route_index"] = i
                checks = self._check_prices(features)
                attempt = total(search, features.get("acquisition", {}), total(*checks))
                quote = total(attempt, setup)
                # Preserve stage prices through both funding and ranking. A
                # displayed sum can lose a small charge beside a large one.
                trial_cost = _amount_due(search, *checks) if exact else None
                due = trial_cost + _amount_due(setup) if trial_cost is not None else None
                funded = _funded(quote, token["available"], due)
                if not funded and setup and token["renews_at"]:
                    funded = (
                        _funded(setup, token["available"])
                        and _funded(attempt, token["renewed_available"], trial_cost)
                        and (due if due is not None else _price(quote.get("dollars", 0)))
                        <= _price(approved_room(token))
                        and _funded(
                            total(quote, token["mandatory"]),
                            review_room(token, dollars_only=True, include_period=False),
                            due + _amount_due(token["mandatory"]) if due is not None else None,
                        )
                    )
                option = {**features, "search_cost": dict(search), "funded": funded}
                if exploration is not None or self.host.discovery:
                    option.update(config=config, quote=quote)
                if due is not None:
                    option = _Offer(option, due, closing_cost)
                else:
                    option["cost"] = total(quote, {"dollars": overhead})["dollars"]
                options.append(option)
                available.append(config)
                if linked:
                    pending[i] = options[-1]
        if any("requires" in item for item in pending.values()):
            from ..discovery.economics import static_paths

            paths = static_paths(
                self.host, set(pending), completed, self.host.max_rounds - len(history)
            )
            # Remove speculative chains before ranking. The executable menu
            # still contains the independent alternatives and prerequisites.
            options = [item for i, item in pending.items() if "requires" not in item or i in paths]
            available = [item["config"] for item in options]
            claims: _Claims = {}
            for i, indices in paths.items():
                steps = [pending[k] for k in indices]
                item = pending[i]
                # Price all checks conservatively even though a failed
                # experiment could stop before spending the full amount.
                item["path_quote"] = total(setup, *(self._attempt(step) for step in steps))
                item["funded"] = (
                    item["funded"]
                    and _funded(item["path_quote"], token["available"])
                    and self._fresh_path(token, steps, claims)
                )
            if paths and setup:
                for item in options:
                    item["leg_quote"] = self._attempt(item)
        return available, options

    def _decide(self, token: Data, options: list[Data]) -> Data:
        state = token["state"]
        plan = self.plan
        if state["phase"] == "prepare" and plan.policy.exploration is not None:
            # The opening quotes include setup. Check their full economic and
            # resource costs here, but choose probes only after the setup bill
            # is paid. Actions._reserve protects the entire earmark at setup.
            plan = replace(plan, policy=replace(plan.policy, exploration=None))
        policy = plan.policy
        context: Data = {}
        if policy.exploration is not None:
            context = dict(
                remaining=approved_room(token),
                space_size=space_size(
                    self.host.scope.domain,
                    state["baseline"],
                    ()
                    if self.host.discovery and self.host.discovery.propose
                    else state["proposals"],
                ),
            )
        if self.host.discovery:
            from ..discovery.decisions import decide

            return decide(self.host, plan, token, options, **context)
        return policy.decide(
            state["rounds"], options, after_review=state["after_review"], **context
        )

    def _choose(self, token: Data, *, check_only: bool = False) -> None:
        state = token["state"]
        # A slot may use its final dollar on a probe. Check whether another
        # slot could be funded after renewal, but never dispatch a second
        # round or postpone an already-required review until that renewal.
        view = {**token, "available": token["renewed_available"]} if check_only else token
        points, options = self._options(view, include_paths=True)
        fresh = self._fresh_options(state, options)
        if fresh and len(fresh) != len(options):
            kept = {id(o) for o in fresh}
            for option in options:
                if id(option) not in kept:
                    option["funded"] = False
        decision = self._decide(view, options)
        index = decision["choice"]
        if check_only and index is not None:
            return
        state["decision"] = decision
        if index is None:
            state["next_costs"] = [self._attempt(option) for option in options]
            reason = decision["reason"]
            if (
                reason == "budget_exhausted"
                and token.get("renews_at") is not None
                and any(_funded(self._attempt(opt), token["renewed_available"]) for opt in options)
            ):
                state.update(cycle_complete=True, reason="awaiting_renewal")
                self.save(token)
                return
            if state["review"] and reason != "budget_exhausted":
                reason = "tradeoff_review"
            elif self.host.exploratory and (
                self.plan.policy.exploration is None
                or reason
                not in ("exploration_exhausted", "budget_exhausted", "diminishing_returns")
            ):
                reason = "exploratory"
            elif (
                not _best(state)
                and reason == "search_exhausted"
                and any(
                    row.get(gate, {}).get("inconclusive") or row.get(gate, {}).get("error")
                    for row in state["rounds"]
                    for gate in ("confirmation", "verification")
                )
            ):
                reason = "inadequate_evidence"
            self.stop(token, reason)
            return
        opts = options[index]
        if self.host.discovery:
            from ..discovery.decisions import allowed

            if not allowed(self.host.discovery, opts["method"], state["rounds"]):
                raise PermissionError("unmet discovery prerequisite")
        if (
            not opts.get("diagnostic")
            and not self.host.exploratory
            and not self._has_evidence(state)
        ):
            self.stop(token, "inadequate_evidence")
            return
        if not fresh:
            if state["rounds"] or "acquisition" in opts or self.host.prepare:
                self.stop(token, "inadequate_evidence")
                return
            # A new investigation can repeat a development measurement. A
            # previously exposed panel can never support a new conclusion.
            state["evidence_warning"] = (
                "Only a development measurement can repeat. Independent evidence "
                "has already been used. Supply fresh cohorts for qualification."
            )
        state["reason"] = None
        state.pop("next_costs", None)
        row: Data = {
            "config": points[index],
            "method": opts["method"],
            "quote": opts["search_cost"],
            "started": self.clock(),
            "attempts": 1,
            "index": len(state["rounds"]),
            "strategy": decision["reason"],
            **{
                key: opts[key]
                for key in (
                    "route_index",
                    "development_groups",
                    "confirmation_groups",
                    "confirmation_cost",
                )
                if key in opts
            },
        }
        if self.host.discovery:
            from ..discovery.journal import intent

            row["intent"] = intent(token, options, index, points[index], decision)
            row["diagnostic"] = opts.get("diagnostic", False)
            if "acquisition" in opts:
                row["question_id"] = "question:" + digest([self.session_id, row["intent"]["id"]])
                row["acquisition"] = opts["acquisition"]
        if not fresh:
            row["development_only"] = True
        state["pending"] = row
        exploration = self.plan.policy.exploration
        if exploration is not None:
            row["exploration"] = {
                **decision["exploration"],
                "reasons": decision["exploration"]["evidence"],
                "rationale": decision["rationale"],
                "delayed": decision["forecast"].get("delayed"),
                "quote": opts["quote"],
            }
            if row["strategy"] == "probe":
                usage = exploration.usage(state["rounds"])
                if (
                    not usage["remaining_probes"]
                    or opts["quote"].get("dollars", 0) > usage["remaining"]
                ):
                    raise BudgetExceeded("probe exceeds the authorized reserve")
                row["probe_cost"] = 0
        if self.host.discovery:
            from ..discovery.consent import request_review

            if request_review(self, token, opts):
                return
        self.save(token)

    def _has_evidence(self, state: Data) -> bool:
        cohorts = self.host.cohorts
        return (
            state["confirmation"] < len(cohorts.confirmations)
            and state["verification"] < len(cohorts.verifications)
            and state["audit_index"] < len(cohorts.audits)
        )

    def _fresh_path(self, token: Data, steps: list[Data], claims: _Claims) -> bool:
        """Check the scheduled windows, direct tests and single closing audit."""
        if self.host.schedule:
            # Only one action can run per slot. Never assume the user will
            # add unscheduled triggers to beat a known expiry.
            from ._account import future_tick

            spec = self.host.discovery
            assert spec is not None
            tick = token["next_at"]
            if tick is None:
                return False
            now = token["now"]
            cadence = Decimal(str(token["cadence"]))
            for step in steps[1:]:
                if tick <= now:
                    start = Decimal(str(tick))
                    with localcontext(_ACCOUNTING):
                        periods = 1 + (Decimal(str(now)) - start) // cadence
                        tick = future_tick(now, start + periods * cadence)
                grant = spec.inquiries.get(step["method"])
                if (
                    tick is None
                    or tick >= token["expires_at"]
                    or (grant and tick >= grant.expires_at)
                ):
                    return False
                now = tick
        if self.host.exploratory:
            return True
        view = token["state"].copy()
        for item in steps:
            if not item.get("diagnostic"):
                if not self._fresh_options(view, [item], claims=claims):
                    return False
                for stage in ("confirmation", "verification"):
                    if stage not in item:
                        view[stage] += 1
        return True

    def _fresh_options(
        self, state: Data, options: list[Data], *, claims: _Claims | None = None
    ) -> list[Data]:
        """Check exact protected panels without consuming them or seeing outcomes."""
        if self.host.exploratory or not options:
            return options
        cache: _Claims = {} if claims is None else claims

        def fresh(option: Data) -> bool:
            if claims is None and "path_quote" in option:
                return bool(option["funded"])  # Verified at each prospective offset.
            if option.get("diagnostic"):
                return True
            for stage in ("confirmation", "verification", "audit"):
                if stage in option:
                    continue  # Already committed inside a paused round.
                index = state["audit_index" if stage == "audit" else stage]
                panels = getattr(self.host.cohorts, stage + "s")
                if index >= len(panels):
                    return False
                size = option.get("confirmation_groups") if stage == "confirmation" else None
                key = (stage, index, size)
                if key not in cache:
                    panel = panels[index]
                    if size is not None:
                        route = self.host.routes[option["route_index"]]
                        panel = self.host.route_cohort(route, panel, stage)
                    cache[key] = self.store.can_claim(
                        self.session_id, f"{stage}:{index}", self._evidence_keys(panel)
                    )
                if not cache[key]:
                    return False
            return True

        return [option for option in options if fresh(option)]

    def _pending_cost(self, state: Data) -> Cost:
        """Unbilled work still needed after a pause inside a frozen round."""
        row = state["pending"]
        due = []
        if "question_id" in row:
            claim = self.store.receipt(self.session_id, row["question_id"])
            if claim is None or claim["status"] == "released":
                due.append(row["acquisition"])
        for stage in ("search", "confirmation", "verification"):
            if stage != "search" and (self.host.exploratory or row.get("diagnostic")):
                break
            result = row.get(stage)
            if result is None:
                index = row["index"] if stage == "search" else state[stage]
                receipt = self.store.receipt(self.session_id, f"{stage}:{index}")
                if receipt is None or receipt["status"] == "released":
                    if (
                        stage == "search"
                        and self.host.discovery
                        and self.host.discovery.parallelism == 2
                    ):
                        from ..discovery.parallel import pending_cost

                        price, failed = pending_cost(self, row)
                        due.append(price)
                        if failed:
                            return total(*due)
                    else:
                        due.append(self._price(row, stage))
                elif receipt["status"] in ("settled", "failed"):
                    # Dispatch can have committed just before the pause. Open
                    # reservations already reduce remaining account capacity.
                    result = _outcome(receipt)
            if (
                result
                and not result.get("qualified")
                and not (stage == "search" and self.host.development and not result.get("error"))
            ):
                if stage == "search" and "scores" not in result:
                    return total(*due)
                break
        # Scope consent can be followed by a manual pause before dispatch.
        # Retain the terminal legs that justified this frozen prerequisite.
        # Only the current leg can already have receipts or outstanding holds.
        path = row.get("intent", {}).get("path")
        if path:
            spec = self.host.discovery
            assert spec is not None
            routes = {route.method: route for route in self.host.routes}
            for method in path["steps"][1:]:
                route = routes[method]
                grant = spec.inquiries.get(method)
                option = route.to_dict()
                if "search_cost" not in option:
                    option["search_cost"] = self.host.costs["search"]
                option["diagnostic"] = spec.actions[method].diagnostic
                option["acquisition"] = grant.maximum if grant else {}
                due.append(self._attempt(option))
        return total(*due)

    def _review_attempts(self, token: Data, *, preview: bool) -> list[Cost]:
        """Price possible continuations, excluding setup and the single final reserve."""
        state = token["state"]
        spec = self.host.discovery
        policy = self.plan.policy
        priced = bool(
            spec
            and spec.propose is None
            and self.host.routes
            and (policy.economic or policy.least_cost)
        )
        view = token
        if priced:
            # Consider the largest possible new approval. The old allowance
            # may be exhausted. Each offered increment is checked separately.
            closing = final_reserve(self.host, self.plan.mode)
            room = review_room(token)
            for key, value in closing.items():
                if key in room and key != "memory_mb":
                    with localcontext(_ACCOUNTING):
                        less = Decimal(str(room[key])) - Decimal(str(value))
                    room[key] = max(0.0, float(less))
            view = dict(
                token,
                available=room,
                renewed_available=room,
                mandatory=closing,
                allowance=token["caps"],
            )
            if state["phase"] == "prepare":
                receipt = self.store.receipt(self.session_id, "preparation")
                if receipt and receipt["status"] != "released":
                    view["state"] = dict(state, phase="rounds")
        _, options = self._options(view, preview=preview, include_paths=priced)
        fresh = self._fresh_options(state, options)
        if not preview and options and not fresh:
            raise ValueError("need fresh confirmation, verification and audit cohorts")
        if not priced or not fresh:
            return [self._attempt(option) for option in fresh]

        # A diagnostic can be justified only by a priced terminal outcome.
        # Static economic decisions use the registered quotes and recorded
        # development observations without invoking proposal or advice hooks.
        estimates = self._decide(view, fresh)["discovery"]["estimates"]
        legs = {item["name"]: self._attempt(item) for item in fresh}
        return [
            total(*(legs[key] for key in row["steps"]))
            for row in estimates.values()
            if row["eligible"]
        ]

    def preview_attempts(self, token: Data) -> Sequence[Cost]:
        """Price all options at one report snapshot without running any host callbacks."""
        state = token["state"]
        if (
            token["resume_status"] == "completed"
            or state["phase"] in ("audit", "finish")
            or "pending" in state
        ):
            return ()
        attempts = self._review_attempts(token, preview=True)
        # A generated route has the default panel sizes. Previously quoted
        # attempts can supplement the fixed menu without invoking its author.
        if (
            self.host.discovery
            and self.host.discovery.propose
            and state.get("next_costs")
            and self._fresh_options(state, [{}])
        ):
            attempts.extend(state["next_costs"])
        return attempts

    def continuation(
        self, token: Data, increment: Cost, *, preview: Sequence[Cost] | None = None
    ) -> Cost:
        """Preflight one complete path before restoring a paused account."""
        state = token["state"]
        room = review_room(token, dollars_only=set(increment) == {"dollars"})
        limits = {k: min(v, increment.get(k, v)) for k, v in room.items()}
        if token["resume_status"] == "completed":
            if (
                not _best(state)
                or len(state["monitoring"]) >= len(self.host.cohorts.monitoring)
                or "monitoring" not in self.host.costs
            ):
                raise ValueError("no authorized monitoring remains")
            if not _funded(self.host.costs["monitoring"], limits):
                raise BudgetExceeded("continuation must include monitoring")
            index = len(state["monitoring"])
            cohort = self.host.cohorts.monitoring[index]
            if not self.store.can_claim(
                self.session_id, f"monitoring:{index}", self._evidence_keys(cohort)
            ):
                raise ValueError("need a fresh monitoring cohort")
            return {}
        phase = state["phase"]
        mandatory = (
            token["mandatory"]
            if phase in ("audit", "finish")
            else final_reserve(self.host, self.plan.mode)
        )
        if not _funded(mandatory, limits):
            raise BudgetExceeded("continuation must include the reserved checks")
        if phase in ("audit", "finish"):
            return mandatory
        held = 0.0
        if "pending" in state:
            if state["pending"].get("intent", {}).get("path"):
                from ..discovery.consent import fresh_scope

                fresh = fresh_scope(self, token)
            else:
                fresh = bool(self._fresh_options(state, [state["pending"]]))
            if not fresh:
                raise ValueError("need fresh confirmation, verification and audit cohorts")
            pending = total(mandatory, self._pending_cost(state))
            quotes = [(pending, pending)]
            held = state["pending"].get("exploration", {}).get("held", 0)
        else:
            preparation: Cost = {}
            if phase == "prepare":
                receipt = self.store.receipt(self.session_id, "preparation")
                if receipt is None or receipt["status"] == "released":
                    preparation = self.host.costs["preparation"]
            if preview is not None:
                attempts = preview
            else:
                attempts = self._review_attempts(token, preview=False)
            exploration = self.plan.policy.exploration
            quotes = []
            for attempt in attempts:
                quote = total(mandatory, preparation, attempt)
                peak = (
                    period_need(preparation, attempt, mandatory)
                    if preparation and token["renews_at"]
                    else quote
                )
                quotes.append((quote, peak))
            if phase == "prepare" and exploration is not None:
                required = total(mandatory, preparation, {"dollars": exploration.reserve})
                if not _funded(required, increment):
                    raise BudgetExceeded("approval must preserve the exploration reserve")
        lifetime = review_room(
            token, dollars_only=set(increment) == {"dollars"}, include_period=False
        )
        if not any(
            _funded(peak, limits)
            and _funded(quote, lifetime)
            and _funded(total(quote, {"dollars": held}), increment)
            for quote, peak in quotes
        ):
            raise BudgetExceeded("no next round including mandatory checks fits that approval")
        return mandatory

    def _advance(self, token: Data) -> None:
        state = token["state"]
        row = state["pending"]
        if "scope_plan" in row and "search" not in row:
            # A scheduled run can wait between authorization and dispatch.
            # Never discard a charge or an in-flight acquisition on recovery.
            from ..discovery.consent import fresh_scope

            first = row.get("question_id") if "acquisition_cost" not in row else None
            prior = self.store.receipt(self.session_id, first or f"search:{row['index']}")
            if (not prior or prior["status"] == "released") and not fresh_scope(self, token):
                self.stop(token, "inadequate_evidence")
                return
        if row.get("development_only") and "search" in row:
            self.stop(token, "inadequate_evidence")
            return
        if "question_id" in row and "acquisition_cost" not in row:
            from ..discovery.acquisition import acquire

            acquire(self, token, row)
            return
        stages = (
            ["search"]
            if self.host.exploratory or row.get("diagnostic")
            else ["search", "confirmation", "verification"]
        )
        for stage in stages:
            if stage in row:
                if not row[stage].get("qualified") and not (
                    stage == "search" and self.host.development and not row[stage].get("error")
                ):
                    break
                continue
            dev = stage == "search"
            cohort = (
                self.host.cohorts.development
                if dev
                else getattr(self.host.cohorts, stage + "s")[state[stage]]
            )
            if "route_index" in row and stage in ("search", "confirmation"):
                route = self.host.routes[row["route_index"]]
                cohort = self.host.route_cohort(route, cohort, stage)
                if dev:
                    row["distribution"] = cohort.root
            quote = self._price(row, stage)
            protect = (
                self._checks(row)
                if dev
                else self.host.costs["verification"]
                if stage == "confirmation"
                else {}
            )
            index = row["index"] if dev else state[stage]
            receipt = self.sample(
                token,
                stage=stage,
                index=index,
                cohort=cohort,
                config=row["config"],
                incumbent=state["active"],
                quote=quote,
                protect=protect,
            )
            result = _outcome(receipt)
            details = receipt["result"] or {}
            cost: Cost = details["child_cost"] if "child_cost" in details else receipt["actual"]
            if dev and self.host.discovery:
                row["development_cost"] = total(cost, {"dollars": row.get("acquisition_cost", 0)})[
                    "dollars"
                ]
            row[stage] = result
            row[stage + "_action"] = receipt["action_id"]
            if row["strategy"] == "probe":
                row["probe_cost"] = total({"dollars": row["probe_cost"]}, cost)["dollars"]
            if not dev:
                state["looks"] += 1
                state[stage] += 1
            self.save(token)
            return
        self._record(token)

    def _development_usage(self, row: Data) -> Cost:
        """Only the acquisition and measured search inform a learning episode."""
        charges: list[Cost] = []
        question = row.get("question_id")
        # A refused question is itself the failed development attempt. Its
        # single receipt must not be charged a second time as a search.
        for key in dict.fromkeys((row["search_action"], question)):
            if key is None:
                continue
            receipt = self.store.receipt(self.session_id, key)
            stage = "acquisition" if key == question else "search"
            if (
                not receipt
                or receipt["stage"] != stage
                or receipt["status"] not in ("settled", "failed")
            ):
                raise ValueError("missing development invoice")
            # A parallel trial settles the two arms independently. The
            # joined receipt records their bill including concurrent peak.
            result = (receipt["result"] or {}) if stage == "search" else {}
            charges.append(result["child_cost"] if "child_cost" in result else receipt["actual"])
        return total(*charges)

    def _record(self, token: Data) -> None:
        state = token["state"]
        history = state["rounds"]
        row = state.pop("pending")
        search = row["search"]
        valid = row.get("verification", {})
        confirmed = row.get("confirmation", {})
        qualified = bool(confirmed.get("qualified") and valid.get("qualified"))
        hit = bool(qualified and confirmed["target_met"] and valid["target_met"])
        if hit and state["first_hit_cost"] is None:
            state["first_hit_cost"] = _dollars(token)
            state["first_hit_round"] = row["index"] + 1
            state["first_hit_usage"] = token["spent"]
        distribution = row.get("distribution") or self.host.cohorts.development.root
        # Fidelity changes define a new development curve. Keep direct,
        # independently qualified milestones on the original goal.
        same_panel = bool(history and history[-1]["distribution"] == distribution)
        prior = history[-1]["gain"] if same_panel else 0.0
        # Compare trajectories on the authorized decision axis. A weighted
        # optimum may improve even as one raw objective moves backwards.
        # Earlier journals keep their original primary-metric trajectories.
        weighted = state.get("weighted_progress", False)
        gain = prior
        if search.get("feasible") and not row.get("diagnostic"):
            measured = progress(self.goal, search) if weighted else search["gain"]
            if measured is not None:
                gain = max(prior, measured)
        with localcontext(_ACCOUNTING):
            cost = float(Decimal(str(_dollars(token))) - Decimal(str(state["accounted"])))
        state["accounted"] = _dollars(token)
        # Only demand a short-term forecast when there is a calibrated
        # uncertainty estimate, or a deterministic complete population.
        width = search.get("uncertainty")
        if same_panel and gain == prior:
            # The curve still represents the earlier winner. A precise losing
            # challenger must not erase uncertainty about that retained gain.
            retained = history[-1]["uncertainty"]
            width = None if width is None or retained is None else max(width, retained)
        if self.host.exploratory or self.host.development is not None:
            row["proxy"] = True
        if self.host.operating_cost_metric is not None:
            # A measured price per use is independent of any route forecast
            # and of the provider's invoice for collecting the measurements.
            price = search.get("metrics", {}).get(self.host.operating_cost_metric)
            row["operating_cost"] = price["candidate"] if price else None
        row.update(
            cost=cost,
            elapsed=max(0, self.clock() - row.pop("started")),
            gain=gain,
            uncertainty=width,
            successful=qualified,
            qualified=qualified,
            target_met=hit,
            confirmed_gain=(progress(self.goal, valid) if weighted else valid["gain"])
            if qualified
            else None,
            objective=self.goal.root,
            environment=self.host.target_root,
            distribution=distribution,
        )
        if self.host.discovery:
            from ..discovery.decisions import learn
            from ..discovery.insights import compare
            from ..discovery.lineage import development_root

            row["development_root"] = development_root(row)
            compare(self, state, row)
            development_cohort = self.host.cohorts.development
            if self.host.discovery.memory is not None and "route_index" in row:
                development_cohort = self.host.route_cohort(
                    self.host.routes[row["route_index"]], development_cohort, "search"
                )
            learn(
                self.host.discovery,
                token,
                row,
                cohort=development_cohort,
                weighted_goal=self.goal if weighted else None,
                usage=self._development_usage(row) if self.host.discovery.memory else None,
            )
        history.append(row)
        if self.host.discovery:
            from ..discovery.lineage import projection_root

            state["projection_root"] = projection_root(state)
        _select(self, state)
        if distribution == self.host.cohorts.development.root and search.get("error") in (
            "infeasible",
            "unstable_baseline",
        ):
            self.stop(token, search["error"] if self.host.census else "inadequate_evidence")
            return
        if self.host.schedule:
            state["cycle_complete"] = True
        self.save(token)

    def stop(self, token: Data, reason: str) -> None:
        state = token["state"]
        state["reason"] = reason
        best = _best(state)
        if best and not state["review"] and state["audit_index"] < len(self.host.cohorts.audits):
            state["phase"] = "audit"
        else:
            state["phase"] = "finish"
        self.save(token)

    def _audit(self, token: Data) -> None:
        state = token["state"]
        best = _best(state)
        assert best is not None
        index = state["audit_index"]
        receipt = self.sample(
            token,
            stage="audit",
            index=index,
            cohort=self.host.cohorts.audits[index],
            config=best["config"],
            # A new publication must still beat the serving incumbent.
            # A retained incumbent is being rechecked against the baseline.
            incumbent=state["baseline"]
            if digest(best["config"]) == digest(state["active"])
            else state["active"],
            quote=self.host.costs["audit"],
        )
        state["audits"].append({"round": best["index"], "result": _outcome(receipt)})
        state["looks"] += 1
        state["audit_index"] += 1
        # The final audit cannot be used by search, selection or policy tuning.
        state["phase"] = "finish"
        self.save(token)

    def _publish_best(self, token: Data) -> None:
        state = token["state"]
        best = _best(state)
        if (
            self.automatic
            and best
            and best["target_met"]
            and not state["review"]
            and digest(best["config"]) != digest(state["active"])
        ):
            from .publication import publish

            publish(self, token, best)

    def _finish(self, token: Data) -> None:
        state = token["state"]
        pause = state["reason"] in (
            "diminishing_returns",
            "tradeoff_review",
            "exploration_exhausted",
        )
        self._publish_best(token)
        # Exhaustion of a review increment is distinct from exhausting the
        # lifetime grant. An additional purchase needs another explicit decision.
        if (
            state["reason"] == "budget_exhausted"
            and state["after_review"] > 0
            and (self.host.exploratory or self._has_evidence(state))
        ):
            latest = self.load()
            room = review_room(latest)
            if any(
                _funded(total(cost, final_reserve(self.host, self.plan.mode)), room)
                for cost in state.get("next_costs", ())
            ):
                state["reason"] = "approval_exhausted"
                state["decision"].update(
                    reason="approval_exhausted",
                    rationale="Another complete round needs a new decision within the original grant.",
                )
                pause = True
        state["phase"] = "stopped"
        if self.lease:
            state["cycle_complete"] = True
        self.save(token, status="paused" if pause else "completed", mandatory={})

    def finish_expired(self, token: Data) -> None:
        """Recover a prior local dispatch without starting any new work."""
        state = token["state"]
        if not token["expired"] or token["status"] != "running":
            return
        if state["phase"] == "finish":
            self._publish_best(token)
        self.store._finish_expired(self.session_id, token["revision"], state)

    def run(self) -> None:
        while True:
            token = self.load()
            state = token["state"]
            if state["phase"] in ("application", "post_application", "withdrawal"):
                # Committed local effects still require reconciliation or
                # restoration after a grant expires or an invoice overruns.
                from ..discovery.application import advance

                advance(self, token)
                return
            if token["status"] != "running":
                return
            if token["expired"]:
                self.finish_expired(token)
                return
            try:
                phase = state["phase"]
                if phase == "prepare":
                    # Registration describes the initial baseline. A later
                    # adoption can leave only expensive challengers available.
                    # Check the actual serving version before any paid setup.
                    previous = self.store.receipt(self.session_id, "preparation")
                    if previous is None or previous["status"] == "released":
                        if (
                            token["renews_at"]
                            and not _funded(self.host.costs["preparation"], token["available"])
                            and _funded(self.host.costs["preparation"], token["renewed_available"])
                        ):
                            state.update(cycle_complete=True, reason="awaiting_renewal")
                            self.save(token)
                            return
                        _, options = self._options(token, include_paths=True)
                        # A newly adopted baseline may remove the only
                        # affordable route. Preserve the planner's budget
                        # decision even when the prior panels are spent.
                        if any(option["funded"] for option in options):
                            options = self._fresh_options(state, options)
                            if not options:
                                state["evidence_warning"] = (
                                    "Preparation requires fresh independent evidence. "
                                    "No registered route has unused cohorts."
                                )
                                self.stop(token, "inadequate_evidence")
                                continue
                        decision = self._decide(token, options)
                        if decision["choice"] is None:
                            state["decision"] = decision
                            self.stop(token, decision["reason"])
                            continue
                    receipt = self.prepare(token)
                    if "preparation_revision" in receipt:
                        # A grant may have been paused and already replaced
                        # while the callback settled. Reopen the new state,
                        # but never carry the old grant's choices into it.
                        if self.load()["revision"] != token["revision"]:
                            continue
                        if receipt["preparation_revision"] != token["revision"]:
                            self.stop(token, "preparation_failed")
                            continue
                    if receipt["status"] != "settled":
                        self.stop(token, "preparation_failed")
                        continue
                    state["preparation"] = receipt["result"].get("notes")
                    if receipt["result"]["candidates"]:
                        state["proposals"] = receipt["result"]["candidates"]
                    state["phase"] = "rounds"
                    self.save(token)
                elif phase == "audit":
                    self._audit(token)
                elif phase == "finish":
                    self._finish(token)
                elif "pending" in state:
                    self._advance(token)
                elif state.get("cycle_complete"):
                    if state["reason"] == "awaiting_renewal":
                        return
                    if state["rounds"][-1]["target_met"] and self.plan.policy.on_target == "stop":
                        self.stop(token, "target_reached")
                    elif self.plan.policy.exploration is not None and (
                        state["rounds"][-1]["strategy"] == "probe" or state["after_review"]
                    ):
                        self._choose(token, check_only=True)
                        if state["phase"] == "rounds":
                            return
                    else:
                        return
                else:
                    self._choose(token)
            except UncertainCharge:
                # Durable dispatch with no receipt. A future start sees the
                # same hold until an authorized reconciliation has settled it.
                return
            except InadequateEvidence:
                if phase == "audit":
                    state.update(phase="finish", reason="inadequate_evidence")
                    self.save(token)
                else:
                    self.stop(token, "inadequate_evidence")
            except (BudgetExceeded, ValueError) as exc:
                fresh = self.load()
                if fresh["status"] != "running":
                    return
                if not isinstance(exc, BudgetExceeded):
                    raise
                if fresh["expired"]:
                    self.finish_expired(fresh)
                    return
                if self.lease:
                    raise
                fresh["state"].update(reason="budget_exhausted", phase="stopped")
                self.save(fresh, status="completed", mandatory={})
                return
