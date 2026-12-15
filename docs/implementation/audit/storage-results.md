# Follow-up on installation, storage and retry costs

[Build and digests](build.md) · [Installed cases](observations.md) · [First build](installed-22ee979.md) · [Raw timing pairs](evidence/profile-modes-267148e.json)

The installed `267148e` code keeps the original journal defaults. A profile owner
can [enable SQLite write-ahead logging](../../journal.md) on local storage.
A stopped session retry avoids a deep copy that its caller never uses. The first
read still checks the binding and controller state. The subsequent report reads
a fresh account and receipts together. A second handle can cancel between those
reads. The cancellation and unchanged bill are visible in the [regression](../../../tests/test_session_retry.py).

## Cost on one machine

In the first build a 128-case-per-split investigation issued a durable authorization
for each of 640 calls in addition to storing the result. Median elapsed time rose
even though CPU time fell. Combining the two commits would lose the protection
against a hard exit during a callback. The follow-up kept both.

In the [controlled comparison](profile_modes.py) each fresh interpreter read one
checksum-pinned wheel and the same original host probe on a single Linux CPU.
The two modes used **the same new wheel** and fresh local profiles. Both used
`synchronous=FULL`, 640 measurements, 640 charged units and 1,288 committed
checkpoints. Every run rechecked the result on replay, verified the callback
order and passed SQLite integrity checking. Times include a counter around
checkpoint saves. One-time profile configuration is measured separately.

Mode | Four startup observations in ms | Median startup | Median CPU | Median setup | Median replay
--- | --- | ---: | ---: | ---: | ---:
Default rollback journal | 2399, 2264, 2101, 2145 | 2204.6 | 1057.1 | 5.8 | 6.5
Write-ahead log | 1141, 1086, 1148, 1152 | 1144.6 | 786.0 | 6.8 | 6.5

Median startup fell by 48% on this filesystem. Four order-balanced pairs cannot
establish performance under power loss, concurrent production workloads, a new
SQLite build or a different storage service. Write-ahead logging requires an
offline whole-profile backup procedure. Avoid network mounts. The [crash and restore
checks](../../../tests/test_journal_wal.py) cover abrupt process exits on either
side of the result commit, missing synchronization guarantees, active snapshots,
idle gaps between writes and returning to the rollback journal.

For retries, four fresh processes per build each started the same 16-round
Discovery session. Each then issued one retry and eight additional starts of
the completed request. The host observed the same 98 callbacks and the same
49-unit invoice. Every returned retry report matched the first.

Build | Median first retry CPU | Median of 32 later retries | Full collections on first / later retries
--- | ---: | ---: | ---:
`22ee979` | 46.30 ms | 29.96 ms | 4 / 4
`267148e` | 23.97 ms | 23.92 ms | 0 / 4

The first retry comparison includes a shift in garbage collection. For the
later retries the reduction was about 20% with the same total collection count.
Repeated calls share state within each process. The four per-process medians
were 31.0, 33.3, 29.3, 29.4 ms before and 24.9, 24.0, 23.3, 23.5 ms after.
The experiment does not separate all causes of the timing difference.

## Broader comparison

The [four-block repeat](evidence/exchange-times-267148e.json) used the same
`f8d87c0` baseline as the [first comparison](installed-22ee979.md). These
timings use default journal settings. Six warm samples per wheel in symmetric
order gave the following medians in milliseconds. The table includes all five
primary operations, every increase in either median and the targeted retry.
All 24 operations matched the registered output checks.

Operation | CPU before → after | Wall before → after
--- | ---: | ---:
Catalog recipient | 316.60 → 12.96 | 316.86 → 12.96
Start Discovery | 3309.33 → 1609.13 | 3648.67 → 1908.46
Start improvement | 878.98 → 863.53 | 1585.44 → 1996.72
Read library | 61.97 → 27.05 | 62.03 → 27.05
Start session | 2057.80 → 1115.20 | 2346.20 → 1399.84
Retry Discovery | 38.46 → 24.21 | 38.46 → 24.22
Replay Discovery | 17.65 → 24.63 | 17.65 → 24.63
Capture library | 196.66 → 199.89 | 329.43 → 315.40

**Replay slowed by 39.5%** across all six pairs. Retry improved by 37%.
Adding retry and replay within each sample before taking the median yields
56.11 → 49.18 CPU ms. Including status, report and restart yields 114.25 →
84.44 ms. These secondary sums help interpret where time went. The broad
comparison did not track collection events, so their role in replay remains
unresolved. Callers that only replay should measure that operation in isolation.

