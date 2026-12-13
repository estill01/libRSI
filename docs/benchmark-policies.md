# A matched study of spending policies

Across 768 synthetic runs, the least-cost policy spent an average of $48.75
and met the target at the independent final audit in 49 of 96 runs. The
adaptive control spent $98 and passed 44 of 96 audits. The plateau policy
stopped too early in **all 16 late-gain runs**. These findings depend on
the simulated workloads, prices, route ordering and priors. They do not
establish savings, profitability or general improvement for a deployed system.

## Replay the evidence

The [experiment](../benchmarks/session_policies.py) calls the library's
[policy and forecasting code](session-policies.md), paired-effect estimator
and transactional session store directly. This isolates the allocation
decision. The [controller examples](session-examples.md) separately exercise
request interpretation, verification, review and recovery.

From the checkout with libRSI installed, run the first command to verify
the published data. The second generates a new copy in a separate directory.

```sh
python -m benchmarks.session_policies --check
python -m benchmarks.session_policies --output /tmp/librsi-policy-study
```

* [Compressed trials](benchmarks/session-policies/runs.json.gz) contain the
  design and one record per family, seed and arm. Each includes the ordered
  attempts, sealing and sample digests, candidate and incumbent IDs, direct
  comparisons, forecast intervals or abstentions, charges, first-hit time,
  stop reason and a separate audit.
* [Summary](benchmarks/session-policies/summary.json) contains the compressed
  file's SHA-256, design digest, results by policy and family, and paired
  differences from both controls. The check verifies the digest, matched
  design, independent cohort IDs and reconciled invoices, replays every trial
  and recalculates the summary. It compares trial content independently of
  compression details.

To inspect the first run and all its charges without rerunning the study,
use the standard library.

```python
import gzip
import json

with gzip.open("docs/benchmarks/session-policies/runs.json.gz", "rt") as stream:
    study = json.load(stream)
run = study["runs"][0]
print(run["family"], run["seed"], run["arm"], run["first"], run["stop"])
for attempt in run["attempts"]:
    print(attempt["x"], attempt["cost"], attempt["failed"], attempt["target_met"])
assert sum(a["cost"] for a in run["attempts"]) + run["audit"]["cost"] == run["cost"]
```

## Common opportunities and scoring

Each arm faces the same 14 candidate IDs, all-in prices, latent utilities,
provider failures and potential observations within a seed and family.
The original system has utility zero. Each run has a $100 lifetime limit
in simulated USD and reserves $10 for a final audit. An odd-numbered local
proposal costs $8 and an even-numbered global proposal costs $12. Each
attempt takes as many simulated seconds as dollars. Failures occur with
probability 0.12 per candidate, incur their full charge and yield no direct
score. All schedules use the same final horizon of 840 seconds.

The six families provide different ways for a policy to succeed or fail.

| Family | Opportunity |
| --- | --- |
| Saturating | Rapid initial improvement followed by smaller gains |
| Deceptive | Development ranking reverses the true effect |
| Noisy | A broad optimum with substantial observation noise |
| Late | Small early gains, then a jump of 0.12 at candidate 12 |
| Shift | The best candidate changes from 3 to 12 at second 240 |
| Null | Every challenger is inferior to the original |

Each family has 16 paired seeds, numbered 1 through 16. A shared
seed-specific population offset ranges from −0.012 to +0.012. Independently
seeded development noise has standard deviation 0.04 for the noisy workload
and 0.002 elsewhere. The policy receives the best observed development gain,
previous failures and confirmation decisions. Only the simulator uses
latent truth to generate outcomes and evaluate decisions.

Before measuring a candidate, the store reserves its charge and records a
seal identifying the comparison. Each successful dispatch gets a fresh
panel of 32 independent normal utility deltas. Their standard deviation
is 0.12 for the noisy family and 0.018 otherwise. Two paired Student
intervals compare the candidate with the original and with the incumbent.
Bonferroni adjustment divides 0.05 by two comparisons and 14 possible
looks. Both lower bounds must exceed zero for qualification. A target hit
also requires the lower bound against the original to reach **0.10**.
A previously qualified target stays protected when comparing replacements.

The independent audit at second 840 compares the selected system to the
original under the final workload using a fresh 32-case panel and a single
95% interval. Its lower bound must reach 0.10 to count as a pass. The audit
never feeds the policy. A run can qualify earlier and miss at audit through
sampling variation or workload change.

## Choices given to each arm

The fixed-order control scans from candidate 1 upward. The adaptive control
starts at 7 and explores neighbors of its best observed development score.
The other six arms start from a common rotation beginning at 4. They can
reorder or stop according to the following rules.

| Arm | Decision |
| --- | --- |
| Budget | Continue in order while another attempt fits. |
| Target | Stop at the first independently qualified target. |
| Least-cost | Rank by cost per estimated success and stop on the first target. |
| Economic | Rank by estimated net benefit and buy only profitable opportunities under the assumed model. |
| Continuous | Use the budget rule with a leased work slot every 60 simulated seconds. |
| Plateau | Seek review when two upper estimates for the next $8 fall below 0.02 gain, subject to the policy's alternative-method check. No continuation is approved. |

