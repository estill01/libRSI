# Did learning how to search pay?

Run `librsi demo reuse` or choose **Did learning how to search pay?** in
the Observatory demo catalog. The demo runs two local
[`assess_reuse` comparisons](../../../../src/librsi/reuse.py) on archived
cache observations. It needs no model, network access, application data
or source checkout. It produces no new cache measurements and changes
no live policy. Repeating it adds no independent evidence.

The [slot example](../../../../src/librsi/observatory/_recursion_demo.py)
learns a selector during its run. The
[page-size example](../../../../src/librsi/observatory/_economics_demo.py)
asks how many uses repay one optimization. This demo asks a different
question. **If we already have useful history, can a much simpler use
of it beat learning how to choose experiments?**

## Read the decision

The [original study](README.md) simulated a cache with twelve slots.
Each job could test policies on recent reads, then use the best one
on two later windows of reads. An extra cache hit over least recently
used eviction (LRU) was worth one point. The outer search learned
which **two policies to test** from twelve earlier searches. It chose
among 18 combinations of request features, neighbor counts and ranking
rules by predicting each past search from the remaining eleven.

1. **Start with the failed attempts.** The learned strategy had to beat
   ordinary search on two preliminary panels. Three of 24 histories
   kept ordinary search. Their 504 setup evaluations and 54 proposal
   scores still cost 64.56 points including CPU.
2. **Spend that effort directly.** Giving ordinary search an extra probe
   on every job cost the same 12,096 evaluations as setup plus two probes
   per job. The learned approach gained 7.33 points per job on similar
   traffic and 3.84 after a shift, after all registered charges.
3. **Give a simpler rule the same history.** Trying the best past policy
   and its best complement used only 8,064 evaluations. On similar
   traffic the learned approach scored 2.68 points lower. The adjusted
   interval spans zero, so the direction remains uncertain. After a
   shift, trying just the historical leader used 4,032 evaluations and
   beat the learned approach by 4.23 points per job. Direct rules paid
   for ranking existing history and received the records for free.
4. **Check the cost of being wrong.** When later traffic changed,
   886 switches lost hits and 163 tied in the first serving window.
   Restoring LRU on all 1,049 prevented further exposure. The first
   losses remain charged. A switch could also lose on the second window.

Open **Decision path** or **Measurements** and change **Traffic** and
**Costs**. The chart shows **learned strategy minus alternative** in
points per job. Each dot shows a paired mean. The line spans its adjusted
interval. Positive values favor learning. The vertical marks locate zero
and the 0.25 margin. The row order carries no time information. Expand a
row for matched histories and charges. The unchanged LRU policy has zero
incremental value. The two traffic scenarios share tuning decisions, so
never add their bills. The address retains both selections. A link to an
earlier step can only select panels that were already available.

The decision is **hold**. The registered rule required an adjusted
lower bound above 0.25 points per job against *every* control at both
price levels. Neither regime passed. These synthetic workloads and
illustrative prices leave E2E-009 inconclusive. A host needs independent
evidence on its own workload with realistic costs before changing how
it searches.

Expand **Could lower costs alone change the decision?** to compare
the learned gain before charges with the historical pair at the higher
rate. Both observed gaps remain negative. This [fixed-choice calculation](README.md#can-cheaper-computation-close-the-gap)
uses the existing trials and leaves the adjusted intervals and the
decision unchanged.

## What runs now

The [runner](../../../../src/librsi/observatory/_reuse_demo.py) checks
the SHA-256 of the [packaged totals](../../../../src/librsi/observatory/static/reuse.json)
before publishing results. It reconstructs the bill for every strategy
and history, including rejected setup, monitoring, restoration and
recorded CPU. The stress case triples prices and charges the larger
of CPU and elapsed time separately for each measured step. The run's
usage records two assessments, zero new evaluations and zero model
calls. Historical evaluations belong to the evidence.

One independent observation is a whole history of 168 jobs. Every
history has the same size. The runner prices the matched totals in
billionths of a point, multiplies the per-job threshold by 168, then
returns effects and bounds to points per job. No synthetic per-job
values are needed. Each contrast uses **24** matched observations.
The 40 displayed intervals retain the original 95% adjustment for
80 comparisons, including the separate ungated analysis in the
[full report](report.json). The new `aggregate_root` commits to the
compact comparison. The `archive_root` identifies the original
job-level comparison. Their inputs and hashes differ.

## Verify from source

Run these commands from the checkout root with the project environment.

```sh
python -B -m docs.implementation.operations.recursion.demo_data --check
python -B -m pytest -q tests/test_observe_reuse.py
python -ISB docs/implementation/operations/recursion/verify.py
```

The [compiler](demo_data.py) checks the pinned
[protocol](protocol.md), setup, terminal records and report, then
rebuilds the compact file byte for byte. It derives hit differences
from the serving observations and LRU references. The
[tests](../../../../tests/test_observe_reuse.py) reconcile the new bills
and all 40 intervals with the original report. They also check
cancellation, rejection of altered inputs, journal recovery and
separation from live history. The [independent checker](verify.py)
regenerates the simulator outcomes and reconstructs all 80 intervals
from the full archive. No replay can verify the original host clocks.

## Related operator checks

The [browser driver](../browser.py) (`--only comparisons`) launched
four fresh local examples through the installed command. It reconciled
each run with the JSON and text reports and inspected desktop and
360 px layouts.

* The cache comparison exposed 40 adjusted means and bounds from two
  traffic patterns, ten alternatives and two prices. Each row matched
  the event to within half the last displayed decimal. The first
  traffic panel exposed only its 20 contrasts.
* The selector learned from 24 checks of eight prior searches. Its four
  studies used 0, 48, 20 and 30 new checks. A projected benefit of 92
  units still led to a stop when a single direct test beat the proposal
  by 0.2 units per search. The original selector remained active.
* [Carton construction](../invention.md) compared four routes on the same
  closing cases. The supplied rule was cheapest at 96 compute units.
  The other routes consumed 380, 185 and 321. Computation totals include
  invalid preparation and comparison work. No change was deployed.
* In [transfer](../../../../tests/test_observe_network_demo.py), the
  recipient independently measured +24.10 percentage points, allowed
  research advice, then measured −91.58 with changed orders. The prior
  grant snapshot exposed no later observation or fallback. The two
  applications used 3,308 evaluations and $16.54 at illustrative rates.
  Both used one local registry. This is an integration check.

The [live Exchange checks](../../../../tests/test_observe_network.py)
also cover the text record when one outstanding callback returns after
a revocation. It distinguishes the 512 prepaid calls, one return and 511
suppressed calls. A full comparison with 512 returns has 256 pairs.
A study withdrawal can prevent additional callbacks while an operation
already running still finishes.
