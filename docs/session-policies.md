# Spending decisions and return forecasts

A session can keep a qualified improvement while deciding whether to spend more. Set a `Policy` on a registered `Host` or an authorized `Request`. A fixed budget is the default. The host supplies the actual grants, editable candidates, methods, quotes and independent evidence.

## A review after reaching a target

Suppose accuracy starts at 80%. The goal requires a relative increase of at least 10%, so a direct comparison must qualify at 88%. The following synthetic, complete-population trace starts with a confirmed improvement to 88%, then 90%. Seven more attempts find no improvement. The declared material gain of 0.002 is **0.2 percentage points** on the fraction scale. The physical bound on obtainable gain is 0.20.

```python
from librsi.sessions import Policy

policy = Policy(
    on_target="continue",
    increment=10,
    min_gain=0.002,
    min_observations=5,
    patience=2,
    bound=0.20,
)
rounds = [
    {"cost": 10, "gain": 0.08, "confirmed_gain": 0.08, "target_met": True},
    {"cost": 10, "gain": 0.10, "confirmed_gain": 0.10, "target_met": True},
    *[{"cost": 10, "gain": 0.10, "successful": False} for _ in range(7)],
]
decision = policy.decide(rounds, [{"cost": 10, "funded": True}])
assert decision["reason"] == "diminishing_returns"
assert decision["target_met"] and decision["choice"] is None
assert decision["trajectory"]["cost_to_target"] == 10
assert decision["trajectory"]["best_confirmed_gain"] == 0.10

quotes = policy.preview(rounds, [0, 10, 25], remaining=10, target_gain=0.08)
assert [q["funded"] for q in quotes] == [True, True, False]
assert all(q["sunk"] == 90 and q["remaining"] == 10 for q in quotes)
```

The two recent upper estimates for another $10 are about 0.136 and 0.088 percentage points. Both are below 0.2 points. There is no reliable ceiling estimate at this checkpoint. The $25 scenario exceeds the remaining dollar authority. Quotes are separate alternatives from the same checkpoint. They execute no code from the target, place no holds and confer no permission.

The example isolates the policy using prepared aggregate observations. A live session derives target qualification from the frozen comparison, protected outcomes and independent confirmation and verification. The session also reserves a separate final audit, records its cost in total spend and keeps its observations out of forecasting. Its report separates the additional price from mandatory costs and shows the full amount to authorize. It checks nonmonetary limits and the availability of fresh evidence when marking a continuation as funded. After a review pause, the controller requires an explicit decision tied to the checkpoint. A continuation must cover fresh required evidence. Replaying approval cannot buy a second increment.

## How the rules compose

The controller passes each eligible action's all-in upper price, including required comparison work, with a `funded` flag. It checks all applicable meters and authority before dispatch. `Policy.decide` returns the selected zero-based option index or `None`, a `reason`, a `rationale`, the independent `target_met` flag and the diagnostic records. No policy setting can increase a grant.

When calling `decide` directly, pass `remaining` to impose a dollar limit on each offer. The returned `estimates` mark an offer as funded only when it fits that limit and passes the caller's funding checks. For example, with $5 left, `Policy().decide([], [{"cost": 6}, {"cost": 5}], remaining=5)` selects index 1. A caller must still check the other meters, reserve required tests and supply eligible routes. The [optional exploration reserve](exploration.md) uses the controller's separate action quote against dollars available after mandatory holds. The economic estimate still includes every newly incurred obligation.

| Setting | Effect |
| --- | --- |
| `Policy()` | Consider funded actions in authorized search order. Preserve the selected eligible version under the goal's feasibility and preference rules. |
| `on_target="stop"` | End when the independent gate confirms the target. The default `"continue"` treats that result as a retained milestone. |
| `least_cost=True` | Before qualification, rank by all-in investigation price divided by estimated probability of verified success. This includes the cost of repeated unsuccessful attempts under a stationary retry model. |
| `economic=True` | Keep options whose risk-adjusted downstream benefit exceeds the next cost by more than `margin`. Rank by net benefit unless least-cost ranking applies. |
| `increment` and `min_gain` | Check sustained low returns on a declared spend horizon and ask for review. Both values must be positive. |
| Host `Schedule` | The same decision runs at authorized times with fresh evidence and renewable limits. Expiry, cancellation, pending review and lifetime limits still apply. |

