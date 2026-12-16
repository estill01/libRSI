# Share a finding between two applications

**Try it locally.** In a checkout with the server extra installed, choose
**Share a discovery between two applications** in the Observatory demo catalog, or run the
same demonstration in a terminal.

```sh
python -m pip install '.[server]'
librsi demo network
librsi observe
```

The demonstration starts a private registry on a temporary loopback port.
It uses real HTTP, two application identities with separate SQLite journals
and budgets, and a third identity for review. Both applications run in the
same process. No AI model, remote connection or existing credentials are
needed. A new run creates a fresh registry. The supervisor stops the server
and removes the temporary databases, including after cancellation. The local
history retains the aggregate observations for replay. Reopen a run with
`librsi demo --report RUN_ID`. To repeat a command safely, choose a stable
`--request-id` on the first invocation and reuse it in the same workspace.

## What to look for

Each box holds 24 units of weight. The paired Exchange comparison uses a
baseline that packs the most valuable items first. The challenger starts
with the greatest value per unit weight.
An exact solver scores both rules as fractions of the best possible value.

| Stage | What happens | What the registry receives |
| --- | --- | --- |
| A investigates | A screens 16 orders, then checks the challenger on 512 fresh orders. The lower confidence bound must exceed 10 percentage points. | A submits the method, workload contract, aggregate, limitations and a data-only capacity check. A separate curator approves the package and the check. |
| B discovers | B pins the graph and replays two checks. A fact with the same numeric value and a different definition fails. With the matching definition B requires a five-point gain and a positive forecast to fund a trial and follow-up. | A family query and requests for the package and rule. |
| B verifies | B compares both rules on 512 new orders. A separate grant lets the next Discovery session use advice. There is no deployment. | No private orders, individual scores, budget or trial result. |
| Conditions change | One valuable item now fills the entire box. A small, dense item can displace it. B rechecks on 512 fresh orders, revokes advice after the loss and refuses renewal. | Only the authorized aggregate for the adverse follow-up. |
| A withdraws | The report puts recommendations on hold. A revokes a catalog grant and explicitly reconciles it. B confirms withdrawal by checking the prior package. | A withdrawal request. Copies already downloaded cannot be recalled. |

A focused run measured **+24.84 points** at A, **+24.10 points** on B’s
first test, then **−91.58 points** after the change. The capacity check
continued to pass. The highest-value item filled the box while a denser
item was lighter on 20 of B’s original orders and all 512 shifted orders.
That pattern suggests a condition to test on new orders. It does not prove
causation. Orders are generated, scores are measured, and projected dollar
benefits depend on assumptions. Both applications belong to one organization.
The report counts as one internal observation and zero outside replications.

## Follow the advice into an experiment

B has two fixed options and a one-round allowance. Discovery chooses the
first experiment from local estimates and any permitted advice. Each session
uses fresh orders and compares its selected method with **input order**. The
paired trials above estimate the difference between methods. The separate
sessions demonstrate a change in search order under the lease. They cannot
isolate its incremental benefit.

| Session | First selection | What happened | Evaluations | Simulated cost |
| --- | --- | --- | ---: | ---: |
| Before permission | Highest value | Passed confirmation, verification and closing audit | 96 | $0.48 |
| Under advice | Value per unit weight | Recorded Exchange as the advice source and passed all three checks | 96 | $0.48 |
| After withdrawal | Highest value | The shifted baseline already achieved the optimum. Search stopped before scoring the candidate. | 12 | $0.06 |

Historical exports cover the original 3,104 evaluations at $15.52. With
these three local decisions the same scenario measured **3,308 evaluations
at $16.54**, under a cap of 3,392 at $16.96. No provider fees were incurred.
The Exchange trials and local Sessions have separate allowances. The trial's
conditional return excludes additional downstream experiments.

The [measurement counters](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/transfer/measurement.md)
record 1,024 prepaid and 1,024 returned calls in each recipient window.
Both loops settled before B reviewed the evidence. The monitor's
`withdrawn=false` records the state at loop exit. The subsequent
`Agent.audit` establishes withdrawal and the refusal of a new lease
confirms its effect. Reopening a [session decision](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/sessions.md)
shows the historical source of advice without granting permission.

For the implementation see the [demonstration](../src/librsi/observatory/_network_demo.py)
and [packing workload](../src/librsi/observatory/_packing.py). The
[three-application example](../examples/shared_learning.py) additionally
compares the resulting discovery choices on common final evaluation cases.

## Connect separate installations

