# Stateful search and selector experiments

Use `librsi.search` for development experiments. The optimizer proposes configurations,
observes scores and can change its strategy. The separate comparison, independent
qualification and application steps retain authority over deployment.

## Start with a bounded search

```python
from librsi.resources import Budget, Ledger
from librsi.search import Choice, Integer, Real, Space, search

space = Space({
    "method": ["direct", "staged"],
    "rate": Real(0.0, 1.0),
    "stages": Integer(2, 5, when={"method": "staged"}),
    "shape": Choice([{"terms": [1]}, {"terms": [1, 2]}]),
})

def evaluate(config):
    error = (config["rate"] - 0.4) ** 2 / config.get("stages", 1)
    cost = len(config["shape"]["terms"]) * config.get("stages", 1)
    return -error, -cost

account = Ledger(Budget(evaluations=24, model_calls=0))
result = search(space, evaluate, ledger=account, seed=17, workers=2)
for point in result.front:
    print(point.config, point.scores)
print(result.stop_reason, account.usage)
```

Return a fixed-length tuple of finite numbers. Every score is maximized.
`front` retains nondominated points, including distinct configurations with equal
scores. `best` is a lexicographic projection in the supplied priority order.
It may be absent, or worse than an existing incumbent. Supply a signed
`baseline` for measuring progress and `exclude=[existing_configuration]` to avoid
re-evaluating it. Set `feasible` to a predicate to filter forbidden configurations
and `equivalent` to a JSON-valued key function for known behavioral equivalences.

For count metrics, return built-in Python integers from the evaluator and
use the same representation for the baseline. Search keeps integers with
magnitude at least `2**53` intact. Smaller integers fit exactly in the
existing float format. All scores must lie within the finite range bounded
by `sys.float_info.max` in either direction. For example, a rise from
`10**18` to `10**18 + 1` changes the winner and earns a positive reward.
Converting those counts to floats first loses the difference. Numerical
proposers can also use approximate floats internally.

A sequence of options is shorthand for `Choice`. A choice can describe an
entire nested structure. Parent values in `when` must use canonical types.
Inactive keys must be absent. Persist spaces using `space.to_dict()` and
`Space.from_dict(document)`. Cycles, unknown parents and out-of-range
values fail before evaluation.

## Choose the optimization policy

| Name | Computation |
|---|---|
| `adaptive` | Contextual portfolio with feedback, program induction and stagnation stopping |
| `exhaustive` | Lazy enumeration of every finite combination, subject to budgets |
| `grid` | Finite enumeration with NumPy spacing for real dimensions |
| `random` | Independent seeded draws over active dimensions |
| `local` | Coordinate mutation with decreasing step size on a plateau |
| `evolution` | Tournament selection, crossover and mutation |
| `scipy` | Separable quadratic surrogate, fitted with NumPy and optimized using SciPy L-BFGS-B |
| `bayesian` | Optuna TPE, incorporating observations from the whole portfolio |
| `constraint` | Z3 enumeration for unconditional bounded integer spaces |

A sequence such as `strategy=("local", "bayesian")` restricts allocation to
those methods. Adaptive mode chooses from applicable methods by feature
context. The numerical model requires unconditional numerical dimensions.
It fits the first varying component so a constant feasibility indicator
does not mask a useful objective. Selected methods can abstain when the
requested space is incompatible. For constrained search, supply a predicate
over symbolic integer variables.

```python
from librsi.search import ConstraintStrategy

bounded = search(
    {"x": Integer(0, 10), "y": Integer(0, 10)},
    lambda c: (c["x"] - c["y"],),
    strategy="balance",
    strategies={"balance": ConstraintStrategy(lambda v: 2*v["x"] + v["y"] == 10)},
    ledger=Ledger(Budget(evaluations=8)),
)
```

The native `ConstraintStrategy` posts the symbolic predicate once per
proposal. It excludes prior and outstanding points, then checks successive
satisfying models against host feasibility and equivalence. Only an issued
ticket consumes an evaluation. Set `max_models` when registering the
strategy to change its per-proposal scan cap of 32. An abstention can mean
the cap was reached while skipping ineligible models. Encode selective
constraints symbolically where feasible. Each solver check has a two-second
timeout, reduced when the ledger has less time left. A timeout or cancellation
stops the investigation without establishing infeasibility. Version the
binding when you change the predicate, filter or cap.

