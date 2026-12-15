# Improve a component on downstream tasks

Use [`librsi.component_tuning`](../src/librsi/component_tuning.py) to compare
registered revisions, serve the selected revision on a new input and check
whether it should keep serving. Each component has one named target in an
[RSI profile](autonomous.md). The host controls which calls use that profile.
An approved component does not change package files or unrelated applications.

## Run two native comparisons

From a checkout with libRSI installed, give the
[example](../examples/component_tuning.py) a fresh profile directory.

```sh
python examples/component_tuning.py --data-dir ./component-study
```

The example uses local synthetic records and makes no model calls. Both
comparisons use three development tasks, three independent qualification
tasks and three further verification tasks. The native governance and
verification steps can take about a minute together.

| Component | What competes | What the host measures | Expected result on this fixture |
| --- | --- | --- | --- |
| Search strategy | Grid, local and quadratic search each try two fleet sizes using forecast demand. | Mismatch against observed demand, with at most two idle vans per task. | The quadratic strategy serves four vans on a fresh request. A later low-demand batch breaks the idle limit. Monitoring restores the grid strategy, which serves one van. |
| Experiment design | Three priors guide the same Bayesian design. Each chooses one sensor test by expected information gain per unit cost. | The multiclass Brier score of the posterior against a separate diagnosis. Lower is better. | The filter-focused prior selects the filter test on the next machine. The fleet rollback leaves this policy active. |

The diagnostic tasks are deliberately concentrated on one fault. These
outcomes demonstrate the decision process on the supplied workload. They
give no estimate of general performance.

## Choose a role

`inventory()` returns the current component names and a description of the
choice each one may make. The existing native
[`profile.search_selector`](autonomous.md#reuse-and-improve-the-optimizer)
has a dedicated configuration consumed automatically by adaptive search.
Use `ComponentBinding` for the other roles and call its `execute` method at
the point where the host needs that component.

| Eligible role | How to supply revisions |
| --- | --- |
| `search-strategy` | `search_policy` binds a native method, space, development feedback, trial count and seed. Keep all but the method fixed across competitors. |
| `experiment-design` | `experiment_policy` binds a prior, a shared menu of `Probe` objects and the host's observation callback. Each task starts with fresh beliefs and pays before the observation. |
| `semantic-program`, `reasoning` | `program_policy` executes a versioned `Procedure` under its environment. This includes [JAZ and DSPy](providers.md#run-an-operator-owned-program). A procedure baseline accepts permitted parameter revisions or compatible substitutions. |
| `retrieval`, `allocation`, `recursive-controller` | Bind host callbacks that rank authorized results or propose allocations or schedules within fixed limits. |
| `investigator`, `reflection`, `hypothesis-generation`, `failure-diagnosis`, `candidate-construction`, `algorithm-discovery` | Compare proposals on subsequent task outcomes. Keep proposal interpretation and execution permissions with the host. |
| `evaluator`, `objective-interpretation`, `problem-classification`, `evidence-interpretation`, `generalization` | Compare estimates or interpretations against an independent reference. The reference, final objective and qualification rule stay fixed. |

A custom revision is a callable `revision(payload, ledger)` returning a JSON
value. The host supplies the implementation. A role name alone cannot
install an optimizer. Authorization, accounting, qualification, independent
review and rollback are excluded from the inventory.

## Register a procedure and try it without publishing

This example compares three instrument corrections. It selects a correction
of two units, while serving still uses the original reading.

```python
from librsi.autonomous import RSI, Budget, Objective
from librsi.component_tuning import ComponentBinding, Task, program_policy
from librsi.representations import Procedure
from librsi.resources import Ledger
from librsi.search import Space

prior = Procedure(
    "instrument", "numeric", "expression",
    {"raw": "integer"}, {"adjusted": "integer"},
    config={"delta": 0, "expressions": {"adjusted": "raw+delta"}},
    parameters=Space({"delta": [0, 1, 2]}).to_dict(),
)
allowance = Budget(
    evaluations=0, compute_units=1, model_calls=0, tokens=0, max_cost_usd=0,
)
binding = ComponentBinding(
    role="semantic-program",
    version="instrument-v1",
    initial="original",
    revisions={
        "original": program_policy(prior),
        "one": program_policy(prior.revise(delta=1)),
        "two": program_policy(prior.revise(delta=2)),
    },
    allowance=allowance,
    objective=Objective(minimize="error"),
    measure=lambda output, expected: abs(output["adjusted"] - expected),
    scorer_id="bench-reference-v1",
)
profile = RSI.open("./instrument-study")
study = binding.compete(
    profile,
    run_id="instrument-trial",
    development=[Task({"raw": 1}, 3), Task({"raw": 2}, 4)],
    qualification=[Task({"raw": 7}, 9), Task({"raw": 9}, 11)],
    budget=Budget(evaluations=5, compute_units=20, model_calls=0),
)
assert study.best_candidate == {"revision": "two"}
assert study.disposition == "qualified"
output = binding.execute(profile, {"raw": 12}, ledger=Ledger(allowance))
assert output["adjusted"] == 12
```

Only `Task.payload` reaches the revision. The separate host measurement
function receives the output and `Task.reference`. Changing a reference
does not turn an old input into an unseen one. Set `family` on related tasks
so the profile checks overlap and compares independent groups. Reserve at
least two distinct groups per panel. A new comparison needs fresh assessment
inputs. Reusing the same run ID and inputs recovers its historical decision.

The profile counts one evaluation per configuration and cohort. The example
uses three development evaluations plus two qualification evaluations.
It measures ten samples in all. Each costs one profile unit plus at most
one procedure unit, so the total compute cap is 20. The per-task allowance
uses zero evaluations and explicit limits for compute, model calls, tokens
and cost. Nested search probes use compute units. The binding checks
funding for the whole menu and independent stages before calling a revision.
Each invocation uses its own child account under the shared parent caps.

## Authorize, inspect and revisit

1. Give every implementation a stable revision key. Register the menu under
   a versioned workload and scorer. Native procedure roots, search settings,
   design priors and probe definitions participate in the binding identity.
   Change the version or revision key when changing Python callbacks,
   providers or the meaning of inputs. Use a fresh profile for a different
   contract. A changed binding cannot reuse an existing activation.
2. For publication, the operator must set `allow_adoption=True` on the
   binding and pass `authorized=True` to `compete`. Supply the prior, at least
   two challengers and a separate `verification` panel. Development freezes
   two eligible challengers. Duplicate native settings and aliases of one
   callback cannot count as distinct revisions. The host must check whether
   different callbacks actually implement different methods. The native
   workflow requires independent review of the shadow evidence and
   verification tied to the application receipt.
   A candidate's own approval claim has no authority.
3. Inspect `study.native_root`, `study.verification` and
   `profile.history(binding.target(profile))`. To see what serves now, use
   `profile.active(binding.target(profile))`. The historical decision can
   differ from the current revision after monitoring.
4. Call `binding.monitor(profile, tasks=fresh, now=1, budget=budget,
   authorized=True)` with fresh independent tasks and a monotonically
   increasing tick. Fund both the tracked policy and its fallback. A
   protected failure can restore a safe prior. If neither is safe, treat
   `RequalificationRequired` as a stop signal.

Bindings and callbacks belong to the trusted host. The native reviewer is
separate from the candidate author. The host must still authenticate the
operator, isolate untrusted code, protect references and ensure callbacks
use the supplied ledger. Keep direct scoring pure. For more on continued
use, see [monitoring and recovery](autonomous.md#monitor-replace-and-recover).
