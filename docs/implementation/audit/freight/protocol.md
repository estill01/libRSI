# Freight trial cost protocol

Freeze this protocol, the [example](../../../../examples/freight/run.py),
[collector](collect.py), [reducer](score.py) and framework revision before
opening tasks 0–3. Development used separate consignments, including tasks
4 and 5 on Python 3.12. The development observations included a held choice
that would have cleared the earlier impact check, a large gap between a
cold clock and the callback estimate, and a serving loss on short operations.
This is a targeted replication and sensitivity check on this host.

## Questions

1. Does a floor from prior matching **dispatches** reduce the median
   absolute forecast error on matched trials? Count wins, losses and ties.
2. How much does the change affect total investigation expense under a
   fixed offer stream? Count all attempted studies, including holds and
   skipped opportunities. A policy that holds cannot acquire the other
   policy's timing.
3. Does the result still beat the unchanged implementation after serving
   and research expenses? Compare both a fixed setting and an actual
   batched advice lookup with a developer who already knows the direct
   setting. Report costs separately for both operations and horizons.

The primary cost statistic is the first comparison. The primary end-user
statistic is incremental projected net time for the history policy versus
the callback policy under batched advice. Report the difference versus
direct selection as well. The three interpreters share a machine and the
sample is small. No population effect or production time saving is inferred.

## Design and stopping rule

Run Python 3.12.14, 3.13.5 and 3.14.10 sequentially with the same checkout
and previously installed base dependencies. For each interpreter start four
fresh processes, in order, for summary, highest charge, highest charge and
summary. Per process run three short windows (2,400 uses) followed by one
long window (240,000 uses). Each period contains 12 calls of the selected
operation. Carry forward only the observed timings the history policy
could have obtained, within each interpreter. Mark actual numerical import
state. A match requires the fingerprint and all 132 planned calls. Retain
a full adverse impact review. A partial comparison cannot supply a floor.

The first order identifier is 10,000,000 plus the Python minor times
1,000,000, task times 10,000 and window times 1,000. Each shipment uses
its own order number as the seed. Each window includes 12 profiling
requests, 12 newly captured requests starting 100 later, ten independent
SQL answers starting 200 later and 192 service requests starting 300
later. These use separate identities and a common four-size mix. The
fixtures include repeated integer items, signed adjustments, heterogeneous
invoices and required order of first appearance.

Observe both functions in one fresh workflow. Isolate one planned operation
per trial so we can measure both workloads. The [interactive example](../../../../examples/freight/run.py)
lets the allocation policy choose between both. Use three repeats with
eight development, four qualification and ten verification groups. Use
the default allocation fraction 0.1, a two-second estimated price ceiling
and a 15-second native budget. Price one nanosecond of elapsed gain at one
nanosecond of work, with one additional nanosecond per trial call. Include
zero model or external calls. The host keeps the original setting.

Run the callback-only and learned estimates before dispatch. The lab
separately authorizes the callback policy for measuring counterfactual
outcomes. A second policy can only raise that price. Reuse observations
of the same dispatch when both would have chosen it. No learning from
a trial skipped by the history policy. Reprice any completed impact review
through dispatch including both screens, original startup, planning and
SQL. Preserve the original holds. Measure the direct control on every
window, including rejected comparisons. Keep every result. A technical
failure requires recording the failed attempt and describing any changes
before continuing.

## Cost and answer accounting

- Compare each quote against measured dispatch wall time plus actual call
  charges. The host's own work before and after dispatch is separate.
- For each policy include workflow generation, scouting, capture, witnesses,
  preparation, its own screening time and, if selected, actual dispatch,
  report review, the entire service comparison and call charges. Charge the
  worker's residual startup or output overhead once, to its first window,
  even for a skipped trial. The outer collection script and later analysis
  are experiment administration. No operator labor, network or rollout
  charges are assumed.
- Measure eight batches of 24, rotating the first path each batch. The
  paths are the baseline, the known faster setting, the proposed setting
  held fixed, and `choices_for` including request construction and lookup.
  The direct control sets `index` or `single` immediately on each call.
  It gets free prior knowledge, research and rollout. This is a demanding
  reference for judging the value of search. A fixed setting assumes
  separate host version control. No user installation changes.
- Confirm all four paths against SQL, including dictionary order, on
  all 192 service requests. Use the difference in summed service times
  divided by 192 as the projected per-use gain. Use exactly zero gain
  for every hold. Deduct research costs even on a loss. A statistical
  check of the setting can clear while a later service path loses money.
  Report those outcomes separately.
- Retain raw timing groups and full synthetic receipts. Verify their
  structure, digests, clocks, matching history, prices, exact payback
  and sequence offline. The replay cannot certify original wall clocks
  or recover private per-request values from digests.

## Repeat

Set `PY312`, `PY313` and `PY314` to the three matching interpreter paths
with base dependencies present. The worker imports the framework from
the checkout explicitly. Each folder must be fresh.

```sh
work=$(mktemp -d)
audit=docs/implementation/audit/freight
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
for python in "$PY312" "$PY313" "$PY314"; do
    "$python" -IB "$audit/collect.py" --output "$work" || exit 1
done
"$PY312" -ISB "$audit/score.py" --folder "$work" --save "$work/observations.json.gz"
```
