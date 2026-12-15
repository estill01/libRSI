# Watch one Exchange family locally

A receiving application can opt in to poll a [registry](exchange-operations.md) for release, evidence and [portable graph](exchange-portable.md) changes. The host chooses when to poll. The watch has no background worker, callback server or remote write operation.

**Every change is a hint.** A queued item can already be stale. It cannot authorize an experiment or activate a method.

## Enable and receive changes

Use one private SQLite file per subscription. Supply the exact destination obtained from a trusted operator and your application's existing `Profile`. The profile's workload determines the family. The following functions work with either a registry connection or a [Client](exchange-operations.md).

```python
from librsi.exchange.watch import Watch

def enable(path, destination, profile):
    # Call once after opting in. Creation makes no network requests.
    return Watch.create(path, destination=destination, profile=profile)

def receive(path, destination, profile, source, put_once):
    watch = Watch(path, destination=destination, profile=profile)
    progress = watch.poll(source, limit=4)
    for event in watch.pending(limit=20):
        # The host's private inbox must commit durably and deduplicate by ID.
        put_once(event.id, event.to_dict())
        watch.acknowledge(event.id)
    return progress
```

Creation fails if the file exists. Reopening requires the same destination and profile, including its authorizations, limits and family. Keep the original local configuration to drain or cancel an old watch. To change scope, cancel it and opt in with a new file. The caller supplies current credentials to its source separately.

Each call advances at most one page or checks up to `limit` previous releases individually. The limit is 1–12 and defaults to 12. Progress records report `status`, `reason`, `inspected` and `enqueued`.

| Status | Host response |
| --- | --- |
| `complete` | One traversal and any pending retirement checks finished. Poll again on the normal schedule |
| `incomplete` | Another page or direct check remains, or a concurrent poll advanced the cursor. Continue within the host's request budget |
| `unavailable` | Membership, identity, clock, page or source checks failed. Keep earlier hints, suspend reliance on them and retry with backoff |
| `cancelled` | Stop scheduling this watch |

The saved cursor, fingerprints and new events commit together. A failed page leaves the cursor and previous observations intact. A poll can make two identity checks, one evidence request and up to two additional reads per release. A retirement pass can make two identity checks and up to three reads per prior release. Set a client timeout and an outer scheduling budget. Local storage errors propagate to the host.

## Handle local damage and clock changes

The watch checks its subscription metadata and a commit marker before every operation.
SQLite triggers invalidate that marker on changes to the queue or tracked releases.
A successful watch transaction restores it together with the cursor and observations.
Checksums bind each release to its package, series, generation and announcement state.
Each event checksum includes the stored ID, queue position, document and acknowledgement
time. Reads verify only the selected rows. A damaged member of a requested batch stops
the entire read or prune.

If `librsi.exchange.watch.WatchIntegrityError` or a SQLite error occurs, stop polling
and delivery. Preserve the affected file for diagnosis and restore a trusted backup.
Check the restored IDs against the host inbox before resuming delivery. Without a
trusted backup, obtain fresh consent for a new subscription and reconcile prior
deliveries separately. A new subscription generates different event IDs.
`rescan()` addresses an invalid registry cursor and cannot repair damaged storage.

Before opening a subscription from an earlier version, back it up and stop older
writers. The first open upgrades it in one local transaction. This reads the existing
rows in batches of 128, checks canonical documents and linked identities, and retains
the original cursor, IDs, acknowledgements and cancellation state. A failed upgrade
rolls back. Later opens check fixed metadata without reading the delivery backlog.
Migration assumes a trusted starting file. The older format lacks checksums and
cannot establish whether a row was already missing or altered. These local checks
detect accidental edits. They cannot authenticate a writer, detect a complete rollback
to an earlier valid file or defend against someone who can rewrite the checksums.

Use a reliable UTC clock. A poll reports `unavailable` with reason `clock` if time
moves backwards, if a returned release or report is already expired locally, or if
the subscription sees evidence dated in the future. The saved page stays unchanged.
A first acknowledgement requires a valid time at least as recent as the last
committed poll or acknowledgement. An invalid or earlier clock raises `ValueError`
and the event stays pending. Correct the clock before retrying.

