# libRSI guides

[Quickstart](../README.md#quickstart) · [Python API](api.md) · [Runnable examples](../examples/README.md) · [Observatory](observatory.md) · [Installation and dependencies](dependencies.md)

Start with [one Python function](#make-a-recommendation-in-python) or
[find an opportunity](#find-a-useful-experiment) in an existing application.
To learn from recorded tasks, use [AdaptiveLoop](adaptive-operation.md).
For a goal that needs several rounds of experiments, run an
[improvement session](sessions.md).

[Search and learning](#generate-and-test-alternatives) · [Operations](#inspect-and-operate-a-system) · [Agents](#connect-an-agent) · [Exchange](#share-knowledge-across-applications) · [Studies](#read-the-experimental-evidence) · [Development](#develop-librsi)

## Make a recommendation in Python

Suppose a sensor reads two units low. The application defines a
calibration function, the allowed offsets, and a budget. libRSI tries
offsets on four readings and checks the best one on four others.

Run this with the [base installation](dependencies.md) in a directory
where `.librsi/calibration` is new.

```python
from librsi.autonomous import RSI, Budget, Objective, Target


def predict(reading, offset):
    return reading + offset


def error(prediction, reading):
    reference = reading + 2
    return abs(prediction - reference)


profile = RSI.open(".librsi/calibration")
target = Target.function(
    predict,
    initial={"offset": 0},
    space={"offset": [-1, 0, 1, 2, 3]},
    version="1",
)
result = profile.improve(
    target=target,
    objective=Objective(minimize="error"),
    evaluator=error,
    development_cases=[1, 2, 3, 4],
    qualification_cases=[5, 6, 7, 8],
    budget=Budget(evaluations=16, model_calls=0),
)
print(result.disposition, result.best_candidate)
print(profile.execute(target, 10))
```

The offset of **2** qualifies. The last line still prints **10** because
the default policy only recommends a change. See [local profiles](autonomous.md)
for automatic adoption, independent verification, and rollback. Your host
owns execution isolation, the quality of the measurements, and permission
to change a live system.

## Find a useful experiment

| Starting point | What to do |
| --- | --- |
| A source tree | [Map a Python project](understand.md) or [inspect a mixed workspace](tuning-workspace.md) without importing the application. |
| A running Python workflow | [Find eligible functions](tuning-modules.md), [profile a replay](tuning-scout.md), and [capture examples with permission](tuning-capture.md). |
| Several possible targets | [Plan comparisons together](tuning-batch.md) and [prioritize by expected value](activity.md#choose-one-trial-by-expected-value). |
| A known operation | [Tune a Python function](tuning.md), [call another language](tuning-operation.md), or [evaluate a component on downstream tasks](component-tuning.md). |
| A request in plain language | [Bind it to a target and metric](grounded-intake.md), then [preview the experiment](observatory-goals.md#connect-an-application). |
| A change that helps only some requests | [Choose settings by request size](tuning-route.md) and [measure the cost on later traffic](tuning-followup.md). |

The built-in [project runner](discovery-guide.md) handles a limited class
of Python projects on Linux. For other systems, [register a host](discovery-guide.md#register-another-system)
that supplies the [allowed changes and evaluation procedure](consumer-integration.md).

## Generate and test alternatives

- **Discovery.** Follow an [investigation from diagnosis to decision](discovery-workflow.md).
  Inspect how it [chooses the next experiment](discovery-decisions.md),
  [requests missing information](discovery-information.md), or
  [synthesizes, combines, and restructures programs](discovery-invention.md).
- **Learning.** [Connect your proposer, evaluator, and reviewer](adaptive-operation.md#consumer-owned-pieces).
  [Inspect failures](adaptive-operation.md#inspecting-failures-and-improving-proposals)
  and [use past results to propose changes](discovery-learning.md).
- **Models and tools.** Choose a [reasoning provider](providers.md),
  [tune a provider-backed operation](tuning-providers.md), or supply
  [a computational procedure](computational-procedures.md) or [symbolic program](symbolic.md).
- **Search.** [Compare strategies](search.md), [reuse previous results](search-history.md),
  and [decide whether to keep searching](adaptive-search.md).
  For recursive improvement, [test the proposer itself](adaptive-operation.md#improving-a-proposal-generator-itself)
  against [a simpler method](reuse-direct.md).

## Inspect and operate a system

| Task | Guides |
| --- | --- |
| Follow live work | [Watch a profile](observatory-native.md) · [Connect an application](observatory-goals.md) · [Configure an optional model](observatory-models.md) |
| Check a decision | [Read the result](observatory.md#read-a-result) · [Save an interactive copy](observatory.md#keep-an-investigation-offline) · [Verify a download](observatory.md#check-a-download) |
| Evaluate a claim | [Experimental design](experimental-design.md) · [Paired comparisons](paired-comparisons.md) · [Net impact](tuning-impact.md) |
| Manage an investigation | [Session examples](session-examples.md) · [Approvals and charges](session-accounting.md) · [Recovery](session-storage.md) |
| Keep work within limits | [Resource budgets](resources.md) · [Persistent comparisons](journal.md) · [Storage](storage.md) · [Distributed workers](distributed.md) |
| Serve a verified change | [Monitoring and rollback](lifecycle.md) · [Concurrent learning](concurrent-adaptive-operation.md) |

## Connect an agent

A coding agent can use the [libRSI skill](../skills/librsi/SKILL.md) to plan
and measure changes using your existing evaluations. Create the directory
for your agent and copy the skill file from the checkout.

- **Codex** looks for `~/.agents/skills/librsi/SKILL.md`. Invoke it with `$librsi`.
- **Claude Code** looks for `~/.claude/skills/librsi/SKILL.md`. Invoke it with `/librsi`.

For project-only use, replace `~/` with the project root. Install the Python
package separately. Start a new session and give the agent a goal.

> Use libRSI to improve our support prompt. Try two changes with our
> existing evaluations. Report held-out quality and cost. Keep the current
> prompt until I review the results.

An independently implemented agent can [answer individual actions](external-agent-protocol.md)
or [submit goals](goal-intake.md) through a registered [HTTP or MCP service](service-protocol.md).

## Choose optional intelligence

- [Derive a need from a private objective](intelligence-demand.md), reconsider
  a lead, [price a test](intelligence-demand.md#what-could-a-new-observation-change)
  or accept evidence from a service supplied by your application.
- [Resume a stream of changes](discovery-issuer.md#catch-up-after-an-empty-result)
  after a miss and [recheck each reader's decision](implementation/operations/intelligence/recipients/README.md).
- [Try a governed consultation](intelligence.md) and [trace the decision](observatory-intelligence.md).
- [Connect an existing reasoning backend](intelligence-adapters.md) with a scoped request.
- [Look up a reference in Discovery](intelligence-inquiry.md) or
  [commission a bounded experiment](intelligence-delegation.md).
- [Compare sources after costs](intelligence-selection.md), learn from outcomes
  and qualify the next selection policy.
- [Request structured advice](intelligence-contracts.md) or
  [consider an outside research request](intelligence-opportunities.md).
- [Check computational claims](intelligence-understanding.md), identify a test
  that distinguishes two hypotheses and retain contrary evidence.
- [Save a replayable finding](intelligence-production.md) from an ordinary trial, with optional interpretation.
- [Combine independent findings](intelligence-composition.md), check permissions and [inspect the review in Observatory](observatory-composition.md).

## Share knowledge across applications

[Record a discovery](discovery.md) for reuse in your application.
[Refresh grants from another installation](discovery-issuer.md) when using someone else's findings.
[Exchange](exchange.md) lets another application check a finding against
its own objective, inputs, and alternatives. Start with the
[two-application walkthrough](observatory-network.md).

1. [Describe where a finding applies](exchange-portable.md) and
   [learn conditions from earlier projects](exchange-conditions.md).
2. [Evaluate it locally](exchange-recipient.md) and
   [check transfer on independent projects](exchange-field.md).
3. [Watch for corrections and withdrawals](exchange-watch.md) or
   [operate a registry](exchange-operations.md).

## Read the experimental evidence

| Question | Studies |
| --- | --- |
| Did a qualified change repay the investigation? | [Three applications](application-evaluations.md) · [Seven discovery workloads](discovery-studies.md) |
| Can a model write a better ranker? | [Fixed strategies](search-benchmark.md) · [Generated formulas](llm-search-benchmark.md) · [Instruction changes and costs](recursive-search-benchmark.md) |
| When does another round help? | [Spending policies](benchmark-policies.md) · [Plateaus](exploration-study.md) · [Additional computation](ablation-results.md) |
| Is improving the optimizer worthwhile? | [Matched pilots](reuse.md) · [Qualification study](qualification.md) · [Scheduling](native-sequence-benchmark.md) |
| What if the workload changes? | [Learning from repeated searches](contextual-study.md) · [Cache policies](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/recursion/README.md) |
| Where does knowledge transfer fail? | [Routing](recipient-benchmark.md) · [Search across corpora](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/retrieval/guides.md) |

Published results can be read without model access. [Repeating the model
benchmark](recursive-search-benchmark.md#reproduce) requires a dataset,
an authenticated CLI, and model quota.

## Develop libRSI

[Testing](testing.md) · [Reproducible builds](reproducible-builds.md) · [Installed identity](build-identity.md) · [Migration from 0.2](migration-0.2.md) · [License boundaries](license-decision.md)

The [developer handoff](https://github.com/estill01/libRSI/blob/main/_dev/README.md)
links the [capability inventory](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/current.md),
[implementation plan and interactive graph](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/README.md),
[original requirements](https://github.com/estill01/libRSI/blob/main/docs/implementation/program.md),
and [historical audit](https://github.com/estill01/libRSI/tree/main/docs/implementation/audit).
Use a checkout with Git history to reproduce studies that read earlier revisions.
