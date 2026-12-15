# How much time do live operation checks cost?

The [stockroom experiment](stockroom.md) spent much more time running a
comparison than executing lookups. Profiling a smaller, unrelated panel
suggested one avoidable cost in checking callback identities. The original
stockroom results and hold remain unchanged.

The [operation adapter](../../../../src/librsi/tuning/operation.py) still
fingerprints the visible code and defaults of each callback, checks
metadata and reads the current host version on every guarded boundary.
It now seals the original v1 protocol digest once. Each subsequent check
compares fresh descriptors directly. Mutable or unusual metadata still
uses canonical hashing. The host remains responsible for reporting changes
in closures, dependencies and other opaque state through its version.

## Off-study comparison

The [script](check_cost.py) verifies a historical adapter against a pinned
digest and loads it alongside the revised adapter in the same local Python
3.12.14 process. Both use the same other library code, logical source path,
fixture and trial identity. The historical file is from
[7530612](https://github.com/estill01/libRSI/commit/7530612e6b0b5ac20c0fbb72c49329ae097ee1ca).
The measurement used a shared development checkout. The
[raw observations](check-cost.json) identify both exact module contents
and the measurement script by SHA-256.

One unrecorded warmup pair preceded nine alternating pairs. Each arm
timed 2,048 calls to the existing trial check, then separately timed
preparing and running a fresh trial on generated integer inputs. Both
versions selected width four, performed 84 invocations and scores and
read the host version 255 times in each full run. The isolated batch
required all 2,048 additional reads. No stockroom panels were used.

| Observation | Previous median | Revised median | Median revised / previous within pairs | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| Checks, elapsed | 60.06 ms | 24.65 ms | 0.407 | 9/9 |
| Checks, process CPU | 59.95 ms | 24.65 ms | 0.400 | 9/9 |
| Full trial, elapsed | 122.33 ms | 131.27 ms | 0.973 | 6/9 |
| Full trial, process CPU | 105.06 ms | 112.81 ms | 0.959 | 5/9 |

The isolated check is consistently cheaper here. **Total time remains
inconclusive.** Both full-trial medians increased, despite slightly lower
paired ratios. One revised run took 330 ms. All observations are retained.
An earlier exploratory prototype also showed lower check costs and more
consistent full-trial timings. No production speedup, change to economic
decisions or effect on other hosts follows from either comparison.

## Reproduce

Use a trusted checkout with that Git object and an editable install. The
script executes both source versions. Timings will vary with the host.
The focused checks verify the old identity formula, mutable defaults,
metadata drift, version checks, cancellation, durable replay and changes
before another paid proposal.

```sh
python -IB docs/implementation/operations/applications/check_cost.py
python -IB -m pytest -q -p no:cacheprovider \
  tests/test_tuning_operation_identity.py \
  tests/test_tuning_operation.py::test_persistent_binding_rejects_changed_transport_protocol_and_host_version \
  tests/test_tuning_operation_revision.py::test_drift_in_flight_discards_output_before_scoring_and_stops_dispatch \
  tests/test_tuning_operation_revision.py::test_durable_replay_cannot_weaken_or_replace_the_guard \
  tests/test_tuning_operation_revision.py::test_cancellation_prevents_later_version_reads_and_dispatch \
  tests/test_tuning_operation_revision.py::test_local_reads_outside_pilot_gates_ledger_locks_and_data_transactions \
  tests/test_tuning_operation_providers.py::test_change_during_scoring_blocks_the_next_paid_proposal \
  tests/test_tuning_operation_providers.py::test_replay_reuses_the_invoice_only_for_the_same_proposer
```