The two price classes have declared success priors of 0.55 and 0.65. Expected
gain multiplies the prior by positive headroom to 0.18 above the best
development result. The economic arm assumes three periods of 100 uses,
$1 per utility unit per use and a 10% risk discount. These are illustrative
assumptions. A misleading development signal can bias the economic decision.

The continuous arm uses actual scheduler claims, reservations and settlements
on a simulated clock. When the distribution changes it resets the incumbent
and estimation window while preserving all charges and used candidates.
Other arms run their attempts immediately and exhaust their searches before
the simulated shift. The timing choice deliberately gives the scheduled arm
fresh information about later conditions.

## Results

Each row summarizes 96 runs. Spend includes failures and audits. Hit counts
the first confirmed target, and audit counts a qualifying result at the final
horizon. Gain is the mean independent audit estimate. Lost gain is the mean
gap from the best nonfailing option at the final horizon, including the
original, evaluated with latent truth. An early stop counts as premature
when the target remains unmet and an affordable nonfailing option could
improve the current incumbent's true utility by more than 0.02.

| Arm | Mean spend | Hit | Audit | Gain | Lost gain | Premature | Censored | Failed attempts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed-order | $98.00 | 48 | 32 | 0.0820 | 0.0550 | 0 | 48 | 88 |
| Adaptive | $98.00 | 56 | 44 | 0.0962 | 0.0413 | 0 | 40 | 87 |
| Budget | $98.00 | 62 | 46 | 0.1057 | 0.0303 | 0 | 34 | 88 |
| Target | $60.38 | 62 | 46 | 0.1011 | 0.0347 | 0 | 34 | 52 |
| Least-cost | $48.75 | 62 | 49 | 0.1039 | 0.0327 | 0 | 34 | 42 |
| Economic | $50.67 | 63 | 46 | 0.1004 | 0.0359 | 1 | 33 | 36 |
| Continuous | $98.00 | 62 | 62 | 0.1251 | 0.0110 | 0 | 34 | 88 |
| Plateau | $93.00 | 48 | 32 | 0.0864 | 0.0493 | 16 | 48 | 85 |

Runs without a first hit remain in the data with `first=null`. In the
unconditional comparisons of time and cost to first qualification, these
runs receive a fixed 840-second and $100 penalty. The actual invoice remains
separate. For example, the least-cost arm's mean penalized time and cost
are 307.92 seconds and $45.83. The corresponding adaptive control values
are 366.63 seconds and $58.29.

For each contrast the study computes a within-seed difference, giving each
family equal weight. The summary gives descriptive paired 95% Student
intervals over the 16 seed blocks for both controls. The following contrasts
are against the adaptive control. Negative costs mean lower spend.

| Arm | Mean difference in spend [interval] | Mean difference in audit gain [interval] |
| --- | ---: | ---: |
| Budget | 0 [0, 0] | +0.0094 [+0.0040, +0.0148] |
| Target | −37.63 [−38.11, −37.14] | +0.0048 [−0.0008, +0.0105] |
| Least-cost | −49.25 [−50.77, −47.73] | +0.0076 [+0.0015, +0.0137] |
| Economic | −47.33 [−49.13, −45.54] | +0.0042 [−0.0028, +0.0112] |
| Continuous | 0 [0, 0] | +0.0288 [+0.0233, +0.0344] |
| Plateau | −5.00 [−5.49, −4.51] | −0.0099 [−0.0153, −0.0044] |

These intervals describe variation across simulation seeds within the six
chosen families. With 16 blocks, binary and rare-event contrasts are
especially uncertain. The intervals have no simultaneous correction across
the many reported comparisons. Ordering and stopping vary together for
several arms. The study cannot isolate their separate causal contributions.

## Uncertainty and failure modes

Direct intervals covered the true mean in every measured proposal here.
There were zero erroneous positive target decisions and zero definitive
rejections of a true target. A definitive rejection requires the upper bound
to fall below 0.10. Intervals straddling 0.10 count as inconclusive and
failures have no interval. Zero observed errors do not establish a zero
future error rate.

The forecast check asks whether the **next** change in best development
gain fell within the interval quoted before buying the attempt. This
diagnostic has no nominal coverage guarantee. An unavailable forecast
counts as an abstention and stays outside the coverage denominator.
Audit coverage separately asks whether the independent audit interval
covered the latent final mean.

| Arm | Forecasts | Abstentions | Forecast coverage | Audit coverage | Inconclusive comparisons |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed-order | 240 | 624 | 97.1% | 99.0% | 165 |
| Adaptive | 300 | 564 | 96.3% | 95.8% | 156 |
| Budget | 320 | 544 | 90.9% | 94.8% | 154 |
| Target | 128 | 356 | 89.1% | 94.8% | 125 |
| Least-cost | 73 | 358 | 100.0% | 92.7% | 125 |
| Economic | 34 | 348 | 52.9% | 93.8% | 45 |
| Continuous | 256 | 608 | 88.7% | 95.8% | 166 |
| Plateau | 260 | 544 | 94.2% | 95.8% | 154 |

The economic arm produced only 34 usable forecasts, of which 18 covered
the next gain. The plateau arm missed every late-gain target despite an
average forecast coverage above 94%. On the shifted workload the scheduled
arm passed 16 of 16 audits while the immediate arms passed none. These
are reasons to inspect per-family results, hold back independent audit
capacity and require a decision before resuming after a plateau.
