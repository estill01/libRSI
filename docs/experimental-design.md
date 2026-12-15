# Designing informative experiments

Use independent assignments, explicit hypotheses and predeclared stopping rules.
The examples below execute locally. Plans and reference outcomes are host inputs.
No component infers permission to apply a change.

## Protect evidence before search

`librsi.experimental.EvidenceLedger` hashes case identities, payloads and declared
families. Reserve all splits before observations reach the optimizer. The ledger
rejects repeated identifiers, renamed copies and shared families across splits.
Several distinct observations may share one family within a split.

```python
from librsi.experimental import EvidenceLedger

splits = EvidenceLedger()
splits.reserve("development", [{"id": "a", "payload": [1]}], families=["tenant-1"])
splits.reserve("qualification", [{"id": "b", "payload": [2]}], families=["tenant-2"])
splits.expose("development", "optimizer", purpose="development")
splits.seal("qualification", candidates=["revision-2"], scorer="score-v3")
splits.expose("qualification", "reference-runner", purpose="assessment")
restored = EvidenceLedger.from_dict(splits.to_dict())
assert len(restored.exposures) == 2
```

Keep the ledger across descendant searches and persist it before releasing
evidence. Sealing freezes the scorer and comparison family. The ledger cannot
recognize an undeclared family or observe access outside its API. A digest can
identify accidental corruption. Protect persisted manifests with host controls.

## Choose a discriminating measurement

For a finite family of causal explanations, declare a prior and each test's
conditional probability of a positive observation. A low-fidelity pilot can be
worth selecting before an expensive high-fidelity test. The designer maximizes
expected entropy reduction in bits per compute unit and updates by Bayes' rule.
It uses only one outcome per declared evidence family. Distinct families must
be conditionally independent given the hypotheses.

```python
from librsi.experimental import BayesianDesign, Probe
from librsi.resources import Budget, Ledger

design = BayesianDesign(
    {"noise": .5, "drift": .5},
    [
        Probe("pilot", "sample", "low", 1, {"noise": .1, "drift": .9}),
        Probe("audit", "fresh", "high", 10, {"noise": 0, "drift": 1}),
    ],
)
ledger = Ledger(Budget(compute_units=11))
observations = {"pilot": True, "audit": False}
steps = design.investigate(lambda p: observations[p.name], available=11, ledger=ledger)
assert [step.probe.name for step in steps] == ["pilot", "audit"]
assert design.posterior["noise"] == 1
```

A test outcome outside the support of every hypothesis calls for new hypotheses.
The posterior is conditional on the supplied model.

`available` limits a single call to `investigate`. Probe costs use the same
decimal units as the ledger, which also enforces its own limits across calls.
Once the ledger accepts a charge, the designer includes that family in
`design.exposed_families`, even if the callback raises, returns an invalid
outcome or is cancelled. The charge remains, and only accepted observations
enter `design.history`. A refused charge leaves the family available.
An overlapping `investigate` or `observe` on this design raises `RuntimeError`.
The exposure record lives in memory for the lifetime of the design. Hosts
must track exposure across restarts and separate designs.

## Plan precision and stop on schedule

`sample_size` finds the smallest fixed sample meeting the specified power for
a two-sided paired Student test with normally distributed differences.
`paired_power` evaluates the noncentral t model. Plan on independent families.
The schedule below uses bounded distribution-free intervals instead. Its power
need not match the Student calculation.

```python
from librsi.experimental import SequentialStudy, sample_size

assert sample_size(effect=.4, sd=1) == 52
study = SequentialStudy(candidates=["a", "b"], looks=[10, 50, 100], bounds=(-1, 1))
for i in range(100):
    look = study.observe(str(i), {"a": .6, "b": 0})
    if study.stopped:
        break
assert study.history[-1].qualified == ("a",)
```

Each call adds one new independent sampling unit with a favorable signed effect
for every frozen competitor. Aggregate correlated repeats to one group mean.
Bonferroni allocation across all planned candidates and looks controls the
family error rate under bounded independent sampling. A lower bound clearing
the threshold establishes superiority over the baseline. If every upper bound
falls at or below the threshold, the study stops for futility. Otherwise the last
look may remain inconclusive. `to_dict` and `from_dict` replay the schedule.
Select additional candidates on development data and use fresh evidence.
[Matched comparison](paired-comparisons.md) also supports clustered effects
and multiple criteria.

## Test causal contrasts and replication