Network participation is off by default. Each installation needs its own
trusted registry origin, the exact destination supplied by the operator,
and permission for the task family it will query. For a private network give
each application a distinct actor and key. Keep each key in a protected
file outside source control and Observatory history. Keep the registry
database on the operator’s machine.

1. On the registry host, follow [Set up a private group](exchange-operations.md#set-up-a-private-group)
   to initialize a registry and issue keys for `first`, `second` and `editor`.
   Use the `destination` field from `team/identity.json`.
2. For separate machines, expose the registry through a trusted HTTPS origin
   using the [operator guidance](exchange-operations.md). HTTP is allowed only
   on a literal loopback address such as `http://127.0.0.1:8700`. Keep each
   Observatory local. Distribute only the correct key and configuration to
   each installation through a protected channel.
3. On the second application host, adapt these settings. Replace the
   example origin and destination with the operator’s actual values.
   The built-in factory provides inspection only, even with a contributor key.

```sh
export LIBRSI_EXCHANGE_ORIGIN=https://registry.example.org
export LIBRSI_EXCHANGE_DESTINATION=exchange.private.REPLACE_WITH_OPERATOR_ID
export LIBRSI_EXCHANGE_FAMILY=packing
export LIBRSI_EXCHANGE_ACTOR=second
export LIBRSI_EXCHANGE_KEY_FILE="$HOME/.config/librsi/second.key"
librsi observe --network-factory librsi.observatory.network:from_environment
```

On the first application host set the same origin, destination and family,
then set its own actor and key file. For anonymous reading from a public
registry omit both actor and key file. `LIBRSI_EXCHANGE_INSTANCE` optionally
sets a local display name. The key is resolved on an explicit operation.
Rotating the file does not require putting a key into the browser.

Open **Network** and choose **Connect**. An empty registry has no findings.
Use **Refresh** to check for updates, corrections, retractions and retirement.
The view covers the newest 12 publications in one family. A partial result
means additional pages exist. When the host has registered a verification
for a specific public package outside that page, connecting or refreshing
can also look up that digest. This keeps the pinned comparison available
as the registry grows. A local undisclosed draft is excluded from this
lookup. Use [Exchange](exchange.md) or
[Watch](exchange-watch.md) for larger scans and durable change notifications.
The adapter rechecks previously visible items that leave the page. A missing
list entry alone cannot establish withdrawal. Changes compare consecutive
snapshots within the current connection.

Snapshots become stale after five minutes or a failed refresh. A clock rollback
also blocks action. A stale recommendation moves to `hold`. Refresh before
acting. Missing local credentials or a registry refusal clear the private
snapshot when the connection is checked. **Disconnect** drops
the snapshot and stops subsequent requests and measurement callbacks.
A request or callback already in progress can finish. Inspect the original
journal and registry after an interrupted submission. Membership revocation,
withdrawal of a publication and terminating a local study are separate
operations. A restart begins disconnected.

## Attach local policy, verification or publication

Use a trusted **installed Python module** for a custom factory. Observatory
calls it with no arguments at startup. Keep initialization local. Do not
perform network requests, experiments or disclosure in the factory. Each
capability below is optional. A receiving application can register just a
profile for local applicability checks.

```python
# myapp/exchange.py
from librsi.exchange import Recipient
from librsi.observatory.network import Network, Verification

def connection():
    # These are application-owned registrations and protected configuration.
    from myapp.local import policy, target, fresh_panel, measure, budget, grants

    return Network(
        instance="Dispatch",
        origin=policy.origin,
        destination=policy.destination,
        family=policy.profile.workload.family,
        actor="second",
        credential=policy.read_key,
        profile=policy.profile,
        verification=Verification(
            root=grants.package_root,
            recipient=Recipient(policy.journal, profile=policy.local_profile),
            host=target,
            trial_id=grants.trial_id,
            panel=fresh_panel,
            basis="recorded",
            measure=measure,
            ledger=budget,
            valid_until=grants.expires_at,
            permitted=grants.still_permitted,
        ),
    )
```

```sh
librsi observe --network-factory myapp.exchange:connection
```

This example shows the adapter boundary. The application supplies the
objects in `myapp.local`. Register an existing [Exchange host](exchange.md#apply-a-lesson-through-discovery)
with a durable catalog and recipient at the same path and profile. The
local `Profile` sets metric, baseline, context, allowed methods, publishers,
terms, study bases, economic assumptions and evidence thresholds. A match
permits the host to consider a trial. Without a profile the finding is
`unassessed`.

A verification grant names one package digest, one stable trial ID, a
fresh independent `Cohort`, its true evidence basis, a host measurement
function, an authorized `Ledger` and an expiry in Unix seconds. The optional
`permitted` callback returns a Boolean and must be cheap to recheck. Only
one trial can be registered per adapter. Use a published digest the host
authorizes the registry to see. A queued plan belongs to one reviewed
snapshot. Refreshing, disconnecting, losing permission, exhausting the
budget or changing the evidence can stop it before prepayment.

A trial ID can identify only one combination of package, host, profile,
panel and evidence basis. Reopening a journal with that ID and different
inputs shows `conflict` and blocks work. Inspect the original record and
choose a new ID and fresh cases for a genuinely different comparison.
The native recipient still enforces its own duplication and overlap rules.

The local `Recipient` prepays both arms and the fixed trial price.
`prepaid_usd` records that charge. The host remains responsible for actual
external invoices and callback idempotence. An interrupted reservation stays
spent. Inspect `Recipient.history()` before attempting recovery. A committed
local `Recipient.revoke` stops future measurement dispatches, including after
a pause. The optional host grant is checked before and after each callback
and around the final review. Losing it during measurement stops the trial,
even on the last callback.

During verification, `Network.view()["verification"]["measurement"]`
reports aggregate [callback counters](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/transfer/measurement.md).
It uses `MeasurementProgress.cached()`, which never opens a journal,
rechecks a grant or calls the host. A blocked callback can remain
`outstanding` after withdrawal. Read `withdrawn=null` as unknown.
On return the next dispatch check observes the revocation. The terminal
counters then distinguish calls that returned, calls that failed and
prepaid calls that were suppressed. A failure includes an arm whose
permission ended before it could return an authorized measurement.

The live run journal retains progress at admission, at bounded intervals
and on exit. Successful study records include `evidence.measurement`.
A replay of an existing study has no new counters and zero new usage.
Refreshing or reopening a connection reconstructs durable trial status
without guessing callback counts. A disconnect removes the private
snapshot. Read the live run history for earlier counts.

In the [focused integration checks](https://github.com/estill01/libRSI/blob/main/tests/test_observe_network.py),
revocation before the first dispatch suppressed all 512 prepaid calls.
Revocation during the first callback let that call return and suppressed
511. Supervisor cancellation at the same boundary preserved the same
charge and counts while leaving the local study unrevoked. Neither
interruption produced a completed trial result.

Registry access is checked again for the final review. A withdrawn or
superseded publication, or a grant that ended after measurement, yields
an explicit `hold` while retaining the local aggregate and invoice.
Reports received during measurement are included in the final assessment.
A `complete` receipt records a finished measurement. Only the separate
review determines eligibility. No trial automatically publishes a result,
approves advice or deploys a change.

The live adapter uses the v1 package and profile workflow. For separately
pinned computable rules, local facts, advice leases and monitoring windows,
use the [recipient agent](exchange-recipient.md) as in the demonstration.
Its grants and private journal stay with the host.

For a publishing application prepare a [catalog contribution](exchange.md#publish-a-useful-package)
under an expiring grant to the exact audience. Register
`publication=Submission(catalog=catalog, contribution=lesson)` from
`librsi.observatory.network` on that application’s `Network`. Review the
complete package, terms, destination and digest locally. Explicit disclosure
submits only that draft for separate curator review. The catalog grants are
rechecked at dispatch. On reconnect the adapter checks up to 48 active
submissions belonging to the contributor without sending an undisclosed
draft's name or digest. An older, rejected or withdrawn draft can appear
available after a restart. With explicit publication permission the
adapter checks the digest before upload and stops if the registry already
knows the package or reports its retirement. Keep the original local manifest for
`lesson.reconcile(catalog, writer, root=published_root)` if authority ends.
Send replication evidence only under its own explicit permission through
`Client.replicate`.

## Programmatic operation

`Network.view()` and `Network.plan(request)` use in-memory state only.
`Network.update({"action": "connect"})`, `refresh` and `disconnect` are
the explicit connection controls. The verification request is
`{"action": "verify", "root": approved_root}`. A trusted caller can submit
the returned plan to an Observatory supervisor. Publication requires
`{"action": "publish", "root": approved_root, "disclose": True}`.

The local HTTP equivalents are `GET /api/network` for status and
`POST /api/network` for connection changes and publication. Launch a trial
through `POST /api/runs` with a stable `submission` string and the verification
request under `network`. Use the local Observatory action key for POSTs.
These operations accept no registry URL, credential, executable, panel or
budget supplied by the browser. GETs, replay and report export never call the
registry. Keep aggregate reports private unless authorized for redistribution.