A mandatory stop takes precedence. If alternatives exist but none can cover mandatory work, the result is `budget_exhausted`. Independent stop-on-target comes next, then finite search exhaustion. Economic filtering precedes least-cost ranking. A supported plateau can then direct one bounded alternative or require review. Unsupported decision orders and conflicting partial settings are rejected. The fixed order preserves the hard gates when several policies apply.

A missed goal remains visible when the stop reason is `diminishing_returns`, `budget_exhausted` or `search_exhausted`. A finite search can end with money left. No stop reason establishes global optimality.

### Pricing a route

For least-cost ranking, a $4 quote with probability 0.5 has estimated cost per confirmed success of $8. A $20 route with probability 0.9 has estimated cost of about $22.22. Success probability must refer to the same confirmation standard. A mistaken prior can lose money. In the test, the cheap path reaches the target for $9 after a failed attempt. When both cheap proposals fail, the same ordering costs $29 versus $20 for the fixed route.

A host may offer a menu of trial designs, one per frozen candidate. These
settings freeze each sample size and its upper price before any outcome is
observed. For example, on a host with at least 80 independent groups in
each panel, these are two different choices.

```python
from librsi.sessions import Route

routes = (
    Route("full", probability=0.95, search_cost={"dollars": 8},
          confirmation_cost={"dollars": 12}),
    Route("screen", probability=0.8, search_cost={"dollars": 8},
          development_groups=12, confirmation_groups=60,
          confirmation_cost={"dollars": 2}),
)
```

With $1 each for verification and audit, `Policy(least_cost=True)` compares
$22 / 0.95 with $12 / 0.80. The second route wins before either trial.
`plan["projected_cost"]["routes"]` lists the paired prices and sample sizes.
The confirmation price replaces the default for that route. Missing overrides
keep the complete cohort and the default quote. Every action uses the actual
bill if supplied. Unused reservations return to the account.

The host must establish representative ordering before registration, for
example by seeded randomization within strata. Sizes count distinct entities
in first-seen order and include every row for each chosen entity. Each round
consumes its entire scheduled confirmation slot even if it uses a subset.
The selected development panel has its own identity and forecast history.
A route cannot remove a registered stratum, shrink a confirmation census,
bypass a study minimum or change the target, confidence rule, verification
or audit. With `bind_study`, bind the routes before planning. Reduced panels
must be preregistered and meet the power and coverage requirements. Delegated
scorers pinned to full cohorts require those full cohorts. An inexpensive
small sample may still fail to qualify. Its bill stays in the cost to success.

For an economic decision, provide `uses_per_period`, `periods` and `dollars_per_unit` to convert one unit of improvement per use to dollars. The route's `expected_gain` is the incremental downstream effect after accounting for failed trials. Add `savings_per_use` once. Discount each positive component by `(1 - risk) ** (depth + 1)`. Charge operating losses and adverse performance changes in full. At 50% risk and depth zero, a $0.20 gain per use contributes $0.10 and an extra $0.10 operating expense consumes that entire benefit. A recursive result uses only its downstream effect. Historic investigation costs belong to the invoice.

```python
from librsi.sessions import Policy

value = Policy(economic=True, periods=2, uses_per_period=30, dollars_per_unit=2)
assert value.decide([], [{"cost": 9, "expected_gain": 0.10}])["choice"] == 0
assert value.decide([], [{"cost": 15, "expected_gain": 0.10}])["reason"] == "low_value"
```

The forecast benefit is $12 across 60 uses. The controller considers paid preparation and a newly required final audit before buying the first action. If an audit is already needed for a retained winner, another trial does not incur the same obligation again. Missing traffic or conversion information prevents an economic purchase. An initial route needs a benefit estimate. Later, an eligible method can use the comparable metered forecast at its price. Proxy or exploratory scores need a separate explicit downstream estimate, even with a fitted forecast. Selective maxima and inaccurate traffic forecasts can bias this estimate. Calibrate with local outcomes and inspect the assumptions in `estimates`.

For ordinary session routes, `Policy.decide` compares the exact integer or decimal
values of finite Python `int` and `float` inputs before rounding reports. The
controller keeps the separate stage prices through ranking. A tie at the
required margin stops spending. Equal cost-per-success quotients preserve the
economic order, then the original search order. Very deep risk discounts round
down when they exceed the accounting precision, which can understate the benefit.

