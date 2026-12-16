<p align="center">
  <img src="docs/assets/librsi-banner.webp" width="480" alt="libRSI">
</p>

# Recursive self-improvement in Python

**libRSI helps applications and agents improve through experiments.** You set
the goal, budget, and permissions. libRSI can find opportunities, propose
changes, test them against your current approach, and record the results
and costs.

For example, a search engine can test ranking formulas proposed by a model.
To improve **the optimizer itself**, it can then test whether changing the
model’s instructions leads to better formulas.

[Quickstart](#quickstart) · [Observatory](#open-observatory) · [Python example](docs/README.md#make-a-recommendation-in-python) · [API](docs/api.md) · [Guides](docs/README.md) · [MIT](LICENSE)

## Quickstart

Start in a fresh [Python 3.12–3.14 virtual environment](docs/dependencies.md).
This [AdaptiveLoop example](examples/adaptive_strategy.py) learns from two
missed predictions using a local rule. It needs no model or account.

```sh
git clone --depth 1 https://github.com/estill01/libRSI.git
cd libRSI
python -m pip install '.[server]'
python examples/adaptive_strategy.py \
  --data-dir .librsi/run \
  --labels .librsi/labels.json
```

The initial rule, “add 1,” misses both targets (`0 → 3` and `10 → 14`).
After a simulated interruption, libRSI resumes and tests two strategies
derived from those examples.

**Why `[3, 4]` wins.** Adding 4 alone hits one target. Trying both offsets
hits both targets because the score uses the closest guess. After a restart,
the program turns 40 into two guesses, 43 and 44. The target is 44, so
`next_task_error` is `0.0`. Use new paths for another run.

## Open Observatory

Use the local dashboard to inspect the saved run in read-only mode.

```sh
librsi observe --read-only \
  --watch .librsi/run \
  --labels .librsi/labels.json
```

Open the printed URL and choose **Watched activity → Integer offset search**.
Under **Decision path**, compare both proposals. Mean absolute error fell
from **4.5 to 1.5** on two held-out cases. Verification reused both cases,
so the result still needs an independent check on fresh data.

[![Observatory showing two proposed strategies, their training errors, the review decision, and 18 recorded calls](docs/assets/observatory-learning.png)](docs/observatory.md#inspect-an-application)

[Verify a download](docs/observatory.md#check-a-download) against the original
records or [watch your own application](docs/observatory-native.md).
**Demonstrations** has a separate [guided tour](docs/observatory.md#give-a-seven-minute-tour).
Press Ctrl+C to stop the server.

## Integrate libRSI

For the Python library without the web interface, run `python -m pip install .`
from the checkout. Your application controls how trials run, how results are
scored, and which changes go live.

| Goal | Starting point |
| --- | --- |
| Find an opportunity | [Map a project](docs/tuning-workspace.md) or [profile a workload](docs/tuning-scout.md) |
| Optimize an operation | [Tune a Python function](docs/tuning.md) or [call another language](docs/tuning-operation.md) |
| Delegate an investigation | [Connect an agent](docs/README.md#connect-an-agent) or [run a session](docs/sessions.md) |
| Learn from feedback | [Use AdaptiveLoop](docs/adaptive-operation.md) with a local rule or [your own model](docs/providers.md) |
| Generate new algorithms | [Explore synthesis, composition, and reformulation](docs/discovery-invention.md) |
| Consult an outside source | [Choose optional intelligence, check its cost and verify the result locally](docs/README.md#choose-optional-intelligence) |
| Reuse a finding | [Record an offline comparison](docs/intelligence-production.md) or [test a shared result locally](docs/exchange-recipient.md) |

## Does an improvement transfer?

A model used search feedback to write a formula that ranks results like
standard BM25. How often did each method put a relevant scientific abstract
or the intended developer guide first?

| Method | [SciFact](docs/llm-search-benchmark.md) | [Guide search](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/retrieval/guides.md) |
| --- | ---: | ---: |
| Term counts | 9/300 | 63/350 |
| Generated formula | **162/300** | 114/350 |
| BM25 with a title bonus | 151/300 | **141/350** |

The generated formula won on SciFact. On guide searches, the existing
ranker put the right page first 27 more times, so libRSI recommended
keeping its title bonus.

**Was recursion worth it?** In the [follow-up search study](docs/recursive-search-benchmark.md),
none of the revised instructions earned adoption. On [4,032 simulated cache jobs](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/recursion/README.md),
learning how to search beat spending the same budget on extra trials.
When traffic shifted, simply reusing the previous winner did better.
[Compare the options on your workload](docs/reuse.md).

[Examples](examples/README.md) · [Capability inventory](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/current.md) · [Implementation plan](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/README.md) · [Developer handoff](https://github.com/estill01/libRSI/blob/main/_dev/README.md)
