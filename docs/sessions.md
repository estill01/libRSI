# Bounded improvement sessions

A session lets an operator register the work libRSI may perform, then lets
a caller ask for an outcome. The caller can delegate any combination of
the objective, target, evaluator, cases and budget. The host supplies a
measurable default or a way to choose one for each delegated input.
`Sessions.plan` asks for missing information. It does not create the
profile, call a model or spend a grant.

[Run the examples](session-examples.md) for the support, accuracy
and polynomial requests. For remote callers see the
[interface guide](session-interfaces.md). Existing `RSI.improve` and
`AdaptiveLoop` calls keep their original behavior. The session API is
available from `librsi.sessions`.

For problems that improve after a long stall, see [bounded exploration](exploration.md)
and [session recovery and continuation](exploration-sessions.md). The optional
reserve fits inside the host grant. Extra automatic probes require explicit
limits. [These simulations](exploration-study.md) quantify both gains and costs.

## Register once and ask for a result

This complete example calibrates a scale whose raw readings are two grams
too high. Every panel is an explicitly enumerated finite population. The
resource is the number of permitted batch evaluations. The evaluator
reports a row per case in the supplied order.

```python
from dataclasses import replace
from tempfile import TemporaryDirectory

from librsi.sessions import (
    Case, Cohort, Cohorts, Criterion, Goal, Host, Metric, Request, Scope, Sessions,
)


def panel(name, start):
    cases = [
        Case(f"{name}-{mass}", {"raw": mass + 2, "reference": mass})
        for mass in range(start, start + 4)
    ]
    return Cohort(name, cases)


def measure(configuration, cohort):
    offset = configuration["offset"]
    return [
        {"error": abs(case.payload["raw"] + offset - case.payload["reference"])}
        for case in cohort.cases
    ]


error = Metric(
    "error", "g", "minimize", "mean absolute error in grams",
    "all registered test masses", "scale-reading-v1", "certified weights v1",
)
cases = Cohorts(
    panel("development", 1),
    [panel("first-check", 10), panel("second-check", 20)],
    [panel("first-verification", 30), panel("second-verification", 40)],
    [panel("audit", 50)],
)
host = Host(
    "scale", {"offset": 0}, Scope({"offset": [0, -1, -2]}), cases,
    measure, {"error": error}, {"evaluations": 7},
    {stage: {"evaluations": 1} for stage in
     ("search", "confirmation", "verification", "audit")},
    goal=Goal((Criterion(error),)), census=True,
)
request = Request("Minimize error")
with TemporaryDirectory() as profile:
    with Sessions(profile, host) as sessions:
        plan = sessions.plan(request)
        assert plan["ready"], plan["questions"]
        approved = replace(request, expected_plan=plan["root"])
        result = sessions.start("calibration-1", approved)
        assert result["recommended"] == {"offset": -2}
        assert result["active"] == {"offset": 0}
        assert result["audit"]["candidate"] == 0
        assert result["spent"] == {"evaluations": 7}
    with Sessions(profile, host) as reopened:
        assert reopened.start("calibration-1", approved) == result
```

Use a persistent, private directory for real sessions. Reopen the same
profile with the same registered versions and request ID. A second request
ID authorizes a separate account. Never map untrusted client strings to
arbitrary profile paths, imports or executable callbacks. Restrict access to
the database, its backups and the local proof store. Operators who can edit
these files or host bindings are trusted.

To inspect a session without loading its callbacks, run
`librsi observe --read-only --watch PROFILE` with a trusted profile
and follow [the decision and its receipts](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/sessions.md).
The last attempt and the recommended round can differ.

## Lifecycle of a decision

| Step | Durable decision |
| --- | --- |
| Resolve | Bind aliases to versioned metrics, units and references. Intersect explicit choices with registered authority. Reject unresolved units, ambiguous goals or unfunded checks. |
| Prepare | Run optional metered preparation only after admission. A preparation callback may propose candidates in the approved scope. It cannot rewrite the criteria or authorize deployment. |
| Explore | Evaluate frozen proposals or ask the registered search engine for another point. Only development measurements and the authorized search space inform a proposal. |
| Confirm | Reserve capacity for verification before search. Seal the candidate, original comparator, current incumbent, cohort and scorer before dispatch. Compare matched outcomes on fresh groups. |
| Verify | Open a separate cohort. A candidate must satisfy hard requirements and improve under the authorized preference rule at both gates. A target is a separate minimum effect. Retain qualifying milestones and the first-hit invoice. |
| Decide | Apply spending and stopping rules. A missed goal stays visible even if diminishing returns trigger a pause. Incomparable eligible alternatives require an explicit preference before publication. |
| Audit | Use the held-back final cohort only on the selected version. Preserve disagreement in the report. An unsupported audit cannot authorize a serving change. Audit results stay out of proposal generation and forecast fitting. |
| Publish | Only a host with application authority and an explicit automatic request may use the native local adoption path. An ordinary recommendation leaves serving unchanged. |
| Continue | Supply the same checkpoint, a unique decision ID and a bounded allowance. A resumed session retains the original baseline, accumulated charges and testing history. |
| Monitor | Check fresh cases under the same measurement contract. A protected regression on an adopted revision can restore its prior fallback. An unobserved outcome supplies no evidence of regression. |

