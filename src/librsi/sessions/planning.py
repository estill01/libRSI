"""Pure previews and admission checks for registered improvement sessions."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, canonical_json, digest
from ..intake.records import IntakeNeedsInformation, IntakeRequest
from ..search import Space
from .intent import interpret
from .metrics import Criterion, Goal
from .opportunities import space_size
from .policies import Policy

if TYPE_CHECKING:
    from .host import Host, Route


@dataclass(frozen=True)
class Request:
    """Omitted inputs delegate to this host. They never confer extra authority."""

    objective: Goal | str | None = None
    target: str | None = None
    evaluator: str | None = None
    cases: str | None = None
    caps: Mapping[str, float] | None = None
    policy: Policy | None = None
    mode: str = "recommend"
    constraints: tuple[Criterion, ...] = ()
    expected_plan: str | None = None
    criteria: tuple[Criterion, ...] = field(default=(), kw_only=True)

    def __post_init__(self) -> None:
        for value in (self.target, self.evaluator, self.cases, self.expected_plan):
            if value is not None and (type(value) is not str or not value.strip()):
                raise ValueError("supply a registered identity or delegate the choice")
        if self.objective is not None and not isinstance(self.objective, (Goal, str)):
            raise TypeError("supply a goal, text or a delegated objective")
        if isinstance(self.objective, str) and not 0 < len(self.objective.strip()) <= 4096:
            raise ValueError("supply a nonempty goal up to 4096 characters")
        if self.mode not in ("recommend", "automatic_if_qualified"):
            raise ValueError("unsupported application mode")
        if self.caps is not None:
            if not isinstance(self.caps, Mapping) or any(
                type(key) is not str
                or not key.strip()
                or type(value) not in (float, int)
                or not math.isfinite(value)
                or value < 0
                or (
                    key in {"model_calls", "tokens", "evaluations"}
                    and not float(value).is_integer()
                )
                for key, value in self.caps.items()
            ):
                raise ValueError("resource ceilings require finite nonnegative quantities")
            object.__setattr__(self, "caps", FrozenMap(self.caps))
        if self.policy is not None and type(self.policy) is not Policy:
            raise TypeError("supply a typed spending policy")
        constraints = tuple(self.constraints)
        if any(type(item) is not Criterion or item.role != "constraint" for item in constraints):
            raise ValueError("only protected criteria may supplement an objective")
        object.__setattr__(self, "constraints", constraints)
        criteria = tuple(self.criteria)
        if any(type(item) is not Criterion for item in criteria):
            raise TypeError("supplemental criteria must be typed measurements")
        object.__setattr__(self, "criteria", criteria)

    def to_dict(self) -> dict[str, Any]:
        return {
            "objective": self.objective.to_dict()
            if isinstance(self.objective, Goal)
            else self.objective,
            "target": self.target,
            "evaluator": self.evaluator,
            "cases": self.cases,
            "caps": None if self.caps is None else dict(self.caps),
            "policy": None if self.policy is None else self.policy.to_dict(),
            "mode": self.mode,
            "constraints": [item.to_dict() for item in self.constraints],
            "expected_plan": self.expected_plan,
            **({"criteria": [item.to_dict() for item in self.criteria]} if self.criteria else {}),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Request:
        if not isinstance(data, Mapping) or set(data) - {item.name for item in fields(cls)}:
            raise ValueError("unsupported request fields")
        values = dict(data)
        if isinstance(values.get("objective"), Mapping):
            values["objective"] = Goal.from_dict(values["objective"])
        if values.get("policy") is not None:
            values["policy"] = Policy.from_dict(values["policy"])
        for key in ("constraints", "criteria"):
            if not isinstance(values.get(key, ()), (list, tuple)):
                raise ValueError("expected an array of criteria")
            values[key] = tuple(Criterion.from_dict(row) for row in values.get(key, ()))
        return cls(**values)


@dataclass(frozen=True)
class Plan:
    """A frozen preview. Only the approval reference is excluded from its identity."""

    request: Request
    host_root: str
    goal: Goal | None
    policy: Policy
    caps: FrozenMap
    mode: str
    sources: FrozenMap
    scope: FrozenMap
    case_needs: FrozenMap
    projected_cost: FrozenMap
    reserve: FrozenMap
    exploratory: bool
    questions: tuple[str, ...]
    study: FrozenMap | None
    discovery: FrozenMap | None = field(default=None, kw_only=True)
    text_dollars: float | None = field(default=None, kw_only=True, repr=False)
    opening: FrozenMap | None = field(default=None, kw_only=True, repr=False)

    @property
    def ready(self) -> bool:
        return not self.questions

    @property
    def status(self) -> str:
        return "ready" if self.ready else "needs-information"

    @property
    def root(self) -> str:
        return digest(self._document())

    def _document(self) -> dict[str, Any]:
        return {
            **({"discovery": self.discovery.to_dict()} if self.discovery is not None else {}),
            "request_root": digest(replace(self.request, expected_plan=None).to_dict()),
            "host_root": self.host_root,
            "goal": self.goal.to_dict() if self.goal else None,
            "goal_root": self.goal.root if self.goal else None,
            "policy": self.policy.to_dict(),
            "policy_root": digest(self.policy.to_dict()),
            "mode": self.mode,
            "caps": self.caps.to_dict(),
            "sources": self.sources.to_dict(),
            "scope": self.scope.to_dict(),
            "case_needs": self.case_needs.to_dict(),
            "projected_cost": self.projected_cost.to_dict(),
            "reserve": self.reserve.to_dict(),
            "exploratory": self.exploratory,
            "ready": self.ready,
            "status": self.status,
            "questions": list(self.questions),
            "study": self.study.to_dict() if self.study is not None else None,
        }

    def to_dict(self) -> dict[str, Any]:
        # This display is derived from already-bound request and source
        # identities. Preserve the historical digest of the executable plan.
        request = self.request
        resolution: dict[str, Any] = {
            "objective": (
                "text"
                if isinstance(request.objective, str)
                else "typed"
                if request.objective is not None
                or any(c.role == "objective" for c in request.criteria)
                else "delegated"
            ),
            "supplied_criteria": [c.root for c in (*request.criteria, *request.constraints)],
            "supplied_caps": sorted(
                set(request.caps or {}) | ({"dollars"} if self.text_dollars is not None else set())
            ),
            "policy": "supplied" if request.policy is not None else "delegated",
            "baseline": (
                "Estimates exclude the registered initial configuration. "
                "A later serving version may change the eligible routes at execution."
            ),
        }
        if self.opening is not None:
            resolution["opening"] = self.opening.to_dict()
        return {**self._document(), "root": self.root, "resolution": resolution}

    def validate_proposal(self, proposal: Mapping[str, Any]) -> None:
        """Preparation may propose candidate points, never rewrite the contract."""
        pinned = {
            "goal": self.goal.to_dict() if self.goal else None,
            "policy": self.policy.to_dict(),
            "mode": self.mode,
            "caps": self.caps,
            "scope": self.scope,
            **{key: self.sources[key]["source"] for key in ("target", "evaluator", "cases")},
        }
        if not isinstance(proposal, Mapping):
            raise ValueError("preparation must return a proposal object")
        for key, value in proposal.items():
            if key == "candidates":
                if (
                    not isinstance(value, Sequence)
                    or isinstance(value, (str, bytes))
                    or any(not isinstance(config, Mapping) for config in value)
                ):
                    raise ValueError("expected proposed candidate configurations")
                if any(set(candidate) - set(self.scope["expanded"]) for candidate in value):
                    raise ValueError("proposal contains a protected or unsupported field")
                domain = Space.from_dict(self.scope["expanded"])
                defaults = {e["name"]: e["default"] for e in self.scope["extensions"]}
                points = [domain.validate({**defaults, **point}) for point in value]
                if len({digest(point) for point in points}) != len(points):
                    raise ValueError("duplicate candidate after resolving extension defaults")
            elif key == "notes":
                if type(value) is not str or len(value) > 4096:
                    raise ValueError("expected brief public preparation notes")
            elif key not in pinned or canonical_json(pinned[key]) != canonical_json(value):
                raise ValueError("a proposal cannot alter the approved plan")


def _resolve(
    host: Host, request: Request, questions: list[str]
) -> tuple[Goal | None, float | None, bool]:
    dollars, review = None, False
    text = isinstance(request.objective, str)
    supplied = tuple(c for c in request.criteria if c.role == "objective")
    goal: Goal | None
    if len({c.metric.key for c in supplied}) != len(supplied):
        questions.append("Which single typed objective should apply to each measurement?")
        return None, None, False
    if isinstance(request.objective, str):
        try:
            intent = interpret(
                IntakeRequest("preview", request.objective),
                host.metrics,
                supplied=(*request.criteria, *request.constraints),
            )
        except IntakeNeedsInformation as error:
            questions.extend(error.questions)
            return None, None, False
        except ValueError:
            questions.append("Which distinct registered criteria should the goal use?")
            return None, None, False
        goal, dollars, review = intent.goal, intent.dollars, intent.review
    elif request.objective is None and supplied:
        # The remaining typed objectives are merged below, checking each
        # against the registered metric and any duplicate declarations.
        goal = Goal((supplied[0],))
    else:
        goal = request.objective or host.goal
    if goal is None:
        questions.append("Which registered outcome should be improved?")
        return None, dollars, review

    protected = [c for c in host.goal.criteria if c.role == "constraint"] if host.goal else []
    by_name = {c.metric.key: c for c in goal.criteria}
    for criterion in supplied:
        key = criterion.metric.key
        existing = by_name.setdefault(key, criterion)
        if existing == criterion:
            continue
        if (
            text
            and existing.metric == criterion.metric
            and existing.role == "objective"
            and (
                existing.target is None
                or criterion.target is None
                or (existing.kind == criterion.kind and existing.target == criterion.target)
            )
        ):
            # Text may name the direction only. A supplied typed rule can
            # complete its threshold or subgroup, never discard an explicit gain.
            by_name[key] = (
                criterion
                if existing.target is None
                else replace(criterion, kind=existing.kind, target=existing.target)
            )
        else:
            questions.append(f"Which single registered definition and gain apply to {key}?")
    constraints = tuple(c for c in request.criteria if c.role == "constraint")
    for criterion in (*protected, *constraints, *request.constraints):
        existing = by_name.setdefault(criterion.metric.key, criterion)
        if existing != criterion:
            questions.append(f"Which compatible protection applies to {criterion.metric.key}?")
    for criterion in by_name.values():
        if criterion.metric not in host.metrics.values():
            questions.append(f"Can the exact measurement of {criterion.metric.key} be registered?")
        elif (
            not host.census
            and not host.exploratory
            and criterion.scope != "case"
            and criterion.metric.aggregation == "mean"
            and criterion.metric.bounds is None
        ):
            questions.append(
                f"What finite bounds apply to sampled {criterion.metric.key} observations?"
            )
    if (
        text
        and host.goal is not None
        and len(host.goal.objectives) > 1
        and (host.goal.priorities or host.goal.weights or host.goal.optimize)
        and {c.metric.root for c in by_name.values() if c.role == "objective"}
        == {m.root for m in host.goal.objectives}
    ):
        # A text request can delegate a registered comparison rule for
        # exactly these outcomes. A typed Goal owns its own preferences.
        goal = host.goal
    criteria = tuple(by_name.values())
    if supplied:
        # Keep objectives in their supplied order followed by the protections,
        # as in the equivalent all-text request.
        criteria = tuple(sorted(criteria, key=lambda c: c.role == "constraint"))
    try:
        resolved = replace(goal, criteria=criteria)
    except ValueError:
        questions.append("Which priorities or weights cover every supplied objective?")
        return None, dollars, review
    return resolved, dollars, review


def _route_sizes(host: Host, route: Route) -> dict[str, int]:
    """Describe the smallest registered panel the route may encounter."""
    dev = host.route_cohort(route, host.cohorts.development, "search")
    confirmations = (
        []
        if host.exploratory
        else [
            host.route_cohort(route, cohort, "confirmation")
            for cohort in host.cohorts.confirmations
        ]
    )
    return {
        "development_cases": len(dev.cases),
        "development_groups": len(set(dev.groups)),
        "confirmation_cases": min((len(c.cases) for c in confirmations), default=0),
        "confirmation_groups": min((len(set(c.groups)) for c in confirmations), default=0),
    }


def _estimate(
    host: Host, caps: Mapping[str, float], mode: str, policy: Policy, questions: list[str]
) -> tuple[FrozenMap, FrozenMap, FrozenMap, FrozenMap | None]:
    from .host import Route, period_need, total

    required = ["search"]
    if host.prepare is not None:
        required.append("preparation")
    reserve_stages = [] if host.exploratory else ["confirmation", "verification", "audit"]
    if mode == "automatic_if_qualified" and "adoption" in host.costs:
        reserve_stages.append("adoption")
    stages = required + reserve_stages
    # A generator may offer any registered method at the host defaults,
    # including a method with a different price on a fixed candidate. Preview
    # its authority without invoking the generator or promising it will run.
    spec = host.discovery
    generated = (
        tuple(Route(method) for method in sorted(spec.actions))
        if spec and spec.propose is not None
        else ()
    )
    routes = (*host.routes, *generated) or (Route(),)
    detailed = bool(generated) or any(
        r.development_groups is not None
        or r.confirmation_groups is not None
        or r.confirmation_cost is not None
        for r in routes
    )
    per_period = host.schedule.period_caps if host.schedule else {}
    search = [
        host.costs.get("search", {}) if r.search_cost is None else r.search_cost for r in routes
    ]
    acquisitions: dict[int, Mapping[str, float]] = {}
    diagnostic: set[int] = set()
    unavailable: set[int] = set()
    dependent: set[int] = set()
    if spec:
        for i, route in enumerate(routes):
            operation = spec.actions.get(route.method)
            if operation and operation.diagnostic:
                diagnostic.add(i)
            if operation and operation.requires:
                dependent.add(i)
            inquiry = spec.inquiries.get(route.method)
            if inquiry:
                acquisitions[i] = inquiry.maximum
                if not inquiry.permitted or inquiry.contains_answers:
                    unavailable.add(i)
    search_prices = [
        total(price, acquisitions[i]) if i in acquisitions else price
        for i, price in enumerate(search)
    ]
    confirmation_prices = [
        {}
        if host.exploratory
        else host.costs.get("confirmation", {})
        if r.confirmation_cost is None
        else r.confirmation_cost
        for r in routes
    ]
    if policy.economic or policy.least_cost or policy.min_gain is not None:
        if "dollars" not in caps:
            questions.append("What dollar ceiling authorizes the selected spending policy?")
        if any("dollars" not in price for price in search):
            questions.append(
                "What dollar price applies to each search route, including free routes?"
            )
        if any("dollars" not in price for price in acquisitions.values()):
            questions.append("What dollar price applies to each inquiry, including free ones?")
        if (
            detailed
            and not host.exploratory
            and any(
                "dollars" not in price and i not in diagnostic
                for i, price in enumerate(confirmation_prices)
            )
        ):
            questions.append(
                "What dollar price applies to each confirmation route, including free routes?"
            )
    if "seconds" in caps or "seconds" in per_period:
        # Omitting seconds disables the provider's deadline. No stage, even
        # a free route, may implicitly opt out of an elapsed-time ceiling.
        timed = [stage for stage in stages if stage not in ("search", "confirmation")]
        if "adoption" not in timed and (
            mode == "automatic_if_qualified"
            or (
                spec
                and host.allow_adoption
                and not host.schedule
                and host.cohorts.monitoring
                and "adoption" in host.costs
            )
        ):
            timed.append("adoption")
        if not host.exploratory and host.cohorts.monitoring and "monitoring" in host.costs:
            timed.append("monitoring")
        for stage in timed:
            if host.costs.get(stage, {}).get("seconds", 0) <= 0:
                questions.append(f"What positive maximum in seconds applies to {stage}?")
        # Each dispatch has its own deadline. An acquisition cannot lend its
        # time allowance to a following search, even if both fit the total.
        for i, route in enumerate(routes):
            deadlines = {"search": search[i]}
            if not host.exploratory and i not in diagnostic:
                deadlines["confirmation"] = confirmation_prices[i]
            if i in acquisitions:
                deadlines["acquisition"] = acquisitions[i]
            for stage, price in deadlines.items():
                if price.get("seconds", 0) <= 0:
                    label = stage
                    if i < len(host.routes):
                        label = f"{stage} route {i + 1} ({route.method})"
                    elif generated:
                        label = f"{stage} for generated method {route.method}"
                    questions.append(f"What positive maximum in seconds applies to {label}?")

    eligible = set(range(len(routes)))
    if host.candidates:
        # Preview is pure, so it cannot inspect the live serving head. Use
        # the registered baseline and recheck at the execution boundary.
        initial = digest(host.initial)
        alternatives = [i for i, point in enumerate(host.candidates) if digest(point) != initial]
        if not alternatives and not generated:
            questions.append("Which distinct alternative to the registered baseline can be tried?")
            eligible.clear()
        elif host.routes:
            eligible = set(alternatives) | set(range(len(host.routes), len(routes)))
    bound = eligible - unavailable
    if unavailable or dependent:
        eligible = bound - dependent
        if not eligible:
            questions.append("Which authorized source or independent alternative is available?")
    needs = {}
    for stage in stages:
        if stage not in host.costs and (
            stage != "search" or any(route.search_cost is None for route in routes)
        ):
            questions.append(f"What is the maximum cost of {stage}?")
        count = host.required_cases.get(stage, 0)
        if mode == "automatic_if_qualified" and stage in ("search", "confirmation", "verification"):
            count = max(2, count)
        available = host.available_cases.get(stage, 0)
        if count:
            needs[stage] = {"required": count, "available": available}
            if available < count:
                questions.append(
                    f"Can you supply {count - available} more independent {stage} cases?"
                )

    sizes: list[dict[str, int]] = []
    if detailed:
        # Prices may differ across many candidates using the same panels.
        # Count each pair of whole-group prefixes only once per preview.
        panels: dict[tuple[int | None, int | None], dict[str, int]] = {}
        for route in routes:
            group_counts = (route.development_groups, route.confirmation_groups)
            if group_counts not in panels:
                panels[group_counts] = _route_sizes(host, route)
            sizes.append(panels[group_counts])
    sized_stages = (("search", "development"), ("confirmation", "confirmation"))
    for i, panel in enumerate(sizes):
        for stage, name in sized_stages:
            if stage in needs:
                short = needs[stage]["required"] - panel[name + "_groups"]
                if short > 0:
                    questions.append(
                        f"Can route {i + 1} ({routes[i].method}) include {short} more independent {stage} groups?"
                    )
                    eligible.discard(i)
                    bound.discard(i)

    # Keep each route's search and confirmation prices paired throughout.
    # The minimum never combines the cheapest stages of different routes.
    setup = host.costs.get("preparation", {}) if host.prepare is not None else {}
    verification = {} if host.exploratory else host.costs.get("verification", {})
    closing = [host.costs.get(s, {}) for s in reserve_stages if s in ("audit", "adoption")]
    final = total(*closing)
    checks = [
        {} if i in diagnostic else total(price, verification)
        for i, price in enumerate(confirmation_prices)
    ]
    reserves = [total(cost, *closing) for cost in checks]
    quotes = [total(total(reserves[i], setup), price) for i, price in enumerate(search_prices)]
    path = [total(price, checks[i]) for i, price in enumerate(search_prices)]
    # A setup can occupy a separate period. The search and its evidence
    # still need to fit together while preserving the final obligations.
    period_quotes = [period_need(setup, attempt, final) for attempt in path]
    affordable = [
        i
        for i, row in enumerate(quotes)
        if i in eligible and all(row.get(key, 0) <= value for key, value in caps.items())
    ]
    feasible = [
        i for i in affordable if all(period_quotes[i].get(k, 0) <= v for k, v in per_period.items())
    ]
    # The first decision cannot borrow a forecast from a different route or
    # from future trials. Dynamic discovery proposals remain unknown at plan
    # time and are checked when their actual offer is made.
    opening = feasible
    linked_first: FrozenMap | None = None
    if feasible and not generated and (policy.economic or policy.least_cost):
        opening = []

        def priced(i: int, *, linked: bool = False) -> bool:
            route = routes[i]
            operation = spec.actions.get(route.method) if spec else None
            if (
                policy.economic
                and route.expected_gain is None
                and not (operation and (operation.info or (operation.impact and not linked)))
            ):
                return False
            return not policy.least_cost or bool(route.probability)

        opening = [i for i in feasible if priced(i)]
        if dependent:
            # A diagnostic with no standalone price of success can still
            # lead to the cheapest priced outcome even when a standalone
            # forecast exists. Compare complete paths, including setup once.
            from ..discovery.economics import static_paths

            cheapest = min((quotes[i].get("dollars", 0) for i in opening), default=None)
            paths = static_paths(host, bound, set(), host.max_rounds)
            for i, steps in paths.items():
                if not priced(i, linked=True) or steps[0] not in feasible:
                    continue
                amount = total(setup, final, *(path[j] for j in steps))
                if cheapest is not None and amount.get("dollars", 0) >= cheapest:
                    continue
                if any(
                    amount.get(unit, 0) > limit
                    for limits in (caps, per_period)
                    for unit, limit in limits.items()
                ):
                    continue
                cheapest = amount.get("dollars", 0)
                linked_first = FrozenMap(
                    dict(
                        route=steps[0],
                        steps=steps,
                        minimum=amount,
                        reserve=total(final, *(checks[j] for j in steps)),
                    )
                )
        if not opening and not linked_first and not questions:
            requirements = []
            if policy.economic:
                requirements.append("an expected gain")
            if policy.least_cost:
                requirements.append("a positive success probability")
            questions.append(f"Which affordable first route has {' and '.join(requirements)}?")
    index = min(
        feasible or affordable or sorted(eligible) or range(len(quotes)),
        key=lambda i: quotes[i].get("dollars", 0),
    )
    minimum = quotes[index]
    reserve = reserves[index]
    if not affordable:
        for key, limit in caps.items():
            if minimum.get(key, 0) > limit:
                questions.append(
                    f"Can you fund {minimum[key]:g} {key} for the first round including independent evidence?"
                )
    elif not feasible:
        for key, limit in per_period.items():
            needed = period_quotes[index].get(key, 0)
            if needed > limit:
                questions.append(
                    f"Can the period cap cover {needed:g} {key} for a round and its required checks?"
                )
    if "dollars" not in caps and any(
        row.get("dollars", 0) > 0 for row in (*host.costs.values(), *quotes)
    ):
        questions.append("What dollar ceiling authorizes this paid work?")
    projection: dict[str, Any] = {"minimum": minimum, "maximum": caps}
    if host.preparation_meter == "ledger":
        projection["preparation"] = {"meter": "ledger", "maximum": setup}
    if detailed:
        funded = set(feasible)
        projection["minimum_route"] = index
        projection["routes"] = [
            {
                "index": i,
                "method": route.method,
                **({"generated": True} if i >= len(host.routes) else {}),
                **sizes[i],
                "search_cost": search[i],
                **({"acquisition_cost": acquisitions[i]} if i in acquisitions else {}),
                "confirmation_cost": confirmation_prices[i],
                "reserve": reserves[i],
                "minimum": quotes[i],
                "period_need": period_quotes[i],
                "eligible": i in eligible,
                "funded": i in funded,
            }
            for i, route in enumerate(routes)
        ]
        for stage, name in sized_stages:
            if stage in needs:
                needs[stage]["available"] = sizes[index][name + "_cases"]
                needs[stage]["independent_groups"] = sizes[index][name + "_groups"]
    exploration = policy.exploration
    if exploration is not None:
        # A probe includes its own independent checks. The final audit is
        # reserved once outside the pool, along with optional publication.
        minimum_probe = path[index].get("dollars", 0)
        protected = total({"dollars": exploration.reserve}, setup, final)["dollars"]
        if "dollars" not in caps or protected > caps["dollars"]:
            questions.append(
                "What dollar grant covers exploration, preparation and required final checks?"
            )
        if minimum_probe > exploration.reserve:
            questions.append("Can you reserve enough for one probe including independent testing?")
        projection["minimum"] = {**minimum, "dollars": max(minimum.get("dollars", 0), protected)}
        projection["exploration"] = {
            "reserve": exploration.reserve,
            "max_probes": exploration.max_probes,
            "minimum_probe": minimum_probe,
            "space_size": space_size(
                host.scope.domain,
                host.initial,
                () if host.discovery and host.discovery.propose else host.candidates,
            )
            if host.prepare is None
            else None,
            "requires_review": True,
        }
    # The original projection is the physical minimum. Keep it in the pinned
    # plan so an existing registration remains replayable, and expose any
    # higher policy-specific opening price in the explanatory resolution.
    first = linked_first
    if linked_first and exploration:
        amount = dict(linked_first["minimum"])
        amount["dollars"] = max(amount.get("dollars", 0), projection["minimum"]["dollars"])
        first = FrozenMap({**linked_first, "minimum": amount})
    if first is None and opening and index not in opening:
        selected = min(opening, key=lambda i: quotes[i].get("dollars", 0))
        amount = dict(quotes[selected])
        if exploration:
            amount["dollars"] = max(amount.get("dollars", 0), projection["minimum"]["dollars"])
        first = FrozenMap(dict(route=selected, minimum=amount, reserve=reserves[selected]))
    return FrozenMap(needs), FrozenMap(projection), FrozenMap(reserve), first


def plan(host: Host, request: Request) -> Plan:
    """Resolve a request from immutable host metadata without I/O or model calls."""
    if type(request) is not Request:
        raise TypeError("use a typed session request")
    questions: list[str] = []
    goal, dollars, review = _resolve(host, request, questions)
    policy = request.policy or host.policy
    price = host.operating_cost_metric
    if goal is not None and price is not None:
        if price not in {m.key for m in goal.metrics}:
            questions.append(
                f"Which objective or constraint should measure operating cost {price}?"
            )
        elif (price == goal.primary.key or price in goal.weights) and any(
            route.savings_per_use for route in host.routes
        ):
            questions.append(
                f"How should {price} be valued once, as a performance objective or per-use savings?"
            )
    if (
        goal is not None
        and len(goal.objectives) > 1
        and (policy.economic or policy.min_gain is not None)
        and not (goal.optimize or goal.priorities or goal.weights)
    ):
        questions.append(
            "Which primary objective, priorities or weights define progress for the spending policy?"
        )
    if review and (
        policy.on_target != "continue" or policy.increment is None or policy.min_gain is None
    ):
        questions.append(
            "What round cost and minimum worthwhile gain authorize continuing beyond the target?"
        )
    dynamic = host.discovery and host.discovery.propose is not None
    if policy.economic:
        if policy.uses_per_period is None or (
            policy.dollars_per_unit is None
            and not (host.discovery and goal and goal.primary.key in host.discovery.prices)
        ):
            questions.append("How many uses per period and how many dollars per performance unit?")
        if (
            not dynamic
            and not any(route.expected_gain is not None for route in host.routes)
            and not (
                host.discovery and any(a.info or a.impact for a in host.discovery.actions.values())
            )
        ):
            questions.append("Which route has a measured or assumed expected gain?")
    if policy.least_cost:
        if goal is None or not any(
            c.role == "objective" and c.target is not None for c in goal.criteria
        ):
            questions.append("Which improvement threshold must the least-cost search reach?")
        if not dynamic and not any(
            route.probability is not None and route.probability > 0 for route in host.routes
        ):
            questions.append("What chance of success does each affordable search route have?")
    caps = dict(host.caps)
    overrides = dict(request.caps or {})
    if dollars is not None and overrides.setdefault("dollars", dollars) != dollars:
        questions.append("Which of the two dollar limits applies?")
    for key, value in overrides.items():
        if key not in caps or value > caps[key]:
            questions.append(f"What existing grant covers the requested {key} limit?")
        else:
            caps[key] = value
    if not caps:
        questions.append("What hard resource ceiling is authorized?")
    if request.mode == "automatic_if_qualified":
        if host.discovery:
            questions.append(
                "Review the exact discovery artifact and observed target before authorizing application."
            )
        if not host.allow_adoption or host.exploratory:
            questions.append("Can the owner authorize verified application with direct evidence?")
        if host.candidates and sum(point != host.initial for point in host.candidates) < 2:
            questions.append(
                "Can you supply two distinct candidate configurations beyond the baseline?"
            )

    if host.study is not None and not host.exploratory:
        questions.extend(host.study.questions)
    if goal is not None and (host.development is not None or host.study is not None):
        from .studies import study_questions

        questions.extend(study_questions(host, goal))
    host_root = host.root
    sources: dict[str, dict[str, Any]] = {}

    def record(name: str, supplied: bool, source: str | None, permission: str) -> None:
        sources[name] = {
            "origin": "supplied" if supplied else "delegated",
            "source": source,
            "revision": host_root,
            "permission": permission,
            "assumption": "Pinned input" if supplied else "Use this host's registered default",
        }

    record(
        "objective",
        request.objective is not None or any(c.role == "objective" for c in request.criteria),
        goal.root if goal else None,
        "measure",
    )
    for key in ("target", "evaluator", "cases"):
        actual, selected = getattr(host, key + "_id"), getattr(request, key)
        if selected is not None and selected != actual:
            questions.append(f"Which registered {key} binding should be used?")
        record(key, selected is not None, actual, request.mode if key == "target" else "evaluate")
    if host.outcome_source:
        record("live_outcomes", False, host.outcome_source.reference, "verify")
        sources["live_outcomes"].update(
            key_id=host.outcome_source.key_id, max_age=host.outcome_source.max_age
        )
    record(
        "budget",
        request.caps is not None or request.policy is not None or dollars is not None,
        digest([caps, policy.to_dict()]),
        "bounded-spend",
    )
    needs, projected, reserve, opening = _estimate(host, caps, request.mode, policy, questions)
    return Plan(
        request,
        host_root,
        goal,
        policy,
        FrozenMap(caps),
        request.mode,
        FrozenMap(sources),
        FrozenMap(host.scope.to_dict()),
        needs,
        projected,
        reserve,
        host.exploratory,
        tuple(questions),
        FrozenMap(host.study.to_dict()) if host.study is not None else None,
        text_dollars=dollars,
        opening=opening,
        discovery=host.discovery.contract(host) if host.discovery else None,
    )


def admit(host: Host, request: Request, expected_plan: str | None = None) -> Plan:
    """Re-resolve at the execution boundary, including the host's current grant."""
    result = plan(host, request)
    if any(
        root is not None and root != result.root for root in (expected_plan, request.expected_plan)
    ):
        raise ValueError("bindings or limits changed, preview a fresh plan")
    if not result.ready:
        raise ValueError(" ".join(result.questions))
    return result