A `Strategy.propose(context)` receives a space, development trials,
a per-proposal seed, pending exclusions, remaining allowance and a shared
ledger. It returns a mapping, a `Proposal`, or `None` to abstain.
The same interface accepts JAZ, DSPy, GEPA and symbolic proposers.
Pass a mapping from versioned names to bindings in `strategies` and choose
one with `strategy`, or offer them to the adaptive portfolio. The scoring
function and the optional feasibility predicate must remain host-controlled.
For a small fixed menu with complete scalar development results, try a
[shortlist from past searches](search-history.md). The host still measures
all proposed configurations on the new task.

A proposer can add dimensions with `Proposal(config, dimensions, provenance)`
when the host explicitly sets `allow_discovery=True`. The new dimension types
and optional JSON provenance are recorded with the trial. Existing dimensions
cannot be replaced. Earlier points keep their original schema. Only authorize
this option for a target capable of interpreting additional parameters. Every
proposer gets the shared development history, including recorded provenance.
Exclude sensitive material, held-out cases and reviewer diagnostics.

### What the portfolio learns

* `characterize` identifies the counts of real, integer, categorical and
  conditional dimensions, and the presence of structural options. Set
  `family` to separate incompatible workloads or scoring semantics.
* Each method retains up to 128 normalized gains per context. Positive gains
  use the change in the first differing component, divided by the larger
  absolute endpoint and capped at one. For large integer counts the difference
  is computed before rounding the normalized reward to a float. If one
  endpoint is already a float, its stored binary value determines the
  comparison. A first measurement without a baseline establishes the
  incumbent with zero credited gain.
* The index combines mean gain, the posterior probability of a gain,
  an upper confidence bound exploration bonus and a diversity bonus when
  progress stalls. A Beta(1,1) prior governs the Bernoulli success estimate.
  Prior experience contributes at most four effective measurements, scaled
  by `transfer`. The forecast includes uncertainty and the expected reduction
  in posterior variance from one observation. These heuristics guide search.
  Qualification must use independent evidence.
* After warm-up, the optimizer can select two parent methods and synthesize
  a bounded arithmetic tree over their proposals, the incumbent and random
  coordinates. It can splice and mutate prior trees. The allowed grammar
  uses means, reflection, offsets and products. Each program has an immutable
  content identifier. Generated programs share one exploratory slot so
  creating variants cannot multiply their budget. Only a prior method with
  positive gain in the same context can occupy that slot across tasks.
* `patience` controls the interval for new programs. After twice that many
  observations without progress, adaptive search stops with `stagnation`.
  Finite grid exhaustion, abstention, budget and trial limits have distinct
  stop reasons. Randomized native methods bound automatic retries on
  collisions. An abstention does not certify exhaustive search.

`selector_defaults()` creates a fresh JSON policy. `result.selector` returns
an independent working copy with updated evidence and generated programs.
Pass it as `selector` to another run only when such transfer is authorized.
`selector_space()` exposes tunable parameters separately from historical
observations. A transferred policy can lose quality even within one family.

## Resume after interruption

```python
from pathlib import Path

result = search(
    space, evaluate,
    ledger=Ledger(Budget(evaluations=20)),
    max_trials=20,
    problem_id="example-v1/score-v1/constraints-v1",
    checkpoint=Path("development.json"),
    seed=17,
)
```

One coordinator owns each checkpoint. `max_trials` is an absolute limit
including completed trials. Increase it explicitly when continuing. Version
the target, evaluator, cases, filters, equivalence rule and provider bindings
in the problem identity. A change of semantics requires a new search.
Checkpoint checksums catch accidental damage. Use trusted storage.

Use a JSON reader that preserves large integer tokens. Earlier checkpoints
stored every score as a float. Their recorded values replay with the same
request, including any ties caused by rounding. A large integer baseline
has a different request identity from its float representation. When moving
from rounded scores to exact counts, start a fresh, separately budgeted
search with a new problem version and checkpoint. A resume cannot recover
lost digits or remeasure completed trials.

`SearchSession.ask()` returns a charged ticket or `None`.
`tell(ticket, scores)` must receive the exact ticket in issue order. Multiple
tickets can be evaluated in parallel, and `search(..., workers=N)` uses
threaded batches with deterministic result ordering. Keep the same batch
width when reproducing an experiment. Use thread-safe evaluators.
Cancellation is cooperative through `ledger.cancel()`. A running external
operation needs its own cancellation or timeout support. The search session
checks the billed strategy's ledger before accepting each returned score,
including delayed `tell()` calls and parallel answers. A cancelled or expired
branch retains its charge. A late score cannot influence the next proposal
or enter a saved checkpoint. An answer already accepted and durably saved
before cancellation can still be recovered.

