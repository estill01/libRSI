# Operating a local improvement profile

Use `librsi.autonomous.RSI` to tune a bounded configuration, a callable, a
versioned procedure or a delegated component of the optimizer. The existing
`librsi.Objective` describes a semantic record in the lower-level evaluation
contract. Import the optimization objective from `librsi.autonomous` as shown
below. The two interfaces use the same native application and verification
workflows.

## Plan before spending a budget

The following example uses the standard installation on Python 3.12–3.14.
Use a new profile directory for the first run. Keep it private. The journal
contains operational data and measurements, including held-out evidence.

```python
from librsi.autonomous import RSI, Budget, MaintenancePolicy, Objective, Target

profile = RSI.open("./local-calibration")

def adjust(config, case):
    return case["reading"] + config["offset"]

def measure(value, case):
    return {"error": abs(value - case["reference"]), "magnitude": abs(value)}

def samples(start):
    return [{"reading": i, "reference": i + 2} for i in range(start, start + 4)]

target = Target(
    "thermometer", {"offset": 0}, {"offset": [-1, 0, 1, 2, 3]},
    implementation=adjust, version="sensor-v1",
)
objective = Objective(minimize="error", minimum_effect=0.5,
                      constraints=["magnitude <= 100"])
options = dict(
    target=target, objective=objective, evaluator=measure,
    development_cases=samples(0), validation_cases=samples(10),
    qualification_cases=samples(20), verification_cases=samples(30),
    budget=Budget(evaluations=20, model_calls=0, max_cost_usd=0),
    scorer_id="reference-v1", run_id="first",
    adoption="automatic_if_qualified",
)
plan = profile.plan(**options, cost_per_sample_usd=0, model_calls_per_sample=0)
assert plan["ready"] and plan["verification"] == "independent"
print(plan["search_evaluations"], plan["planned_samples"], plan["cost_usd"])
```

Planning validates the in-memory request, case splits and search options. It
makes no provider calls and creates no files. Check `ready` and `blockers` for
the minimum evaluations, case execution allowance and a nonzero time budget.
Automatic adoption also needs two distinct challengers in addition to the
incumbent. Planning checks this for built-in discrete spaces. A binary switch
can still receive a recommendation. A direct automatic run with only one
eligible challenger returns `insufficient-competing-hypotheses`.
Profile history, live dependencies and available workers are checked at
execution. One evaluation is a configuration scored over a cohort.
A case execution also consumes one compute unit. A bounded nested optimizer
can set `evaluation_meter="compute_units"` to account for individual probes.

The plan reserves one development baseline and two comparisons per optional
validation stage. Recommendation reserves two final evaluations. Automatic
adoption reserves nine for the native gates, including time to compare both
finalists on training. Unused recursive capacity returns to ordinary search.
`minimum_samples` counts the case evaluations needed for one complete pass
through the gates with the minimum number of challengers. `planned_samples`
estimates the upper allocation under the evaluation and compute caps.
Optional rates multiply that estimate. Planning flags a shortfall if the
minimum exceeds the declared call or price allowance at those rates. Unknown
calls or charges remain `None`. Actual costs vary with early stopping, retries
and nested work. Check `verification_scheduled` to see whether the application
gate will run if the challenger qualifies. By default in recommendation mode the
verification cases remain reserved and unused. Add an
[impact policy](tuning-impact.md) to measure the frozen choice against
declared controls on those cases and require a positive net lower bound.
This extra comparison cannot deploy the change.

An implementation or evaluator that declares the keyword `ledger` receives
the shared account. This includes `Target.function` adapters when that name
is free of the case argument and configuration fields. Meter its work there.
For provider requests, reserve a
maximum bill and settle it when actual usage arrives. See [resources](resources.md).
Enforcement is cooperative. Isolate untrusted execution outside the process.
The host must supervise memory, enforce external timeouts and reconcile
provider effects interrupted before a receipt becomes durable.

## Decide and inspect

```python
result = profile.improve(**options)
print(result.disposition, result.best_candidate)
print(result.improvements["qualification"]["metrics"]["error"].to_dict())
print(result.verification["verification"], result.remaining_uncertainties)
reopened = RSI.open("./local-calibration")
assert reopened.improve(**options) == result
assert reopened.execute(target, {"reading": 40}) == 42
assert reopened.history(target)[-1]["native_root"] == result.native_root
```

