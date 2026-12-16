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

## Count unfinished measurements

An adapter can time out before a pass has an assessment. The reader checks
the request, snapshot, case, adapter and saved order. An
`incomplete-comparison` event gives the phase, planned calls and observed
successes and failures. A full batch can also lack a parent assessment
while a pass is pending. Read the gate and any rollback separately.

The operator API `LearningAttempt.report()` gives the requested overlap as
`planned_repeated_cases`. Its legacy `repeated_cases` key retains that
original meaning. The **Observatory decision** carries both
`planned_repeated_cases` and `repeated_cases`. The latter counts cases with
successful baseline and candidate measurements in both shadow and
verification, using the same candidate. Earlier exports without the
explicit plan field can only establish the requested overlap. Even a
complete repeat gives no new independent panel.

On the change based on `1c87ae9`, the [interrupted verification fixtures](../../../tests/test_observe_incomplete.py)
saved six training, four historical and four shadow calls. Stopping on
verification call two left 16 saved calls, one failure and zero of two
planned shadow repeats. Stopping on call four left 18 saved calls, one
failure and one complete repeated pair. Reopening restored the original
strategy without additional adapter work in both stores. A first-call failure
during historical checks left seven calls and no approval. A reader cannot
infer the number of unsaved attempts.

Six targeted cases covered interrupted or failed gates and invalid
bindings. Ten checks, including two of the interruption cases, exercised
the public history and reports, ordinary and concurrent recovery,
completed, rejected, rolled back and evaluation-only passes. To repeat
the operator checks use [browser.py](browser.py) with
`--only interrupted` or `--only learning`. The interrupted run checks
the visible prefix at 14 calls, three panels, and both downloads at 1360
and 360 pixels. The completed path still shows 18 calls at 16 logical stages.

## Read a ranking

At the selection step, `rankings` covers only proposals that reached the [comparative screen](../../../src/librsi/comparison/policy.py). Match `ordinal` to the training rows. Ineligible candidates have no rank. Among those that passed the risk and guardrail checks, rank one means no peer matched or beat every favorable objective lower bound while beating at least one. Remove that group and repeat to get the next rank.

The [learning policy](../../../src/librsi/facade/learning.py) nominates a `winner` from rank one. A single-objective tie uses ascending candidate reference digest order. This deterministic choice shows no measured advantage. With multiple objectives, `objective_order` lists one-based metric indices. Compare lower bounds in that order, stopping at the first difference. Without a declared order, or if the leaders still tie, the trade-off remains open.

Compare `screen_root` with `store.cached(pass_id, "screening").root` on the owner. Only a bound handoff contributes strategy roots to `selected`. It can carry several alternatives. Check `approval_root` separately from review acceptance, then look for application and verification. The [writer demonstration](adaptive-demo.md) shows how earlier proposals can fail or disappear from contention.

## Name what is safe to show

The default hides case content, configuration, host names, metric names, error messages, prompts and model aliases. The [ordinary host example](../../../examples/adaptive_strategy.py) can export a separate caption file. Pick a new file. Review the eight entries before opening the viewer.

```sh
python examples/adaptive_strategy.py --data-dir /tmp/learning-example --labels /tmp/offset-captions.json
cat /tmp/offset-captions.json
librsi observe --watch /tmp/learning-example --labels /tmp/offset-captions.json --read-only
```

The first command writes a new file without overwriting an existing one. It checks the saved result and matches known configurations by snapshot root. Only the last command loads the labels into Observatory. The history title is **Integer offset search**. The first step explains the purpose, starting strategy and error unit. Later steps explain how the host constructs alternatives and how a separate rule reviews them. There is no model call.

For your application, use the opaque journal handle from `Native.view()` for the history title. Match the saved input root before adding captions. Start with the reviewed terms your team uses for each task, metric and setting. The following example assumes the host has `attempt`, `engine`, a profile directory and a selected journal handle.

```python
import json
from pathlib import Path
from librsi.observatory.native import Native

source = Native(Path(profile_directory))
opening = source.read(handle, through=1)["events"][0]["evidence"]
if opening["input_root"] != attempt.inputs.root:
    raise ValueError("Choose the matching learning pass")
captions = {
    handle: "Integer offset search",
    attempt.inputs.root: "Reduce distance to each requested output",
    attempt.inputs.target_snapshot.root: "One fixed offset",
    engine.policy.metric.root: "Absolute error (distance units)",
}
if attempt.proposal:
    captions[attempt.proposal.root] = "Compare all observed offsets with the largest offset alone."
with Path("reviewed.json").open("x", encoding="utf-8") as output:
    json.dump(captions, output, indent=2)
```

Use `store.snapshot(approved_configuration).root` for a setting. Check it against the baseline or a proposal’s `candidate_roots`. Describe what that setting does without revealing a later score or decision. The same root can appear before selection and in other passes. Keep proposal text, task payloads and private identifiers out of the map.

Only matching roots already present on a visible step receive captions. Use the label appropriate to the actual host. The reviewer owns disclosure. Captions are local annotations, never evidence from a watched writer. The file is optional, capped at 1 MiB and 4,096 labels of up to 160 characters. Changing it and restarting changes the presentation revision. No file is discovered automatically.

## Boundaries and failure cases

A learning profile uses the owner's `profile.json`, the original artifact directory and `runtime.sqlite`. It must still be at the location named by its immutable local references. Both supported local schemas use the same history contract. There is no new database, background migration or writer. The catalog exposes opaque IDs only. Step count is unknown until a successful read. Each child still has its own native view where it fits within discovery limits.

