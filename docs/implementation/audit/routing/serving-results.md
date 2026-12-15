# What a faster lookup changes for the application

**Use the simpler rule on this workload.** The latest project check was
substantially faster. All six trials chose the same setting and all
62,208 measured serving answers matched SQLite. On the ordinary mix,
even checking the source on every order could repay the study against
scanning everything. A host rule that builds an index from five items
onward was faster than asking libRSI on each order or batch. The later
verification correctly withheld advice in all three installations.

The [registered experiment](overhead.md) used the same application and
package versions in [two builds](../build-followup.md), on one x86-64
Linux machine. The deployments are hypothetical. The trial was local.
Both the 288 serving stores and the 24 further verification stores are
fresh. Their data repeat across interpreters. The search inputs come
from the [earlier experiment](README.md). Do not count this as another
independent demonstration of learning.

## E-27 · Same choices under two builds

Each row summarizes twelve paired blocks, with 12 orders per block. Each
method occupies all six timing positions once per block. The first two
columns of times show the older and newer mean microseconds per order,
including advice and execution. Savings are the *reduction in overhead*
after subtracting time for the identical in-memory rule on each build.
Intervals use all 66 registered comparisons. Each reduction was positive
on all twelve blocks.

Python | Mix | Individual, old → new | Saved [interval] | Batch, old → new | Saved [interval]
---|---|---:|---:|---:|---:
3.12 | Ordinary | 735.7 → 150.4 | 584.6 [524.9, 644.3] | 154.5 → 57.0 | 96.8 [87.3, 106.2]
3.13 | Ordinary | 694.2 → 133.0 | 560.7 [541.4, 580.1] | 150.0 → 55.7 | 93.8 [86.0, 101.6]
3.14 | Ordinary | 819.2 → 119.8 | 698.7 [665.4, 732.0] | 171.6 → 50.6 | 120.4 [109.6, 131.2]
3.12 | Changed | 955.6 → 348.1 | 613.7 [574.9, 652.4] | 347.6 → 252.5 | 101.2 [83.5, 119.0]
3.13 | Changed | 893.1 → 348.5 | 544.0 [530.0, 558.0] | 360.5 → 271.8 | 88.1 [79.3, 96.8]
3.14 | Changed | 994.0 → 290.0 | 694.8 [639.2, 750.5] | 346.9 → 221.8 | 115.9 [97.4, 134.4]

At 50,000 ordinary orders the simultaneous lower net versus always
scanning was +0.73 to +3.31 seconds with individual advice and +5.41
to +7.29 with a ready batch. This charges the full 1.59–1.79 second
study once. Always indexing took 26.6–28.8 µs per order. The rule at
five took 20.9–22.6 µs. Applying the learned rule as a fixed conditional
took 20.8–22.8 µs. It produced the same decisions as the rule at five
on ordinary orders and the adjusted intervals for their difference
all included zero.

The changed mix adds lengths 5, 16 and 96. The learned rule indexes
only lengths 8 through 72. On length 96 its conservative fallback scans
480 movements for *each* item. Even as a fixed conditional, this rule
lost to the simple one in 12 of 12 blocks on every interpreter, by
166–209 µs on average. No mode on either mix had positive lower net
against **all** three direct controls. A smaller lookup overhead cannot
repair that choice. The direct rule is an offline comparator. Outside
the observed range it would still need its own qualification.

## E-28 · Later checks on the installed application

The [public follow-up](../../../tuning-followup.md) used 24 independent
stores with twelve simultaneous requests each. Every one of 3,456 calls
per interpreter, covering three repeats on four paths, passed the SQLite
answer check. There were 72 lookups, covering 396 indexed and 468 scan
choices. Follow-up batch timing includes constructing cases, resolving
the original trial and checking the direct function. These are different
orders, grouping and timing boundaries from E-27.

Each cell below is in seconds. The native comparison uses six contrasts,
prices the original study and new data, and charges new work through
measurement. The full clock adds follow-up planning, final scoring,
serialization and independent API verification. The external comparison
also adjusts across the three interpreters. Positive lower net favors
the advised path over the control at 50,000 ordinary orders.

Python | Native cost | Full cost | Scan, native | Scan, full clock only | Scan, full + adjustment | Index, full + adjustment | Rule at five, full + adjustment
---|---:|---:|---:|---:|---:|---:|---:
3.12 | 5.661 | 6.618 | +0.656 | −0.301 | −0.371 | −9.254 | −9.507
3.13 | 5.744 | 6.657 | +2.534 | +1.621 | +1.588 | −8.669 | −8.920
3.14 | 4.570 | 5.419 | +1.749 | +0.901 | +0.835 | −6.509 | −7.680

Holding the interval fixed isolates a material difference. On Python
3.12 the additional 0.957 seconds alone erase the gain against a scan.
With both adjustments the first whole order repaying the bill versus
a scan is 52,966, 40,370 and 43,327 respectively. Neither direct control
has a repayment point. On changed orders the advised path lost to all
three controls on every store. The full adjusted net against a scan
was −8.63, −7.62 and −6.66 seconds. Each possible future bears the whole
cost separately. No application was changed.

## E-31 · Check the two-probe decision without spending a target call

The same base installations also ran the [scheduling consumer](../scheduling/pair_consumer.py).
All three reconciled the 112 development observations, compared 13
pairs and produced the same decision digest. At 50 future jobs, the
scenario charges the original exhaustive setup of 31.14774508 points,
0.1 per executed probe and 0.001 per cached pair calculation. The
direct choices already have the development data. No new CPU time for
the direct screen is priced. Against the leader, the top two, and the
leader with its best addition, the fitted net per job was −0.648,
−0.548 and −0.623 points. The last control selected the same two actions
in reverse order. The consumer declined the proposal with both calls
still available. These are conditional costs and a [development diagnostic](../scheduling/complement.md).
No new target scores, savings or transferable gains were observed.

## Inspect the observations

The [compressed record](../evidence/serving-bab6fae.json.gz) includes the
159 ordered events, all six installation inventories, native receipts,
timed blocks and method vectors, three later measurement bundles, smoke
checks and scheduling decisions. The [packer](pack_overhead.py) checks
byte-exact reconstruction of the seven raw files. Their order and
SHA-256 digests are bound to this run. The [independent checker](review_serving.py)
uses the Python standard library. It recreates orders and expected sums,
verifies the original decisions and group boundaries, reconciles costs
and independently recomputes paired intervals, holds and control comparisons.

~~~sh
python -ISB docs/implementation/audit/routing/review_serving.py
~~~

The output contains all effects, limits, wins, losses, ties and repayment
points. Use the [build guide](../build-followup.md) for new measurements.
The checker can establish internal consistency of the retained data.
It cannot authenticate a machine clock, recover the timings of repeats
that were reduced to medians, or establish independence outside this
design. The measured project is a single Python file on a warm local
filesystem. Waiting for a batch, memory pressure, deployment, continuing
monitoring and external service delays require separate measurements.