The example learns an offset of 2. By default `adoption="recommend"` leaves
the serving pointer unchanged even when a candidate qualifies. In automatic
mode a development winner and a second eligible challenger enter an isolated
native `AdaptiveLoop`. It checks training and historical performance, then
tests the selected candidate in forward shadow. A separate fixed review rule
uses paired differences on the sealed measurements. If validation was used,
an alternate that bypassed validation cannot be published. Verification runs
on the applied local configuration. The public serving registry checks the
prior revision and its dependencies before publishing the verified result.
This changes only what the profile serves. External deployments require
their own authorized applier, verifier and rollback procedure.

Use `result.experiments` for method forecasts, proposals and development
scores. `result.frontier` contains nondominated eligible proposals.
`result.rejected_candidates` includes alternatives that did not reach
qualification. `result.discoveries` links to the [discovery library](discovery.md).
`result.resource_usage` includes nested work. Reporting a decision at an
earlier time never establishes that it is still active. Read
`profile.active(target)` or call `profile.execute(target, case)` for current use.

## Define the evidence boundary

- Supply at least two independent cases per nonempty cohort. For repeated
  observations from one source, use `group_key="source"` and provide at least
  two distinct source values per split. New investigations average each
  metric within each group, then give groups equal weight in both development
  and paired review. With five calls at 20 units from one group and one at
  200 from a second group, the comparison uses 110 units. A steady 65-unit
  alternative wins this development comparison. Every individual call must
  still satisfy the constraints. More groups are usually needed to resolve
  small or noisy effects.
- A setting like `False` can mean “disable the limit” while `0` means
  “queue no requests”. Supply distinct domain entries if that distinction
  matters. libRSI binds the paid samples and validation decision to the
  typed configuration. Keep the same distinction in the host evaluator,
  including its cache keys. A Python dictionary keyed by `False` and `0`
  will combine the entries.
- Search algorithms receive floating-point scores. Before opening a fresh
  panel, the native finalist and frontier use the exact group means of
  recorded measurements, even for a one-unit gain above `2**53`. If the
  search vector loses precision, `score_ratios` in the experiment carries
  each signed coordinate as a numerator and denominator. The exact order only
  applies to tried alternatives. Earlier admissions finish with the original
  row-based ranking. Keep workers for a profile on the same version.
