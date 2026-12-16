![libRSI — Experiment. Learn. Improve. Recurse.](docs/assets/librsi-banner.webp)

# libRSI

**Try a change, measure its effect on fresh cases, and use it only if it earns adoption.**

libRSI finds places to improve an application, searches for better configurations,
programs or search strategies, and records the evidence behind its recommendation.
You decide which operations it may observe, what it can try, how to judge
the result and how much to spend. You can work entirely offline.

**Python 3.12–3.14 · Typed API · MIT** · [Dependencies and migration](docs/dependencies.md)

[Current capabilities and limits](docs/implementation/operations/current.md) ·
[Implementation plan and evidence](docs/implementation/operations/README.md) ·
[Development handoff](_dev/README.md)

## Open Observatory

From a source checkout with [uv](https://docs.astral.sh/uv/), run

```bash
uv run --isolated --locked --no-dev --extra server librsi observe
```

Or install in a Python 3.12–3.14 virtual environment and run from any directory.

```bash
python -m pip install '.[server]'
librsi observe
```

Open the printed loopback URL. **Overview** shows application work. To
watch the evidence your application already saves, start the server with
`librsi observe --watch /path/to/profile --read-only`. Open a pass under
**Watched activity** to inspect the choices, comparisons and costs. Press
Ctrl+C to stop. The [offline experiment](#run-an-offline-experiment)
below produces a profile using the ordinary application API. To investigate
an unfamiliar project, [inspect its structure](docs/observatory.md#inspect-an-application)
before choosing which operations to register.

**Demonstrations** has its own catalog, recordings and history. See the
[guided tour](docs/observatory.md#give-a-seven-minute-tour) or run
`librsi demo --list` in a terminal. Try `librsi demo cartons` to compare
a supplied solution, a synthesized procedure, a reversible graph edit
and a reformulation on the same problem. No account or model is needed.

[Connect an application](docs/observatory-goals.md) ·
[Watch a workspace](docs/observatory-native.md) ·
[Configure models](docs/observatory-models.md) ·
[Join a network](docs/observatory-network.md)

[![A saved AdaptiveLoop decision in Observatory, with a rule-derived proposal, training errors and verification on two reused cases](docs/assets/observatory-learning.png)](docs/observatory.md)

*An application run from the example below. The host provided labels for
the metric, strategies and review rule. Verification reused two cases.*

## Where to start

| What you have | First step |
| --- | --- |
| A project directory | [Inspect the workspace](docs/tuning-workspace.md) without importing the application. |
| A trusted Python module already loaded by your application | [Find eligible functions](docs/tuning-modules.md) without a hand-written list. |
| A trusted Python workflow and a few replayable functions | [Measure where time goes and find tunable settings](docs/tuning-scout.md). |
| An explicit objective, examples and a correctness check | [Tune a function](docs/tuning.md) or [call an operation in another language](docs/tuning-operation.md). |
| Several functions in the same workflow | [Plan several comparisons in one replay](docs/tuning-batch.md) and see why each was selected or held. |
| Several possible investigations and a limited budget | [Compare expected gains after costs](docs/activity.md#choose-one-trial-by-expected-value) using measured activity. |
| An improvement that helps only some requests | [Test bounded settings by request size](docs/tuning-route.md). |
| A qualified recommendation | [Measure it on fresh traffic against direct alternatives](docs/tuning-followup.md), including the cost of looking up advice. |
| Several complete searches on the same small menu | [Reuse the strongest configurations](docs/search-history.md) while retaining a local fallback. |
| A request in natural language | [Bind it to a registered target and metric](docs/grounded-intake.md). |
| A proposal from another project | [Check the definitions and local evidence](docs/exchange-recipient.md) before trying it. |

## Run an offline experiment

From a checkout in a fresh virtual environment, run

```bash
python -m pip install '.[server]'
python examples/adaptive_strategy.py --data-dir ./adaptive-demo --compress --labels ./offsets.json
librsi observe --read-only --watch ./adaptive-demo --labels ./offsets.json
```

The [example](examples/adaptive_strategy.py) starts with one offset, `[1]`.
Its first two guesses miss by 2 and 3. It pauses, reopens its store, compares
two alternatives and runs an independent rule-based review. Verification
remeasures the same two shadow cases. Their mean error falls from 4.5
to 1.5. After another restart the new task uses `[3, 4]` and gets zero
error. A local rule proposes the offsets. No model is called.

Open **Watched activity → Integer offset search** and follow **Decision
path**. Check the two alternatives, the 18 saved adapter calls, review
and resulting strategy. The host keeps the original cases. The separate
label file supplies the names you see. Use a new directory and label file
to try again. The producer alone needs only the base installation.

Choose **Export evidence → Interactive copy** to keep the investigation
usable offline, or **JSON snapshot** for an independent check. In a
second terminal, substitute the downloaded JSON filename and compare it
with the original profile. Add `--viewer checked.html` to save a new
interactive copy from the checked data.

```sh
librsi verify-export saved.json --watch ./adaptive-demo --labels ./offsets.json
```

This checks the exact projection at the saved revision. For a separate
test of effectiveness, use new host cases. See the [learning guide](docs/observatory-native.md)
and [current implementation evidence on GitHub](https://github.com/estill01/libRSI/tree/main/docs/implementation/operations)
for details. Development registers are available in the Git checkout.

## Investigate an application

[Map a Python project](docs/understand.md) before running anything. From a
trusted installation, ask for entry points, test and benchmark links and
ranked measurement ideas. Omit `--human` for JSON. The map is local and
includes relative paths and identifiers. Review it before sharing.

```bash
python -I -m librsi inspect ./project --human
python -I -m librsi inspect ./project --workspace --human
```

For a runnable example, try `python -I examples/stockroom/run.py`. A
[stockroom service](examples/stockroom/run.py) repeatedly scans inventory
changes. libRSI profiles the requests, identifies a choice of lookup method
and collects a separate sample for comparison. SQLite independently checks
answers for eight new stores. The budget allows up to 120 trial calls.
Compare `suggested` to `active` in the output. The service keeps its
original method. Timings depend on the machine.

Use `--include-small` to require a separate win on single-item orders.
Use `--route` in a fresh run to try indexing only within a learned size
range. This estimates an effect on a specific mix. Inspect the costs of
[resolving recommendations](docs/tuning-route.md#resolve-a-batch) in your
actual serving path before acting on the result. A
[follow-up](docs/tuning-followup.md) can compare that path against a
simpler alternative and include planning, execution and later review costs.

For a workflow with several operations, run `python -I examples/freight/run.py`.
The [shipping example](examples/freight/run.py) collects two functions in one replay
and funds at most one comparison. See how [prior trial costs](docs/tuning-scout.md#estimate-the-next-investigation-from-completed-runs)
changed the decision and [when the lookup cost erased the gain](docs/implementation/audit/freight/results.md).
If one setting can serve a whole job, [compare it with direct alternatives](docs/tuning-followup.md#verify-a-single-job-setting)
using `python -I examples/freight_job.py --control function`.

For functions without tuning parameters, the [digit search example](examples/digit_search/lookup.py)
finds two implementations with matching project tests and compares them
on fresh requests. Run `python -I examples/digit_search/lookup.py`.

To use the same approach with a trusted, synchronous Python application,
provide two fresh replays and the functions you approve for inspection.
For a function with a keyword-only `Literal` setting, the first step is

```python
from librsi.tuning import scout

ranking = scout("./project", initial_workload, allow=[lookup])
if ranking.lead:
    print(ranking.lead.component, ranking.lead.share, ranking.controls)
```

Here `lookup` and `initial_workload` come from your application. This runs
the first workload once. The [next steps](docs/tuning-scout.md) show how to
authorize a second replay, retain a small window of examples and plan a
comparison. A large share of elapsed time alone says little about possible
savings. In [three application studies](docs/application-evaluations.md),
all three changes met the local objective, but only one scenario supported
switching after costs.

The [discovery guide](docs/discovery-guide.md) starts with a project folder
and a short request. Preview the plan, approve a bounded investigation, then
inspect the independent measurements and reversible handoff. The built-in
adapter handles a small, documented class of Python projects on Linux.
Register a host for other systems. Existing sessions keep their original
behavior unless a discovery specification is supplied.

Run the [complete examples](docs/discovery-workflow.md) from a checkout or
source distribution. The support exercise inspects and runs a staged ticket
router in isolation. It measures retrieval and decision errors separately,
rejects an expensive alternative and pauses for an explicit decision. The
math exercise learns when to switch algorithms under an exact checker.

```bash
python -I examples/discovery_support.py --output support.json
python -I examples/discovery_math.py --directory math-profile
```

The [seven-domain comparison](docs/discovery-studies.md) evaluates offline
workloads against registered alternatives. The support prices and clocks
are simulated. No example grants permission to deploy or contact customers.

## Share lessons across applications

[libRSI Exchange](docs/exchange.md) is a small package registry for measured
research results. Run a private collection for your applications or a
separate public-read collection. Compare each result with your task,
baseline, budget and constraints. Other applications can record failures
as well as successful trials. Only a fresh local comparison and an explicit
approval can influence which registered method a discovery run tries first.

A publisher can attach [computable conditions](docs/exchange-portable.md).
A host can [watch one family](docs/exchange-watch.md) for revisions,
contrary evidence and withdrawals while keeping its application profile local.
The [recipient agent](docs/exchange-recipient.md) compares them with local
options and monitors protected groups. [Learn a condition](docs/exchange-conditions.md)
on one set of project families and challenge it on fresh ones. The
[routing study](docs/recipient-benchmark.md) shows how a rule can avoid
a wasted test and still miss an improvement. The
[field study guide](docs/exchange-field.md) explains how to reserve new
populations, compare the rule to local alternatives and withhold a decision
if there is too little independent evidence.

From a checkout or extracted source distribution, start with the
[three-application packing example](examples/shared_learning.py). It serves
a temporary private registry, executes real heuristics on generated problems
and shows why a promising result may fail to transfer.

```bash
python -m pip install '.[server]'
python -I examples/shared_learning.py --http
```

For an interactive tour with invented data, use a new database and open
http://127.0.0.1:8700 in your browser.

```bash
python -m librsi.exchange demo sample.sqlite
python -m librsi.exchange serve sample.sqlite
```

See the [operator guide](docs/exchange-operations.md) for access, review,
retirement, backups and a Linux service example.

## Decide when more search is worth buying

A flat score can hide a valuable alternative. A search strategy learned on an
earlier task can also become expensive when conditions change. Try the
[offline examples and operating guide](docs/adaptive-search.md) to reserve
a bounded number of probes or test a learned strategy on fresh tasks.
Both features are opt-in. Compare [missed gains and wasted spending](docs/exploration-study.md)
and [the cost of reusing an optimizer](docs/contextual-study.md) before
choosing a policy.

## Delegate a bounded investigation

Register a system once, then give it a measurable goal. A
[session](docs/sessions.md) checks the request before spending, tries
authorized changes and compares them on independent cases. The
[offline examples](docs/session-examples.md) run from a checkout after
installation. All costs and customer responses are simulated.

```bash
python -I examples/session_support.py --directory ./support-study --summary
python -I examples/session_support.py --accuracy --directory ./accuracy-study --summary
python -I examples/session_math.py --directory ./math-study --summary
```

In the routing example, 80% accuracy means a 10% relative improvement
requires 88%. The first round reaches that target. The next reaches 90%.
After two forecasts of small additional gains, the session pauses with $83
spent and $17 left. One more $10 round requires $13 of approval to include
a fresh audit. Repeating the start request spends nothing.

The [matched study of six policies](docs/benchmark-policies.md) includes
failed attempts and costs. The plateau policy stopped before a late gain
in all 16 runs on one family. Choose the stopping rule with that risk in mind.

## Search your own space

This example selects a calibration offset. The evaluator sees the actual
prediction made by each configuration.

```python
from librsi.autonomous import RSI, Budget, Objective, Target

def predict(reading, offset):
    return reading + offset

target = Target.function(
    predict, initial={"offset": 0}, space={"offset": [-1, 0, 1, 2, 3]}, version="1"
)
profile = RSI.open("./calibration")
result = profile.improve(
    target=target,
    objective=Objective(minimize="error"),
    evaluator=lambda prediction, reading: abs(prediction - (reading + 2)),
    development_cases=[1, 2, 3, 4],
    qualification_cases=[5, 6, 7, 8],
    budget=Budget(evaluations=16, model_calls=0),
)
print(result.disposition, result.best_candidate)  # qualified, offset 2
print(profile.execute(target, 10))                # 10, still using offset 0
```

See the [operator guide](docs/autonomous.md) for preflight costs, automatic
adoption, independent verification, incident recovery and maintenance.
The [continuous example](examples/continuous_improvement.py) transfers a
candidate to a second kitchen. When demand changes, the kitchen suspends
the old policy, verifies a replacement and serves it after restart.

## Does optimizing the optimizer help?

libRSI can run a second search over the policy used to choose search methods.
A revision must improve outcomes on unseen problems under a matched budget.
On [1,344 offline trials](docs/qualification.md) the recursive arm spent
more effort and showed no clear average advantage over direct adaptive search.
No selector revision qualified in that study. The [full report](docs/benchmarks/qualification/report.md)
includes the negative results, costs and uncertainty intervals.

A [follow-up on 36 streams](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/recursion-results.md)
charged 5,904 additional evaluations for selector training. Every revision
was declined. Start with direct search. Use a [matched pilot](docs/reuse.md)
before paying for another layer of optimization. Compare against spending
the same effort on the underlying tasks, a [direct rule that can skip searches](docs/reuse-direct.md)
and doing nothing.
In [a 512-use comparison](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/direct-results.md)
the trained selector beat adaptive search on stable synthetic rankings.
Trying just the first two options beat it in every stable stream.

In a [cache policy study](https://github.com/estill01/libRSI/tree/main/docs/implementation/operations/recursion),
21 of 24 revisions passed qualification. On 4,032 later jobs the gated
strategy beat spending the budget directly on each job by 7.33 points
per job on ordinary traffic. A historical pair selected without training
was harder to beat. Even waiving every learning charge left a 1.37 point
gap against that pair at the higher price, increasing to 2.45 after a
traffic shift. Those last two figures hold the observed choices fixed.

A separate [scheduling study](docs/native-sequence-benchmark.md) measured
retained programs over 512 unseen synthetic workloads. Ordinary optimization
reduced setup cost by 15.94%. After a meta pass the reduction was 15.99%.
The meta pass rejected both revisions and retained the original instructions.
The difference was consistent with sampling variation, and the meta arm used
more development calls. See the [earlier candidate study](docs/setup-sequence-benchmark.md)
and the [diagnosis of tied evidence](docs/meta-diagnosis.md).

Run `python examples/sequence_program.py` to try a deterministic 14-job
schedule locally. On the example workload, 256 evaluations reduce setup
time from 159 to 134 simulated minutes per cycle. Add `--oracle` for an exact
reference comparison with a C++17 compiler. The [offline checks](docs/testing.md#archived-scheduling-studies)
recreate the study figures without model access.

## Bind your own proposer and reviewer

Supply an **adapter** that executes and measures a configuration, a **proposer**
using your chosen model, and a **reviewer** that checks experimental evidence.
Once those components, a store and a metric policy are supplied:

```python
from librsi import AdaptiveLoop, LearningCase

loop = AdaptiveLoop(
    store, adapter=adapter, proposer=proposer, proposer_id="my-model-proposer",
    reviewer=reviewer, reviewer_id="my-reviewer", policy=policy,
)
loop.run_task(LearningCase("task-1", task_input))
result = loop.learn(
    "round-1", shadow_cases=held_out_tasks,
    verification_cases=verification_tasks, activate=True,
)
```

For meta use, make the configuration the proposer's instructions, and make its
adapter measure the usefulness of generated candidates. The
[complete recursive example](examples/benchmark_recursive_search.py) runs native
root-policy experiments and checks that later tasks consume the saved decisions.

## Start with your coding agent

Install the [libRSI skill](skills/librsi/SKILL.md), then give your agent a goal.
It helps the agent find relevant feedback, propose changes, run measured
experiments through libRSI, and report which changes actually improved things.

**Codex** — install for your user:

```bash
mkdir -p ~/.agents/skills/librsi
curl -fsSL https://raw.githubusercontent.com/estill01/libRSI/main/skills/librsi/SKILL.md \
  -o ~/.agents/skills/librsi/SKILL.md
```

**Claude Code** — the same portable skill:

```bash
mkdir -p ~/.claude/skills/librsi
curl -fsSL https://raw.githubusercontent.com/estill01/libRSI/main/skills/librsi/SKILL.md \
  -o ~/.claude/skills/librsi/SKILL.md
```

Start a new agent session in your project, then ask:

```text
Use libRSI to improve our support-answer prompt. Use our existing evals,
try two candidate changes, and report held-out quality and effort.
Keep the current prompt unless a change earns adoption.
```

Invoke explicitly with `$librsi` in Codex or `/librsi` in Claude Code. For a
project-only install, use `.agents/skills/librsi` or `.claude/skills/librsi` inside
that project instead. These are the documented [Codex](https://developers.openai.com/codex/skills/)
and [Claude Code](https://code.claude.com/docs/en/skills) skill locations.

The skill is agent instructions; it guides Python package setup and integration
with your evaluator. Your coding agent can supply the LLM proposals using its
existing model access. A configured [shared HTTP/MCP service](docs/goal-intake.md)
can instead accept broad goals and return durable experiment runs.

## Advanced benchmark using paid model access

Search **5,183 scientific abstracts**, then improve the search and its improvers:

- **Ordinary:** the LLM writes two scoring formulas from training feedback.
- **Meta:** optimize the instructions given to that formula proposer.
- **Meta-meta:** optimize the instructions that rewrite the proposer's instructions.
- **Meta-meta-meta:** go one level higher if meta-meta finds no supported change.

Every higher-level instruction is propagated through actual model calls down to
search formulas. The experiment uses **five separate samples per policy**, with
matched two-formula budgets, separate generation/evaluation data, and the same
300 official SciFact test queries. All five outcomes are retained.

libRSI evaluates and governs the instruction changes. Inner formula trials use
a smaller scoring proxy; the [first example](docs/llm-search-benchmark.md) also
measures a complete native formula-adoption loop.

**Every reasoning role uses OpenAI `gpt-6-astra`, reasoning `high`, via Codex CLI.**
The search engine itself makes no LLM calls. Scoring uses relevance judgments;
review and libRSI's decisions use deterministic Python. libRSI has no built-in
model choice: your backend specifies it.

![Recursive search quality, five-sample variation, and effort; every reasoning role uses OpenAI gpt-6-astra high](docs/assets/recursive-search-improvement.png)

| Pipeline | Model driving proposals | MRR@5 × 100, mean ± SD | Meta policy adopted? |
| --- | --- | ---: | --- |
| Original term counts | None | 6.3 (fixed) | — |
| Ordinary LLM proposals | `gpt-6-astra`, high | 62.3 ± 0.69 | — |
| Meta | `gpt-6-astra`, high | 62.3 ± 0.69 | No |
| Meta-meta | `gpt-6-astra`, high | 61.5 ± 1.16 | No |
| Meta-meta-meta | `gpt-6-astra`, high | 61.9 ± 0.12 | No |

MRR@5 rewards placing relevant results near the top; 100 means every first result
is relevant. For context, the [first experiment's plain BM25-equivalent formula](docs/llm-search-benchmark.md)
scored **62.2** on these queries. The large gain over raw term counts does not
establish a new state of the art.

**No learned meta policy earned adoption in this run.** Rows without adoption use
the default pipeline at that depth; identical policies share frozen samples.
Meta-meta gained 1.29 points during development but lost 2.05 on separate shadow
queries, so libRSI rejected it. Extra rewriting did not establish a meta improvement.

The complete follow-up used **123 model turns**, **1,352,863 reported input/output
tokens**, and **28.4 minutes** with up to three concurrent inference
calls. Dollar billing is unavailable through subscription credentials, not zero.
This is one corpus with five model samples, not a general performance guarantee.
[Protocol, same-depth controls, rejected changes, costs and raw evidence](docs/recursive-search-benchmark.md).

### Reproduce the model benchmark

From a source checkout, install the benchmark dependencies and authenticate the
public Codex CLI with access to the model you name:

```bash
python -m pip install . numpy matplotlib
python examples/scifact_data.py --download ./scifact.zip
python examples/benchmark_recursive_search.py \
  --dataset ./scifact.zip --output ./recursive-run --model gpt-6-astra
python examples/plot_recursive_search.py \
  --report ./recursive-run/report.json --output ./recursive-run/improvement
```

Use a fresh output directory. This consumes model quota, with a hard ceiling of
160 turns and no automatic retries. For a smaller run, see the
[first LLM example](docs/llm-search-benchmark.md). The
[deterministic companion](docs/search-benchmark.md) needs no model access and
chooses among prewritten configurations and portfolios.

## Guides

- [Tuning with providers](docs/tuning-providers.md) · [Component tuning](docs/component-tuning.md) · [Impact and costs](docs/tuning-impact.md)
- [Persistent comparisons](docs/journal.md) · [Session upgrades and recovery](docs/session-storage.md) · [Reproducible builds](docs/reproducible-builds.md)
- [Application results](docs/application-evaluations.md) · [Ablation results](docs/ablation-results.md) · [When recursion pays](docs/reuse.md)
- [Autonomous profiles](docs/autonomous.md) · [Strategies and transfer](docs/search.md) · [Lifecycle](docs/lifecycle.md)
- [JAZ, DSPy and GEPA](docs/computational-procedures.md) · [Symbolic programs](docs/symbolic.md) · [Discovery library](docs/discovery.md)
- [Experimental design](docs/experimental-design.md) · [Paired comparisons](docs/paired-comparisons.md) · [Resources](docs/resources.md)
- [Storage](docs/storage.md) · [Distributed execution](docs/distributed.md) · [Qualification](docs/qualification.md)
- [Adaptive integration](docs/adaptive-operation.md) · [API](docs/api.md) · [Concurrent serving](docs/concurrent-adaptive-operation.md)
- [Model providers](docs/providers.md) · [External agents](docs/external-agent-protocol.md) · [HTTP/MCP](docs/service-protocol.md)
- [Consumer integration](docs/consumer-integration.md) · [Testing](docs/testing.md) · [Migration](docs/migration-0.2.md)

Your application owns metric quality, execution isolation and external effects.
libRSI owns the experiment and decision records. Maintainers can inspect the
[engineering audit](https://github.com/estill01/libRSI/tree/main/docs/implementation/audit)
and [original register](https://github.com/estill01/libRSI/blob/main/docs/implementation/program.md).
Download the audit's `graph.html` and open it offline to explore dependencies,
individual requirements, named checks and remaining limitations.

libRSI-owned material is [MIT licensed](LICENSE). [Separate upstream license boundaries](docs/license-decision.md).
