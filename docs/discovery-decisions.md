# Which investigation should run next?

An opt-in discovery session compares authorized experiments against retaining
the current system. The host supplies the eligible population, permitted
operations, price estimates and hard limits. Keep independent assessments
outside the development records used for diagnosis, ranking and forecasting.
The controller owns admission, reservations, verification and any application
decision. The functions below can also analyze frozen development records.

## Diagnose a loss before trying a repair

A development `Observation` identifies one case and its independent entity.
Scores use favorable directions, so a reduction in latency must be represented
by an increase on the chosen score axis. Use `failure=None` for an unknown
binary failure status. Supplied scores still contribute to matched comparisons.
`protected=True` records a protected failure, even if rare.
Use `Observation.from_trace` to project the permitted features of a development
`Trace`. The host remains responsible for accurate grouping, redaction,
reference independence and the truth of the recorded conditions.

This deterministic example tests whether replacing a stage helps. Eight
formerly incorrect cases improve. Two formerly correct cases regress, so the
overall gain is six percentage points. The idealized substitution estimates
how much could be recovered under a stronger assumption.

```python
from dataclasses import replace
from librsi.discovery.diagnosis import Observation, Probe, diagnose, prioritize
from librsi.resources import Budget, Ledger

rows = [
    Observation(str(i), str(i), {"quality": int(i >= 20)},
                features={"segment": i < 20}, failure=i < 20)
    for i in range(100)
]
probes = (
    Probe("repair", ("lookup",), cost=1, next_cost=2),
    Probe("upper", ("lookup",), "ideal", cost=1, label_assisted=True),
    Probe("placebo", ("unrelated",), "negative", cost=1),
)

def measure(probe, row):
    if probe.kind == "negative":
        return row
    i = int(row.case)
    ok = probe.kind == "ideal" or i < 8 or 20 <= i < 98
    return replace(row, scores={"quality": int(ok)}, failure=not ok)

ledger = Ledger(Budget(evaluations=300, max_cost_usd=3))
report = diagnose(rows, probes=probes, evaluate=measure, ledger=ledger, census=True)
assert report["probes"]["repair"]["gain"] == 0.06
assert report["probes"]["upper"]["conditional_headroom"] == 0.2
assert ledger.usage["cost_usd"] == 3
decision = prioritize(report, current=rows, available={"dollars": 5},
                      uses=100, prices={"quality": 1})
assert decision["choice"] == "repair"
assert decision["estimates"]["repair"]["net"] == 4
```

- Clusters summarize overlapping subsets from permitted input and stage
  features. A numeric feature with more than eight distinct values is split at
  its median. Stability requires enrichment in two deterministic disjoint
  entity folds and at least four affected groups. This descriptive screen
  generates competing explanations, including a null, ahead of interventions.
- The matched design requires identical cases, entities, conditions and
  outcome axes. A live callback incurs its flat batch quote and one evaluation
  per case before execution. Use the existing session ledger when running
  inside a metered host. For settled measurements pass
  `results={probe.name: matched_rows}` and omit the callback and ledger.
- `gain` weights entities equally, while `event_gains` weights cases equally.
  Sample intervals assume independent approximately normal group means and
  adjust for the number of probes and axes. Declare `census=True` only for a
  complete finite population. Subgroup findings are exploratory. A negative
  control with an interval excluding zero suspends recommendations. A single
  sampled entity can yield a descriptive gain. A recommendation requires a
  positive primary lower bound and nonnegative bounds on all other outcomes.
- `design` constructs removals, executable and ideal substitutions, a negative
  control and requested pairs. Only execute approved probes. The union of
  distinct fixes measures overlap. The joint effect is measured separately.
  `interaction` subtracts both individual gains from the observed joint gain.
  `attribution` shows the marginal contribution in either application order.
  Ideal and label-assisted results cannot enter `prioritize`. Fresh, deployable
  candidates must still pass the ordinary independent gates.
- `prioritize` uses the lower endpoint by default and can test sensitivity by
  changing `caution` from 1 to 0, the volume or the per-unit prices. The price
  for a subsequent investigation is `next_cost`, defaulting to the same quote
  as the diagnostic batch. A changed population, outcome or condition requires
  a new diagnosis.

## Price an experiment or a sequence

`librsi.discovery.economics.Option` binds a name, action kind, metered cost,
signed expected gains and optional independent checks, uncertainty,
prerequisites, probability of success, savings per use, risk and delay.
`rank` considers unresolved named prerequisites in order. Include shared
setup once under its own name. Only the terminal action contributes the
route's total expected effect. Supply known completed steps separately to
exclude sunk work. `choice` is the first proposed step and `route` is the
terminal objective. Recompute after every step.

Pass the unreserved balance as `available`. Every positive meter needs a
corresponding balance. Include still-required shared checks as `mandatory`
exactly once. Exclude already held funds from both arguments. Sequential
memory peaks combine by maximum. Each other resource adds. Delay is the
forecast time before benefit, valued separately by `delay_price`. Include any
hard time requirement in the resource vector as well.

