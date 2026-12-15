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
illustrative. The [earlier database experiment](implementation/audit/runtime-results.md)
shows why measured work alone can give a poor ranking.

## Check the boundaries

- Register one to 32 in-memory [trials](tuning.md), with one fixed,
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
  Choose the family before viewing results.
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
- The lower bound times `value_per_unit` supplies the per-use estimate.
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
  for a later confirmation on the same trial is rejected.
- Keep `pilot.plan.to_dict()` and `decision.report.to_dict()` locally.
  They include settings, group numbers, paired metrics and hashes. Store
  the original decision root independently. `verify_pilot(plan, report,
  expected_root=root)` recomputes completed or held decisions without
  calling your application. It cannot authenticate the original readings.
  The in-memory API cannot detect a host that constructs an unrelated
  trial from previously seen data.

The screened net estimates whether to investigate. Actual repayment
requires later independent evidence and the actual cost of **both**
pilot and trial. Account for pilot work once, for example as a setup
cost in matching units, or as `extra_cost` in a later follow-up that
has not charged it yet. A failed main trial leaves the fallback in place
and does not start another trial.
