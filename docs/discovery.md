# Reusable discoveries

`librsi.discovery.DiscoveryLibrary` wraps a native `KnowledgeStore`. Each
observation records the versioned procedure, family, run, signed gain,
provenance, limitations and intended operating conditions. The same
representation works for an implementation, selector, evaluator or protocol.
A positive gain means the measured outcome improved. Pass `None` for an open
hypothesis and use a short `failure` code for negative results.

## Measure transfer on new cases

This example learns a useful multiplier in one family and tests it in a
different family. Its deterministic evaluator returns higher utility for a
smaller error. Each case costs two evaluations on the shared ledger.

```python
from tempfile import TemporaryDirectory
from pathlib import Path

from librsi.discovery import DiscoveryLibrary
from librsi.resources import Budget, Ledger

with TemporaryDirectory() as directory, DiscoveryLibrary(
    Path(directory) / "knowledge.sqlite", context="lab"
) as library:
    first = library.record(
        kind="algorithm",
        family="scaling",
        procedure={"multiplier": 2},
        features={"input": "scalar"},
        requirements={"input": "scalar"},
        dependencies={"scorer": "absolute-error-v1"},
        run_id="first-study",
        gain=1.5,
        limitations=("Measured on positive inputs",),
        share_with=("review",),
    )
    candidates = library.recommend(
        kind="algorithm",
        family="conversion",
        features={"input": "scalar"},
        dependencies={"scorer": "absolute-error-v1"},
    )
    assert candidates == (first,)
    result = library.test_transfer(
        first,
        family="conversion",
        run_id="held-out-1",
        baseline={"multiplier": 1},
        features={"input": "scalar"},
        cases=({"x": 5, "y": 10}, {"x": 7, "y": 14}),
        evaluate=lambda p, c: -abs(p["multiplier"] * c["x"] - c["y"]),
        ledger=Ledger(Budget(evaluations=4)),
    )
    assert result.gain == 6 and result.uncertainty == 1
    assert library.consolidate()[0].families == ("conversion", "scaling")
    package = library.export([first.root], destination="review")

with DiscoveryLibrary(context="review") as reviewer:
    received, = reviewer.import_bundle(package, trusted_source="lab")
    assert received.root == first.root
```

The transfer test counterbalances arm order, stores paired results with
case digests and reports the mean utility difference with its standard error.
Before charging, `test_transfer` checks each case against its batch and
the procedure's local measurements, including withdrawn attempts. It checks
the whole case, a declared `case_id`, `task_id` or `id`, and the payload
without cosmetic identifiers. Older measurements can establish only a
whole-case match. A failed callback leaves no completed measurement and
can be retried. Work already performed remains charged.

For external experiments, `replicate` accepts a gain, uncertainty, cost and
typed evidence references. It follows supporting evidence through visible
discoveries and rejects reuse of a source or peer's observations. An exact
retry of a recorded replication is idempotent. For a descriptive comparison
on the original sample, use `record` and cite the prior measurement in
`evidence` so consolidation can identify the overlap.

For host measurements, store a native `Observation` with the library's
context in `value["context"]` and cite its inputs in `source_refs`. For
example, two scores derived from one survey should each cite the same
survey reference. The library follows these links through the observations
visible in the same store query. Consolidation counts the shared survey
once, replication rejects reuse, and withdrawing the survey also excludes
both scores' dependent discoveries. A scoped observation marked `valid=False`
also disqualifies its dependents. Its inputs still count as previously used
when checking replication. Use `lineage` for provenance such as an earlier
procedure that inspired an independent measurement.

The lookup stops at missing, filtered, unscoped and foreign observations.
Only the exact typed reference can establish overlap there. Distinct opaque
references alone cannot establish independence. A grant exports the cited
discovery with its original references. It never adds local measurement
payloads or the references found by following them.

For native SQLite stores, `replicate` and `test_transfer` reserve the
context and procedure from the independence check through publication.
A competing attempt raises `RuntimeError` before any evaluations. Try again
after the owner exits to check the newly recorded evidence. Other procedures
and contexts can still write during a callback. In-memory stores coordinate
callers sharing that store. File-backed stores keep one empty
`.librsi-<digest>.owner` SQLite lock file beside the database per used scope.
Keep these files in place while writers are active. Use a local filesystem
with SQLite locking and a single database path or symlinks to it.

