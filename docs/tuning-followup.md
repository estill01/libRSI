# Check a recommendation in use

The original [impact review](tuning-impact.md) answers whether a setting
cleared its independent tests at the registered prices. A later workload
can have different costs, answers and traffic. A follow-up measures what
the host would actually run on a new panel. It includes the cost of asking
for advice and compares that path with the incumbent and any registered
direct alternatives. It never searches again or changes deployment state.

Use `trial.prepare_followup` to inspect the plan. Call `check.run()` only
when the host authorizes all the new work. Pick **one** advisory path
and declare every relevant workload and control before running it.

## A complete local example

This example counts how many pages a reader fetches. The returned records
must still match the independent answer. During the original experiment
all requests fetch eight items. The fresh panel shows what happens when a
host can set the same page size directly.

```python
from typing import Literal
from librsi.autonomous import Budget, ImpactPolicy
from librsi.tuning import Case, prepare, verify_followup

reads = 0

def fetch(first, *, page: Literal[1, 4] = 1):
    global reads
    records = []
    reads = 0
    for start in range(first, first + 8, page):
        reads += 1
        records.extend(range(start, start + page))
    return records

def sample(start):
    return [Case(i, list(range(i, i + 8))) for i in range(start, start + 80, 10)]

trial = prepare(
    fetch, sample(0), qualification=sample(100),
    verification=sample(200),
    objective="minimize reads",
    measure=lambda value, case: {"reads": reads},
    impact=ImpactPolicy(uses=100, value_per_unit=1, compute_unit_cost=0.5),
)
original = trial.run()
assert original.config == {"page": 4}
check = trial.prepare_followup(
    sample(300), controls={"fixed": {"page": 4}},
    budget=Budget(evaluations=3, compute_units=24),
    retain_measurements=True,  # Allow later review of these synthetic examples.
)
assert check.plan["maximum_calls"] == 24
result = check.run()
assert result["costs"]["total"] == 36
assert not result["accepted"]
assert result["panels"]["all"]["baseline"]["projection"]["lower"] == 564
assert result["panels"]["all"]["fixed"]["projection"]["lower"] == -36
priced = check.account(extra_per_use_cost=0.1)
assert priced.report["worst"]["lower"] == -46
assert priced.choice_for(410) == {"page": 1}
assert trial.followup_record()["report"] == result
verify_followup(original.result, check.plan, result)
```

The earlier 48 calls cost 24 units. The later 24 cost another 12. A saved
six reads per use justifies those costs against the incumbent, but the
direct setting saves the same six reads and needs no investigation. The
later advisory handle therefore returns the incumbent. `trial.choice_for`
still describes the earlier investigation and `original` is unchanged.
For later advice, use the **priced handle** so the application honors
the later hold and the final calculation. The last ten units in this
example cover one tenth of a unit per future use.

## Plan the comparison

* Use a completed, qualified `Trial`. A rejected or held proposal cannot
  be reopened through a follow-up. A prior `ImpactPolicy` supplies the
  rates, volume, maximum loss and fixed controls. For an earlier trial
  without an impact policy, supply `impact=ImpactPolicy(...)` now. Its
  prices apply to the earlier reported usage as well as the new work.
* Pass a sequence of fresh `Case` objects or a mapping from panel names
  to such sequences. Supply an independently checked expected answer on
  **every** request. The same exact-reference and objective checks protect
  every measured method. A bad direct control also prevents acceptance.
* Include at most 4,096 requests. Each panel needs two or more independent
  groups. Keep related examples together. Reuse of any original case,
  project regression or group is refused. If the original trial used
  explicit groups, keep declaring them on every new case. Both `capture` and `prepare` with
  `group=` derive the group from the same input argument, including
  previously identified project test families.
  The [pilot](tuning-pilot.md) also excludes cases and groups across
  the entire pilot family. This applies if only the selected trial is
  reconstructed after restarting. Use fresh observations
  instead of frequency weights. The host establishes independence.
* The default `mode="each"` uses `trial.choice_for` for each request. With
  `mode="batch"` an independent group is a ready batch. The timed lookup
  includes constructing the input cases and calling `trial.choices_for`
  once per batch. There is no waiting time in this model. Submit whole
  batches to `check.choices_for` after a batch comparison. Each handle
  supports only the lookup mode it measured. Both modes also check
  whether registered direct function code or defaults changed. This
  check is inside the measured lookup interval.
