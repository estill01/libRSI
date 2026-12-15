# Investigate an application goal

For your own application, register a trusted target at startup and choose
**New investigation**. The form lists only registered application targets.
To explore the built-in message classifier separately, run `librsi observe`
with the server extra installed and select **Demonstrations → Try an example goal**.
Keep model use off. Try the suggested goal.

> Reduce the cost of my classification workflow while maintaining at least 98% accuracy.

The preview uses [GroundedIntake](grounded-intake.md). It reads the host's current
measurements and builds a typed contract locally. It makes zero model calls and
runs no candidate code. Check the unit first. Here cost means rule lookups per
message. Ask for 99% accuracy and the preview asks for a stronger registered
guardrail. A request cannot weaken the host's 98% floor or authorize deployment.

Start once. The investigation remeasures the baseline, tests two hypotheses,
and spends the remaining allowance on a single paired comparison. The constant
answer uses no lookups but misroutes three of four development messages. The
index needs one lookup instead of eight and preserves all three held-out answers.
These are finite synthetic cases. Three successes cannot establish a population
accuracy of 98% or predict savings in dollars. No production setting changes.

The same example runs without the dashboard.

```sh
librsi demo discovery
```

## Connect an application

The [batch scheduling example](../examples/observatory_batch.py) registers a
complete application using one startup factory. From a source checkout with the
server extra installed, run the following command.

```sh
PYTHONPATH=. librsi observe --factory examples.observatory_batch:register
```

Choose **Batch processing** and preview its suggested question.

> Investigate whether this application's batch processing can be made faster without increasing its memory requirements.

The example replays synthetic job durations and memory traces. Launching every
job together is fast but exceeds the memory guardrail. Running bounded waves
changes the held-out mean from 19 to about 13.67 simulated milliseconds while
mean peak memory stays at 8 MiB. These measurements describe the replay model.
Measure actual timing and memory before considering a production rollout.

A factory is ordinary trusted Python code loaded once at startup. Use a module
from your own application for `--factory package.module:register`. It returns a
`GoalTarget` or a sequence of them. The browser accepts only registered IDs.
The host grants the scorer permission for one local, bounded, read-only
measurement at a time. It must enforce its own deadlines and isolate any
untrusted application code. Keep network requests and application writes outside
these callbacks.

| Registration input | What the host supplies |
| --- | --- |
| `id`, `title`, `summary`, `example` | A stable ID and safe display text. Use the application's own vocabulary. |
| `observe()` | A cheap, read-only `IntakeContext` with the revisioned baseline, measured objective options, constraints, matching guardrails and distinct alternatives. Return already available measurements. |
| `measure(configuration, case)` | Numerical scores keyed by the chosen metric and every guardrail ID. The registered development means must be reproducible. |
| `scorer_id` | A versioned identity. Change it when scoring logic or its dependencies change. |
| `development`, `qualification` | Immutable `LearningCase` tuples. Separate IDs, input payloads and independent groups. Supply at least two cases in each. |
| `group_key` | Payload field containing the independent source identity, such as a customer or document family. If omitted each case ID denotes one independent group. |
| `paired` | The default `PairedDesign(method="finite")` covers only the supplied cases. Select an appropriate inferential design and register binary metrics when making population estimates. |
| `max_units` | Hard cap on attempted scores, from 1 to 256 in this interface. Failed attempts count. |
| `allow_reflection` | Defaults to false. Enabling it lets the operator separately request a model suggestion. |

With `A` alternatives, `D` development cases and `Q` qualification cases,
the maximum is `(A + 1) × D + 2 × Q` scores. Each consumes one evaluation
and one compute unit. A lower allowance stops at preview. Supply 2 to 32
alternatives. For larger or multi-round studies, use the native
[goal intake service](goal-intake.md) or a dedicated experiment host.

The paired comparison checks the mean objective and all registered protections.
The batch example protects **mean** peak memory, which does not enforce a
per-job ceiling. Use a dedicated evaluator if every individual job must satisfy
a hard bound. A stale observation, missing score, unsupported hypothesis or
inconclusive qualification leaves the baseline active.

## Use Python directly

This example uses the same registrations and preview check as the dashboard.
Use an existing private state directory for the application and a fresh scratch
directory per run. The example selects the repeatable, offline classifier.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from librsi.observatory.contracts import Context
from librsi.observatory.goals import Goals

host = Goals(Path.home() / ".local" / "share" / "my-application")
target = host.catalog()["targets"][0]
request = dict(target=target["id"], goal=target["example"], max_units=18)
plan = host.preview(request)
if not plan["ready"]:
    raise ValueError(plan["questions"])

