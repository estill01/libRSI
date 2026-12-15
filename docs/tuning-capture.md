# Capture one local replay window

Use `capture` when a trusted synchronous Python function already receives
representative calls and it is safe to run those inputs again. Only calls
through the returned wrapper are observed. No global hook is installed.
Calling the original function bypasses this wrapper. For a project-bound
function, a separate [`window.collect(workload)` call](tuning-scout.md)
can observe original calls during one approved workload using CPython's
monitoring API.

**Authorize data collection first.** The wrapper keeps copies of complete
inputs and successful answers in process memory. Do not wrap calls carrying
credentials, personal data or other information that you lack permission
to retain and replay. Choose a short window and a stable public operation
name. For aggregate timing alone, use [Activity](activity.md).

## Collect, inspect, then authorize replay

This example compares two ways to select a maximum from a nonempty list
of integers. The caller supplies each original input once. The wrapper
keeps the existing function's result as the expected answer.

```python
from typing import Literal

from librsi.tuning import capture


def highest(values, *, method: Literal["sort", "scan"] = "sort"):
    return sorted(values)[-1] if method == "sort" else max(values)


observed = capture(highest, capacity=6, max_bytes=64 * 1024)
for n in (24, 31, 48, 52, 67, 79):
    answer = observed(list(range(n, 0, -1)))
    assert answer == n

window = observed.summary()
assert window["accepted"] == 6 and window["dropped"] == 0
trial = observed.prepare()
print(trial.plan["maximum_calls"], trial.plan["budget"])
```

Here the six ordinary calls fill the window. Planning calls neither the
function nor a scorer. Review the proposed cost. Only the following call
authorizes additional work.

```python
recommendation = trial.run()
print(recommendation.config, recommendation.result.resource_usage)
```

The default timing comparison permits up to 36 **additional** function
calls. Both settings run three times on each of four development inputs,
then the baseline and finalist run three times on each of two held-out
inputs. A missing recommendation means keep the baseline. Tiny timing
differences depend on host and workload. Nothing is deployed or trained.

## Choose the evidence

Replay checks compatibility with previously observed behavior. It can
preserve a bug. Every answer must match on every repeat, including the
result type. A custom scorer receives a separate copy of the case and
cannot remove this check. For a single positional argument use
`case.value`. For any call use `args, kwargs = case.arguments()`.

Named keyword-only `Literal` defaults provide an automatic finite menu.
For other supported arguments, supply a space at collection time, for
example `capture(highest, space={"method": ["sort", "scan"]})`. Calls that
explicitly set a tuning argument, even to its default, are forwarded and
excluded. Keep operational permissions outside the menu. With an inspected
`project=Project.inspect(directory)`, the wrapper verifies the registered
function and uses its inspected component name. Literal project tests
remain separate regression checks.

