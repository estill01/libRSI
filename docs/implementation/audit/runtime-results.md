# Compression helped, but the planner chose the smaller gain

**The highest projected return was on full traces.** The default planner
picked short answers. Under the declared future volumes that choice
would still save about 17.18 MB after all the example files. The alternative
would save 70.83 MB, a difference of **53.65 MB** (decimal MB). Neither
choice changed the active setting. The test measured the length of closed
SQLite files. Physical writes, retention, monetary value and CPU costs
remain outside the estimate.

The [protocol](runtime-protocol.md) and [driver](runtime_observe.py)
preceded measurement of the alternative and all 48 new order sets.
Three [installed readers](build-readiness.md) used CPython 3.12.14,
3.13.5 and 3.14.10 with SQLite 3.53.1, 3.46.1 and 3.53.1 respectively.
The 96 different payloads, state identities and sizes agreed across
interpreters. Treat this as **one** generated workload.

## Projected value and accounting

Each example made a new empty database of 86,016 bytes. Profiling 16
short answers and four traces used another 2,568,192 bytes. The planner
assumed it could save 10% of the mean length above an empty database.
It priced 36 calls at the largest observed size. The table separates that
marginal forecast from the later calculation including all setup files.

Quantity | Short answer | Full trace
---|---:|---:
Predicted files over 400 periods | 6,400 | 1,600
Predicted saving per file, bytes | 3,225.6 | 8,294.4
Prospective price, bytes | 4,276,224 | 6,193,152
Forecast net after that price, bytes | 16,367,616 | 7,077,888
Actual 57 files to make each decision, bytes | 6,848,512 | 7,815,168
First six pairs, break-even files | 1,672 | 159
Fresh panel, wins / ties / losses | 46 / 0 / 2 | 48 / 0 / 0
Fresh panel, plain / compressed, bytes | 5,685,248 / 5,505,024 | 8,060,928 / 5,701,632
Mean observed saving per file, bytes | 3,754.67 | 49,152
Fresh panel, break-even files | 1,824 | 159
Projected net after all 57 files, bytes | 17,181,354.67 | 70,828,032

The initial profile, both trial stages (24 calls) and six fresh pairs
all count, even though the first samples were already paid for when
selecting a trial. Each alternative starts separately. Doing nothing
earns zero at zero cost. For each type, divide the total paired byte
reduction by 48, multiply by predicted uses and subtract its 57 files.
The independent evaluation itself created 192 more files totaling
24,952,832 bytes per interpreter, outside both example bills.

The full trace contains every proposal. Its data was much more
compressible than assumed. The first six short answers all saved one
4 KiB page. On the new panel, orders 79 and 90 grew by one page each.
All 288 pairs across readers had matching state identities, matching
payload checksums, valid page totals and a clean SQLite integrity check.

## Timings

Each cell for writes and reopens gives the **plain / compressed** median
in milliseconds over 48 matched orders. The final column times the complete
example in seconds, including search, planning and its later checks.
The 48-order measurement follows that timer.

Python | Type | Write (ms) | Reopen (ms) | Slower reopens | Example (s)
---|---|---:|---:|---:|---:
3.12 | Short | 14.359 / 14.593 | 3.498 / 3.568 | 30 | 2.360
3.12 | Trace | 15.177 / 16.092 | 3.959 / 4.112 | 35 | 1.785
3.13 | Short | 16.504 / 16.198 | 4.184 / 4.552 | 34 | 2.635
3.13 | Trace | 17.223 / 17.742 | 4.777 / 4.853 | 28 | 2.112
3.14 | Short | 15.099 / 16.056 | 3.775 / 3.577 | 23 | 2.802
3.14 | Trace | 16.343 / 16.485 | 4.066 / 4.155 | 26 | 1.692

There is no timing qualification here. A host with a latency constraint
would need a separate test. The repeated readings do not support
population confidence intervals or general recursive improvement claims.

## Recheck or repeat

[3.12 receipt](evidence/storage-eabcdef-312.json.gz) ·
[3.13 receipt](evidence/storage-eabcdef-313.json.gz) ·
[3.14 receipt](evidence/storage-eabcdef-314.json.gz)

Run `python -ISB docs/implementation/audit/review_runtime.py` with
Python 3.12+ for the [independent calculation](review_runtime.py).
It checks the pins, inputs, selection, qualifications, charges, every
ordered pair and the cross-interpreter agreement. It cannot inspect
the temporary databases after deletion or authenticate host clocks.
To collect another local series, use the exact `eabcdef` export and
base environments in [the build instructions](build-readiness.md).

~~~sh
a=docs/implementation/audit
for tag in 312 313 314; do
    "$new/routing/venv$tag/bin/python" -IB "$a/runtime_observe.py" "$new" \
        > "$scratch/archive_$tag.json"
done
~~~

The next question is whether a small measured comparison can pay for
itself by improving selection. This panel has already informed that
question. Reusing these orders would overstate the strength of the answer.