```python
from librsi.discovery.economics import Option, information, rank
from librsi.sessions import Policy

policy = Policy(economic=True, uses_per_period=100, dollars_per_unit=1)
routes = [
    Option("source", "acquisition", {"dollars": 8}, {}),
    Option("replace", "implementation", {"dollars": 2}, {"quality": 0.20},
           requires=("source",)),
    Option("tune", "optimization", {"dollars": 1}, {"quality": 0.06}),
]
result = rank(routes, available={"dollars": 12}, policy=policy)
assert (result["choice"], result["route"]) == ("source", "replace")
assert result["estimates"]["replace"]["net"] == 10

value = information(9, {"yes": 20, "no": 4}, cost=2,
                    probabilities={"yes": 0.5, "no": 0.5})
assert value["gross"] == 3 and value["net"] == 1
```

Monetary prices must be supplied. A positive effect is discounted by the risk
of each outstanding step and the [spending policy](session-policies.md). Operating losses
remain fully charged. Success probabilities belong to least-cost ranking.
The effect itself should already include failed attempts. For multiple
objectives use `prices` in dollars per favorable unit per use. A conflict
without authorized conversion or preference returns a frontier for review,
even when the only alternative to a trade-off is retaining the incumbent.

`information` uses the best feasible downstream value at the same horizon
before and after the observation, including the option to stop. In the
example, the expected best value becomes $12. A $4 fee would lose $1.
Use `quote_probe` with explicit answer menus to check downstream funding and
dependency chains. A scalar price applies only when fundable actions across
all menus use one outcome unit. If one answer opens a faster route and
another opens a more accurate route, supply explicit prices for both units.
Pass the evidence `family` and `observed` families to
avoid duplicate credit for correlated measurements. Use `sensitivity` for
alternative probability distributions. An unreliable model or a decision
that flips under those assumptions withholds the purchase.

`discovery.calibration.prospect` binds estimates to a decision before outcomes
arrive. Persist them with the journal, then `resolve` only measured development
outcomes. `summarize` stratifies selected errors by family, action kind,
horizon and regime. The session projection `backtest` reads the original
intent and incremental development gain. Unobserved alternatives remain
missing. Opportunity loss requires complete outcomes. A known regime change
retires prior estimates. A recent mean error exceeding the preceding window's
largest absolute error suppresses the empirical width. These diagnostics
describe selected actions and carry no counterfactual coverage guarantee.

## Distinguish six explanations at review

Use `librsi.discovery.ceilings.analyze` with a development trajectory and
matched `Contrast` records. Pass the best independently qualified gain
separately as `qualified_best`. It appears in the report without entering the
forecast. Scope every contrast to one workload and objective. The report
keeps multiple supported explanations and prices a discriminating test
when evidence remains inconclusive.

| Limit | Evidence to inspect |
| --- | --- |
| Search | Another strategy finds a material improvement in the same space. |
| Implementation | A controlled executable change helps when a same-cost alternative search falls short at sufficient coverage, 80% by default. |
| Information | Admissible richer inputs improve matched predictions under common independent labels. |
| Measurement | Independent adjudication changes the score of the frozen predictions in either direction. |
| Economic | All feasible routes fall short of the required margin under declared traffic, prices and risk. |
| Theoretical | A checked bound and matching feasible witness establish optimality within their exact model. |

`Contrast.from_diagnosis` converts a measured probe to a scoped contrast.
Label-assisted rescoring can support a measurement explanation only.
`resolution` compares paired predictions against old and independently
adjudicated labels. It reports group-weighted disagreement, noise, detectable
effect, a power bound and additional independent groups needed. It uses
two simultaneous bounded contrasts for samples and exact means for a finite
census. Pass the returned `contrasts` to `analyze`. Confounding, inadequate
precision or a purely idealized substitution leaves the explanation open.

The trajectory forecast reuses the [session models](session-policies.md)
and checks up to six disjoint later windows of exactly the quoted spend.
Fewer than three supported windows or any miss suppresses a long-range
estimate. Mark failed development attempts with `failed=True` or
`successful=False`. Their costs count while the retained gain stays fixed.
Mark proxy observations with `proxy=True` to retain a descriptive forecast
without inferring a ceiling on actual outcomes. Local plateaus, delayed gains and forecast bands cannot prove
global optimality. Route reports show break-even volume and the first whole
use count that clears the declared margin.

For a mathematical bound, register `discovery.bounds.Scope` with an objective,
direction, domain, arithmetic model, assumptions and trusted checker version.
`CheckedBound` compares an untrusted `Bound` to this separate registration.
Use `domain_root(points)` and an independent feasibility evaluator for finite
enumeration. For an external certificate, register a checker that returns
literal `True` only after independent verification. An incumbent provides the
residual gap when no optimal witness is available. Each check uses the parent
ledger. Timeout, changed arithmetic, incomplete coverage or a counterexample
prevents a proof claim. The host owns the checker's isolation and timeout.

Run the focused acceptance tests with
`python -m pytest -q tests/test_dsc_economics.py tests/test_dsc_diagnosis.py tests/test_dsc_ceilings.py`.
