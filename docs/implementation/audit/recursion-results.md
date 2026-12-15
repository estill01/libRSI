# Where recursion lost value

**Default to direct optimization for these workloads.** Repeating selector
training used 5,904 extra evaluation units across 36 streams. No candidate
passed qualification. Reusing the unchanged selector for longer amortized
that expense without producing new quality gains. Every one of the eight
settings had a negative upper confidence limit against ordinary direct
search at the registered price.

## What we measured

The [registered design](recursion-protocol.md) follows the earlier
[1,344-row reanalysis](recheck_qualification.py). The earlier recursive
and adaptive arms averaged 54.10 and 37.37 evaluations under a common
limit. Their adjusted interval for recursion minus adaptive search was
[−0.00635, 0.00381]. Here the reinvestment and memory controls use **every
unit** spent by the recursive arm within each stream, regime, snapshot and
horizon, even if the selector revision fails.

The first attempt stopped before a complete stream. Native stagnation
stopped one 41-trial search at 23. The [amendment](recursion-amendment.md)
fixed a restart rule before measuring any complete outcomes. The new
run used 1,470 restarts. No completed stream was dropped. The first
analysis replay compared in-memory tuples with JSON lists. Comparing
canonical JSON resolved that representation mismatch without changing
a measurement.

The two source rounds paid 2,892 and 3,012 units, including 660 and
780 for qualification. Of 72 rounds, 48 stopped for no development gain.
The other 24 failed the fresh qualification screen. The 11,520 recorded
downstream jobs include overlapping prefixes and counterfactual decisions.
Only the 36 independent streams count toward each paired interval.

The table shows **recursive minus comparator** in points per job on
a 100-point quality scale after charges. A positive value favors recursion.
Rollbacks count protected declines after a switch in the recursive arm.
Both ordinary direct search and recursion picked the same downstream actions,
so their rollbacks also coincide. The counts repeat across snapshots.

Generation | Inputs | Jobs | Direct | Reinvest | Memory | Leave alone | Rollbacks / switches
---: | --- | ---: | ---: | ---: | ---: | ---: | ---:
1 | ordinary | 4 | −1.004 | +0.121 | +0.242 | +0.526 | 6 / 72
1 | ordinary | 16 | −0.251 | −0.201 | −0.042 | +0.616 | 48 / 272
1 | shifted | 4 | −1.004 | −0.451 | −0.466 | +2.590 | 3 / 90
1 | shifted | 16 | −0.251 | −0.162 | −0.094 | +3.340 | 4 / 348
2 | ordinary | 4 | −2.050 | +0.210 | +0.124 | −0.520 | 6 / 72
2 | ordinary | 16 | −0.5125 | −0.216 | −0.158 | +0.354 | 48 / 272
2 | shifted | 4 | −2.050 | −0.293 | −0.209 | +1.544 | 3 / 90
2 | shifted | 16 | −0.5125 | −0.244 | −0.234 | +3.079 | 4 / 348

The largest positive comparison with reinvestment was +0.210 points.
Its simultaneous 95% interval was approximately [−0.55, +0.97].
No adjusted lower limit against reinvestment exceeded zero. Positive
results against leaving the application alone can come from ordinary
optimization. Crediting them to a change in how it optimizes would be
incorrect.

## Interpretation and limits

* This measures **the decision to try** two generations, including the
  refusal to change. With no successful revisions, the conditional effect
  of a successfully revised selector remains unidentified. The original
  E2E-009 transfer question stays open.
* With these observations the gross gain against ordinary direct search
  is exactly zero. Even infinitely many stationary jobs could at most
  erase the per-job setup penalty. At zero evaluation price the two
  approaches tie before CPU. Doubling that price doubles the gap.
* The small source panels and two proposals per generation have limited
  power. The experiment covers only three generated domains, a specific
  search space and implementation, one depth, and two horizons. Timings
  reflect local execution and include cold startup. The price and CPU
  conversion are assumptions. Equal evaluation counts do not guarantee
  equal runtime. See [all 32 intervals, timings and
  sensitivities](evidence/reuse-2cf60f0.json).
* Look for a stable recurring workload, a meaningful alternative search
  policy and many future uses before funding local pilots. Require a
  held-out lower bound on incremental value after paying for all unsuccessful
  attempts. Prefer direct search or abstention on drift, a protected loss,
  weak evidence, or inadequate volume. See [how to make a local
  decision](../../reuse.md).

## Reproduction

The measurements came from commit
`2cf60f0a844631eb70d2ff1658cfc2143ffa554f` on Linux x86-64 with
CPython 3.12.14 and the project's frozen dependencies. Two worker
processes executed the streams. The [raw archive](evidence/reuse-2cf60f0.jsonl.gz)
pins the timings. The standard-library checker rederives assignments,
charges, matching, gains, adjusted intervals and all gate decisions without
loading libRSI. It checks recorded hash continuity. It cannot recover
hidden search histories or prove the integrity of an untrusted sensor.

```sh
python -I -S docs/implementation/audit/recheck_reuse.py --check
```

For the stronger check, use an installed checkout with the same dependency
resolution. The replay regenerates every non-clock result, including the
candidate, verification, monitoring and memory commitments. To capture
new timings use a new output file. Never overwrite the registered archive.

```sh
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
S=docs/implementation/audit/evidence/reuse-2cf60f0
python -m benchmarks.recursion.analysis "$S.jsonl.gz" --check "$S.json" --replay --workers 2
python -m benchmarks.recursion.run fresh.jsonl.gz --workers 2
python -m benchmarks.recursion.analysis fresh.jsonl.gz
```