## Interpret changes

The watch evaluates the local profile against each release. A root first becomes visible in the queue when `assess` returns `trial`. Previously announced roots continue to produce changes even if the evidence subsequently disqualifies them. Each event contains a stable `id`, `observed_at` in UTC Unix seconds, the package fingerprint, one or more `causes` and local `before` and `after` summaries.

| Cause | Meaning |
| --- | --- |
| `new` | First locally qualifying observation |
| `updated` | A qualifying successor to a tracked publication by the same publisher and name |
| `evidence` | The complete release fingerprint changed, including reports |
| `revoked` | The count of missing or retracted reports increased |
| `knowledge` | A reviewed graph appeared, changed or became unavailable on a confirmed current parent |
| `eligibility` | The local decision or its reasons changed, including evidence aging |
| `superseded`, `withdrawn`, `expired` | The tracked release retired. The event has no `after` summary |

An update may carry the preceding version in `before`. Its retirement is checked separately. A missing item on a page never signals withdrawal. At the end of a traversal the watch fetches each previously active but unseen root by exact ID. A current response refreshes its summary. A 404 or access failure cannot establish retirement. Exchange v1 groups withdrawal and expiry under 410. The watch classifies 410 against the saved expiration and host clock. Verify the exact reason with the operator if clocks differ or the order matters.

For a persistently invalid cursor or inaccessible prior root, `rescan()` abandons the current traversal and starts the next poll at the newest page. It preserves known roots and all delivery state. The unavailable root still needs a direct check before retirement. A cancelled watch refuses a rescan.

A traversal spans multiple reads. Publications that change twice between polls or disappear before the first observation can go undetected. A later poll can discover items published after the current cursor passed them. This interface observes state changes and does not provide a complete history of registry actions.

## Recheck before use

The following local check returns a fresh graph for further screening. A missing graph, changed snapshot or declined lookup should stop use of that hint. Handle unavailable lookups separately from a negative assessment.

```python
from librsi.exchange import assess
from librsi.identity import digest

def refresh(source, event, destination, profile, now):
    snapshot = event.after
    if not snapshot or not snapshot.knowledge or snapshot.decision != "trial":
        return None
    registry = source.identity().registry
    if registry.sample or registry.destination != destination:
        return None
    current = source.get(event.package)
    if current.package.destination != destination or digest(current.to_dict()) != snapshot.release:
        return None
    if assess(current, profile, now=now).decision != "trial":
        return None
    publication = source.knowledge(current.root, expected_root=snapshot.knowledge)
    if publication.submitted_at > now or not publication.matches(current, snapshot.knowledge):
        return None
    return publication.knowledge
```

Use an independently approved graph pin and trusted local facts for the actual [recipient workflow](exchange-recipient.md). Check current permissions, terms, package state, evidence, guards, budget and consent again at use. Retirement, loss of access and adverse changes warrant rechecking any existing reliance immediately.

## Privacy, delivery and cancellation

Only ordinary read requests leave the host. The registry can see credentials when used, the destination, family, page size, cursor, release IDs and request timing. All releases in the family receive the same graph lookup before local filtering. The watch sends no profile, fact values, assessments or acknowledgements. It refuses sample registries. The local file contains a profile commitment, release summaries, graph fingerprints, eligibility reasons and delivery history. Protect it and its backups.

Delivery is at least once. `pending()` reads the oldest unacknowledged changes, up to 50 by default or 500 per call. `acknowledge(event.id)` returns true only on first acknowledgement. A crash after the host's inbox write and before acknowledgement can repeat delivery with the same ID. `prune(before=cutoff, limit=500)` removes only events acknowledged strictly before the chosen timestamp. Keep a local retention schedule.

`cancel()` permanently stops the watch and clears tracked releases. Pending changes remain available for deliberate delivery. A request in flight can finish. A late response cannot repopulate a cancelled queue. Use `cancel(purge=True)` to discard all local events, including unacknowledged ones. The cancellation marker and profile commitment remain. Logical deletion cannot erase backups or copies in a separate host inbox.
