# Check a discovery with a separately installed issuer

A [discovery catalog](discovery-learning.md) can refresh a shared finding
from a trusted local `Catalog` or a remote `LiveIssuer`. Both support
`shared` for an entire requested set and `admitted` for the subset that
is currently available. An archive digest identifies the exact manifest.
**Every import and use still requires live authority.**

## Try a withdrawal and a revocation

This local example transports the same canonical UTF-8 bytes a separately
installed service would receive. The findings are illustrative observations.
A recommendation justifies a fresh local experiment. A current negative
result can veto it.

```python
import hmac
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time

from librsi.discovery.issuer import Grant, LiveIssuer, respond
from librsi.discovery.knowledge import Catalog
from librsi.identity import digest

# Ephemeral test key, provisioned independently of the manifest.
key = secrets.token_bytes(32)

def sign(message):
    return hmac.digest(key, message, "sha256")

def verify(message, proof):
    return hmac.compare_digest(proof, sign(message))

with TemporaryDirectory() as directory, Catalog(profile="lab") as lab:
    path = Path(directory) / "recipient.sqlite"
    expires = int(time()) + 600
    conditions = dict(family="queue", features={"burst": True},
                      dependencies={"scheduler": "v1"})

    def capture(run, method, gain, lineage=()):
        return lab.capture(
            run_id=run, kind="algorithm", method=method, operations=("schedule",),
            gain=gain, cost=1, lineage=lineage, share_with=("peer",),
            expires_at=expires, **conditions,
        )

    parent = capture("first", "batch", .03)
    derived = capture("second", "batch", .05, (parent.root,))
    contrary = capture("third", "eager", -.02)
    grant = Grant(
        issuer="lab", destination="peer", purpose="queue-trials",
        revision="policy-v1", expires_at=expires, roots=(derived.root, contrary.root),
    )

    def send(raw):
        # A real issuer authenticates the peer here and loads the current
        # grant for that peer from trusted policy before calling respond.
        return respond(lab, raw, grant=grant, sign=sign)

    live = LiveIssuer(grant, send=send, verify=verify)
    text = lab.export(grant.roots, destination="peer")
    commitment = digest(text)  # Supply separately from the archive in production.
    query = dict(**conditions, alternatives=("batch", "eager"))
    with Catalog(path, profile="peer") as peer:
        peer.import_bundle(text, owner=live, expected_digest=commitment)
        assert peer.screen(**query) == (("batch",), frozenset({"eager"}))

    with Catalog(path, profile="peer") as disconnected:
        assert disconnected.history() == ()

    with Catalog(path, profile="peer", owners=(live,)) as reopened:
        lab.withdraw(parent.root, reason="invalid starting measurement")
        assert reopened.screen(**query) == ((), frozenset({"eager"}))
        lab.revoke(contrary.root, destination="peer")
        assert reopened.history() == ()
```

The parent was never imported. The issuer followed its lineage while
checking the requested findings in a single snapshot. The independent
veto remained until the owner revoked that share. During a replication
the recipient rechecks the sources around each measurement. Lost authority
withholds the result and stops subsequent callbacks. The existing cost
account retains the reserved evaluation bill.

## Set up the trust boundary

* The owner authenticates the requester, checks its current purpose and
  revision, and supplies a trusted `Grant` to `respond`. Refuse requests
  when that lookup fails. Never build a grant from a challenge. The
  recipient independently pins the same registration and a trusted
  verifier. `Grant.to_dict()` and `Grant.from_dict()` carry public
  configuration across installations.
* The transport takes bytes and returns bytes. Set a deadline shorter
  than the 30-second freshness window, bound response sizes and protect
  both directions with an authenticated confidential channel. Calls are
  synchronous. An unavailable issuer hides its findings. Other grants,
  including independent grants at that issuer, still refresh. The
  recipient releases its database transaction before any transport call.
* The verifier returns the boolean `True` only for a valid proof from
  the pinned issuer. The example shares one process and one secret.
  Across independent trust domains, provision a verification key that
  cannot sign replies. Bind the trust configuration to the grant
  revision. Keep credentials and authentication callbacks out of
  manifests, grants, journals and logs.
* Register the original authority on every reopen. The recipient retains
  the grant commitment, expiry, full finding digest and provenance
  fingerprints. A plain catalog, different purpose, changed release or
  longer expiry cannot silently replace that scope. Import receipts are
  immutable. A new authorization for the same finding requires a fresh
  recipient profile. Different scopes can coexist for distinct roots.
* Scope names identify approved development uses. The host must isolate
  purposes and enforce access to returned objects. The catalog blocks
  onward export of imported findings, declared derivatives and wrappers
  preserving an imported run identity. It cannot identify undisclosed
  lineage, erase prior copies or cancel work already executing.
  Authenticated findings still need independent local qualification.

## Version 1 wire contract

