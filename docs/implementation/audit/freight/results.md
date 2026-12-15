# What the shipping example cost

**The cost history helped decide when to stop. A known good setting still
won.** On the [registered workflow](protocol.md) at `68a1ea7`, the learned
screen would have funded 24 of 48 investigations. The cost of the whole
research stream fell from 26.534 to 19.076 seconds. After applying
the observed batched service costs at the registered volumes, projected
net time saved increased by 5.163 seconds. Directly specifying the known
one-pass settings won on every window.

These are 48 synthetic windows on one Linux host, with shared code and
related workloads. We measured 6,336 trial calls and checked 36,864
service answers against SQL. The 12 processes took 26.659 seconds in
total. We did **not** run the millions of future requests in the projection.
The direct control assumes the developer already knows and trusts the
best setting in each two-option menu.

## Which decisions changed?

Thirty-six windows had at least one earlier complete investigation with
the same scope, runtime and work structure. In all 36 the learned estimate
was closer to the actual dispatch bill. No ties. Median absolute error
fell from 69.848 ms to 4.027 ms. For six cold matches it fell from 612.640
to 70.466 ms. For 30 warm matches it fell from 68.536 to 3.414 ms.
Cold versus warm refers to the statistical imports at dispatch.

The lab ran all 48 comparisons under its own permission. The history policy
received a timing only where it would also have run the comparison. Of
the 24 it would have skipped, 15 failed the inclusive check through dispatch.
**Nine skipped settings passed that check.** Seven of those still paid off
as fixed settings after the service comparison and all costs. One paid off
using batched lookup. A conservative estimate can miss real gains.

## Net time by application

Each cell is **projected seconds saved versus leaving the application
unchanged**, summed over all windows in its row, including holds. The fixed
and batch columns include investigation costs. The direct column assumes
free prior knowledge. Negative numbers mean time lost.

Operation | Uses per window | Windows | Funded with history | Direct | Fixed, callback estimate | Fixed, history | Batch, callback estimate | Batch, history
--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---:
Item counts | 2,400 | 18 | 6 | 5.81 | −8.80 | −7.47 | −9.63 | −7.63
Item counts | 240,000 | 6 | 6 | 190.71 | 189.06 | 189.06 | 154.90 | 154.90
Largest charge | 2,400 | 18 | 6 | 0.21 | −10.60 | −7.43 | −10.60 | −7.43
Largest charge | 240,000 | 6 | 6 | 12.38 | 11.11 | 11.11 | −20.99 | −21.00
Total | | 48 | 24 | 209.11 | 180.77 | 185.27 | 113.68 | 118.84

Every long-window highest-charge setting passed the original comparison.
At service time the median gain was 6.80 µs per request with the setting
held fixed. Including construction, resolution and dispatch of 24 requests
per lookup changed that to a **loss of 13.73 µs per request**. All six
windows lost time at that rate. Item counting had room for
the lookup cost. On those six long windows the median gain was 131.51 µs
per request with the setting held fixed and 108.71 µs with lookup.

The history policy improved the batch projection over the callback screen
by 1.910, 1.748 and 1.506 seconds on CPython 3.12.14, 3.13.5 and 3.14.10.
A different load, mix, price or order can change both the choice and the
cost. This is a comparison on the same dispatches. It supplies no
independent field evidence for general transfer.

## Costs and recheck

Across the 48 measured windows, dispatch took 10.869 seconds. Startup and
process initialization took 5.780, fixture creation 0.125, profiling 1.630,
capture 1.307, independent answers 0.161, preparation 1.056, the two
screens 0.126 and 0.113, report review 0.073 and service evaluation 4.205
seconds. The remaining worker overhead is charged once per worker.
The history policy saves work only after the screening point. Its estimate
excludes the host's separate setup and verification expenses.

Run `python -ISB docs/implementation/audit/freight/score.py` from the
checkout to replay the [retained receipts](observations.json.gz) using
the standard library. The [focused controls](../../../../tests/test_audit_freight.py)
also try dropping time, using a skipped trial as history and omitting a
service measurement. The receipts are bound to this version of the example
and collector. Use the [registered revision](protocol.md) for new timed runs.
