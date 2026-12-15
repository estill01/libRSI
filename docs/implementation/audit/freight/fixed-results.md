# A setting can beat the incumbent and still be worth declining

**Check the best option the application can already use.** On all three
interpreters, choosing the maximum in one pass cleared the full bill
against sorting each consignment. When a direct maximum was available as
a separate function, its presence changed the answer on every interpreter.
When the same setting was known already, the planner refused the redundant
comparison before spending another call.

[Design](fixed-plan.md) · [Frozen source](https://github.com/estill01/libRSI/tree/124167ec570537d2e8e15a500658c91b5ddc2218)
· [Nine job records](jobs.json.gz) · [Independent check](../../../../tests/test_audit_freight_jobs.py)

## All jobs in order

Elapsed milliseconds cover observation through the return to the host.
Each trial paid for 132 calls before any later comparison. The last two
columns show seconds of projected net time saved over 240,000 uses
against the most difficult comparator after the entire measured clock
and one extra nanosecond per investigation call. The lower bound uses
24 independent consignments and the registered Student comparison,
adjusted for the number of controls. The plan specified no installation,
monitoring, deployment or later request lookup. No change was applied.

Python | Known alternative | Later calls | Elapsed ms | Mean net s | Lower net s
---|---|---:|---:|---:|---:
3.12.14 | Sorting only | 144 | 858.41 | +0.313 | +0.221
3.12.14 | Same setting | 0 | 170.83 | — | —
3.12.14 | Separate maximum | 216 | 224.95 | −0.274 | −0.295
3.13.5 | Same setting | 0 | 765.51 | — | —
3.13.5 | Separate maximum | 216 | 230.08 | −0.263 | −0.297
3.13.5 | Sorting only | 144 | 204.94 | +0.937 | +0.830
3.14.10 | Separate maximum | 216 | 806.76 | −0.840 | −0.851
3.14.10 | Sorting only | 144 | 187.89 | +0.973 | +0.890
3.14.10 | Same setting | 0 | 146.99 | — | —

The six later comparisons had zero advice lookups. All recorded checks
agreed with the references. Each direct function called `max` without
the parameter branch. Even before paying the investigation cost, this
function was faster on average by 139 to 204 ns per request. Against
sorting, the candidate saved 4.76 to 5.08 microseconds per request across
all six comparisons. The reported fallback is always the original sorting
setting. A host considering the separate function needs its own authority
to change the application.

The nine clocks totaled 3.59637 seconds and the trials used 2,268
calls. The first job in each resident process included cold startup
work. Each interpreter used different synthetic inputs on the same
Linux machine. This comparison cannot isolate a Python version effect.
The three redundant jobs alone cost 396 calls and 1.08 seconds.
Disclosing an already known setting before spending on discovery could
avoid that work. No later cost was imputed to the three skipped panels.
These observations do not establish demand or realized user savings.

## Recheck the readings

Run `python -IB docs/implementation/audit/freight/fixed.py` from a
checkout with the dependencies installed. The [collector](fixed.py)
replays the prior result, invoice and advisory fallback, then charges
the entire host clock. CPython 3.12.14, 3.13.5 and 3.14.10 returned
identical JSON on this archive. The [test](../../../../tests/test_audit_freight_jobs.py)
also pairs the retained case times and independently recomputes the
bounds, including the full cost. The median of three repeats, the
reported clock and the correctness flags are measurements supplied by
the original process. Recalculation cannot attest to a physical timer.

The uncompressed canonical JSON has SHA-256
`936cf5061019d935771db5fc96f62ebe4a36ffe7612df95a76455db5a0f68319`.
Use fresh paths for a new trial and keep any early holds.
