# Choose an interface for an agent

For a new workflow with typed actions, start with `librsi.service.LibRSIService`. To inspect work that an application already records, use `librsi.observatory.service.Service` with a `Native` reader. These services can inspect the same investigation. They have different identifiers, data exposure and authority.

## Match the client to the work

| Client and entry point | Permitted work | Authority, evidence and limits |
| --- | --- | --- |
| Embedded application using [AdaptiveLoop](learning.md) | Score ordinary tasks and explicitly request learning or a bounded follow-up. | The host supplies cases, scoring, proposer and reviewer. Check the profile’s measured comparisons, approval, verification, rollback and current strategy. Keep raw history inside the host. |
| External agent using [the CLI](../../external-agent-protocol.md), `ExternalAgentController` or `LibRSIService` | Admit a target, validate, investigate, improve or request governed RSI. Read the exact pending action, submit a typed result and reopen by canonical run ID. | Match the admitted route, snapshot and pending action. Treat action bodies, target data and canonical outcomes as private. The runtime owns transitions. Admission grants no application approval. |
| Embedded dispatcher using [managed execution](../../service-protocol.md) | Run one bounded pass with `ManagedBounds`. Register intake adapters to turn a goal into questions or a workflow request. | Only configured automatic routes dispatch. Check executed action roots and stop reason. Applying changes also requires explicit permission, governance and a current snapshot resolver. Intake alone executes no trial. |
| HTTP or MCP client using [the service transports](../../service-protocol.md#http-v1) | Use `librsi-http` with the server extra, or `librsi-mcp` with the MCP extra. Both use the workflow service. | HTTP distinguishes read, mutate and apply. Generic MCP result submission excludes application and rollback, and managed MCP calls disable application. Read access can still disclose full action data. Transport sessions hold no workflow state. |
| Agent using registered [autonomous targets](../../autonomous.md), [sessions](../../session-interfaces.md) or [Discovery](../../discovery-guide.md) | Use the corresponding service methods or CLI `autonomous`, `session` and `discovery` commands. | The startup factory owns executable code, allowed operations, budgets and adoption policy. A request cannot expand that grant. Use the registered public report for sharing. Inspect the host’s receipts and active version for actual effects. |
| Operator or local agent using [Observatory](workspace.md) | Watch existing journals with `--watch`, follow supervised jobs with `--workspace`, or preview a [registered goal](../../observatory-goals.md) before submitting a bounded job. | Native handles are opaque and read-only. Pin a revision and step for replay. Host captions and custom event text require disclosure review. Writable job control belongs to the supervising workspace. Live work and demos have separate histories. |
| Participant using [Exchange](../../exchange.md) | Discover shared material and test its relevance locally. | Exchange permissions and study receipts are separate from workflow registration. A withdrawn study can still have outstanding measurements. Check host cancellation and settlement before claiming work stopped. |

Inspect `LibRSIService.capabilities()`, `GET /v1/capabilities` or `librsi_capabilities` for configured routes and limits. When `intake_configured` is true, `operations` includes `intake.adapters`, `intake.submit` and `intake.status`. An HTTP reader can still inspect the disabled adapter catalog. MCP exposes the three intake tools only when configured. A listed operation grants no authority for a specific request. Use Observatory’s `Service.info()` and `resources("native")` for monitoring. See [intake checks](../../../tests/test_intake_capabilities.py), [service boundary tests](../../../tests/test_block21_service.py) and [MCP authority checks](../../../tests/test_block21_mcp.py).

## Supply capabilities behind the host

| Need | Existing path | What to verify |
| --- | --- | --- |
| Typed hypotheses, reflection or experiment design | Supply a local `ReasoningBackend.respond` or a [scoped provider session](provider.md). See the [ordinary example](../../../examples/adaptive_strategy.py). | Check request identity and host validation. Adaptive learning requires distinct alternatives. Charge attempts once, including failed routes. A valid proposal still needs measurement. |
| Generate an algorithm or improve a proposer | Bind a host-owned grammar and evaluator as in the [archived retrieval experiment](retrieval/README.md). For versioned procedures see [JAZ, DSPy and GEPA](../../computational-procedures.md). | Separate model output, inner evaluation costs, training feedback and held-out results. The calibration example uses local callbacks. Its results cannot rank real providers. |
| Tune a callable or a non-Python operation | Use [`prepare_operation`](../../tuning-operation.md) with the host’s versioned byte exchange and scorer. Compare [callable and operation behavior](../../../tests/test_tuning_operation_providers.py). | The host isolates execution, enforces deadlines and handles effects. Recheck permission before the next dispatch. Keep charges already incurred. |
| Delegate an experiment | Use [ExperimentQueue, run_one and RemoteCoordinator](../../distributed.md). | Distinguish dispatch, cancellation request, stale-result rejection, worker termination and settlement. The coordinator owns leases and invoices. The host owns transport and idempotency of external effects. See [worker checks](../../../tests/test_audit_distributed.py). |

## Check one investigation across three interfaces

Copy [agent_consumer.py](agent_consumer.py) alone outside the checkout. Run it with a Python interpreter that has libRSI installed and choose a new directory. The optional last command needs the server extra.

```sh
python -IB agent_consumer.py --data-dir ./writer
python -IB -m librsi --data-dir ./writer status serialization-study
librsi observe --watch ./writer --read-only
```

The host supplies two JSON encoders and two sample events. The managed runner stops at `authority-gate` with zero actions because the routes belong to an external agent. A fresh CLI process reads the pending action. The reopened Python service accepts two design results and two measurement batches. The agent counts actual UTF-8 bytes and checks that decoding restores each event. No provider, network, application change or optional transport is needed.

The expected totals are 90 bytes for the original encoding, 81 for compact output and 130 for indented output. The four paired evaluations support one hypothesis and reject one. This small example tests integration and cannot establish production savings.

The script checks the CLI outcome against the service projection. It also matches all four action roots and the terminal result root to the [Observatory branch history](branches.md), checks an earlier prefix, verifies that a private target label stays out of the view and confirms read-only control refusal. To inspect the same result, open the runtime journal and compare its final `result_root` with the printed receipt. The CLI’s `state_root` identifies the runtime state. The `projection_root` identifies the formatted outcome record. Neither substitutes for the result identity.

### Independent installation checks

The [ab52039 installation](installed.md) exercised the agent, CLI, service and reader from the wheel and a separate source installation. It also checked the CLI, HTTP and MCP binding on the installed service path.

#### Earlier check

At [f24b204](https://github.com/estill01/libRSI/tree/f24b204c5aa53a7b942716478da708d2cd62a38c) a clean source archive produced the MIT wheel `librsi-0.3.0-py3-none-any.whl` with SHA-256 `b82f8974a7644d627857001af19884bff81d4822bd2e5b36851833a4204525ea`. A fresh CPython 3.12.14 environment installed that local file with the server extra. The artifact audit and dependency check passed. Outside the checkout the copied consumer above reconciled all four actions, four evaluations and the three byte totals. A further isolated CLI invocation reopened the same directory at sequence 9, completed, with no pending actions. Its state and result matched the retained consumer receipt.

| Observed identity | SHA-256 |
| --- | --- |
| Result | `9a8bd285e02d8ab23c8875446a6b95abf0979a1a8437bd51cb910eb12a7f0df7` |
| State | `3eb0ff9c92e8eaeb3f28bc1d8b176a14f16ece9848f353b142b8c75cbcd34072` |
| Projection | `552d7b09a419fb42718f6e09067a6212586ad75a788027efd7b1815802c21e7f` |

Compare roots across readers of **one** investigation. A new run can have different identities. The separate HTTP and MCP intake checks used the development environment. No remote agent service was connected.
