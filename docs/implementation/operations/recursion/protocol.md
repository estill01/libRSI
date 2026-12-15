# Does learning how to choose cache experiments pay?

**Prospective E2E-009 plan for H1–H3.** Freeze this file and
[the executable screen](cache_screen.py) before opening any new
observations. Save its result before generating the trial streams. The
[prior scheduling comparison](../../audit/scheduling/README.md) lost
to individual ranking. A cheaper [greedy rule](../../audit/scheduling/complement.md)
also recovered the exhaustive pair. This experiment asks whether
*changing which experiments get proposed for different workloads*
earns more than those shortcuts, including a contextual shortcut.

## Scope

One workload is a generated trace of repeated reads. A host with twelve
equal-sized cache slots may replace least-recently-used eviction (LRU)
within an isolated cold-start batch. It can try alternatives on an earlier
batch. The score is incremental hits over LRU on **two later batches**
of 192 requests each. Holding the incumbent earns zero gross benefit.
A wrong choice can cost hits. No live traffic, deployment, model calls,
network or private material. The cache simulator charges for requests and
measured computation. It omits explicit memory rent for policy metadata,
contention and host engineering costs. No production inference follows.

The code fixes the five equally probable workload families, menu,
generation and ties. They represent cyclic reads beyond capacity,
read-once scans mixed with hot objects, changing working sets, popular
objects alongside repeated sweeps, and alternating sweeps with concentrated
reuse. Request identities carry no inherent value. Each window begins
empty. The cache owns slot order, historical frequency counters or clock
bits as needed. Compare FIFO, MRU, lifetime LFU with LRU ties, LRU with
admission on second or third sighting, second-chance clock, insertion at
the least recent position and LRU admitting odd misses. Use this menu
order to break training ties. Reject any invalid policy, altered order,
missing probe, inconsistent score or incomplete receipt.

Draw from Python 3.12 Random with the first eight SHA-256 bytes of
UTF-8 `cache/v1/` plus the label as a big-endian integer. Use the exact
suffixes in `trace` and `seed`. Use decimal indices starting at zero,
with no leading zeros. Every job has its own scenario. A fresh group
of jobs within a stream shares training, qualification and selector
decisions. **The independent unit is the entire stream.** The two regimes
reuse each stream's history and tuning windows.

## What actually changes

- Complete twelve native grid searches per stream for
  `STREAM/history/i`. Record the measured LRU baseline and all eight
  scores. Feed these histories to the public `Development`, `shortlist`
  and `complement` APIs. Direct memory rules have the same data at zero
  acquisition cost. Charge the recursive arm full history acquisition,
  even when the new strategy fails.
- Use a second native libRSI search over **18 proposal strategies**.
  Optimize total hit gain over LRU from two probes on each omitted row
  of the history. Exclude that row from the other eleven before retrieving
  neighbors. The strategy can see request features and past outcomes.
  It cannot see the generator family or future scores. It chooses a
  distance over popularity, repeat gaps or both, retrieves 1, 3 or 6
  neighbors, then ranks each candidate by mean score with fallback
  or by what it adds to the leader. First maximum in `RULES` wins.
  Retain losses and ties, including equivalent strategies. This improves
  a host's search strategy through another search. It makes no change
  to the native adaptive portfolio or its persistent state.
- At each new job run a native search with the bounded proposal order
  or the adaptive portfolio. Select the first largest observed score
  if it strictly beats the measured LRU baseline. Otherwise keep LRU.
  For a switch, record signed gain on the first serving window. Monitor
  LRU alongside it. Restore LRU for the second window on a tie or loss.
  Otherwise keep the choice and record the second signed gain. There
  is no further learning, tuning, skipping of bad jobs or resampling.

## H1. Reject an unpromising design early

Before calling an evaluator, `screen_reuse` checks the absolute two-window
hit bound after minimum setup and two probes, against LRU and a generously
bounded direct expert. This arithmetic check alone is weak. Then open
**only** `screen/0` through `screen/3`, each with twelve development
jobs and 24 further jobs labeled `STREAM/sample/i`. Keep complete action
tables for all three windows of those 96 jobs. The oracle takes the
largest hit count separately in each serving window, even if the best
policies differ. It pays the 168 setup calls, 18 revisions and two
probes per job, with no switching or monitoring cost. Cheap controls
operate on their own proposals with real switch and rollback rules.
Omit clock charges on both sides at this stage. Apply `screen_reuse`
to that **exact finite mix** at 168 uses. These limits apply to a repeat
of this panel alone. They are neither forecasts nor bounds on fresh data.

Proceed only when **all** conditions hold.

1. At least two replacement policies each uniquely lead LRU and every
   other policy by at least three hits in at least four first serving
   windows apiece.
2. Relative to the best two-probe direct policy in `DIRECT`, the learned
   strategy proposes a different unordered pair on at least ten jobs.
