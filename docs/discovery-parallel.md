# Parallel development trials

A trusted host can run the baseline and challenger arms of one development
comparison concurrently. Enable this only for a thread-safe evaluator with
independent effects, a known maximum per arm, and permission to retain local
development measurements for recovery.

```python
from dataclasses import replace
from librsi.discovery.contracts import DiscoverySpec
from librsi.sessions import Request, Sessions

# host is the existing registered Host. The evaluator, space, case partitions,
# quotes and hard limits still belong to the host.
spec = host.discovery or DiscoverySpec("offline-v1", "owner")
registered = replace(host, discovery=replace(spec, parallelism=2))
with Sessions(profile_directory, registered) as sessions:
    preview = sessions.plan(Request())
    if preview["ready"]:
        report = sessions.start(
            "experiment-1", Request(expected_plan=preview["root"])
        )
```

The grant permits one or two arms. The default is one and preserves the
existing serialized registration. Changing concurrency changes the plan
identity. Preview performs no provider calls or paid work. Confirmations,
verification, audits, activation and monitoring keep their direct sequential
paths. The owner must arrange any process isolation, hard timeouts and external
cancellation. The thread pool waits for both submitted workers to finish. Authorizing
the pair can buy a challenger observation before the baseline reveals an
infeasible target. Choose the default when baseline feasibility should be
checked before incurring that cost.

## Funding and observations

The registered search quote covers the pair. The controller splits every
maximum equally, including the allowance for memory and the sum of worker
seconds. For evaluations, tokens and model calls an odd last unit belongs to
the challenger. A pair quoted at $6, three evaluations and 8 MB authorizes
$3 and 4 MB for each arm, with one evaluation on the baseline and two on the
challenger. Choose representable decimal quotes. Planning rejects a split that
would change the declared total. An arm cannot borrow a sibling's slice.

Before either callback, the controller reserves both slices and the registered
development identities against the session account. It preserves the required
checks and exploration reserve. The callbacks receive separate operation IDs
and bounded ledgers with a common parent. Unitemized calls cost their full
slice. For an itemized call supply an inclusive `Batch.actual` including an
explicit dollar amount on paid work. The ledger retains any larger measured
minimum. An overrun records the bill and cancels remaining authority.

The invoice adds independent costs once. It conservatively sums both arm
memory peaks even if they occurred at different instants. The second settled
receipt records this shared `peak_mb`. Sequential stages use the largest peak.
Use `sessions.replay(id)["invoice"]` or `decision_card(report)` for these totals.
A crash or disputed bill can leave a partial total. Inspect `unknown` and
`reserved` before treating a figure as final.

Both arms receive only the development cohort for that decision. Only the
registered challenger can receive an approved information pointer. The host's
private session database retains the validated development values needed to
resume in the original case order, any requested diagnostic stage tags, and
the challenger's declared public evidence. It excludes arbitrary extra
observation fields. The session report and decision replay omit the child
observation rows. Keep the session database and its backups private under the
host's retention policy. No additional access to assessment cases is granted.

## Recovery

For round zero the two action IDs are `search:0:baseline` and
`search:0:challenger`. The `search:0` receipt binds both invoices to a local
comparison with no extra charge. Replaying a settled comparison cannot call
either worker again. A missing join can be rebuilt from the two receipts.
Joining requires the exact decision, current session revision and, for a
scheduled session, a current worker lease.

Retry an interrupted unscheduled investigation with the original session ID
and request. A reservation that was never dispatched can still run within
the grant. A dispatched call with no final invoice is never repeated. Obtain
the provider's authoritative inclusive bill and reconcile that child alone.

```python
sessions.reconcile("experiment-1", "search:0:challenger", {"dollars": 2.25})
report = sessions.start("experiment-1", Request())
```

Reconciliation records failure and cost without inferring a score. An
identical bill is idempotent. A conflicting bill or one below the recorded
minimum fails. After cancellation or expiry the host can still reconcile
the bill. An expired scheduled worker cannot publish a comparison. Recover
scheduled work through `run_due` with a new lease.
