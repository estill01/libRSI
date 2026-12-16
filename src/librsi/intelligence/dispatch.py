"""Consult selected sources without transferring control of the investigation."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from threading import RLock
from typing import TYPE_CHECKING, Any

from ..discovery.records import label, number
from ..identity import FrozenMap, digest
from ..reasoning import REASONING_KINDS
from ..resources import BudgetExceeded, Cancelled, Ledger
from ..resources.allocation import _price
from ._assessment import Consultation, LocalAssessment
from ._book import CallBook
from .contracts import (
    STAGES,
    Question,
    Reply,
    Transport,
    _expiry,
    _meters,
    _name,
    _names,
    _payload,
    _pin,
)
from .selection import _APPRAISAL_ONLY, _KINDS, Offer, PolicyBinding, Selection, choose

if TYPE_CHECKING:
    from ..discovery.learning import ResearchMemory
    from .understanding import Understanding

__all__ = [
    "STAGES",
    "Advisor",
    "CallBook",
    "Consent",
    "Consultation",
    "LocalAssessment",
    "Response",
    "Route",
]

_RIGHTS = frozenset(
    {
        "observe",
        "consult",
        "disclose",
        "spend",
        "experiment",
        "commission",
        "contribute",
        "train",
        "license",
        "purchase",
        "deploy",
    }
)

type Check = Callable[[Mapping[str, Any]], bool]


@dataclass(frozen=True, slots=True, kw_only=True)
class Route:
    """Owner registration for one exact source combination, contract and tariff."""

    offer: Offer
    send: Transport | None = field(repr=False)
    contract: str
    stages: tuple[str, ...]
    fields: tuple[str, ...]
    terms: str
    expires_at: int
    external: bool = True
    limits: Mapping[str, int | float] = field(default_factory=FrozenMap)
    requires: tuple[str, ...] = ()
    components: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if type(self.offer) is not Offer or (self.send is not None and not callable(self.send)):
            raise TypeError("supply a local offer and a trusted transport")
        if self.offer.kind in _APPRAISAL_ONLY:
            raise ValueError("this participation decision is for appraisal only")
        _pin(self.terms)
        _name(self.contract)
        _expiry(self.expires_at)
        for attr in ("fields", "stages", "requires"):
            object.__setattr__(self, attr, _names(getattr(self, attr)))
        if not self.stages or not set(self.stages) <= STAGES or type(self.external) is not bool:
            raise ValueError("specify advisory stages and a disclosure boundary")
        if not set(self.requires) <= _RIGHTS - {"deploy"}:
            raise ValueError("an advisory call cannot authorize deployment")
        if not isinstance(self.limits, Mapping) or "cost_usd" in self.limits:
            raise ValueError("the offer alone sets the fee")
        _meters({"cost_usd": self.offer.cost, **self.limits})
        if self.offer.kind == "combined":
            if (
                type(self.components) not in (tuple, list)
                or len(self.components) != len(self.offer.sources)
                or len(self.components) < 2
                or not set(self.components) <= _KINDS - {"combined"}
            ):
                raise ValueError("declare the kind of every component of a combined route")
            object.__setattr__(self, "components", tuple(self.components))
        elif self.components != ():
            raise ValueError("only combined routes declare components")
        if "model" in self.kinds and not all(
            self.limits.get(k, 0) > 0 for k in ("model_calls", "tokens")
        ):
            raise ValueError("model routes require positive call and token limits")
        object.__setattr__(self, "limits", FrozenMap(self.limits))

    @property
    def kinds(self) -> tuple[str, ...]:
        return self.components or (self.offer.kind,)

    @property
    def maximum(self) -> FrozenMap:
        return FrozenMap({"cost_usd": self.offer.cost, **self.limits})

    @property
    def root(self) -> str:
        return digest(
            [
                "librsi.intelligence.route/v1",
                self.offer.root,
                self.contract,
                self.stages,
                self.fields,
                self.terms,
                self.expires_at,
                self.external,
                self.limits,
                self.requires,
                self.components,
            ]
        )

    def permissions(self, stage: str) -> frozenset[str]:
        required = {"consult", *self.requires}
        if self.fields:
            required.add("observe")
        if self.external:
            required.add("disclose")
        if self.offer.cost:
            required.add("spend")
        if "license" in self.kinds:
            required.add("license")
            if self.offer.cost:
                required.add("purchase")
        if "research" in self.kinds or stage == "research":
            required.update(("commission", "experiment"))
        if "experiment" in self.kinds or stage == "replication":
            required.add("experiment")
        if stage == "contribution":
            required.update(("disclose", "contribute"))
        return frozenset(required)


@dataclass(frozen=True, slots=True)
class Consent:
    """An owner grant, never read from an offer, a provider or its response."""

    route_root: str
    revision: str
    expires_at: int
    permissions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _pin(self.route_root)
        _name(self.revision)
        _expiry(self.expires_at)
        object.__setattr__(self, "permissions", tuple(sorted(_names(self.permissions))))
        if not set(self.permissions) <= _RIGHTS:
            raise ValueError("unknown permission")

    @property
    def root(self) -> str:
        return digest(
            [
                "librsi.intelligence.consent/v1",
                self.route_root,
                self.revision,
                self.expires_at,
                self.permissions,
            ]
        )


@dataclass(frozen=True, slots=True)
class Response:
    """A receipt is historical. Recheck access on each use of the private content."""

    receipt: Consultation
    _read: Callable[[], FrozenMap] | None = field(default=None, repr=False, compare=False)
    _training: bool = field(default=False, repr=False)

    def read(self) -> FrozenMap:
        if not self.receipt.used or self._read is None:
            raise PermissionError("no usable answer")
        return self._read()

    def assess(
        self,
        *,
        disposition: str,
        benefit: float | None,
        cost: float | None,
        uncertainty: float | None,
        measured: bool,
        comparison_root: str | None = None,
        review: Understanding | None = None,
    ) -> LocalAssessment:
        """Bind the caller's local verdict to the exact evidence without deploying."""
        if disposition == "accepted":
            self.read()
        result = LocalAssessment(
            selection_root=self.receipt.selection.root,
            consultation_root=self.receipt.root,
            review_root=review.root if review is not None else None,
            comparison_root=comparison_root,
            disposition=disposition,
            benefit=benefit,
            cost=cost,
            uncertainty=uncertainty,
            measured=measured,
        )
        result.validate(self.receipt.selection, receipt=self.receipt, review=review)
        return result

    def record_development(
        self,
        memory: ResearchMemory,
        assessment: LocalAssessment,
        *,
        run_id: str,
        lineage: tuple[str, ...],
        review: Understanding | None = None,
    ) -> str:
        """Record an observed pair with explicit training permission, never a forecast."""
        if not self._training:
            raise PermissionError("training was not authorized")
        plan = self.receipt.selection
        assessment.validate(plan, receipt=self.receipt, review=review)
        if (
            not lineage
            or not assessment.measured
            or assessment.benefit is None
            or assessment.cost is None
            or assessment.uncertainty is None
            or assessment.comparison_root is None
        ):
            raise ValueError("a complete measured development comparison and ancestry are required")
        # Preserve a genuine negative return. A profitable but disallowed
        # action cannot teach the policy to prefer that action.
        usable = (
            assessment.disposition == "accepted"
            or (
                assessment.disposition == "rejected"
                and _price(assessment.benefit) <= _price(assessment.cost)
            )
        ) and (review is None or (review.verdict == "supported" and not review.omissions))
        episode = plan.episode(
            run_id=self.receipt.operation,
            before=0 if usable else None,
            after=assessment.benefit if usable else None,
            failure=None if usable else "unusable",
            cost=assessment.cost,
            elapsed=self.receipt.elapsed,
            uncertainty=assessment.uncertainty,
            lineage=tuple(
                dict.fromkeys(
                    (
                        label(run_id),
                        *lineage,
                        assessment.comparison_root,
                        self.receipt.root,
                        assessment.root,
                        *((review.root,) if review is not None else ()),
                    )
                )
            ),
        )
        self.read()
        return memory.record(episode)


