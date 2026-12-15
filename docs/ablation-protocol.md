# Which computations change the retained result?

BEN-006 supplement, protocol `switches-v1`. Preserve the original
[12-policy study](qualification.md), including its findings. That comparison
covers direct policies, evolutionary search, deterministic model adapters,
reflection, adaptive selection, recursion and a history mask. A symbolic
workload alone cannot tell us whether an equivalence proof changes a
decision. This supplement isolates nine additional decisions, with two
conditions for proof. It tests bounded mechanisms on synthetic data.

## Assignment and information

Freeze the [runner](../benchmarks/ablations/) and this protocol before
measuring the registered roster. Use `registered-0` through `registered-7`
once each. The seed for a role is the first eight hexadecimal digits of
SHA-256 of `switches-v1/{label}/{role}`, interpreted as an integer.
[The generator](../benchmarks/ablations/work.py) fixes the role names,
input distributions and reference answers. Pilot labels are disjoint.

Run each of the ten cells on every label under all three policies, for
240 arm records. Rotate the order `off, on, masked` left by the label
index modulo three. **Off** skips the capability and uses the host
fallback. **On** runs it and allows its result into the policy. **Masked**
pays the same acquisition bill and discards its result. The masked and
off arms must have identical downstream decisions, measurements and host
proposal charges. Their cost difference identifies the acquisition bill.
No failed or unfavorable seed can be replaced. Report any failed campaign
or amendment before changing the protocol.

Each arm reserves five disjoint samples of 16 inputs with an
`EvidenceLedger`. Repeated inputs with changed answers fail the overlap
check. The proposer sees only development observations or a fixed task
contract. Validation, verification, ordinary terminal and novel terminal
are separately sealed against a frozen challenger, baseline and scorer.
Terminal samples test the same retained choice in two conditions. They
cannot nominate a new candidate, influence rollback or update a history.

## Switches

* **Quadratic**, **polynomial**, **TPE** and **hybrid** share the same
  calibration observations and eight distinct random development points
  in the integer square 0 through 32. For the last slot, respectively
  call the native NumPy and SciPy separable quadratic, degree-two
  `SymbolicRegression` with cross terms and analytic gradients, Optuna
  Bayesian proposer or a newly generated search program. For the latter,
  call `Portfolio.ranking` once after eight observations and execute its
  induced `Hybrid`. The fallback is one fresh seeded random point. An
  absent or repeated proposal uses that same fallback. Warm-up and
  fallback each permit at most 32 draws. There is no adaptive reallocation.
* **Constraint** has a single slot without warm-up. Ask Z3 for a point
  satisfying `x + 2y = 48`. The host independently checks this condition.
  Fallback tests up to 32 seeded draws, then abstains. The existing system
  at (0, 0) is exempt. This contrasts a solver with bounded rejection
  sampling on one equation. It does not compare all feasibility methods.
* **Reduction** uses the complete utility `1 - (x-z)**2/64 + y-y` on
  integer settings 0 through 8. Sample six nonbaseline grid points
  without replacement. On a verified identity, `Certificate.reduce_space`
  replays the proof and fixes y at zero. The fallback keeps both controls.
  The observed z moves from [3, 8) to [0, 2) in the novel sample.
* **Rewrite** lets `Expression.simplify` propose a shorter implementation
  of an expanded square containing two redundant add/subtract pairs.
  The fallback keeps the original. This measures the opportunity to
  simplify against leaving the expression alone.
* **Proof-safe** and **proof-hole** hold the search, proposed rewrite and
  numerical observations fixed. The candidate computes `(x+k)**2`. In
  the second cell it also multiplies and divides by `x-k`. Only the on
  arm requires a verified Z3 equivalence certificate over the full real
  domain. A counterexample or unresolved proof vetoes retention. The
  ordinary sample misses the pole. The novel sample contains it once
  and includes larger arguments. This is a designed stress frequency.
