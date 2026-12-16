# When a better search strategy loses to a simpler use of history

**For these generated cache workloads, try the historical leader and
its best complement first.** Learning which probes to try helped compared
with ordinary adaptive search, even when that search reinvested the
whole setup budget. The learned strategy never established a net
advantage over the strongest direct controls. When traffic changed
between tuning and use, a single historical recommendation had a
measurable advantage over the learned strategy.

[Prospective design](protocol.md) · [Development screen](screen.md) ·
[All 80 comparisons](report.json) · [Independent reconstruction](verify.py) ·
[Native replay](replay.py)

## What improved and what stayed fixed

A host can run two experiments on an earlier batch of reads before
selecting a cache policy. The incumbent is least recently used (LRU)
eviction. An outer libRSI grid search tested 18 ways of choosing those
experiments. Each method used request statistics to retrieve similar
past experiments, then predicted two useful probes. [The implementation](cache_screen.py)
used leave-one-out replay on twelve complete development searches.
The selected proposal strategy ran inside later libRSI searches. This
is one level of search over the host's optimizer. It neither edits the
native adaptive portfolio nor evaluates deeper recursion.

- **21 of 24 independent histories** passed both six-job preliminary
  panels against ordinary adaptive search. Two proposals lost the first
  check and one lost the second. All three streams retained ordinary
  search and paid in full. The main comparison includes all 24.
- After setup, each stream encountered 168 new jobs. Each job had a
  tuning window followed by two serving windows, each of 192 requests.
  An ordinary job reused the generator parameters with fresh requests.
  In the shifted scenario the parameters changed at service. The same
  4,032 decisions were assessed under both scenarios.
- Compared with ordinary search, the gated strategy changed the unordered
  probe set **3,405 times** and the selected policy **2,013 times**.
  Compared with the greedy memory rule those counts were 2,138 and 881.
  The action includes the decision to keep LRU.

## Was it worthwhile?

Each cell is the **gated strategy minus the named control**, averaged
over all streams after nominal charges. Units are the value of one
additional cache hit per job. Brackets give simultaneous two-sided
95% Student limits with adjustment across both regimes, two questions,
ten controls and two price assumptions. These are estimates on generated
histories with a common implementation. There were 24 paired observations
per contrast, irrespective of the number of jobs.

| Comparator | Ordinary requests | Changed requests |
|---|---:|---:|
| Leave LRU active | +31.839 [27.254, 36.424] | +9.104 [5.364, 12.844] |
| Adaptive, two probes | +12.918 [8.577, 17.258] | +5.291 [2.494, 8.089] |
| Adaptive reinvestment, three probes | +7.326 [2.883, 11.768] | +3.841 [0.624, 7.057] |
| Expert pair | −0.218 [−4.640, 4.204] | +6.291 [3.421, 9.160] |
| Historical leader alone | +2.525 [−2.012, 7.061] | **−4.231 [−7.050, −1.413]** |
| Top two historical scores | −1.233 [−5.971, 3.505] | −2.223 [−4.973, 0.528] |
| Leader plus best addition | −2.679 [−7.100, 1.742] | **−3.792 [−6.272, −1.312]** |
| Two from the closest job | −1.666 [−6.285, 2.952] | +0.261 [−2.743, 3.265] |
| Greedy pair on three neighbors | −1.423 [−5.916, 3.069] | −0.669 [−3.454, 2.117] |
| Three probes on three neighbors | −2.088 [−6.192, 2.017] | +1.092 [−1.739, 3.924] |

At triple prices using the larger clock at each step, the lower limits
against adaptive reinvestment stayed above the required 0.25 points,
at +2.885 and +0.622. Against the one-probe historical leader the shifted
upper limit was −1.946. **Neither regime passed the full economic test.**
On ordinary traffic the point advantage of the greedy pair remains
uncertain. The data support no claim that it always beats learning.

## What a decline, switch or restoration cost

Across the 24 histories the research process paid for 2,592 development
evaluations, 1,440 qualification and confirmation evaluations, and
432 cached proposal assessments including ties and losses. The final
two-probe searches cost another 8,064 evaluations. Adaptive reinvestment
spent the same 12,096 full evaluations on current jobs alone. The
historical leader returned two probes per job and the greedy pair one.
Both received the same development histories for free and paid for
ranking them. CPU, changes and monitoring are separate charges.

Gated searches switched away from LRU on 2,834 jobs. After monitoring the
first serving window, 231 restored LRU on ordinary traffic and 1,049 did
so after the shift. The first window's losses always count. The second
contributes zero after restoration. Gross hit gains of 32.358 and 9.636
became 31.839 and 9.104 points per job after charging all attempts.

**Among the 21 adopting streams only**, observed net value was 33.724
versus 34.454 for the greedy pair on ordinary traffic and 9.803 versus
12.929 after the shift. Selection into this subset can bias a comparison.
In the separately registered offline comparison using all 24 proposals
regardless of rejection, the ungated challenger differed from the greedy
pair by −0.725 [−1.874, 0.425] and −2.950 [−4.988, −0.912]. A rejected
proposal's offline performance cannot override the earlier decision.

### Additional diagnostics after opening the results

In 21 of the 24 training histories, the individual leader inserted new
objects at the least recent position. It used lifetime frequency in the
other three. Under changed traffic the one-probe rule lost hits on 706
first windows and tied on 171 switched jobs. The gated policy had 886
such losses and 163 ties. The corresponding total gains over LRU on
the first window were +14,651 and +2,972 hits. On the second they were
+40,210 and +35,879. These observations describe the measured decisions.
They do not identify a causal contribution from any single feature.

