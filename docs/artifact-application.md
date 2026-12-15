# Independent downloads of source files

## Frozen protocol AR1

Does selecting a compressor on one set of packages save bytes on new
packages? At what download volume would that saving repay the investigation
and any extra work? Study an offline distribution channel that builds each
file once and serves repeated independent downloads. Each receiver supports
all three formats. No deployment, network benchmark or customer traffic is
implied. Freeze the [runner](../benchmarks/applications/artifacts.py), this
design and the [checks](https://github.com/estill01/libRSI/blob/main/tests/test_tuning_artifacts.py) before running
the registered files. Retain failures, adverse cases and any deviations.

### Files and separation

Use only the public libRSI source at
`f4c27da72e7bfb177953b83902404e85d9128690`. The runner pins the exact
filenames in `_PACKAGES` and reads only those paths with `git archive` into
memory. Each chosen package under `src/librsi` contributes its initializer,
the lower median and the largest other direct Python file by byte size and
then filename. Nested packages, non-Python files and other files are outside
the excerpt. All 81 Git blobs are distinct, with no empty or duplicate
initializer removed. Only names, sizes and Git identities informed selection.
The SHA-256 of the ordered canonical JSON rows
`[path, stage, stratum, byte_count, git_blob]` is
`98db0ac53183a7694e55dfdf100161953b244083d1908344ef48eb19e6bc5983`.

Assign the 27 named packages alphabetically in round-robin order. A package
is the unit of inference. The three files stay together. Each panel contains
27 files from nine packages.

| Panel | Packages | Raw bytes |
| --- | --- | ---: |
| Development | application, cli, distributed, facade, intent, lifecycle, representations, search, symbolic | 258,905 |
| Qualification | autonomous, comparison, exchange, improvement, interventions, protocol, resources, service, tuning | 299,736 |
| Final | capabilities, discovery, experimental, intake, investigation, reasoning, runtime, sessions, validation | 361,912 |

Verify each panel's pinned digest before use. Fetch the final panel only
after the tuner returns. Reject repeated payloads, overlapping packages,
missing members and unregistered members. Retain hashes and numeric
measurements rather than file contents or compressed objects.

### Objective and controls

Each object consists of a one-byte format tag and one complete compressed
stream. Reset the compressor for every file. The tag is charged on every
download. No cross-file dictionary or per-file competition between encoders
is available. Policies are fixed before observing compression.

| Policy | Published packet |
| --- | --- |
| `gzip6` | Current setting. Gzip level 6 is a common speed and size compromise. |
| `gzip1` | Gzip level 1 for a fast publisher. |
| `gzip9` | Highest gzip level as a strong same-format control. |
| `bzip9` | Bzip2 level 9. |
| `xz0` | XZ preset 0. |
| `xz6` | XZ preset 6 as a strong general-purpose offline control. |
| `page` | Gzip level 9 below 4,096 input bytes and XZ preset 6 otherwise. The threshold represents one common memory page. |

Set gzip timestamps to zero. Independently decode by tag with zlib's gzip
reader, `BZ2Decompressor` or `LZMADecompressor`. Require exactly one complete
stream, no trailing bytes, byte-for-byte equality and the original SHA-256.
Any failure invalidates the study.

Use `librsi.tuning.tune` once, with seed zero and grid search over the table
in order. Minimize packet bytes and require verification on every call.
Use the native 95% paired Student interval over package means with a minimum
lower limit of one saved byte per file. Only the development finalist and
incumbent may see qualification. Keep the incumbent if the native study
does not qualify a change. Record all 189 development calls and, if opened,
54 qualification calls. Reconcile each with the native invoice. CPU and wall
time are descriptive and cannot affect selection. Packages from one project
can share conventions, so the interval makes no guarantee for unrelated
codebases.

### Independent accounting and break-even

Run every policy on each final file three times, rotating policy order by
file index plus pass index and reversing it on the middle pass. Require
identical packets across repeats and exact agreement between `page` and its
specified fixed codec. These 567 executions estimate timing variation. They
do not enlarge the sample of nine packages. Take the median per operation
and file for elapsed and process CPU nanoseconds separately.

Model one publication of all 27 files, including compression and a verification
pass. Each download incurs transfer and receiver decode, digest and reference
checking. A balanced cycle fetches every file once. Two shifted cycles each
fetch 108 files, weighting either initializers or largest files tenfold and
all other files once. Reuse the same final observations under all three mixes.
Report all policies, file and package wins, ties, losses, the worst loss and
the nondominated policies in bytes, publication time and cycle receiver time.
Report separate CPU and elapsed-time frontiers. Do not retune on these results.

Charge the full measured investigation wall time `S` once. Start immediately
before obtaining source data and stop after matching all final observations.
This includes Git, input validation, planning, losing trials, qualification,
the entire comparison panel and its verification. Report Python process and
child CPU separately. Startup, imports, derived reporting and writing JSON
are excluded. Discard trial packets and price a fresh verified publication
`P` for each direct or tuned strategy.

Use hypothetical serial transfers at 1, 10 and 100 decimal MB/s to span
slow and fast links. A byte costs respectively 1,000, 100 and 10 elapsed
nanoseconds at these rates. Assume no parallel service, caching at the
receiver, protocol headers, latency or price for CPU. These are explicit
sensitivity scenarios. The model makes no monetary claim.

For a control `c` and the frozen choice `a`, let `D` be cycle transfer time
plus all receiving work. The extra setup is `S + P(a) - P(c)`, and the
per-cycle saving is `D(c) - D(a)`. For a positive saving, report the first
positive integer cycle count yielding strictly positive net savings. If
the saving is nonpositive there is no sustained break-even. At one and 100
cycles, mark a conditional benefit only if the tuner qualified a change and
the net is positive against **all three** direct controls, `gzip6`, `gzip9`
and `xz6`. Otherwise hold. Report the cost difference to the best direct
policy in hindsight, including the possibility of directly choosing the
same policy. This retrospective comparison cannot choose the deployed policy.

### Reproduce and inspect

Use an isolated process on a Unix host with Git, a full checkout containing
the pinned commit, Python's standard compression libraries and the project's
computational dependencies. These commands run a new study and check the
result using its saved rows. The checker independently recomputes the
qualification bound with SciPy, invoice counts, medians, byte totals and
strict cost thresholds. It cannot reconstruct discarded packet bytes.

```bash
PYTHONPATH=src LITELLM_LOCAL_MODEL_COST_MAP=True python -m benchmarks.applications.artifacts > /tmp/artifact-application.json
PYTHONPATH=src python - <<'PY'
import json
from pathlib import Path

from tests.test_tuning_artifacts import recheck

print(recheck(json.loads(Path("/tmp/artifact-application.json").read_text())))
PY
```
