# From application traffic to a checked recommendation

[Matched panels from your own evaluator](panels.md) ·
[Worked host](../../../../examples/application_opportunities.py) ·
[Live Observatory adapter](observer.md) ·
[Regression checks](../../../../tests/test_tuning_opportunities.py) ·
[Stockroom study and results](stockroom.md) ·
[Capability map](../capabilities.md#k26)

Give the host control over observation, allowed experiments, costs and
deployment. Select the narrowest existing way to connect the application.

| Starting point | What libRSI can do | What the host supplies |
| --- | --- | --- |
| A goal in ordinary language | [IntakeAgent](../../../../src/librsi/intake/agent.py) resolves a registered adapter, asks for missing information and proposes a measurement contract | [Approved target, metrics and guarded alternatives](../../../../examples/observatory_batch.py) or a [service registration](../../../../examples/goal_intake_service.py) |
| A trusted Python workflow | [Scout](../../../tuning-modules.md) identifies compatible functions in approved, already loaded modules and ranks observed time | A bounded replay, review of skipped controls and separate permission before [retaining examples](../../../tuning-capture.md) |
| A Python function and approved test inputs | [prepare](../../../tuning.md) checks settings and budgets and creates an inspectable trial | An explicit objective or reference answers, representative independent cases and permission to replay |
| A method, worker or non-Python component | [Workspace](../../../tuning-workspace.md) can inventory declared operations. [prepare_operation](../../../tuning-operation.md) registers an already authorized callable using a versioned byte protocol | An operation ID, build version, reviewed settings, implementation, timeouts and independent evaluator |

None of the above transfers authority between hosts. Discovery can rank the
evidence it has. A name on a map, a profiler hook or a goal translation
cannot authorize experiment dispatch.

## Run both starts

From a checkout with libRSI installed, run each command in a fresh process.

```sh
python examples/application_opportunities.py
python examples/application_opportunities.py --target uploads
python examples/application_opportunities.py --deny
```

The two registered readers use the same objective. Minimize stream reads
and require an exact SHA-256 checksum. Both the reference and the stream
code use SHA-256 but the reference reads the whole payload directly.
An application with a stronger requirement should provide an independently
implemented oracle. Twelve calls to exports recur in each generated traffic
window. Uploads go from five to 32. No application traffic leaves the host.
This is a generated check of the decision path. Read counts say nothing
about elapsed performance, memory tradeoffs or actual customer savings.

To integrate, supply a prepared trial per component. `Activity.record`
accepts counters alone. With the default count threshold the operation
needs at least three measured outer calls and a supported signal. Use
`record_total` for trusted aggregates or `Activity.observe` for timing.
Keep equal-duration windows separate. No profiler or example capture runs
inside `prioritize`.

```python
from librsi.tuning import TrialEstimate, prioritize

def preview(current, previous, trials, costs, allowed, revision, target=None):
    return prioritize(
        current,
        [TrialEstimate(t, next_cost=costs[t.plan["component"]]) for t in trials],
        unit="work", available=4_000, maximum_calls=54,
        target=target, permitted=allowed, reference=previous,
        current_revision=revision,
    )
```

The host sets each objective during preparation. An explicit `target`
restricts selection to that exact registered component. With no target,
libRSI compares all permitted candidates. Omitting `permitted` retains the
existing behavior of considering all supplied estimates. An empty sequence
permits none. A denied, unsupported, cancelled, over-budget or low-value
target never silently falls back to a different operation. Only
`decision.run()` starts the selected comparison through this interface.
Call it only after checking the current grant. A host retaining a
`Trial` can separately authorize its direct execution. Do not hand live
trial objects to a read-only client.

### Reuse an existing discovery replay

For [a group of functions found by scouting](../../../tuning-batch.md),
the existing `CaptureSet` prices measured elapsed time after an approved
collection. Once `prepare_many()` has finished, use the same `target`,
`permitted` and `current_revision` options with registered functions
or their canonical names. Omit the target for automatic selection.

```python
def review_batch(batch, requested, approved_functions, current_grant):
    return batch.prioritize(
        available_ns=100_000_000,
        target=requested,
        permitted=approved_functions,
        current_revision=current_grant,
    )
```

An explicitly requested function with too few captured groups remains
held even if other functions have complete data. The summary distinguishes
capture counts from profile demand and shows the estimated execution,
setup, overhead and serving costs. The execution grant applies to the
experiment. Capture still needs separate prior authorization. For a
two-window forecast, use the ordinary `prioritize` path above with
comparable exposures and explicit all-in prices. Measured capture pricing
uses its own replay group and timing checks.

To check a measured quote, read the selected row's `pricing` in the summary.
Compute the following in nanoseconds before comparing with `next_cost`.

```python
def measured_cost(row):
    p = row["pricing"]
    replay = max(p["estimated_call_ns"] * row["maximum_calls"], p["timing_floor_ns"])
    execution = max(replay, p["declared_execution_ns"])
    return execution + max(p["setup_ns"], p["overhead_ns"]) + p["serving_ns"]
```

The history floor uses the highest comparable full trial duration or
ledger time. `matched_timings` counts distinct approved receipts. The
forecast counts outer calls or groups as indicated by `forecast_unit`.
The measured price cannot override a missing grant, missing required
timing, insufficient setup coverage or unsupported verification horizon.
See [capture grant and cost checks](../../../../tests/test_tuning_capture_grants.py).

### Read the comparison

The worked host uses `AllocationPolicy(periods=50, initial_fraction=0.5)`.
Measured reads cap savings at 73 per call. In the absence of prior
returns, the first estimate credits half of that. All 54 potential
application callbacks are priced at 73 read equivalents plus a one-time
setup assumption of 40. This gives an estimated cost of 3,982. The example
budget of 4,000 gates selection. The native trial budget caps application
calls. An estimate cannot reserve funds or enforce an external tariff.

| Candidate | Current calls | Estimated net now | Earlier-window net | Ranking value |
| --- | ---: | ---: | ---: | ---: |
| 1, exports | 12 | 17,918 | 17,918 | 17,918 |
| 2, uploads | 32 | 54,418 | 5,143 | 5,143 |

The default single-window path still uses the existing allocation policy.
Supply `reference` for a conservative check against a second distinct
window of the same kind. The weaker forecast determines rank. Each window
gets its own measured usage, cap and coverage checks and must separately
clear the same minimum net. An unsupported or dropped reference yields
`insufficient-reference`. A currently attractive choice that fails the
other economic check yields `reference-hold`. This sensitivity check cannot
establish statistical confidence, independence or comparability of windows.
The host must justify comparable coverage, stable units and representative
sampling. Costs are charged once per scenario. Never sum scenarios.

The selected configuration must still qualify and pass any registered
[impact review](../../../tuning-impact.md). In the checked example each
run uses six development, six qualification and eight fresh verification
cases. The 512-byte setting saves 67 reads against the current 32-byte
setting but only 13 against a 128-byte control. At 600 uses the latter
repays 3,982 with 3,818 to spare. At 250 uses it falls short by 732.
The autonomous start therefore recommends a change for exports. Explicit
uploads passes qualification but gets an impact hold. No code is deployed.

## Follow decisions without granting execution

* `decision.report` is the original immutable host record. It identifies
  components and plan digests and includes exact forecast ratios where
  needed. Keep it private. For an empty screen inspect each decision code
  and wait for the relevant change before repricing.
* `decision.summary().to_dict()` is a versioned, read-only projection. It
  includes costs, demand, exclusions, coverage, assumptions and native
  results scoped to this dispatch. No application callback runs. Ordinals
  start at one in the canonical order of the private trial keys. Control
  zero is the incumbent. Positive controls and panel ordinals follow
  their private maps. Names, custom units, raw inputs, messages,
  configurations and per-case results are withheld. Aggregate data and
  fingerprints can still be sensitive. Share only with authorized clients.
* `expected_net` and `ranking_net` are forecasts in the selected planning
  unit. Native `usage` records consumed resources. The impact invoice uses
  its own registered host prices. Its paired gains and net projections
  cover fresh cases and a specified horizon. The two sets of units need
  not coincide. `realized_impact` remains unknown. A repeated run returning
  another decision's cached result cannot attribute evidence to this one.
  Cancellation preserves earlier measurements, while `trial.choice()`
  checks current authority before revealing advice. An interrupted trial
  without a returned result has no invented charge or zero-usage claim.
* Verify a summary by removing `root` and computing
  `librsi.identity.digest` of the remaining dictionary. Check
  `decision_root` against the trusted private report and `result_root`
  against `digest(recommendation.result.to_dict())`. Recompute the
  projection locally when available. A digest establishes consistency
  against a trusted receipt. It cannot prove a host's measurements.
* Paired `Activity` windows are rechecked before dispatch. Rotate traffic
  into new windows while a decision is queued. The optional
  `current_revision` getter must return a short, printable, stable local
  token covering the grant, costs, workload and any expiry or build
  changes. Change it on every material revision. The getter must be cheap,
  side-effect free and synchronous. It runs around application work,
  proposals and advice, so account for it. A detected change blocks further
  dispatch and invalidates advice. In-flight work can finish. Use
  `trial.cancel()` for permanent withdrawal. A changed version reversed
  between two reads cannot be detected. Check again at actual use.
  Reprice on a fresh decision and use fresh cases for a new experiment.

## Focused verification

```sh
python -IB -m pytest -q -p no:cacheprovider \
  tests/test_tuning_opportunities.py tests/test_tuning_priorities.py \
  tests/test_tuning_timings.py::test_early_exit_cancellation_and_separate_dispatch_cannot_create_a_full_sample \
  tests/test_tuning_pilot.py::test_prices_all_pilots_then_runs_only_one_fresh_comparison \
  tests/test_tuning_collection.py::test_measured_caps_host_prices_and_impact_horizon_can_reverse_the_ranking \
  tests/test_tuning_operation_revision.py::test_drift_in_flight_discards_output_before_scoring_and_stops_dispatch
```

These checks exercise local forecasts, grants, revision drift, exact ties,
real dispatch, redaction, interruption and authority after cancellation.
The method and evidence apply to the host and cases described here.
