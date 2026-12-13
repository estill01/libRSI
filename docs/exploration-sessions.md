# Investigate a plateau before stopping

A short run of small gains can reflect a poor part of the search space. An optional `Exploration` policy keeps some of an existing dollar grant available for trying different candidates. Both a dollar ceiling and a probe count apply over the life of the session. Reopening a profile, renewing a scheduled period or approving another round never resets these limits.

Use the [session API](session-interfaces.md) for executable work. The [policy](session-policies.md) makes decisions from development results and quoted costs. Independent confirmation, verification and audit still determine whether a recommendation is supported.

## Try the routing simulator

Run this Python example in the source checkout. The outcome covers a fixed simulated ticket population and all charges are simulated dollars. Use a new profile directory for a separate investigation. Rerunning the same admitted request in the same profile returns its durable state.

```python
from dataclasses import replace
from examples.session_support import ACCURACY, registration
from librsi.sessions import Exploration, Request, Sessions

base = registration(accuracy=True)
host = replace(
    base,
    policy=replace(
        base.policy,
        exploration=Exploration(reserve=35, max_probes=1),
    ),
)
request = Request(ACCURACY)
with Sessions(".routing-exploration", host) as sessions:
    preview = sessions.plan(request)
    if not preview["ready"]:
        raise ValueError(preview["questions"])
    print(preview["projected_cost"]["exploration"])
    admitted = replace(request, expected_plan=preview["root"])
    report = sessions.start("routing", admitted)
    print(report["status"], report["reason"], report["spent"])
    print(report["exploration"]["coverage"])
    print(report["recommended"], report["audit_supported"])
```

The first six candidates cost $60. Trying the next ordinary candidate would leave less than $35 after the required $3 audit. The policy instead probes dictionary depth 12, furthest from depths 1–6. The controller audits the best verified depth, 2. It pauses with `exploration_exhausted` after spending $73 and testing 7 of 12 alternatives. The probe cost $10. The one-probe limit has been reached even though $25 of the probe ceiling and $27 of the overall grant remain. The serving configuration stays at depth 0.

Inspect the checkpoint and prices before deciding. A nonzero price is a quote for work. Its `total_to_authorize` includes the next independent final checks. The quote's `funded` flag indicates whether a complete next action fits the remaining limits and evidence. A paid option still requires approval.

```python
with Sessions(".routing-exploration", host) as sessions:
    review = sessions.report("routing", prices=(0, 10, 20))
    for option in review["options"]:
        print(option["price"], option["total_to_authorize"], option["funded"])
    checkpoint = review["checkpoint"]
```

If the user approves exactly one further $10 round plus $3 for the next audit, record that specific decision in a separate call.

```python
with Sessions(".routing-exploration", host) as sessions:
    updated = sessions.resume("routing", checkpoint, "buy-one-round", 13)
    print(updated["status"], updated["reason"], updated["spent"])
```

This example pauses again with `approval_exhausted` at $86. The approved work uses ordinary search. To decline at either pause, call `sessions.resume("routing", current_checkpoint, "decline", 0)` with that pause's checkpoint. A decline cancels further work while preserving the paid evidence and recommendation. Use a distinct approval ID for each decision. Replaying an identical approval is safe. A changed amount under the same ID or an outdated checkpoint cannot authorize work.

## Choose the limits

Supply a `Policy` with a positive `increment` in dollars, a positive `min_gain` in primary metric units and `exploration=Exploration(reserve=..., max_probes=..., coverage_goal=0.90)`. A host can register this policy for all its callers. The shared service enforces the registered policy and only accepts narrower resource ceilings. Omitting exploration retains the ordinary policy and existing serialized contract.

| Setting | Meaning |
|---|---|
| `reserve` | Lifetime maximum for automatic probes inside the granted dollars. Preparation, final audit and any authorized adoption require separate funding within the same grant. |
| `max_probes` | Lifetime limit on probe attempts, including failed attempts. Unused dollars cannot buy another probe once the count is reached. |
| `coverage_goal` | Fraction of known alternatives that informs how long to keep exploring. This is a decision signal. Hard limits, missing evidence, a stop-on-target rule and an economic veto can end work earlier. |

A probe's quote covers search plus any required confirmation and verification. The journal protects the remaining final obligations before dispatch. Every actual charge counts once against the overall account. The probe debit is a subset of that spending. If an earlier stage fails, later checks may be skipped and the probe debit reflects the paid stages. A disputed provider bill retains its reservation until host reconciliation. A recovered session reads the original receipts instead of repeating calls. An overrun revokes further authority.

Only a positive dollar grant that can cover the reserve, setup and required final checks admits this policy. A full probe must fit the reserve and all applicable resource limits. The lifetime reserve can span smaller scheduled periods. Each dispatched action must fit its current period, including protected checks. A schedule, trigger, worker lease or process restart cannot authorize work after a review pause. Expiry and cancellation prevent new dispatches.

## Interpret the evidence

- `report["exploration"]` records dollars spent, open provider reservations, remaining ceiling, available probe count and the current hold. `authorized` is the remaining automatic probe dollar ceiling while running, subject to every dispatch check. It is zero during a pause and after explicit continuation.
- `coverage` separates distinct attempted and successfully measured configurations. The baseline is excluded. An explicit candidate list has an exact denominator. Integer and choice products can also be counted. Conditional products are enumerated only up to 4,096 legal points. Real-valued domains and larger conditional products report an unknown extent. A list of sampled proposals cannot establish coverage of a continuous domain.
- Each round records its method, actual cost, development progress and independent outcomes. A `probe` also records its `probe_cost`, the choice rationale, coverage at selection and allowed patience. For implicit domains, the registered grid or adaptive proposer competes with boundary and reproducibly sampled alternatives. Selection favors distance from the nearest tried point, diversity of methods and affordable follow-up checks. Distance uses normalized numeric differences and categorical mismatches over the supplied alternatives and past attempts. This heuristic cannot establish global optimality.
- `forecast["delayed"]` reports quiet spending windows and subsequent recoveries on development data. With enough comparable past gaps it estimates the frequency and size of a useful gain in the next window. An incomplete window, missing uncertainty information or too few matches can leave that probability unavailable. An unavailable estimate is distinct from a probability of zero. Development forecasts never replace direct checks.
- `exploration_exhausted` asks for a decision when previously approved probes are used up or the remaining probe dollars cannot cover another eligible action. A recovered gain can still require this review. `diminishing_returns` requests review on sustained low expected benefit. A hard cap, exhaustion of the authorized candidates or another mandatory stop can end a session first.

Approvals cannot enlarge the original grant. A scalar approval changes only the dollar allowance and preserves all other limits. To authorize a new amount on multiple meters, supply a mapping with every capped meter, for example `{"dollars": 13, "tokens": 500}` on a two-meter account. Each amount covers the new work including mandatory checks. The next round needs fresh eligible cohorts. When an approved increment runs out and another complete round remains possible, the controller waits for another decision.
