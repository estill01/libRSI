# Try a small comparison before committing to a trial

A busy operation can have little room to improve. Suppose a service
registers two ways to reduce measured work. You can authorize a small
paired comparison on each, then decide whether to run one larger trial.
Use this only when the information is likely to justify measuring **all**
the options. If a known direct rule works well, test it as a control.

## Example

This in-memory example counts reads in two implementations of the
same lookup. Each result has an independently specified answer. Model
calls, remote services and installation into the application are unnecessary.

~~~python
from typing import Literal

from librsi.autonomous import Objective
from librsi.tuning import Activity, Case, Pilot, TrialEstimate, prepare, prepare_pilot


def lookup(key, *, saved: Literal[0, 1, 10] = 0):
    return {"key": key, "reads": 20 - saved}


def check(answer, case):
    return {"work": answer["reads"], "correct": int(answer["key"] == case.value)}


def option(name, saving):
    trial = prepare(
        lookup,
        [Case(i) for i in range(6)],
        name=name,
        space={"saved": [0, saving]},
        objective=Objective(minimize="work", constraints=["correct == 1"]),
        measure=check,
    )
    return Pilot(
        TrialEstimate(trial, next_cost=240),
        setting={"saved": saving},
        cases=[Case(i) for i in range(100, 104)],
        cost=160,
    )


activity = Activity()
activity.record_total("frequent", calls=2_000, work=40_000, elapsed_ns=5_000)
activity.record_total("infrequent", calls=500, work=10_000, elapsed_ns=1_000)
pilot = prepare_pilot(
    activity,
    [option("frequent", 1), option("infrequent", 10)],
    unit="work",
    available=560,
    maximum_calls=28,
)
assert pilot.plan["pilot_calls"] == 16
assert pilot.plan["ready"]
decision = pilot.run()  # Authorize 16 calls to the application.
assert decision.report["selected"] == "infrequent"
assert decision.report["trials"]["infrequent"]["screened_net"] == 4_440
result = decision.run()  # Separately authorize the selected trial, up to 12 calls.
assert result.config == {"saved": 10}
assert result.fallback == {"saved": 0}
~~~

Each pilot costs at most 160 reads in this model. The two pilots plus
one full trial cost at most 560. The smaller operation could save ten
reads on each of 500 uses, leaving 4,440. The larger could save one
read per use, leaving 1,440. The settings and readings here are
illustrative. The [earlier database experiment](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/runtime-results.md)
shows why measured work alone can give a poor ranking. In a separate
[preregistered comparison](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/pilot-results.md), the
pilot recovered most of the missed opportunity in one workload. Its
own cost sometimes outweighed the information gained.

## Check the boundaries

- Register one to 32 local [trials](tuning.md), with one fixed,
  nonbaseline setting for each. Supply two to 256 new cases per option,
  at most 1,024 in total. Use independent groups, explicit answers when
  the trial uses them and the original grouping convention. Provide
  fresh individual requests without frequency multipliers.
  The host owns permissions to handle the inputs and replay all settings.
- `prepare_pilot` binds a snapshot of the activity or profile, the settings,
  trial plans, input digests and prices without calling the application.
  The full family must pass the coverage, affordability and availability
  checks. `plan["reasons"]` describes holds. A hold consumes no pilot
  calls. One weak option can reasonably make a smaller proposal preferable.
  Choose the family before viewing results. Reusing a sampled trial
  for another pilot raises an error even if the main trial remains available.
- The serving lookup must actually use the substitute on the proposed
  calls. Common callables, bound defaults and declared tuning parameters
  help identify reused inputs. A wrapper with hidden state may still
  connect requests that look independent. With a built-in grid search
  the planner requires a witnessed position in the funded prefix
  (`grid_rank`, starting at one). Real grids support up to 4,096
  declared points summed across dimensions. Other search policies
  can return a null rank and decide to explore a different setting.
