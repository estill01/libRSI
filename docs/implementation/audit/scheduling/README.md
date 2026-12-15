# When improving a scheduling search loses to remembering two rules

**Test the simple history rule first on this scheduling workload.**
Searching for a complementary pair of rules produced a better result
than ordinary adaptive search on the larger problems, including after
reinvesting the same number of evaluations in those problems. Simply
reusing the two rules with the highest individual scores did better.
The frozen revision also failed both qualification gates. No persistent
selector changed. E2E-009 remains inconclusive for transferable benefit.

[Protocol fixed at 1a9b21a](protocol.md) · [Prior decision at af95301](source.md) ·
[Terminal schedules](../evidence/dispatch-target-1a9b21a.json.gz) ·
[All results](../evidence/dispatch-report-1a9b21a.json)

## Three different decisions

- **Pay for a revision and respect the gate.** The new selector retained
  ordinary search. At 50 uses this cost 0.623 points per job compared with
  immediate ordinary search and 2.567 compared with reinvesting the setup
  allowance. The latter adjusted interval was [−4.279, −0.856]. At an
  assumed 300 uses the corresponding penalties are 0.104 and 0.636.
- **Inspect what the rejected proposal would have done.** This separate
  offline challenger used earliest-start dispatch, prioritizing remaining
  count in one search and the smallest duration fraction in another. On
  all 50 larger problems together, it gained 3.311 net points over ordinary
  search and 1.367 over reinvestment. The lower limit against reinvestment
  was only 0.050. None of the five ten-problem groups independently
  cleared that comparator or ordinary search. The later observation
  cannot replace failed qualification.
- **Reuse the best two individual methods.** The historical ranking kept
  the duration fraction and prioritized remaining tail in the second
  search. On raw score it tied the challenger on 40 cases and beat it on
  ten. After costs it beat the challenger on all 50. The challenger
  failed to clear this control at either horizon.

## Relative value of the challenger

Each entry is a paired mean **after** all registered charges, with
two-sided Student limits. Positive favors the challenger. The 300-use
column changes the amortization of the same setup cost and uses fresh
three-call direct measurements on the same 50 problems. It is a projection.
The seven contrasts across 24 settings share an error budget of 0.04.
The two earlier quality panels share another 0.01.

Comparator | 50 uses | Assumed 300 uses
---|---:|---:
Ordinary adaptive | +3.311 [1.316, 5.306] | +3.830 [1.836, 5.825]
Adaptive with reinvestment | +1.367 [0.050, 2.683] | +3.298 [1.574, 5.021]
Expert with reinvestment | +1.654 [0.330, 2.979] | +3.028 [1.636, 4.419]
One expert probe | +5.449 [3.607, 7.291] | +5.968 [4.126, 7.810]
Two expert probes | +2.496 [1.113, 3.878] | +3.015 [1.632, 4.397]
Historical top two | −0.842 [−1.140, −0.544] | −0.323 [−0.621, −0.024]
Unchanged | +7.479 [5.149, 9.808] | +7.998 [5.668, 10.327]

At triple rates with the larger clock, the 50-use challenger mean still
beat ordinary search by 2.058 and adaptive reinvestment by 1.502. It lost
to history by 2.088. Treat the values as scenario points. Quality is
100 times the published lower bound divided by the completion time.
A point is neither one percent less time nor a financial return.

### What if the simple rule had to gather its own history?

The primary comparison gives the direct rule existing observations for
free. Charge it instead for acquiring all eight baseline schedules, 112
candidate checks, 0.185086293 seconds of development CPU and 0.000026780
seconds of ranking CPU. At the registered prices this totals 12.185113073
points. Adding that entire bill to the direct control still leaves the
challenger behind by **0.598** per use [−0.896, −0.300] at 50. At 300
the difference is −0.282 [−0.580, +0.016]. This sensitivity translates
the existing conditional interval by a fixed cost. It does not estimate
variability across different training histories or price a host's
additional approvals, infrastructure or deployment work.

## Limits and checks

This is a finite, shifted workload with related public instance generators.
Training and screening used only problems with up to 480 operations. All
50 larger problems were reserved. The measured policy improves a
**proposal order** through nested libRSI searches. The native strategy
portfolio implementation stays unchanged. A stronger direct rule or
different costs could reverse any of the pairwise gains. No group-level
or field benefit follows from a pooled contrast.

Run from the repository root. The first check uses only the standard
library. It checks the exact inputs and protocol, rebuilds each choice
from job priorities and machine availability, reconstructs the two
rankings, integrates the Student density independently and reconciles all
decisions. The second needs the installed [candidate](../build-current.md).
It tests the adaptive proposal sequences with recorded scores.

```sh
python -IS docs/implementation/audit/scheduling/verify.py
python -IB docs/implementation/audit/scheduling/replay_orders.py
```

There were 1,900 schedule calls, 928 distinct problem and rule pairs and
1,620,625 operations counting every call. Identical witnesses were checked
once per pair and compared byte for byte thereafter. All 170 adaptive
sequences and their 690 trial identities replayed. The larger run took
24.866954205 CPU seconds and 24.981527681 elapsed. Separate from the
research bill these totals include all comparison arms, common baselines
and input loading. No attempts were excluded. Clock readings remain host
observations. The report reproduced byte for byte from the two receipts.

To reanalyze in an empty directory, set `study` to the absolute directory
containing this page. For a fresh observation, replace the two copies
with the collection commands below.

```sh
cp "$study/../evidence/dispatch-source-1a9b21a.json.gz" source.json.gz
cp "$study/../evidence/dispatch-target-1a9b21a.json.gz" target.json.gz
python -IB "$study/estimate.py" source.json.gz target.json.gz report.json
cmp report.json "$study/../evidence/dispatch-report-1a9b21a.json"
```

```sh
python -IB "$study/collect.py" source.json.gz
pin=$(sha256sum source.json.gz | cut -c1-64)
python -IB "$study/collect.py" target.json.gz --source source.json.gz --expect "$pin"
python -IB "$study/estimate.py" source.json.gz target.json.gz report.json
```

The fixed report check applies to the original records. A fresh run
has different clocks. Keep new evidence separate and inspect any change
to the input set, decisions, trial choices or arithmetic.

## Reuse this policy elsewhere

Try [search history](../../../search-history.md) on complete development
tables with one scalar objective and a measured fallback. The [history
replay](history.py) takes eight completed tables, ranks all 14 rules
and reconstructs the proposal and resulting score for every one of the
50 terminal tasks. To reproduce from an installation containing that API,
run `python -IB docs/implementation/audit/scheduling/history.py`.

The 212 evaluations here are lookups of 112 development and 100 held-out
scores. Before supplying a target score, the replay requires the strategy
to propose the same rule at that position. It checks the seed, fresh
provenance, trial score and retained best including the baseline. The
original implementation directly traversed a two-rule grid. The new
implementation proposes the same two points in the 14-rule space.
This is a behavioral check with the same data. It supplies no new
schedules, independent evidence, running time comparison or authorization.

The [development-only comparison](complement.md) checks whether a cheaper
choice would prescribe the same actions. It adds no terminal outcomes.
