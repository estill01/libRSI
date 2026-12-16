"""Narrow bindings between host-selected advice and existing reasoning protocols."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from typing import Any

from ..identity import FrozenMap
from ..reasoning import REASONING_KINDS, ReasoningBackend, ReasoningRequest, ReasoningResult
from ..records import RecordRef
from ..resources import Budget, Ledger
from .contracts import Question, Reply, Transport, _name, _names, adapter
from .dispatch import Advisor, Consultation, Response

__all__ = ["AdvisoryBackend", "reasoning_transport"]

type Sink = Callable[[Consultation], None]
type Projection = Callable[[ReasoningRequest], Mapping[str, Any]]
_OBSERVING: ContextVar[tuple[object, str, Sink] | None] = ContextVar(
    "observed_intelligence_call", default=None
)


class AdvisoryBackend:
    """A normal ReasoningBackend with a deliberate projection at the point of use.

    The host chooses the context used for selection and separately chooses
    what can leave its boundary. Each native request is one operation. Bind
    a persistent CallBook to retain this guarantee across restarts.
    """

    def __init__(
        self,
        advisor: Advisor,
        *,
        context: Mapping[str, Any] | Projection,
        project: Projection,
        required: str | None = None,
        on_receipt: Sink | None = None,
    ) -> None:
        if not isinstance(advisor, Advisor) or not callable(project):
            raise TypeError("supply an advisor and a projection")
        if not isinstance(context, Mapping) and not callable(context):
            raise TypeError("supply owner features or a function producing them")
        if on_receipt is not None and not callable(on_receipt):
            raise TypeError("a receipt observer must be callable")
        self.advisor = advisor
        self.ledger = advisor.ledger
        self._required = required
        self._context = context if callable(context) else FrozenMap(context)
        self._project = project
        self._observer = on_receipt

    @contextmanager
    def _capture_intelligence(self, request: ReasoningRequest, sink: Sink) -> Iterator[None]:
        token = _OBSERVING.set((self, request.root, sink))
        try:
            yield
        finally:
            _OBSERVING.reset(token)

    def advise(self, request: ReasoningRequest) -> Response:
        """Return the owner's exact receipt even if no answer is usable."""
        if not isinstance(request, ReasoningRequest):
            raise TypeError("supply an existing reasoning request")
        features = self._context(request) if callable(self._context) else self._context
        response = self.advisor._consult(
            request.kind,
            self._project(request),
            operation_id=request.root,
            context=features,
            required=self._required,
            check=None,
            expected=None,
            account=self.ledger.child(request.root),
        )
        observer = _OBSERVING.get()
        if observer is not None and observer[0] is self and observer[1] == request.root:
            _OBSERVING.set(None)
            observer[2](response.receipt)
        if self._observer is not None:
            self._observer(response.receipt)
        return response

    def respond(self, request: ReasoningRequest) -> ReasoningResult:
        """Only the native caller may turn a proposal into an experiment."""
        response = self.advise(request)
        return ReasoningResult.propose(request=request, content=response.read())


def reasoning_transport(
    build: Callable[[Ledger], ReasoningBackend],
    *,
    contract: str,
    sources: tuple[str, ...],
    instructions: Mapping[str, str],
    fields: tuple[str, ...],
    clock: Callable[[], float] = time.time,
) -> Transport:
    """Serve a native backend on a *new* request built from approved fields only.

    This in-process binding is for a trusted caller. An independent service
    must authenticate, authorize, limit and deduplicate calls itself. The
    issued ledger is a per-question meter, never the caller's parent account.
    Attach a model session to that ledger. Reuse its provider settings.
    """
    _name(contract)
    names, inputs = _names(sources), _names(fields)
    tasks = FrozenMap(instructions)
    if not names or not tasks or not tasks.keys() <= REASONING_KINDS or not callable(build):
        raise ValueError("supply a backend and supported reasoning instructions")
    if any(type(value) is not str or not value.strip() for value in tasks.values()):
        raise ValueError("use explicit instructions for each supported stage")

    def handle(question: Question) -> Reply:
        if (
            question.contract != contract
            or question.sources != names
            or question.stage not in tasks
            or question.fields.keys() != set(inputs)
        ):
            raise PermissionError("question does not match this service")
        remaining = question.expires_at - clock()
        if remaining <= 0:
            raise PermissionError("expired question")
        ceilings = question.maximum
        meter = Ledger(
            Budget(
                evaluations=int(ceilings.get("evaluations", 0)),
                compute_units=ceilings.get("compute_units", 0),
                max_cost_usd=ceilings["cost_usd"],
                model_calls=int(ceilings.get("model_calls", 0)),
                tokens=int(ceilings.get("tokens", 0)),
                seconds=remaining,
            )
        )
        inputs_ref = (RecordRef("intelligence_question", question.root),)
        scoped = ReasoningRequest(
            request_id=question.operation,
            kind=question.stage,
            instruction=tasks[question.stage],
            context=question.fields,
            input_refs=inputs_ref,
            lineage=inputs_ref,
        )
        backend = build(meter)
        meter.check()
        result = backend.respond(scoped)
        if not isinstance(result, ReasoningResult) or result.request.root != scoped.root:
            raise ValueError("backend result does not answer this question")
        used = meter.usage
        exact = meter.checkpoint()["body"]["nodes"][0]["usage"]
        if any(Decimal(exact[key]) != Decimal(str(used[key])) for key in ceilings):
            raise ValueError("reconcile a bill that cannot be represented exactly")
        if any(
            used[key]
            for key in ("model_calls", "tokens", "evaluations", "compute_units")
            if key not in ceilings
        ):
            raise ValueError("unregistered charge")
        return Reply(
            request_root=question.root,
            status="answered",
            content=result.content,
            actual={k: used[k] for k in ceilings},
            expires_at=question.expires_at,
        )

    return adapter(handle)
