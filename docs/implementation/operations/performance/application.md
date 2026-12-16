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
