# How many warm calls would repay the search time?

For the [267148e comparison](repeat-domains.md#follow-up-after-the-session-and-journal-changes),
the cache saved about 106–108 ns per warm package-name normalization over the
released implementation. **Repaying the additional investigation time would
take about 4.5–4.6 million warm calls** at the observed rates. Discovery was
slower on first touch for 77 of the 80 names. Direct adaptive search found the
same cache with less setup.

This is an exploratory calculation on the existing [public records](evidence/domains-267148e.zip).
The [registered analysis](../../discovery-studies.md#what-the-workloads-measure)
scored each hot normalization as `300 / (300 + median_ns)` and priced elapsed
time at .01 quality units per second. Its one-use crossover against the released
implementation concerns that utility function. The calculation below asks when
elapsed time saved alone would cover the added time spent investigating.
It changes no registered outcome and supplies no new observations.

## Repeat locally

From a checkout with Python 3.12 or newer, run the standard-library script.

~~~sh
python -IB docs/implementation/audit/software_timing.py
~~~

[The script](software_timing.py) checks the ZIP digest before reading
`study/software.json.gz`. It sums each arm's charges, checks the call count
and bill, then pairs names within each panel. The separate
[study replay](replay_study.py) checks the wider study and compares all 18
target quality changes and failure counts with the original pinned release.

### Verify either historical build

The replay needs the locked [study environment](repeat-domains.md#inputs)
with SciPy and the original scikit-learn data. By default the command checks
each recorded study source against its digest in that build's hash-pinned
input inventory. It reads the retained evidence in this checkout without
requiring historical application files in the working tree.

For an additional byte-for-byte comparison of the original sources, use
a trusted full Git checkout with both commits. With the [original tar
settings](build.md#repeat-locally), run these commands from the repository
root. Set `P` to the study environment's Python.

~~~sh
set -eu
work=$(mktemp -d)
replay=docs/implementation/audit/replay_study.py
git archive --format=tar 22ee97920a222a16f22cd59336da5c565dc84d2d > "$work/first.tar"
git archive --format=tar 267148e610e7f9244bcbe1c519ed44dd69e2e427 > "$work/followup.tar"
"$P" -IB "$replay" --revision 22ee979 --source-archive "$work/first.tar"
"$P" -IB "$replay" --revision 267148e --source-archive "$work/followup.tar"
~~~

Omit `--source-archive` and its path for a records-only replay. The output
reports the selected revision and whether the complete Git tar was checked.
A different Git archive format or configuration can change the tar digest.
The checks establish consistency with the pinned records and leave the
current application code untested. Neither command reruns the timed workload.

## Costs and observations

Arm | Retained method | Setup (ms) | Full bill (ms)
--- | --- | ---: | ---:
Discovery | Cache | 507.028 | 513.422
Released implementation (expert) | Original | 17.874 | 40.945
Direct adaptive search | Cache | 365.697 | 372.415
Fixed alternative | Cache | 15.162 | 21.712

Following the [study definition](../../../benchmarks/discovery/results.py),
setup includes every billed attempt outside qualification and replication,
including preparation, search, checks and teardown. Discovery spent an extra
489,154,277 ns over the expert. Including both held-out panels in each bill
reduces the difference to 472,477,456 ns because the expert spent longer
evaluating them. The two columns below show separate ways to account for
this cost. Each panel provides its own estimate of future savings.

Panel | Mean warm saving (ns) | Calls to cover setup | Calls to cover full bill difference | Median first-touch saving (ns) | First-touch wins / ties / losses
--- | ---: | ---: | ---: | ---: | ---:
Qualification | 108.388 | 4,512,990 | 4,359,128 | −225.5 | 2 / 0 / 38
Replication | 106.221 | 4,605,054 | 4,448,053 | −240.0 | 0 / 1 / 39

For each of 40 names per panel, the [workload](../../../benchmarks/discovery/computation.py)
timed first touch separately, warmed up eight times, then timed seven batches
of 256 calls on that same name. Subtract Discovery's median batch time per
call from the expert's and average the 40 differences. For positive savings,
the first count with a strict surplus is
`floor(extra_ns / mean_warm_saved_ns) + 1`. The script uses the unrounded
times. Each future call here means one warm normalization.

Discovery, adaptive search and the fixed alternative retained byte-identical
transformed source. Against adaptive search the estimated saving was +0.35 ns
in qualification and −0.17 ns in replication. Extrapolating those fluctuations
to a crossover would misrepresent the comparison.

These point estimates condition on one host, two exposed panels and a single
measured setup cost per arm. They assume future calls hit the cache with the
same mix of names. First touches include timer noise and cannot establish a
production miss penalty. No installation, migration, memory pressure or cache
eviction cost is priced. To challenge the result locally, fix a separate trace
with realistic reuse distances, include unseen names and a working set above
256 keys, and compare the released function, direct cache and search under
the same accounting. Retain first touches and misses alongside hits.
