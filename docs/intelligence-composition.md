# Reuse findings without counting the same work twice

An application can ask three separate questions. Do these records belong
together? Which claims have independent support here? What may I do with
them now? A `Pack` names the records, a `Library` refreshes authority and
a `PackReview` records the answer at one point in time. An ordinary
[measured product](intelligence-production.md) works without a knowledge
engine, network or publication.

## Check two sources

Run both snippets together on the base installation. This example measures
row reads on generated batches. Each producer owns its journal. The recipient
gets two names for the same underlying batch. The declared relationship,
permissions, clock and workload contract are synthetic inputs.

```python
from tempfile import TemporaryDirectory
from pathlib import Path
from librsi.discovery.knowledge import Catalog
from librsi.exchange import Workload
from librsi.identity import digest
from librsi.intelligence.composition import Grant, Library, Member, Pack, Relation
from librsi.intelligence.production import Comparison, Explanation, Pair, produce

work = Workload(
    family="batch", metric="reads", definition=digest("rows read per batch"),
    unit="row", direction="minimize", minimum=0, maximum=64,
    baseline="one-per-key", dependencies={"store": "v1"}, features={"size": 20},
)
batch = [0, 1, 2, 3] * 5
clock = lambda: 100

def measure(source):
    pair = Pair(case=digest([source.profile, batch]), family=digest(batch),
                baseline=len(batch), candidate=len(set(batch)))
    trial = Comparison(
        workload=work, stage="experiment", method="deduplicate", pairs=(pair,),
        basis="generated", cost=0, measured_at=100, uncertainty=0,
        uncertainty_method="Exact read counts for this batch only",
    )
    discovery = trial.capture(
        source, run_id=source.profile, operations=("deduplicate",),
        share_with=("reader",), expires_at=200, disclose=True, contribute=True,
    )
    why = Explanation(
        hypothesis="Repeated keys allow fewer reads.",
        reasoning=("One read can supply every occurrence of that key.",),
        assumptions=("Rows remain stable within a batch.",),
        constraints=("Restore the original order.",),
        limitations=("One generated batch.",),
        unknowns=("Will local keys repeat?",),
        verification=("Run on fresh batches and compare every returned row.",),
    )
    return produce(discovery, comparison=trial, explanation=why)

north = Catalog(profile="north", clock=clock)
south = Catalog(profile="south", clock=clock)
a, b = measure(north), measure(south)
pair = Relation(a.root, b.root, "equivalent", digest("same hypothesis and metric"))
pack = Pack(members=(Member.product("north", a), Member.product("south", b)),
            relations=(pair,))
trusted = pack.root
received = Pack.from_bytes(pack.to_bytes(), expected_root=trusted)
```

Here the reader can inspect and evaluate this exact pair. Neither source
allows forwarding the manifest. In a real integration, obtain the trusted
pin, source identity, scope and terms independently of the submitted data.
Use a separate resolver for every authority. This test fixture reuses one
policy, with independently scoped grants for the owner and each source.

```python
def permit(q):
    if (q.actor == q.destination == "reader" and q.purpose == "trial"
        and q.pack == trusted and q.target is None
        and q.action in ("inspect", "compose", "evaluate")):
        return Grant(q.root, "decision-1", 90, 150)
    return None

def open_library(path):
    return Library(path, profile="reader", owner=permit, clock=clock,
                   sources={"north": permit, "south": permit}, catalogs=(north, south))

with TemporaryDirectory() as directory:
    store = Path(directory) / "knowledge.sqlite"
    with open_library(store) as lib:
        lib.register(received, expected_root=trusted, purpose="trial",
                     products={a.root: a, b.root: b})
        scope = dict(action="compose", purpose="trial", minimum=2,
                     reviews={a.root: work, b.root: work}, bases=("generated",))
        check = lib.check(trusted, **scope, retain=True)
        assert check.summary()["support"] == 1 and not check.ready
        assert "overlap" in check.reasons and "insufficient_support" in check.reasons
        assert lib.check(trusted, action="disclose", purpose="trial",
                         destination="other").state == "denied"
        saved = check.root
    north.revoke(a.finding.root, destination="reader")
    with open_library(store) as lib:
        assert trusted in lib.affected(a.finding.root)
        previous = lib.recall(saved)
        current = lib.check(trusted, **scope, previous=previous)
        assert current.state == "stale" and current.summary()["blocked"] == 1
        assert current.summary()["previous"] == saved
north.close()
south.close()
```

A workload match checks the complete registered `Workload` identity for an
observation, including the baseline, metric, features and version pins.
It supplies no computational implication. The owner must independently
verify the trial protocol, assumptions, semantic mapping, independence of
the samples and suitability of the proposed intervention. The generated
example establishes no expected savings on future traffic.

## What the screen means

| Source | Supply in `reviews`, keyed by member root | What it can establish |
| --- | --- | --- |
| Observation without a graph | The recipient's current `Workload` | Exact contract match or out of scope |
| [Portable, attached or published graph](exchange-portable.md) | Fresh [review](intelligence-understanding.md) with current facts and all required version pins, release and publication | Support for the encoded conditions, missing inputs or counterexamples |
| [Scoped claim](exchange-scoped.md) | A local review of the original claim against the recipient mapping | Assumptions, exclusions, contrary evidence, unknowns and scoped consequence |
| Richer external record | Pin the original with `Member.external`, obtain an authorized interpretation separately and record the mapping and losses in a `Projection` | An opaque member or omitted meaning leaves the combined assessment incomplete |

