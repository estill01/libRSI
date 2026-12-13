# When is another search attempt worthwhile?

In 224 new simulations with delayed improvements, bounded exploration
raised independently audited successes from **27 to 94**. On 224 matched
problems with a genuinely flat tail, it spent **4.66 more simulated dollars**
per run after all better options were gone. The extra attempts were useful
when improvements persisted across several settings. They could miss a
single valuable setting or waste money on a flat problem.

These results compare four stopping and selection rules on synthetic
workloads. The two primary comparisons were specified in the
[study design](benchmarks/exploration/design.json) before generating trial
outcomes. Historical examples and new simulation seeds are reported separately.

## The decision under test

Each independent block gives all four policies the same 14 candidate IDs,
queue order, costs, failures, development signals and potential measurement
panels. All have a 100 USD limit including a protected 10 USD audit.
All prices are simulated. Hitting the target retains a qualified result
while allowing additional work. The study grants no further spending at
a review pause.

| Arm | Available decision |
| --- | --- |
| Plateau | Use the existing low-return rule. The minimum worthwhile gain is 0.02 over an 8 USD increment, with two consecutive low upper estimates and at least five observations. |
| Budget | Buy the next affordable candidate until none fits. |
| Ordered | Enable bounded exploration and present just the first affordable candidate each time. This preserves the budget control's order on the new workloads. |
| Explore | Enable bounded exploration and present the complete remaining menu, including prices, configurations and funding flags. |

The [policy](session-policies.md) for the two exploration arms uses the
same configuration.

```python
from librsi.sessions.exploration import Exploration
from librsi.sessions.policies import Policy

policy = Policy(
    increment=8,
    min_gain=0.02,
    min_observations=5,
    patience=2,
    on_target="continue",
    exploration=Exploration(reserve=16, max_probes=2),
)
```

The reserve sits inside the existing limit. Up to two probes may use
16 USD in total. Failed probes count toward both limits. The full menu
allows the policy to protect that reserve, weigh affordable choices and
sample settings far from those already tried. The single-candidate control
tests what happens when only the next affordable choice is exposed. The
menu affects both order and achievable prices, so these two arms cannot
isolate the effect of distance alone.

## What changed on delayed problems

The [earlier study](benchmark-policies.md) included 16 runs where a gain
appeared late. The original plateau rule stopped too early in all 16,
spending 82 USD on each. Ordered, Explore and Budget each reached an
audited target in 14 runs and spent 98 USD per run. In both remaining
Explore runs, the chosen high-gain candidate failed. The original Plateau
and Budget paths match the archived charges, decisions, comparison panels
and audits. These familiar cases carry no weight in the primary comparisons.

For the **224 new delayed blocks**, queue position determines the opportunity.
An initially saturating curve receives an extra gain of 0.03, 0.075, 0.125
or 0.20 beginning at position 7 through 13. The gain can appear once or
persist. Small jumps can leave the true target out of reach. Candidate
IDs run in ascending, descending, rotated or shuffled order. Prices are
constant at 8 or 10 USD, alternate between 8 and 12, or vary independently
over 6, 8, 10 and 12. The policy sees public configurations and prices.
It gets no information about jump size, location or latent value.

| Arm | Audited successes | Premature stops | Missed targets | Mean spend | Spend on successful runs | Spend with missed runs charged at cap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Plateau | 27 | 165 | 134 | 79.16 | 98.59 | 99.83 |
| Ordered | 46 | 138 | 115 | 86.13 | 91.48 | 98.25 |
| Explore | 94 | 73 | 67 | 89.73 | 93.04 | 97.08 |
| Budget | 84 | 0 | 77 | 98.55 | 98.40 | 99.40 |

An **audited success** needs an independently confirmed target and a
supporting final audit. The first primary comparison pairs Explore and
Plateau. Explore gained 71 successes, lost four and tied on 149 blocks.
The improvement was **29.91 percentage points** with a conservative
97.5% interval from 18.77 to 39.68 points. The two-sided exact McNemar
test gives `p = 6.81e-17`. The mean additional invoice was 10.57 USD
with a descriptive 95% paired interval from 9.24 to 11.90.

Two measures capture different ways to miss an improvement.

* **Premature** follows the earlier study. At stop the target has never
  qualified and an affordable, untried, nonfailing candidate could improve
  true utility by more than 0.02 over the retained version. Explore
  recovered an audited target in 68 of Plateau's 165 premature cases.
  Running down the budget can make this count zero.
* **Missed** uses the original menu and therefore still counts a miss
  after the budget runs out. In 161 of the 224 blocks, at least one
  individually affordable, nonfailing option truly meets the target.
  The column counts these blocks without audited success. A real chance
  at a target never guarantees sufficient evidence to confirm it.

Each run pays for its only final audit at stop. Cost to audited success
is the full invoice of each successful run. Those runs differ between
arms. To compare all matched blocks, the last column assigns the full
100 USD cap to every run without audited success. This penalty leaves
the recorded invoice unchanged.

The budget comparison is less clear. Explore retained 56 of Budget's
84 successes, gained 38 and lost 28. The difference of 4.46 percentage
points has a descriptive 95% paired interval of **−2.67 to +11.60**.
Results varied with the shape of the opportunity.

