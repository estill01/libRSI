# Use another reasoner inside the current workflow

`AdvisoryBackend` works wherever a host takes a [ReasoningBackend](providers.md).
It leaves the application’s task, candidate validation, experimental design
constraints and independent review in place. Either side can be implemented
by a separate application using the [wire contract](intelligence-contracts.md).

## Run both sides locally

This small example uses a deterministic reasoner. The original task contains
a private observation. The service sees two counts, its own instruction
and a reference to the projected question. The reply is validated against
the original request before it becomes a proposal.

```python
from librsi.identity import digest
from librsi.intelligence.adapters import AdvisoryBackend, reasoning_transport
from librsi.intelligence.dispatch import Advisor, Consent, Route
from librsi.intelligence.selection import Offer
from librsi.reasoning import ReasoningRequest, ReasoningResult
from librsi.records import Observation
from librsi.resources import Budget, Ledger


class Reviewer:
    def __init__(self, meter):
        self.meter = meter

    def respond(self, request):
        self.meter.charge(compute_units=1)
        before, after = request.context["counts"]
        return ReasoningResult.propose(request=request, content={
            "summary": f"Queue depth changed by {after - before}.",
            "observations": [f"{before} then {after} items"],
            "open_questions": ["Did arrival rates change?"],
        })


sources = ("depth-review/v1",)
send = reasoning_transport(
    Reviewer, sources=sources, contract="counts/v1", fields=("counts",),
    instructions={"reflection": "Compare these two queue depths."},
)
route = Route(
    offer=Offer("review", "local", sources, 1, 0),
    send=send, stages=("reflection",), contract="counts/v1",
    terms=digest("no fee"), fields=("counts",), external=False,
    expires_at=2_000_000_000, limits={"compute_units": 1},
)
grant = Consent(route.root, "owner-1", route.expires_at, ("observe", "consult"))
advisor = Advisor(
    [route], ledger=Ledger(Budget(compute_units=1)),
    authorize=lambda r, s: grant if r.root == grant.route_root else None,
)
receipts = []
proposer = AdvisoryBackend(
    advisor, context={"queue": "ingress"}, on_receipt=receipts.append,
    project=lambda task: {"counts": task.context["depths"]},
)
sample = Observation(kind="queue", value={"depths": [23, 12], "operator": "local"})
task = ReasoningRequest(
    request_id="run-1", kind="reflection", instruction="Review queue progress",
    input_refs=(sample.ref,), lineage=(sample.ref,), context=sample.value,
)
answer = proposer.respond(task)
assert answer.request == task and answer.content["summary"] == "Queue depth changed by -11."
assert receipts[0].actual["compute_units"] == 1
assert advisor.ledger.usage["compute_units"] == 1
```

Use a [persistent book](intelligence.md#survive-interruption) if a native
request must remain single-use after restart. `advise(request)` gives the
owner a response and receipt including a possible abstention. `respond`
calls it once and requires a usable proposal. Choose one entry point.
Request another investigation with a new ID only when independently
authorized. A required provider remaining unavailable should pause work.

## Connect an application

| Where the application needs help | Existing entry point |
| --- | --- |
| Intake, goals and problem structure | Use the backend for intake routing, goal operationalization and problem decomposition. Validate every goal against host capabilities. |
| Hypotheses and revisions | Supply the backend as the proposer to [AdaptiveLoop](adaptive-operation.md). Project only authorized development feedback. Keep assessment cases out of the request. |
| Designs, interventions and interpretation | Use structured experiment design, intervention generation, reflection, explanation or approach revision. Validate proposed configurations and measure the winner independently. |
| Missing premises or discrimination between explanations | Use [conditional review and contrasting tests](intelligence-understanding.md). A proposal by itself cannot eliminate a candidate. |
| Other specialist steps | Use [a consultation](intelligence.md) with an explicit contract, for example `causal-investigation`, `strategy-selection` or `recursive-improvement`. Require a local validator and a governed [policy comparison](intelligence-selection.md). |

To use configured models on the answering side, pass a function that builds
a [Connections session](observatory-models.md) with the supplied meter and
an authorized revision and role. Bound the calls, tokens, fee and compute
units on the route. A session must charge this meter, never the caller's
ledger. The transport reports the resulting usage once. If an exception
prevents a trustworthy bill or the wire numbers cannot express the total
exactly, the caller retains its reservation pending reconciliation.

This binding trusts the application that constructs it. A service across
a network needs its own authentication, permissions, transport deadline,
resource enforcement and duplicate detection. Avoid copying the host's
original task, private prompts, raw measurements or control objects into
the projection. [Inspect the consultation in Observatory](observatory-intelligence.md).
