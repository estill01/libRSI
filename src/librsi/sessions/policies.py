"""Pure, replayable choices among host-quoted actions under existing authority.

The controller owns funding checks, dispatch, independent evidence and adoption.
All-in quotes include mandatory future testing. Previewing a quote has no access
to the account, candidate executor, scheduler or serving version.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, fields
from decimal import Decimal
from fractions import Fraction
from typing import Any

from ..resources.allocation import _discount, _display, _price
from ..resources.ledger import _number
from ._account import accounting
from .exploration import Exploration
from .exploration import quote as action_quote
from .forecast import Records, Report, _finite, _flag, _label, forecast, trajectory


class _Offer(dict[str, Any]):
    """Carry individual stage prices through admission without changing persisted reports."""

    def __init__(self, option: Report, action: Fraction, overhead: Fraction) -> None:
        self.action = action
        self.price = action + overhead
        super().__init__(option, cost=_display(self.price))


def _measurement(value: float) -> float:
    """Keep the ordinary float representation without rounding large integer inputs."""
    displayed = _finite(value)
    return value if type(value) is int and abs(value) >= 2**53 else displayed


@dataclass(frozen=True, slots=True)
class Policy:
    """Compose stopping and prioritization rules without extending the budget.

    Set increment and min_gain together to enable review on low returns.
    On an economic decision, dollars_per_unit converts one unit of expected
    downstream improvement per use to dollars. Risk discounts each layer once.
    """

    on_target: str = "continue"
    least_cost: bool = False
    economic: bool = False
    periods: int = 1
    uses_per_period: int | None = None
    dollars_per_unit: float | None = None
    margin: float = 0.0
    risk: float = 0.0
    increment: float | None = None
    min_gain: float | None = None
    min_observations: int = 5
    patience: int = 2
    bound: float | None = None
    exploration: Exploration | None = None

    def __post_init__(self) -> None:
        if self.on_target not in ("stop", "continue"):
            raise ValueError("on_target must be stop or continue")
        _flag(self.least_cost)
        _flag(self.economic)
        for key in ("periods", "min_observations", "patience"):
            _number(key, getattr(self, key), count=True)
        if self.periods < 1 or self.min_observations < 5 or self.patience < 1:
            raise ValueError("positive horizon, patience and at least five observations required")
        if self.uses_per_period is not None:
            _number("uses_per_period", self.uses_per_period, count=True)
        for key in ("bound", "increment", "min_gain", "dollars_per_unit"):
            if (value := getattr(self, key)) is not None:
                _number(key, value)
        _number("margin", self.margin)
        _number("risk", self.risk)
        if self.risk > 1:
            raise ValueError("risk must be a fraction")
        if (
            (self.increment is None) != (self.min_gain is None)
            or self.increment == 0
            or self.min_gain == 0
        ):
            raise ValueError("specify both a positive increment and minimum useful gain")

        if self.exploration is not None and (
            not isinstance(self.exploration, Exploration) or self.min_gain is None
        ):
            raise ValueError("exploration requires typed limits and a low-return rule")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Policy:
        if not isinstance(data, Mapping) or set(data) - {f.name for f in fields(cls)}:
            raise ValueError("unknown policy setting or conflicting decision order")
        settings = dict(data)
        if settings.get("exploration") is not None:
            settings["exploration"] = Exploration.from_dict(settings["exploration"])
        return cls(**settings)

    def to_dict(self) -> Report:
        settings = asdict(self)
        if self.exploration is None:
            del settings["exploration"]
        return settings

    def _prediction(
        self, rounds: Records, price: float, target_gain: float | None = None
    ) -> Report:
        if price == 0:
            return {
                "increment": 0,
                "status": "current",
                "reason": "no_spend",
                "gain": 0.0,
                "lower": 0.0,
                "upper": 0.0,
                "probability": None,
                "bound": self.bound,
                "ceiling": None,
                "ceiling_message": "No reliable ceiling estimate",
            }
        result = forecast(
            rounds,
            increment=price,
            min_observations=self.min_observations,
            bound=self.bound,
            target_gain=target_gain,
            material_gain=self.min_gain if self.exploration else None,
        )
        # Proxy progress can inform exploration, but a forecast on that scale
        # does not establish the downstream benefit of a deployed change.
        if any(row.get("proxy", False) for row in rounds[-result["observations"] :]):
            result["proxy"] = True
        return result

    @accounting
    def _value(
        self, *, cost: Fraction, gain: float | None, savings: float = 0.0, depth: int = 0
    ) -> tuple[Report, Fraction | None]:
        """Return the display and a separate decision key for one downstream effect."""
        if self.uses_per_period is None or self.dollars_per_unit is None or gain is None:
            return {"net": None, "benefit": None}, None
        # These are already failure-adjusted marginal expectations. Discount
        # positive components separately, charging adverse changes in full.
        uses = self.periods * self.uses_per_period
        discount = _discount(Decimal(1) - Decimal(str(self.risk)), depth + 1)
        effects = (_price(gain) * _price(self.dollars_per_unit), _price(savings))
        benefit = uses * sum((x * discount if x > 0 else x for x in effects), Fraction())
        net = benefit - cost
        return {
            "net": _display(net),
            "benefit": _display(benefit),
            "uses": _display(Fraction(uses)),
            "depth": depth,
            "risk": self.risk,
            "dollars_per_unit": self.dollars_per_unit,
            "margin": self.margin,
        }, net

    def preview(
        self,
        rounds: Records,
        prices: Sequence[float],
        *,
        remaining: float,
        target_gain: float | None = None,
    ) -> list[Report]:
        """Compare alternative *increments* at one immutable checkpoint."""
        _number("remaining", remaining)
        if target_gain is not None:
            _finite(target_gain)
        history = trajectory(rounds)
        quotes = []
        limit = _price(remaining)
        for price in prices:
            _number("price", price)
            cost = _price(price)
            prediction = self._prediction(rounds, price, target_gain)
            if history["target_met"]:
                prediction["probability"] = 1.0
            elif price == 0 and target_gain is not None:
                prediction["probability"] = 0.0
            gain = None if prediction.get("proxy") else prediction["gain"]
            net = self._value(cost=cost, gain=gain)[0]["net"] if price else 0.0
            quotes.append(
                dict(
                    prediction,
                    price=price,
                    remaining=remaining,
                    funded=cost <= limit,
                    sunk=history["total_spend"],
                    net=net,
                    forecast=prediction,
                )
            )
        return quotes

    def _estimate(
        self, option: Mapping[str, Any], prediction: Report, *, funded: bool
    ) -> tuple[Report, Fraction | None, Fraction | None]:
        method = _label(option.get("method", "default"))
        cost = option["cost"]
        price = option.price if isinstance(option, _Offer) else _price(cost)
        probability = option.get("probability")
        if probability is not None:
            _number("probability", probability)
            if probability > 1:
                raise ValueError("probability must be at most one")
        gain = option.get("expected_gain")
        if gain is not None:
            gain = _measurement(gain)
        elif (
            not prediction.get("proxy")
            and cost == prediction["increment"]
            and method in prediction.get("methods", [])
        ):
            gain = prediction["gain"]
        savings = _measurement(option.get("savings_per_use", 0.0))
        depth = option.get("depth", 0)
        _number("depth", depth, count=True)
        value, net = self._value(cost=price, gain=gain, savings=savings, depth=depth)
        quotient = price / _price(probability) if probability else None
        row = dict(
            value,
            cost=cost,
            method=method,
            funded=funded,
            probability=probability,
            cost_per_success=_display(quotient) if quotient is not None else None,
            expected_gain=gain,
            savings_per_use=savings,
        )
        for field, amount in (("cost", price), ("net", net), ("cost_per_success", quotient)):
            if amount is not None and _price(row[field]) != amount:
                row[field + "_ratio"] = [amount.numerator, amount.denominator]
        return row, net, quotient

    @accounting
    def _checks(self, rounds: Records, prediction: Report, after_review: int) -> Report:
        """Check the predeclared spend horizon at disjoint recent checkpoints."""
        if self.min_gain is None or self.increment is None:
            return {"status": "disabled"}
        checks: list[Report] = []
        result = {
            "status": "insufficient_evidence",
            "checks": checks,
            "minimum": self.min_gain,
            "required": self.patience,
        }
        end = len(rounds)
        price = Decimal(str(self.increment))
        while end > after_review and len(checks) < self.patience:
            estimate = prediction if not checks else self._prediction(rounds[:end], self.increment)
            upper = estimate["upper"]
            if estimate.get("improvements") in (0, 1):
                result["status"] = "stagnation"
                break
            if upper is None:
                break
            if upper >= self.min_gain:
                result["status"] = "uncertain" if estimate["lower"] < self.min_gain else "useful"
                break
            spend = Decimal(0)
            start = end
            while start > max(after_review, end - estimate["observations"]) and spend < price:
                start -= 1
                spend += Decimal(str(rounds[start]["cost"]))
            if spend < price:
                break
            checks.append({"round": end, "upper": upper, "start": start})
            end = start
        if len(checks) == self.patience:
            result["status"] = "low"
        elif checks:
            result["status"] = "pending"
        return result

    def decide(
        self,
        rounds: Records,
        options: Records,
        *,
        hard_stop: str | None = None,
        after_review: int = 0,
        remaining: float | None = None,
        space_size: int | None = None,
        probe_history: Records | None = None,
    ) -> Report:
        """Choose an option index or return a terminal reason with choice=None.

        A caller supplies funded flags after checking all meters and future
        evidence. after_review counts rounds at the last explicit continuation.
        If supplied, remaining further limits the purchase in approved dollars.
        For exploration the controller quotes actions separately from held costs.
        If supplying a current segment only, pass all settled rounds as
        probe_history so a workload change cannot refresh the allowance.
        """
        _number("after_review", after_review, count=True)
        if after_review > len(rounds):
            raise ValueError("approval lies beyond the checkpoint")
        history = trajectory(rounds)
        met = history["target_met"]
        if remaining is not None:
            _number("remaining", remaining)
        funded = []
        for option in options:
            _number("cost", option["cost"])
            eligible = _flag(option.get("funded", True))
            if eligible and remaining is not None:
                if isinstance(option, _Offer):
                    fee = option.action if self.exploration else option.price
                else:
                    fee = (
                        Fraction(action_quote(option))
                        if self.exploration
                        else _price(option["cost"])
                    )
                eligible = fee <= _price(remaining)
            funded.append(eligible)
        available = [i for i, eligible in enumerate(funded) if eligible]
        price = self.increment or (options[available[0]]["cost"] if available else 0)
        forecasts = {price: self._prediction(rounds, price)}
        prediction = forecasts[price]
        estimates = []
        nets: dict[int, Fraction] = {}
        prices: dict[int, Fraction] = {}
        for i, option in enumerate(options):
            if self.economic and funded[i] and option.get("expected_gain") is None:
                cost = option["cost"]
                if cost not in forecasts:
                    forecasts[cost] = self._prediction(rounds, cost)
            estimate = forecasts.get(option["cost"], prediction)
            display, net, quotient = self._estimate(option, estimate, funded=funded[i])
            estimates.append(display)
            if net is not None:
                nets[i] = net
            if quotient is not None:
                prices[i] = quotient
        plateau = self._checks(rounds, prediction, max(after_review, history["segment_start"]))

        investigation = self.exploration
        active = rounds[history["segment_start"] :]
        if investigation is not None:
            if (
                probe_history is not None
                and rounds
                and list(probe_history[-len(rounds) :]) != list(rounds)
            ):
                raise ValueError("probe history must include the current observations")
            usage = investigation.usage(rounds if probe_history is None else probe_history)
            coverage = investigation.coverage(active, space_size=space_size)
            exploration = dict(
                usage,
                coverage=coverage,
                status="blocked",
                held=0.0,
                selected=None,
                patience=0,
                evidence=[],
            )

        def decision(reason: str, rationale: str, choice: int | None = None) -> Report:
            if choice is not None and self.increment is None:
                chosen = estimates[choice]["cost"]
                if chosen not in forecasts:
                    forecasts[chosen] = self._prediction(rounds, chosen)
                estimate = forecasts[chosen]
            else:
                estimate = prediction
            return {
                "choice": choice,
                "reason": reason,
                "rationale": rationale,
                "target_met": met,
                "trajectory": history,
                "forecast": estimate,
                "plateau": plateau,
                "estimates": estimates,
                **({"exploration": exploration} if investigation is not None else {}),
            }

        if hard_stop in ("continue", "alternative") or (investigation and hard_stop == "probe"):
            raise ValueError("a mandatory stop cannot direct additional work")
        if hard_stop is not None:
            return decision(_label(hard_stop), "The controller imposed a mandatory stop.")
        if options and not available:
            return decision(
                "budget_exhausted", "No action and its mandatory testing fit all limits."
            )
        if met and self.on_target == "stop":
            return decision("target_reached", "Independent evidence confirmed the target.")
        if not available:
            return decision("search_exhausted", "No candidate remains in the authorized search.")
        if self.economic:
            candidates = len(available)
            margin = _price(self.margin)
            valued = [i for i in available if i in nets]
            # A positive remainder below the reporting range cannot justify
            # another intervention. Keep its ratio visible for rescaling.
            available = [i for i in valued if nets[i] > margin and estimates[i]["net"] > 0]
            if not available:
                if len(valued) < candidates:
                    return decision(
                        "insufficient_information",
                        "Missing traffic, conversion or incremental benefit.",
                    )
                return decision(
                    "low_value", "Expected downstream value fails to clear cost and margin."
                )
            available.sort(key=nets.__getitem__, reverse=True)
        if self.least_cost and not met:
            available = [i for i in available if i in prices]
            if not available:
                return decision(
                    "insufficient_information",
                    "No positive estimated probability of confirmed success.",
                )
            available.sort(key=prices.__getitem__)
        if investigation is not None:
            exploration, reason, index = investigation.plan(
                active,
                options,
                available,
                available=remaining,
                prediction=prediction,
                plateau=plateau,
                usage=usage,
                coverage=coverage,
                after_review=after_review,
            )
            if reason == "continue":
                assert index is not None
                return decision(
                    reason, "Next eligible action within the approved ordinary allowance.", index
                )
            descriptions = {
                "insufficient_information": "A complete probe invoice and approved dollar balance are required.",
                "exploration_exhausted": "The authorized probe limit was reached. Await a new decision.",
                "probe": "Test a distinct configuration within the protected exploration allowance.",
                "diminishing_returns": "The low-return checks are complete. Await a new decision.",
            }
            return decision(reason, descriptions[reason], index)
        if plateau["status"] == "low":
            # Give every affordable method one chance during a low-return
            # episode. Look back to the last material improvement so old probes
            # cannot fall off a short patience window and cycle indefinitely.
            start = max(history["segment_start"], after_review)
            first = plateau["checks"][-1]["start"]
            tried = set()
            for index in range(len(rounds) - 1, start - 1, -1):
                step = history["windows"][index]
                tried.add(step["method"])
                change = step["marginal_gain"]
                if index < first and change is not None and change >= plateau["minimum"]:
                    break
            for i in available:
                quote = estimates[i]
                if quote["method"] not in tried and quote["cost"] <= prediction["increment"]:
                    return decision(
                        "alternative",
                        "Probe a different method within one funded increment.",
                        i,
                    )
            return decision(
                "diminishing_returns",
                "Upper gains stayed below the useful minimum. Await a new decision.",
            )
        if self.least_cost and not met:
            reason = "Lowest estimated all-in cost per confirmed success."
        elif self.economic:
            reason = "Highest expected net benefit above the required margin."
        else:
            reason = "Next funded action in the authorized search order."
        return decision("continue", reason, available[0])