Within an indexed profile, a pending pass comes first. Completed passes follow by decreasing input sequence. This ordering says nothing about relative time across applications. Sorting checks at most 256 inputs per inventory across profiles, up to 256 KiB each stored and expanded. It never replays a sibling runtime. A changed generation invalidates the saved position. Missing, oversized and tied sequences leave the affected entries at the end with an issue. The remaining ordered entries can still open. A saved handle can select an older pass outside the 100-journal list if its profile is still indexed.

Overview checks at most four watched summaries. It flags failures and unresolved charges in that sample. A completed investigation can have a failed outcome. A well-supported decision to leave the current strategy alone is an ordinary outcome. In a mixed workspace, the application count and watched count stay separate.

The [reader](../../../src/librsi/observatory/_learning_reader.py) replays the exact bounded child histories and compares canonical action bytes, including metadata. The [comparison checks](../../../src/librsi/observatory/_learning_proof.py) reconcile criterion batches with stage-specific measurements. An interrupted final write remains pending while the pass binding is pending. A missing or altered input, ambiguous binding or concurrent modification prevents publication. The chronological order of callbacks is not recoverable. This is a logical explanation with aggregate costs. `adapter_calls` counts saved training and gate measurements, including failures and reused panels. The total excludes ordinary task collection, missing receipts and other unmetered work. Never add these amounts to nested runtime histories.

The reader accepts up to a 4 MiB profile, 1,024 checked artifact reads, a [64 MiB combined artifact and runtime budget per pass](performance/retained.md) within a runtime database up to 1 GiB, and the [ordinary workspace limits](../../observatory-native.md). Up to four aggregate pass displays are cached per watcher. Each reuse rechecks the saved generation of the database, bindings and touched artifacts. Concurrent writers may require a refresh. Use a trusted local directory. Content checks and hashes detect inconsistency, they do not authenticate a writer. A large host or custom store can publish its own authorized aggregates into the same operator history.

An **Evaluation only** result can contain a successful shadow comparison and
an accepted independent review. The host withheld application by design.
The recorded plan can still name repeated cases. The view distinguishes a
plan with no verification measurements, an interrupted comparison with
saved calls and a completed comparison. A missing provider response can
leave both a charge to check and no verification evidence. A missing
receipt cannot establish that an external callback never ran.

When preserving an export, record the viewer revision as well as the
file hash. A different viewer can render new explanations from the same
journal. Use the original viewer for exact comparisons of older exports.

## Verify the stage of a measurement

The request for a new pass records `measurement_binding = "stage-v1"`.
The measurement includes `stage` in its semantic value. When a verification
adapter returns exactly the same score and output on a shadow case, the
two observations still have different identities. The cache reader checks
stage, pass, snapshot, case and adapter. The history reader checks training
measurements and the watcher also checks each gate. A new pass with no
recorded stage in a saved measurement fails this check. Timing remains
metadata. The host remains responsible for the truth of its observations.

A profile written at `0f3cefd` allowed a verification artifact to be replaced
with the matching forward-shadow artifact. This changed the profile revision
but still displayed 18 calls. The [stage checks](../../../tests/test_learning_measurement_stage.py)
reject the same substitution on a new pass, both in the watched journal
and at the adapter cache. A training substitution fails history validation.
A real adapter still sees only two calls when a shadow retry and verification
are requested. The successful recording and interrupted comparison were
checked in the browser with `--only learning` and `--only interrupted`.

Pending passes started without the new field keep their exact old input
and result format. For these passes and earlier exports, matching scores
cannot establish that an adapter was called separately at each stage.
Current viewers identify the older binding as `legacy`. Reopening cannot
add missing evidence. A cached terminal result remains a historical result.
It neither reruns nor audits the measurement files. Read the native history
to inspect the evidence.

## Resume the original verifier

The [archived timeout](../../../tests/test_historical_actions.py) retains
a pending v2 pass with action receipts and no improvement journal. At
`5b91ba4` and before this fix, the current budget encoding addressed
verification action `7d9a62b` instead of the saved `8f8e24b`. Both paths
ended in rollback, so checking only the final state missed the divergent
action. The historical regression failed before reaching its first
reconciliation interruption.

For this fixed single-iteration, one-unit, zero-retry request, the loop
now rebuilds the pre-versioning allocation when resuming a pre-v3 pass
without the improvement run. An existing run still has to match the whole
canonical request. The cache can reconcile a generic action failure only
at the original pending application. A saved adapter failure can have
different text. The reader accepts that distinction only with a matching
original action failure and a corresponding verification receipt. Neither
private message appears in the aggregate view.

On the change based on `77e617b`, five focused cases passed for restored
legacy timeout, legacy risk, and [three saved quote variants](../../../tests/test_learning_quote_recovery.py).
The strengthened timeout test then passed alongside the partial-receipt
alteration check and the verified SQLite demonstration. The archived pass
kept the original bytes over interruptions before and after writing the
reconciliation, invoked the adapter zero additional times and restored the
baseline. The watched journal showed 15 saved calls and one failed check.
Losing either recovery record suppressed that view.

```sh
python -m pytest -q \
  tests/test_historical_actions.py::test_legacy_timeout_reconciliation_survives_interruptions_and_conflicts \
  tests/test_historical_actions.py::test_legacy_screening_only_reuses_the_exact_strict_risk \
  tests/test_learning_quote_recovery.py::test_resume_after_receipt_requires_the_original_improvement_request
```