An exception or process exit releases the lock. After a crash, reconcile
any unrecorded external work before retrying. The lock cannot provide
exactly-once billing. Hosts using custom stores, importing records or
writing directly must coordinate concurrent updates themselves. Hosts
also own fresh sampling and evaluator versioning. Check independence when
studies share related inputs, when imports omit underlying measurements,
or when a run supplies no typed evidence. A new identifier alone cannot
establish independence.

## Inspect history and apply limits

- `history()` includes negative and uncertain findings. `get(root)` resolves
  an exact visible discovery. `retrieve` ranks applicable entries by family,
  matching feature values, query term overlap and nested program structure.
  Supply a `semantic_similarity(query, description)` function for a domain
  vocabulary or embedding model.
- `recommend` withholds nonpositive results, failures, gains no greater than
  their reported uncertainty and records with unmet requirements or stale
  dependencies. The latest local measurement of the same procedure in the
  requested family takes precedence over a successful transfer from elsewhere.
  A recommendation remains a search proposal. Independent qualification and
  activation authority come from the normal application workflow.
- `consolidate()` groups matching procedure identities, dependencies and
  requirements. It reports common features of successful runs, recurring
  failure counts, unresolved alternatives and sample statistics in the
  supplied gain units. Within each group the first observation claims its
  run and supporting inputs. A later row sharing any of them appears in
  `overlapping` and contributes no gain or failure count. Its other inputs
  also remain claimed. Only pool comparable utility scales.
- `invalidate(entry_or_evidence_ref, reason=...)` excludes supporting evidence
  and every dependent conclusion in the current context. A fresh independent
  replication records its parent as lineage and can establish new evidence.
  Inspect the original history with `history(include_invalid=True)`.

## Consolidation during autonomous transfer

When [autonomous search](autonomous.md) considers a configuration for
transfer, it checks the visible records from completed investigations of
that donor target. Each investigation must cite its discovery and pin a
revision in the target's lifecycle history. The records must agree on
procedure, family, requirements and dependency versions. One configuration
gets at most one transfer trial. An earlier failure, unresolved result or
overlapping evidence in the group withholds the proposal, even when the
latest gain is positive. The recipient's own contrary measurements also
block reuse. Outcomes on unrelated targets stay outside the group.

For example, suppose the same donor rejected a configuration once and then
qualified it twice. Search withholds that transfer and records a reason in
`result.remaining_uncertainties`. If the earlier measurement is independently
shown to be invalid, its owner can record an invalidation with a reason. The
next search can then consider the two remaining observations as a single
proposal. The transfer trial's `forecast["consolidation"]` contains the record
count and a digest of the ordered source roots. Its reward comes only from
the recipient's measured outcome.

This check preserves the original records, configuration, ranking and
independent qualification requirements. Ordinary search may still discover
the same configuration locally. A changed source group stops a pending
transfer at the next evidence check, including on restart. Invalidation
and publication use separate databases. A measurement already in progress
can still consume budget. Completed results and earlier journals retain
their original forecasts.

When automatic adoption is authorized, a new investigation records the
verified native result's digest before publication. Recovery checks that
the publication followed the original target revision and matches both
the pass ID and that digest. If a different configuration won, a withdrawn
transfer source can still identify the parent of the recipient's original
measurement. Recording that lineage leaves the withdrawal in force.

## Share a procedure deliberately

Export only from the owning context and only to named recipients in
`share_with`. An imported procedure cannot be forwarded by the recipient.
The payload includes its full procedure, features, limitations and provenance
references. Keep private case data out of these fields. The receiver checks
the source, destination, grant and canonical bytes of every entry before
storing a batch of local receipts.

The caller must authenticate the source over a trusted channel. An optional
`expected_digest` checks an independently obtained SHA-256 of the exact UTF-8
bundle. A self-reported source name or checksum does not prove authorship.
Context names bound retrieval in this API. Database file permissions and
access to underlying stores remain host responsibilities. Invalidation in one
context has no automatic effect on a previously exported copy.

Run `python -m pytest tests/test_discovery.py` for transfer, disagreement,
permission and requalification tests.

## Withdraw a catalog comparison

The separate `librsi.discovery.knowledge.Catalog.replicate` workflow
reserves a complete comparison before opening its protected panel.
Withdrawing a source, losing access to a required issuer or raising
`PermissionError` during measurement stops further host callbacks. The
pending callback must return before the library can discard its result.
A restricted report carries no effects or qualification.

`callbacks` counts actual host invocations. `charged_evaluations` counts
the reserved slots, including unusable ones. Withdrawal does not refund
the reservation or turn exposed cases into a fresh panel. Retrying the same
completed request reads its previous outcome. Review new authority and
independent measurements before attempting another comparison.
