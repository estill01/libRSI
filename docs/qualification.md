# Does optimizing the optimizer pay off?

**This study found no clear gain from recursion.** On 1,344 offline
experiments the direct adaptive portfolio gained 0.3120 quality units on
average and used 37.37 units of effort. The recursive policy gained 0.3107
and used 54.10. The paired difference was −0.00127, with a simultaneous
interval from −0.00635 to 0.00381. None of the candidate selector revisions
passed independent qualification. The recursive arm therefore measures the
cost of looking for a better policy and declining to adopt it.

The [report](benchmarks/qualification/report.md) shows every comparison and
the [machine-readable summaries](benchmarks/qualification/summary.json)
include per-family outcomes, invalid decisions, forecasting error and
maintenance. The [compressed observations](benchmarks/qualification/trials.json.gz)
retain development traces, selector experiments, paired assessment scores,
split identities and invoices. These are bounded synthetic workloads. They
cannot establish that a live model or a production workload will improve.

## Reproduce or audit

From the source tree with the recorded libRSI dependencies installed, run

```bash
export LITELLM_LOCAL_MODEL_COST_MAP=True
python -m benchmarks.qualification --check docs/benchmarks/qualification --replay
python -m benchmarks.qualification --output /tmp/librsi-qualified --replay
python -m pytest tests/test_qualification_benchmark.py
```

The first command checks the SHA-256 digest, experiment roster, evidence
seals, independent decision reconstruction, cost limits, raw scores, grouped
statistics and published tables. It recomputes observations at recorded
settings. The second executes the optimizers again into a fresh directory.
Wall times and digests covering telemetry vary. Pass
`--families numerical evaluator drift --repeats 2` with `--output` for a
smaller smoke test. Avoid replacing release evidence with a smoke run.

For a release, run the full roster in a clean installed environment. Require
the independent checks and tests to pass. Compare changes in paired scores,
cost, regressions, rejected proposals and transferred performance with the
previous evidence. Investigate a negative shift before making a performance
claim. Version any change to data generation, effort units or decision rules
and retain prior evidence. A positive outcome is never required to publish
an experiment. The public inputs are useful for regressions. Use new,
unexposed tasks for independent product claims.

## Design

The source of truth is [workloads.py](../benchmarks/workloads.py),
[study.py](../benchmarks/study.py) and
[qualification.py](../benchmarks/qualification.py). Each family has one
integer encoding in the range 0–255, with 0 as the original implementation.
This keeps the optimization interface fixed while changing what the
parameter does. The latent objective and workload seeds never enter the
proposer. Eight seeds share assignments and optimization randomness across
arms. Each stage generates 16 cases from distinct streams.

| Family | Measured outcome |
|---|---|
| Numerical | Squared loss around noisy references |
| Black box | Response on a multimodal reward surface |
| Symbolic regression | Fit of a discrete grammar of polynomial expressions |
| Algorithm discovery | Synthesized priority rules for weighted scheduling against the exact order |
| Retrieval | Reciprocal rank at five among noisy lexical and semantic signals |
| Software performance | Comparisons, moves and calls of an actual hybrid sort with a correctness check |
| DSPy program | Accuracy of a threshold instruction in a real DSPy predictor using a local model |
| Agent | Binary decision quality minus the cost of repeated noisy tool reads |
| Combinatorial | Knapsack packing value relative to a dynamic-programming solution |
| Changing objective | Quality before and after the preferred operating point changes |
| Cross-domain transfer | Forecast accuracy of a stateful smoothing procedure |
| Evaluator development | Agreement with external labels when a popular proxy reverses |
| Recursive search | Downstream utility after six probes using a tuned step size |
| Recursive selection | Downstream utility after choosing a search method using a noisy landscape feature |

The discovery families have deliberately small grammars. Scheduling rules
are actual priority functions, and the two recursive families execute the
chosen methods. Their scores do not measure general program synthesis or
long-running agent behavior.

### Decision and stopping rules