Use `librsi.identity.canonical_json` encoded as UTF-8, without a newline.
Keys are sorted. Duplicate members, nonfinite values, extra fields,
noncanonical messages and unknown schemas fail closed. Roots and nonces
are lowercase hexadecimal strings of 64 characters. Lists of roots are
sorted, unique and limited to 4,096. Each message is at most 8 MiB.
Both installations need synchronized, trusted UTC clocks.

| Object | Required fields |
| --- | --- |
| Registration | `schema = librsi.discovery.grant/v1`, `issuer`, `destination`, `purpose`, `revision`, `expires_at`, `roots` |
| Challenge | `schema = librsi.discovery.challenge/v1`, the registration's five scope fields, `grant` (registration digest), `requested`, `nonce`, `sent_at`, `valid_before`, `independent` |
| Snapshot | `schema = librsi.discovery.snapshot/v1`, `request` (the exact challenge object), `issued_at`, `admitted`, `records` |
| Response | `snapshot` and `proof` (lowercase hexadecimal encoding of 1 to 16,384 proof bytes) |

Every call generates a random 32-byte nonce. The challenge discloses
only requested roots from the pinned grant. Timestamps are floating-point
seconds. The exclusive cutoff is the earlier of grant expiry and 30
seconds after the challenge. The issuer signs the complete canonical
snapshot. The recipient checks its proof, exact challenge, issue time and
deadline again after verification. Each admitted root corresponds in order
to a full native `Finding.to_dict()` record including status, lineage and
expiry. The earliest applicable expiry governs use. A changed record with
the same observation root cannot replace the imported provenance.

`shared(..., require_independent=True)` also requires all requested
findings to be independent across the issuer's declared lineage,
including unselected intermediates. Every call needs a fresh snapshot.
`LiveIssuer.export` produces an ordinary `discovery.manifest.v1` archive.
The archive carries no reusable proof of authority.

### Canonical interoperability check

An empty catalog at time `5.0` receives a challenge for issuer `lab`,
destination `peer`, purpose `development`, revision `release-7` and
expiry `100.0`. Grant and request each name the single root `"a" * 64`.
For this test vector only, the nonce is `"0" * 64`. Set `independent`
to false, `sent_at` and `issued_at` to `5.0` and `valid_before` to
`35.0`. Both response lists are empty. Compare SHA-256 over the canonical
bytes before signing.

| Object | SHA-256 |
| --- | --- |
| Registration | `4d0a185fa0ac6eeeef3edab24b00f69238942f993bd409f6450ee169754c6bcf` |
| Challenge | `561713c52511db67019eb012b3e75d9d76b1a09259527f8a337af6969c10488a` |
| Snapshot | `760a7429a518cb662adc3d309085ffd9218096ca97113caed7c32b63e18c2072` |

## Catch up after an empty result

An active request can still have zero matches. Keep its authorized
selection, purpose, issuer, recipient and current authority revision in a
`librsi.discovery.changes.Subscription`. Use approved opaque handles.
Even digests of private queries can reveal a reader's interests. The
existing local watch and the current catalog read remain separate.

1. After authenticating and authorizing the peer, supply `respond` with
   the trusted subscription and its complete ordered history from one
   consistent issuer snapshot. A `Notice` can admit a revision, correct
   one by linking old to new, withdraw a publication or revoke a
   recipient's access. Project only handles that this recipient may see.
   If continued contact is forbidden, refuse the whole request.
2. The recipient calls `refresh` with its committed `after` cursor (or
   none initially), live `current` check, byte `exchange` and independently
   pinned signature `verify`. Each page has a fresh challenge. The signed
   head covers the complete sequence. Missing pages, a moving head,
   divergent history or an outage return no usable batch. Withhold
   dependent actions while freshness is unknown.
3. Recheck the complete current selection using the live issuer and
   [rescan](intelligence-demand.md#notice-a-new-lead) even on first
   connection, an empty result or a change to local interests. Resolve
   the actual current revisions separately. A change hint confers no
   rights and carries no knowledge. For a complete history starting from
   an empty subscription, call `batch.reconcile(after, previous, current)`
   with the last committed cursor and both subject-to-revision maps.
   The first cursor is `Cursor.initial(scope)`. This checks every transition
   and the exact head against the separately authenticated inventory.
   Use stable event IDs for retry
   deduplication. Store the accepted snapshot and `batch.head` atomically,
   conditional on the original cursor and current authority. A failed
   rescan leaves the old checkpoint intact.
4. Authorize a new subscription on an explicit rejoin, authority change
   or history compaction. Start again at the beginning with a fresh
   snapshot. A page carries at most 64 events. Rotate before exceeding
   4,096 events. The issuer must maintain a single consistent history.
   Detecting issuer equivocation across isolated readers would require
   independent witnesses.

Exercise [restart, loss, forks and revocation](../tests/test_discovery_changes.py)
before binding a transport.
