# Save an investigation as replayable knowledge

A lookup service tried loading a table once per batch. Counting reads shows
why a favorable mean can conceal a regression. Keep both outcomes, the
reasoning behind the change and the conditions a recipient should test.
The native record works offline. A graph, external engine and publication
are all optional.

Run both snippets in order with the base installation. These are generated
batches, a synthetic clock and an in-memory catalog. The example sends
nothing over the network.

## Measure, retain and replay

```python
from librsi.discovery.knowledge import Catalog
from librsi.exchange import Workload
from librsi.identity import digest
from librsi.intelligence.production import Comparison, Explanation, Pair, Product, produce
from librsi.sessions.metrics import Metric

reads = Metric("reads", "row", "minimize", "rows fetched", "batch",
               "read-counter-v1", "same outputs", bounds=(0, 64))
work = Workload.from_metric(
    reads, family="lookup", baseline="direct", dependencies={"table": "v1"},
    features={"rows": 10},
)

def compare(batch, family):
    table = list(range(10))
    fetched = []

    def fetch(key):
        fetched.append(key)
        return table[key]

    control = [fetch(key) for key in batch]
    before = len(fetched)
    fetched.clear()
    cache = [fetch(key) for key in range(len(table))]
    treatment = [cache[key] for key in batch]
    return Pair(case=digest(["sample-v1", batch]), family=digest(family),
                baseline=before, candidate=len(fetched), breach=treatment != control)

trial = Comparison(
    workload=work, method="preload", stage="experiment",
    pairs=(compare([1, 2], "short"), compare([3, 4] * 10, "long")),
    measured_at=100, basis="generated", cost=0, uncertainty=0,
    uncertainty_method="Exact counts for these two batches only",
)
why = Explanation(
    hypothesis="Fetch fewer rows when batches are large.",
    reasoning=("Repeated lookups can reuse one table read.",),
    assumptions=("The table is immutable throughout a batch.",),
    constraints=("Preserve the returned row order and values.",),
    limitations=("Two generated batches with a ten-row table.",),
    unknowns=("How common are short batches in the target workload?",),
    verification=("Compare both methods on fresh short and long batches.",),
)
with Catalog(profile="lookup", clock=lambda: 100) as catalog:
    finding = trial.capture(catalog, run_id="trial-1", operations=("fetch-all", "index"))
    product = produce(finding, comparison=trial, explanation=why, metric=reads)

pin = product.root
saved = product.to_bytes()
loaded = Product.from_bytes(saved, expected_root=pin)
assert loaded.replay() and loaded.finding.root == finding.root
assert sorted(loaded.comparison.effects.values()) == [-8, 10]
assert loaded.comparison.gain == 1 and loaded.verdict == "mixed"
assert loaded.report is None and loaded.claims["implication"] is None
```

The owner chose the workload, hypothesis, control and procedure. libRSI
checks bounds and ancestry, orients each paired difference in the
favorable direction and averages **within each family, then across
families**. It uses nominal decimal values before converting the final
mean to the native evidence format. The short batch lost eight reads.
The long batch saved ten. The two-family average saved one row per batch.

- Use stable commitments for cases, families and `Pair.ancestors`. Preserve
  the same IDs across transformations. The catalog checks both original
  label commitments and digest aliases against protected panels. Pass
  other known source IDs to `trial.capture(..., lineage=...)`.
- Record every attempt. Use `failure` for a missing arm and `breach` for
  a violated constraint. Keep any measured values. Either condition
  withholds the aggregate for the entire comparison. Both
  signs, or a mix of usable and failed attempts, give `mixed`. With no
  usable attempts the result is `failed`. For a single direction, the
  gain must strictly clear the owner's uncertainty margin to be
  `positive` or `negative`. Equality is `inconclusive`.
- `cost` is the investigation charge in USD. `extra_cost` and `latency_ms`
  are signed operating increases per use. They remain separate from
  the measured gain and any `Prediction` for a future horizon.
- Use `protocol`, `control` and `intervention` for exact artifact
  fingerprints. An `Explanation` can describe algorithms, procedures,
  research strategies, conditions and unknowns. Its `artifact` pins
  a separate implementation. No code runs on import.

**Keep the bytes private.** They can contain case commitments, native
records, host descriptions and raw observations. Save the expected root
through a trusted path. Historical replay checks the original arithmetic,
lineage and recorded inputs. The host must establish authenticity,
measurement coverage, true independence, the uncertainty method, current
rights and applicability. A recipient still needs a new local test.

For multiple sources, [combine the records](intelligence-composition.md)
under fresh grants, detect shared cases and trace subsequent corrections.

## Add a computational check when one exists

