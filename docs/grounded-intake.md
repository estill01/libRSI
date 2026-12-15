# Ground a goal and test one alternative

`GroundedIntake` is a local backend for the existing
[goal intake service](goal-intake.md). It uses the host's target and metric
descriptions to interpret an ordinary request. It makes no model calls and
runs no experiments. The service returns either specific questions or a
native proposal-only workflow. Only a host with the appropriate capability
can supply measurements.

## Register a target and a measurement

Suppose visitors ask for next steps on a support desk. The current desk
provides a generic response. An operator wants to compare a lookup with
a fixed answer. The example uses short synthetic tickets and a deterministic
scorer. Each ticket represents a different issue family.

```python
from statistics import fmean

from librsi import (
    Action, CapabilityBinding, ImprovementBudget, LearningCase, Metric,
    RiskPolicy, TargetRef, TargetSnapshot, cycle_request_from_action, record_from_dict,
)
from librsi.comparison import PairedDesign
from librsi.intake import (
    GroundedIntake, IntakeAdapter, IntakeComparison, IntakeContext,
    IntakeMetric, IntakeRequest,
)
from librsi.service import LibRSIService

def ticket(topic, article, expected):
    return LearningCase(topic, {
        "topic": topic, "article": article, "expected": expected,
    })

development = (
    ticket("billing", "Review invoices", "Review invoices"),
    ticket("color", "Select a swatch", "Select a swatch"),
)

def answer(configuration, article):
    mode = configuration["mode"]
    if mode == "lookup":
        return article
    return "Try again" if mode == "fixed" else "Contact support"

def measure(configuration, case):
    output = answer(configuration, case.payload["article"])
    return {"resolved": float(output == case.payload["expected"])}

snapshot = TargetSnapshot(
    target=TargetRef(target_id="desk", kind="procedure"),
    state={"mode": "generic"}, revision="desk-v1",
)
metric = Metric(
    metric_id="resolved", unit="fraction", direction="increase", role="objective",
)
baseline = fmean(measure(snapshot.state, case)["resolved"] for case in development)
observed = IntakeContext(
    snapshot=snapshot,
    metrics=(IntakeMetric(
        metric, baseline, 0.10, "Fraction of useful answers with the correct next step"
    ),),
    alternatives={
        "Use the matching help article": {"mode": "lookup"},
        "Use a fixed answer": {"mode": "fixed"},
    },
)
adapter = IntakeAdapter(
    "desk-v1", "Visitor support prompts at the help desk", lambda request: observed,
    (CapabilityBinding(action_kind="improvement-cycle",
                       family="reasoner", posture="external"),),
    workflows=("improvement",),
    budget=ImprovementBudget(max_iterations=1, max_experiments=3,
                             max_retries=0, max_resource_units=10),
    risk_policy=RiskPolicy(policy_id="matched-v1", paired=PairedDesign()),
)
```

The host owns `alternatives`, a mapping from descriptive names to distinct
configurations. Supply only options that the target can safely evaluate.
Never populate this mapping from an unchecked request or provide held-out
cases to the collector. A production collector should re-read the actual
target and criteria. The static example uses immutable local inputs.

## Inspect the proposed contract

```python
request = IntakeRequest("desk-1", "Help support visitors get more useful answers")
options = dict(intake_backend=GroundedIntake(), intake_adapters=(adapter,))
with LibRSIService.local("./desk-profile", **options) as service:
    receipt = service.intake(request)["data"]
    if receipt["questions"]:
        raise ValueError(receipt["questions"])
    contract = record_from_dict(receipt["criteria"])
    run_id = receipt["run_id"]
    action = record_from_dict(service.next_actions(run_id)["data"]["action"])
    assert isinstance(action, Action)
    proposed = cycle_request_from_action(action).improvement
    print(proposed.question.prompt, contract.objectives, contract.guardrails)
```

In this example, improvement means gaining at least 0.10 in the fraction
of correctly resolved cases. With the observed baseline of zero, the
reference target is 0.10. The native comparison will independently
remeasure both configurations. The service has proposed two falsifiable
hypotheses. Their initial confidence of 0.5 is a neutral starting point
and conveys no measured probability of success.

