# Provider adapters

Provider adapters are optional projections of the same `ReasoningRequest` to
the same proposal-only `ReasoningResult`. They never own hypotheses, evidence,
selection, application, verification, or acceptance.

## Run an operator-owned program

[The consumer example](../examples/provider_binding.py) registers two programs.
It uses native JAZ and DSPy execution with deterministic local model callbacks.
The invoices are synthetic. No network account or provider key is needed.

| Binding | Program and development rule | Independent check |
| --- | --- | --- |
| `bakery` | JAZ chooses extra loaves. A worker estimates the median shortfall from three previous orders. | Minimize unsold loaves plus missed sales. The example recommends two extra loaves. |
| `recycling` | DSPy classifies items by score. A worker proposes the first cutoff above all contaminated development items. | Maximize clean items recovered with zero contaminants on every case. The example recommends a cutoff of 50. |

From a trusted checkout, install the package and make the example module
available to the process owner. A separate application can keep this module
in its own package alongside the installed libRSI wheel.

```sh
python -m pip install '.[service]'
export PYTHONPATH="$PWD/examples"
export LITELLM_LOCAL_MODEL_COST_MAP=True
export FACTORY=provider_binding:service
librsi --data-dir ./pilot autonomous plan bakery --factory "$FACTORY"
librsi --data-dir ./pilot autonomous improve bakery --run-id first --factory "$FACTORY"
librsi --data-dir ./pilot autonomous improve recycling --run-id first --factory "$FACTORY"
librsi --data-dir ./pilot autonomous history recycling --factory "$FACTORY"
```

Each name has its own profile. A plan estimates 20 calls and $0.04 at $0.002
per sample. Four configurations visit three development cases each. The
baseline and frozen finalist then visit two validation and two qualification
cases each. Compare `data.resource_usage` with the plan and inspect
`data.experiments` for strategy forecasts, scores and worker receipts.
The examples return recommendations and leave `data.active` unchanged.
Reusing `first` with identical inputs replays the result. A new run needs
fresh assessment cases, even when it proposes a saved discovery.

To inspect the same profile through HTTP, set `LIBRSI_HTTP_MUTATE_TOKEN` in
the server environment and launch
`librsi-http --data-dir ./pilot --factory "$FACTORY"`. Send that bearer token
to the loopback server on port 8000. Use `POST /v1/autonomous/bakery/plan`
with `{}`, `POST /v1/autonomous/bakery/improve` with `{"run_id":"first"}`
and `GET /v1/autonomous/bakery/history`. For MCP, configure the client to
launch `librsi-mcp --data-dir ./pilot --factory provider_binding:service`
over stdio from the same directory with the example on its import path.
Call `librsi_autonomous_plan` and `librsi_autonomous_history` with
`{"name":"bakery"}`. Add `"run_id":"first"` for `librsi_autonomous_improve`.
Substitute `recycling` to inspect the second program.

### Adapt the example

1. Bind the procedure to a versioned model and its environment with
   `Target.procedure`. Declare only the fields the model may see. Keep labels
   and the evaluator on the host. The example passes only `task` into the
   program. Change the model ID or scorer ID when their semantics change.
2. In `ImprovementBinding`, supply an explicit `Objective` for constraints or
   multiple metrics. A simple goal can use `maximize`, `increase`, `minimize`,
   `reduce` or `decrease` followed by one metric. Ambiguous wording fails at
   registration. Clients cannot replace the goal, evaluator, budget, rates or
   strategy code. Load `--factory` only from trusted startup configuration.
3. Add an owner-supplied `strategies` mapping with a versioned name for each
   implementation of `propose(context)`. Adaptive search considers it alongside
   built-in methods. The sample worker gets only development statistics and
   may suggest an index into a fixed menu. `RemoteCoordinator` uses an
   in-process JSON round trip here. A network deployment must authenticate
   each worker, bind its scope on the server and enforce transport deadlines.
4. Set `cost_per_sample_usd` and `model_calls_per_sample` independently. Omit
   unknown rates. A registered improvement with rates checks that its minimum
   workload fits before invoking providers. The ledger enforces actual caps
   throughout the run. Allow separately for proposal costs, retries and
   nested work. The example reserves one extra compute unit for its worker.

[Consumer tests](https://github.com/estill01/libRSI/blob/main/tests/test_audit_provider.py) start each transport on a
fresh profile, replay the other two and retest a transferred policy against a
new contaminated batch. The tiny synthetic panels illustrate the evidence
boundary. They cannot establish production effectiveness.

## Optional provider integrations

`libRSI[openai]` uses the maintained OpenAI Responses API. Configuration holds
only a model name; the SDK obtains credentials from its normal external
configuration. libRSI does not serialize credentials or provider response
objects into canonical records. Deterministic fake clients are the ordinary
test path; live calls require separate credential and spend authority.

The shared prompt supplies the required content fields and value constraints for
each reasoning kind, including nested proposals. Callers supply the task and its
context; they do not need to repeat libRSI's response schema. This guidance is
maintained beside the strict reasoning validators, which still reject missing or
extra fields and invalid values. No provider-native structured-output option is
required, and a well-shaped response remains a proposal rather than evidence.

The internal Codex adapter is pinned to terminal accepted utils revision
`a5659745a7cbcbb002b5f06051f6ed9826f721a7` and its unchanged exact package
source/artifact roots,
not to the unrelated public registry package with the same name and version.
The exact producer, artifact, API, schema, surface, qualification, and adapter
roots are recorded in `librsi/providers/compatibility.json`. The upstream
package remains unlicensed and unpublished: this is an internal compatibility
handoff, not a publication, redistribution, reuse-rights, or general public
installability claim. Consequently, public `libRSI` metadata exposes no `codex`
extra, Git/path dependency, or bare registry requirement for that client. Authorized
CI reconstructs the exact accepted wheel from the trusted producer revision, verifies
SHA-256 `1e9dc5b9c7f2edb9676b5a47eb2c9b96498f1b429acec474cd26702fe8e3fdb9`,
and installs it only for the mapped conformance lane.

Process ownership is explicit:

- `standalone`: libRSI may resolve and own one local stdio app-server process;
- `embedding-host`: the host injects one initialized typed session and retains
  process ownership; and
- `software-factory`: Software Factory injects its session, and libRSI rejects
  any executable configuration or missing injection before provider access.

Every Codex task starts an ephemeral, read-only thread with approval policy
`never`, requests one JSON proposal, observes only typed app-server events, and
projects the result through libRSI's existing schema validator. It exposes no
raw RPC escape and cannot turn provider completion into evidence or authority.

The maintained terminal composition matrix, including the exact accepted utils
structural lifecycle and descriptive runtime-manifest handoffs, is recorded in
[`system-dogfoods.md`](system-dogfoods.md). Those packages remain internal CI
inputs rather than public libRSI runtime dependencies.