- `maximum_calls` includes every pilot plus the largest allowed main
  trial, including repeats, project tests and any verification already
  in the trial. An additional [follow-up](tuning-followup.md) needs
  separate authorization. Include future work in `next_cost`.
  `pilot.run(ledger=parent)` can debit a shared `librsi.resources.Ledger`
  for pilot compute units and evaluations. The main trial keeps its
  original budget. Host estimates in `unit` do not enforce a spending
  limit in an external system.
- The planner alternates which arm runs first. It compares the primary
  objective and all protected metrics on matched groups. A failed
  reference or hard constraint, including a bad baseline, blocks the
  option. The paired lower bound shares the allowed error across
  the registered comparisons and objectives. Estimating uncertainty
  requires independent groups and the chosen statistical assumptions.
  Small samples can miss rare errors and can yield a zero-width interval.
- A group can contain many requests. Version 2 also checks every
  objective against the observed request mix, counting each request
  once. Nine small accounts might save one read each while twenty
  requests from a tenth account each lose a read. The per-account
  average improves, but the total loss of eleven reads blocks the choice.
  Multiply the smaller of the group lower bound and the observed
  per-request mean by `value_per_unit` for the initial estimate.
  Declare a positive conversion when the primary metric differs from the
  planning unit. Use `TrialEstimate.remaining_gain_per_use` when measured
  work or elapsed time in that unit cannot provide a ceiling. The forecast
  caps the estimate, discounts positive gains for depth, honors previous
  returns and subtracts both the main price and **all** pilot quotes. A
  strict margin is required. The lower main price breaks exact ties,
  then measured activity order. A profitable pilot cannot qualify a setting.
- `pilot.cancel()` stops further pilot dispatch after a running callback
  returns. `trial.cancel()` also withdraws that trial. An exception or
  cancellation leaves `pilot.report` with the partial observations and
  charges. An interruption cannot be retried on that object. Keep the
  input and group boundaries intact even on failure. Reusing pilot cases
  for later confirmation on **any** trial in the comparison is rejected.
  This includes options the planner eventually declined and the full
  registered family on an early abort.
