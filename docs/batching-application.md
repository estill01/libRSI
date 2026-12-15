# Choosing checkpoint intervals for a telemetry rollup

A log consumer has to recover its place and all its aggregates after a failure.
Writing a checkpoint after each record can be expensive. Delaying the next
checkpoint makes interruptions more expensive. This offline application uses
the public tuning API to choose one interval, then measures it against two
fixed policies on separate tenants.

## Protocol for checkpoint-batching-v1

The implementation and experiment are in
[batching.py](../benchmarks/applications/batching.py). Freeze the implementation,
generator, settings, seeds, costs and decision rule before reading any registered
outcomes. The tests use separate practice inputs. The following command runs the
entire registered experiment from a checkout with libRSI installed.

```bash
python -m benchmarks.applications.batching
```

There is one complete JSON Lines log per independent synthetic tenant. The
random seed is the integer value of `digest(["checkpoint-batching-v1", split, i])`
for zero-based tenant index `i`. This SHA-256 digest is also the group identifier.
The generator uses Python's `random.Random`. It draws 128–192 records and 6–12
meter names, then picks a meter and an integer reading from −500 to 500 for
each record. Each meter name includes the tenant prefix. Repeated prefixes or
identical traces across tenants invalidate the experiment.

| Split | Tenants | Interruptions | Purpose |
| --- | ---: | --- | --- |
| `development` | 6 | 1–3 distinct uniform offsets | Compare settings |
| `qualification` | 6 | 1–3 distinct uniform offsets | Check the chosen challenger against the default |
| `ordinary` | 24 | 1–3 distinct uniform offsets | Independent measurement |
| `interruptions` | 24 | Consecutive gaps of 3–9 records | Independent adverse shift |

An interruption fires once at its one-based source offset, after incorporating
the reading but before a possible commit. The consumer discards the uncommitted
state, reloads the last serialized checkpoint and replays the log from that
cursor. Repeated interruptions can replay the same reading several times. All
policies meet the same faults. A checkpoint contains the cursor and each
meter's count, sum, minimum and maximum. A separate in-memory SQLite query
loads every original reading once and computes the expected result with
`GROUP BY`. Every measured final checkpoint must agree exactly with that
reference. This models atomic checkpoint replacement. It does not test power
loss, torn filesystem writes or the behavior of an external broker.

## Selection and costs

The default processes one record per checkpoint. Grid search compares intervals
4, 8, 16, 32 and 64 using `tune`, with five challenger trials. The objective
minimizes **bytes transferred** per log. Hard limits require an exact result and
at most 32 uncommitted records at any moment. The 64-record challenger must
still be run and billed. A qualified recommendation requires the complete six
development evaluations and two qualification evaluations, with one score per
tenant per evaluation. The harness checks the callback count against the
tuner's compute-unit bill. No independent measurement tenant is generated until
the tuner returns. Without a recommendation, measurement uses the default and
the decision remains on hold.

Each invocation pays for source reads including replays, every checkpoint write
including the empty starting checkpoint, and all reads during recovery. The
setup bill includes each input's canonical UTF-8 representation once, all
investigation calls including rejected settings, and one write and read of the
recommended configuration. It also includes all measurements of the default,
a fixed interval of 8 and the selected setting across **both** final panels.
Each call pays for an independent verification pass over the source and the
final checkpoint. Even equivalent controls are run and billed separately.
The report retains individual bills, guard violations, replay counts and
output digests.

Bytes are a reproducible measure of logical data transfer. This accounting
does not price processor time, SQL memory operations, scheduler overhead,
wall-clock delays or physical storage block amplification. No live deployment
or provider costs are inferred.

## Decision fixed before measurement

For each final tenant take the lower byte count of the default and the fixed
interval of 8, then subtract the selected setting's byte count. This gives the
two controls the advantage of hindsight. Preserve negative results, ties and
wins. Report each final population separately. Charging the entire setup bill
to each standalone decision avoids assuming adoption in the other population.

For each population draw 4,000 bootstrap samples of whole tenants with
replacement, each the original panel size. Seed `random.Random` with the
integer value of `digest(["checkpoint-batching-v1", "bootstrap", split])`.
The 50th smallest and 50th largest resampled mean give an approximate central
97.5% interval per population, allowing for two populations. The interval
assumes independent representative tenants and cannot establish performance
outside the generated distributions.

At 1 and 2,048 additional streams, multiply the mean and both endpoints by the
stream count and subtract the entire setup bill. Both horizons use the same
interval. Mark a setting `consider` only for that population and horizon if
it qualified, all independent checks there passed and the lower net endpoint
is strictly positive. Any investigation correctness error blocks a positive
decision. Otherwise report `hold`. These are conditional projections for
future streams, with no retuning, selection on the final panels or automatic
deployment.
