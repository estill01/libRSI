# Predicting goal improvement from an early diagnostic

Use `librsi.intermediate` when an inexpensive early measurement could help
order a queue of development experiments. Start with the `ImprovementRequest`
produced by [goal intake](goal-intake.md). Its original goal, metric definitions,
minimum effects, guardrails and risk policy remain in force. This opt-in path
never changes intake, starts a run or promotes a candidate.

## Bind the measurements

Register directional `Metric` records with role `diagnostic` and explicit units.
Keep manipulable signals on the nuisance list. For each candidate prepare a
`Reading` with its independent family and matched baseline and candidate
`Measurement` records. Each measurement needs the exact metric reference,
unit, target snapshot and early observation references.

```python
from librsi.experimental import EvidenceLedger
from librsi.intermediate import Plan, study

plan = Plan(
    contract=request.contract,
    risk_policy=request.risk_policy,
    reference_version="blinded-resolution-v1",
    diagnostics=(coverage, seconds, words),
    nuisance=("words",),
)
registry = EvidenceLedger()
report = study(
    plan,
    development=pilot,
    validation=validation,
    qualification=held_out,
    direct=read_direct_batch,
    ledger=budget,
    evidence=registry,
)
```

The host supplies the three rosters, resource ledger and callback.
`read_direct_batch(reading)` returns a native `CandidateTrialBatch` for the exact
contract and candidate. Include `reading.inputs(plan)` in the direct
`ExperimentEvaluator.design` inputs to bind the early evidence and reference
protocol before observing outcomes. The comparative selection policy recomputes
each success from trial results. No caller-supplied success flag is accepted.

Reserve fresh candidate IDs, states and independent families. Each stage reserves
one evaluation per batch before it opens and retains charges for attempted reads.
Development charges one compute unit per candidate and cutoff tested. Meter
actual experiment execution separately. Persist the evidence ledger before
returning direct outcomes from a protected split. Hosts must ensure real
independence, truthful early timing, separate source data, and custody of
unopened labels. A fresh ledger cannot detect another ledger's prior exposures.

## Decide whether to use the hint

Development considers up to 32 observed favorable changes per eligible signal
and proposes a cutoff in its registered direction. Validation chooses one rule.
Only that frozen rule reaches the final panel. Repeated variants within a
family contribute one average. Simultaneous Hoeffding intervals bound prediction
error and accuracy gain over always predicting success and always predicting
failure. Invalid or inconclusive measurements block use. A predicted win with
a failed guardrail or an observed objective regression also blocks use.

Keep the report private and store its root independently. With
`report.disposition == "development-only"`, call
`report.prioritize(queue, plan=plan, expected_root=saved_root)` on fresh readings.
It moves candidates meeting the cutoff to the front and preserves the original
order within both groups. All candidates remain in the queue. Keep the original
direct checks for qualification, review and application. Recheck predictive
value on fresh groups as the population or measurement process changes.

The [offline support example](https://github.com/estill01/libRSI/blob/main/tests/test_audit_intermediate.py) exercises
intake, native trial comparison and ordering. An increase of 35 percentage points in
guide coverage predicts the measured goal in one synthetic population. A faster
reply predicts success in the pilot and validation sets but fails every final
case under a population change. A single missed urgent escalation blocks an
otherwise accurate predictor. These examples demonstrate the checks and
establish no real-world benefit.
