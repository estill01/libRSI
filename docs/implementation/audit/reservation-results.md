# Transactional registration and replay

The local journal used one query for each fingerprint, then reinserted every
key. A caller catching an overlap or a failed write inside its own transaction
could inadvertently commit part of a rejected roster. Explicitly protecting
a development set also failed to prevent reuse.

## Measurements

The trace on SQLite counts statements touching `splits` only. Each input
has a distinct case ID, payload and family. Both runs include 128 independent
qualification inputs. The baseline uses `83bd922`. The new reader and writer
use the smaller of 256 and the available bound parameters minus three.

| Development inputs | Rows | Registration before / after | Complete replay check before / after |
| ---: | ---: | ---: | ---: |
| 32 | 480 | 960 / 12 | 480 / 6 |
| 1,024 | 3,456 | 6,912 / 30 | 3,456 / 15 |

These are statement counts on an empty target followed by an exact receipt
check. Each page still visits individual index entries. Sorting and hashing,
the cost of storing the original rows, disk syncs and wall time are separate.

## Focused reproduction

Run `python -m pytest -q tests/test_batched_reservations.py`. The two
size checks trace actual SQL, verify protected counts and inspect SQLite's
query plan. For a baseline, run the same size checks with the earlier
`src` on the import path and inspect the failure counters.
The other checks lower the SQLite variable limit, combine new and reused
keys, corrupt flags, omit a family and exercise a late overlap and a write
failure under an existing transaction. The failing trigger left 34 new rows
on the baseline and zero after the fix. The outer transaction retains its
prior work and can still roll back. An unprotected development set may be
reused only for unprotected development.
