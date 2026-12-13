"""Metered text inference and a development-only search projection."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..identity import FrozenMap, canonical_json

if TYPE_CHECKING:
    from ..resources import Ledger
    from ..search import Proposal, SearchContext

type Messages = tuple[FrozenMap, ...]


@dataclass(frozen=True, slots=True)
class Reply:
    text: str
    tokens: int | None = None
    cost_usd: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not 0 < len(self.text.encode()) <= 2 * 1024 * 1024:
            raise ValueError("response size outside limits")
        if self.tokens is not None and (type(self.tokens) is not int or self.tokens < 0):
            raise ValueError("invalid tokens")
        if self.cost_usd is not None and (
            type(self.cost_usd) not in (int, float)
            or not math.isfinite(self.cost_usd)
            or self.cost_usd < 0
        ):
            raise ValueError("invalid cost")


@dataclass(frozen=True, slots=True)
class Model:
    """One request per callback. Host must enforce the declared per-call maxima.

    Provider retries or nested invocations must use their own metered calls.
    Unreported consumption against a cap is charged at the declared maximum.
    """

    model_id: str
    generate: Callable[[Messages], Reply]
    max_tokens: int | None = None
    max_cost_usd: float | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.model_id, str)
            or not self.model_id.strip()
            or self.model_id.strip() != self.model_id
            or not callable(self.generate)
        ):
            raise ValueError("expected an identified model")
        Reply("limits", self.max_tokens, self.max_cost_usd)

    def complete(
        self,
        messages: list[dict[str, Any]],
        ledger: Ledger,
        *,
        before_send: Callable[[], None] | None = None,
    ) -> Reply:
        from ..resources import BudgetExceeded

        if (ledger.remaining_tokens is not None and self.max_tokens is None) or (
            ledger.remaining_cost_usd is not None and self.max_cost_usd is None
        ):
            raise BudgetExceeded("model needs per-call upper bounds under an active cap")
        maximum = {"tokens": self.max_tokens, "cost_usd": self.max_cost_usd}
        envelope = tuple(FrozenMap(msg) for msg in messages)
        bounds = {key: limit for key, limit in maximum.items() if limit is not None}
        with ledger.reserve(model_calls=1, **bounds) as reservation:
            if before_send is not None:
                try:
                    before_send()
                except BaseException:
                    reservation.settle()
                    raise
            reply = self.generate(envelope)
            if not isinstance(reply, Reply):
                raise TypeError("model must return Reply")
            actual = {"tokens": reply.tokens, "cost_usd": reply.cost_usd}
            reserved = {
                k: (limit if actual[k] is None else actual[k]) for k, limit in bounds.items()
            }
            reservation.settle(model_calls=1, **reserved)
        if self.max_tokens is None or self.max_cost_usd is None:
            # Meter other reported consumption when the caller imposed no cap.
            ledger.charge(
                tokens=(reply.tokens or 0) if self.max_tokens is None else 0,
                cost_usd=(reply.cost_usd or 0) if self.max_cost_usd is None else 0,
            )
        ledger.check()
        return reply


def search_prompt(context: SearchContext) -> str:
    """Expose only observations on the development cohort."""
    return canonical_json(
        {
            "goal": "Maximize scores. Submit a fresh configuration or abstain with null.",
            "format": {
                "config": "mapping",
                "dimensions": "optional new dimensions in the supplied format",
            },
            "space": context.space.to_dict(),
            "history": [{"config": t.config, "scores": t.scores} for t in context.trials],
            "excluded": context.excluded,
            "seed": context.seed,
        }
    )


def search_proposal(
    result: Any, context: SearchContext, provenance: Mapping[str, Any]
) -> Proposal | None:
    from ..search import Proposal, Space

    if result is None:
        return None
    if not isinstance(result, Mapping) or not isinstance(result.get("config"), Mapping):
        raise ValueError("expected a search proposal")
    dimensions = dict(Space.from_dict(result["dimensions"])) if result.get("dimensions") else {}
    return Proposal(
        context.space.extend(dimensions).validate(result["config"]),
        dimensions,
        FrozenMap(provenance),
    )