Reported values can look equal despite a strict difference in the underlying
amounts. For example, adding a saving of `1e-18` to a $1 net can clear a $1
margin even when both display as `1.0`. Keep the original quotes, policy and
measurements to replay the decision. Large whole amounts at or above `2**53`
can appear as JSON integers. Use a reader that preserves their full precision.
When display rounding changes an amount, the corresponding `cost_ratio`,
`net_ratio` or `cost_per_success_ratio` in the estimate gives its numerator
and denominator. A positive net too small to display above zero cannot
justify another intervention. Rescale the utility if such gains matter.

## Evidence and uncertainty

`librsi.sessions.forecast.trajectory(rounds, window=1)` accepts ordered aggregate observations. Each row has a favorable cumulative development `gain` against the original comparator and an incremental investigation `cost`. Retain every failed round. Optional fields include `elapsed` in seconds, `attempts`, `successful`, `operating_cost` per use, `method`, `confirmed_gain`, `target_met` and measurement `uncertainty` as a half-width in gain units. For partial populations, pass an appropriate half-width or explicit `None` to abstain. An omitted width means an exact synthetic observation. A missing invoice leaves total cost unknown while `known_spend` still includes all receipts. A zero-cost or unmetered window has no slope.

Rows marked `failed=True`, `successful=False` or `qualified=False` count toward unsuccessful spend, even when the development score improved. They cannot establish a confirmed gain or a target milestone. Use `confirmed=False` when direct evidence is missing. Equal cumulative gains within one segment retain the wider uncertainty of the previous winner and the latest attempt. If either width is unknown, the retained width is unknown.

Changing `objective`, `environment` or `distribution` starts a new segment and invalidates previous target claims. Windowed gains never cross these changes. The conditions should identify the workload and measurement versions. Set `cluster` on dependent observations. Repeated cluster identifiers block a forecast. For repeated samples, aggregate appropriately by independent unit before forecasting and pass the resulting uncertainty. The host remains responsible for those independence claims.

`forecast(rounds, increment=10, bound=0.20)` uses the following procedure.

1. Compare a local two-step slope to bounded exponential and hyperbolic saturation curves fitted to gain versus measured spend. A fixed grid of rates makes replay deterministic. The estimate is the median incremental gain.
2. At each recent origin, refit on the earlier observations alone and predict a disjoint later window covering one to two quoted increments. Require at least two such windows and at least five observations. A single indivisible action above this range interrupts validation. For example, after a $100 round, a $10 forecast needs at least two fresh validation windows. An unsupported horizon or changed conditions with insufficient fresh data produce no estimate.
3. Extend the range of the three forecasts by the maximum absolute backtest error over up to three recent windows and twice the largest relevant measurement half-width. Respect physical headroom and measurement uncertainty. This empirical envelope has no guaranteed coverage. A future regime change or delayed jump can fall outside it.
4. Only a sustained sequence of upper estimates below the useful minimum can pause for low returns. Require prior improvements, sufficient observations and disjoint spend checks. Wide intervals yield uncertainty. A run of failures alone cannot establish saturation. Probe affordable alternatives within the increment, at most once per method since the last material gain or review. A precise losing trial cannot erase the retained winner’s measurement uncertainty. An explicit continuation starts fresh persistence checks while retaining the historical observations.
5. Report a conditional cumulative ceiling only after at least ten observations and at least two gains outside failed attempts. Require diminishing growth, small recent errors and agreement between interior saturation fits at every tested origin, including the current checkpoint. The independently known physical `bound` remains separate. Long-run predictions apply only to the methods and conditions observed.

A positive-price quote includes `probability` when a target is already retained or sufficient comparable independent measurements exist. For a supplied scalar `target_gain`, at least five disjoint measured windows at the exact quoted price are required to estimate the frequency of closing the remaining gap. Paid failures count as zero gains. Missing measurements without a known failure suppress the probability. A sparse series, an unresolved multi-metric goal or a development point estimate alone cannot support that probability. Preview net value assumes the same downstream conversion, with no extra operating savings supplied.

Run the policy acceptance checks with `python -m pytest -q tests/test_return_forecasts.py tests/test_spending_policies.py tests/test_session_routes.py`. The matched synthetic comparison is available in [benchmarks/session_policies.py](../benchmarks/session_policies.py).
