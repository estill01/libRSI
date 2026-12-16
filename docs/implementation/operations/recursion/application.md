# Does an application recover the cost of learning?

An application can publish its own matched pilot with
[`record_reuse`](../../../../src/librsi/observatory/reuse.py). It calls
[`assess_reuse`](../../../reuse.md) with accounting enabled. The host
still chooses what to measure, how to value it, what can leave the
application and whether to allow further work. The same journal can
also contain [paired outcome measurements](../applications/panels.md).

## Inspect an actual host submission

The [example consumer](../../../../examples/reuse_observer.py) requires
an explicit local file. To try it with a disposable [packet encoding
fixture](packet_pilot.py), start in the checkout with an activated
environment and pick unused paths.

```sh
python -IB docs/implementation/operations/recursion/packet_pilot.py > packets.json
python -IB examples/reuse_observer.py --receipts packets.json --workspace ./packets
python -IB examples/reuse_observer.py --receipts packets.json --workspace ./packets --verify
librsi observe --read-only --workspace ./packets
```

Use **Investigations → Is learning a search policy worth its cost?**
The example submits a live assessment of *supplied observations*. Nothing
automatically loads the fixture. Assessment spends no evaluations or
model calls. The pilot has its own bill. The journal stores the aggregate
evidence and a binding to the request. Keep the original file elsewhere.
A fresh submission creates a new directory. Verification matches the
original file bytes, reads the prior operation without dispatch and
recomputes the aggregates and host decision.

* **Decision path** shows the latest pilot. Expand a row to compare
  measured net gains after charges. The dot is the mean advantage of
  learning. The line gives the adjusted interval across histories.
  A tie at the required margin fails. Read the protection count too.
* **Measurements** shows both conditions. Constant differences produce
  a point interval. At higher prices, pilots with direct controls use
  adjusted intervals. Earlier policies use a mean check only. Every panel
  also shows a descriptive limit for [fixed choices](README.md#can-cheaper-computation-close-the-gap).
* **Costs & models** separates historical setup and evaluation counts
  from the assessment's current usage. Alternative bills describe mutually
  exclusive choices. Never add the same training invoice across panels.
* **Inspect pilot** gives the terms, votes across histories, evidence
  root and any prior planning limit. **Review saved steps** through the
  first pilot and export it. The second pilot and terminal decision
  should be absent. [Check the exported bytes](../downloads.md)
  separately from reproducing the host's arithmetic.

## When the displayed values look tied

A charge as small as one eighth can change the decision on a large
ledger. **≈** marks a rounded display. Expand **Exact ratios** to
recover a fraction that a decimal could not preserve. These fractions
reconstruct the arithmetic. Student intervals still estimate uncertainty.
When the decision depends on finer precision than the browser can draw,
the text gives the recorded values and the chart omits that range.

At a threshold of 9,007,199,254,740,992, two possible upper limits can
look exactly the same after rounding. The [regression](../../../../tests/test_observe_economics.py)
uses 72,057,594,037,927,937 / 8 and 72,057,594,037,927,935 / 8.
The second falls short. The distinct limits and the original decisions
survive JSON export, verification and the text report.

New `librsi.reuse-comparison/v2` events encode these extra numerators
and denominators as strings. They also distinguish a different charge
schedule from a repeated calculation at the same rate. A surcharge on
an unrelated policy does not increase both prices in every comparison.
The separate allowance for stress intervals stays intact. The reader
and verifier still accept explicitly marked v1 projections with their
original fields. They cannot reconstruct omitted precision without the
host records. A v2 event missing required data fails verification.

## Reconcile the packet result

The generator uses 12 separately seeded histories. It measures four
real encodings on one training packet per history, then applies the
shortest to four later 2,048-byte packets. It repeats the later comparison
with uncorrelated bytes and the same earlier choice. Each compressed
payload includes a mode byte and must round-trip. The application marks
any expansion as a protected failure. The synthetic inputs, menu of
transforms and price assumptions are fixed. The winning mode depends
on measured lengths. There is no model or deployed change.

On CPython 3.12 with zlib 1.3.2, the learner selected byte differences
at level 9 in all twelve histories. The fixed direct rule made the same
choice without paying for setup. Each encoding was valued at two bytes of overhead,
or six under stress. This is a policy price. CPU, latency and deployment
costs were unmeasured. The host required a net advantage **above one**
byte per packet and no protected loss. Its 0.05 allowance covers two
settings × four comparisons × two prices.

| Net advantage of learning, bytes per later packet | Counter | Uncorrelated |
|---|---:|---:|
| Against fast encoding | +808.854 | −2 |
| Against two compression levels | +777.292 | 0 |
| Against fixed differencing | −2 | −2 |
| Against sending raw bytes | +1,430.958 | −16 |
| Protected losses out of 48 | 0 | 48 |

On the counters learning saves 68,878 bytes before charges. It pays for
48 setup encodings plus 48 later calls. The fixed predictor pays for only
the latter. Their difference is −96 / 48, or −2. The difference grows
to −6 at the higher rate. On the second panel learned compression adds
576 bytes before pricing. Even free learning loses 12 bytes per packet
against sending raw bytes. Both panels return a hold. These measurements
exercise a host's policy on generated packets. They give no independent
evidence of a general advantage for recursive search.

## Use your own application

Prefer the public functions inside an existing `Investigation` if the
application already has a journal. Pass existing `ReuseOutcome` rows and
the same terms as the native decision. Approval to display names is a
separate step from recording case identities.

```python
from librsi.observatory import record_reuse, verify_reuse

terms = dict(
    scope=private_scope, assignments=roster, price=2, minimum_net=1,
    panel="Counter packets", unit="bytes",
    valuation="Bytes saved per packet. Two bytes per encoding. Never expand.",
    direct_controls=(internal_id,), public_arms={internal_id: "Fixed predictor"},
    settings=2,
)
decision = record_reuse(ctx, rows, usage={"assessments": 1}, **terms)
# During independent review with the retained roster and original observations
verify_reuse(pilot_event["evidence"], rows, **terms)
```

The example file contains an array of objects. Each has `terms` as above
and an `outcomes` list of keyword arguments for `ReuseOutcome`. The
example accepts up to 16 panels and 16 MiB, and omits optional planning
ceilings. The Python API accepts a native `ReuseCeiling`. The host must
supply all registered alternatives, count failed work, reserve enough
settings for repeated looks and validate the independence of histories.
A high win rate alone cannot establish value or grant authority.

Case, stream, scope and private alternative identifiers, per-job gains
and violation lists stay out of the public projection. Labels,
valuation, prices, counts, aggregate results and fingerprints are public.
Check all text for accidental disclosures. Small or predictable inputs
can be identifiable. Each assessment must fit a single 16 KiB event.
An oversized assessment fails before publication. Preserve every control
and revise the scope of disclosure instead of dropping inconvenient results.

[Focused host checks](../../../../tests/test_observe_economics.py) recompute
the packet bills from the file and check altered inputs, boundaries and
redaction. The [browser check](../browser.py) accepts `--only economics`
and uses a separate, clearly marked favorable fixture to check review
without adoption.
