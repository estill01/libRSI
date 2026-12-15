# libRSI Exchange

Use a shared registry to answer two questions. **What worked elsewhere? Is it worth paying for a local test?** A package describes a method already understood by its recipients. It carries aggregate evidence, costs, assumptions, required versions and known limits. Executable code, model weights, credentials, prompts, per-case results and local deployment decisions stay with the application.

## Check a computable claim

A release can carry a separately reviewed, [portable graph](exchange-portable.md).
Only bounded operations and typed data are accepted. Bind facts on the recipient,
check the exact graph and release revisions, and keep a replayable private receipt.
Existing releases and the original recipient workflow remain available.

- [Evaluate a scoped claim](exchange-scoped.md) with exact scales and
  independently sourced observations. A contradictory mapping, an excluded
  context and an in-scope failure have different outcomes.
- [Replay a historical assessment](exchange-report.md) in a separate process.
  A positive gross gain can still lead to a hold after operating costs.
- [Watch a family locally](exchange-watch.md) for changes to publications,
  observations and eligibility. Verify the current state after each notification.
- [Compare, test and monitor](exchange-recipient.md) with a local agent. A check
  can stop a trial. Only the host can authorize one.
- [Learn where a transfer holds](exchange-conditions.md) from independent
  comparisons. Preserve failures and check the rule on held-out families.
- [Inspect the seven-project experiment](recipient-benchmark.md) for cases
  where apparent fit, good trial performance and eventual benefit differ.

A single owner can give each application its own identity on a **private** registry. A second application can test a package, publish its result to the group and influence the next application's choice. On a separate **public-read** registry, anyone can inspect approved results. Only identified contributors can submit them. The [operator guide](exchange-operations.md) covers both setups, backups and the HTTP contract.

## Try both paths

In a checkout or extracted source distribution with Python 3.12–3.14, install the server extra. The embedded registry, client, assessment and recipient workflow also work on an ordinary libRSI installation.

```bash
python -m pip install '.[server]'
python -I examples/shared_learning.py --http
```

The [packing example](../examples/shared_learning.py) starts an isolated, temporary loopback registry. Omit `--http` for the embedded path. Four identities in the same organization perform the following steps.

1. A publisher compares value density with sorting by value. Each heuristic runs on 512 generated integer packing problems. Dynamic programming gives the optimal value for every problem. A curator inspects the proposed aggregate and publishes it.
2. A second application privately estimates whether a trial is worthwhile. It prepays a paired comparison on 512 other problems and contributes its own report. Its owner approves the result and binds it to a registered discovery host. The discovery journal identifies the package and approval that changed the first search choice.
3. Another application encounters a distribution with one unusually valuable item. The apparently compatible heuristic performs poorly. The application reports the loss. The updated evidence puts the recommendation on hold. A refreshed binding reverts to local ordering.
4. The publisher revokes a source grant and explicitly reconciles the release. It disappears from listings. Both reports came from the same organization as the publisher. Neither satisfies a requirement for outside corroboration.

The first two gains are about **+24.84 and +24.10 percentage points** of the optimum. The third is **−91.56 points**. These are executed comparisons on constructed problems. Prices are simulated. The separate ordinary and assisted discovery runs use different audit panels to exercise dispatch and replay. Their audit scores do not estimate a treatment effect.

After withdrawal, the example evaluates the two frozen recommendations offline on common, previously unused cases. Each population has 512 independent generated problems. No observation from this step informs either search. The second row shows the consequence of ignoring a warning about the workload.

| Fresh problems | Density wins / ties / losses | Mean gain in points of optimum | Simultaneous 95% bounds |
| --- | --- | ---: | ---: |
| Uniform item weights and values | 435 / 39 / 38 | +26.17 | +13.08 to +39.25 |
| One large, valuable item | 0 / 0 / 512 | −91.61 | −100 to −78.52 |