1. Optimize the development mean using that split alone. Stop at the effort
   cap, strategy exhaustion, explicit abstention or the strategy's registered
   stagnation rule. Keep the strongest candidate proposed by that arm.
2. Freeze the candidate and incumbent. Provisional adoption requires a
   development gain of at least 0.015 and a lower two-sided 95% paired
   Student bound of at least 0.015 on separate validation cases.
3. A negative mean on fresh verification cases rolls back a provisional
   change in the simulation. The benchmark never touches an active
   deployment. The score for a rejected change remains available to
   estimate false rejection.
4. Only after retention is fixed, score both alternatives on independent
   final qualification cases. Report retained quality minus incumbent
   quality, including any remaining regressions. The final cases never
   determine which candidate was retained.
5. In the drift family, monitor a changed objective on another split. A
   score below 0.65 triggers up to seven new development probes for search
   arms. Independently revalidate and reverify before measuring future
   quality. The unchanged arm continues serving the original rule.

The split ledger rejects reused case identities and records exposure and
candidate/scorer bindings. The synthetic pilot exposed a bias from using
the same sample to undo regressions and report final quality. The published
run separates those decisions and uses a new stream for final measurement.

### Comparison arms and accounting

Each initial arm has the same cap of 64 units. One scored batch, one
downstream selector trial, one selector proposal assessment or one model
invocation costs one unit. The invoice includes reference cases, every
charged proposal evaluation, nested GEPA measurements, inference,
validation, verification and final measurement. The unmodified control
pays for each distinct reference batch. Maintenance has a separate ceiling
of 15. Empty budget is never padded with dummy work. Equal caps allow
different realized spend. The price is a declared comparison convention
and cannot make wall times or provider charges equivalent.

- **Original** retains the current procedure. **Established** uses SciPy
  integer differential evolution. **Fixed** uses random search.
  **Evolution** uses the native tournament and crossover method.
- **Heuristic**, **JAZ** and **DSPy** use the same observation-driven
  interval heuristic. JAZ and DSPy invoke the actual libraries through
  deterministic local model callbacks. **DSPy-GEPA** reflectively revises
  an instruction through real GEPA training and validation of a development
  batch. The local callback reads structured feedback and proposes a
  revised setting. This isolates execution, integration and metering.
  No paid inference or network API is involved. Differences between these
  arms are sensitive to the model-call price and local heuristic.
- **Adaptive** uses the unmodified portfolio. **Recursive** first optimizes
  its selector via `optimize_selector` on an independent family of reward
  landscapes. Two selector proposals and the original each receive five
  probes on one development task. A development winner faces the original
  on two new source tasks under equal five-probe limits. Each target arm
  pays the full discovery cost. Only independently qualified revisions
  reach target search.
- **Recursive-transfer** also learns a portable portfolio history on a
  fourth source task, using six further probes. **Masked-transfer**
  performs that identical work and withholds the resulting history. Their
  contrast estimates the effect of reuse under matched acquisition costs.
  The aggregate transfer difference was −0.00693 with an interval from
  −0.02874 to 0.01489. Some families improved and others deteriorated.

### Interpretation

The analysis averages gains across families within each seed before taking
paired differences. This avoids treating common source training as
independent replication. The ten registered contrasts use a two-sided
Student interval with Bonferroni allocation of 0.05. Eight seed means
are a small sample and normality is an approximation. Cross-family means
weight these chosen utility scales equally. A difference that spans zero
does not establish a gain or equivalence.

A useful improvement is a retained final gain of at least 0.015. The false
adoption rate counts provisionally accepted changes missing that threshold
on final cases, divided by provisional acceptances. False rejection divides
missed beneficial candidates by all beneficial candidates. Undefined
ratios are null. The summary separates simulated rollbacks from regressions
that remained after verification. It reports validation error against the
final observed effect, mean squared probability error for forecasted
development improvements, wall time to first promising development result
where present, and effort for runs retaining no change. The illustrative
net value uses 100 future invocations at unchanged benefit and a price of
0.02 utility units per initial effort unit. Replace both assumptions with
measured local values before allocating production resources.
