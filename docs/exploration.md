# Bounded exploration before review

A flat development curve can precede a useful change in an untested region. The optional exploration policy protects part of the existing grant for checking that possibility. It can also spend more on a genuinely exhausted problem. Use it when the chance of a delayed improvement justifies a bounded investigation.

## Choose the limits

```python
from librsi.sessions import Exploration, Policy, Request

policy = Policy(
    on_target="continue",
    increment=8,
    min_gain=0.002,
    patience=2,
    exploration=Exploration(reserve=16, max_probes=2, coverage_goal=0.90),
)
request = Request(policy=policy)
```

Supply this request to a registered session whose host authorizes the policy. The example uses fraction-scale gains, so the useful minimum is 0.2 percentage points for an $8 increment. At most two automatic probes can use at most $16 in total. Both limits apply over the entire session. Omitting `exploration` preserves the original decision rules and serialized policy identity.

The session plan must cover the reserve, preparation and mandatory final checks. At least one probe must fit the reserve with its own confirmation and verification. The controller protects fresh independent evidence and enforces all resource limits separately. No planning or quoting step invokes the target evaluator.

During ordinary search, the policy prefers eligible actions that preserve the unused reserve. This can change which action goes first. It can release the hold when a distinct probe cannot be funded, no evidence favors further exploration or the physical bound rules out a material gain. If ordinary work would consume protected funds and a credible alternative exists, the policy can use a probe before a statistical plateau is established.

## Read the decision

This deterministic example isolates a single decision. A real controller supplies measured costs, canonical configurations and the funding checks.

```python
history = [
    {"config": {"x": i}, "method": "local", "gain": gain, "cost": 8}
    for i, gain in enumerate([0.08] + [0.10] * 8)
]
offers = [
    {"config": {"x": 9}, "method": "local", "cost": 8, "funded": True},
    {"config": {"x": 50}, "method": "local", "cost": 8, "funded": True},
    {"config": {"x": 100}, "method": "local", "cost": 12, "funded": True},
]
decision = policy.decide(history, offers, remaining=24, space_size=101)
assert decision["plateau"]["status"] == "low"
assert decision["reason"] == "probe" and decision["choice"] == 1
assert decision["exploration"]["coverage"]["tested"] == 9
```

The most distant offer would leave just $4 of the probe allowance. Two $8 probes still fit, so the policy chooses the farther of those two candidates. A single $12 action can be selected when it fits the authorization and preserves the feasible number of checks. The quoted spending increment defines the [smooth forecast](session-policies.md). It does not impose a separate per-probe cap.

The report separates three kinds of evidence.

* **Coverage** counts distinct attempted configurations and those with usable development results. A provider failure still costs money. A failed independent confirmation can leave a valid development observation. The denominator is the authorized finite non-baseline space when known. Continuous or uncounted domains report an unknown fraction. Dimension counts and methods help identify untested areas. The changing offer list never supplies the denominator.
* **Delayed progress** in `forecast["delayed"]` tracks material recoveries after at least two quiet windows. It uses only comparable development history from the current measurement conditions. An unresolved window breaks a run of quiet observations. The open run is right-censored. When at least three prior episodes have an exact-price next window at the same gap length, the report includes their observed recovery frequency, descriptive Wilson interval, mean gain and empirical upper gain. Otherwise it explains why it abstained. Historical jumps suppress a conditional smooth ceiling. The interval assumes comparable independent episodes and carries no guarantee for adaptive search. A predicted recovery cannot qualify a target or authorize spending.
* **Patience** in `decision["exploration"]` gives the additional probe count beyond the ordinary low-return checks. Unknown or below-goal coverage, observed delayed recoveries or uncertain returns support the longer investigation up to `max_probes`. With stronger evidence of exhaustion, a new method or a distant configuration can justify one extra check. Without those signals, low returns lead directly to review. Prices, remaining authority and previously paid attempts may shorten any sequence.

The selector first applies the same hard limits, economic veto and applicable probability requirements as ordinary search. It excludes repeated configurations and ranks distinct affordable alternatives by their minimum distance from attempted points. Numeric differences are normalized over observed configurations and affordable offers. Categorical differences and missing coordinates count as one. A distance of at least 0.25 on the averaged scale flags an untested region. Novel methods, lower prices and canonical configuration identities break distance ties. Changing a method label alone cannot justify repeating an identical configuration. Implicit search spaces can supply boundary and seeded random alternatives. Distances are descriptive, so closely spaced integer IDs should only be treated as neighbors when the encoding has that meaning.

## Stop and authorize continuation

Read `report["exploration"]` for lifetime probe count, actual spend, unresolved reservations, remaining credit, coverage and review status. Each selected probe records its quote, method and decision evidence. A failed dispatch with a settled bill debits the same allowance. An unresolved receipt remains reserved until reconciliation. A restart or workload change cannot restore probe credit.

A supported plateau with no further justified probes pauses for `diminishing_returns`. Reaching either automatic limit triggers `exploration_exhausted` when eligible work remains, even after a successful last probe. A residual balance that cannot cover any eligible follow-up also ends automatic exploration. Hard limits, finite search exhaustion or a stop-on-target instruction can terminate work earlier.

While paused, inspect `options` for the complete cost to authorize, including fresh required checks. `Sessions.resume(session_id, checkpoint, approval_id, amount)` accepts an explicit purchase within the remaining grant. A zero amount declines. A repeated approval ID cannot buy another increment. A continuation authorizes ordinary work and fresh plateau checks. It never replenishes the original probe budget. When a purchased tranche finishes and further work remains possible, another purchase requires a new decision.

## Reproduce the checks

Run `python -m pytest -q tests/test_exploration_policy.py` for policy replay, uncertainty, mixed-domain coverage, payment and priority tests. The [paired simulation](../benchmarks/exploration.py) uses a [registered design](benchmarks/exploration/design.json) covering delayed jumps, noisy measurements and exhausted spaces. Run `python -m benchmarks.exploration --check --replay` to reproduce the retained decisions. The results describe those simulated workloads only.
