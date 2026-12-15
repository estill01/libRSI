"""Price the full contextual comparison before touching strategy history."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from fractions import Fraction
from math import ceil, ulp
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from ..experimental.evidence import _name
from ..identity import digest
from ..objectives import _reported, _units
from ..recursion import _put
from ..reuse import ReuseBounds, screen_reuse

if TYPE_CHECKING:
    from .contracts import Request


@dataclass(frozen=True, slots=True, kw_only=True)
class SelectorPreflight:
    """Host bounds on future searches comparable to a profile's selector tests.

    Count only separately funded searches of the stated depth and workload.
    The selector's maximum recurring gain is in utility units over no change.
    Direct options state their own setup and recurring bounds in value units.
    Include running costs in both bounds and keep setup separate.
    """

    source: str
    funded_searches: int
    trials_per_search: int
    cases_per_search: int
    maximum_gain: float
    alternatives: Mapping[str, ReuseBounds]

    def __post_init__(self) -> None:
        _name(self.source)
        if (
            type(self.funded_searches) is not int
            or self.funded_searches < 0
            or type(self.trials_per_search) is not int
            or self.trials_per_search < 1
            or type(self.cases_per_search) is not int
            or self.cases_per_search < 1
            or _units(self.maximum_gain) < 0
        ):
            raise ValueError("supply a funded search count, positive depth and size, and gain cap")
        if not isinstance(self.alternatives, Mapping):
            raise ValueError("supply direct search bounds")
        options = {_name(k): v for k, v in self.alternatives.items()}
        if (
            not {"original", "reinvest"} <= options.keys()
            or {"recursive", "unchanged"} & options.keys()
        ):
            raise ValueError("include original and reinvest and omit recursive and unchanged")
        for bound in options.values():
            if (
                not isinstance(bound, ReuseBounds)
                or bound.setup_cost[1] is None
                or bound.net_per_job[0] is None
            ):
                raise ValueError("direct options require a setup ceiling and recurring value floor")
        object.__setattr__(self, "alternatives", MappingProxyType(options))

    def to_dict(self) -> dict[str, Any]:
        return dict(
            schema="librsi.selector-preflight/v1",
            source=self.source,
            funded_searches=self.funded_searches,
            trials_per_search=self.trials_per_search,
            cases_per_search=self.cases_per_search,
            maximum_gain=self.maximum_gain,
            alternatives={k: v._record() for k, v in self.alternatives.items()},
        )

    def _screen(self, request: Request, plan: dict[str, Any], *, step: int) -> dict[str, Any]:
        """Price a full comparison. Actual work may stop early and cost less."""
        settings = request.contextual
        assert settings is not None
        terms = settings.economics
        policy = request.recursion_policy
        layout = plan["recursion"]
        forecast = terms.uses_per_period * terms.periods
        comparable = (
            self.cases_per_search == 1 and self.trials_per_search == policy.downstream_trials
        )
        covered = min(forecast, self.funded_searches) if comparable else 0
        price = _units(terms.cost_per_evaluation)
        fixed = _units(terms.fixed_cost)
        maximum = _units(self.maximum_gain) * _units(terms.value_per_unit)
        risk = _units(terms.risk)
        # Hold the forecast timing mix fixed for volume sensitivities. Use
        # the same annuity as the actual historical spending decision.
        discount = (
            _units(terms.discounted_uses) / forecast
            if terms.discount_rate and forecast
            else Fraction(1)
        )

        def adjusted(gap: Fraction) -> Fraction:
            return gap * (1 - risk) if gap > 0 else gap

        # Price the incremental advantage against each alternative. Risk
        # can reduce a positive return but cannot discount away a loss.
        margins = {"unchanged": (adjusted(maximum), Fraction())}
        controls = {}
        for name, bound in self.alternatives.items():
            low, setup = bound.net_per_job[0], bound.setup_cost[1]
            assert low is not None and setup is not None
            gap = adjusted(maximum - low)
            margins[name] = gap, setup
            controls[name] = ReuseBounds(
                source=bound.source,
                setup_cost=setup,
                net_per_job=(adjusted(maximum) - gap) * discount,
            )

        # Fund only whole comparisons. The strict inequality also applies
        # at exact decimal break-even. No candidate observations enter here.
        available = min(gap * discount * forecast + bill for gap, bill in margins.values())
        if terms.discount_rate and available > 0:
            # Match the contextual settlement guard. A floating annuity
            # can place a true tie a few rounding units above the bill.
            available -= Fraction(4 * ulp(_reported(available)))
        calls = min(plan["recursive_evaluations"], ceil((available - fixed) / price) - 1)
        first = layout["minimum_evaluations"]
        candidates = min(policy.trials, max(0, 1 + (calls - first) // step))
        quote = first + max(0, candidates - 1) * step
        setup_cost = fixed + quote * price
        scope = digest(request.identity)
        ceiling = screen_reuse(
            scope=scope,
            jobs=max(1, forecast),
            recursive=ReuseBounds(
                source=self.source, setup_cost=setup_cost, net_per_job=adjusted(maximum) * discount
            ),
            alternatives=controls,
        )
        reasons = []
        if not layout["ready"]:
            reasons.append("comparison-unavailable")
        if not forecast:
            reasons.append("no-forecast-searches")
        if self.funded_searches < forecast:
            reasons.append("unfunded-forecast")
        if self.trials_per_search != policy.downstream_trials:
            reasons.append("depth-mismatch")
        if self.cases_per_search != 1:
            reasons.append("workload-mismatch")
        if settings.direct_controls and _units(self.maximum_gain) <= _units(policy.minimum_gain):
            reasons.append("insufficient-utility-ceiling")
        reasons.extend("quote-not-repaid/" + key for key in ceiling.blockers)
        if not candidates and not reasons:
            reasons.append("discount-roundoff")
        comparisons = {}
        for name, (gap, bill) in margins.items():
            row: dict[str, Any] = {}
            _put(row, "one_search_net", gap / (1 + _units(terms.discount_rate)) + bill - setup_cost)
            _put(row, "forecast_net", gap * discount * forecast + bill - setup_cost)
            _put(row, "funded_net", gap * discount * covered + bill - setup_cost)
            comparisons[name] = row

        # This profile uses the selector once on the entire cohort, then
        # retains no automatic right to use that selector on future tasks.
        size = len(request.development)

        def depth(research: int) -> int:
            free = request.budget.evaluations - plan["reserved_evaluations"] - research
            if request.budget.compute_units is not None:
                spare = (
                    int(request.budget.compute_units) - size - request.assessment_units - research
                )
                free = min(free, spare // size)
            return max(0, free)

        report: dict[str, Any] = dict(
            schema="librsi.selector-quote/v1",
            request=scope,
            policy=self.to_dict(),
            economics=asdict(terms),
            ceiling=ceiling.evidence_root,
            forecast_searches=forecast,
            funded_searches=self.funded_searches,
            credited_searches=covered,
            tested_trials=policy.downstream_trials,
            tested_cases=1,
            current_search=dict(
                cases=size,
                trials_if_held=depth(0),
                trials_after_quote=depth(quote),
                automatic_future_searches=0,
                comparable=size == 1 and depth(quote) == policy.downstream_trials,
            ),
            quote_evaluations=quote,
            candidate_limit=0 if reasons else candidates,
            first_possible=ceiling.first_possible,
            last_possible=ceiling.last_possible,
            controls=comparisons,
            blockers=reasons,
            ready=not reasons,
        )
        _put(report, "setup_cost", setup_cost)
        return {**report, "root": digest(report)}
