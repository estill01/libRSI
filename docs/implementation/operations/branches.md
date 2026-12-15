# Follow competing hypotheses through a saved investigation

[Workflow](../../../src/librsi/investigation/workflow.py) · [Branch policy](../../../src/librsi/investigation/policy.py)
· [Evidence aggregation](../../../src/librsi/epistemics.py) · [Reader](../../../src/librsi/observatory/_native_branches.py)
· [Checks](../../../tests/test_observe_branches.py)

Point `librsi observe --watch /path/to/profile --read-only` at the directory
containing the host's `runtime.sqlite` or `runtime.sqlite3`. Open the relevant
runtime. A saved `InvestigationWorkflow` can show the hypotheses proposed,
which test was selected, how evidence changed each branch and why it stopped.
[Selector studies](recursion/observer.md) have their own investigation journal.

## Record ordinary work

Use the host's existing runtime store. If the host already saves workflow
transitions, no integration changes are needed. This example illustrates
persisting each update of a **new** investigation. The host supplies the
request, dispatch function, and optional evidence store. Only the host
authorizes and executes actions.

```python
from pathlib import Path
from librsi import InvestigationWorkflow, SQLiteRuntimeStore, persist_transitions

def record_new(profile, request, dispatch, knowledge_store=None):
    workflow = InvestigationWorkflow()
    with SQLiteRuntimeStore(Path(profile) / "runtime.sqlite", compress=True) as store:
        update = workflow.start(request, knowledge_store=knowledge_store)
        while True:
            persist_transitions(store, update.transitions)
            if update.progress.result is not None:
                return update.progress.result
            action, = update.progress.state.pending_actions
            reply = dispatch(action)
            update = workflow.submit(update.progress, reply, knowledge_store=knowledge_store)
```

The host should stop on persistence or dispatch errors and reconcile any
outstanding callback before recovery. A missing response cannot establish
whether an action ran. A host using `run_managed` can persist the initial
and returned transitions, but intermediate changes only become visible
when committed. The convenience `investigate` result alone does not include
this history.

## Read a branch transition

```python
from pathlib import Path
from librsi.observatory.native import Native

def inspect(profile):
    reader = Native(Path(profile))
    for entry in reader.view()["journals"]:
        if entry["kind"] != "runtime":
            continue
        view = reader.read(entry["id"])
        for event in view["events"]:
            data = event["evidence"]
            branch = data.get("branch")
            if branch and branch.get("collection"):
                print(branch["ordinal"], branch["before"], branch["after"],
                      branch.get("relationships"), branch["batch_root"])
            if data.get("decision", {}).get("workflow") == "branches":
                print(data["decision"]["reason"], view["usage"])
```

* A request and its reply occupy separate events. `source` describes
  where the hypotheses came from. `action_role` distinguishes a reasoner
  from an experimenter. The requested role alone tells you nothing about
  the provider or whether a model ran.
* Sequential selection follows the first active hypothesis. Parallel
  selection first favors fewer designs, then a score closer to 0.5,
  then original order. Both have a single pending action at each step.
  An unresolved branch may receive a redesign within its limits.
* On the first design request, check `branch.branches` for hypotheses
  already resolved from existing knowledge. A `prior` summary lists the
  counts and weights of all reused observations for that hypothesis and
  up to two individual evidence roots. This explains why a proposal can
  reach a threshold without a new experiment.
* The policy starts at 0.5 regardless of a proposer's score. It adds 0.2
  per unit of support, subtracts 0.2 per unit of counterexample weight,
  and subtracts 0.05 per unit of boundary or confounder weight. Null
  observations require zero weight. The current `batch-v2` rule combines
  all the evidence before clipping the score to [0, 1]. The legacy
  `ordered-v1` rule clips after each item in canonical root order.
  Both recompute from all available observations. Each branch event
  carries `support_scale`, `counterexample_scale`, `qualification_scale`
  and `null_is_neutral`, plus both thresholds.
* Scores of at least 0.75 support a hypothesis. Scores at or below 0.2
  reject it. These are policy thresholds without probability calibration.
  `before`, `after`, the two belief roots, and `experiment_root` link the
  change to an exact observation. Compare `batch_root` and the evidence
  item roots with the host's private records. Mixed batches can change
  the belief record while leaving its numerical score unchanged.
* An unavailable observation retires its branch. A recorded null can
  prompt redesign. `invalid_observations` counts records marked invalid
  or affected by infrastructure failure. Such records must be null with
  zero weight. A failed or cancelled action contributes no evidence.
  If an action fails after exhausting the retry allowance, the branch
  can show the original error category alongside the runtime budget stop.
  A direct runtime cancellation can leave `missing_receipt` true.
* `experiments` counts completed designs. `batches` counts successful
  observation replies, including `unavailable`. The final `gathered` and
  `reused` counts separate new evidence from earlier observations. An
  answer can coexist with unresolved alternatives. These actions grant
  no authority to deploy or roll back a change.

Use the visible snapshot's `usage` once. Each event carries the running
total. Its `evidence.charges` is the current reply's share. A positive
`unshown_meters` counts additional meter names outside the public vocabulary.
Missing values remain unknown. In the focused fixture, two counterexamples
move the first score from 0.5 to 0.1 while two supports move the second to
0.9. The two measurement charges of 3 compute units and 0.25 USD each sum
to 6 units and 0.50 USD. The values are host-supplied fixture charges.

## Limits of reconstruction

The observer checks the saved transitions, exact action order, approved
inner record types, evidence bindings, canonical belief updates and
terminal outcome. It uses no host callbacks, live evidence lookup or
second managed run. It can verify the recorded starting roster against
the supplied hypotheses. It cannot establish that the host disclosed
every relevant prior observation or that a source remains current today.
When prior knowledge closes all branches without saving a roster, the
decision reports `branches_known=false`. A runtime completion cannot
supply the missing beliefs.

The [ordinary read limits](../../observatory-native.md) apply. The reader
bounds each inner action or reply payload at 4,096 typed records and each
nested collection at 1,024 entries. Display lists show at most eight
proposals, branches or observations per event, with `truncated` and counts
covering the full validated set. No questions, hypothesis text, raw
measurements, actor names or error messages are copied. Treat roots and
aggregate scores as private to authorized viewers. They are linkable
and cannot authenticate an untrusted writer.

## Follow the result in the web view

Use **Decision path** to compare the final hypotheses to the original
proposal scores. Open **Measurements**, select a score change and inspect
the action, total weight by relationship and individual observation
references. **Costs & models** distinguishes an action charge from the
inclusive parent account. Earlier steps reveal only transitions committed
through that point.

Use operator-approved `--labels` keyed by the exact `hypothesis_root` or
`experiment_root` from the relevant branch. Annotations apply when that
identity appears in a transition. Avoid descriptions that disclose later
outcomes, private content or restricted inputs. An operator label changes
the display revision and carries no additional evidentiary weight.

The [browser driver](browser.py) with `--only branches` compares labeled
and unlabeled histories of two competing proposals. It checks the
counterexample and supporting batches, the prefix immediately before each
score update, and exports from the same revision. Another case retains
three prior supports but displays two individual references. A final
case has only a terminal reference and leaves individual outcomes unknown.
