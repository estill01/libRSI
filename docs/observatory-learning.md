# Four offline investigations

Start with **Is the research worth it?** It gives you a clear reason to
leave a system unchanged even after a technical improvement. With the
current checkout installed, launch one of these commands or select the
same investigation in the Observatory demo catalog.

| Command | Question | Local work in this example |
| --- | --- | --- |
| `librsi demo economics` | Will fewer reads repay the investigation? | 9 setting evaluations, 72 calls |
| `librsi demo context` | When is it worth building an index? | 272 batches of sorted IDs |
| `librsi demo recursion` | Can libRSI improve its own search decisions? | 122 slot checks under a ceiling of 200 |
| `librsi demo recovery` | Can a bad change be withdrawn after restart? | 26 evaluations, one proposal and one review |

Each command starts a fresh isolated run. Inputs are synthetic. The
decisions, work counts and errors come from running the library. All
four use zero external model calls and require no accounts. The supervisor
keeps observations and evidence identifiers for replay and removes the
temporary profiles after the run. Replay shows what was recorded. A new
run measures again and can have different receipt identifiers.

## Economics

Fetch eight records with a page size of one or four. Every result must
match the expected sequence. The larger page takes two reads instead of
eight. The study checks eight development, eight qualification and eight
verification cases at both settings. At half a unit per call, the 48
calls cost 24 illustrative units. Each saved read is worth one unit.

* At 100 uses the projected net is 600 − 24 = **+576**. The first
  positive return comes at five uses.
* For one use the same evidence gives 6 − 24 = **−18**. Repricing makes
  no additional calls.
* On eight new requests, a fixed four-record setting matches the advice.
  Testing three paths costs another 12 units. The projected net is **+564**
  against the original and **−36** against the fixed alternative.

Two reads is the floor with these settings. The allocator declines a
repeat. The host keeps its original page size pending separate review.
These are forecasts under stated assumptions. See the
[follow-up protocol](tuning-followup.md) to vary the costs or direct path.

## Context

Each list has 64 distinct IDs. Count one probe per list position checked,
index insertion or membership check. Each index also pays for checking a
known member and a missing ID. From 16 source batches the average looks
promising against scanning. A recipient can already use binary search.

On 128 separate batches, the learner checks whether the number of lookups
or the catalog ID range predicts when indexing helps.
It selects a rule before examining 128 more batches. Open the findings to
inspect the measured bounds, losses and separate study and rule digests.

The index saves about **94 probes** on average at 32 queries and costs
about **61 extra probes** at one. The rule rejects a single query and
retains a reference to a measured counterexample. Sixteen queries are
outside the studied sizes. The system abstains even though 16 lies between
the two observed values. The example uses a local package and a simulated
clock. It establishes neither live latency gains nor independent field
transfer. [Explore the original lookup example](../examples/learn_transfer_conditions.py).

## Recursion

Only one of 64 delivery slots is open. A success earns one unit and
each slot check costs 0.1. The initial workload deliberately favors
the first slot. Eight searches spend 24 checks. The next investigation reloads
their [saved history](strategy-memory.md) and freezes one proposed change
to how libRSI chooses a search procedure.

One future use cannot fund the comparison, so the first attempt spends
zero checks. At 100 expected uses, the proposal beats the current selector
on two fresh panels for 48 checks. A stronger comparison spends 20 checks.
Grid search ties and a single probe wins by 0.2 units on development
tasks, so the reserved panels stay closed. When availability shifts to
the last slot, qualification fails after 30 checks. The policy stays
unchanged. Including history, that is 122 checks or 12.2 illustrative units.

The [selector protocol](contextual-recursion.md) tests a narrow mechanism.
The separate [E2E-009 investigation](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/recursion-results.md)
found no qualified revisions in 72 attempts across 36 streams. Whether a
successfully revised selector generalizes remains open.

## Recovery

A kitchen starts by packing confirmed orders. Four walk-ins per day
leave it short. The demo interrupts one pending proposal, reopens the
[learning profile](adaptive-operation.md) and recovers the saved feedback.
It compares adding two and four meals. A deterministic reviewer checks
the candidate on two unseen days. Verification uses two further days.
After restart a fresh task uses the accepted revision.

The sandbox host publishes that revision to a separate
[serving registry](lifecycle.md). Walk-ins stop. The revised plan now
misses by four meals, above the two-meal limit. The original has zero
error on the same days. Monitoring recommends withdrawal while the
revised plan stays active. After reopening, the host authorizes the
withdrawal against that exact review. A final restart and new day confirm
the fallback. The historical learning decision stays intact.

The simulated interruption occurs before proposal work begins. An
explicit cancellation stops the run. No external deployment is involved.