* Use `controls=` to add fixed settings or trusted synchronous Python
  functions with the original inputs. Extra settings use the original
  function's controls even if the change was [conditional](tuning-route.md).
  Extra functions must be plain functions without a closure. They receive
  the request arguments alone. Give each comparison a distinct name.
  Do not repeat the baseline or specify the same direct path as both a
  setting and a function. Comparing a fixed setting with the cost of
  obtaining that setting through advice is valid. The host owns the
  implementations, dependencies, safety and permissions. An unseen call
  shape can fall back under the advised policy. Each additional direct
  control must accept every request it will receive.
* Review `plan` for group and case counts, settings, call limit, controls,
  prices, source and workload digests. `Budget.evaluations` counts paths.
  `compute_units` counts calls, including all repeats and one check of
  each project regression per path. The default allows this work with no
  model calls, tokens or external spend. The framework cannot meter
  undeclared resources inside a callback or interrupt one by force.

## Verify a single job setting

A long job might use one setting for all its work. For these jobs,
`mode="fixed"` checks the proposed setting directly, alongside the
baseline and any other controls. Use this only with a single parameterized
operation on a version the host can keep stable. Conditional routes,
function substitution and request overrides cannot be represented by
one fixed setting. A host that already has the identical direct option
cannot gain from running the same path twice. The planner raises `librsi.tuning.RedundantControl` (a `ValueError`)
before dispatch. Keep this decision separate from a missing or invalid
control. It means the host already has that setting as a direct option.

```python
# Start from a qualified trial with registered prices and new labeled cases.
check = trial.prepare_followup(fresh_cases, mode="fixed", retain_measurements=True)
later = check.run()                       # requires fresh host permission
priced = check.account(extra_cost=installation_and_monitoring)
setting = priced.fixed_setting()          # candidate or original fallback
print(priced.report["accepted"], setting)
```

The framework checks source freshness and cancellation during the trial
and again when handing over the value. A fixed job does not call a policy
to look up a setting for each request. Its v2 plan and result require
zero measured lookups, zero lookup time and exactly the proposed setting
for every candidate measurement. The existing per-request and batch
formats retain their v1 checks. A job using live lookups should keep
using the appropriate earlier mode.

Receiving a value confers no deployment permission. A setting copied
outside the handle cannot be withdrawn by the library. The host must
enforce its own revision, permission, monitoring and rollback checks
before and during use. Recheck or revert if the job changes. Include
installation costs once and ongoing charges separately. Use the same
time accounting as for any other measured path.

Try the [shipping job](../examples/freight_job.py) from an installed checkout.
The example uses fresh synthetic invoices and an independent SQL answer for
each case. Select the comparison that matches what your application knows.

```sh
python -I examples/freight_job.py --control baseline  # only the incumbent
python -I examples/freight_job.py --control setting   # direct setting already available
python -I examples/freight_job.py --control function  # separate implementation
```

The three commands authorize separate trials. Keep every known alternative
in a real review. A hold at an earlier stage can preclude the comparison.

## Read the later evidence

Every group faces every path. A deterministic rotation varies the starting
path by group and repeat. The original trial's repeat count applies. For
elapsed time the score includes lookup and application execution. The
batch lookup cost is divided across its members, assigning remainder
nanoseconds in order. This estimates throughput per request. Measure
latency, queuing and total system behavior separately. Custom scores such
as reads keep their own units. Include any omitted operating costs in
the registered per-use price.

The check repeats the original hard constraints and independent-group
comparisons, including the request mix, multiplicity adjustment and worst
individual loss. A use prices one group's mean workload. Project tests
can veto a path and never supply a sample. All panels and all controls
must pass. The result preserves reasons and the per-comparison break-even
estimates. Its active setting remains the incumbent.