Review the exact target, current observations, scoring definition, proposed
changes, guardrails, experimental design and resource bounds. Retain the
approved request on the host. A request from an untrusted caller provides
no execution rights.

## Authorize one independent comparison

Only proceed once the host has authorized the experiment. The example
assumes this decision has been made for the inspected request. Keep
reference answers separate from the arguments given to the application.

```python
qualification = (
    ticket("renewal", "Open subscriptions", "Open subscriptions"),
    ticket("postage", "Get a stamp", "Get a stamp"),
)
provider = IntakeComparison(
    request=proposed, context=observed, measure=measure,
    scorer_id="next-step-v1", development_cases=development,
    qualification_cases=qualification, group_key="topic",
)
print(provider.resource_claim(action))
result = provider.improve_cycle(action)
with LibRSIService.local("./desk-profile", **options) as service:
    service.submit_result(run_id, result, authority="external")
    print(service.get_outcome(run_id)["data"])
```

Use a new run ID and fresh cases for another study. After a restart,
check the recorded outcome before issuing further work. A completed
submission retains the native decision and measurements.

## What happens at each boundary

* The backend matches words from the goal against the live catalog,
  ignoring common instructions and basic plural forms. A single match
  must account for all matched terms. Competing or missing interpretations
  yield questions. Use an explicit `adapter_id` or answer with
  `context={"metric_id": "resolved"}` under a new request ID. Diagnosis
  requests require an investigation route. A caller cannot add new
  alternatives, lower a metric floor or enable application in the goal.
* The planner handles minimum changes in registered units, common time
  conversions, explicit relative percentages and percentage points for
  fraction or probability metrics. For example, at a baseline of 0.50,
  a 10% relative gain is 0.05. Ten percentage points means 0.10.
  A bare percentage, conflicting direction, infeasible fraction, missing
  unit or unrecognized protection prompts clarification. A request to
  preserve a named measurement requires a corresponding strict
  no-regression guardrail. All registered guardrails remain in the contract.
* The optional `IntakeComparison` provider handles one native paired
  improvement cycle with no retries, no independent reviewer action and
  no permission to apply a change. Plans requiring other actions need the
  appropriate host provider. One resource unit counts one configuration
  measured on one case. For two alternatives and two cases per split the
  maximum is ten observations, including the baseline. Two development
  experiments and one independent comparison consume three experiments.
* A split ledger rejects overlapping IDs, payloads and declared groups.
  This provider uses one case per independent group. The host must supply
  the correct grouping and prevent reuse across runs. The observed baseline
  must match the development mean. Failed measurements and an unsupported
  development screen stop before qualification. A scorer failure during
  qualification ends the comparison and consumes the cases already exposed.
* Native investigation screens each alternative against the baseline.
  Eligible branches must have development support and meet the aggregate
  objective and protections. The provider chooses the largest favorable
  mean change and breaks ties by hypothesis digest. It seals the baseline,
  selected revision and scorer before opening the independent split.
  Only this pair reaches the final comparison. An unfavorable result cannot
  trigger a second selection on the same cases. The native policy decides
  whether to issue a handoff.
* The provider accepts a single attempt. Preserve its result and
  `provider.evidence` before handing them off. A process crash can leave
  an uncertain external effect. Reconcile use and exposure with the
  trusted host before further work. The in-memory provider cannot enforce
  cross-process exclusivity, durable accounting or host callback timeouts.

## Evidence and limits

The [focused examples](https://github.com/estill01/libRSI/blob/main/tests/test_grounded_intake.py) exercise the
service through a terminal native outcome. Two previously unseen support
topics favored the lookup. Changing the independent reference answers
prevented a positive handoff. A separate queue example reduced simulated
waiting by four milliseconds against a three-millisecond floor and passed
a packing-error guardrail. Both examples use two independent groups per
split and deterministic synthetic data. They check the mechanics, with
too little evidence to estimate actual customer outcomes or production
latency. Neither example changes the active application.

The local backend uses an English vocabulary supplied by the host and
bounded phrase rules. It cannot infer an unknown business outcome, prove
a causal explanation, authenticate the measurement source or reliably
parse arbitrary prose. Review the proposed criteria before spending a
budget. The existing reasoning backend protocol also accepts a separately
configured provider when the task needs broader language interpretation.
