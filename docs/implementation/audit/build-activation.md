# Install and verify the local runtime

Use the [b28c087 source](https://github.com/estill01/libRSI/tree/b28c087355bfdea63191ea71e8339bf346f10fd7)
for these results. The wheel is an MIT-licensed development build. Other
builds also carry version `0.3.0`. Identify this one by its digest.

Artifact | SHA-256
---|---
Git archive, uncompressed | `91001f5897f85f5ffa1c764a9e35a8ff48b8db042ba729d7f17668173a9fbb65`
`librsi-0.3.0-py3-none-any.whl` | `3b75baa737b568c4d1db32f525c4b2eae84e2658543436c18b75a7b643c78741`
`librsi-0.3.0.tar.gz` | `a721ce032d12be9f0a3b8c348c8f3048238d0bb70078ba057603be5ce5249505`
[Build](evidence/build-b28c087.json) | `08a7215309e102164e2b98338ec33fdbb592977d72c3fac8c9e84f78df277eea`
[Runtime checks](evidence/installed-b28c087.json) | `61074c696907af8f037a641b873457521a10060d909d04e12f61537284d93e18`
[Application checks](evidence/lifecycle-b28c087.json) | `73804da12b1bc694bdcb3516d8128ba1a76bcc962230db0b64b01ce0ee11dd33`
[Adoption pairs](evidence/adoption-b28c087.json) | `9f6790fdba59eb6f6a352df9fa3bbab1bff2e17af03c16fceb330017c2869636`
[Installed examples](evidence/consumers-b28c087.json) | `1533ee23bb698bad6c4e2b4c12c4041d08f965dac1a4c580786c1a18e5fe1b62`

Two fresh build trees gave identical normalized sources and the same
wheel both directly and from source. A separate repeat reproduced the
artifacts. The 945 build inputs comprise 943 distributed source files
and two additional inputs. Fifteen runtime files and three guides changed
from [2eea04e](build-consumer.md). Do not combine per-case observations
across builds to claim a passing suite.

## What changed for an application

In [four matched pairs](activation-protocol.md) the same thermometer
correction reached local verification with **56.1% lower median paired
CPU use**. This measures the complete path through `RSI.improve` with a
durable profile, two challengers, a guardrail and six distinct sensor
readings. Every run selected offset 2 and served 42 for a later reading
of 40. The operating system and Python package caches could be warm.
All pairs ran on one Linux x86-64 host with CPython 3.12.14.

Pair | First build | Prior CPU s | Current CPU s | Prior elapsed s | Current elapsed s
---:|---|---:|---:|---:|---:
1 | Prior | 23.497 | 9.429 | 23.825 | 9.602
2 | Current | 21.666 | 9.617 | 21.879 | 9.803
3 | Current | 23.582 | 10.485 | 24.047 | 10.679
4 | Prior | 22.353 | 9.695 | 22.601 | 9.903
Median | | 22.925 | 9.656 | 23.213 | 9.853

Each reduction below divides the saving by the prior value **within
that pair**. The median of those ratios can differ from a comparison
of column medians.

Measure | Prior median | Current median | Median reduction | Range of reductions
---|---:|---:|---:|---:
Process CPU | 22.925 s | 9.656 s | 56.1% | 55.5–59.9%
Elapsed | 23.213 s | 9.853 s | 55.9% | 55.2–59.7%
Recorded framework time | 23.179 s | 9.809 s | 56.0% | 55.3–59.8%
Peak process memory | 181,728 KiB | 154,316 KiB | 14.8% | 9.3–16.0%

The [measurement log](evidence/adoption-b28c087.json) includes 192
target calls with one score each. Each run spent 12 cohort evaluations
and 24 compute units. That means 24 case executions, including 16 for
development and native comparisons, four for qualification and four for
verification. No model or monetary spend occurred. An explicit serving
probe is separate. In all eight restarts the other wheel recovered the
identical outcome including original clocks, the recorded charge, the
native adoption receipt and the one-entry history without further
experimental calls.

The local [transaction checks](../../../tests/test_runtime_batch.py)
show that saving a 14-event workflow update with a repeated receipt can
replay each event once. A later call still rechecks the history. The
[record reader](../../../tests/test_record_reading.py) and
[writer](../../../tests/test_record_writing.py) retain distinctions between
metadata, numeric types and malformed envelopes. An initial profiling
harness changed only one import of the record writer and missed a bound
reference in the store. Those exploratory timings are excluded. Every
measured process used an independently installed wheel checked against
all 393 package files.

The workload informed implementation. This is a regression comparison
on a known case. It does not isolate the savings from each change or
predict savings on unseen applications. Four pairs do not qualify load,
concurrency, cross-platform compatibility or large journals. Reopening
one completed application on an older reader gives no general downgrade
guarantee. Back up profiles before changing environments.

## Installed checks

* **37 cases passed** on the [runtime selection](activation-selection.json)
  covering checked inputs over CLI, HTTP and MCP, exact replay, transactions,
  submission authority, direct comparison costs and Exchange revocation.
  The collector checked 417 input files, 257 loaded modules and 124
  distributions. A preliminary fixture-only collection missed the helper
  `tests/test_session_routes.py` required by the Exchange bridge. The
  declared selection includes it. The installed run collected every node.
* **13 cases passed** on the [same lifecycle selection](lifecycle-selection.json)
  used for [2eea04e](lifecycle.md). It checked 410 input files and 202
  loaded modules. The four longest cases took 44.82 s for transfer through
  drift and restart, 19.53 s for internal selector reuse, 18.04 s for
  recovery after publication and 15.02 s for a discovery lab. The sum of
  recorded pytest phase durations fell from 213.86 s to 107.74 s. Those
  two selections were run separately, outside the paired timing protocol.
* **25 contract cases and 26 operations cases passed** in two
  [additional selections](module-results.md) for the original module
  references. These used the same development installation. The proof
  checks also invoked a standalone Lean 4.21.0 compiler.
* Clean base installs on CPython 3.12.14, 3.13.5 and 3.14.10 each checked
  100 distributions, ten backend imports, a local recommendation and
  Exchange assets. The scheduling screen spent zero additional probes.
  The Node.js 24.22.3 worker preserved decoded values and saved 84 bytes
  per generated log in eight calls. Each shipping trial used 132 calls,
  selected the summary operation for further testing and kept the scan
  active. Comparing a single job setting against sorting alone supported
  a switch after 144 follow-up calls. An identical direct setting cost
  zero follow-up calls. The proposed change failed the comparison when a
  separate direct function was available, after 216 follow-up calls.
  These reused examples generated no deployment authority.

## Reproduce

Review the [protocol](activation-protocol.md) and run the standard-library
[checker](activation_check.py) with `python -IB docs/implementation/audit/activation_check.py`.
It checks build pins, pair order, call content, bills, clocks and recovery,
then recalculates the results. Receipt hashes bind the published files.
The checker cannot attest to physical measurements or the host clock.

For new observations use a trusted checkout with both commits and
the [locked offline cache](build.md). The development environments need
the pinned interpreter and dependency versions. Reserve enough local space
for both exports and the environments. Use a fresh working directory.
The collector refuses to overwrite an existing observation.

~~~sh
set -eu
a=docs/implementation/audit
work=$(mktemp -d)
for rev in 2eea04e b28c087; do
    tree="$work/$rev"
    sh "$a/rebuild.sh" "$tree" "$rev"
    (
        cd "$tree/src"
        export UV_PROJECT_ENVIRONMENT="$tree/dev"
        uv sync --offline --frozen --no-install-project --no-build --extra dev --python 3.12.14
        uv pip install --offline --python "$tree/dev/bin/python" --no-deps "$tree"/dist/*.whl
        uv pip check --python "$tree/dev/bin/python"
    )
done
tree="$work/b28c087"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 LITELLM_LOCAL_MODEL_COST_MAP=True
for selection in activation lifecycle; do
    "$tree/dev/bin/python" -IB "$a/wheel_checks.py" "$tree" \
        "$a/$selection-selection.json" "$work/$selection.json"
done
python -IB "$a/activation.py" --collect "$work/2eea04e" "$tree" "$work/adoption.json"
sh "$a/install-bases.sh" "$tree"
~~~

Use the [example commands](build-consumer.md#reproduce-the-checks)
starting at `cd "$tree/src"` immediately before the interpreter loop.
Individual runs can have different timings and decisions. The
[example assertions](../../../tests/test_audit_consumers.py) refer to
the original receipts. The [pair checks](../../../tests/test_audit_activation.py)
also challenge omitted or reordered pairs, an invented callback and
internally consistent changes to answers and bills.
