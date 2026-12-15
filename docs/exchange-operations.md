# Operate a libRSI Exchange

Run one server and one local SQLite database per audience. The API and browser use the same transactions. Readers may live on other machines. The machine holding the database controls membership. Start with a small private group and a named operator and curator. The [user guide](exchange.md) explains the evidence model and the [working example](../examples/shared_learning.py) drives the entire workflow over loopback.

## Set up a private group

From the checkout or extracted source distribution in a fresh environment, install `python -m pip install '.[server]'`. Use an operator-only directory outside source control. The following example creates an empty private group, two application identities and one curator.

```bash
umask 077
mkdir -p team
python -m librsi.exchange init team/registry.sqlite --name "Application research"
python -m librsi.exchange info team/registry.sqlite > team/identity.json
python -m librsi.exchange grant team/registry.sqlite first --organization lab --role contributor --output team/first.key
python -m librsi.exchange grant team/registry.sqlite second --organization lab --role contributor --output team/second.key
python -m librsi.exchange grant team/registry.sqlite editor --organization lab --role curator --output team/editor.key
python -m librsi.exchange serve team/registry.sqlite
```

The default address is `http://127.0.0.1:8700`. Choose **Connect**, then enter the key for the intended role. Browser membership lasts in page memory until disconnect or reload. Review the signed-in actor when switching accounts. For unattended clients, distribute just the correct key, operator-provided origin and `destination` from `info` to each application through your normal protected configuration channel. Each identity should have its own working directory and journal.

```python
import json
from pathlib import Path
from librsi.exchange import Client

identity = json.loads(Path("team/identity.json").read_text())
source = Client(
    "http://127.0.0.1:8700",
    destination=identity["destination"],
    token=Path("team/second.key").read_text().strip(),
    timeout=5,
)
who = source.identity()
assert who.member and who.member.actor == "second"
print(who.registry.name, source.browse().total)
```

A client accepts HTTPS origins or HTTP on literal `127.0.0.1` and `[::1]` only. Use one origin per service. The client uses direct connections without redirects, ambient credentials, automatic writes or implicit retries. Set an outer time budget for scans. The timeout applies to individual network operations.

| Role | Scope |
| --- | --- |
| Reader | Browse published packages, history and assessments |
| Contributor | Also submit versions, see own pending items, withdraw own packages, contribute or retract own reports |
| Curator | Also see pending submissions, approve or reject them, withdraw published content and retract reports |
| Operator | Local database administration including keys, audit and backups. There is no remote administrative endpoint. |

A single owner can operate both application and curator identities privately. A distinct actor must review each submission. Give a private sibling its own actor under the same organization. Its trial can warn other applications without counting as independent corroboration. Outside organizations each have one report per comparison. An organization ID is an operator assertion about independence. Do not manufacture outside identities to increase a score.

## Run a separate public collection

Create a second database and a separate origin. Do not use a copy of private state.

```bash
python -m librsi.exchange init public/registry.sqlite --name "Open methods" --public-read
python -m librsi.exchange serve public/registry.sqlite --port 8701
```

Anonymous users can now read published evidence on that origin. Publishing still needs membership, an explicit disclosure assertion and curator approval. The curator must belong to a different organization from the publisher. Public reports also require an outside organization. The audience is permanent. A private package cannot be submitted unchanged to a public registry. Prepare a new contribution under a distinct grant and review the content again.

For Internet-facing use, keep Uvicorn on loopback behind a maintained HTTPS reverse proxy. Terminate TLS with a valid certificate, forward the original path and bearer and destination headers, limit request size and rate, and disable caching of registry responses. Keep logs free of credentials, bodies and confidential search text. Set an upstream request timeout and monitor errors and local free space. The optional `--behind-tls-proxy` allows binding a private interface for an isolated proxy network. It does not enable TLS. Keep the upstream port private.

**Operational boundary.** This is a small, single-host service. SQLite uses WAL on a local filesystem, with concurrent readers and one writer. A network-mounted SQLite file, multiple active replicas and unmoderated registration are outside this deployment model. The operator is trusted to establish affiliation, handle complaints, check distribution rights and set snapshot retention. Before public use, define data governance, abuse handling and an incident contact. The example server does not verify scientific claims or guarantee availability.

