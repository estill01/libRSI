# When did the extra computation help?

The clearest tradeoff was an equivalence check. It caught an input on
which a proposed expression divides by zero. **With one such input in 16,
the check prevented eight retained failures across eight seeds.** Where
that input never appeared, rejecting the cheaper expression cost 0.02
score units. A separate check of a valid expression changed no decision.

These are synthetic comparisons on a fixed roster. All 240 arm records
from [revision 51ed94a](https://github.com/estill01/libRSI/tree/51ed94a39fd0899d7b2ff75a83c96ebe1a9f002f/benchmarks/ablations)
passed the [frozen protocol](ablation-protocol.md) and a fresh replay.
There were no reruns for selection, protocol changes or excluded records.
This supplements the [original qualification results](qualification.md).

## Paired outcomes

Each row covers eight seeds. Gain is mean retained score less the
unchanged baseline. The effect is gain with the capability **on minus
off**. Brackets give simultaneous two-sided 95% Student intervals across
the 20 comparisons. Win, tie and loss counts compare on with off.
Regressions count seeds where retained score fell below the unchanged
baseline in each arm. A zero gain after a decline includes the cost of
the investigation in the separate invoice below.

### Ordinary terminal observations

Computation | Gain on / off | Effect [limits] | Wins / ties / losses | Regressions on / off
--- | ---: | ---: | ---: | ---:
Quadratic | 0.066077 / 0.066077 | 0 [0, 0] | 0 / 8 / 0 | 0 / 0
Polynomial | 0.067841 / 0.066077 | +0.001765 [−0.002028, +0.005557] | 8 / 0 / 0 | 0 / 0
TPE | 0.066077 / 0.066077 | 0 [0, 0] | 0 / 8 / 0 | 0 / 0
Generated hybrid | 0.066077 / 0.066077 | 0 [0, 0] | 0 / 8 / 0 | 0 / 0
Constraint solver | 0.052689 / 0.017940 | +0.034748 [−0.043917, +0.113413] | 4 / 3 / 1 | 0 / 0
Space reduction | 0.392090 / 0.378888 | +0.013202 [−0.056936, +0.083339] | 2 / 4 / 2 | 0 / 0
Simplification | 0.060000 / 0 | +0.060000 [+0.060000, +0.060000] | 8 / 0 / 0 | 0 / 0
Proof, valid rewrite | 0.060000 / 0.060000 | 0 [0, 0] | 0 / 8 / 0 | 0 / 0
Proof, hidden pole | 0 / 0.020000 | −0.020000 [−0.020000, −0.020000] | 0 / 0 / 8 | 0 / 0
Learned proxy | 0 / 0 | 0 [0, 0] | 0 / 8 / 0 | 0 / 0

### Changed terminal observations

Computation | Gain on / off | Effect [limits] | Wins / ties / losses | Regressions on / off
--- | ---: | ---: | ---: | ---:
Quadratic | 0.042911 / 0.042911 | 0 [0, 0] | 0 / 8 / 0 | 1 / 1
Polynomial | 0.043277 / 0.042911 | +0.000365 [−0.020075, +0.020806] | 3 / 0 / 5 | 0 / 1
TPE | 0.042911 / 0.042911 | 0 [0, 0] | 0 / 8 / 0 | 1 / 1
Generated hybrid | 0.042911 / 0.042911 | 0 [0, 0] | 0 / 8 / 0 | 1 / 1
Constraint solver | 0.023810 / 0.008996 | +0.014814 [−0.039630, +0.069258] | 3 / 3 / 2 | 1 / 0
Space reduction | −0.339504 / −0.319872 | −0.019632 [−0.320352, +0.281088] | 1 / 4 / 3 | 8 / 8
Simplification | 0.060000 / 0 | +0.060000 [+0.060000, +0.060000] | 8 / 0 / 0 | 0 / 0
Proof, valid rewrite | 0.060000 / 0.060000 | 0 [0, 0] | 0 / 8 / 0 | 0 / 0
Proof, hidden pole | 0 / −0.038750 | +0.038750 [+0.038750, +0.038750] | 8 / 0 / 0 | 0 / 8
Learned proxy | 0 / 0 | 0 [0, 0] | 0 / 8 / 0 | 0 / 0

No adjusted exact sign probability fell below 0.15625. Point intervals
occur where the tested effects were identical on every seed. They say
nothing about the frequency of failure inputs elsewhere. An interval
crossing zero cannot establish a gain or equivalence.

## Why the decisions differed

* **Quadratic, TPE and generated hybrid** each replaced a single draw
  after eight shared observations. None displaced the same development
  winner. One generated point repeated an observation and triggered the
  ordinary fallback. These results leave longer adaptive searches open.
* **Polynomial** used a cross term that the separable fit lacks. All
  eight choices improved ordinary scores, but five lost to the control
  after the reference coefficients changed. The fitted proposal also
  changes the optimizer, so the effect cannot be assigned solely to the
  cross term.
* **Constraint solving** found a feasible point on every seed. Bounded
  rejection sampling found one on two seeds. Z3 returned the same
  (32, 8) point each time. Two of its changes were declined and one
  retained change regressed after the shift. This tests one thin feasible
  set against a 32-draw limit.
* **Space reduction** removed a provably irrelevant coordinate, saving
  50 metered units per run after proof costs. Mean process CPU time rose.
  On the changed range every retained choice lost to the baseline in
  both arms. Correct algebra cannot certify future input distributions.
* **Simplification** removed six operations per invocation on a redundant
  square. Its score gain is fixed by the declared operation price. The
  extra evaluation work reduced that gain to 0.057332 at the protocol's
  illustrative investigation prices. No speedup follows from this score.
* **Proof** had an extra cost of 11 units on the valid rewrite and 15 on
  the unsafe one. All arms tested the unsafe candidate in shadow, with
  eight errors each. The enabled check kept every error out of its
  retained results. The masked arm retained all eight errors, as did off.
  Under the fixture's score rule, the unsafe expression earns 0.94 when
  defined and zero otherwise. The original earns 0.92. Algebraically the
  score advantage of vetoing it changes sign at a failure frequency of
  1 in 47, before investigation costs. This describes the scoring rule,
  without estimating a real failure rate or granting permission to use an
  invalid rewrite.
* **Learned proxy** passed its separate reference qualification on all
  eight seeds and improved routing accuracy in development. Every lower
  validation bound on direct routing accuracy was negative. The host
  declined all eight changes and the fallback also retained the baseline
  throughout. The extra investigation cost 0.004096 per run at the
  illustrative prices.

## Work paid for

Values are means per arm over eight seeds. Within each triple, the order
is **on / off / masked**. Masked runs acquired the same information as on
and reproduced every off outcome. CPU times compare on and off on this
host, including fits, checks and assessments. No CPU timing is a gate.

Computation | Evaluations | Compute units | Mean CPU ms on / off | Declines on / off
--- | ---: | ---: | ---: | ---:
Quadratic | 18 / 18 / 18 | 297 / 297 / 298 | 2.60 / 1.51 | 0 / 0
Polynomial | 18 / 18 / 18 | 385.875 / 297 / 386.875 | 43.18 / 1.48 | 0 / 0
TPE | 18 / 18 / 18 | 297 / 297 / 298 | 4.01 / 1.53 | 0 / 0
Generated hybrid | 18 / 18 / 18 | 297.125 / 297 / 298 | 1.69 / 1.37 | 0 / 0
Constraint solver | 10 / 6.25 / 6.25 | 161 / 129 / 130 | 17.98 / 1.47 | 2 / 6
Space reduction | 15 / 15 / 15 | 1,471 / 1,521 / 1,543 | 25.12 / 12.59 | 0 / 0
Simplification | 10 / 5 / 5 | 808 / 640 / 648 | 10.55 / 4.48 | 0 / 8
Proof, valid rewrite | 10 / 10 / 10 | 811 / 800 / 811 | 13.24 / 8.40 | 0 / 0
Proof, hidden pole | 10 / 10 / 10 | 1,135 / 1,120 / 1,135 | 21.76 / 8.36 | 8 / 0
Learned proxy | 18 / 10 / 18 | 256 / 160 / 256 | 7.86 / 1.06 | 8 / 8

Declines include abstentions. Six off runs in the constraint cell and
all eight off simplification runs supplied no challenger. There were
zero verification rollbacks. The changes in the novel sample arrived
after verification. No nonzero mean effect changed sign under the
registered price, doubled price or CPU sensitivity. The CPU sensitivity
made every zero mean effect negative. Timings include host contention and
can vary across runs. The cells share seeds and differ in outcome scales.
Pooling their quality differences would hide these distinctions.

## Recheck the observations

The [compressed evidence](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/evidence/ablation-switches.json.gz)
contains 240 records, 50,368 downstream case scores, charges, timings,
split and proof identities, model information and all 20 paired summaries.
Its SHA-256 is
`ff37c4c765c7b44bb5443065587c68379750d199a01b7325c7684abc37623494`.

From a checkout containing the archive, run the
[standard-library reference check](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/recheck_ablations.py)
with Python 3.12 or later. The script also accepts the archive path as
its sole argument, so it works separately from the repository.

```sh
python -I -S docs/implementation/audit/recheck_ablations.py
```

This verifies the published digest, regenerates inputs and split identities,
checks case scores, retention and charges, and recalculates all 20 effects.
It inverts the Student distribution by integrating powers of cosine.
It treats learned proposals, solver records, optimizer work counts and
timings as observations. For a fresh execution of the scientific methods,
use the [protocol's environment](ablation-protocol.md#reproduction)
and the frozen checkout to run

```sh
python -m benchmarks.ablations --check docs/implementation/audit/evidence/ablation-switches.json.gz
```

The evidence was created after the frozen source revision. Copy the
archive into that checkout or pass its absolute path. The checker validates
the frozen benchmark sources, recomputes every decision and invoice, and
replays every arm except timing. The roster exercises one last proposal
opportunity, one synthetic equation, one redundant coordinate, two rewrite
conditions and one routing rule. It provides no evidence of general
superiority, deployment readiness or sustained recursive gains.
