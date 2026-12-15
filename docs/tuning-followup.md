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
assert check.choice_for(410) == {"page": 1}
assert trial.followup_record()["report"] == result
verify_followup(original.result, check.plan, result)
```

The earlier 48 calls cost 24 units. The later 24 cost another 12. A saved
six reads per use justifies those costs against the incumbent, but the
direct setting saves the same six reads and needs no investigation. The
later advisory handle therefore returns the incumbent. `trial.choice_for`
still describes the earlier investigation and `original` is unchanged.
When using a follow-up, consult the **follow-up handle** for advice.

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
  explicit groups, keep declaring them on every new case. A capture with
  `group=` derives the group from the same argument. Use fresh observations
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
implementation or monitoring setup. Optional `host_seconds` is inclusive
of the earlier measured duration at a positive clock price. Only the
excess is added. `costs.additional` counts the follow-up investigation
through measurement. A setup charge applies once. Original unpriced runs
have only their recorded usage, which can have rounded counters. No price
can restore unreported costs. Charge the total once against each possible
future, without adding projected gains across panels.

## Review without calling the application

Decide whether the reviewer can receive measurements **before** starting.
When the host authorizes `retain_measurements=True`, save three JSON
values and keep the report root separately in a trusted log.

```python
import json
from librsi.autonomous import Result

trusted = result["root"]  # In use, retain this outside the exported document.
bundle = json.dumps([original.result.to_dict(), check.plan.to_dict(), result.to_dict()])
source, plan, report = json.loads(bundle)
verify_followup(Result.from_dict(source), plan, report, expected_root=trusted)
```

The check returns `None` on success. It reconstructs the protected split,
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
