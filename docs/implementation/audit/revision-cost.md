# What would a successful selector have to earn?

**Keep ordinary optimization for these workloads.** In the original
[36-stream study](recursion-results.md), the second generation paid
5,904 setup evaluations cumulatively. No revision qualified on either
attempt in any stream. Without a change in downstream quality, extra
volume can only dilute the loss. There is no finite break-even against
ordinary search on the measured outcomes at the stated tariff.

## Replaying the stricter comparison

This is a retrospective analysis of the [original observations](evidence/reuse-2cf60f0.jsonl.gz).
It does not reopen a panel or change the [registered analysis](recursion-protocol.md).
The [checker](revision_cost.py) reconstructs per-job gains, including
realized losses before rollback, and individually bills every memory
control job. This is one eligible use of the [direct control API](../../reuse-direct.md).
All these jobs actually incurred evaluations. Separate [regressions](../../../tests/test_reuse_direct.py)
exercise skipping work and paid setup.

Each stream contributes once per setting. There are four comparisons
against ordinary search, equal-effort reinvestment, memory and no change.
The two prices and eight settings give 64 paired intervals, each with
two-sided error allowance 0.05/64. The original plan used 32 intervals
and a mean check on the additional CPU charge. Here **both** scenarios
must clear every lower bound, and protected losses veto adoption. The
original report and its error budget stand independently.

Differences below are recursive minus ordinary net quality points per job.
The first scenario charges 0.05 points per evaluation. The second adds
0.2 points per CPU second. Clocks include actual setup and trial CPU.
The intervals use 36 stream differences and assume independent histories
and a suitable sampling distribution. The two horizons overlap. Counts of
protected rollbacks repeat when both selectors made the same decisions.

Generation | Regime | Jobs | Rollbacks | Evaluation tariff | With CPU
---:|---|---:|---:|---:|---:
1 | ordinary | 4 | 6 | −1.0042 [−1.2190, −0.7893] | −1.0071 [−1.2232, −0.7910]
1 | ordinary | 16 | 48 | −0.2510 [−0.3048, −0.1973] | −0.2517 [−0.3057, −0.1977]
1 | shifted | 4 | 3 | −1.0042 [−1.2190, −0.7893] | −1.0072 [−1.2233, −0.7911]
1 | shifted | 16 | 4 | −0.2510 [−0.3048, −0.1973] | −0.2518 [−0.3059, −0.1978]
2 | ordinary | 4 | 6 | −2.0500 [−2.3798, −1.7202] | −2.0551 [−2.3862, −1.7240]
2 | ordinary | 16 | 48 | −0.5125 [−0.5949, −0.4301] | −0.5138 [−0.5966, −0.4311]
2 | shifted | 4 | 3 | −2.0500 [−2.3798, −1.7202] | −2.0552 [−2.3863, −1.7241]
2 | shifted | 16 | 4 | −0.5125 [−0.5949, −0.4301] | −0.5138 [−0.5966, −0.4311]

There were eight holds. All upper bounds against ordinary search remained
negative. No lower bound against reinvestment or memory exceeded zero.
Positive effects against no change cannot distinguish ordinary
optimization from a better optimization process.

## A planning sensitivity before spending again

At the evaluation tariff the mean bill to attempt both revisions was
5,904 × 0.05 / 36 = **8.2 points per independent stream**. Under repeated
independent draws from the same equally weighted generators, the
[zero-event calculation](../../reuse-direct.md#what-a-measured-bill-can-establish)
gives a one-sided 95% upper endpoint of 0.07985 for the probability of
at least one adoption in the two attempts. Using 72 independent events
would count related attempts twice.

As an optimistic scenario, keep the observed bill fixed, assume no
other charges, tie ordinary search after a refusal and set adoption
probability to that upper endpoint. Conditional on adoption, a revision
would need to gain **more than 6.41856 points per job at 16 uses** or
**25.67426 at four uses** to cover setup. This sensitivity was computed
after the fact. It provides no estimate of gains after adoption, future
CPU prices, new populations or the probability of success under a new
procedure. E2E-009 remains inconclusive.

## When to fund another measurement

1. Identify independent histories, a recurring host objective and a
   feasible decision whose value would change with information learned
   during search. Freeze all downstream identities and the tariff.
2. Ask whether a fixed list, early stopping rule or matched-history
   method makes the same material choices at equal or lower cost.
   If it does, further selector setup cannot earn a gain against it.
   Estimate how frequently the actions can differ and how much better
   each divergent choice could be. Require credible headroom above
   setup, qualification and serving costs before opening a fresh panel.
3. Include failed investigations, acquisition of history, skipped jobs,
   verification, monitoring and rollback in matched invoices. Retain
   a no-change option. Charge extra CPU or wall time only when it is
   outside the original tariff. Hold on drift, fragile improvements,
   protected losses or weak evidence against any feasible alternative.

Reproduce the report from a matching checkout with project dependencies.

```sh
python -IB docs/implementation/audit/revision_cost.py
```

The checker verifies the archived digest, panel identity, counts and
original measurements. It independently reconstructs the nominal and
CPU-adjusted contrasts using the earlier stream accounting and a separate
Student quantile calculation. The 11,520 job observations include matching
controls and overlapping scenarios. They are never treated as independent
learning histories.
