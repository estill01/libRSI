# Does a direct rule explain the long-horizon advantage?

This is a **secondary analysis** of the [512-use follow-up](../../contextual-study.md).
The adaptive result and the first block's option order were known when
choosing these controls. The rules below are fixed before computing new
policy totals. This analysis adds no new independent sample.

## Questions

Does the decision to fund a selector comparison improve net utility over
each feasible direct alternative? Does its advantage survive reversal of
the ordering? What additional overhead could it tolerate?

Keep both settings, ranked and late reversal. In each, use all 128 original
seeds 1001–1128, including declines, outages, failed probes and fallbacks.
Use each stream's 512 targets once per arm. Both budgets reuse outcomes on
the same stream. Require the [original protocol](../../benchmarks/contextual/followup/protocol.json)
and [observations](../../benchmarks/contextual/followup/runs.jsonl.gz)
with observation SHA-256 `6bc22718d05ca4231f1ff32169d50d84b541ee2582e779189934b9b61754c54d`.
Reproduce every recorded target action's score and failure flag from the
versioned task and seed. Check setup, historical probe counts, every arm's
budget allocation, gains and bills. An incomplete or inconsistent panel
invalidates the analysis.

The intervention is the historical `contextual` arm, including rejected
attempts. Compare with eight controls. Retain adaptive search, direct transfer
and the economics-screened learner as recorded. Include doing nothing (zero
gain and cost). The other four direct policies use the public option order
and no learned state, setting label, hidden peak, availability, seed,
future outcome or evidence from other tasks.

* **Prefix** evaluates positions 0, 1, 2 and, if funded, 3.
* **Short** uses only positions 0 and 1. Return the unused allowance.
* **Ends** evaluates 0, 23, 1 and, if funded, 22.
* **Responsive** evaluates 0 and 23. If 23 scores strictly higher, follow
  with 22 and, if funded, 21. Otherwise use 1 and, if funded, 2.

Take the maximum observed gain per task with zero as fallback. Charge
even failed evaluations. At matched depth each direct rule has up to
three evaluations per task. At matched cap each has up to four on the
first 216 tasks and three thereafter. The lifetime limit is 1,752
evaluations. Keep the original prices. A full unit of task quality is
worth 10 and a call costs 1. Subtract all recorded setup and target
costs once. Use exact integer hundredths of value before dividing by 512.
Retain signed paired block totals and commitments to action sequences.

## Decision and limits

Compute 32 paired contrasts of block means, one for each setting, budget
and control. Use two-sided Student intervals with Bonferroni family error
0.05. Report wins, ties and losses by stream. Require a strictly positive
adjusted lower limit against **all** controls for a supported local
advantage. Require this in both settings for robustness at a given budget.
Report the smallest lower limit times 512 as a bound on additional net
overhead. Zero or a negative number leaves no supported room for extra
expense. A gain over adaptive search alone cannot establish that improving
the optimizer was necessary.

The new direct outcomes are counterfactual calculations under the original
response model. The archived arms remain observations in the simulated
environment. No new optimization runs are involved. The analysis does
not price hardware, deployment or engineering time. Intervals assume
independent streams and suitable sampling behavior of the paired means.
They do not correct for prior knowledge of the data or simulator.