- Keep `pilot.plan.to_dict()` and `decision.report.to_dict()` locally.
  They include settings, group numbers, paired metrics and hashes. Store
  the original decision root independently. `verify_pilot(plan, report,
  expected_root=root)` recomputes completed or held decisions without
  calling your application. It cannot authenticate the original readings.
  In-memory calls cannot detect a host that constructs an unrelated
  trial from previously seen data. For recovery across processes use
  [one saved profile](#resume-a-pilot-after-a-restart).

## Follow the cost into the final decision

The screened net estimates whether to investigate. A quote is a
planning input. Later decisions use the measured work.

When a trial participated in sampling, its native `Result.pilot` holds
the original plan and decision roots, state and measured usage for
**all** sampled components. `Result.resource_usage` still describes
only the main trial. For a completed pilot, check the carried amount
offline with `verify_pilot(plan, report, expected_root=saved_root,
result=recommendation.result)`. Use the separately retained root.
A main result without pilot work keeps its original serialized shape.

An impact comparison adds `costs.pilot` at the registered rates for
compute and elapsed time. These receipts have schema
`librsi.impact-result/v2`. Later [follow-up](tuning-followup.md) checks
inherit that price. When no earlier impact comparison ran, the follow-up
prices the measured pilot and main usage together. A six-use forecast
saving five units per use is worth 30 units. Sixteen pilot calls, eight
main calls and eight subsequent checks at one unit per call cost 32.
The decision holds even though the recommendation looked useful before
charging for the pilot.

**Migration.** Remove any manual charge for those same units from
`setup_cost` or `extra_cost`. Use those fields for additional work,
such as gathering profiles and preparing the cases. An optional
`host_seconds` spans the pilot and the main investigation. Only time
beyond both recorded intervals adds to the bill. The pilot's local
ledger cannot measure a separately incurred external bill. Each
possible standalone decision must cover the full pilot. When comparing
multiple decisions, do not add their shared costs together.

A failed main trial leaves the fallback in place. An aborted pilot
still carries its actual charges if the host separately authorizes an
eligible main comparison. Where the pilot ledger is unresolved, the
main run cannot proceed under that claim.

## Resume a pilot after a restart

For persistent sampling pass `profile=RSI.open(directory)`, an explicit
`version`, a stable private `case_key` of at least 32 bytes and a distinct
`run_id` to **each** main `prepare` call. Import `RSI` from
`librsi.autonomous`. All trials in one pilot must share the same local
profile directory. Keep the target name, definition, case identity key,
version, objective, ordered inputs, budget and measurement contract
stable. Store the decision root separately when the pilot completes.

The following fragment assumes the host has a function `restore_trial`
which reconstructs one prepared main comparison. It does not need to
collect the original activity window or reconstruct other components.

~~~python
from librsi.tuning import pilot_record, resume_pilot

record = pilot_record(profile, run_id)
if record and not record["review"] and record["state"] == "completed":
    chosen = record["report"]["selected"]
    if chosen is not None:
        trial = restore_trial(chosen)
        proposal = resume_pilot(trial, expected_root=saved_decision_root)
        # Only an independent authorization should call proposal.run().
~~~

You may look up the same record with **any** participating main run ID.
`resume_pilot` requires the selected one. It supplies the observed
counters and ordering, omitting any earlier project-map suggestions.
Reconstructing the entire original pilot and calling `run` also replays
a completed decision. That path checks the original plan, including
the exact measured window. A fresh window usually has a different hash.

Use a single writer version on each profile. The new plan binds the
exact main request and its run ID. A conflicting native investigation
cannot claim that ID. The selected decision is checked again against
the saved profile and request under the target lease. A moved or missing
profile needs an explicit reopen and a new review of the saved root.
An independent caller can still authorize the originally named main
trial on its own terms. A hold or interrupted pilot grants no such authority.

`pilot_record` returns current, unsealed `review` reasons for the
requested run ID alongside the stored evidence. Version 1 receipts
remain verifiable under the original group-only rule. These earlier
plans do not bind enough information for a new dispatch. They carry
`legacy-pilot-plan`. An earlier version 2 proposal lacking the family
commitment carries `unbound-pilot-family`. A conflicting existing run adds `conflicting-main-run`.
Preserve these results. Use fresh evidence and a separate run ID for
a subsequent investigation.

The journal takes all target leases in stable order, checks existing
bindings and refuses already-exposed inputs or families. It reserves all
pilot observations before the first application call. Each target
reserves the registered inputs and groups from every participant under
its own case key. This also covers a later ordinary study with a new
run ID on the same target. The additional commitments cover call forms
and applicable bound defaults when checking a follow-up. Matching
input forms or explicit group labels conservatively count as overlap,
including between different functions. Use consistent independent
families. The whole registration is limited to 131,072 expanded
commitments after accounting for the number of targets. These internal
rows are reservations, not measured requests.
The database contains settings, keyed case identities, metrics, quotes
and receipt metadata. Keep the whole profile private. No cross-profile
reuse detector or automatic field authorization is implied.

Inspect `issued`, `confirmed` and `unresolved`. Each dispatch is recorded
before host code can run. One completed metric can account for several
repeats and project checks. An exit after recording intent but before
the result commits can leave **unresolved** units even if the application
never saw a call. Do not infer from those units that the host completed
or billed the work. A `pending` record may also belong to a live owner.
Pending and aborted pilots cannot dispatch again. Preserve the profile,
reconcile uncertain work with the host and obtain fresh authorization and
new independent cases before investigating again. A preflight hold that
never authorized a measurement has no durable claim.

These local leases and write-ahead records prevent blind automatic
retry. They cannot establish exactly-once effects in an arbitrary host.
Application callbacks run outside SQLite write transactions. An external
ledger needs its own recovery plan. Replaying a saved result does not
deduct earlier charges from a new ledger. Each new attempt has its
own child account under the plan cap. A rejected concurrent attempt
has zero new charges, even when another caller has paid for work.
Consider child names private details of a ledger checkpoint.
