# Reading the installed checks

The [follow-up record](evidence/focused-267148e.json) is one focused selection on
[the candidate pair](build.md). CPython 3.12.14 on Linux x86-64 ran the wheel
outside the checkout with pytest 9.2.0 and Node.js 24.22.3. The 25 named functions
expanded to **39 exact cases**. All had passing setup, call and teardown phases and
no expected failures. No CI job or complete suite is implied.

In the [graph](graph.html#T-08), open **Installed** next to a named check. The
**Installed case recorded** filter selects criteria citing at least one of those
functions. The [CLI](plan.py) also accepts `--observed T-08`. It returns the exact
case names, observation SHA-256, build and any recorded inputs that now differ.
An empty case map means no matching observation in this selection. Earlier
[JUnit reports](historical-cases.md) and [static source locations](assertion_sites.py)
answer different questions. A given assertion may be in a branch a run did not reach.

## Attempts retained

Revision | Outcome | Reason
--- | --- | ---
[3c15577](evidence/rejected-3c15577.json.gz) | Exit 3, 32 collected, none run | The expected parameter count omitted one storage variant. The replacement selector verifies exact parameter names as well as counts.
[96cf014](evidence/rejected-96cf014.json.gz) | Exit 1, 31 passed, one failed | The JavaScript operation test reads a wire example from the public guide. The isolated copy omitted the guide.
[22ee979](evidence/focused-22ee979.json) | Exit 0, 32 passed | The guide and the other test inputs were copied from the reviewed export and included in the input hashes.
[267148e](evidence/focused-267148e.json) | Exit 0, 39 passed | A new build adds five functions for session retry, cancellation, write-ahead logging, crash recovery and offline restoration. The earlier 32 cases were remeasured.

The rejected files contain the unmodified JSON compressed with gzip. No cases
are carried over. Each attempt used a separately built wheel. The final
record checks 411 input hashes, records all 124 installed distributions and
checks the origins of 287 imported package modules. The test runner hashes
the Git archive and the wheel before testing. It admits only the pinned result
for the graph. This supports repeatability within the stated trust boundary.
It cannot attest to an unobserved host, OS state or a future checkout.

## Repeat only this selection

Use the private temporary export from [the two-build instructions](build.md).
Start from a trusted source and use an absolute directory outside the checkout.
The commands require a populated local uv cache, the exact Python minor and Node
on PATH. Choose a new output name for each attempt. The worker disables external
pytest plugins and adds only the copied fixtures to the isolated interpreter.

~~~sh
export UV_PROJECT_ENVIRONMENT="$candidate/consumer"
(
  cd "$candidate/src"
  uv sync --offline --frozen --no-build --no-install-project --extra dev --python 3.12.14
)
P="$UV_PROJECT_ENVIRONMENT/bin/python"
uv pip install --python "$P" --offline --no-deps "$candidate"/dist/*.whl
uv pip check --python "$P" --offline
(
  cd "$candidate/src"
  "$P" -IB docs/implementation/audit/observe.py --source "$candidate/source.tar" \
    --revision "$(cat "$candidate/head")" --wheel "$candidate"/dist/*.whl \
    --output "$candidate/focused.json"
)
~~~

A replay will have a new timestamp and durations. Review the new record separately.
Do not overwrite the input used by the historical graph.

## Transfer follow-up

The [second selection](transfer-selection.json) fixes one cited function per T-01
through T-20. All **20** passed in a separate isolated run using the same build,
interpreter and dependencies. The [receipt](evidence/transfer-checks-267148e.json)
contains 397 input hashes, the phases, 124 distributions and a count of 263
imported package modules checked against the installed copy. These functions are
disjoint from the original 25. Each Installed link points to the matching record.

On the first attempt 19 passed. The independent reader in the T-14 comparison
needed a reference file for a byte comparison. Fixture verification then stopped
the runner before it could write a receipt. No results from that attempt enter
the graph. The [revised runner](transfer_observe.py) copies that one reference
file from the export and excludes the source directory from the import path.
Run this command from the review checkout using the consumer prepared above.

~~~sh
"$P" -IB docs/implementation/audit/transfer_observe.py \
  --source "$candidate/source.tar" --wheel "$candidate"/dist/*.whl \
  --output "$candidate/transfer-checks.json"
~~~

Some checks examine existing measurements. In particular the T-12 function
checks a retained installation record. For fresh end-to-end execution see
[the separate consumer checks](installation-notes.md). T-13 through T-15 test
refusals, wire behavior and treatment of harm. Their field requirements remain
open until independent observations and review are available.

## Ranking and cost follow-up on c5d2660

Use the [new pair](build-current.md). From a clean export with a populated
cache and the same tooling, prepare a separate development consumer outside
the source tree. Run the observer from the review checkout.

~~~sh
export UV_PROJECT_ENVIRONMENT="$candidate/dev"
(
  cd "$candidate/src"
  uv sync --offline --frozen --no-build --no-install-project --extra dev --python 3.12.14
)
P="$UV_PROJECT_ENVIRONMENT/bin/python"
uv pip install --python "$P" --offline --no-deps "$candidate"/dist/*.whl
uv pip check --offline --python "$P"
"$P" -IB docs/implementation/audit/ranking_observe.py --source "$candidate/source.tar" \
  --wheel "$candidate"/dist/*.whl --output "$candidate/ranking.json"
~~~

The [exact selection](ranking-selection.json) comprises 21 functions and
27 parameter variants for independent group weighting, a large-count tie,
restart, missing measurements, hard constraints, demand shifts and the cost
of cheaper direct alternatives. [All 27 passed](evidence/ranking-c5d2660.json)
on CPython 3.12.14. The observer checked 366 installed package members,
eight test inputs, 227 imported module paths and the package environment.
The temporary workspace contains only the selected tests and fixtures.
The earlier two reports apply to `267148e`. The graph's wheel filters
and `execution.py --id EVA-011` separate these observations.
See [the application evaluation](application-results.md) for the additional
price checks on three base installations.

## Routing, field collection and search on deea5f9

Repeat the development consumer preparation above for [this pair](build-routing.md).
Use the [selection](routing-selection.json) from the review checkout.

~~~sh
a=docs/implementation/audit
"$P" -IB "$a/wheel_checks.py" "$candidate" "$a/routing-selection.json" "$candidate/installed.json"
~~~

The [receipt](evidence/installed-deea5f9.json) contains 26 passing cases
from 22 functions. The observer required all 371 package members, checked
the origins of 250 imported modules and recorded every fixture hash. The
observations cover interrupted parallel search with large counts, history
reuse, service calls, setting-specific project tests, conditional decisions,
batch interruption and per-family study collection. All 26 ran with CPython
3.12.14 on Linux. The host simulation distinguishes a withdrawn authorization
from cancellation and checks that the first observed loss survives both.

The [graph](graph.html#T-13) offers separate filters for each build.
Each is a selection, with the case count, timestamp and identity of the
tested distribution available even if the current source has changed.

## Follow-up and cost checks on bab6fae

Follow the [installed procedure](build-followup.md) for this candidate.
The [30 exact variants](followup-selection.json) are a separate selection
from 23 functions. All 30 passed, including the process-exit check,
parent and local cancellation, an interrupted application call, later
grouped validation, ordinary fallback on unsupported arguments, exact
large-count comparisons, distinct typed settings and a checkpoint bound
to the two-probe strategy. A verifier replayed both held and favorable
outcomes without an application call.

The [observation](evidence/installed-bab6fae.json) pins the runner, wheel,
archive, selection and tested bytes. The older routing receipt binds
the [previous collector](https://github.com/estill01/libRSI/blob/9c76cb14971ddc149f5cbe497f474a66e88f24d1/docs/implementation/audit/wheel_checks.py).
The current runner uses an explicit inventory of reviewed builds.
A successful observation requires the same concrete cases in order
and a passing setup, call and teardown for each.

## Inclusive cost checks on 3239f26

The [13 cases](price-selection.json) from ten functions checked strict
repayment thresholds, earlier holds, invalid prices, journal recovery,
replay with a trusted digest and host time with a pause for approval.
The [receipt](evidence/installed-3239f26.json) records a pass on each case.
[Build and replay instructions](build-accounting.md) also cover the separate
measurements of compatibility across three interpreter versions. These
replays do not count towards the 155 cases through these first six selections.

## Budget and recovery checks on eabcdef

The [initial attempt](evidence/rejected-eabcdef.json.gz) exited 4 during
collection. The isolated directory lacked the imported calibration helper
in `tests/test_calibrated_evaluation.py`. It ran zero cases. The corrected
[fixture list](authority-selection.json) adds just that file to the
[original selection](https://github.com/estill01/libRSI/blob/eabcdef439f733fcb7e424c4932bfd2c517e53c9/docs/implementation/audit/authority-selection.json).
The same wheel and 38 explicit case arguments were used a second time.
[All passed](evidence/installed-eabcdef.json) on Linux CPython 3.12.14.
They cover 35 functions across 18 files. The observer identified 413
inputs, 124 distributions and 248 imported libRSI modules.

This brings the seven disjoint selections to 193 cases from 156
functions across six wheels. Use [the separate upgrade procedure](build-readiness.md)
to check two interrupted applications on disk. These come in addition
to the test selections and are not a measure of field reliability.

## Pilot checks on 61d6206

The [selection](pilot-selection.json) ran 20 cases from 18 functions on
the [pilot wheel](build-pilot.md). All passed. The [record](evidence/installed-61d6206.json)
covers 390 inputs, 124 distributions and 244 imported libRSI modules.
One group of cases checks how a pilot uses the work allowance. Another
checks interrupted dispatch, reopening, corrupted evidence and single-use
reservations. The selection still missed combinations of profile changes,
unequal group sizes and alternatives with different defaults.

Across the first eight selections, 174 distinct functions account for
213 cases on seven wheels. Each record stays attached to its original
revision.

## Two incomplete comparisons on 54fa99a

The [wheel](evidence/build-54fa99a.json) built reproducibly and passed
the [separate pilot upgrade exercise](evidence/pilot-upgrade-54fa99a.json).
Its [installed selection](precheck-selection.json) **failed**. The
[original receipt](evidence/rejected-54fa99a.json.gz) retains all 37
cases, including both failed call phases. Its uncompressed SHA-256 is
`ada640bda942291d37518782920ace234d161df9253d604d1fbd01495e49e624`.
The [pytest output](evidence/failed-54fa99a.txt) ends before the collector
rejected the run. No passes from this attempt count towards the graph.

Both checks required a real timed challenger to reach the final panel.
An investigation returned an incomplete timing sample, which cannot set
a later cost floor. A different batch stopped at 12 calls of a possible
16. Either behavior is legitimate when development fails. The assertions
did not distinguish an early refusal from a missing charge.

For the next [selection](consumer-selection.json) the dispatch and ledger
clocks stay real. Only the local operation durations for these accounting
tests are controlled. The original cases still require all 16 calls.
An additional regression requires a slower alternative to spend 12 and
leave both qualification groups untouched. All original names are
retained. Real host timing evidence is reported independently in the
[shipping studies](freight/fixed-results.md).

## Consumer checks on 2eea04e

All [38 cases](consumer-selection.json) passed from the
[corrected build](build-consumer.md). The [receipt](evidence/installed-2eea04e.json)
includes every name from the rejected attempt plus one refusal before
qualification. Of the 437 source, installed and fixture hashes in the
receipt only the two test modules that had failed differ from that
attempt. All package inputs match.

The nine accepted selections contain 251 cases from 211 distinct test
functions on eight wheels. The graph reports the build associated with
each exact run. A case counts only on its own build. Use the [execution
trace](executions.md) to identify missing or changed evidence.