### Linux service

[deploy/exchange/librsi-exchange.service](../deploy/exchange/librsi-exchange.service) runs as an unprivileged `librsi` user and group. Install the server extra into a dedicated virtual environment at `/opt/librsi` using a system Python outside any home directory. Create `/var/lib/librsi-exchange` owned by that account with mode `0700`. Initialize `registry.sqlite` there and issue keys as that account. Never make a public demo the operational database.

After reviewing the unit, a Linux administrator can use the following commands on a systemd host.

```bash
systemd-analyze verify deploy/exchange/librsi-exchange.service
sudo install -m 0644 deploy/exchange/librsi-exchange.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now librsi-exchange.service
curl --fail http://127.0.0.1:8700/ready
```

The unit checks the audit chain before serving. `GET /health` reports liveness. `GET /ready` also opens the configured database, checks its identity and queries the package table. Use monitoring for the proxy, storage, expiring keys and refresh failures separately. A green readiness check does not certify the contents or provide a recovery point.

## Review and retire a release

- Use a stable publisher and slug. Start at version 1. Each distinct submission consumes the next integer even after rejection, expiry or withdrawal. A publisher may have one pending and one current version of a name. Repeating the exact request returns its current state. A previous publication remains current until its successor is approved.
- Review the operational description, matched comparison, grouping, consent, stated limits, rights, sample sizes, failures and operational deltas. Verify that no private data is present, including in descriptions, labels, coarse context or rare combinations. Hashes of predictable IDs need not be anonymous. Use opaque group commitments. Require appropriate aggregation and attribution under your local policy.
- Approve the pinned version or reject it with a reason. The reason stays in the operator log. Provide feedback to the publisher separately. The version history lists consumed numbers for the owner and curator. Other users see available published versions. Superseded versions remain inspectable until removed or expired and cannot fund a new trial.
- Record every attempted comparison, including adverse results. Reports apply to an exact destination, publishing organization, method, stage and workload contract. Rewording or renaming a package cannot reset contrary evidence. Within a comparison, each private sibling and each outside organization may report once. The publishing actor cannot directly replicate its own release. A comparison accepts at most 128 reports including withdrawn ones.
- Measure each replication on fresh groups at or after the original package submission. A later description change preserves the report's original measurement time. Publisher cohorts remain ineligible for replication after withdrawal, rejection or expiry. The registry treats a duplicate accepted by an older version as missing evidence that blocks eligibility. It preserves the original record.
- A new report can suspend previously approved advice at refresh. If a report is withdrawn, or its originating release expires or is withdrawn, the missing evidence remains visible as a blocking count. Reissued identical comparisons retain that gap. A genuinely changed method or workload needs a new comparison and evidence.
- Withdrawing, retracting and revoking keys are distinct operations. Revoking a key ends access. Withdrawing content ends availability. Neither erases historical records, backups or previous downloads. An origin grant change must reach the registry through an authorized withdrawal or reconciliation.

### Optional portable applicability checks

The [portable graph guide](exchange-portable.md) covers local use and publication. Only the original contributor can submit a graph for an active package. Confirm the same terms, destination and permission for every graph revision. Check the calculations, definitions, dependencies, assumptions and limits before reviewing the exact graph pin. Use a separate curator as for package review. Only a curator or the contributing publisher can read pending graphs. Sample registries cannot serve this extension.

The first authorized submission adds an optional table and index to the existing schema 1 database. Backups and the operator event log include the extension. A package can have one pending graph and one current graph. Version numbers start at 1 for each exact package, including a successor package, and advance even after rejection or withdrawal. Approving a successor retires the previous graph. Withdrawing a graph never restores an older revision. Retiring or expiring the parent immediately ends graph availability. Keep private receipt inputs out of registry requests.

## Key rotation and recovery

`grant` outputs the key to a new file only. File mode is `0600` on POSIX under the normal owner umask. On other platforms restrict access using filesystem ACLs. Only key digests are stored. A grant lasts 30 days by default and `--days` accepts 1–365. Renew by issuing a replacement to a new file, confirming use and revoking the old key by the full returned `key_id`. Omit `--key-id` to invalidate all of an actor's keys. An actor cannot move between organizations.