The coordinator saves pending ticket identities before charging, then
records outcomes atomically. Resume reconstructs the portfolio and forecasts
from the observations available at each decision. Resume a parent ledger
with `Ledger.resume(saved_checkpoint)` if it was persisted separately.
With a checkpoint and multiple workers, the coordinator also saves
out-of-order scores as the workers finish. Each score is bound to the
specific ticket, operation ID and request. If one worker fails, the rest of
the batch can finish and the earliest failure in issue order is reported.
Resume asks the evaluator for missing scores only. Recorded scores enter the
portfolio in issue order, before any new batch is proposed. A manual caller
restoring this checkpoint can see `ask()` return `None` while earlier tickets
are pending. Deliver those tickets with `tell()` before calling `ask()` again.

A pending ticket can be reissued under its existing invoice. Evaluators must
be idempotent or keep their own durable results, since a process may exit
between executing a measurement and recording it. A new ledger is a fresh
allowance. The search checkpoint alone cannot recover unknown provider bills.

One normal candidate evaluation consumes one `evaluations` unit. A numerical
subroutine running *inside* one cohort evaluation can use
`evaluation_meter="compute_units"` with an explicit `max_trials` to charge
each inner call on the same ledger. Model, token and monetary limits remain
shared. No nested optimizer may use this setting to bypass a host budget.

## Connect to the existing adaptive loop

`SearchProposer(evaluate, build, ledger, ...)` implements `CandidateProposer`.
Supply `Space.to_dict()` as the native `SearchRequest.search_space`. The
consumer's `build(request, config)` returns a `CandidateSnapshot` with the
searched configuration, a valid intervention and actual supporting evidence.
The search result remains proposal-only. A lack of viable points raises
`Abstained` at this port because native proposals require candidates.

Use `ProposalBackend(proposer, request_for)` as the reasoning backend of
`AdaptiveLoop`. The host's `request_for(reasoning_request)` constructs a
`SearchRequest` bound to that exact baseline. Provide an optional independent
reflection backend for passes requesting reflection. The adaptive workflow
requires at least two candidates and applies its own investigation, comparison,
review and verification rules. The checkout includes
an executable bridge test in `tests/test_search_bridges.py`.

## Reproduce the offline studies

```bash
python examples/search_portfolio.py --output portfolio-trials.json
python examples/recursive_selector.py --data-dir selector-study --output selector-decisions.json
```

[The portfolio study](benchmarks/search-portfolio.json) freezes the learned
state after six development tasks and compares six policies on 24 unseen
shifted quadratic, absolute-error and rippled landscapes. Each method has
360 function evaluations, including baselines. The transferred policy spends
72 on discovery and 12 per new task. Each direct method spends 15 per new
task. The secondary online score compares the first 12 evaluations only.
Higher scores indicate smaller final error.

| Method | Mean score at equal total cost |
|---|---:|
| Local | −0.00393 |
| Adaptive | −0.00665 |
| Transferred | −0.01160 |
| SciPy surrogate | −0.02015 |
| Evolution | −0.03160 |
| Random | −0.03722 |

Across nine paired comparisons with Bonferroni correction, adaptive search
beat evolution by 0.02495 on average, with lower bound 0.00328.
The study did not establish an advantage over local search. Transfer changed
the adaptive score by −0.00495, with interval [−0.01653, 0.00664].

[The recursive study](benchmarks/recursive-selector.json) uses
`RSI.open(...).improve(target=rsi.search_selector, recursive=True, ...)`.
It spends a bounded share of the budget on two nested selector levels. Each
revision earns utility from downstream numerical improvements per function
call. Both inner levels stopped without a development gain. On 24 independent
tasks the outer search proposal gained 0.00313 per call on average, with
paired Student interval [−0.00701, 0.01326]. The proposal was rejected and
the original selector remained active. Reopening the same profile replays
the decision. Use a fresh directory for an independent execution.

These small synthetic studies use model-based Student intervals over
independent task differences. Their measured resource unit is an evaluation
or numerical operation. They cannot establish sustained gains, wall-time
savings, or transfer to unrelated domains.
