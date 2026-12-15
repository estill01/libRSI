# Installed application follow-up

Freeze this protocol and the two runnable examples together before measuring
the next wheel. The earlier [comparison](storage-results.md) had eight wins
per workload and interpreter, but kept only a flag for projected net value.
It did not measure the effect of extending the stockroom change to small
orders. Keep those observations unchanged. This follow-up concerns the
next build on the same machine. The bulk and digit cases are reused across
builds. Providing new interpretations of those cases does not create new data.

## Protocol

Use the same installed wheel on CPython 3.12, 3.13 and 3.14 on one Linux host.
Record the actual interpreter versions, distribution versions, wheel identity,
commands and unmodified example outputs. Use the source examples from the Git
export for that wheel, `python -IB` in a fresh interpreter for each command,
one thread per numerical library, with no source imports or model calls.
Collect one observation per program in the following order within each
interpreter. No success-based repeats, replacement data or pooling by version.
Keep any failures and any changes to this protocol separately.

1. [Stockroom](../../../examples/stockroom/run.py) compares 72-item requests.
   Twelve stores provide replay data, split 8 and 4. Verify against SQLite
   on eight fresh stores. Maximum 120 candidate and baseline calls combined.
2. Use `--include-small` on the same program. Offset every store ID by 1,000.
   Keep the 72-item development and qualification distribution. Before search,
   freeze two verification panels of eight separate stores each. The second
   asks for just one item per store. Keep all 480 movement records. Maximum
   168 calls. Require both panels to pass and inspect differences in sign.
   The two-sided Student intervals for this decision spend 0.025 per panel.
   One failed panel withholds the global recommendation. No segmented deployment
   is evaluated here.
3. [Nearest image](../../../examples/digit_search/lookup.py) searches
   64-image galleries. Keep the public data and the original disjoint
   6/12/8 split. Compare all eight final choices against `math.dist`. The
   132-call cap includes two regression tests for each method at every stage.

All three use exact answer checks and three timings per timed arm and case.
Report the median within a case, then compare paired changes across independent
groups as specified by the example. Record the observed frequencies and check
them separately. Each test counts one case per independent store or query
in its final panel. Single-panel procedures spend 0.05. Inspect all cases and
signs, including nulls, refusals and reversals. These comparisons concern
these specific choices on a shared machine. Do not treat them as independent
population tests across all programs, platforms or versions.

## Economics

Keep every full impact receipt, including prices, the charged time, cost
components, horizon, clearance, first passing use and net bounds. Recompute
the Student interval, charges and strict decisions independently. Check each
panel against the whole price of making that decision. A blocker remains a
blocker even when another panel has a large positive mean.

Also time the host separately from the start of `main` through trial return.
This includes profile discovery, sample preparation, replay and local oracles.
As a sensitivity analysis, replace the internal time cost by this entire time.
For a per-use lower bound `L` in nanoseconds and total observed host time `C` in
nanoseconds, report the smallest positive integer `h` satisfying `h L > C`,
or no finite threshold for `L ≤ 0`. Report `(H L − C) / 10⁹` at 50,000
stock requests and 200,000 image queries. These values assume the same future
workload and equal value per second. They exclude unmeasured startup, setup
outside the example, installation, risk, memory, maintenance and deployment.
They measure no realized financial outcome. Leave the original method active.
