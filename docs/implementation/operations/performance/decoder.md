# Decoding an individual learning record

The [settled profile measurement](README.md#a-settled-adaptiveloop-investigation) showed that loading the full learning history had a higher allocation peak than replaying all five SQLite runs. The record decoder re-encoded the entire parsed outer document to make a cache key before constructing the record. That key could never yield a hit within a single public `deserialize_record` call because the cache is fresh and the outer record returns last.

The public text reader now skips that one lookup. It still parses and validates the entire envelope and compares the reconstructed root. Exact fingerprints include the full input and metadata wherever reuse is possible. Those paths include nested records, caller-provided mappings and store decoders that read several rows in one operation. There is no cross-call cache. A separate check in [the learning store](../../../../src/librsi/local/learning.py) lets a reader that already replayed a result verify its independent artifact against every canonical byte and the permitted artifact name.

## Isolated comparison

The [decoder samples](decoder-pair.json) compare commit `98d6b53396c3a1ee32fb79d19d34001a1680d50a` with only [records.py](../../../../src/librsi/records.py) replaced. This holds the SQLite and artifact changes constant. Reproduce from the repository root at the revision introducing this report. The [application probe](adaptive.py) uses the same paired timing and memory protocol for each storage mode.

```sh
python -IB - > /tmp/adaptive-decoder.json <<'PY'
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path("docs/implementation/operations/performance").resolve()))
import adaptive, measure
measure.BASE = "98d6b53396c3a1ee32fb79d19d34001a1680d50a"
measure.MODULES = ("records.py",)
with tempfile.TemporaryDirectory() as folder:
    print(json.dumps(adaptive.run(Path(folder)), sort_keys=True, indent=2))
PY
```

Both versions reproduced the same verified strategy and five run roots without changing the profile or dispatching another call. The clearest gain is about **4 MB less peak Python allocation** when reconstructing the complete history in either mode. Individual timing samples varied. The four compressed history pairs and three of the four plain history pairs used less CPU. The measurements cover this one bounded application fixture.

| Storage | Reader | Median wall ms | Median CPU ms | Peak Python MB |
| --- | --- | ---: | ---: | ---: |
| Plain | Complete learning history | 1,414.38 → 1,315.90 | 1,408.68 → 1,299.76 | 56.84 → 52.85 |
| Compressed | Complete learning history | 1,413.02 → 1,227.95 | 1,403.61 → 1,224.16 | 56.84 → 52.85 |
| Plain | SQLite control | 362.87 → 367.75 | 362.70 → 367.65 | 13.76 → 13.76 |
| Compressed | SQLite control | 383.31 → 495.41 | 382.37 → 490.98 | 13.25 → 13.25 |

All four original compressed SQLite control pairs were slower. An additional control used a new compressed profile, the same five histories and eight alternating process pairs. It measured just the SQLite operation and checked all 37 outer decoder invocations in each process retained fingerprints. Each state root and the full profile digest stayed fixed. In this repeat median CPU was 376.35 → 378.76 ms with five of eight pairs faster. The timing spread leaves the effect on SQLite CPU inconclusive. No SQL speedup is attributed to this decoder change.

| Repeat control, CPU microseconds | Pair 1 | Pair 2 | Pair 3 | Pair 4 | Pair 5 | Pair 6 | Pair 7 | Pair 8 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 374866 | 364648 | 361548 | 371605 | 377832 | 387628 | 570472 | 482303 |
| Candidate | 384314 | 359415 | 357242 | 339566 | 401917 | 435185 | 384659 | 373216 |

The large nested artifact must still be parsed and validated. Separate passes are independently checked even when their contents appear identical.

## Validation

The [reader regression](../../../../tests/test_record_reading.py) observes the fingerprints used on the public and multi-row paths. It checks that repeating nested artifacts can still share a validated object, that equal semantic roots with different numeric metadata remain distinct and that altered nested and outer identities fail closed. An independent reader must still verify the bytes even after a successful earlier read.

The following 21 focused cases passed in two invocations on the candidate. They include deep nested input, malformed envelopes, telemetry compatibility, restart after an interrupted change, legacy histories and independently stored action results.

```sh
python -IB -m pytest -q -p no:cacheprovider \
  tests/test_record_reading.py tests/test_record_boundaries.py tests/test_learning_artifact_replay.py \
  tests/test_record_efficiency.py::test_repeated_nested_records_validate_once_without_conflating_metadata \
  tests/test_record_efficiency.py::test_decode_reuse_does_not_survive_an_outer_call \
  tests/test_record_efficiency.py::test_same_root_metadata_preserves_numeric_types_and_signed_zero \
  tests/test_record_efficiency.py::test_same_claimed_root_does_not_hide_changed_nested_data \
  tests/test_learning_store.py::test_tampered_artifact_and_cross_profile_active_binding_reject \
  tests/test_learning_reliability.py::test_telemetry_changes_only_metadata_and_legacy_is_preserved \
  'tests/test_adaptive_loop.py::test_adoption_survives_restart_and_changes_next_task[LocalLearningStore]' \
  tests/test_block7_runtime_records.py::test_runtime_records_round_trip_as_canonical_registered_types
```