Use [the native review](intelligence-understanding.md) at capture time.
Pass the same `report` as the second argument to both `trial.capture` and
`produce`, with `observations=` the original facts or scoped mapping in
`produce`. Supply any exact `release`, `publication` and native `subject`
used by that review. A new report with `previous=old.report` needs
`previous=old` in `produce`. The new product preserves the full sequence
of checks and adds the previous product root to its dependencies. When sharing a derivative,
pass the entire set of input product pins to `trial.capture(parents=...)`
including any preceding product. Keep the same dependencies in `produce`.
The [derivative path](intelligence-composition.md#authority-from-origin-to-derivative)
rechecks all parties. A revision carrying historical frames stays local.
`new.follows(old)` checks the predecessor and history prefix together.

| Product field | What can be concluded |
| --- | --- |
| `claims["observation"]` | Paired outcome, adverse cases, failures, bounds on gain and separate costs for the recorded sample |
| `claims["implication"]` | Optional native calculation conditional on its exact inputs. Only a bound claim or hypothesis with a refuted necessary condition can use `eliminated_by` |
| `claims["generalization"]` | A proposed broader interpretation that requires new evidence |
| `claims["prediction"]` | An optional forecast with its own unit, assumptions, horizon and uncertainty |

The version `librsi.intelligence.product/v1` accepts at most 512 paired
attempts, 16 review revisions, 32 upstream roots, 8,192 evidence pins
and 2 MiB of encoded content. `Product.from_bytes` checks the independent
pin and regenerates the conclusions. A scoped claim under a different
namespace needs the owner's explicit `namespace=` pin. Attached graphs
retain their parent release. Only a matching publication carries
publication evidence. Pass a local `ledger` to meter each review or
one evaluation for a measurement-only record.

## Ask an optional provider to interpret a limited view

This local adapter counts adverse cases from the caller's selected
summary. The offer uses a hypothetical benefit and a zero charge.
Production access needs a live record-specific authorization check
covering the recipient, terms and approved fields.

```python
from librsi.intelligence.contracts import Reply, adapter
from librsi.intelligence.dispatch import Advisor, Consent, Route
from librsi.intelligence.production import REPRESENTATION, Representation, enrich
from librsi.intelligence.selection import Offer
from librsi.resources import Budget, Ledger

def interpret(question):
    view = question.fields["representation"]
    sample = view["fields"]["claims"]["observation"]
    proposal = Representation(
        source=view["source"], schema=view["schema"], mapping=view["mapping"],
        data={"adverse_cases": len(sample["adverse"])}, omissions=("traffic-mix",),
    )
    return Reply(request_root=question.root, status="answered", content=proposal.to_dict(),
                 actual={"cost_usd": 0}, expires_at=question.expires_at)

route = Route(
    offer=Offer("counter", "computation", ("counter/v1",), benefit=1, cost=0),
    stages=("representation",), fields=("representation",), contract=REPRESENTATION,
    terms=digest("private analysis v1"), expires_at=200, send=adapter(interpret),
    external=False,
)
advisor = Advisor(
    [route], ledger=Ledger(Budget(max_cost_usd=0)), clock=lambda: 100,
    authorize=lambda r, stage: Consent(r.root, "local-v1", 190, ("consult", "observe")),
)
view = enrich(
    loaded, advisor, required="counter", operation_id="view-1", context={"system": "lookup"},
    schema="counter.v1", mapping=digest("count adverse cases v1"), include=("claims",),
    authorized=lambda item: item.root == pin,
)
assert view.receipt.used and view.read().data["adverse_cases"] == 1
assert view.original.to_bytes() == saved
```

The [advisory contract](intelligence-contracts.md) sends the product root,
schema, mapping pin, omissions and explicitly selected fields. Choices
are `claims`, `explanation`, `workload`, `metric`, `document` and `method`.
The default sends none of these fields. Inspect nested contents before
authorizing disclosure. For example, `claims` includes adverse case IDs.
The original record remains available after refusal, expiry or revocation.

Use `Representation.data` for inert external content or `reference` for
an opaque SHA-256 handle. Its interpretation belongs to the external
engine. No automatic resolution occurs. If a provider additionally pins
a native document, `view.projection(document)` preserves the external
root, mapping and losses. Native checks can expose conditional calculations
and counterexamples. The original external meaning stays unresolved.
The engine supplies no purchase, verification, contribution or deployment
authority.

[Measurement and replay tests](https://github.com/estill01/libRSI/blob/main/tests/test_intelligence_production.py)
and [representation and revocation tests](https://github.com/estill01/libRSI/blob/main/tests/test_intelligence_production_representation.py)
exercise these boundaries.