print(plan["objective"], plan["constraints"], plan["permissions"], plan["limits"])
# The caller has authorized this exact local comparison.
with TemporaryDirectory() as scratch:
    context = Context(
        uuid4().hex,
        Path(scratch),
        lambda event: print(event["title"]),
        lambda: None,
    )
    result = host.run({**request, "root": plan["root"]}, context)
    print(result.decision, result.summary, result.evidence["result_root"])
```

Use `Goals(state, targets=(register(),))` to register in-process bindings.
`Goals.run` is synchronous. It checks the approved plan against the current
target, contract, split fingerprints, scorer identity and limits before dispatch.
The final two `Context` arguments receive projected events and check for
interruption. The Observatory supervisor supplies persistent history, stable
submission IDs, pause, resume and cancellation. Direct callers own their event
sink and request deduplication. A cancellation is cooperative and cannot
interrupt an already running host callback.

The adapter compares the complete typed observation before dispatch, at
safe boundaries around a pause, after the final score and before optional
inference. A changed revision, metric, alternative or fact can place the
comparison on hold. A completed comparison that has gone stale remains
inspectable as historical evidence. Keep `observe()` inexpensive and stable.
Include every input that should invalidate a comparison in the revision or
observed facts. A host that needs to revoke an operation while it is running
must check its own authority inside the callback and stop safely. The
observer cannot undo an external call already sent.

A charged score attempt remains on the ledger even if observation fails or
the operator cancels before the scorer returns. A cooperative stop closes
the admitted action and keeps the charge on the native runtime record.
To inspect those aggregate records directly, point the [native journal
reader](observatory-native.md) at `<workspace>/goals/profiles`. Each runtime
`units` entry represents a score attempt on this adapter.

## Inspect an authorized source directory

```sh
librsi observe --project /path/to/application --workspace /path/to/separate-state
```

A bounded [workspace scan](../src/librsi/tuning/workspace.py) surfaces measurement leads from
Python and supported manifests. The startup summary omits project paths,
commands and source text. A lead only suggests where to measure. The current
directory-based execution adapter handles one Python integer-list function
returning `sorted(values)[0]` or `sorted(values)[-1]`. It requires at least
eight distinct, trusted literal assertions, Linux and working process isolation.
The [project fixture](../examples/discovery_project.py) shows the supported
layout. Other applications can register a scorer using the factory above.

Try “Reduce comparisons. Preserve existing behavior.” The native `Discovery`
grant permits up to ten local panel evaluations, with no edits or deployment.
A panel is a test group. No project code runs at preview. Admission rechecks
the source and plan. The native session checks panel availability as the
study starts. If an earlier run consumed the independent groups, this can
stop the new study before it spends an evaluation. Inspect the retained
result or supply fresh cases.

The dashboard distinguishes the best verification measurement from the
separate audit. In the seeded fixture, five verification cases took an average
of 80.8 comparisons with a full sort and 23 with a single scan. Five other
cases in the audit averaged 81.6 and 23. Both sets gave matching answers.
These counts say nothing about elapsed time on other inputs.
A recommendation requires a current independent audit.
The adapter rechecks the project after pauses and holds a recommendation
if its source changed during the audit. A cooperative stop cancels the
underlying Discovery session. Each attempted panel incurs its native charge
at admission, including a stop just before the isolated process starts.
The local adapter settles a dispatched charge only when its panel count
agrees with the recorded invoice. Uncertain invoices require owner review.
If isolation is unavailable, there is no unsandboxed fallback.

## Evidence and disclosure

Registered targets keep native service profiles and a case reservation index
under `goals/` in the selected workspace. Protect this directory. Native
evidence can include the original goal, target state, configuration and host
observations. Use safe display names, definitions and constraints for anything
shown in the preview or report. Projections omit case contents, file paths,
raw provider replies and host errors.

Keep the same state directory and stable target identity across launches.
Once a live comparison begins, interrupted and failed reservations remain
protected. Provide fresh qualification groups for another investigation.
The index checks case IDs, complete payload fingerprints and declared families
within that profile. The host must identify related cases consistently across
datasets and other profiles. Replaying a demo can reproduce a result. It adds
no independent evidence.

Optional [model reflection](observatory-models.md) requires host permission,
an explicit request and a pinned connection revision. It runs only after a
completed paired comparison. It shares the decision, check statuses and pair
counts. The model can suggest widening the cases, auditing guardrails or
investigating costs. The suggestion cannot revise the decision, start another
run or change the application. A model attempt can incur charges within the
configured allowance. Review its routing receipt separately from the measured
result.
