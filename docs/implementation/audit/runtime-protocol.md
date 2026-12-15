# Test the priority decision against actual database files

This is a local evaluation of a framework setting on the framework's own
output. The [example](../../../examples/tune_runtime.py) runs a finite
32-trial search for a package capacity on generated orders. The application
archives its actual answer or its whole search trace as the payload of a
three-transition libRSI run. Each run has a separate SQLite file.
Compression is a host-approved Boolean choice. Uncompressed storage stays
active throughout the example.

## Question and observations so far

When the host can investigate only one of the two archive types, does
choosing an experiment by expected net benefit also select the one that
would save the most file bytes? A preliminary run chose summaries. In
that run six more summaries each saved one 4 KiB page. This motivated
the question. Those six measurements cannot answer it.

Freeze this comparison and the example before looking at the alternative
or at the new orders. Use base installations of the same rebuilt wheel on
CPython 3.12, 3.13 and 3.14 on this Linux machine. Run one copy at a time.
Record each Python and SQLite version. The interpreter repetitions share
generated inputs. They are compatibility checks, not new projects.

## Measure each decision

1. Use the default example to compare both options, and separately
   authorize `run(target="trace")` regardless of the first outcome.
   Keep the two reports. If the default investigation picks a trace, run
   the explicit summary investigation as well to obtain its price.
   Preserve holds and failures. No replacement of observed panels.
2. Profile 16 summary files and four traces. Forecast 400 such periods,
   using the default 10% of removable file length above an empty database.
   Quote up to 24 trial calls plus twelve subsequent comparisons at the
   largest profiled file size for that type. Only the prospective price
   affects selection. Use eight development and four qualification
   searches, then six separate matched checks when qualified. These are
   the example's inputs with indices below 46.
3. Separately test **both** representations on the same 48 new order sets,
   indices 50 through 97 inclusive. Compare default and compressed storage
   on each. Alternate the first representation by parity and vary the first
   compression setting in two-pair blocks to balance ordering. Recreate
   every file. Retain file length, write and reopen durations, evidence
   root, payload checksum and integrity status. Require a clean SQLite
   integrity check, agreement of page count times page width with file
   length, equal state identities and exact recovery of the supplied bytes.
   Stop on any discrepancy. Do not feed any of these results to the planner.
4. Sum the matched reductions in file length for each type, retaining ties
   and losses. At the proposed volume of 6,400 summaries or 1,600 traces,
   multiply the **mean observed reduction** by that volume and subtract
   all the example files used to make the corresponding decision, including
   the initial schema, both profile samples, all actual trial files and any
   six-pair follow-up. A refused change earns no operating credit and keeps
   its costs. Compare the selected option, the separately qualified
   alternative, and doing nothing (zero). Report the file totals of the
   separate evaluation panel outside each original decision.
5. Report per-arm median write and reopen times and the count of slower
   reopens. Report the elapsed time for the complete example, which
   includes search and planning. Never convert timings into bytes or
   claim a speedup from file size. A host with latency objectives needs
   additional explicit checks.

## Interpretation

The accounting unit is the final length in bytes of one closed SQLite
file per archived run. It excludes filesystem allocation, metadata,
temporary journals, the number of physical bytes written, retention time,
bandwidth, energy and CPU costs. The resulting break-even counts are
in file volume only. This is a chosen synthetic workload on one machine.
The reported means describe the complete specified panel. Repeated
orders and machine timing do not support population confidence claims.
The exercise tests an opportunity ranking and one storage setting.
It cannot answer whether recursive optimization generally pays.
