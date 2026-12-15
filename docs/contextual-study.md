# When does improving the search selector pay?

In this offline experiment, a selector trained and independently checked on
related work repaid its full evaluation bill **on average after 512 uses with
a stable ordering of options**. Under a shared lifetime budget the mean
advantage over ordinary adaptive search was **+0.90 simulated units per use**
with an adjusted interval of **[+0.43, +1.38]**. Only 59 of 128 independent
training runs won. When the ordering reversed after qualification, the same
procedure lost **−0.81 [−1.08, −0.54]** per use.

**The comparator matters.** A [later analysis](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/direct-results.md)
used the same observations to price simpler rules. Trying just the first
two options beat the contextual procedure in all 128 stable streams at
the shared cap. After the reversal, trying both ends and following the
stronger one beat it in all 128 streams. These comparisons came after the
original result and add no independent trials. The positive finding above
is relative to default adaptive search. Include [direct controls](contextual-recursion.md#require-a-stronger-direct-comparison)
before spending on a new comparison.

The 512-use comparison was an exploratory follow-up prompted by the primary
study. In the original study, through 128 uses, **neither checked procedure
demonstrated a positive net advantage over adaptive search**. The conservative
economic screen avoided much of the short-run expense but also missed the
stable long-run opportunity. In both studies, these are synthetic evaluation
units. Wall time, engineering cost and deployment risk require separate prices.

For a new deployment, estimate the number of uses before the task
distribution changes, then compare expected gross value per use against
the amortized cost of training and independent checks. Where options may
be reordered, monitor realized gains against a contemporaneous default.
Prior qualification provided little protection after an unseen reversal.

## What was compared

One use is one new optimization problem. Each independent block starts with
an empty memory. The procedure being improved is the policy that chooses
which native search method proposes the next option. A second level learns
candidate selector configurations from history and tests how they change
downstream search outcomes. The final selector stays fixed across future
uses. There is no language model training, online deployment or claim about adding
more recursion levels.

| Arm | How the selector is chosen | Source and discovery bill |
|---|---|---|
| Adaptive | Native adaptive selector with default settings | Zero |
| Transfer | First compatible learned revision, with no prospective check | 36 |
| Contextual | Screen up to two revisions and require independent qualification and confirmation | 36 plus up to 180 |
| Economic | Apply a conservative reuse forecast before the same prospective checks | 36 plus up to 180 |

All learned arms pay for 12 fresh historical tasks with three calls each,
alternating grid, random and adaptive search. `StrategyMemory.observe` receives
the measured trajectories. `propose` sees a development task description and
no target outcomes. With no compatible revision the default selector remains
in use and the history is still billed. Unchecked transfer measures the
cost and risk of skipping prospective checks.

`optimize_contextual` screens admitted revisions on four development tasks
against the default, then takes just the best positive candidate to 12
qualification tasks and 12 different confirmation tasks. Both comparisons
must have a positive lower bound on paired utility gain, using two-sided
Student intervals at 0.025 per stage. Every selector comparison gets three
calls per task. With two revisions the full discovery bill is
`3 × (3 × 4 + 2 × 12 + 2 × 12) = 180`. Early stops keep all accrued costs.
Failure at either stage restores the default.

The contextual control uses an explicitly optimistic forecasting prior of
one gain unit for 128 uses throughout both studies. This covers every
possible quote and isolates the statistical checks. The economic arm uses
the actual horizon in one period, with zero discount and risk adjustment.
It requires a conservative historical benefit estimate to exceed the
prospective evaluation quote. By then the source bill has already been paid.
The final endpoint charges that bill in every learned arm, including cases
where the forecast advises against spending more.

## What counts as repayment

A full unit of task gain is worth 10 and each black-box evaluation costs 1.
A search keeps its best observed gain, with an available fallback worth zero.
For horizon `H`, every arm receives a maximum lifetime allowance of
`36 + 180 + 3H`. Two ways of spending it answer different questions.

* **Matched cap** allows every arm to reinvest unspent setup allowance in
  search. Divide remaining calls evenly across the H tasks, giving one
  extra call to the earliest tasks until the remainder runs out.
* **Matched depth** fixes each target search at three calls. Any setup work
  must earn its cost through better choices at the same search depth.

A search can finish early through exhaustion or stagnation. Unused calls
stay unspent. The observed endpoint is
`(10 × sum of task gains − history − development − qualification − confirmation − test calls) / H`.
All costs are real counts of evaluator calls in the simulated workload.
A positive contrast means higher net value than the comparator. Both arms
can still lose money in these units. For example, on eight ranked tasks at
matched cap, transfer averaged −9.48 versus −13.15 for adaptive. Much of
the difference came from stopping sooner.

## Primary study

The [frozen protocol](benchmarks/contextual/protocol.json) specifies 104
independent histories, selector experiments and held-out panels in each
of five settings. Horizons 8, 32 and 128 use nested prefixes of the same
test panel within a block. The 520 blocks give 12,480 arm runs.
The analysis includes every failed attempt, abstention and fallback.

* **Ranked** offers 24 categorical delivery plans. Most utility is near
  the beginning of the catalog, with a fresh peak and loss curve each time.
  This rewards methods that enumerate from the beginning. It tests a
  transferable ordering convention, a strong assumption for new workloads.
* **Early reversal** inverts the order immediately after history. The
  change is visible to the independent checks.
* **Late reversal** changes the order only on the final test panel,
  after even the confirmation evidence has been frozen.
* **Capacity** chooses an integer stock level, with random demand and
  steeper penalties for shortages than excess.
* **Unrelated** gives the same capacity problem to a learner with a
  dispatch history. The family mismatch blocks transfer.

Each task has a 3% chance of complete outage. Otherwise each option has
an independent 6% failure chance. Failure returns zero and consumes the
call. All arms see the same realized outcomes for a given task and option.

### Net difference per use against adaptive

Each entry is a paired mean and a simultaneous interval. The two budgets
are abbreviated as cap and depth. The [full summaries](benchmarks/contextual/summary.json)
also contain every arm's gain, stage costs, failures and stop reasons, and
the two direct contrasts between learned procedures.

| Setting | Budget | Uses | Contextual | Economic | Transfer |
|---|---|---:|---:|---:|---:|
| ranked | cap | 8 | −10.16 [−10.93, −9.39] | −4.50 [−4.50, −4.50] | +3.67 [+3.19, +4.15] |
| ranked | cap | 32 | −1.72 [−2.30, −1.14] | −0.15 [−0.22, −0.09] | +0.60 [+0.50, +0.71] |
| ranked | cap | 128 | −0.78 [−1.37, −0.19] | −0.29 [−0.39, −0.19] | +1.70 [+1.54, +1.87] |
| ranked | depth | 8 | −22.24 [−23.77, −20.71] | −4.50 [−4.50, −4.50] | −0.90 [−1.40, −0.39] |
| ranked | depth | 32 | −4.27 [−4.87, −3.67] | −1.16 [−1.28, −1.04] | +2.62 [+2.32, +2.91] |
| ranked | depth | 128 | +0.17 [−0.48, +0.82] | −0.22 [−0.39, −0.06] | +3.40 [+3.19, +3.61] |
| early-reversal | cap | 8 | −7.57 [−7.93, −7.21] | −4.50 [−4.50, −4.50] | −1.38 [−2.02, −0.74] |
| early-reversal | cap | 32 | −1.04 [−1.28, −0.79] | −0.25 [−0.31, −0.19] | −1.04 [−1.31, −0.77] |
| early-reversal | cap | 128 | −0.38 [−0.44, −0.32] | −0.19 [−0.23, −0.15] | −1.45 [−1.70, −1.21] |
| early-reversal | depth | 8 | −11.08 [−12.46, −9.69] | −4.50 [−4.50, −4.50] | −6.36 [−6.92, −5.79] |
| early-reversal | depth | 32 | −2.77 [−3.12, −2.42] | −1.12 [−1.12, −1.12] | −2.98 [−3.34, −2.63] |
| early-reversal | depth | 128 | −0.69 [−0.78, −0.61] | −0.31 [−0.35, −0.27] | −2.18 [−2.47, −1.89] |
| late-reversal | cap | 8 | −12.33 [−13.31, −11.34] | −4.50 [−4.50, −4.50] | −1.69 [−2.29, −1.08] |
| late-reversal | cap | 32 | −3.50 [−4.08, −2.92] | −0.29 [−0.35, −0.22] | −1.04 [−1.28, −0.79] |
| late-reversal | cap | 128 | −1.41 [−1.81, −1.02] | −0.21 [−0.30, −0.11] | −1.39 [−1.61, −1.17] |
| late-reversal | depth | 8 | −24.81 [−26.82, −22.81] | −4.50 [−4.50, −4.50] | −6.55 [−7.09, −6.00] |
| late-reversal | depth | 32 | −6.83 [−7.57, −6.10] | −1.12 [−1.12, −1.12] | −3.02 [−3.40, −2.65] |
| late-reversal | depth | 128 | −2.34 [−2.78, −1.89] | −0.35 [−0.49, −0.20] | −2.13 [−2.42, −1.84] |
| capacity | cap | 8 | −4.05 [−4.66, −3.44] | −2.23 [−2.52, −1.95] | +2.25 [+1.46, +3.04] |
| capacity | cap | 32 | −0.61 [−0.70, −0.51] | −0.23 [−0.27, −0.19] | −0.24 [−0.34, −0.14] |
| capacity | cap | 128 | −0.33 [−0.39, −0.27] | −0.11 [−0.12, −0.09] | −0.45 [−0.53, −0.36] |
| capacity | depth | 8 | −13.33 [−15.09, −11.56] | −4.50 [−4.50, −4.50] | −5.17 [−5.52, −4.82] |
| capacity | depth | 32 | −3.33 [−3.77, −2.89] | −1.12 [−1.12, −1.12] | −1.86 [−2.06, −1.65] |
| capacity | depth | 128 | −0.83 [−0.94, −0.72] | −0.28 [−0.28, −0.28] | −1.00 [−1.13, −0.88] |
| unrelated | cap | 8 | −2.13 [−2.39, −1.88] | −2.13 [−2.39, −1.88] | −2.13 [−2.39, −1.88] |
| unrelated | cap | 32 | −0.22 [−0.26, −0.19] | −0.22 [−0.26, −0.19] | −0.22 [−0.26, −0.19] |
| unrelated | cap | 128 | −0.11 [−0.13, −0.09] | −0.11 [−0.13, −0.09] | −0.11 [−0.13, −0.09] |
| unrelated | depth | 8 | −4.50 [−4.50, −4.50] | −4.50 [−4.50, −4.50] | −4.50 [−4.50, −4.50] |
| unrelated | depth | 32 | −1.12 [−1.12, −1.12] | −1.12 [−1.12, −1.12] | −1.12 [−1.12, −1.12] |
| unrelated | depth | 128 | −0.28 [−0.28, −0.28] | −0.28 [−0.28, −0.28] | −0.28 [−0.28, −0.28] |

On stable ranked tasks, the unchecked revision was already beneficial at
32 uses with matched depth. It lost when ordering changed. At 128 uses with
an early reversal, qualification rejected every revision. This saved
+1.49 [+1.18, +1.80] per use relative to unchecked transfer at matched depth,
but still left a 0.69 setup loss against adaptive. With a late reversal,
48 of 104 candidates passed both checks before the change. All 104
unrelated histories yielded no proposals. At matched depth their loss is
exactly the source bill divided by the horizon.

## Separate exploratory follow-up

The primary results left the stable ranked effect at 128 uses unresolved
at fixed depth. Before measuring further, a
[second protocol](benchmarks/contextual/followup/protocol.json) fixed a
512-use horizon, stable ranking and hidden reversal, with 128 new blocks
per setting. Seeds 1001–1128 are disjoint from the original 1–104.
There was no pooling, retuning or reuse of primary training observations.
This adds 256 blocks and 2,048 arm runs.

| Setting | Budget | Uses | Contextual | Economic | Transfer |
|---|---|---:|---:|---:|---:|
| ranked | cap | 512 | +0.9045 [+0.4332, +1.3758] | −0.0152 [−0.1968, +0.1664] | +2.9932 [+2.8706, +3.1158] |
| ranked | depth | 512 | +1.3132 [+0.8254, +1.8011] | +0.0879 [−0.1172, +0.2930] | +3.5650 [+3.4394, +3.6906] |
| late-reversal | cap | 512 | −0.8110 [−1.0787, −0.5434] | −0.0220 [−0.0439, −0.0001] | −1.7503 [−1.9157, −1.5850] |
| late-reversal | depth | 512 | −1.1083 [−1.3839, −0.8327] | −0.0874 [−0.1188, −0.0561] | −1.9990 [−2.1802, −1.8179] |

The per-use improvement from contextual selection was positive under both
budgets on stable work, but neither lower bound cleared the prespecified
one-unit practical threshold. Under the matched cap it won 59 blocks and
lost 69. The large gains when checks passed outweighed more frequent
small setup losses. Economic screening admitted only nine ranked
comparisons and six qualified. Both of its stable contrasts against
adaptive remain inconclusive. Its small negative cap contrast under
reversal has an upper bound barely below zero and is especially sensitive
to the interval assumptions.

The [follow-up summaries](benchmarks/contextual/followup/summary.json)
show the trade-off against unchecked transfer. With the shared cap,
the checked selector trailed transfer by 2.09 [1.62, 2.55] per stable
use and recovered 0.94 [0.66, 1.22] per use under reversal. This benefit
under drift was insufficient to catch adaptive.

### Break-even calculation

At fixed search depth, the incremental gross value per use is ten times
the mean task-gain difference. To break even at a given horizon it must
cover the average setup bill divided by uses. Below are the actual
stable ranked means, including trials in which no improvement qualified.

| Uses | Arm | Source | Development | Qualification | Confirmation | Required per use | Observed gross difference | Net difference |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 128 | Transfer | 36 | 0 | 0 | 0 | 0.281 | 3.680 | +3.399 |
| 128 | Contextual | 36 | 36 | 69.92 | 48.46 | 1.487 | 1.659 | +0.172 |
| 128 | Economic | 36 | 1.73 | 3.46 | 2.08 | 0.338 | 0.114 | −0.224 |
| 512 | Transfer | 36 | 0 | 0 | 0 | 0.070 | 3.635 | +3.565 |
| 512 | Contextual | 36 | 36 | 67.50 | 47.25 | 0.365 | 1.678 | +1.313 |
| 512 | Economic | 36 | 2.53 | 5.06 | 4.50 | 0.094 | 0.182 | +0.088 |

For the 512-use contextual result, mean setup of 186.75 divided by 1.678
gives a descriptive break-even estimate of **111.3 uses**. The independent
128-use means imply 114.8 uses, with an interval for net benefit that still
includes zero. These ratios assume the same effectiveness and expenditure at
a different horizon. They cannot establish a guaranteed crossover or a
threshold for one future deployment. No amount of reuse covers positive
setup when incremental gross value stays negative.

The 512-use contextual arm at matched depth averaged 16.74 failed setup
calls and 133.55 failed target calls. It retained zero gain on 128.65 of
512 tasks on average. Those outcomes remain in the costs and means above.

Under matched cap, an extra setup call typically displaces a target call.
At 512 uses both adaptive and contextual spent 1,752 calls overall, with
the latter directing 186.75 on average to setup. Their mean task gains
were 0.4419 and 0.5323 respectively. Subtracting setup again would count
it twice. In this regime the cost of learning includes fewer chances to
improve each new task.

## Inference and limits

The independent unit is a block, with a fresh source history each time.
The test uses paired differences of block means. Repeated tasks, nested
horizons and arms sharing a selector never increase the sample size.
Two-sided Student intervals use Bonferroni adjustment over the five
planned contrasts across every setting, horizon and budget within
each study. Those contrasts compare transfer, contextual and economic
against adaptive, contextual against transfer, and economic against
contextual. The family error target is 0.05 separately for the 150
primary and 20 exploratory contrasts. It does not cover the two studies
jointly. Zero inside the interval is inconclusive. Practical superiority
requires the entire interval to be at least +1.

Power calculations use the noncentral Student distribution for a true
one-unit effect against zero. One unit is the cost of an evaluation per
use, or one tenth of maximum gross value. These are planning assumptions.

| Study | Planned paired SD | Minimum blocks per setting at 90% | Used | Planned power | Power if SD 3 | Power if SD 4 |
|---|---:|---:|---:|---:|---:|---:|
| Primary | 2 | 102 | 104 | 91.2% | 38.4% | 13.2% |
| Exploratory | 2.5 | 121 | 128 | 92.2% | 75.2% | 40.3% |

The primary paired SD exceeded two in 22 of 150 contrasts, including 20
at eight uses and two at 32. It reached 5.51. Precision for a one-unit
effect in those cases was lower than planned. All 128-use and 512-use
paired SDs were within their respective assumptions. Student inference is
approximate for skewed block results, especially rare qualifications.
Zero-width intervals describe constant observed differences. Neither
nominal power nor a narrow interval ensures robustness to a new task
family, a different price ratio or a changed deployment distribution.

## Reproduce and inspect

The [implementation](../benchmarks/contextual.py) uses native
`search`, a capped `Ledger`, the selector memory, `optimize_contextual`
and `EvidenceLedger`. Historical, development, qualification, confirmation
and test IDs derive from a digest of version, setting, seed, stage and
index. Search randomness, response curves and availability use separate
streams. The test seal covers every selector, spending decision and the
protocol root before any test evaluation. Fresh independent draws from
finite catalogs can share response curves or all-failure outcomes. No
matching draw was dropped.

The [primary archive](benchmarks/contextual/runs.jsonl.gz) and
[follow-up archive](benchmarks/contextual/followup/runs.jsonl.gz) contain
one JSON record per block. Each includes the source traces, revision and
study identities, evidence seals, selected configurations, forecasts,
stage traces, downstream prefixes and reconciled results. Each trace event
is `[option, gain in thousandths, failure flag]`. Identical deterministic
selector searches use a single longest prefix per task. Each arm pays for
its own prefix. Tests compare directly executed shorter native searches
to those prefixes on both kinds of space.

From the repository root in the locked Python environment, run the
following checks. The original measurements used Python 3.12.14, NumPy
2.5.5 and SciPy 1.18.1.

```sh
python -m pytest -q tests/test_contextual_study.py
python -m benchmarks.contextual --check
python -m benchmarks.contextual --followup --check
python -m benchmarks.contextual --check --replay --workers 3
python -m benchmarks.contextual --followup --check --replay --workers 3
```

The first two benchmark checks verify the registered design, disjoint
source identities, test seals, evaluation accounting, complete block order,
uncompressed record digest and all statistical summaries. Replay repeats
the native searches and compares every unrounded record. To create separate
archives use `--output /tmp/contextual-primary` or
`--followup --output /tmp/contextual-followup` in place of `--check`.

| Study | SHA-256 of canonical protocol | SHA-256 of uncompressed JSON lines |
|---|---|---|
| Primary | `705a06f69d5b49e1c6cc4173b85b3fa321b9bc28532c25763db20e9a09943f66` | `18b815ede7fd2b39fd2ed2cc7564a3bd2cf6ce08d976dae8a2876935b91248c8` |
| Follow-up | `1c7362d15c0d486163d9153518f448708dcc1f2ca2dc5791d6ec7c069a25c0fe` | `a3570e40254a34b074786172519a556206bae8843b47d2967a4cd128520fe6e6` |