@contextmanager
def _protect(account: Ledger, amount: float) -> Iterator[None]:
    """Do not buy an answer if verification and implementation are already unfunded."""
    if not amount:
        yield
        return
    with account.reserve(cost_usd=amount) as downstream:
        try:
            yield
        finally:
            # The host must authorize the actual follow-up separately.
            downstream.settle(cost_usd=0)


class Advisor:
    """A host's optional source menu. No global provider or implicit remote fallback."""

    def __init__(
        self,
        routes: Sequence[Route],
        *,
        ledger: Ledger,
        authorize: Callable[[Route, str], Consent | None],
        book: CallBook | None = None,
        policy: PolicyBinding | None = None,
        delay_price: float = 0,
        margin: float = 0,
        max_delay: float | None = None,
        clock: Callable[[], float] = time.time,
    ):
        self.routes = tuple(routes)
        if len(self.routes) > 64 or any(type(route) is not Route for route in self.routes):
            raise ValueError("provide at most 64 registered routes")
        if len({r.offer.name for r in self.routes}) != len(self.routes):
            raise ValueError("give each route a distinct name")
        if not isinstance(ledger, Ledger) or not callable(authorize) or not callable(clock):
            raise TypeError("supply a local ledger, authorization function and clock")
        self.ledger = ledger
        self.authorize = authorize
        self.book = (
            book
            if book is not None
            else CallBook(profile="local", limit_usd=ledger.remaining_cost_usd or 0)
        )
        self.policy = policy
        self.delay_price = delay_price
        self.margin = margin
        self.max_delay = max_delay
        self.clock = clock

    def _consent(self, route: Route, stage: str) -> Consent | None:
        try:
            consent = self.authorize(route, stage)
        except Exception:
            return None
        if (
            type(consent) is Consent
            and consent.route_root == route.root
            and route.permissions(stage) <= set(consent.permissions)
        ):
            return consent
        return None

    def research_context(self, stage: str, context: Mapping[str, Any]) -> FrozenMap:
        """Pin the purpose and source interfaces while allowing quotes and inputs to vary."""
        if stage not in STAGES or {"advisory_stage", "advisory_scope"}.intersection(context):
            raise ValueError("invalid stage or reserved advisory feature")
        scope = {
            r.offer.name: (r.contract, r.kinds, r.fields, r.external, r.requires)
            for r in self.routes
            if stage in r.stages
        }
        return FrozenMap({**context, "advisory_stage": stage, "advisory_scope": digest(scope)})

    def _select(
        self,
        stage: str,
        data: FrozenMap,
        context: Mapping[str, Any],
        required: str | None,
        account: Ledger,
        now: float,
    ) -> tuple[Selection, dict[str, tuple[Route, Consent]]]:
        if stage not in STAGES:
            raise ValueError("unsupported intelligence stage")
        features = self.research_context(stage, context)
        grants: dict[str, tuple[Route, Consent]] = {}
        offers = []
        cash = self.book.remaining_usd
        remaining = account.remaining_cost_usd
        for route in self.routes:
            offer = route.offer
            reasons = list(offer.blocked)
            if required is not None and offer.name != required:
                reasons.append("different-source")
            if stage not in route.stages or not set(route.fields) <= data.keys():
                reasons.append("outside-contract")
            if route.send is None or now >= route.expires_at:
                reasons.append("unavailable")
            if _price(offer.cost) > _price(cash):
                reasons.append("period-limit")
            if any(
                (n := getattr(account, "remaining_" + name)) is not None
                and _price(value) > _price(n)
                for name, value in route.limits.items()
            ):
                reasons.append("resource-limit")
            if not reasons:
                grant = self._consent(route, stage)
                if grant is None or now >= grant.expires_at:
                    reasons.append("not-permitted")
                else:
                    grants[offer.name] = (route, grant)
            offers.append(replace(offer, blocked=tuple(dict.fromkeys(reasons))))
        # The book caps acquisition fees. The ledger caps the full prospective outlay.
        return choose(
            offers,
            available=remaining if remaining is not None else cash,
            context=features,
            # Bind a preview to exact projections, grants and terms. This
            # commitment must never become a learning feature.
            binding=digest(
                [
                    "librsi.intelligence.preview/v1",
                    self.book.profile,
                    required,
                    {
                        name: (route.root, grant.root, {k: data[k] for k in route.fields})
                        for name, (route, grant) in grants.items()
                    },
                ]
            ),
            margin=self.margin,
            delay_price=self.delay_price,
            max_delay=self.max_delay,
            policy=self.policy,
        ), grants

    def preview(
        self,
        stage: str,
        fields: Mapping[str, Any],
        *,
        context: Mapping[str, Any],
        required: str | None = None,
    ) -> Selection:
        """Read owner permission and economics without sending a question or holding funds."""
        self.ledger.check()
        result, _ = self._select(
            stage,
            _payload(fields),
            context,
            required,
            self.ledger,
            number(self.clock(), positive=True),
        )
        return result

    def consult(
        self,
        stage: str,
        fields: Mapping[str, Any],
        *,
        operation_id: str,
        context: Mapping[str, Any],
        required: str | None = None,
        check: Check | None = None,
        expected: str | None = None,
    ) -> Response:
        """Select once. An admitted operation cannot be dispatched twice."""
        return self._consult(
            stage,
            fields,
            operation_id=operation_id,
            context=context,
            required=required,
            check=check,
            expected=expected,
            account=self.ledger,
        )

    def _consult(
        self,
        stage: str,
        fields: Mapping[str, Any],
        *,
        operation_id: str,
        context: Mapping[str, Any],
        required: str | None,
        check: Check | None,
        expected: str | None,
        account: Ledger,
    ) -> Response:
        if stage not in REASONING_KINDS and not callable(check):
            raise ValueError("configure local validation before consulting a source")
        begun = time.monotonic()
        now = number(self.clock(), positive=True)
        data = _payload(fields)
        operation = digest(
            ["librsi.intelligence.operation/v1", self.book.profile, label(operation_id)]
        )
        selection, grants = self._select(stage, data, context, required, account, now)
        if expected is not None and selection.root != _pin(expected):
            raise ValueError("preview or availability changed")
        if selection.choice is None:
            return Response(
                Consultation(
                    selection=selection,
                    stage=stage,
                    status="held",
                    operation=operation,
                    dispatched=False,
                    maximum={"cost_usd": 0},
                    actual={"cost_usd": 0},
                    elapsed=0,
                    grant_root=None,
                    request_root=None,
                    answer_root=None,
                )
            )
        route, grant = grants[selection.choice]
        question = Question(
            stage=stage,
            contract=route.contract,
            operation=operation,
            sources=route.offer.sources,
            terms=route.terms,
            maximum=route.maximum,
            expires_at=min(grant.expires_at, route.expires_at),
            fields={key: data[key] for key in route.fields},
        )
        raw = question.encode()
        last = now

        def barrier(expiry: int) -> str | None:
            nonlocal last
            current = self._consent(route, stage)
            if current != grant:
                return "revoked"
            if selection.policy["status"] == "advised":
                try:
                    Selection.verify(
                        selection.to_dict(), expected=selection.root, policy=self.policy
                    )
                except Exception:
                    return "revoked"
            try:
                account.check()
                at = number(self.clock(), positive=True)
            except BudgetExceeded:
                return "cancelled"
            except Exception:
                return "unavailable"
            if at < last or at >= expiry:
                return "expired"
            last = at
            return None

        zero = {k: 0 for k in question.maximum}
        sent = False
        invoice: Mapping[str, int | float] | None = zero
        answer: Reply | None = None
        admitted = False
        status = "denied"

        def finish() -> Consultation:
            return Consultation(
                selection=selection,
                stage=stage,
                status=status,
                operation=operation,
                request_root=question.root,
                grant_root=grant.root,
                answer_root=answer.root if answer else None,
                maximum=question.maximum,
                actual=invoice,
                elapsed=time.monotonic() - begun,
                dispatched=sent,
            )

        try:
            with (
                _protect(account, route.offer.verification),
                _protect(account, route.offer.implementation),
                account.reserve(**route.maximum) as hold,
            ):
                try:
                    self.book._admit(question, selection.root, grant.root)
                except BaseException:
                    # The shared admission transaction precedes all provider work.
                    # A replay, budget race or storage failure incurred no new bill.
                    hold.settle(**zero)
                    raise
                admitted = True
                status = barrier(question.expires_at) or ""
                if (
                    not status
                    and self.max_delay is not None
                    and time.monotonic() - begun >= self.max_delay
                ):
                    status = "expired"
                if status:
                    hold.settle(**zero)
                else:
                    assert route.send is not None
                    sent = True
                    invoice = None
                    try:
                        result = Reply.from_json(route.send(raw))
                        result.bind(question)
                    except Exception:
                        # No valid invoice. Preserve the existing full reservation.
                        status = "uncertain"
                    else:
                        answer = result
                        invoice = result.actual
                        hold.settle(**invoice)
                        status = barrier(min(question.expires_at, result.expires_at)) or ""
                        if not status:
                            try:
                                result.validate(question, check=check)
                            except Exception:
                                status = "invalid"
                            else:
                                status = (
                                    barrier(min(question.expires_at, result.expires_at))
                                    or result.status
                                )
                                if (
                                    self.max_delay is not None
                                    and time.monotonic() - begun > self.max_delay
                                ):
                                    status = "expired"
        except Cancelled:
            status = "cancelled"
        except BudgetExceeded:
            status = "overrun" if sent else "held"
        receipt = finish()
        if admitted:
            self.book._finish(receipt)
        if not receipt.used:
            return Response(receipt)
        assert answer is not None

        access = RLock()
        withdrawn = False

        def read() -> FrozenMap:
            nonlocal withdrawn
            assert answer is not None
            with access:
                if withdrawn or barrier(answer.expires_at):
                    withdrawn = True
                    raise PermissionError("advice no longer available")
                return FrozenMap(answer.content)

        return Response(receipt, read, "train" in grant.permissions)
