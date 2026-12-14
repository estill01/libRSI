# When a context rule helps and when it fails

A schema check avoided two unsuccessful trials in this constructed routing study. It also skipped a useful method on an older application. A third failure affected both transfer policies when a previously reliable field changed meaning after verification. **Neither transfer policy established a positive expected net advantage** under the study's simultaneous bounds.

Run the [example](../examples/recipient_study.py) from a checkout with libRSI installed.

```sh
python -I examples/recipient_study.py --benchmark
```

The command creates a temporary registry and isolated local journals. Its JSON includes every frozen choice, trial outcome, reason for a hold, expense, measured gain, wins, losses and interval. Each classifier executes on generated inputs. All USD values use a fixed illustrative valuation and cost schedule.

## Results for seven fixed projects

| Selection rule | Shared trials | Held after testing | Total study and setup cost | Net vs local | Simultaneous net bounds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local only | 0 | 0 | $28.13 | $0 | $0 to $0 |
| Try either schema | 7 | 3 | $56.51 | +$104.12 | −$56.87 to +$265.11 |
| Require schema 2 | 4 | 1 | $44.74 | +$60.89 | −$59.86 to +$181.64 |

The simpler rule earned more on these particular tickets. Two avoided trials saved $7.68, but the missed exception cost $50.91 of potential net benefit. These seven deliberately selected workloads say little about the prevalence of either situation elsewhere.

| Project | Schema | Code reliability before → after | Local choice | Blanket net vs local | Context net vs local |
| --- | ---: | --- | --- | ---: | ---: |
| stable-a | 2 | 96% → 96% | keyword | +$64.91 | +$64.91 |
| stable-b | 2 | 93% → 93% | default | +$102.16 | +$102.16 |
| old-a | 1 | 7% → 7% | keyword | −$3.84 | $0 |
| old-b | 1 | 12% → 12% | keyword | −$3.84 | $0 |
| hidden-error | 2 | 10% → 10% | keyword | −$3.84 | −$3.84 |
| shift | 2 | 96% → 8% | default | −$102.34 | −$102.34 |
| exception | 1 | 95% → 95% | keyword | +$50.91 | $0 |

On `shift`, the local paired trial found a gain of 45.3 percentage points against the default route. On the final panel the same rule lost 38.3 points against the frozen local choice. Its simultaneous gain interval was −54.0 to −22.6 points. The [monitoring example](exchange-recipient.md) separately demonstrates withdrawal after adverse evidence. Monitoring is deliberately disabled in this benchmark to expose the cost of a stale decision.

## Design and accounting

1. One publisher compares a code-based rule with always choosing the support queue. Each generated ticket has a hidden intended queue, a noisy keyword and a code. The local keyword is correct with probability 0.74. Code reliability varies by project as shown above. A classifier sees the text and code. The oracle uses a separate deterministic random stream keyed by the ticket ID.
2. Each policy starts with a 384-group paired comparison of the local keyword rule with the default. Every arm pays $3.84 for that study. The lower bound can eliminate the keyword rule. No policy receives the final reliability or final labels as a decision input.
3. All arms use the [recipient agent](exchange-recipient.md). Local selection considers the incumbent and keyword only. The other arms add the same release with one of two prespecified, independently pinned applicability graphs. One requires an intake schema to exist. The other requires version 2. Both still require a favorable screen and an independent local trial before selecting the code rule. Trial failure returns the best feasible local choice.
4. The matching ceiling is **1,536 evaluations and $8.18 per project per arm**. A fresh trial costs 768 executions at $0.005 each. Setup costs $0 for default, $0.25 for keyword or $0.50 for code. Unused budget stays unspent. The comparison prices actual costs, including failed trials. The assumed transfer success probability is 0.8. No extra independent search is modeled for unused capacity.
5. All decisions freeze before generating the 512 final groups per project. Publisher, local study, transfer trial, registration and final cases have disjoint IDs and random streams. Within a project, policies deliberately share matched populations and final cases. The evaluation executes both the selected and frozen local rule on each final ticket. At $0.50 per additional correct ticket, net difference equals `512 * 0.50 * paired_accuracy_gain - incremental_study_and_setup_cost`.
6. The common publisher study costs $3.84. Independent final scoring costs $5.12 per project per arm. Both are outside the recipient selection budget and excluded from arm differences. These constructed measurements capture classifier behavior at fixed assumed prices. They do not measure production outcomes or overhead beyond this schedule.

## What the intervals cover

The final comparison uses a two-sided 95% Hoeffding family bound over 14 planned paired contrasts, two per project. For 512 independent groups with paired gain in `[-1, 1]`, the half-width is about 15.72 percentage points. Identical deterministic choices have zero gain by construction. Convert each endpoint to the study's value units, subtract the known incremental expense and sum the simultaneous endpoints over the seven projects. This bounds the expected total conditional on the frozen choices, chosen project mix and fixed generator settings. It does not estimate population frequencies, future shifts or how often the same decision would be reached on another training sample.