For an operation with no adjustable arguments, give the wrapper approved
substitutes, such as `capture(fetch, alternatives={"batch": fetch_in_bulk})`.
Collect normal calls on `fetch`. The comparison uses `method` to identify
the implementation. Any real input called `method` keeps its original role.
Do not pass a parameter space at the same time. To find candidate functions
using your own tests, see [matching local examples](tuning-scout.md#find-another-implementation-without-adding-any-settings).

Pass `group="account"` when an argument named `account` identifies related
requests. Group values must be normalized nonempty strings or integers.
An integer and its decimal text identify the same family. By default each
distinct input is its own family. The first appearance of each family
sets the order. The last third of families, at least two, are held out.
Collect at least four distinct families. Correlated calls, short windows,
early cutoffs and dropped cases can bias this sample. The split alone
cannot establish independence or representativeness.

The same rule applies to tests in an inspected project and to every
later panel. An observation from the same account as an existing test
cannot be fresh evidence, even if its other arguments differ. If this
happens, collect a new window on independent accounts. The direct
[`prepare` interface](tuning.md) accepts the same `group` argument.

For independent confirmation, provide fresh host answers and an
`ImpactPolicy` **before** replay. This separate example uses the same
function as above and six new calls. The prices are illustrative.

```python
from librsi.autonomous import ImpactPolicy
from librsi.tuning import Case

next_window = capture(highest, capacity=6)
for n in (11, 13, 15, 17, 19, 21):
    next_window(list(range(n)))

policy = ImpactPolicy(uses=1000, value_per_unit=1e-9, compute_unit_cost=1e-6)
verified_trial = next_window.prepare(
    verification=[Case([2, 9, 4], 9), Case([-3, -7, -2], -2)],
    impact=policy,
)
assert verified_trial.plan["maximum_calls"] == 48
```

Only a qualified winner reaches verification. A failure there withholds
the recommendation. You can supply a mapping from panel names to case
sequences. Every panel needs fresh, disjoint groups. A declared grouping
argument also determines verification groups. Keep these inputs out of
prior calls, tuning, prompts and development. Each new window is local
and has no history of earlier windows.

## Check the request mix

Each distinct retained input supplies one replay example. The window also
counts how often that input returned the same answer before the cutoff.
Check `trial.plan["request_mix"]` for each split's request count, distinct
inputs, duplicates and largest frequency. `trial.plan["capture_omissions"]`
lists nonzero exclusions. For example, 32 calls for one key and one each for
seven other keys supply eight examples, 39 requests and 31 duplicates.
If the repeated key gets slower, its effect on total work can outweigh the
other seven improvements.

The usual comparison weights independent groups equally. In addition,
libRSI multiplies each case's paired difference by its frequency, sums those
changes and divides by the number of requests. This second calculation can
veto the candidate. A worse development mean on any objective removes
credit and eligibility. On fresh data the primary mean must meet the
minimum effect and the other means may not regress. See `request_mix` in
each experiment, in the qualification comparison and in each paid
verification comparison. The original confidence limits still concern
independent groups. A frequency count supplies no extra degrees of freedom.

These counts describe admitted calls up to the cutoff. They cannot account
for skipped traffic, changing demand, caches warming over a sequence, or a
response that depends on a previous call. Use separate fresh workload tests
for such behavior. The projected net value in an impact review still uses
the defined **group** as one use.

## Inspect omissions and ownership

* `summary()` reports counts, state and retained payload bytes. Its `groups`
  count includes only distinct retained groups with completed examples and
  returns to zero on disposal or handoff. It contains
  no inputs, answers, family labels or exception messages. `observed.activity`
  records durations and failures of admitted calls, including duplicates.
  To compare several operations, pass a shared `activity=Activity()`, use
  distinct names, then call `select(meter, trials)`.
* Capacity defaults to 32 unique examples and may range from 4 to 4,096.
  The payload quota defaults to 1 MiB and can reach 8 MiB. It sums the
  sizes of built-in values and containers using `sys.getsizeof`, including
  pending inputs. Bookkeeping, temporary copies, host memory and later
  trial storage are outside this quota. The combined study, including
  verification, also has the [native limits](tuning.md).
* Inputs are copied before dispatch and answers before returning them.
  Use finite built-in numbers, booleans, strings, bytes, `None`, lists,
  tuples and dictionaries with plain string or bounded integer keys
  (up to 1,024 bits). A local dictionary can use both kinds at once.
  No conversion to JSON text occurs. Deep structures,
  cycles, repeated container references and arbitrary objects are
  unsupported. The wrapper calls no object copy or serialization hooks.
* `duplicates` increase frequency only when replaying one call represents
  both. A list and a tuple of the same items, dictionaries with different
  insertion order or numerically equal values of different types share
  an exposure, yet a substitute might treat them differently. So can
  `0.0` and `-0.0`. The window enters `conflict` and discards the
  examples even when the incumbent answers agree. Collect a new window
  behind a common input adapter when that normalization is appropriate.
* If all functions have matching signatures, position and keyword spellings
  that bind identically can count as duplicates. With differing signatures
  the same exposure must also have the same original argument form. This
  protects against applying a substitute's different default.
* Contradictory answers or changed code or defaults invalidate the window.
  Changing key order or the sign of zero in a repeated answer also counts
  as a contradiction. Automatic collection excludes an explicit `-0.0`
  setting when the approved default is `0.0`.
  `after_capacity` counts later
  calls beyond the cutoff. They still run normally. Overlapping duplicate
  inputs and requests arriving while all slots are reserved count as
  `overlap`. Concurrent distinct inputs retain admission order even if
  they finish in a different order.
* `unsupported`, `too_large`, `failed`, `overlap` and `activity_dropped`
  contribute to `dropped`. A host exception propagates unchanged. No
  failed example is retained. If any omissions occurred, collect a new
  window or review the omissions and explicitly use
  `prepare(allow_partial=True)`. This cannot override stale code,
  conflicting inputs or answers, or the required independent groups.
* Wait for admitted calls to finish before preparing. An invalid goal,
  missing scorer, mismatched scorer signature or unpaired impact policy
  and verification inputs can be corrected before handoff. Use `cancel()`
  to discard the examples if you decide to stop. Once native planning
  begins, the handoff consumes the window, even if planning fails or
  reports insufficient budget. Before handoff, `observed.cancel()` clears
  stored examples and ignores late completions. It cannot stop host code.
  After handoff use `trial.cancel()` and release references to the trial.
  Cancellation stops further dispatch. Python provides no secure memory
  erasure. Further wrapper calls still invoke the original function.

Use pure deterministic functions with stable defaults and dependencies.
The wrapper cannot detect every closure, global or external change. The
native study uses a temporary local profile and keyed case identities.
Names, options, metrics and policy metadata may still be sensitive.
Trusted functions and scorers run with the host's permissions and see
the values they process. Keep their side effects and logs under control.
