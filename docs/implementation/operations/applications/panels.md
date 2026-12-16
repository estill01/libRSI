# Publish a matched comparison from an application

If libRSI already owns the study, [watch its existing history](../workspace.md). For an application with its own evaluation, [record_comparison](../../../../src/librsi/observatory/comparisons.py) publishes a single assessment during an ordinary [Investigation](../../../../src/librsi/observatory/contracts.py). The host keeps the cases, controls its callbacks and decides whether to change anything.

## Run an example with an installed package

Copy [observatory_payloads.py](../../../../examples/observatory_payloads.py) to an empty directory. Use Python with libRSI installed and choose a **new** workspace. Only the viewer needs the server extra.

```sh
python -IB observatory_payloads.py --workspace ./readings
python -IB observatory_payloads.py --workspace ./readings --verify
librsi observe --workspace ./readings --read-only
```

Open **Telemetry encoding → Measurements**. The host tests fixed codecs and generated sensor batches. There is no search or inference in this example. libRSI pairs the readings, assesses the objectives and enforces the declared comparison rules. The host permits a second panel only when the first clears the checks.

| Result | 12 development batches | 12 new batches with optional fields |
| --- | ---: | ---: |
| Indented JSON, mean bytes | 1,061 | 1,087.167 |
| Compact JSON in use, mean bytes | 715 | 743.167 |
| Proposed column arrays, mean bytes | 215 | 247.167 |
| Bytes saved against the active codec | 500 | 496 |
| Unchanged batches | 12 | 8 |
| Cumulative round trips | 36 | 72 |
| Decision for this panel | Qualified | Infeasible |

An absent field becomes an explicit null when the candidate reconstructs an object. Four cases veto the proposal despite a mean saving of 840 bytes against indented JSON. Compact JSON remains active. These are complete results for the generated finite panels. Neither future distributions nor application throughput, adoption costs or operational savings were measured.

Inspect step 6 for exact values and separate gains against the original and active versions. Step 4 cannot reveal the qualification result. The check above independently regenerates all observations in another process. It invokes the same estimator and checks the usage and final decision. This is a reproducibility check. Independent implementation of the evaluator and independent statistical replication remain different tasks.

## Integrate a private evaluator

Construct a [Sessions Goal](../../../../src/librsi/sessions/metrics.py) with all objectives and protected criteria. Keep membership, clusters, units, evaluator version and scoring rules fixed before testing. Charge the dispatched work even if comparison or publication fails. Call `ctx.checkpoint()` before each new authorized unit.

```python
from librsi.observatory import record_comparison
from librsi.sessions.metrics import look_alpha

ctx.emit("stage", "Evaluation returned", usage=totals)
native_result = record_comparison(
    ctx, goal, baseline_rows, candidate_rows,
    panel="Replenishment orders", stage="qualification",
    reference="Historical policy", challenger="Proposed policy",
    incumbent=active_rows, active="Current policy",
    public_metrics={"cost": "Cost per order", "filled": "Orders filled in full"},
    alpha=look_alpha(goal.alpha, look_number), usage=totals,
)
```

- Use a unique `_id` per case, in the same order in each cohort. Include matching `_cluster` and `_group` assignments where needed. Optional `_contract`, `_bindings` and `_units` are checked when present. A named incumbent requires its own rows. Omit both active arguments if the original comparator is still active.
- Give every metric a distinct public description. Passing `public_metrics` authorizes disclosure of registered units, bounds, missing-value rules, decision thresholds, weights or priorities, counts, aggregate observations and derived contrasts. Small groups can disclose sensitive facts. Review the release before use. Metric keys, evaluator names, formulas, cohort identifiers, subgroup names and case rows stay private. Contract and result hashes can correlate releases and cannot guarantee anonymity.
- Choose `development`, `qualification`, `replication` or `monitoring`. These stages describe the host’s intended use. The evaluator checks identities within a panel. Only the host can prevent overlap, selection on held-out outcomes, repeated looks or reuse of private observations. Allocate error per decision. Set `census=True` only for an entire finite population. Missing bounds remain unavailable.
- The returned native result includes private identifiers. Keep it inside the host. Review `status`, `target_met`, `feasible` and each criterion. A positive point estimate or a qualified development comparison cannot grant authority for deployment. Report the host decision, limitations, verification, approval and active state separately through `Outcome`.
- The event format is `librsi.paired-comparison/v1`. All criteria must fit together in the 16 KiB event evidence limit. Never drop a guard to fit. A larger study can retain its native report and publish an approved summary and reference. Bind the complete host request, data version and authorization on submission. Keep all receipts and authenticated originals in the host.
- To recompute, pass the exported event’s `evidence` plus the original goal, rows and keyword arguments to `verify_comparison`. Omit `ctx` and `usage`. An exact projection mismatch raises `ValueError`. Compare the episode’s usage, source identity and host approval separately. An unchanged aggregate alone cannot prove input identity or truth.

The [focused tests](../../../../tests/test_observe_comparisons.py) exercise privacy, altered terms, a changed failure count, missing criteria, anonymous and unmatched cohorts, an unbounded clustered p95 and a protected subgroup. [Browser checks](../browser.py) `--only panels` and `--only observations` cover an isolated consumer, keyboard and mobile inspection, earlier exports, same-named unrelated observations and real archive measurements. A generic `Context.emit(sample=...)` records a point. It carries no matched panel, even when units and labels match.

## Read a reference target and an active comparison

A panel can meet the historical target and still reject the challenger.
In [the guide search investigation](../retrieval/guides.md), the first
formula gained 0.302 points against the reference on longer phrases.
It lost 0.039 to the active control and placed the intended guide first
7.643 percentage points less often. The primary criterion says
**Reference target met**. The panel says **Infeasible** because the
protected first-place rate fell.

When both versions are registered, read **Gain vs reference** and
**Gain vs active** together. The signs account for the metric direction.
A positive change in a latency comparison means a reduction. A sample can
lack usable bounds even with a positive point estimate. The comparison
keeps that uncertainty visible. In the single-objective policy the
challenger must improve over both versions and satisfy all constraints.
Check the full policy for priority, weighted or Pareto comparisons.

Run the [browser driver](../browser.py) with `--only comparators` in a
checkout with Git history and the development environment. It compares
a fresh computation to the saved study, checks the step 9 prefix and
inspects an uncertain sample with and without a separate active version.
The `--only panels` check exercises the telemetry qualification and veto.
