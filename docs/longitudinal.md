# Monitoring continuing effectiveness

A host can reevaluate an applied intervention whenever fresh evidence
arrives, the operating context changes, or a previous comparison expires.
The policy returns a recommendation. Executing a transition still requires
the host's authority, review and application safeguards.

```python
from librsi.longitudinal import EffectivenessPolicy, Observation

policy = EffectivenessPolicy(max_age=30, retire_after=3, confirmations=1)
prior = Observation("trial-a", "release-4", "config-9", 2, "accepted", independent_review=True)
decision = policy.assess(
    [prior],
    subject="release-4",
    context="config-9",
    status="active",
    since=2,
    now=32,
)
assert decision.action == "deactivate"
assert decision.reason == "evidence_expired"
assert decision.requalify
```

Use a common monotonic scale of nonnegative integer ticks. The host supplies
the last applied state, the start of its eligibility window (`since`) and
complete, authenticated observations for that subject. Include the decision
contract, environment and relevant data version in the context identifier.
An observation from a different context or explicitly marked stale
invalidates evidence at or before its tick, even if the old configuration
later returns. A new eligibility window excludes older evidence. A valid
observation expires at `observed_at + max_age`.

`Observation.from_assessment(assessment, context=..., observed_at=...)`
uses a comparative candidate assessment's exact snapshot and evaluation
identities. A failed guardrail counts as a protected failure. Approval
requires at least one independent review and agreement among the attached
reviews. A host providing observations directly must preserve the same
distinction between independently reviewed acceptance and mere improvement.
Give independent observations distinct evidence IDs. Duplicate IDs, future
timestamps and observations from another subject are errors.

* An active subject needs at least `confirmations` fresh reviewed approvals.
  Inconclusive and unreviewed favorable observations cannot renew evidence.
* A rejection or protected failure clears preceding approvals and overrides
  approvals at the same time. Until sufficient new approvals accumulate,
  the recommendation is suspension. After `retire_after` distinct adverse
  observations in this interval it is retirement.
* Suspension and retirement persist in the absence of new approvals.
  Reactivation requires the full number of confirmations strictly after
  the transition. Further rejections restart the confirmation count.
* `next_review_at` gives the earliest expiry of current evidence. Also
  reassess on drift and new observations. The host retains the complete
  input with the decision and compares `input_digest` when replaying.
  Its value covers the policy, requested subject, context, state, times
  and sorted evidence. It does not authenticate the supplied evidence.
