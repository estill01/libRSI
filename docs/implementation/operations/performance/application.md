# The cost of a complete learning pass

[Reproduction script](application.py) · [Earlier history-only study](decoder.md) · [Ordinary consumer](../../../../examples/adaptive_strategy.py)

## Measurement plan

A first diagnostic pass pointed to reconstruction of nested evidence during
recovery and first observation. Compare each encoding separately. The goal
is less computation on the same records, with no new permissions, skipped
validation or cross-operation cache. The earlier history benchmark remains
a separate result.

* Start from [5f90022](https://github.com/estill01/libRSI/tree/5f900229e91d60076b87a700293f32b1db55aae3).
  Overlay just `identity.py` and `records.py` from the candidate package.
  Both use the same consumer, with the existing store option exposed as
  `--compress`. No external models, installations or server.
* For plain and compressed output, run four paired trials, alternating
  which version goes first. Use a fresh interpreter and the same empty
  profile pathname each time. Reusing the pathname matters because artifact
  references include their absolute locations. Leave every submitted
  problem and verification unchanged.
* Measure the ordinary application including two tasks, an interrupted
  pass, recovery to a verified decision and a later task after reopening.
  Time the three store lifetimes separately inside that measurement.
  Exclude imports. Then watch the profile, open the pass and read it
  again. Record process CPU and elapsed microseconds, the Linux process
  lifetime peak resident set in KiB, and total durable bytes after close.
  System caches may be warm. Small differences and cold-start rankings
  can be noisy. Count the direction within pairs and report medians.
* Before collecting pairs, an unmodified dry repeat showed the same
  semantic results but different stored bytes. Adapter and host-call
  metadata contain real wall and CPU readings. In the worker only, supply
  deterministic counters to the two imports in `learning_telemetry` for
  both versions. Keep all fields, completion paths, disk operations,
  resource accounting and checks. The enclosing wall and CPU timers use
  the actual process clocks. The synthetic internal readings provide no
  cost evidence. No product clock or saved application changes.
* Require the same complete profile bytes on every trial within one
  encoding. Require the same native result, installed strategy, subsequent
  error and observed evidence across versions and encodings. Exclude
  event timestamps. Reject any change from opening or inspecting the
  completed profile. Check that 18 adapter receipts remain visible.
* The main comparison is CPU for the entire application. Inspect
  recovery and first view separately. A new compression option in an
  example does not imply that compression is free or appropriate everywhere.
  If the paired observations do not support an improvement, say so.
  Test historical, aliased, malformed and unusually deep evidence
  independently from timing.

Run with the same CPython 3.12 environment from the repository root.
The script uses Git to obtain the baseline package. Running it writes
only temporary profiles and the requested report.

```sh
python -IB docs/implementation/operations/performance/application.py > /tmp/app-pairs.json
python -ISB docs/implementation/operations/performance/application.py --check /tmp/app-pairs.json
```

## Observed results

On Linux x86-64 with CPython 3.12.14, SQLite 3.53.1 and zlib 1.3.2,
all eight pairs used less CPU for the complete application. Recovery
accounts for most of the difference. The operator's first read improved
in seven pairs. The repeat reads and the short task following adoption
have mixed results. These are descriptive measurements of one ordinary
host on this machine. They do not predict the cost of a larger profile.

| Storage | Operation | Median CPU ms, before → after | Median elapsed ms, before → after | Median paired CPU change |
|---|---|---:|---:|---:|
| Plain | Full application | 4,110 → 3,321 | 4,212 → 3,433 | −18.8% |
| Plain | Recovery through decision | 4,060 → 3,282 | 4,151 → 3,383 | −18.8% |
| Plain | First inspection | 1,639 → 1,565 | 1,642 → 1,568 | −2.8% |
| Plain | Repeat inspection | 2.88 → 2.94 | 2.89 → 2.94 | −2.8% |
| Compressed | Full application | 4,360 → 3,751 | 4,448 → 3,889 | −16.0% |
| Compressed | Recovery through decision | 4,308 → 3,710 | 4,382 → 3,837 | −15.9% |
| Compressed | First inspection | 1,769 → 1,576 | 1,777 → 1,581 | −12.3% |
| Compressed | Repeat inspection | 2.71 → 2.76 | 2.72 → 2.76 | +1.7% |

A median of within-pair changes can differ in sign from the change
between two medians. Median peak resident memory across process lifetimes
was 90,900 → 89,070 KiB plain and 93,822 → 90,588 KiB compressed. This
measure includes imports and verification. The plain profile took
28,779,342 bytes. Optional compression took 3,180,925 bytes, about 89%
less, with more CPU in this example. Use `LocalLearningStore(..., compress=True)`
when storage justifies the cost. It applies to new writes. An older
profile remains readable without bulk migration. Try
`python examples/adaptive_strategy.py --data-dir ./ideas --compress`.
The default remains unchanged.

The [sample report](application-pair.json) includes input hashes, process
order, timings, decision identities and visible event digests. Its SHA-256
is `49a640ea3c4b685d8bbe7c50bd7bff281b35a43ed211a1dc8ed5a590582eb4a7`.
The reported profile digests are specific to the temporary directory.
Within each encoding every process produced identical durable bytes.
Both encodings produced the same 16 logical events, 18 adapter receipts
and changed strategy, which attained zero error on the next example.
Recheck the recorded inputs and recompute the table with
`python -ISB docs/implementation/operations/performance/application.py --check docs/implementation/operations/performance/application-pair.json`.
Fresh timings and temporary location digests will differ.

## Why the cost changed

[Canonical encoding](../../../../src/librsi/identity.py) handles built-in
mappings and sequences directly, retaining string-key checks, cycle
detection, immutable copies, custom mapping behavior and the fallback
for deep inputs. [Mapping reconstruction](../../../../src/librsi/records.py)
skips fingerprinting the one-use outer envelope in a fresh decoder.
The root and full structure are still verified. Nested documents can
still repeat and must distinguish metadata with the same semantic root.
No cache survives the operation.

Fourteen [representation](../../../../tests/test_identity_learning.py)
and existing boundary cases covered repeated metadata, signed zero,
subclasses, aliases, deep or malformed input and changed roots. Four
workflow checks covered the resumed application with operator labels,
a legacy verifier failure and conflicting recovery, a substituted
measurement stage and a repeated submission. The original no-clock-control
application was also run separately with compressed output and captions.