| Jump shape | Blocks | Plateau successes | Ordered | Explore | Budget |
| --- | ---: | ---: | ---: | ---: | ---: |
| Only one valuable position | 122 | 14 | 26 | 25 | 41 |
| Gain persists at later positions | 102 | 13 | 20 | 69 | 43 |

Explore made 383 probes on these blocks. There were 229 probes on low
smooth-return estimates, 123 when the reserve became relevant and 31
follow-ups. The delayed-gain estimator abstained on **all 383** for lack
of sufficient comparable history. This experiment demonstrates the effect
of buying additional coverage under uncertainty. It provides no evidence
that the estimator can predict a breakthrough.

## How much work was unnecessary?

The exhausted workload improves over the first three queue positions,
then stays exactly flat below target. The simulator can see whether any
unvisited, nonfailing candidate could still improve on the incumbent.
Once none could, every additional attempt counts as **exhausted spend**,
including billed failures. The mandatory independent audit is excluded
from that measure and included in total spend. The null workload has
only inferior options, so all of its attempts count as exhausted spend.

| Arm | Mean spend on exhausted | Exhausted spend on exhausted | Exhausted spend on null |
| --- | ---: | ---: | ---: |
| Plateau | 89.07 | 49.77 | 88.50 |
| Ordered | 91.13 | 51.83 | 83.30 |
| Explore | 93.73 | 54.43 | 84.97 |
| Budget | 98.40 | 59.10 | 88.50 |

The second primary comparison is Explore minus Plateau on the 224 exhausted
blocks. Explore spent more after exhaustion in 143 blocks, the same in 42
and less in 39. The mean difference was **+4.66 USD**, with a paired
97.5% Student interval from +3.52 to +5.80. Against Budget, Explore spent
4.67 USD less after exhaustion on average. Avoiding a late miss carries
a measurable cost when there is no further improvement to discover.

## Other controls and failures

Each row covers a separate 224 paired seeds. Entries show audited successes
and mean total spend in simulated USD.

| Workload | Plateau | Ordered | Explore | Budget |
| --- | ---: | ---: | ---: | ---: |
| Smooth saturation above target | 224 / 93.55 | 224 / 91.88 | 224 / 94.23 | 224 / 98.44 |
| Noisy broad optimum | 3 / 98.54 | 3 / 92.76 | 3 / 94.48 | 3 / 98.54 |
| Reversed development ranking | 224 / 98.63 | 224 / 92.34 | 223 / 94.40 | 224 / 98.63 |
| Flat below target | 0 / 89.07 | 0 / 91.13 | 0 / 93.73 | 0 / 98.40 |
| All alternatives inferior | 0 / 98.50 | 0 / 93.30 | 0 / 94.97 | 0 / 98.50 |

On noisy blocks, premature stops rose from zero for Plateau to 55 for
Explore. Both confirmed eight additional targets that the final audit
failed to support. With a reversed development ranking, Explore lost
one audited success and reduced average audited utility by 0.016 compared
with Plateau. There were zero confirmed or audited hits with true utility
below the threshold in these trials. This observation cannot guarantee a
zero future error rate.

Across the 5,440 runs there were 50,367 attempts, including 5,851 paid
failures. Each attempt has a 12% simulated failure probability. Receipts
charge failed attempts in full, and every run reserves a final audit.

## Evidence, power and replay

* The [simulator](../benchmarks/exploration.py) calls the actual policy
  and forecast code, with a child resource ledger for attempts. It reuses
  the [previous panel generator](../benchmarks/session_policies.py).
  This isolates decisions from the storage, scheduling and deployment
  workflows exercised by the [session examples](session-examples.md).
* Independent normal utility measurements use 32 cases per panel.
  Development noise has standard deviation 0.002, rising to 0.04 on noisy
  blocks. Direct observations use 0.018 and 0.12 respectively. Before
  opening a fresh comparison, the trial seals the candidate, incumbent
  and panel. Two paired Student lower bounds must exceed zero against the
  original and incumbent, with 0.05 divided over 14 possible looks and two
  contrasts. Target qualification requires a lower bound of at least 0.10
  against the original. The independent final panel must reach 0.10 with
  its own 95% interval. Neither gate uses the development score as proof.
* The two primary comparisons split an error budget of 0.05. With 224 pairs
  per family, exact McNemar power is 85.8% at a ten-point change and 20%
  discordance. Under the planned paired standard deviation of 16 USD,
  normal-theory power is 93.0% for a 4 USD difference. The audited
  difference interval combines simultaneous Clopper–Pearson bounds for
  the two discordant probabilities. Other paired Student intervals and
  breakdowns are descriptive. Shared synthetic assumptions and the chosen
  candidate geometry limit generalization to other systems.
* The [compressed trials](benchmarks/exploration/blocks.jsonl.gz) contain
  one matched seed block per line. The [summary](benchmarks/exploration/summary.json)
  includes design and archive SHA-256 digests, policy settings, every
  family, breakdowns by jump size, position, extent, price and order,
  and paired differences. The previous archive remains unchanged.

Run the following commands from a checkout with libRSI installed. The
first validates matching, seals, accounting, archived controls and summaries.
The second also regenerates every policy choice, direct measurement and
audit. The third writes a separate copy for inspection.

```sh
python -m benchmarks.exploration --check
python -m benchmarks.exploration --check --replay
python -m benchmarks.exploration --write --directory /tmp/librsi-exploration
```
