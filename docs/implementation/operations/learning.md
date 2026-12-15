# From an application task to a checked strategy change

[AdaptiveLoop](../../../src/librsi/facade/learning.py) · [Pass history](../../../src/librsi/facade/learning_history.py) · [Projection](../../../src/librsi/observatory/_native_learning.py) · [Focused cases](../../../tests/test_observe_adaptive.py)

## Follow an existing application

Run `librsi observe --watch /path/to/the/profile --read-only`. Pick the AdaptiveLoop entry. The same view is available from Python without the HTTP extra. An ordinary application using the local learning store needs no instrumentation callback, model connection or supervisor registration.

```python
from pathlib import Path
from librsi.observatory.native import Native

source = Native(Path("/path/to/the/profile"))
for item in source.view()["journals"]:
    if item["kind"] != "learning":
        continue
    record = source.read(item["id"])
    decision = record["events"][-1]["evidence"]["decision"]
    print(decision["sequence"], decision["reason"], record["usage"])
    for event in record["events"]:
        print(event["seq"], event["title"], event["detail"])
```

For an isolated example, run `python examples/adaptive_strategy.py --data-dir /tmp/learning-example` from a checkout with libRSI installed, using a new directory. This example deliberately interrupts a deterministic host proposer, reopens the pass, and checks the adopted strategy on another ordinary task. It needs no LLM. Choose that example directory explicitly to inspect it. The reader never creates one on launch.

## Check the decision

| Record | Question it can answer | Independent check |
| --- | --- | --- |
| Frozen pass input | What was to improve, by how much and under which limits? | Compare `input_root` with `attempt.inputs.root` and the metric root with the host policy. Use the explicit sequence. Directory order has no chronological meaning. |
| Prior attempt | Was this a retry? | Follow the predecessor only when the saved training feedback cites both its frozen input and terminal result. The link does not claim causality. |
| Reflection and generation | Did an idea come from a recorded invocation? | Compare request and answer roots plus the native action. Check `uses_reflection` and any [route receipts](provider.md). A configured model alone earns no credit. |
| Training | How many revisions were actually tried? | Check distinct configuration roots, counts and effective measurements. Failed attempts have no invented score. A supported branch may still fail a threshold or guardrail. |
| Screen and selection | Did the best passing candidate advance? | Check every screened revision including those absent from the final handoff. For each criterion compare the favorable interval, threshold, number of units and paired wins, ties and losses. Positive means favorable even for a decreasing metric. |
| History and shadow | Did the effect persist? | History rechecks the training cases. Shadow uses the host's held-out cases. The reviewer decides against that exact evaluation. A reviewer ID distinct from the author cannot establish institutional independence. |
| Application | Was state actually changed? | Check application and rollback receipts, `verification`, `repeated_cases` and `after_root`. Distinct panel IDs alone do not establish independence. The terminal snapshot does not establish what is serving now. |

To reconcile with the owner, use `attempt = engine.history(limit=1)[0]` on the serialized host, or request a larger limit to locate the exact input root. Compare the native result root to `attempt.result.native.root` when present, then compare `attempt.report()["criteria"]` to the stages. The report follows the selected candidates through improvement. The reader also includes the earlier comparative screen. Neither requires a new proposal or measurement. Do not forward the operator report to a proposer.

## Read a ranking

At the selection step, `rankings` covers only proposals that reached the [comparative screen](../../../src/librsi/comparison/policy.py). Match `ordinal` to the training rows. Ineligible candidates have no rank. Among those that passed the risk and guardrail checks, rank one means no peer matched or beat every favorable objective lower bound while beating at least one. Remove that group and repeat to get the next rank.

The [learning policy](../../../src/librsi/facade/learning.py) nominates a `winner` from rank one. A single-objective tie uses ascending candidate reference digest order. This deterministic choice shows no measured advantage. With multiple objectives, `objective_order` lists one-based metric indices. Compare lower bounds in that order, stopping at the first difference. Without a declared order, or if the leaders still tie, the trade-off remains open.

Compare `screen_root` with `store.cached(pass_id, "screening").root` on the owner. Only a bound handoff contributes strategy roots to `selected`. It can carry several alternatives. Check `approval_root` separately from review acceptance, then look for application and verification. The [writer demonstration](adaptive-demo.md) shows how earlier proposals can fail or disappear from contention.

## Name what is safe to show

The default hides case content, configuration, host names, metric names, error messages, prompts and model aliases. If the team needs domain language, the operator can pass `Native(path, labels=captions)` or `--labels reviewed.json`. Map a journal ID to a short title, an input root to the objective, a metric root to a score and unit, or a strategy root to a description of the change. For example, use these owner-approved values when writing the separate file.

```python
import json

captions = {
    attempt.inputs.root: "Reduce distance to each requested output",
    attempt.inputs.target_snapshot.root: "One fixed offset",
    engine.policy.metric.root: "Mean error in output units",
}
if attempt.result and attempt.result.adopted:
    captions[attempt.result.strategy_after.root] = "Offsets inferred from training examples"
Path("reviewed.json").write_text(json.dumps(captions), encoding="utf-8")
```

Only matching roots already present on a visible step receive captions. Use the label appropriate to the actual host. The reviewer owns disclosure. Captions are local annotations, never evidence from a watched writer. The file is optional, capped at 1 MiB and 4,096 labels of up to 160 characters. Changing it and restarting changes the presentation revision. No file is discovered automatically.

## Boundaries and failure cases

A learning profile uses the owner's `profile.json`, the original artifact directory and `runtime.sqlite`. It must still be at the location named by its immutable local references. Both supported local schemas use the same history contract. There is no new database, background migration or writer. The catalog exposes opaque IDs only. Step count is unknown until a successful read. Each child still has its own native view where it fits within discovery limits.

The [reader](../../../src/librsi/observatory/_learning_reader.py) replays the exact bounded child histories and compares canonical action bytes, including metadata. The [comparison checks](../../../src/librsi/observatory/_learning_proof.py) reconcile criterion batches with stage-specific measurements. An interrupted final write remains pending while the pass binding is pending. A missing or altered input, ambiguous binding or concurrent modification prevents publication. The chronological order of callbacks is not recoverable. This is a logical explanation with aggregate costs. `adapter_calls` counts training and bound comparison observations, including reused panels. The total excludes ordinary task collection, missing receipts and other unmetered work. Never add these amounts to nested runtime histories.

The reader accepts up to a 4 MiB profile, 1,024 checked artifact reads, a 64 MiB combined expanded artifact and runtime history budget per pass, and the [ordinary workspace limits](../../observatory-native.md). Up to four aggregate pass displays are cached per watcher. Each reuse rechecks the saved generation of the database, bindings and touched artifacts. Concurrent writers may require a refresh. Use a trusted local directory. Content checks and hashes detect inconsistency, they do not authenticate a writer. A large host or custom store can publish its own authorized aggregates into the same operator history.
