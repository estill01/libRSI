# When a context rule helps and when it fails

**Every shared trial in the original seven-project study fell short of qualification.** Requiring schema 2 avoided three trial costs, but both transfer policies still spent more than local selection and chose the same methods. A larger exploratory comparison admitted some useful transfers and one costly mistake after a field changed meaning.

Run the [example](../examples/recipient_study.py) from a checkout with libRSI installed.

```sh
python -I examples/recipient_study.py --benchmark
python -I examples/recipient_study.py --sensitivity
```

Each command creates a temporary registry and isolated local journals. Its JSON lists the frozen choices, trial outcomes, reasons for holds, local ceiling, lower projected increment, expenses, measured gains, wins, losses and intervals. Each classifier executes on generated tickets. All USD amounts use illustrative costs and valuations.

## Original comparison

Each study uses 384 paired groups. All seven projects have 512 fresh final groups apiece.

| Selection rule | Shared trials | Held after testing | Total study and setup cost | Net vs local |
| --- | ---: | ---: | ---: | ---: |
| Local only | 0 | 0 | $28.13 | $0 |
| Try either schema | 7 | 7 | $55.01 | −$26.88 |
| Require schema 2 | 4 | 4 | $43.49 | −$15.36 |

The observed differences equal the extra cost of trials. With identical deterministic choices there is no uncertainty in the final paired gains, conditional on those choices. This says little about how frequently another training sample would produce them.

On `shift`, for instance, the proposed code rule gained 45.3 percentage points against the default on the trial. The local keyword rule had too little support to select, but its upper bound was still high enough to make the apparent lead inconclusive. The agent kept the default. Comparing the transfer's lower bound with the keyword's lower bound would have understated the local alternative's potential. This study now uses the [simultaneous qualification rule](exchange-recipient.md#what-qualifies-after-measurement).

## Exploratory sensitivity

We chose a larger study design **after observing the holds**. This changes study size, cost and the usage horizon together. It cannot isolate the effect of any one change. New random streams produce 2,048 groups per study and 4,096 final uses per project. The project regimes, method set, unit costs, assumptions and decision rule stay fixed.

| Selection rule | Shared trials | Held after testing | Total study and setup cost | Net vs local | Simultaneous net bounds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local only | 0 | 0 | $145.11 | $0 | $0 to $0 |
| Try either schema | 7 | 3 | $289.47 | −$240.36 | −$695.72 to +$215.00 |
| Require schema 2 | 4 | 1 | $227.78 | −$595.67 | −$937.19 to −$254.15 |

| Project | Schema | Code reliability before → after | Local choice | Blanket net vs local | Context net vs local |
| --- | ---: | --- | --- | ---: | ---: |
| stable-a | 2 | 96% → 96% | keyword | +$428.77 | +$428.77 |
| stable-b | 2 | 93% → 93% | keyword | +$350.27 | +$350.27 |
| old-a | 1 | 7% → 7% | keyword | −$20.48 | $0 |
| old-b | 1 | 12% → 12% | keyword | −$20.48 | $0 |
| hidden-error | 2 | 10% → 10% | keyword | −$20.48 | −$20.48 |
| shift | 2 | 96% → 8% | keyword | −$1,354.23 | −$1,354.23 |
| exception | 1 | 95% → 95% | keyword | +$396.27 | $0 |

The schema check avoided two failed trials worth $40.96 and missed the $396.27 improvement on `exception`. On `shift`, the fresh local trial found a gain of 46.1 percentage points against the default. After the unobserved change, that same rule lost 65.1 points against the frozen keyword choice. Both policies admitted it. Monitoring is disabled in both policy comparisons to expose that risk. The [standalone example](exchange-recipient.md) demonstrates withdrawal with a separately funded follow-up.

## Design and accounting

1. A publisher compares a code rule with the default of always choosing the support queue. Each ticket has a hidden intended queue, a noisy keyword and a code. The keyword is correct with probability 0.74. Code reliability varies by project as shown above. The oracle uses a separate deterministic random stream keyed by ticket ID.
2. All arms use the [recipient agent](exchange-recipient.md). Each starts with a paired comparison of keyword against default. The local arm chooses between those two only. The other arms add the same release with independently pinned applicability graphs. One requires an intake schema to exist. The other requires version 2. Both still require a favorable screen and a fresh local trial. Failure returns the best feasible local choice.
3. The host registers all three methods for execution. The local arm cannot independently discover the code method. This isolates the value of adding a specific proposal. It leaves open whether spending unused capacity on independent search would be better. Each policy has the same ceiling within its design. Unused budget stays unspent.
4. One pair costs $0.01 for two executions. Setup costs $0 for default, $0.25 for keyword or $0.50 for code. The screen assumes a transfer success probability of 0.8. Count all actual local study, trial and setup expenses, even for a failed trial. The common publisher study and independent final scoring are outside the selection budget and cancel in the differences.
5. Publisher, local study, transfer trial, registration and final cases have disjoint IDs. Within a project, policies deliberately share matched populations and final cases. Every decision freezes before final labels are generated. Each selected rule and the frozen local rule run on the same final tickets. At $0.50 per additional correct ticket, net difference equals `final_groups * 0.50 * paired_accuracy_gain - incremental_study_and_setup_cost`.

| Per project and arm | Original | Exploratory |
| --- | ---: | ---: |
| Selection evaluation ceiling | 1,536 | 8,192 |
| Selection cost ceiling | $8.18 | $41.46 |
| Local study or fresh trial | $3.84 | $20.48 |
| Final scoring, outside ceiling | $5.12 | $40.96 |

## What the intervals cover

The final comparison uses a two-sided 95% Hoeffding family bound for 14 paired contrasts within each design, two per project. For independent groups with paired gain in `[-1, 1]`, the half-width is about 15.72 percentage points for 512 cases and 5.56 for 4,096. Identical deterministic choices have zero gain by construction. Convert each endpoint to value units, subtract the known incremental expense and sum the simultaneous endpoints over projects.

These intervals describe expected totals conditional on the frozen choices, deliberately selected project mix and generator settings. They do not establish general benefit, protect against future population changes or measure actual production income and overhead.