The default search enumerates the registered grid. For a larger search space
choose `Host(search="adaptive")` to use the native portfolio and replay
its development feedback. The host can supply a finite candidate order
and a corresponding `Route` per candidate, with different prices and
declared expectations. The maximum is 100 rounds unless the host changes
`max_rounds`. Cash, available independent cases, compute and other approved
limits can bind earlier.

### What an operator has to bind

* **Measurement.** Describe the population, direction, formula, missing data,
  source of truth, units, bounds and evaluator revision. The evaluator must
  actually implement the measurement. The text parser recognizes registered
  aliases and supported gain, protection and review clauses. Use typed
  criteria for other combinations. See [measurement and trade-offs](session-metrics.md).
* **Effects and evidence.** Only register transformations the target can
  execute. Version execution, evaluator, case source and any external data.
  Keep labels away from candidate code. Declare true ancestors, time and
  independent groups. For observed outcomes use the appropriate authorized
  study and matched groups. See [delegated inputs](session-inputs.md).
* **Uncertainty.** The default is sampled evidence. Use `census=True` only
  for a complete, deterministic finite population. An exact simulation says
  nothing by itself about deployment. Independent looks spend from one
  telescoping error budget across rounds, monitoring and continuations.
* **Costs.** Supply one maximum per stage for all arms together. A fixed
  charge applies when no itemized bill is returned. If the provider meters
  costs, return `Batch(..., actual=...)` for every arm including that
  arm’s child ledger usage. The bill covers at least the recorded usage
  of each meter. Inconsistent or uncertain invoices keep the stage hold.
  Callbacks can accept `ledger` and `operation_id` keywords for nested
  budgets and provider idempotency. Use provider-enforced limits and invoices.
  A local clock cannot terminate an external operation. See
  [accounting and scheduling](session-storage.md).
* **Preference and price.** The policy defaults to fixed-budget search with
  a retained recommendation. Configure stop-on-target, least-cost selection,
  future value, periodic authority and diminishing returns independently.
  Thresholds are in the primary metric's native units. See
  [policy assumptions](session-policies.md) and [matched results](benchmark-policies.md).

### Publication, interruption and revocation

Automatic operation requires `Host(allow_adoption=True)` and
`Request(mode="automatic_if_qualified")`. The local profile must have
evidence for two distinct challengers besides the incumbent. A stop on
the first hit can leave the native comparison short of a second challenger.
The recommendation remains available with publication status
`insufficient_native_finalists`. A missing or contradictory final audit
gives `audit_not_supported`. A failed monitoring measurement yields
`inconclusive` and cannot trigger rollback. Native review rechecks the sealed
vector contract, requires a verified native action and compares the
expected serving head at publication. It can reject a recommendation even
when the independent session thresholds were met. This changes only the
local serving registry. External deployment remains under host control.

Use `session.status(id)` and `session.report(id)` before retrying a
provider operation. A seal with a dispatched but unresolved receipt holds
the quoted amount. A callback should raise `UncertainCharge` when its own
outcome is unknown. After checking the provider invoice, a trusted operator
can use `session.reconcile(id, action_id, actual)` to record the cost as
a failed measurement. Give the total invoice for all arms attempted in
that stage. Recover with the same `start`, `monitor` for manual monitoring
or `run_due` for a scheduled slot. Local adoption rejects invoice
reconciliation and recovers from its native proof. A changed binding or
serving head requires a fresh plan.

When a host supplies a `Schedule`, `start` registers the session. A host
worker invokes `run_due(id, worker="worker-1", ttl=300)` to perform one
slot. The host can also call `trigger(id, event_id)` for an idempotent
event. Every period and worker shares the same lifetime account and
protected cohorts. A scheduler cannot bypass a review pause, exhausted
evidence, cancellation or grant expiry.