`costs.prior` includes the original charge and any `extra_cost` such as
implementation or monitoring setup. When the study used a [pilot](tuning-pilot.md#follow-the-cost-into-the-final-decision),
this includes the measured work on every sampled component. The
`pilot_plan` and `pilot_decision` digests connect a follow-up plan to
the sampling record. Exclude those charges from any manual setup cost.
Optional `host_seconds` includes the pilot and main trial at a positive
clock price. Only the excess over both recorded durations is added. `costs.additional` counts the follow-up investigation
through measurement. A setup charge applies once. Original unpriced runs
have only their recorded usage, which can have rounded counters. No price
can restore unreported costs. Charge the total once against each possible
future, without adding projected gains across panels.

## Include the whole cost before using advice

Call `priced = check.account()` after `result = check.run()`. This reads
the completed result and performs no more work on application inputs.
It works with or without retained measurements. Use `priced.choice_for`,
`priced.choices_for` or `priced.fixed_setting()` for the measured path.
These keep the incumbent after a hold and honor source checks and cancellation.

* At a positive clock price the handle includes the time for the original
  `prepare_followup` and its first successful `run` on this handle.
  Time between those calls, such as waiting for permission, is excluded.
  A repeat call cannot replace the original time with a shorter replay.
  The timer covers planning and execution through the final source check.
  Extra review, integration and monitoring remain the host's responsibility.
* To cover a wider interval use
  `check.account(followup_seconds=seconds, extra_cost=additional_bill)`.
  Supply the **entire later duration** including measurement. Only the
  excess above its billed seconds is added. It cannot be shorter than
  the locally observed time. Exclude time already charged for preparing
  new data or any earlier study. `host_seconds` at planning refers to
  the earlier study only. When the clock is unpriced, omit `followup_seconds`.
* Use `extra_cost` for new one-time work in the same units, and
  `extra_per_use_cost` for new recurring work. For example, when the score
  counts reads, a separate operating cost for resolving advice can be
  material. For elapsed time, avoid charging the timed lookup again.
  Each call starts from the original receipt. Supply all extras together.
* Inspect `priced.report` for the full upfront cost, each original and
  adjusted projection, the lowest margin, the first whole use count
  above the required margin, the original report root and any additional
  holds. A favorable projection cannot clear an earlier veto. No result
  changes the original investigation, persists these price assumptions
  to the journal or grants adoption authority.

Save `priced.report.to_dict()` alongside a trusted copy of the observations
if you need to reproduce the decision. With a positive clock price a
handle reopened from a journal requires the original inclusive
`followup_seconds`. A saved receipt alone does not measure planning or
post-processing. See the [measured application result](https://github.com/estill01/libRSI/blob/main/docs/implementation/audit/routing/serving-results.md)
where this distinction affected a comparison.

## Review without calling the application

Decide whether the reviewer can receive measurements **before** starting.
When the host authorizes `retain_measurements=True`, save three JSON
values and keep the report root separately in a trusted log.

```python
import json
from librsi.autonomous import Result
from librsi.tuning import account_followup

trusted = result["root"]  # In use, retain this outside the exported document.
bundle = json.dumps([original.result.to_dict(), check.plan.to_dict(), result.to_dict()])
source, plan, report = json.loads(bundle)
prior = Result.from_dict(source)
verify_followup(prior, plan, report, expected_root=trusted)
account = account_followup(
    prior, plan, report, expected_root=trusted,
    followup_seconds=priced.report["followup_seconds"],
    extra_per_use_cost=0.1,
)
assert account == priced.report
```

`verify_followup` returns `None` on success. It reconstructs the protected split,
checks the comparison family and recomputes the original and new charges,
effects and final decision. It raises `ValueError` if verification fails,
including when measurements are absent. It can validate a hold. Keep the
separate root to detect replacement of an entire, internally consistent
record. Neither a matching root nor arithmetic checks can establish that
the host supplied correct answers, correct times or independent cases.

## Privacy, cancellation and recovery

Inputs and expected answers stay in memory. Receipts retain commitments,
setting counts, grouped effects, prices and aggregate measurements. Treat
even those summaries as sensitive. `retain_measurements=True` additionally
keeps the per-request objective measurements for every path. A custom
metric can reveal private values. Use this only where authorized.

Calling `check.cancel()` or `trial.cancel()` stops later dispatch at the
next check. An in-flight callback must return. An unsuccessful attempt
retains its charges and does not authorize another attempt. View
`trial.followup_record()` even after cancellation.

Without a profile the one-shot rule applies to the current trial object.
With a persistent profile, a single SQLite transaction records the plan
and reserves every case and group before dispatch. Reopen the original
trial and call `run()` with the same request to recover its original result.
Then inspect `followup_record()`. An identical follow-up plan can return a
completed receipt without another application call. Aborted or pending work
cannot be retried as new evidence. A hard exit may leave only a pending
plan and its upper bound. Reconcile actual spending with the host.

These guarantees assume a trusted intact local profile and unchanged host
implementations. Manual deletion, restoring an older database or changing
the case key can invalidate continuity. Preserve external copies of trusted
roots for independent review. To monitor an actually adopted revision, use
the native [lifecycle interface](autonomous.md) with its separate authority.
