# Does measuring both opportunities pay for itself?

The [first archive comparison](runtime-results.md) showed a large missed
return. A planner with a fixed prior chose answers. Paying to compare
two alternatives could help, but a rule that always picks traces costs
nothing to learn from this earlier result. **Include that rule.**

Freeze this design before collecting any new orders. Treat these as four
local scenarios. There are no independent organizations or claims of
population uncertainty. Use the [same closed-file length convention](runtime-protocol.md)
throughout. Saving bytes does not imply a faster service or a lower bill.

## Inputs

Use one new isolated CPython 3.12 installation on Linux. Prepare one
empty database to measure the schema for each scenario. Number the
scenarios 0 through 3 in the order shown. Counts refer to files in one
observed period.

Scenario | Answers | Traces | Future periods
---|---:|---:|---:
Ordinary | 16 | 4 | 400
More answers | 48 | 3 | 400
Short horizon | 16 | 4 | 40
One period | 16 | 4 | 1

For scenario `s` and index `i`, form the 30 orders by adding one to each
of the first 30 SHAKE-256 bytes of ASCII `librsi.pilot.v1/s/i` reduced
modulo 103. Replace `s` and `i` with their decimal numbers, without padding.
Retain the order digest. Require all order vectors to be distinct, including
from the earlier linear generator. Use the same 32-option packing search
as the [first example](../../../examples/tune_runtime.py), with seed
`10000 + 1000*s + i`. For each type, use indices from zero for the
uncompressed activity profile, 100 through 103 for the pilot, 200 through
211 for the main comparison (eight development and four qualification)
and 300 through 305 for six additional checks if qualified. Use 400
through 423 as an independent 24-order evaluation panel for each type.
The two types intentionally summarize the same underlying order set
within a pair of studies. Never pass panel results back to the planner.

## Decisions to compare

Give every participating policy the same profile. The default is
uncompressed. One study may consider compression for one type. Keep the
original 32 MiB planning allowance. For each arm use the observed mean
file length rounded down minus the schema as the ceiling, capped by
measured work. Quote 36 times the largest profiled file of that type for
its main comparison and six paired checks.

1. **Ordinary forecast.** Apply the current `prioritize` policy, with
   the default initial fraction 0.1 and the specified horizon.
2. **Paired pilot.** Quote eight times the largest observation of each
   type, in addition to the prospective main cost. Allow at most 40 host
   calls for both pilots plus one main comparison, before the six extra
   pairs. If even the full ceiling cannot repay all quoted sampling and a
   main comparison for any option, skip the pilot. Otherwise compare both
   settings on four new inputs per type, alternating which is first.
   Apply the same objective and hard constraints as the main trial.
   Use its paired Student lower limit, sharing the 0.05 error allowance
   across the two comparisons. Rank by that bound capped by headroom
   times future uses, less both pilot quotes and the corresponding main
   quote. Require strict positive net. This is an exploratory choice.
   The separate main trial alone can qualify a setting.
3. **Always investigate traces** and **always investigate answers.**
   Include both direct strategies regardless of the original forecast.
4. **Do nothing.** No calls and no cost.

Authorize the two candidate trials separately for evaluation, regardless
of earlier choices. Resolve all choices before observing either main
trial. Use the pilot-selected trial's ordinary execution path when one
was selected. Share each actual main and confirmation measurement across
policies choosing it. Qualifying both as evaluation controls does not grant
a planner authority to try a second one. Keep the original active.

## Accounting and limitations

Check the original payload, restored digest, state and SQLite integrity
for every file. On the final panel alternate the first type and the first
setting as in the earlier study. Report wins, losses, ties, bytes and
whether qualification succeeded. Count every schema file, profile,
actual pilot file (only for the pilot), main file and any further checks
against the relevant policy. Holds still pay costs incurred. Only a
qualified choice receives its 24-pair mean saving times its projected
uses. Report any pilot or main volume above the planning price. Price
the independent panel separately. Never convert timing into bytes.

Compare the pilot to **each** direct rule, the ordinary forecast and zero.
Report the projected difference from the best direct policy per scenario.
A choice that improves on the ordinary forecast but loses to a fixed
rule demonstrates the cost of looking. Do not pool scenarios, drop refused
changes, or optimize the design after exposure. If a comparison fails,
preserve the failure and document any amendment before collecting more.