Would paying for history reverse the means? Even charging the historical
controls an additional **entire recursive setup bill**, including every
proposal and both panels, adds at most 0.130 nominal points per job in
any stream here. The shifted point deficit against the leader exceeds
four. This extra check uses existing bills and supplies no new trials.

## Can cheaper computation close the gap?

The [sensitivity check](sensitivity.py) uses the same 4,032 decisions in
each regime, including the three declined histories. Give the learned
arm all its costs back, even the charges for switching and monitoring.
Charge the pair chosen from history the **higher** registered rate.
For these choices, any nonnegative learning bill and any price for the
pair up to the higher rate can only reduce this advantage.

| Points per job | Ordinary | Shifted |
|---|---:|---:|
| Learning before charges | 32.358 | 9.636 |
| Historical pair after higher charges | 33.727 | 12.082 |
| Most learning can gain over the pair | −1.368 | −2.446 |
| Further gross benefit just to tie the +0.25 requirement | 1.618 | 2.696 |

The two deficits have the same sign. Even a mixture of these two
observed averages misses the threshold. A speedup alone cannot fix
these choices. A new policy would have to choose better, see a
different workload or face different economic terms.

One possible change is to use the historical pair when a proposed
selector fails qualification. Substitute the pair's measured bill on
those three histories while retaining **all** the failed setup costs.
The nominal gap against always using the pair shrinks from −2.679 to
−0.655 on ordinary traffic and from −3.792 to −2.751 after the shift.
At the higher prices it is still −0.911 and −3.010. This is a
counterfactual using the alternatives already measured on the same jobs.

These [exploratory results](sensitivity.json) have no new confidence
bounds. They do not revise the original decision or establish the
performance of a replacement policy on future traffic. Reproduce from
the checkout with `python -B -m docs.implementation.operations.recursion.sensitivity --check`.

## How to inspect the evidence

The [design and screen](https://github.com/estill01/libRSI/commit/283061d6a6b843e7bf42210299890ff1daa90eff)
preceded [source outcomes](screen.json.gz). Setup ran from a clean
[collector archive](https://github.com/estill01/libRSI/commit/8c91d3711967635037b60eef6843ec03eae887cc).
The [24 frozen histories](setup.jsonl.gz) and [analysis code](cache_report.py)
were committed at
[d5335c8](https://github.com/estill01/libRSI/commit/d5335c80e50b6d3efca57c9e381608cf94de745b)
before collecting [terminal decisions and observations](terminal.jsonl.gz)
from that archive. One CPython 3.12.14 run on Linux x86-64 used 1.463
seconds CPU and 1.508 elapsed for setup, then 37.444 CPU and 37.594
elapsed for all terminal arms. These are collection clocks, separate
from each policy's own costs. No study jobs were dropped, retried or
replaced. No design amendments were needed.

Each compressed trial file starts with its predecessor's digest, then
one JSON object per stream or job and a closing timing record. Look up
`trial/7` in setup for a declined revision and its two panel margins.
For `trial/7/job/0`, the gated strategy therefore used the terminal
`original` row. The ungated comparison used `challenger`. In each row,
`trials` records every policy and score, `action` the selected policy
and `observed` the later hit counts actually credited. The separate
`reference` array gives both LRU results. Clocks are CPU and elapsed
nanoseconds. Tuning decisions are shared across traffic regimes.

From the checkout root, the first check requires only Python 3.12's
standard library. The others use the project environment.

```sh
python -ISB docs/implementation/operations/recursion/verify.py
PYTHONPATH=src:. python -B -m docs.implementation.operations.recursion.replay
python -B -m pytest -q tests/test_operations_cache_study.py
```

The independent checker pins the protocol, code and receipt bytes,
regenerates workloads, counts hits with a separate cache implementation,
refits strategies, prices the decisions and integrates the Student
density independently. It reconciled 432 complete tables and 504 outer
proposals including the screen, 85,824 panel and terminal probes,
98,862 candidate serving windows and all 80 intervals. Native replay
required the adaptive portfolio to propose each of 20,736 actions across
8,352 searches before supplying the corresponding stored score. It
also reproduced the report byte for byte. Eight focused tests checked
edge cases and rejection of altered evidence. None of these checks
attests to the original host clocks.

For a new measurement, use the frozen implementation with a new output
directory. Inspect the new setup decision and retain its hash before
terminal collection. Repeating a seed supplies no independent evidence.

```sh
export PYTHONPATH=src:.
study=docs.implementation.operations.recursion
out=$(mktemp -d)
python -B -m "$study.cache_collect" setup "$out/setup.gz"
first=$(sha256sum "$out/setup.gz" | cut -d ' ' -f1)
python -B -m "$study.cache_collect" terminal "$out/terminal.gz" --setup "$out/setup.gz" --expect "$first"
second=$(sha256sum "$out/terminal.gz" | cut -d ' ' -f1)
python -B -m "$study.cache_report" "$out/setup.gz" "$first" "$out/terminal.gz" "$second" "$out/report.json"
```

## Next evidence needed

Keep E2E-009 **inconclusive**. The gains over adaptive search measure
a package of prior history, feature-based retrieval and learning. They
cannot isolate the incremental value of optimizing the strategy when
direct history reuse is available. On a new workload, evaluate strong
memory controls at the adoption gate itself and check drift before a
switch. Require useful simultaneous lower bounds against feasible
alternatives and independent replication on representative host traces
with measured costs. This finite menu, single machine, hypothetical
prices and cold-start batches cannot establish field benefit.