- In recommendation mode you can provide `frequencies` to `plan` or
  `improve`. Supply a count per distinct input for each nonempty split,
  such as `{"development": [3, 8], "qualification": [5, 1]}`. A new
  profile target is required when changing whether this rule applies.
  The [request mix check](tuning-capture.md#check-the-request-mix) can
  block an apparently useful change. Counts bind the run identity.
  Changing a count cannot make the same cases fresh. The automatic
  adoption workflow does not evaluate frequency-weighted verification,
  so an automatic request with counts is refused before any observations.
- Discovery sees development observations. Validation can reject the frozen
  finalist before qualification. A supplied verification cohort must be
  disjoint. Omitting it remeasures qualification cases after application.
  That checks the applied state without adding independent observations.
- The profile reserves identities, payload fingerprints and declared groups
  before use. A previous assessment cannot become training. A new assessment
  needs fresh inputs. Transfer checks source exposure and carries its reserved
  fingerprints into the recipient. The host still identifies related workloads
  and controls access to hidden labels.
- For a metric vector, declare `maximize`, `minimize` and optionally a complete
  `priorities` ordering. A positive lower bound at least `minimum_effect` is
  required on the primary metric. Secondary lower bounds must be nonnegative.
  Absolute constraints apply to every candidate case. See [paired
  comparisons](paired-comparisons.md) for assumptions and uncertainty.
- Development screens out a proposal whose mean change on any secondary
  metric goes in the wrong direction. Declared groups receive equal weight.
  Search and selector learning credit the incumbent's utility for such a
  proposal. Each inner selector task checks its own development example.
  `result.experiments` retains the measured trial scores, including losses.
  A finalist still needs a fresh independent comparison to qualify.
  For a calibrated evaluator in recommendation mode, if every feasible
  option lost on a secondary metric and the owner supplied a separate
  direct validation panel, the highest-ranked feasible option may receive
  that check. It earns no search credit and stays off the development
  frontier. Validation and qualification must both pass on independent
  direct observations. The report retains the development warning.
  Absolute violations always exclude the option. Automatic adoption
  cannot use this exception.
  Existing investigations resume with their original rule.
  Earlier multi-metric strategy rewards stay separate from new ones while
  both versions honor the same evidence reservations.
- Strings like `"reduce loss"` set a named direction. Other free-form text
  requires a host-supplied scalar utility, maximized by default. Use [goal
  intake](goal-intake.md) for registered interpretations. For learned
  measurements, bind a [calibrated evaluator](experimental-design.md).
  Signals can guide development. Direct observations decide qualification,
  verification and ongoing effectiveness.

### Keep GEPA examples separate from assessment

When you register a [GEPAProposer](computational-procedures.md) directly in
`strategies`, it freezes its private examples at construction. It can reuse
the target's development rows or supply separate development data. For
example, two scoring cases and two reflection examples that share one row
reserve three distinct development inputs. The target still scores two
cases. Check `plan["gepa"]["examples"]` for the count per method and
`plan["gepa"]["reserved_development"]` for the combined count.

For every eligible direct GEPA method, including those in adaptive search,
`plan` checks overlap with the requested validation, qualification and
verification cases before dispatch. Supply the same `group_key` on private
examples when grouping observations. Use stable case IDs and an explicit
`payload` for the underlying input if labels or metadata vary. The report
records the exact split fingerprints. The profile also compares GEPA inputs
with and without standard stage tags, including those from earlier runs
on this target. Keep the same profile for that check. It reserves all the
examples even if a given method fails or never wins a trial.

The run identity includes a digest of the program, model identity and
limits, GEPA version, rounds and ordered examples. Change the strategy key
when the host's feedback function changes. Reports from earlier versions
that recorded only the method name remain available in `history()`. Check
the original traces for overlap before relying on them. Use fresh
assessment cases and a new run ID for a new comparison.

Callable tuning (`prepare` and `tune`) encodes case identities before
search. It declines a selected GEPA proposer because it cannot match the
raw examples to those identities. Use `RSI.improve` directly with the
development examples and fresh qualification cases.

Hosts control data supplied through custom wrappers, demonstrations, model
callbacks and standalone optimizer calls. Keep those inputs separate from
assessment and protect saved traces, which can contain raw examples.

## Reuse and improve the optimizer

The default adaptive portfolio allocates trials across applicable methods,
records gains, revisits uncertain methods and can combine existing search
operators into bounded new programs. For the same target and compatible
scoring and strategy revisions, it can reload previous development statistics.
A compatible configuration from a related target can earn a new trial. Neither
path changes the active selector. Before proposing a transfer, the profile
checks both lifecycle histories. Suspension, retirement, withdrawal of a
failing fallback and stale dependency pins block reuse of that revision.
The original discovery remains in the history. Fresh requalification may
restore eligibility. Set `transfer=False` to disable both forms of reuse.
Use versioned strategy keys and change the key whenever a binding changes.
See [search](search.md) for the strategy interface and checkpoint format.

`recursive=True` spends a fraction of the same budget comparing alternative
selectors on development problems. It needs at least three independent
problems and adaptive search. Deeper levels require additional disjoint tasks
and capacity for the outer comparison. A lower-level gain cannot be added
to the downstream gain again. Inspect `result.recursion` for the stop reason,
levels and selected settings. A change chosen here lasts for this investigation.
For ordinary recursive search, check `plan["recursion"]["ready"]` separately
from the readiness of direct search. With three development groups and the
default policy, the smallest comparison needs 23 evaluations. A 32-evaluation
recommendation without validation allocates 10 to recursion, so only direct
search runs. A cap of 63 covers the comparison under those conditions. More
groups, additional gates and tighter compute caps change the requirement.

New profile comparisons use the same target family, compatible development
history, registered methods and excluded configurations as the subsequent
adaptive search. Both arms skip the incumbent and any configuration already
reserved for a transfer trial. Inspect `result.recursion["target_search"]`
for the method versions and commitments to the initial selector and
exclusions. Each arm has the same seed and trial cap on each problem.
These short trials use one example per independent development group.
The final search evaluates whole cohorts with the remaining allowance.
Searches over selector settings use native methods in their own space.

Registered strategies must reconstruct their proposals from the supplied
search context. Returning `None` lets the portfolio try another method.
If a proposer raises `NotImplementedError` or spends extra evaluations
inside a comparison, the profile records `unsupported-strategy` and keeps
the original selector and the charges. Budget and evaluation errors still
propagate. A restart after a partial comparison keeps the recorded bill
and skips that comparison. A completed decision is reused. Older journals
retain their original comparison rule.

For repeated related tasks, [contextual search](adaptive-search.md) offers
a separate opt-in path. It prices the study, learns from development history
and compares one finalist on two independent panels. The default panel size
requires at least six independent development problems. Explicit pool names
permit transfer across compatible targets in the same profile. This path
uses only native strategies and excludes the incumbent in both arms.

To change future searches, target `profile.search_selector` explicitly. The
evaluator must measure downstream outcomes under the same allowance for all
settings. The built-in selector is consumed by subsequent profile searches.
When the selector has no qualified revision, adaptive and multi-method
searches wait for requalification. An explicitly chosen single method such
as `search="grid"` can still run on an independent target.
Other internal targets use `profile.component(...)` and a host binding that
executes their configuration. Authorization, qualification and accounting
are outside the tuning surface.

## Monitor, replace and recover

```python
tick = reopened.maintain(
    target=target, objective=objective, evaluator=measure,
    policy=MaintenancePolicy(
        qualification_cases=samples(50), now=1, scorer_id="reference-v1",
        authorized=True, budget=Budget(evaluations=2, model_calls=0),
    ),
)
assert tick["decision"]["action"] == "retain"
```

Schedule one tick at a time with fresh observations and a monotonic integer
clock. A protected failure may suspend an active revision and restore a
qualified fallback. If the fallback also violates a protected constraint,
inspect `fallback_review` for the revision digest, failed metrics and withdrawal
decision. An authorized tick withdraws the failing fallback even if it was
already serving. The withdrawn configuration remains a reference for fresh
comparisons. Where no safe fallback exists, serving stops pending
requalification. Set `replace_on_drift=True` with fresh `development_cases`,
`replacement_cases` and `verification_cases` to investigate a replacement.
Monitoring and replacement share the original resource limits. A host must
authorize mutations. See the [lifecycle guide](lifecycle.md) for dependencies,
expiry, retirement, consolidation and reactivation.

Keep a stable target name, implementation revision and direct scorer ID.
Register a new versioned target name when executable semantics or protected
criteria change. Retry the exact request and run ID after interruption.
A retry uses stored work and resumes unfinished measurements. A changed
request cannot reuse that ID. The host must make callbacks safe to repeat.
An unknown effect, failed rollback or integrity error requires reconciliation
against the actual system. Do not discard the profile to clear a pending effect.

When upgrading a profile whose domain contains distinct choices that compare
equal in Python, review prior decisions against the original observations.
Earlier versions could attribute a baseline's constraint result or another
finalist's validation to a different choice. A retry now checks saved
verification observations before publication and can raise
`RequalificationRequired`. It will not rerun a sealed panel. Completed
adoptions and reports are historical. Requalify affected revisions on fresh
cases before relying on them.

## Executable examples

Use distinct fresh directories for these offline runs.

```bash
python examples/discovery_lab.py --data-dir ./lab
python examples/continuous_improvement.py --data-dir ./kitchens
python examples/verified_selector.py --data-dir ./two-probe
python examples/recursive_selector.py --data-dir ./selector-study
```

The [lab](../examples/discovery_lab.py) integrates JAZ, DSPy and GEPA.
The [kitchens](../examples/continuous_improvement.py) transfer a packing
rule and replace it under drift. The [two-probe example](../examples/verified_selector.py)
targets a deliberately narrow family. The [broader selector
study](../examples/recursive_selector.py) rejected a proposed revision.
See the [comparative report](qualification.md) before drawing performance
conclusions. [Registered operations](service-protocol.md) expose planning,
improvement, history and maintenance through CLI, HTTP and MCP.
