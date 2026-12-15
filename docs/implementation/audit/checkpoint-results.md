# When direct checkpoint selection leaves too little to gain

**Keep interval 32 on this ordinary workload if the alternative is paying for the registered selector comparison.** Even a policy with the complete future log and the correct interruption law could save at most 26.51 bytes per use on average over that free rule. At 2,048 uses it would still fall short of the minimum setup bill by 274,443 bytes. The earliest volume at which the arithmetic allows a gain is 12,400 uses. Actual learning could take longer to pay or never pay.

Frequent interruptions change the opportunity. Against interval 8, the stronger of the two fixed rules in this setting, a positive expected gain is impossible through 246 uses. At 2,048 uses it remains unresolved. **No learned policy was fitted or shown to profit.** These limits apply to a specific way of testing a new selector.

## Cost of the decision

The [preregistered comparison](checkpoint-ceiling.md) requires three distinct probes per selector on each of six source logs. For each log the calculation lets both selectors buy the three cheapest correct executions, even if that choice could never lead to qualification. Those 36 calls and their checks cost at least **328,742 logical bytes**. All other learning costs are set to zero.

| Direct option | Interval retained | Setup calls | Setup bytes | Extra bytes the selector must cover |
| --- | ---: | ---: | ---: | ---: |
| Fixed 8 | 8 | 0 | 0 | 328,742 |
| Fixed 32 | 32 | 0 | 0 | 328,742 |
| Small grid | 32 | 6 | 65,227 | 263,515 |
| Reinvest | 32 | 36 | 649,203 | −320,461 |

The two grids bought the same choice available for free. Matching 36 calls gave the large grid an invoice 320,461 bytes above the selector floor. That explains why even the one-use comparison against this grid leaves room for a gain. It would be misleading to stop there when the host can simply use 32.

## Decisions before faults

Each log gets one interval from 1 through 32 before any interruptions. The calculation gives the hypothetical selector exact knowledge of the payload and the probabilities of future faults. The primary bound averages the optimal expected work across the 32 fixed terminal payloads, separately for each fault law. Every direct option keeps the interval chosen before terminal measurement.

All savings are in logical bytes. The first possible use count requires strictly positive net savings. The last two columns give the upper limit on total gain relative to the named direct option after subtracting the difference in setup bills. Negative values rule out an advantage. Positive values leave it unresolved. Rounding is for display only.

| Faults | Direct option | Maximum mean saving per use | First possible count | Net at 1 | Net at 2,048 |
| --- | --- | ---: | ---: | ---: | ---: |
| Ordinary | Fixed 8 | 4,210.48 | 79 | −324,532 | +8,294,331 |
| Ordinary | Fixed 32 | 26.51 | 12,400 | −328,715 | −274,443 |
| Ordinary | Small grid | 26.51 | 9,940 | −263,488 | −209,216 |
| Ordinary | Reinvest | 26.51 | 1 | +320,488 | +374,760 |
| Frequent | Fixed 8 | 1,333.75 | 247 | −327,408 | +2,402,785 |
| Frequent | Fixed 32 | 2,063.01 | 160 | −326,679 | +3,896,306 |
| Frequent | Small grid | 2,063.01 | 128 | −261,452 | +3,961,533 |
| Frequent | Reinvest | 2,063.01 | 1 | +322,524 | +4,545,509 |

## What hindsight changes

The secondary calculation grants access to every actual interruption offset before choosing a setting. On the ordinary traces the gap against fixed 32 rises from 26.51 to 273.91 bytes per use. At 2,048 uses the upper limit changes sign. This comparison includes the difference between the measured fault draws and the probability model. It cannot isolate the value of knowing the future.

| Faults | Direct option | Maximum mean saving per use | First possible count | Net at 1 | Net at 2,048 |
| --- | --- | ---: | ---: | ---: | ---: |
| Ordinary | Fixed 8 | 4,309.56 | 77 | −324,432 | +8,497,242 |
| Ordinary | Fixed 32 | 273.91 | 1,201 | −328,468 | +232,218 |
| Ordinary | Small grid | 273.91 | 963 | −263,241 | +297,445 |
| Ordinary | Reinvest | 273.91 | 1 | +320,735 | +881,421 |
| Frequent | Fixed 8 | 1,611.53 | 204 | −327,130 | +2,971,674 |
| Frequent | Fixed 32 | 2,365.00 | 140 | −326,377 | +4,514,778 |
| Frequent | Small grid | 2,365.00 | 112 | −261,150 | +4,580,005 |
| Frequent | Reinvest | 2,365.00 | 1 | +322,826 | +5,163,981 |

These results price the [offline rollup](../../batching-application.md) under a fixed uniform mix of generated logs. The primary calculation redraws faults from the specified laws. The secondary one repeats the measured trace mix. Neither establishes a population effect, a forecast of customer traffic or general recursive benefit. The floor can change with caching, fewer probes, shared checks or previously acquired results. Different fault signals or a policy that adjusts during a log require a new bound.

## Evidence and checks

One collection ran from Git archive `6dd322a8a0fc190b6351c12e39cab0cae23286ba` on Linux x86-64 with CPython 3.12.14, SQLite 3.53.1 and the frozen dependencies. There were no failed invocations, retries, exclusions or protocol amendments. The 70 traces included six source logs and two fault regimes on each terminal log. All 2,240 executions matched their SQLite checks and the independent prefix accounting. Research work totaled 35,227,620 bytes plus 8,067,552 bytes of verification. The collector used 3.93 seconds elapsed and 3.89 seconds CPU, with peak resident memory of 34,940 KiB. These measurements exclude environment preparation and replay.

The [complete archive](evidence/checkpoint-ceiling.json.gz) retains each invoice, input identity, fault list, checkpoint digest and exact expected cost. The [report](evidence/checkpoint-report.json) records every endpoint as an integer or fraction.

From the repository root, use Python 3.12 or later to run the [independent checker](recheck_ceiling.py). It uses only the standard library and reads the two retained files.

~~~bash
python -I -S docs/implementation/audit/recheck_ceiling.py
~~~

The checker rejects a change to either file. It rebuilds the raw readings, counts ordered sequences of interruption gaps, and enumerates every possible triple of setup probes. It finds each volume threshold by integer search. This reproduced all 2,240 receipts, all 32 net savings bounds and the full report byte for byte without importing the collector or running the application.

The collector also has its own replay command. It reproduced the same report using the registered probability recurrence and closed-form thresholds.

~~~bash
evidence=docs/implementation/audit/evidence
pin=1849d06c3c0b61df5226352341d3e73cefacb26ed65277fa6db0a91eaee2a9a7
python -I -S benchmarks/recursion/ceiling.py \
  --check "$evidence/checkpoint-ceiling.json.gz" --sha256 "$pin" \
  | cmp - "$evidence/checkpoint-report.json"
~~~

For a fresh collection, export the registered commit into a clean directory and use an environment with its frozen dependencies. Preserve each output directory.

~~~bash
work=$(mktemp -d)
mkdir "$work/src"
git archive --format=tar 6dd322a8a0fc190b6351c12e39cab0cae23286ba \
  | tar -xf - -C "$work/src"
(
  cd "$work/src"
  PYTHONPATH=src:. LITELLM_LOCAL_MODEL_COST_MAP=True python -B -m benchmarks.recursion.ceiling \
    --run "$work/ceiling.json.gz" > "$work/report.json"
)
~~~

The [subsequent sensitivity analysis](restore-rule.md) adds all fixed
intervals, a rule based on prior restore counts and explicit monitoring costs.
It uses the same observations after opening the registered results.