## Installed outcomes

The [base checks](evidence/examples-267148e.json) used CPython 3.12.14, 3.13.5
and 3.14.10. [Five more dependency combinations](evidence/ranges-267148e.json),
[the seeded host](evidence/discovery-runtime-267148e.json), [Exchange](evidence/exchange-runtime-267148e.json)
and the [39 installed cases](evidence/focused-267148e.json) passed on the same wheel.
The host repeated 55 → 17 comparisons with ten evaluation units. Guided setup
took 1.56 s through audit versus 0.14 s with a custom host. Nine additional
transport and provider cases, session, transfer and reuse checks are in the
base record. CLI, HTTP and MCP were local. No third-party deployment was exercised.

Mean time saved per operation in microseconds with the same paired intervals,
data and assumptions as the first installation follows. Each row has eight
groups. Both applications kept their original method active.

Application | CPython 3.12 | CPython 3.13 | CPython 3.14
--- | ---: | ---: | ---:
Inventory | 542.0 [532.0, 552.1] | 586.0 [577.5, 594.5] | 496.8 [464.4, 529.3]
Digit search | 105.4 [100.9, 110.0] | 99.4 [87.1, 111.8] | 118.7 [107.2, 130.2]

## Repeat

Use the [first installation procedure](installed-22ee979.md#repeating-the-observations)
with the new exported sources and the same host seed. Run the following commands
from this checkout with the documented dependencies to check retained numbers.

~~~sh
a=docs/implementation/audit
python -IB "$a/installed_candidate.py"
python -IB "$a/profile_modes.py" --check "$a/evidence/profile-modes-267148e.json"
~~~

To repeat the timings, rebuild both pairs with their respective scripts and keep
the same-named wheels in separate directories. Use the locked base environment
on Linux with `taskset`. Replace `0` with an available CPU. Use fresh output paths.

~~~sh
python -IB "$a/profile_modes.py" --compare "$first"/dist/*.whl "$candidate"/dist/*.whl \
    --cpu 0 --output "$candidate/modes.json"
~~~

This probe loads each verified wheel in its own directory and checks every imported
libRSI module origin. It includes no large regression suite or remote calls.

## Follow-up protocol for the replay regression

The unmodified comparison found a slowdown in Discovery replay after a retry.
To isolate that cost, [replay_cost.py](replay_cost.py) uses the same two
builds (`f8d87c0` and `267148e`), dependency lock, 16-round fixture and
baseline / candidate / candidate / baseline order. Within a block it uses
four fresh profiles. Retain the first and evaluate the last three. In each
profile time the original sequence through replay and count collections by
generation. Then collect once, issue eight more replays of the unchanged state
without any intervening retry, and require the same answers, bill and callback
order. Leave automatic garbage collection enabled throughout. Summarize median
elapsed and CPU time for the first and isolated operations separately.
The extra series precedes restart. Do not compare restart times to the original
sequence. A collection in a timer can explain variation without proving its origin.

~~~sh
python -IB docs/implementation/audit/replay_cost.py --candidate "$candidate" \
    --cpu 0 --output "$candidate/replay-cost.json"
~~~

### Replay result

The [recorded blocks](evidence/replay-cost-267148e.json) retain all four profiles in
each of four processes. Each wheel contributes six measured profiles after excluding
the first in its two blocks, each with one replay in context and eight subsequent reads.

Operation | Baseline median CPU | Follow-up median CPU | Full collections, baseline / follow-up
--- | ---: | ---: | ---:
Status before replay | 24.79 ms | 8.90 ms | 6 / 0
Retry before replay | 38.39 ms | 23.57 ms | 0 / 0
First replay, immediately after retry | 17.84 ms | 25.73 ms | 0 / 6
Later replay, 48 per build | 17.80 ms | 14.44 ms | 0 / 0

The first replay slowdown repeated. Every measured follow-up first replay included
a full garbage collection. For the baseline this occurred during status instead.
The slower replay did **not** persist on isolated reads. These observations are
consistent with allocation differences shifting collection between operations.
They cannot isolate its precise contribution. Do not disable collection or force
a collection on every request based on these results.

Run the check with
`python -IB docs/implementation/audit/replay_cost.py --check docs/implementation/audit/evidence/replay-cost-267148e.json`.
The checker requires the same interpreter, library sources, host calls and bill
reported by the original comparison. It recomputes the medians and counts including
the adverse result. A new measurement requires a trusted build directory, as in
the [original timing procedure](compare_exchange.py).
