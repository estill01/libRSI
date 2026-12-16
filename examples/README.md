# Choose a libRSI example

To see what an ordinary application records, follow the
[AdaptiveLoop walkthrough](../docs/observatory.md#inspect-an-application).
It uses a local rule to propose new strategies, reopens a learning store
and checks a later task. The [application examples](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/applications/README.md)
also show how to start with measured activity or an explicit goal.

## Try a demonstration

For a first single-command experiment, try **Shrink log archives**. It
measures compression on generated logs and checks that every byte survives.
No model account or dataset download is needed.

```sh
librsi demo --list
librsi demo archive
```

The installed command lists the available demos and any missing prerequisites.
Use `librsi demo --list --json` to inspect the budgets before running one.
After the terminal demo exits, run `librsi observe` and open **Demonstrations** for the same investigations in a local
browser. The browser and the loopback network demo need the `server` extra.
From a checkout, install it with `python -m pip install '.[server]'`. The
other terminal demos run with the base installation.

## Present the work

Use **Demonstrations → Quick tour** for a [seven-minute walkthrough](../docs/observatory.md#give-a-seven-minute-tour) of compression, learning after failure, model proposals and the cost of improving search.

The [retrieval investigation](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/retrieval/README.md)
and [staffing investigation](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/generation/typed-results.md)
use saved model outputs. Open them under **Demonstrations** to inspect
the measured gains, rejected changes and costs without new inference.

For a terminal walkthrough that includes recovery, follow these steps.

1. **Try `archive`.** Compare the smallest archive seen during search with
   the result on eight unseen days. Check the decoding evidence.
2. **Try `economics`.** Find the point where fewer reads repay the trial.
   Look at what happens when a fixed setting is already available.
3. **Try `recovery`.** Follow the interrupted kitchen investigation through
   restart. Find the changed demand, the rollback and the plan now serving.
4. Reopen a completed run in history or use `librsi demo --report RUN_ID`
   with the ID printed at launch. Compare the recommendation with the active
   configuration. Reopening the report spends no new trials.

## Installed demos

Each run uses bounded local work and generated or archived inputs. The network example
starts a temporary HTTP service on this machine. None calls a live AI provider.

| Command | What to inspect |
| --- | --- |
| `librsi demo adaptive` | [AdaptiveLoop on a database writer](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/adaptive-demo.md) derives a timer after failure, then reopens the scratch profile and checks a fresh stream. |
| `librsi demo matching` | [Catalog matching](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/discovery-demo.md) spends a limited probe budget, changes its next proposal with the results and can withhold a remedy. |
| `librsi demo cartons` | [Four construction methods](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/invention.md) compete on identical orders. Count rejected attempts and verification costs. |
| `librsi demo reuse` | [Learning how to search](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/recursion/demo.md) recomputes paired gains from archived cache observations with cheaper controls and a change in price. |
| `librsi demo archive` | [Log compression](../src/librsi/observatory/_archive_demo.py) compares nine levels and checks size, decoding and encoding time. |
| `librsi demo discovery` | [Inbox classification](../src/librsi/observatory/goals.py) tests competing ideas for reducing rule lookups while keeping at least 98% accuracy on the supplied messages. |
| `librsi demo context` | [Membership tests](../docs/exchange-conditions.md) show why constructing an index helps a large batch and wastes work on one query. |
| `librsi demo economics` | [Page reads](../src/librsi/observatory/_economics_demo.py) separate measured work from projected value at illustrative prices. |
| `librsi demo recovery` | [Meal planning](../src/librsi/observatory/_recovery_demo.py) reopens local records, monitors demand and restores a previous plan. |
| `librsi demo recursion` | [Delivery slots](../src/librsi/observatory/_recursion_demo.py) test a learned search policy against direct search and a change in the available slot. |
| `librsi demo routing` | [Receipt reading](../docs/observatory-routing.md) compares a parser and simulated readers, then suspends the rule when the layout changes. |
| `librsi demo network` | [Two applications](../src/librsi/observatory/_network_demo.py) share a packing rule over loopback. Inspect the recipient's local checks and the publisher's later withdrawal. Requires `server`. |

## Run an example from source

The files below are for developers working from a trusted checkout. Use
Python 3.12–3.14 with libRSI installed. Run commands from the repository
root. The first two examples below need no persistent profile. The third keeps
the investigation so it can be reopened.

```sh
python examples/local_hypothesis.py
python examples/portable_knowledge.py
python examples/adaptive_stopping.py --directory ./buffer-study
```

For each script, use `python examples/<path>` with the arguments shown.
Replace `DIR` with a fresh disposable path for each independent run. Some
examples publish real changes to their **local example profile**. Keep
those directories separate from application profiles. Timings on your
machine may change the recommendation.

### Integrate an application

[Telemetry encoding](observatory_payloads.py) publishes an application’s own
measurements, separate historical and active controls, and a failed accuracy
check. [Reproduce the comparison](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/applications/panels.md)
from an installed package without a repository import.

| Start here | What to look for |
| --- | --- |
| [local_hypothesis.py](local_hypothesis.py) and [local_validation.py](local_validation.py) | Run a tiny command with an explicit success condition, then see how a separate claim is validated against supplied evidence. |
| [stateless_comparison.py](stateless_comparison.py) and [embedded_improvement.py](embedded_improvement.py) `--data-dir DIR` | Compare a [single advisory response](../docs/stateless-comparison.md) with two [resumable cycles](../docs/api.md) on the same numeric target. |
| [stockroom/run.py](stockroom/run.py), [freight/run.py](freight/run.py) and [digit_search/lookup.py](digit_search/lookup.py) | [Find a worthwhile target](../docs/tuning-scout.md) in inventory, invoice processing or nearest-image lookup. Digits come with scikit-learn. The [small lookup test](digit_search/test_lookup.py) includes ties. |
| [freight_job.py](freight_job.py) `--control function` | Compare a whole-job recommendation with an [independent implementation](../docs/tuning-followup.md). |
| [component_tuning.py](component_tuning.py) `--data-dir DIR` and [tune_runtime.py](tune_runtime.py) | Revisit [two component policies](../docs/component-tuning.md) after a demand change, or study [libRSI's own storage costs](../docs/activity.md). |
| [operation_tuning.py](operation_tuning.py) | A [JavaScript encoder](../docs/tuning-operation.md) runs in Node.js. Python checks the round trip. Requires `node` on PATH. |

To register an example in the browser, install `server` and run
`PYTHONPATH=. librsi observe --factory examples.observatory_batch:register`
from the checkout in a POSIX shell. Select **Batch processing**.
[observatory_batch.py](observatory_batch.py) supplies synthetic duration and
memory traces. Inspect the memory constraint before starting a comparison.

For an independent HTTP client, start `librsi observe` and run
`python examples/observatory_agent.py --port 7331` in another terminal
using the printed port. The [agent](observatory_agent.py) only accepts a
bounded demo plan. See the [API walkthrough](../docs/observatory.md#use-an-agent-over-loopback).

### Discover and verify a change

| Start here | What to look for |
| --- | --- |
| [discovery_project.py](discovery_project.py) `DIR` | Generate a tiny Python project, [export a patch](../docs/discovery-guide.md), reproduce it and verify its inverse in separate copies. |
| [discovery_support.py](discovery_support.py) and [discovery_math.py](discovery_math.py) | Compare [program investigation](../docs/discovery-workflow.md) on simulated support requests with solver selection on binomial tasks. Use `--directory DIR` for math. |
| [session_support.py](session_support.py) and [session_math.py](session_math.py) | Give either `--directory DIR --summary`. Try `--without-surveys` on support or `--negative-control` on math in a fresh directory. Inspect the [audit or proof](../docs/session-examples.md). |
| [symbolic_rewrite.py](symbolic_rewrite.py) | Check [equivalence](../docs/symbolic.md) before considering a smaller arithmetic program. |
| [discovery_lab.py](discovery_lab.py) `--data-dir DIR` and [provider_tuning.py](provider_tuning.py) | Compare [instrument calibration](../docs/computational-procedures.md) with [sensor correction](../docs/tuning-providers.md). Both use offline proposers and local checks. |
| [provider_binding.py](provider_binding.py) | A [service factory](../docs/providers.md) for two local programs with deterministic model callbacks and simulated invoices. Follow the factory instructions to run them. |

### Improve the search itself

| Start here | What to look for |
| --- | --- |
| [adaptive_stopping.py](adaptive_stopping.py) and [strategy_reuse.py](strategy_reuse.py) | Give either `--directory DIR`. Compare [extra probes and their cost](../docs/adaptive-search.md), then test whether history helps on new tasks. |
| [adaptive_strategy.py](adaptive_strategy.py) and [failure_informed_proposals.py](failure_informed_proposals.py) | Give either `--data-dir DIR`. Follow [feedback into a changed strategy](../docs/adaptive-operation.md) or use failed experiments to improve a repair proposal generator. |
| [continuous_improvement.py](continuous_improvement.py) `--data-dir DIR` and [discovery_learning.py](discovery_learning.py) | Observe staffing changes at two kitchens or [retire a learned policy](../docs/discovery-learning.md) after a classification rule reverses. |
| [selector_preflight.py](selector_preflight.py), [search_portfolio.py](search_portfolio.py) and [recursive_selector.py](recursive_selector.py) | Estimate the cost before running a study, then compare [fixed, adaptive and transferred search](../docs/search.md) on new numerical tasks. |
| [verified_selector.py](verified_selector.py) and [selector_generations.py](selector_generations.py) | Give either `--data-dir DIR`. Both favor learning by design. Check what [two successive changes](../docs/selector-generations.md) preserve and forget. |

### Transfer a discovery

- [portable_knowledge.py](portable_knowledge.py) evaluates [one proposal in
  two domains](../docs/exchange-portable.md). A favorable forecast still
  needs a local experiment. [learn_transfer_conditions.py](learn_transfer_conditions.py)
  tests a batch-size condition on reserved lists.
- [shared_learning.py](shared_learning.py) uses an embedded [Exchange](../docs/exchange.md)
  by default. Add `--http` and install `server` to exercise separate clients
  through a temporary loopback server.
- [recipient_study.py](recipient_study.py) runs a [local recipient trial](../docs/exchange-recipient.md).
  The larger `--benchmark` and `--sensitivity` runs compare seven generated
  projects. Read the [holds, losses and uncertainty](../docs/recipient-benchmark.md)
  before interpreting a positive transfer.

## Larger studies and external dependencies

- **Scheduling.** [sequence_program.py](sequence_program.py) runs bounded
  searches on [synthetic production cycles](setup_sequence.py). Optional
  `--oracle` compiles [the reference solver](sequence_oracle.cpp) with a
  C++17 compiler named `c++`.
- **Document retrieval.** [scifact_data.py](scifact_data.py) downloads and
  checks the external SciFact archive. Follow the [deterministic study](../docs/search-benchmark.md)
  to run [benchmark_document_search.py](benchmark_document_search.py) with a
  local ZIP, [fixed split](data/scifact-split.json) and fresh output directory.
  [document_search.py](document_search.py) supplies the workload.
- **Live model access.** [goal_intake_service.py](goal_intake_service.py)
  is an HTTP factory using the `server` and `openai` extras, an explicit
  `LIBRSI_INTAKE_MODEL` and an authorized OpenAI account. The
  [model benchmark](../docs/llm-search-benchmark.md) and
  [recursive benchmark](../docs/recursive-search-benchmark.md) use
  an authenticated Codex CLI and a named model. Review data disclosure
  and spending authority first. The recursive run allows up to 160 turns.
  The drivers are [benchmark_llm_search.py](benchmark_llm_search.py) and
  [benchmark_recursive_search.py](benchmark_recursive_search.py), with
  [model proposals](llm_search.py) and [recursive sampling](recursive_search.py)
  as helpers.
- **Plot existing reports.** Install Matplotlib and pass `--report` and
  `--output` to the [document](plot_document_search.py),
  [model](plot_llm_search.py), [recursive](plot_recursive_search.py),
  [scheduling](plot_setup_sequence.py) or [overview](plot_setup_sequence_overview.py)
  plotter. The [native scheduling plotter](plot_native_sequence.py)
  also needs `--receipts`. See [plot commands](../docs/testing.md).
  Rendering saved reports uses no model quota.
