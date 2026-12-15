"""Replayable, bounded exploration before a low-return review."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Any

from ..identity import digest
from ..resources.ledger import _number
from ._account import accounting
from .forecast import Records, Report, _amount, _label


def quote(option: Mapping[str, Any]) -> Decimal:
    """The complete action, with separately protected final obligations excluded."""
    value = option["quote"].get("dollars", 0) if "quote" in option else option["cost"]
    _number("action quote", value)
    return Decimal(str(value))


def _configs(rows: Records) -> dict[str, Mapping[str, Any]]:
    return {
        digest(row["config"]): row["config"]
        for row in rows
        if isinstance(row.get("config"), Mapping) and row["config"]
    }


def _ranges(points: Records) -> dict[str, float]:
    """Normalize numeric axes over the supplied menu and attempted points."""
    columns: dict[str, list[float]] = {}
    for config in points:
        for k, v in config.items():
            if type(v) in (int, float):
                columns.setdefault(k, []).append(float(v))
    return {
        k: max(values) - min(values) for k, values in columns.items() if min(values) < max(values)
    }


def _distance(a: Mapping[str, Any], b: Mapping[str, Any], spans: Mapping[str, float]) -> float:
    """Gower dissimilarity for mixed categorical and numeric coordinates."""
    total = 0.0
    keys = sorted(a.keys() | b.keys())
    for k in keys:
        if k not in a or k not in b:
            total += 1
        elif k in spans and type(a[k]) in (int, float) and type(b[k]) in (int, float):
            total += abs(a[k] - b[k]) / spans[k]
        else:
            total += int(digest(a[k]) != digest(b[k]))
    return total / len(keys)


@dataclass(frozen=True, slots=True)
class Exploration:
    """Lifetime upper limits on automatic probes within the existing grant."""

    reserve: float
    max_probes: int
    coverage_goal: float = 0.90

    def __post_init__(self) -> None:
        _number("reserve", self.reserve)
        _number("max_probes", self.max_probes, count=True)
        _number("coverage_goal", self.coverage_goal)
        if not self.reserve or not self.max_probes or not 0 < self.coverage_goal <= 1:
            raise ValueError("positive probe limits and a coverage goal in (0,1] required")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Exploration:
        if not isinstance(data, Mapping) or set(data) - {"reserve", "max_probes", "coverage_goal"}:
            raise ValueError("invalid exploration settings")
        return cls(**data)

    def to_dict(self) -> Report:
        return asdict(self)

    @accounting
    def usage(self, rounds: Records) -> Report:
        """Rebuild lifetime debit from settled receipts, including failed probes."""
        costs = [
            _amount(row.get("probe_cost", row.get("cost")))
            for row in rounds
            if row.get("strategy") == "probe"
        ]
        spent = sum((cost for cost in costs if cost is not None), Decimal(0))
        known = None not in costs
        return {
            "reserve": self.reserve,
            "max_probes": self.max_probes,
            "probes": len(costs),
            "spent": float(spent) if known else None,
            "remaining": max(0.0, float(Decimal(str(self.reserve)) - spent)) if known else 0.0,
            "remaining_probes": max(0, self.max_probes - len(costs)),
        }

    def coverage(self, rounds: Records, *, space_size: int | None = None) -> Report:
        """Count observed configurations. A changing offer menu is no denominator."""
        if space_size is not None:
            _number("space_size", space_size, count=True)
        observed = [
            r for r in rounds if not r.get("failed") and not r.get("search", {}).get("error")
        ]
        tested = _configs(observed)
        if space_size is not None and len(tested) > space_size:
            raise ValueError("tested configurations exceed the declared search space")
        dimensions: dict[str, set[str]] = {}
        for config in tested.values():
            for key, value in config.items():
                dimensions.setdefault(key, set()).add(digest(value))
        return {
            "tested": len(tested),
            "attempted": len(_configs(rounds)),
            "size": space_size,
            "fraction": len(tested) / space_size if space_size else None,
            "methods": sorted({_label(r.get("method", "default")) for r in observed}),
            "dimensions": {k: len(v) for k, v in sorted(dimensions.items())},
        }

    @accounting
    def plan(
        self,
        rounds: Records,
        options: Records,
        eligible: list[int],
        *,
        available: float | None,
        prediction: Report,
        plateau: Report,
        usage: Report,
        coverage: Report,
        after_review: int,
    ) -> tuple[Report, str, int | None]:
        """Return one auditable choice after the controller and value gates."""
        evidence: list[str] = []
        report: Report = dict(
            usage,
            coverage=coverage,
            patience=0,
            evidence=evidence,
            selected=None,
            held=0.0,
            status="blocked",
        )
        low = plateau["status"] == "low"

        def ordinary(choices: list[int]) -> tuple[Report, str, int | None]:
            if low:
                return report, "diminishing_returns", None
            if not choices:
                report["status"] = "exhausted"
                return report, "exploration_exhausted", None
            if not after_review:
                report["held"] = float(budget)
            return report, "continue", choices[0]

        if available is None or usage["spent"] is None:
            report["status"] = "unreconciled"
            return report, "insufficient_information", None
        left = Decimal(str(usage["remaining"]))
        room = Decimal(str(available))
        budget = min(left, room)
        if after_review:
            report["status"] = "user_authorized"
            return ordinary(eligible)
        if (
            not left
            or not usage["remaining_probes"]
            or usage["probes"]
            and all(quote(options[i]) > left for i in eligible)
        ):
            report["status"] = "exhausted"
            return report, "exploration_exhausted", None
        # An empty probe menu does not reassign its earmark to ordinary work.
        # The same limit applies when a physical bound or coverage ends probing.
        safe = [i for i in eligible if quote(options[i]) <= room - budget]
        seen = _configs(rounds)
        candidates = _configs([options[i] for i in eligible if quote(options[i]) <= budget])
        spans = _ranges([*seen.values(), *candidates.values()])
        offers: dict[str, Report] = {}
        for index in eligible:
            config = options[index].get("config")
            root = digest(config)
            price = quote(options[index])
            if root not in candidates or root in seen or price > budget:
                continue
            if root in offers and offers[root]["price"] <= price:
                continue
            method = _label(options[index].get("method", "default"))
            distance = min(
                (_distance(candidates[root], prior, spans) for prior in seen.values()), default=1.0
            )
            offers[root] = dict(
                index=index,
                price=price,
                method=method,
                config_root=root,
                distance=distance,
                novel=method not in coverage["methods"],
            )
        if not offers:
            report["status"] = "no_candidate"
            return ordinary(safe)

        minimum = plateau["minimum"]
        if (
            prediction["bound"] is not None
            and rounds
            and rounds[-1].get("uncertainty", 0) is not None
            and prediction["bound"] - rounds[-1]["gain"] + rounds[-1].get("uncertainty", 0)
            < minimum
        ):
            report["status"] = "physical_limit"
            return ordinary(safe)
        delayed = prediction["delayed"]
        fraction = coverage["fraction"]
        if fraction is None:
            evidence.append("unknown_extent")
        elif fraction < self.coverage_goal:
            evidence.append("undercovered")
        if delayed["recoveries"]:
            evidence.append("delayed_recovery")
        if plateau["status"] in ("uncertain", "stagnation"):
            evidence.append("uncertain_returns")
        high = bool(evidence)
        if any(o["novel"] for o in offers.values()):
            evidence.append("new_method")
        if any(o["distance"] >= 0.25 for o in offers.values()):
            evidence.append("distant_candidate")
        patience = self.max_probes if high else int(bool(evidence))
        report["patience"] = patience
        previous = 0
        for row in reversed(rounds):
            if row.get("strategy") != "probe":
                break
            previous += 1
        if previous and len(rounds) > 1 and rounds[-1]["gain"] - rounds[-2]["gain"] >= minimum:
            previous = 0
        if not patience or previous >= patience:
            report["status"] = "checks_complete"
            return ordinary(safe)

        # Hold the reserve inside existing approval. Prefer ordinary candidates
        # that leave it intact. When only protected money fits, use probe rules.
        if safe and not low and not previous:
            report["status"] = "protected"
            return ordinary(safe)

        # Keep the largest affordable number of distinct tests before maximizing
        # distance. An expensive far point cannot consume a whole sequence of
        # affordable probes when more evidence is required.
        limit = min(usage["remaining_probes"], patience - previous)
        ordered = sorted(offers.values(), key=lambda o: o["price"])
        keep = 0
        total = Decimal(0)
        for option in ordered[:limit]:
            if total + option["price"] > budget:
                break
            total += option["price"]
            keep += 1
        threshold = budget - sum(o["price"] for o in ordered[: keep - 1])
        choice = min(
            (o for o in ordered if o["price"] <= threshold),
            key=lambda o: (-o["distance"], not o["novel"], o["price"], o["config_root"]),
        )
        selected = {k: choice[k] for k in ("method", "distance", "config_root")}
        selected.update(
            quote=float(choice["price"]), strategy="new_method" if choice["novel"] else "maximin"
        )
        evidence.append("low_returns" if low else "followup" if previous else "reserve_reached")
        report.update(status="probing", selected=selected)
        return report, "probe", choice["index"]