Use `Member.calculation` for an unmeasured statement. A claim has no
empirical support by itself. Keep the original body under owner control.
The manifest has no graph code, procedures, rights grants, credentials
or embedded products. A member pin never substitutes for an Exchange
package. An attached claim retains its original package and release.
The producer's calculation is historical. The recipient supplies new
facts, including its own observations under changed conditions.

Connect members with `Relation` only after reviewing the asserted
equivalence, overlap or incompatibility. Supply its exact evidence
commitment in `basis`. Dependencies, shared ancestors, case aliases and
explicit overlaps connect evidence transitively. `support` counts distinct
eligible positive groups for the **best supported equivalent proposition**,
never the sum over unrelated hypotheses. Contradictory outcomes on that
proposition block the screen. A positive result and an opposing outcome
in one group earn no independent credit. Missing members, stale inputs
and counterexamples remain visible. A digest cannot reveal an undisclosed
overlap or prove that two issuers are independent.

Set `minimum` deliberately. Zero permits a trial proposal with no measured
support. Use `bases=("recorded",)` to exclude generated or simulated support.
By default all three bases are eligible. Set `max_age` in seconds only
when cached checks are acceptable. The default requires the same second.
No cache allowance extends an observation, release, replication, finding
or permission lifetime. Changed pins require a new matching review or a
new separately reviewed knowledge revision. **Ready to test** still requires
the host's own budget and experiment authorization. Neither a permission
check nor a condition check adopts a change.

## Authority from origin to derivative

Each `Request` identifies the local actor, origin, subject, terms, manifest,
member, purpose, action, destination and any exact proposed output. The host
must authenticate and resolve current permissions. A `Holder` adds a further
veto. Missing authorities, changed scope, unrecognized answers and unavailable
issuers withhold use. A pack cannot grant itself rights.

1. Register a trusted manifest and its exact measured products. An imported
   finding requires a current named audience and its own `Catalog` or
   [live issuer](discovery-issuer.md). The producer may call `deliver` for
   an original in its configured catalog. It requires disclosure, contribution
   and delivery permission. `read` checks before and after a host-supplied
   body fetch. Pass a `Ledger` to bound replay evaluations. Each graph-free
   product costs one evaluation and each calculation frame costs one.
2. Refresh the exact action with `check`. Multiple inputs require composition
   permission before evaluation. Derivation also requires adaptation.
   Enrichment requires disclosure. Training, onward transfer and deployment
   stay separate. `disclose` exports only the authorized manifest.
3. To contribute a derivative, measure **new local cases**. Set the product's
   `dependencies` to all input member roots. Pass the same sorted roots as
   `parents=` to `Comparison.capture` **before** a share can exist. This pins
   the required parents in the native record. The ordinary catalog withholds
   it and dependent records from reuse, export and publication. Register the input pack and a
   second pack adding the new product and preserving all input relations.
   Call `lib.contribute(input_pack.root, new_product, catalog=local,
   purpose="trial", destination="reader")`. Every origin and additional
   holder of the inputs and output must authorize that exact transfer.
   The same local catalog must permit the named audience. A product carrying
   earlier review frames or reusing input cases is ineligible. Negative
   measurements are useful when qualified and permitted.
4. Keep original restrictions in force. A derivative authorizes no copying
   of earlier bodies. A later recipient still needs its own access to every
   required ancestor. To answer a live challenge for this one new product,
   use `library.respond_derivative(input_pack.root, new_product, raw,
   catalog=local, grant=scope, sign=sign)`. The ordinary issuer cannot attest
   to it. This path rechecks input and output authority, emits a scoped native
   finding and leaves the recipient responsible for registering the complete
   chain. A legacy body without the parent binding cannot authorize a new
   contribution. The host must review free text, attachments and actual
   disclosure content before sending anything.
5. On authenticated notice use `retire(pin, reason="withdrawn")` or name a
   distinct `replacement` for a correction or supersession. `revoke` withdraws
   a specific permission digest. Use `affected` to schedule rechecks of
   descendants, including grants in retained reviews. Repeat `check` with
   the current facts. A correction never rewrites an earlier result.

The SQLite journal retains member bindings and withdrawals. `retain=True`
also keeps a private assessment. `recall` retrieves history without network
access. `disclose_review` needs live permission for that summary's identity
and destination. It omits grant records and private bindings. Pins and
relationships can still be sensitive. Keep the journal in owner-controlled
storage and reconfigure resolvers on restart.

Version 1 accepts 1–32 members, 256 relationships and a 2 MiB manifest.
The controlled reader revalidates before returning bytes. Multiple issuers
cannot offer an atomic revocation barrier through independent callbacks.
Bind external effects to an appropriate host transaction, enforce transport
deadlines and recheck at use. An invalidation cannot recall delivered bytes,
stop running work or reverse deployment by itself.
