# Can the last recovery count make a new checkpoint selector unnecessary?

**At 2,048 logs a simple rule excludes a strict expected gain from the registered selector comparison through 30 changes of fault law, if observing recoveries is free.** With 1,024 logical bytes of setup and 16 bytes per log for monitoring, the same conclusion holds through eight changes. Both figures assume the host can use the last completed log before choosing the next interval.

This is a **post hoc sensitivity analysis** of the [retained measurements](evidence/checkpoint-ceiling.json.gz). The [registered results](checkpoint-results.md) still leave frequent interruptions unresolved against the four original controls. We inspected those results before choosing the rule, the additional controls and the example costs. There are no fresh evaluation logs or measured policy gains here.

## Which fixed intervals matter?

Keep the [protocol](checkpoint-ceiling.md) and change the available direct option. Let `g(l,b)` be the expected logical bytes for interval `b` above the lowest expected cost for that payload under fault law `l`, averaged uniformly over the 32 payloads. The hypothetical selector knows the payload and current law before choosing once per log. It cannot see future faults. Even this selector must recover at least 328,742 bytes for 36 checked setup calls. All its other costs are zero.

At zero direct setup cost exactly three of the 32 legal fixed intervals per law exclude a strict gain over 2,048 logs. The net column gives the **upper limit on selector savings**. The first possible count requires a strictly positive limit.

| Fault law | Interval | Mean gap per log | Net at 2,048 | First possible count |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 30 | 126.72 | −69,223.30 | 2,595 |
| Ordinary | 31 | 88.15 | −148,220.94 | 3,730 |
| Ordinary | 32 | 26.51 | −274,443.49 | 12,400 |
| Frequent | 14 | 139.03 | −44,002.77 | 2,365 |
| Frequent | 15 | 118.97 | −85,083.99 | 2,764 |
| Frequent | 16 | 136.68 | −48,815.83 | 2,406 |

Interval 15 is the best fixed frequent choice in hindsight. Both registered grids tried 16 on ordinary source logs and retained 32. Treating 16 as independently available for free requires a host that can already choose it. Include the cost of identifying, validating and installing a choice if applicable.

## A rule without advance fault information

Start at 32. After each completed log choose 16 for the next log if more than three checkpoint restores occurred, otherwise choose 32. Ordinary logs have one to three faults. Frequent logs have at least 14, since they span at least 128 readings with gaps at most nine. Each injected fault triggers exactly one restore regardless of interval.

The [rollup](../../../benchmarks/applications/batching.py) reports `restores` in **bytes**. A host needs an event counter. A [small practice check](../../../tests/test_audit_restore_rule.py) observes checkpoint decodes, reconciles byte totals and checks each final aggregate against SQLite. It selects the interval before passing the next fault list to the simulator. The check supplies no production counter or overhead estimate.

For one law over `H` logs, let `a` be the gap for the initial 32 and `b` the gap for later choices. Include the rule's one-time setup `D` and telemetry `T` per log, including the last.

~~~text
selector net ceiling = a + (H − 1) × b + D + H × T − 328742
~~~

For continuous frequent interruptions the initial gap is 2,063.01 bytes. At 2,048 logs up to 46,889.50 bytes of combined direct cost still exclude a gain, about 22.895 bytes per log if setup is free. At zero overhead the first possible count is 2,392. Continuous ordinary traffic gives the fixed 32 result before overhead.

## When the law changes

Fix the law schedule independently of the draws. For each log draw a payload independently and uniformly from the retained mix and fresh faults under that law. A switch costs one log using the previous law's interval. For exactly `K` changes, try both starting laws and charge the first log of each of the `K + 1` alternating runs. Allocate all remaining logs to the visited law with the larger repeat gap. This attains the largest expected gap for that switch count. Taking the maximum through `K` covers every schedule with at most that many switches.

| Rule setup | Per log | Switch limit | Largest net ceiling against the rule |
| ---: | ---: | ---: | ---: |
| 0 | 0 | 24 | −9,702.82 |
| 0 | 0 | 30 | −406.15 |
| 0 | 0 | 31 | +766.41 |
| 1,024 | 16 | 8 | −701.94 |
| 1,024 | 16 | 9 | +470.62 |

**A positive entry leaves at least one schedule unresolved against this rule alone.** Other direct options may still exclude a gain on that schedule. If all fixed intervals are free, beating every one requires between 62 and 1,913 ordinary logs inclusive. For each interval the ceiling is linear in this count. Intersect the 32 strict inequalities, then constrain the run allocation above to this range.

The first schedule leaving every option unresolved needs 34 switches with free monitoring or 13 under the illustrative charges. For example, consider 18 frequent runs separated by 17 ordinary runs, with 62 ordinary logs in total. At zero overhead the ceiling is +833.99 bytes against the rule and +878.44 against the best fixed option. These comparisons allow the strongest fixed alternative for each mix. Use the rule-only bound when the mix is unknown.

## Reproduce the sensitivity

Use Python 3.12 or later from the repository root. The [script](restore_rule.py) checks the compressed archive digest and uses exact fractions from the pre-fault expectations. The [independent checker](recheck_ceiling.py) verifies the underlying receipts separately.

~~~bash
python -I -S docs/implementation/audit/restore_rule.py --switches 24
python -I -S docs/implementation/audit/restore_rule.py --rule-setup 1024 --telemetry 16
python -I -S docs/implementation/audit/restore_rule.py --fixed-setup 500 --json
~~~

Each fixed option pays `--fixed-setup` separately. The maximum direct cost column is the total allowance before charging any overhead. Negative allowances mean the comparison stays open even at zero cost. Use `--json` for exact boundaries.

A cheaper selector contract, cached setup work, changing intervals within a log, delayed or missing counts, overlapping fault patterns or a different payload mix require new calculations. The screen prices logical bytes only. No bound here establishes savings on real traffic, latency, cash costs or general benefits from recursion.
