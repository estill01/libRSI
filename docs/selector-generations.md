# What survives a second selector change?

The [two-generation example](../examples/selector_generations.py) is a
deliberately favorable engineering fixture. Its synthetic cases, seeds and
prices make it easy to trace which gains a later revision keeps. It is
separate from the registered studies and supplies no evidence of general
improvement on new workloads.

Run it from an installed checkout with an empty, disposable profile.
The example authorizes real local changes to that profile's search selector.

```sh
python examples/selector_generations.py --data-dir ./selector-demo
```

The profile retains both native decisions. `comparison.json` records every
final probe, score and comparison. The three entries in each row's `probes`
list correspond to the original selector, first revision and second revision
in that order.

## What changes between generations

Each downstream task has peaks at `0.5 ± radius` and a supplied incumbent
score. The selector gets two probes. The midpoint scores nine. The relative
improvement over a strong incumbent (4.5) differs from that over a weak one
(2.5), so the selector can make different choices for its second probe.
Local search moves a quarter of the interval. The quadratic method tries
the boundary.

The first generation sees narrow peaks (radii 0.22 to 0.28) with both
incumbent strengths. The second sees wide peaks (radii 0.47 to 0.50) with
weak incumbents. In each generation two seeded random challengers compete
against the current revision on four development tasks. The proposal search
uses seeds 3 and 4 respectively. Only the downstream search is adaptive.
The lower bound on improvement in mean quality gain per probe must clear
0.05. The native gates include an independent measurement review, four
fresh qualification tasks and four more verification tasks. A failed
adoption stops the exercise. The next pass reopens the profile and starts
from its actual serving revision.

All 60 case payloads are distinct. The three selector snapshots are sealed
before any final measurements. A common panel of 24 fresh tasks mixes the
three regimes equally. Three additional disjoint panels have four tasks per
regime. Their finite paired differences describe exactly these cases. All
tasks come from one designed family.

## Accounting

Each configuration on a cohort costs one evaluation. Each task costs one
compute unit plus one per probe. Every native pass has a separate reserve
in a shared ledger. The ledger settles against the pass's reported usage,
including unsuccessful challengers and the independent gates. The final
audit charges all three snapshots on all four panels.

| Work | Evaluations | Compute units |
| --- | ---: | ---: |
| First adoption | 12 | 144 |
| Second adoption | 12 | 144 |
| Final comparison | 12 | 324 |
| Total | 36 | 612 |

Each evaluation and each compute unit is priced at 0.01 synthetic quality
points. Time is reported separately. No model calls or dollar charges are
used. The only credited benefit is the sum of changes in best quality
against the original selector on the 24 mixed tasks. The panel scores
already reflect the same two-probe allowance for each selector.

`net_vs_initial` deducts adoption costs through that generation and the
entire final audit. `net_after_all_work` deducts the full 6.48 points from
each snapshot's gross gain. These are alternative ways of valuing the same
observations. Adding generation gains would count the mixed tasks twice.

## Worked outcome

Both revisions passed their own gates. The first improved on the original
by 0.456 quality points per probe in qualification. The second improved on
the first by 0.123 on its different qualification cohort. Comparing both
with the original on the same mixed tasks showed a loss between generations.

| Revision | Gross mixed gain | Net through that adoption plus audit | Net after all work | Net after all work at double price |
| --- | ---: | ---: | ---: | ---: |
| First | 12.538 | 7.618 | 6.058 | −0.422 |
| Second | 7.258 | 0.778 | 0.778 | −5.702 |

On the 24 mixed tasks, the second revision beat the first eight times,
tied eight times and lost eight times. The separate panels explain why.
Both revisions chose local probes on narrow peaks with a strong incumbent.
With a weak incumbent the second revision switched back to the boundary.
That recovered the original performance on wide peaks, but erased the first
revision's advantage on narrow peaks. The loss there outweighed the recovery.
Doubling the illustrative prices erased both net gains.

## Could two fixed probes do as well?

**Yes, on this designed family.** This is a post hoc calculation from
the scoring rule and [recorded probe choices](https://github.com/estill01/libRSI/blob/main/tests/test_audit_selector_generations.py).
It adds no measurements and changes neither adoption.

The score at position `x` with radius `r` is
`10 − ((abs(x − 0.5) − r) / r)²`. Each selector first probes 0.5,
worth nine, then probes 0.25, 0.75 or 1. By symmetry 0.25 and 0.75
are worth the same. Consider a [fixed direct rule](contextual-recursion.md#test-a-fixed-list-of-probes)
that always probes **0.25 and 1** without seeing the radius.

* On the narrow range from 0.22 to 0.28 the first probe earns at least
  `10 − (0.03 / 0.22)²`, above 9.98.
* On the wide range from 0.47 to 0.50 the second earns at least
  `10 − (0.03 / 0.47)²`, above 9.995.

The pair therefore beats the midpoint and both supplied incumbents
and covers every second choice in the example. With two mandatory
order-independent probes and the same fallback, it always matches or
beats the selectors' best score. The example's positive net figures
compare with the **original selector**. If the direct rule is already
available at the same probe price, no quality advantage remains to repay
selector training. Charge any cost of discovering or installing the
rule in a real comparison. A different reward family, noisy measurements
or a different stopping rule would require fresh analysis.
