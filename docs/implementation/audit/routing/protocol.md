# Does size-dependent inventory lookup help after the decision cost?

Freeze these choices and the [host application](../../../../examples/stockroom/run.py)
before running [collection](collect.py). The earlier
[installed results](../application-results.md) established a practical
boundary. Indexing helped when asking for 72 items. The same change hurt
on single items. This follow-up chooses a rule on new data. The earlier
finding motivated the question and the simple hand-written comparator.
None of those stores are reused.

## What the agent may do

Use the same frozen wheel in fresh base installations on CPython 3.12,
3.13 and 3.14 on one Linux host, one numerical thread. In that order,
run the collector once per interpreter with `python -IB` from a clean
export, passing the wheel as its only argument. Check the installation
against both the wheel and source. Retain failures and holds. Do not
replace a completed trial because of its timing. Each interpreter sees
the same stores. This is a compatibility comparison on one machine.

Each synthetic store has 480 signed inventory movements. Generate one
list of 72 requested items per store. The three requests share prefixes
of lengths 1, 8 and 72. Profile six stores starting at 5000. Collect 36
observations across twelve new stores starting at 5100. Develop on eight
stores, qualify on four and reserve eight separate stores starting at
5200 for final verification against independent SQLite sums. Keep all
requests from a store together at every stage. Require exact answers.

Use the default `Route("wanted")` with an unchanged scan, a minimum of
8 or 72 and an upper bound of 72, from the development sample only.
Allow a total of 432 timed calls, including three repeats per request,
all fallback calls and both post-selection checks. The operation clock
includes dispatch inside the trial. A request here represents one
third of a store's three-order mix. The native decision values one
second saved at one second of investigation, at a horizon of 50,000
requests. It is against the original scan only. Keep the original code
active, including if the decision is favorable.

## Independent serving check

Do not tune again. Take the returned policy including a hold. If no
trial can be planned, record the reason and do not open these panels.
Use 60 disjoint blocks of twelve new stores each, in order from 6000.
Each store contributes one request. Reserve twelve blocks for each mix,
cycling the listed lengths within a block.

Panel | Lengths | Question
--- | --- | ---
mix | 1, 8, 72 | Does the trial effect survive actual advisory overhead?
small | 1 | How much does the fallback cost?
medium | 8 | Does the lower end of the active range pay?
bulk | 72 | How much of the earlier bulk benefit remains?
changed | 1, 5, 16, 96 | What happens with interpolation and a new upper tail?

Generate the last 24 items for long requests from a separate random stream
seeded by 20000 plus the store ID. A request longer than the observed range
must use the fallback. The fixed rule may leave substantial savings unrealized.

Time these six paths on each block. Charge the host for constructing any
`Case` objects, choosing methods, calling the implementation and assembling
answers. Inputs already coexist in memory. Exclude waiting for a batch.

* `scan` and `index` each use one setting for every request.
* `hand` uses an index at five items or more, with no upper bound. This
  simple direct rule represents a host willing to generalize outside the
  observed range. It is an offline comparator without deployment permission.
* `fixed` applies the returned rule as an in-memory conditional after
  resolving the policy once at the end of the trial. It assumes a stable
  snapshot. It omits repeated source checks.
* `batch` uses `trial.choices_for` and both source checks per block.
* `each` uses `trial.choice_for` with a fresh check on every request.

Shuffle the starting order by the first store ID of each block. Rotate
it six times so each arm occupies each timing position once. Check all
25,920 returned results against SQLite outside the timed regions and
require identical settings across the three implementations of the
returned policy. Verify the input and answer commitments independently
using a third calculation. Keep raw nanoseconds and per-request method
sequences. No resampling of cases based on their costs or errors.

## Decision and accounting

On each block take the median time of the six repetitions for each path
and divide by twelve requests. Pair each of the three policy implementations
with each of the three direct controls, with positive differences favoring
the policy. Use two-sided Student intervals over twelve block differences,
Bonferroni-adjusted for all 135 contrasts (3 × 3 × 5 × 3, family error
0.05). Report wins, ties and losses. Do not treat repeats, requests in
a block or interpreters as independent evidence.

For a lower limit `L` in nanoseconds per request, a horizon `H` and upfront
time `C`, use the conservative net estimate `H L − C`. Report the first
whole number of requests strictly repaying the charge if `L > 0`. Compare
at 50,000 uses with three choices of cost.

1. No upfront cost, to identify the operating effect alone.
2. Elapsed host time from entering `routed` through resolving the policy,
   including data, profile, capture, SQLite and investigation.
3. The complete elapsed collector clock including installation checks and
   all serving comparisons. This asks if even the independent pilot pays.

Charge the whole cost once in each scenario. Direct controls receive no
investigation costs. To justify a new investigation on a given mix, require
positive net lower bounds against **all** direct controls with at least
the second cost. Discuss any stricter qualification of the pilot cost,
losses by size, changes in traffic and any foregone gain. No extrapolation
to other hosts, code changes, unmeasured memory, queueing, installation
or monitoring costs, deployment, or realized savings.