```bash
python -m librsi.exchange keys team/registry.sqlite
python -m librsi.exchange events team/registry.sqlite --after 0 --limit 100
python -m librsi.exchange verify-log team/registry.sqlite
python -m librsi.exchange backup team/registry.sqlite team/snapshot.sqlite
python -m librsi.exchange verify-log team/snapshot.sqlite
```

Use a new destination per backup. The SQLite backup API copies a consistent database and performs a structural integrity check. A snapshot includes outstanding grants and withdrawn data. Keep it private, encrypted at rest and separate from the active host. Record a verified event head and snapshot digest separately. `verify-log --expected HEAD` requires that checkpoint to appear in the continuous log and prints the current head. To identify an exact copy also compare the current head and snapshot digest. This local hash chain is useful for reconciliation. It is not an independent signature.

For a restore drill, stop all writers, preserve the old database and its sidecars, verify the saved snapshot, copy it into a new empty private directory and run `info` and `verify-log` there. Check the audience and a known package. Reconcile every grant change, withdrawal and report since the backup before reconnecting clients. In doubt, revoke restored keys, issue replacements and keep the service isolated until the missing decisions are resolved. Never run two writers on diverging copies of the same audience. Snapshot before upgrading and rehearse restoration. This version accepts schema 1 only.

## JSON API v1

`GET /openapi.json` describes request and response records for the configured audience. All routes are relative to the serving origin. Send `Authorization: Bearer <key>` for protected calls and `X-LibRSI-Destination: exchange.<visibility>.<id>` to pin the intended registry. The optional header is checked on each request. Derive it from the operator's `info` or `GET /v1/registry` response. The HTTP client checks returned package IDs and destinations.

| Method and path | Input |
| --- | --- |
| `GET /v1/registry` | Stable registry identity and current member or anonymous public reader |
| `GET /v1/packages` | Optional `q`, `family`, `publisher`, `view=published\|mine\|pending`, `limit` from 1 to 48 and `before` |
| `GET /v1/evidence` | Required `family`, optional `before` and `limit` from 1 to 12. Batches include current reports. |
| `GET /v1/packages/{root}` | Exact release and current reports |
| `GET /v1/packages/{root}/knowledge` | Current graph, registry and release. Optional `expected_root` graph pin or `pending=true` for review |
| `GET /v1/versions/{publisher}/{name}` | Visible version metadata. Optional `before` version and `limit` from 1 to 100 |
| `POST /v1/packages` | `package` and `disclose=true` |
| `POST /v1/packages/{root}/review` | Boolean `approve` and `reason` |
| `POST /v1/packages/{root}/withdraw` | `reason` |
| `POST /v1/packages/{root}/knowledge` | `knowledge` bound to the exact package and `disclose=true` |
| `POST /v1/packages/{root}/knowledge/{pin}/review` | Boolean `approve` and `reason` for that graph pin |
| `POST /v1/packages/{root}/knowledge/{pin}/withdraw` | `reason` for withdrawing that graph pin |
| `POST /v1/packages/{root}/replications` | `evidence` and `disclose=true` |
| `POST /v1/packages/{root}/retract` | Reporting `actor` and `reason` |
| `POST /v1/packages/{root}/assess` | `profile` only. No local measurement, approval or deployment. |

Use uncompressed UTF-8 `application/json` with one object, unique field names and a 65,536-byte body limit. Times are whole UTC Unix seconds. Roots are lowercase SHA-256 hex strings. Use `Package.root(publisher)` on normalized data, since hashing a formatted JSON file gives a different value. The root covers the immutable package and publisher. The full release can change as reports arrive. Terms are `internal` for private groups, `CC-BY-4.0` or `CC0-1.0`. Reasons are plain text up to 256 characters. The schema has no fields for roles, prompts or authorization. Review free text before sharing.

Successful requests return 200. The v1 endpoints return an `error` message for declined requests. Check 401 for membership, 403 for role, 404 for unavailable or hidden records, 409 for conflicts, 410 for retired content, 413 for size, 415 for format, 422 for invalid input and 503 for storage unavailability. Confirm a timed-out operation through its pinned identity and history before retrying. Use the returned cursor instead of guessing page numbers. The web family picker shows up to 100 filtered families. Use `family` directly for larger catalogs.