3. The oracle's net upper bound strictly exceeds one quarter of a hit per
   job over **every** listed direct option and no change, at nominal rates.

Otherwise retain the negative screen and leave the trial unopened.
Do not change the threshold, generator or seeds based on the result.
A separate design would need a fresh registration.

## H2. Paired trial, conditional on passing H1

Use 24 fresh streams `trial/0` through `trial/23`. Freeze one proposal
per stream. Two new panels `STREAM/qualification/i` and
`STREAM/confirmation/i` each have six tuning jobs. On **both** panels
measure the baseline and two probes each from adaptive search and the
challenger. Compare totals of the best scores including LRU. Adopt for
the offline simulation only when the challenger strictly wins both
panels. Run both even after a loss. These small panels implement a
policy under test. They confer no statistical qualification or permission
to deploy. Acquisition plus both panels cost
`12 × 9 + 2 × 6 × 5 = 168` full cache evaluations per stream.

For each stream test 168 jobs `STREAM/job/i`. Ordinary service redraws
requests with the same scenario parameters as tuning. Shifted service
uses the independently redrawn scenario for both serving windows,
retaining the same random window seeds across the two regimes. No
arm can use either service outcome at tuning. The primary recursive
policy adopts only through the gate, falling back to ordinary adaptive
search on every declined stream. The offline challenger uses the proposal
regardless of gate. Both pay **all** setup costs. Report both over
all 24 streams. Summarize the adopted subset separately as descriptive,
and mark it unidentified if empty. It cannot establish the primary effect.

Comparator | Information and budget per job
---|---
Original | Native adaptive search, two probes
Reinvest | Native adaptive search, three probes
Expert | MRU and LFU
Leader | Top individual development score, one probe
Pair | Top two individual development scores
Cover | Leader and greedy best addition on complete development history
Nearest | Top two individual scores from the closest history row
Neighbors | Leader and greedy best addition on three nearest rows
Neighbors3 | Same rule extended with a third greedy addition
Unchanged | LRU with zero incremental cost

The three neighbor controls use all eight features and absolute distances.
History rows break distance ties in collection order. Every probing
arm receives a fresh earlier request window and common baseline.
Reinvestment uses exactly the full training and testing probe allowance
each stream. The third neighbor probe can spend it too. Other controls
return unused effort. Hash-sort arms by `seed("order/" + label + "/" + arm)`.
Use the same search seed per job. Run the identical selection only once
across regimes, charging its full invoice to each separate scenario.
Reuse a measured arm when the gate definition selects it. Never pool
the projected costs of the two regimes as one physical run.

### Prices, attempts and missing observations

- One gross hit is worth one point. Charge 1/8 point per full tuning
  or setup simulation, including baselines in setup, plus 1/1000 per
  cached outer proposal. The terminal LRU tuning baseline and access
  log are existing observations common to all policies. Charge 1/16
  per switch, 1/8 for monitoring a switch against LRU, another 1/16
  on restoration. These declared unit charges represent resources
  separate from CPU. The serving hit counts are measured once.
- Charge eight points per measured process CPU second, including
  history generation, native searches, training, qualification, direct
  ranking, feature extraction when used, evaluation, candidate serving
  and monitoring. Direct history controls pay their ranking cost but
  receive the records free. Exclude shared terminal trace generation,
  common baseline computation, ordinary unchanged service, imports,
  archiving, analysis and independent rechecks. Charge candidate
  serving CPU even though LRU service would also require computation.
  In stress triple unit charges and use 24 points per second on
  the larger of CPU and elapsed time per measured step. Report
  collection CPU and elapsed separately, including all comparison arms.
- Do not impute, retry failed probes or replace seeds. A crash or a
  lost receipt stops the comparison. Retain prior records and require
  an explicit amendment before any new attempt. Cache outcomes must
  replay exactly. Clocks are observations and cannot be remeasured
  from an archive.

## H3. What would support a claim?

Use public `ReuseOutcome` and `assess_reuse` with explicit per-job
counts for the seven direct policies, the original, reinvestment and
no-change controls. Reserve four settings for two regimes and the
gated and ungated questions, ten contrasts and two price cases, giving
80 simultaneous two-sided paired Student intervals at family error
0.05. Net = mean signed incremental hits minus every charge including
amortized setup. A positive result requires **every** adjusted lower
limit strictly above 0.25 point per job under both prices for the
gated policy. A robust result must hold in both regimes. Report means,
bounds, realized switches and restorations, pair and final action
disagreement, training attempts and adoption counts. Conditional
effects, challenger wins and raw quality cannot waive a failed gate.

With 24 histories, skewed results and correlated applications may make
Student intervals unreliable. A separate preregistered replication on
representative independent traces and actual host costs is required
before generalizing an effect. Keep E2E-009 inconclusive in its absence.