The bounds use the [paired calculation](#what-a-score-means) across the two comparisons. The three initial studies cost $5.12 each, the two one-round searches cost $4 each and the final comparisons cost $10.24 together, all at the example's prices. The $38.94 net scenario returned to the northern recipient includes its own trial price only. The experiment compares the resulting methods. It cannot establish whether an equally funded search without sharing would find the same method or whether the entire network would break even.

For the web interface use a disposable, clearly labeled sample database.

```bash
python -m librsi.exchange demo sample.sqlite
python -m librsi.exchange serve sample.sqlite
```

Open [the registry](http://127.0.0.1:8700/). Select **Adaptive reranking**, then **Fit check**. Increase the trial price to see when the scenario stops paying for itself. Open **Priority triage** to see opposing outcomes. **Details** shows required versions, terms, content ID, history and a release download. The generated demonstration contains invented observations and allows anonymous reads on the serving origin. Keep it separate from operational databases.

## Reserve a second comparison

When an initial graph has a prespecified refinement, a host may reserve screening capacity for both at once. Use the same inputs, local alternatives and policy for both calls. Change only the study ID and the pinned graphs. For one candidate, using the [recipient setup](exchange-recipient.md) and a host-approved digest for the refinement, the first step is

```python
from librsi.exchange.recipient import FollowUp

slate = dict(policy=policy, alternatives=[alternative])
hold = FollowUp(study_id="routing-v2", knowledge_roots=(refined_root,))
first = agent.screen(
    source, host, profile, study_id="routing-v1", candidates=[current()],
    followup=hold, **slate,
)
```

Submit the second candidate with `study_id=hold.study_id` and the same `**slate`. Omit `followup` on that call. With one candidate and one local comparison each screen counts twice toward `max_screens`. Four slots must be free before the first screen. Other studies cannot consume the reserved slots. Restarting the agent or retrying either call preserves this limit. An unused reservation remains counted until the horizon expires, including when the first screen declines. The host can inspect the binding through `agent.audit("routing-v1")`.

A reservation only sets aside comparison capacity. The second screen still checks current records, pinned observations and local vetoes. The host must separately authorize any actual trial. Use a fresh horizon if an assumption, workload or local alternative has changed.

## Check suitability on the recipient

A registry never has to see your budget, version pins, allowed publishers or local observations. In Python, `shortlist` requests a task family, page size and cursor. It ranks locally. The browser's **Calculate fit** button explicitly submits its form to the registry for a single hypothetical calculation. It starts with example compatibility settings. Use Python for confidential scenarios.

Run this Python example while the sample server is running. It uses the published workload only to demonstrate a match. For an application, construct `Workload.from_metric` from its actual metric, versions, pre-decision features and baseline as in the packing example.

```python
from librsi.exchange import Client, Profile, shortlist

source = Client("http://127.0.0.1:8700")
assert source.identity().registry.sample
item = source.browse(q="Adaptive reranking").items[0]
profile = Profile(
    workload=item.package.workload,
    stage="generation",
    methods=("rerank",),
    publishers=("atlas-lab",),
    terms=("CC-BY-4.0",),
    bases=("simulated",),  # Disposable example only
    uses=10_000,
    value_per_unit=1.0,
    trial_cost=20,
    min_groups=100,
    min_replications=2,
)
selection = shortlist(source, profile)
best = selection[0]
assert best.root == item.root and best.decision == "trial"
print(best.method, best.lower, best.conservative_net, best.break_even_uses)
```

For a real client, use the exact `destination` supplied by your operator, an HTTPS origin and a scoped access key for private reads. The first identity read pins the audience if you omit it. Persist pins across restarts. Define a distinct client and publisher list per registry. Names are local to the registry.

The normal scan covers up to 240 recent releases in the family, in batches of at most 12. `selection.scanned` includes untrusted and irrelevant entries. `selection.items` contains up to `limit` ranked matches for the requested publisher, terms, method and stage. A nonempty `selection.before` means the scan stopped early. Pass it back as `before` to inspect the next slice. Each slice has its own ranking. For an exhaustive comparison collect all matches with `limit=scan_limit=240` on each page. Refresh a pinned release before acting. A changing catalog can differ between reads.

### What a score means

| Decision | Meaning |
| --- | --- |
| `incompatible` | Metric identity, units, direction, bounds, family, baseline, method, stage, required context, dependencies, publisher or terms differ. There is no economic estimate. |
| `hold` | Evidence or economics do not clear one or more gates. Read `reasons` and each study's estimate. |
| `trial` | The package clears this profile's external checks. A local budget, authorized evaluator and fresh cases are still needed. |
| `eligible` | A supplied local study also clears the checks. Only a durable recipient trial can back an explicit host approval. |

The profile uses empty allow-lists to authorize nothing. Required features and dependency versions must be present and equal. Additional local features are allowed. An integral JSON number such as `1.0` matches `1`. A boolean is distinct. The metric definition fingerprint comes from the entire bounded mean or rate contract. Favorable decreases in a minimized metric are positive gains.

**Study sources matter.** Each contributor declares `recorded` for executions on observed cases, `generated` for executions on constructed problems, or `simulated` for modeled or illustrative results. Only recorded cases are accepted by default. Passing the declared source check says nothing about live performance. Each group needs one equally weighted paired difference. Aggregate repeated observations within an independent group first. Prespecify the endpoints and population.

For a metric with range width `S`, each paired favorable difference lies in `[−S, S]`. Given `m` included studies, each estimate uses a two-sided Hoeffding radius

```text
radius = S × sqrt(2 × log(40 × m) / measured_groups) + reported_uncertainty
```

Clip to the feasible range. The displayed envelope is the lowest lower bound and highest upper bound across studies. The 95% simultaneous bound uses a Bonferroni adjustment within this one fixed comparison. An unmeasured study spans the full range. The assumption of independent groups within each study is substantive. The bound cannot correct selective publication, adaptive choice across packages, repeated testing, overlapping subjects or population drift.

Every included study must clear the age, source, group, gain and operating limits. Any failed group, hard breach, nonpositive gain, hidden report, stale result or lower bound at or below `min_gain` blocks eligibility. Reports are never pooled into a popularity score. `min_replications` counts distinct organizations outside the publisher, as identified by the operator. Internal results still widen the uncertainty calculation and may block use. A recipient removes its own exact submitted trial from external corroboration. A conflicting report for the same cohort blocks use.

```text
margin per use = lowest gain bound × value per metric unit − highest added operating cost
conservative net = expected uses × margin per use − local trial price
```

Value, spend and operating cost are USD. One metric unit of a fractional accuracy is 100 percentage points. Added cost and latency are signed differences per use. A positive margin gives a break-even count rounded up to whole uses. An exact tie recovers the price but cannot authorize a trial. This is a scenario using observed mean costs and latency. It excludes later deployment and verification costs unless you account for them. Check tails and enforce hard limits in the host. Neither a mean nor the word “conservative” guarantees a future service level.

## Publish a useful package

Prefer `Contribution.prepare` when you hold a libRSI `Catalog`. See `contribute` in the [complete example](../examples/shared_learning.py) for a running producer.

- Register `Workload.from_metric` and `requirements(workload, stage=...)` before measurement. Capture one development finding per independent group. Supply the pins as `requirements` and include them in `features={**workload.features, **pins}`. Keep the method, ordered operations, settings and dependencies fixed.
- Specify `share_with=(destination,)` and a finite expiry. Use opaque random group identifiers and declare all ancestors. Record failures, costs and uncertainty. Include all attempted groups, including losses. Prespecify and document any exclusions.
- Prepare the complete selected manifest with a title, plain-language method description, limitations, terms, study source, measurement time, signed mean operating deltas, breach count and expiration. The aggregate cannot outlive any selected grant. Shared ancestry through omitted intermediate records can prevent counting two findings independently.
- Review `contribution.package.to_dict()` before disclosure. `contribution.submit(catalog, writer, disclose=True)` rechecks source permissions and the measured aggregate. Keep the full `Contribution`, publisher identity, destination and returned root privately for reconciliation. Only the package travels.
- When a grant ends or ancestry changes, call `contribution.reconcile(catalog, writer, root=receipt.root)` for each affected release and retry offline failures. The registry cannot observe a local revocation until it receives the withdrawal or the release expires. Prior downloads cannot be recalled.

A producer without a local catalog may reduce paired observations with `Evidence.from_pairs`, construct a `Package` and call `writer.submit(package, disclose=True)`. The browser also accepts a package document or a manually entered aggregate. A downloaded release contains a nested `package` and separate reports. Verify the original audience and rights before any redistribution. Manual or externally supplied observations are claims. No external dataset or contributor honesty can be verified from an aggregate alone.

## Apply a lesson through discovery

The `investigate` function in the example exercises the operational sequence. It uses distinct local databases and a shared private server. No account grants application control to the server.

1. Use a durable `Catalog` and `Recipient` at the same path and profile as the host. If using `ResearchMemory`, use the same journal. Register the exact baseline and proposed method as two distinct host-owned routes. Specify prices, the metric and the score function. Keep historical exposure manifests when refreshing the application.
2. Call `recipient.trial` with an immutable trial ID, the pinned package root, host, local profile, declared basis and one new case per independent group. The host callback returns `Observation(value, cost_usd, latency_ms, breach)` for each arm. Enforce all hard constraints there. A supplied `Ledger` prepays the fixed trial price and two logical evaluations per case. The order is balanced and randomized before outcomes are observed. The host remains responsible for actual billing and external callback idempotence.
3. Inspect `recipient.review`. It accounts for local revocation, the host's active window and contrary local evidence, including losses tagged with this exact metric, stage and baseline. Pins on a favorable contribution never grant authority. A complete retry with the same ID and inputs returns the recorded aggregate. An interrupted trial remains charged and unavailable as evidence. Another title, version or budget cannot erase a local loss on that comparison. `recipient.history()` lists the outcome and authorization state. Report even an unfavorable result with `client.replicate(root, evidence, disclose=True)` only when its disclosure is authorized.
4. A local owner may `approve` a successful trial until a specific time within the release lifetime. `bind` returns a host for `DiscoveryClient`. Bind outside the session transaction. Use the returned approval ID when restoring a particular registration. Rebind to refresh the short lease. The lease defaults to 30 seconds, with a maximum of 60 seconds. Network loss, revision, new reports, withdrawal or expiry prevent renewal. A local `revoke` disables the binding and blocks the next measurement or pair reducer on the shared journal. A running host callback may finish. Each dispatch checks the ledger independently. Interrupted reservations remain charged. See [local stop behavior](exchange-recipient.md).
5. Check the replay's decision policy for `source="exchange"`, `package`, `approval` and `choice`. Fresh confirmation, verification, audit, normal adoption rules, budget and user continuation remain in force.

This first integration supports a single aggregate objective and unambiguous, independently executable static peer methods. The proposed action must be funded, eligible, in the same stage and no more expensive on any quoted meter. Local contrary findings veto it. Probes, paid inquiries, prerequisite chains, scope changes, dynamic generation, parallel menus, preparation, weighted goals, existing policy revisions, least-cost and economic selection keep their own authority. Unsupported hosts can read and assess packages without binding them.

A shared journal prevents reusing registered session cases for a trial or trial cases for a later session within that profile. Older or separate stores cannot infer prior exposure. An interrupted registration may conservatively reserve cases without any spend. Preserve journals and exposure manifests. Automatic fitting, adoption, remote execution and forwarding across registries are outside the exchange protocol.