* **Proxy** uses `develop_evaluator` with 16 fit, 16 validation and 64
  qualification references on separate streams. Each reference measures
  success probability `0.1 + 0.8p` for a uniform signal p. The incumbent
  uses the misleading legacy signal `1-p`. The native nuisance and
  qualification rules remain in force. The selected proxy routes an
  observation to class one at a prediction of at least 0.5. Compare to
  constant class zero on actual Bernoulli outcomes. The novel sample
  reverses the probability relationship. No proxy supplies a final label.

Calibration runs the prediction `x*a + y*b` on fresh byte pairs and
scores one minus squared error divided by 16,384 squared. The reference
coefficients are drawn in 5 through 27 with additive integer noise from
−16 to 16. The novel sample replaces each coefficient c by 32−c.
Arithmetic executes the real procedure on integer inputs. Wrong or
undefined answers score zero and remain in the evidence. Correct answers
score one minus the procedure's declared operation count divided by 100.
That scale values simpler arithmetic without assuming a speedup.

## Retention, invoices and inference

Select the highest development mean among measured challengers, breaking
ties by issue order. An empty set falls back to the baseline. Require a
strict development improvement, a positive lower limit from a two-sided
95% paired Student interval on validation and any applicable proof.
Roll back a provisional change on a negative mean verification difference.
Measure both alternatives even after a rejection, charging identical
settings once per stage. Retained gain is the terminal mean difference
from the incumbent if retained, otherwise zero. Keep every regression.

Each arm has at most 32 evaluations and 4,096 compute units. No model
calls, paid services or deployments occur. One batch costs one evaluation.
Calibration and routing cost one unit per input. Executable procedures
charge their native operation counts even on failure. Count each random
draw and grid point enumerated, one unit per search mechanism call, plus
native symbolic fit, gradient and solver charges. Charge simplification the
original operation count. Proxy acquisition costs 96 reference units and
all native fit and assessment evaluations. Record process CPU and wall
seconds from the start of development through both terminal assessments.
Exclude dependency preload, generating and reserving cases, analysis and
serialization. Timings can include lazy initialization and host contention.

The primary contrast is retained gain on minus off, separately in each cell
and each terminal condition. Report all 20 paired means, wins, ties, losses
and simultaneous two-sided 95% Student intervals with Bonferroni adjustment.
The unit is one seed. Never pool mechanisms or treat 16 cases as independent
replications of search. Student intervals are approximate. Also report
Bonferroni-adjusted exact two-sided sign probabilities excluding ties.
Even eight directional wins cannot pass the latter check at 5%. Constant
effects on designed cases can give a point interval. Interpret these as
properties of the fixtures. This sample cannot support general effectiveness
or robust superiority claims.

As descriptive sensitivities, subtract 0.0005 quality units per evaluation
and 0.000001 per compute unit from each arm, show twice those charges and
also show the original charges plus 0.002 per CPU second. These illustrative
prices include both terminal audits. Report actual bills, declines,
rollbacks, retained failures and negative terminal gains alongside them.

## Reproduction

Use the frozen checkout, locked dependencies and a fresh output pathname.

```sh
export PYTHONPATH=src LITELLM_LOCAL_MODEL_COST_MAP=True
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -m benchmarks.ablations --output /tmp/ablation-switches.json.gz
python -m benchmarks.ablations --check /tmp/ablation-switches.json.gz
```

The [checker](../benchmarks/ablations/check.py) reconstructs assignments,
candidate choices, split identities, individual scores by scalar reference
arithmetic, retention, invoices and interval arithmetic. It shares input
generation and the SciPy Student distribution with the runner. Checking
an archive additionally reruns each mechanism and compares all nontiming
arm fields. Compare the printed SHA-256 against an independently retained
digest for file integrity. Measured timings cannot be authenticated by replay.

The comparisons exercise the switches named above. They do not isolate
every package import, statistical estimator, distributed scheduler or
possible combination of strategies. NetworkX is a test reference in this
checkout. The [computation review](computation-review.md) explains the
dependency boundaries. No result here changes a production policy.
