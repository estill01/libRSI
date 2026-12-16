# Metered inference controls, version 1

[Integration map](../README.md) · [L23](../../graph.html#L23) · [Reference implementation](reference.py) · [Focused tests](../../../../../tests/test_intelligence_metered.py)

**The source saves 1,800 microUSD in gross fees per batch.** An expensive
recipient would lose 64,000 microUSD over 1,000 batches. A different
recipient measures 1,560 microUSD less per batch on its own generated
inputs. Even that saving cannot excuse a quality breach.

All prices, labels, batches, permissions and timestamps are constructed.
One microUSD is one millionth of a US dollar. The MIT-licensed fixtures
are for offline conformance checks. They establish no live tariff, field
effect, provider reliability, purchase recommendation or authority to act.

## Reproduce the comparison

Use Python 3.12–3.14 with the base libRSI package installed from the
revision under review. The script and both JSON files travel together
outside the wheel. From the repository root run

```sh
python -IB docs/implementation/operations/intelligence/metered/reference.py
```

An absolute script path also works from another directory. The reference
uses the installed package, a fixed clock of 1,800,000,000 Unix seconds,
a temporary SQLite registry and two independent recipient journals. A
second isolated Python process reads the release and measures the local
arms. It uses the same interpreter and installation. The two processes
share the machine and its filesystem permissions. This is a local API
test. It exercises no network, remote authentication or independent
software installation.

The process checks both fixtures, fails on disagreement and writes
a JSON summary to standard output. It does not update expected results.
Copy the following SHA-256 pins from a trusted checkout. Hash the UTF-8
file bytes with LF line endings, including the final newline.

| Fixture | SHA-256 |
| --- | --- |
| [vectors-v1.json](vectors-v1.json) | `07ec23f31208d36206f8f487bead11fa4bfc85fe1338f0bc9e404127e5c2b526` |
| [publication-v1.json](publication-v1.json) | `554b18a958185db420505b881ac632d66c4a12976584f24559557e4cf32f9513` |

## Check the hypothesis independently

The tariff charges 12 microUSD for each full call and 3 for each first
pass. The control sends all 1,000 requests directly to the full model.
The candidate pays for **every** first pass and one full call per
forwarded request. Neither arm has minimum billing. The recipient requires
a compatible independent exact-match audit and at least 950 correct final
answers per batch.

```text
direct     = 1,000 × 12               = 12,000 microUSD
cascade    = 1,000 × 3 + 600 × 12     = 10,200 microUSD
reduction  = direct − cascade         =  1,800 microUSD
```

The scoped conclusion requires a strictly positive reduction. Its hard
failure `qualityFloor` overrides otherwise favorable arithmetic. The
standalone graph tests the two requirements separately. Within scope its
fee outputs remain available for diagnosis after either requirement fails.

| Case in `vectors-v1.json` | Change from the source | Scoped conclusion | Graph verdict | Reduction in microUSD |
| --- | --- | --- | --- | ---: |
| `source` | 600 forwarded, 960 correct | true | clear | 1,800 |
| `missing_forwarded` | Forwarded count absent | unknown | unresolved | withheld |
| `missing_quality` | Correct count absent | unknown | unresolved | withheld |
| `changed_audit` | Recipient rejects the audit rubric | inapplicable | inapplicable | withheld |
| `minimum_charge` | Minimum bill of 12,000 | inapplicable | inapplicable | withheld |
| `conflict` | Two observations report 600 and 800 forwarded | contradictory | unresolved | withheld |
| `quality_breach` | 949 correct | false | violated | 1,800 |
| `falsifying_fees` | First pass costs 5 | false | violated | −200 |
| `break_even` | Full call costs 10 and first pass costs 4 | false | violated | 0 |
| `recipient` | 620 forwarded, 955 correct, fresh evidence | true | clear | 1,560 |

Two observations can conflict in a scoped mapping. A portable fact has
one slot per input, so its host records the dispute with a null value.
The first-pass fee of 5 supplies a concrete counterexample to the savings
requirement. A missing observation cannot supply such a witness. A tariff
with a batch minimum needs a different billing rule. For example, applying
a minimum of 12,000 to each total would erase the saving. The linear
graph withholds that case.

### Compare another implementation

1. Read `librsi.metered.v1`. Evaluate its [scoped claim](../../../../exchange-scoped.md)
   with each `cases[name].mapping` under the default `librsi` namespace.
   Compare the entire wire result to `expected.scoped.evaluation` and
   its digest to `evaluation_id`. Counts use unit `1`. A price is the
   amount in microUSD for one call. Each scale is 1. The claim ID is
   `4d9054429c66544785e210905d6ca3a2caf18c2da03c8f0c0a4be69cc34b3722`.
2. Separately evaluate the [standalone graph](../../../../exchange-portable.md)
   using the case's `facts` at `now`. The graph uses `request` and
   `microUSD/request` so the units cancel in each product. Compare
   `expected.graph` values, issues, verdict and receipt root. The graph
   root is `57a1fee5e68d304304ec3c122c0cd80fc86481d6f840adeaed0f2fec5f96b02e`.
   The optional [review](../../../../intelligence-understanding.md) verdict
   is recorded separately for each representation.
3. Read `librsi.metered.publication.v1`. Its `publication` contains an
   actual reviewed graph, registry identity and complete release. Replay
   this graph with its own parent and the `recipient` facts. Check all
   five entries under `expected`. The standalone graph has a null
   `package`. A scoped claim, product, pack or saved evaluation cannot
   replace the parent release.
4. Compare the `recipient` results and the integer forecast below.
   Retain unmeasured benefit and effectiveness, and keep authorization
   false on the scoped result. Matching digests check reproducibility.
   They cannot authenticate an issuer or detect a later withdrawal.

For these records, let `H(x)` be SHA-256 in lowercase hex over compact
UTF-8 JSON with sorted object keys, original array order and no extra
whitespace. Preserve integers, Booleans and the native decimal forms of
release fields such as `1800.0`. The fixtures contain normalized records.

| Identity | Input to H |
| --- | --- |
| Scoped claim, mapping or evaluation | Normalized record, excluding the private evaluation trace |
| Portable graph | `["librsi.exchange.portable.v1", graph]` |
| Portable receipt | `["librsi.exchange.portable.receipt.v1", receipt]` |
| Release root | `["librsi.exchange.package.v1", publisher, package]` |
| `release_sha256` and `publication_sha256` | Corresponding complete record |
| Release binding inside the receipt | `["librsi.exchange.portable.release.v1", release]` |

## Price the opportunity before spending

Assume 1,000 future batches at the **source** rate, ongoing overhead of
100 microUSD per batch, setup of 1,600,000, evaluation of 64,000 and
acquisition of 100,000. All terms below are in microUSD.

```text
net = 1,000 × (1,800 − 100) − 1,600,000 − 64,000 − 100,000 = −64,000
```

[Source selection](../../../../intelligence-selection.md) prices the same
offer in USD, checks its receipt and stops. The live recipient also
keeps the direct route for this offer. A separate policy that allows no
increase in operating cost rejects even the cheaper offer. Both graphs
clear. Neither refused option incurs a trial charge.

## Trace the native measurements

- **Producer.** Each generated pair scores one batch against direct
  inference. The producer captures 64 disjoint development comparisons
  with explicit disclosure and contribution permission for one audience.
  [Contribution.prepare](../../../../../src/librsi/exchange/contributions.py)
  checks the grants and aggregates the findings. Only the package goes to
  the registry. Its local contribution manifest stays with the producer.
- **Publication.** A curator reviews the package and the attached graph
  separately. The private registry uses its ordinary publication mode
  because sample registries cannot publish portable graphs. Evidence
  explicitly uses `basis="generated"`. The registry assigns a fresh
  audience ID on each run. The reference verifies the frozen publication
  exactly and compares the new package with the saved package after
  accounting for that one audience change.
- **Recipient.** The reader fetches the current snapshot, checks its
  independently pinned graph and uses local facts. The [recipient agent](../../../../exchange-recipient.md)
  screens three options in separate decisions under the same policy.
  Only the affordable route gets a local trial grant. Its setup is 50,000
  microUSD and access is free. Each trial measures both arms on 64 new
  groups. Its ledger charges 128 evaluations and 0.064 USD exactly once.
  An eligible trial replays from the reopened journal without another
  measurement. A held trial remains in the audit. No advice, training,
  deployment or subsequent publication is granted.

To regenerate each group, number batches from 0 to 63 under `producer`,
`recipient` or `shift`. SHAKE-256 of the UTF-8 key `<name>-<number>`
yields 1,000 bytes of target labels. The full rule decodes an exact
signal. The coarse signal differs on the first 40, 45 or 51 accepted
requests respectively. Forward the first 598 requests on even source
batches and 602 on odd ones. Both recipient panels forward 618 and 622.
Charge one microUSD of overhead per ten first passes and 1,000 microUSD
of study cost per pair. The primary metric already counts the model fees.
The operating delta covers overhead only. The stand-ins assign zero
latency and zero additional systematic uncertainty. The labels, rates
and tariffs are deliberately controlled.

For the registered 500–750 forwarding range the metric spans 3,000
microUSD. The simultaneous lower bound subtracts
`3000 × sqrt(2 × ln(240) / 64)` from each mean under the assumed
independent-group design. At the assumed 1,000 uses and unit success
probability the affordable trial projects 344,457 microUSD net before
measurement and 104,457 after observing the lower local gain, rounded
to the nearest microUSD. These are conditional forecasts. The shifted
panel has the same numerical projection and 64 quality breaches, so the
recipient holds it. Only the finite simulated comparisons and their
ledger debits were observed. General usefulness and external
interoperability remain open.
