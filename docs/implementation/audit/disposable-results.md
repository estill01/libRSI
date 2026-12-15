# Cost of a disposable trial

A single local comparison runs inside a fresh profile. Earlier releases
made durable writes throughout the comparison, even when discarding the
profile immediately afterwards. The new path uses an anonymous SQLite
database and compact checkpoints. The lifecycle store still lives in
a temporary directory. A named profile retains its lease, sync policy
and recovery path. Host arguments are copied together to keep aliases
within one callback. A separate scorer gets its own copy of the case.

## Paired observation

Each cell is milliseconds for `trial.run()` on one Linux host with
CPython 3.12.14. Each process ran the same comparison once as a warmup.
These are four pairs in execution order. The fixture uses 48 development
and 18 verification inputs, 128 integers per input, two implementations
of an integer sum and a deterministic read count as the objective.

| Pair | First | Earlier (`6854b27`) | New |
| --- | --- | ---: | ---: |
| 1 | earlier | 509.96 | 135.72 |
| 2 | new | 524.49 | 121.37 |
| 3 | new | 664.17 | 148.52 |
| 4 | earlier | 582.08 | 131.09 |
| Median | | 553.29 | 133.41 |

All eight measured runs made 132 calls, chose `once`, kept `double`
as fallback, charged 132 compute units and left the host unchanged.
Each produced the same ordered call digest
`5b99558bab3aaee55f936875f26b0143687faadda14e79acf47a48f5e3737e55`
and improvements digest
`e898212de5c44620c8f375f19f5d035d94cd283d88a88da3a7ad137b9fe50193`.
The digests cover those specific fields. Run identifiers, case keys
and clock measurements differ.

Reproduce from the checkout containing [the driver](disposable_check.py)
with project dependencies installed. Use the same interpreter for both
trees.

```sh
scratch=$(mktemp -d)
git archive 6854b27 src | tar -xf - -C "$scratch"
for root in "$scratch" . . "$scratch" . "$scratch" "$scratch" .; do
    PYTHONPATH="$root/src" OPENBLAS_NUM_THREADS=1 python -B docs/implementation/audit/disposable_check.py
done
```

This comparison excludes interpreter and dependency startup, imports
and preparing the plan (12.7–19.1 ms here). It estimates the combined
change on a warm disposable trial. Disk behavior, callback cost, case
size and the host's database configuration can change the result.
Use full costs when deciding whether to run an investigation.
