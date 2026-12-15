# Stockroom operation study, design 1

This plan precedes the study run. Extend the [existing inventory application](../../../../examples/stockroom/run.py)
and its independent SQLite witness. The earlier demonstration found that an
index can help for large requests and hurt for small ones. Our question is
whether selecting a cutoff repays its cost against a cheap hand-written
rule, with demand including both kinds of request.

## Host and available information

Use an instance method behind the existing synchronous
[`prepare_operation`](../../../tuning-operation.md) wire interface. The
component owns the movement histories in memory. Send store and order
identifiers in a fixed operation version, plus an integer cutoff. Verify
each ordered answer including duplicates and missing items with a separate
SQLite reference. The operation itself may consult only the requested
store, requested items and proposed setting. Report wall time and callback
counts. A host clock starts before generating traffic, preparing data,
building references and planning. It ends after checking the returned
advice. No activation or live customer workload is involved.

* Use the existing 480-movement generator with new store numbers. Six orders
  per store form a single statistical group with equal weight in its panel.
  In the mixed distribution use order sizes 1, 2, 3, 4, 8, 72. In the
  small-order distribution use 1, 1, 1, 2, 3, 8. Vary item lists across
  repeated sizes. The single-item requests are protected. Report their
  dispatch separately and require correct answers on every case.
* Use distinct six-store mixed panels starting at stores 72000 and 72100 for
  the two traffic windows. Development uses six stores starting at 72200,
  qualification six at 72300. Fresh verification uses twelve mixed stores
  starting at 72400 and twelve small-order stores starting at 72500.
  Never tune from the verification observations or retry the family for a
  favorable outcome. Retain holds, ties and negative projections.
* Register the scan incumbent and six settings. A cutoff of 1 always indexes.
  Other cutoffs are 2, 3, 4, 8 and 72. Each chooses the index at or above the
  specified number of items and scans below it. Use the native grid and
  recommendation-only path with a separate comparison against the scan,
  always-index and a fixed cutoff of 3. Three is a strong inexpensive rule
  because indexing adds dictionary operations to one pass over the changes.
  It also tests a tie if search returns exactly this rule.
* Measure the registered operation including local request/reply processing.
  Use the median of three calls at each point. Cap main work at 2,700
  callbacks (756 development, 216 qualification, at most 1,728 verification).
  Keep observation calls and preparation costs separate. Search has no model
  or paid service and authorization stops at local measurement.

## Decision rules

Run the existing opportunity screen before search. Require comparable
measured support in both activity windows, use the lower of their forecasts
and preserve any resulting abstention. Declare an investigation estimate of
10 seconds, an equal allowance and a first-pass recovery assumption of 50%
over 10,000 such periods. These are planning assumptions. The hard limit
here counts calls, not wall seconds.

Require native paired qualification before opening either verification
panel. Charge all internal elapsed work through measurement, with one
second of savings and one second of cost valued equally. Use the native
family-adjusted paired bounds at the default 5% family error allowance.
A use represents one request at the store mean. The initial horizon is
100,000 uses. Reprice at 1,000, 100,000 and 1,000,000 uses using the
complete host clock in place of the internal clock. Also show sensitivity
to an extra microsecond per use. Compare each panel and control
independently. A recommendation requires every native gate, including
strictly positive lower net value against every control. A favorable
scenario cannot reverse an earlier hold.

Report the actual callbacks, any outcome disagreements and protected
single-item dispatch by setting and phase. The host policy also withholds
deployment if the chosen setting indexes single-item orders. Time includes
the local protocol and conditional dispatch. It excludes imports, integration
labor, maintenance, network delay and applying the advice. A deployed
system would need its own authority, cost model and protected-service
checks. There is one generated family and one local run. Between-machine
reproducibility, causal benefit on production systems and global optimality
remain open.