```python
from librsi.experimental import Intervention, counterfactual, sample_balance
from librsi.resources import Budget, Ledger

claim = Intervention("An offset helps", {"offset": 0}, {"offset": 1})

def first(settings, case, environment, seed):
    return case + settings["offset"]

def second(settings, case, environment, seed):
    return settings["offset"] + case

result = counterfactual(
    claim, [1, 2, 3], {"one": first, "two": second},
    environments=["normal", "loaded"], ledger=Ledger(Budget()),
)
assert result.robust and result.replicated
balance = sample_balance(["normal", "normal"], {"normal": .5, "loaded": .5})
assert balance.missing == ("loaded",)
```

The comparison snapshots the cases, families, executor registrations and
environments before the first callback. Each pair uses frozen settings, a
common input and seed, and alternating run order. The report retains raw
scores. Every planned combination of executor and environment must clear
the threshold on both the simultaneous lower bound and the mean gain.
Statistical intervals use floating point. The mean gate uses the stated
decimal scores and weights each independent family equally so a rounded
tie cannot qualify. Keep the original plan alongside the report for replay.

Renaming a runner, accessing the same bound method twice or
registering equivalent `functools.partial` wrappers does not supply a second
runner. The host must still arrange independent execution and isolate effects.
Different callables or settings can share a defect. Total variation measures population
mix discrepancies and cannot detect unobserved confounders.
[Component analysis](components.md) covers interacting changes and ablations.

## Develop an evaluator against an external reference

The example starts with a misleading quantity metric. The optimizer learns a
better predictor from normalized observations. Every split has new inputs.
External labels remain the standard for final target qualification.

```python
from librsi.evaluators import EvaluatorPlan, Proxy, ReferenceCase, develop_evaluator
from librsi.objectives import Objective
from librsi.resources import Budget, Ledger

def data(prefix, count):
    return [
        ReferenceCase(
            f"{prefix}-{i}", [prefix, i],
            {"length": 1-i%2, "signal": .25+.5*(i%2)}, i%2,
        )
        for i in range(count)
    ]

plan = EvaluatorPlan(
    Objective(maximize="quality"), metric="quality", reference_id="external-v1",
    nuisance_signals=("length",),
)
result = develop_evaluator(
    plan, incumbent=Proxy("quantity", {"length": 1}),
    development=data("train", 8), validation=data("screen", 8),
    qualification=data("independent", 64), ledger=Ledger(Budget()),
)
assert result.disposition == "qualified"
assert result.validation[0].sensitivity == 1
assert result.qualification[1].mean_absolute_error < .01
```

Each signal becomes a candidate measurement. NumPy fits calibrated single
signals and a joint model of non-nuisance signals only on development data.
The validation stage ranks candidates by absolute error, calibration, binary
disagreement at 0.5 and complexity. Varying declared nuisance features across
their normalized domain reveals exploitable dependence. The report retains
the strongest distortion per nuisance and a large observed error. Predictive
skill compares squared loss against the reference mean. Ten-bin calibration
error is weighted by bin frequency.

Only one frozen challenger reaches qualification. A bounded Hoeffding interval
on independent family means must show enough reduction in absolute error.
The new evaluator also has to meet the absolute error, calibration and
sensitivity limits. Failure keeps the prior evaluator. Keep `evidence` across
retries to prevent replacing a challenger after viewing the final labels.
A label revision, objective change or relaxed criterion requires requalification.
The operator report contains held-out information and must stay outside proposal
context.

`result.measure(plan=plan, signals=..., direct=...)` supplies an estimate only
for a missing, unconstrained development metric. Every hard constraint and all
other metrics require direct measurements. Set `qualification=True` to require
all direct measurements. Host controls must enforce data access and the
independence and validity of reference labels.

## Use a qualified evaluator during search

Pass the report above to `CalibratedEvaluator`. The example simulates a proxy
that fails on the target population. Independent measurements reject its winner.

```python
from tempfile import TemporaryDirectory
from librsi.autonomous import RSI, CalibratedEvaluator, Target

evaluator = CalibratedEvaluator(
    result,
    signals=lambda config, case: {"signal": .25 + .5 * config["n"]},
    direct=lambda config, case: {"quality": 1 - config["n"]},
)
with TemporaryDirectory() as profile:
    run = RSI.open(profile).improve(
        target=Target("rank", {"n": 0}, {"n": [0, 1]}),
        objective=plan.objective, evaluator=evaluator, scorer_id=plan.reference_id,
        development_cases=[1, 2], qualification_cases=[11, 12], search="grid",
    )
    assert run.disposition == "rejected" and run.active == {"n": 0}
```

Supply a `protected(output, case)` callback for direct measurements of all
constraints and other metrics during development. Validation, qualification,
verification and monitoring use `direct` for every metric. Keep target cases
separate from reference cases and use `group_key` for shared family identities.
Keep `scorer_id` pinned to the direct evaluator revision. The calibration report
is recorded separately in `run.calibration`. A new calibration requires a new
run with fresh evidence. If calibration fails, pass the direct callable alone.
