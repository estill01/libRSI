# Exchange operations review

I reviewed the local registry, operator CLI, HTTP adapter and Python client in the working tree. I exercised ordinary catalog interactions with the existing test fixtures in temporary local directories, inspected the generated OpenAPI document and compared JSON round trips. No network calls, new studies, live repositories or production credentials were involved. The executable examples below used SQLite 3.53.1 on Linux. Other operating systems and SQLite versions were assessed from source only. File references identify the pre-correction review snapshot.

## Findings to address first

### 1. A metadata-only revision loses contrary evidence for an unchanged comparison

**Reproduced.** Publish the standard package in `tests/exchange_fixtures.py:113–130` and have the peer record `evidence("unfavorable", gain=-.15)`. The default profile returns `hold`. Use `dataclasses.replace(net.item, version=2, title="Copy edit")` and publish again. The new release returns `trial` with zero peer reports. The old version is still accessible as `superseded` with its adverse report. This is a permission to consider a local trial. It does not authorize adoption.

The root includes version and title in `src/librsi/exchange/contracts.py:315–353`. Version approval changes the previous state in `registry.py:269–279`. The reports and retractions are retrieved by exact release root in `registry.py:367–395`. The default replication minimum is zero in `scoring.py:46`. The same issue applies to the retraction hold in `scoring.py:170–174`.

Preserve the exact historical report roots. Flag an unresolved earlier finding when the publisher, method, stage, workload and source cohort are unchanged. Require fresh evidence or a documented reason for resolving the conflict before recommending a trial. Do not count a prior report as a new replication. Test an adverse report, a retraction, and a genuinely new comparison separately.

### 2. A successful backup can leave no persistent copy

**Reproduced on POSIX.** In a fresh temporary working directory, call `net.db.backup(":memory:")` using a fixture registry with records. The call succeeds and the resulting file is zero bytes. The operating system creates a literal file, while SQLite recognizes its special in-memory target. The integrity check passes on the temporary in-memory database, which disappears on close. See `_database.py:154–167,287–292` and `__main__.py:122–124`.

Reject this special destination up front or consistently pass the resolved absolute filesystem path into creation and SQLite. Verify recovery by reopening the persisted file and checking its registry identity and expected log head. Maintain exclusive creation for pre-existing targets. Document a restore drill that stops writers, checks the snapshot before serving it and reconciles later withdrawals and membership changes. A backup carries the original identity and grants. A restored copy should replace the original after reconciliation, never serve as a second independent writable registry.

### 3. Browser and Python can disagree about the same numeric feature

**Reproduced.** Compare packages built with `workload(features={"size": 1.0})` and `workload(features={"size": 1})`. Python equality says the packages are equal, their roots differ and assessing the first release against the second profile reports `("features",)`. Browser JSON serialization of an integral JavaScript number produces `1`, including after parsing `1.0`. This affects exported release JSON and the prefilled comparison. See `contracts.py:187–193,352–353`, `src/librsi/identity.py:81–88`, `src/librsi/discovery/records.py:37–41` and `src/librsi/exchange/static/app.js:72,489,738`.

Before freezing v1, define a cross-language numeric representation for features and test Python-to-browser-to-Python round trips. One option is to encode integral numbers as integers in the exchange feature map, preserving booleans separately. Keep host matching and catalog preparation aligned. Include `1.0`, `1`, `-0.0`, a fractional value and `true`. The existing boolean-versus-integer rejection in `tests/test_exchange_contracts.py:109–120` matters. Earlier discovery evidence has a separate contract and should retain its original encoding.

### 4. Older SQLite installations fail only when approving a package

**Source finding.** The only use of `UPDATE ... RETURNING` in the library is `registry.py:270–276`. SQLite added this syntax in 3.35. A Python version satisfying `pyproject.toml:10` can still link to an older SQLite. Creation and submission can work, then the first approval produces a generic retryable 503 through `_database.py:213–229`.

Select the previous root, then update under the existing `BEGIN IMMEDIATE` transaction. The unique current-version index already enforces one head. Alternatively enforce and explain a minimum SQLite version during registry initialization. Retain the concurrent publication and one-head test in `tests/test_exchange_registry.py`.

### 5. Expired pending history silently changes to withdrawn

**Reproduced.** Submit a pending revision expiring at `NOW + 1`, advance the fixture clock by one second and inspect the publisher's version list. It correctly says `expired`. Submit the next version and the same historical row now says `withdrawn`. Its only event is `submit`. The write frees the sole pending slot in `registry.py:217–222`, while `_state` treats this internal update as an explicit withdrawal at `registry.py:148–150`.

Preserve the reason for closing an expired queue entry through an explicit state or an auditable expiry transition. Test that the original version stays expired after a successor arrives and that the next number remains consumed. The operator should be able to distinguish elapsed time from an intentional withdrawal.

## Operational constraints and product choices

| Area | Current behavior and impact | Suggested coverage or guidance |
| --- | --- | --- |
| Private teams | A distinct actor can curate in the same private organization. A peer report always requires a different organization. Each organization can submit once per root, even after retracting. See `registry.py:252–262,296–324`. | Give a two-person private example and a separate independent-replication example. A single organization cannot satisfy a positive replication minimum without a genuinely independent participant. |
| Multiple registries | `__main__.py:81–110` and `api.py:124–135` serve one database per app. `client.py:51–63` accepts origins only. The UI uses root-relative endpoints at `static/app.js:95`. Publisher names are local to each registry. | Give private and public services distinct origins, such as two loopback ports or two hostnames. Use a separate pinned destination, client and publisher policy per origin. A shared database belongs on one local host with other applications using HTTP. Avoid mounting multiple services under URL path prefixes. |
| Discovery completeness | `bridge.py:60–86` filters after fetching one recent family page. With one eligible package followed by 20 different methods in that family, the 21-item catalog returns zero matches at the default limit and one at limit 21. | Describe this as recent sampling. Provide a bounded page scan or expose truncation when completeness matters. `registry.py:466–487` repeats family and aggregate calculations each page. Family facets stop at 100 without a truncation field. |
| Cost of remote ranking | Each matching listing requires a separate sequential release fetch. `client.py:86–127` opens and closes a connection per request. At the default page size, up to 20 detail reads follow the list request and any initial identity check. | Keep local scoring. If usage grows, consider a bounded batch read for explicitly requested roots, or a pooled transport with a total deadline. Recheck the pinned release before local use. |
| Review feedback | Curator reasons enter the operator log in `registry.py:277–279`. A rejected publisher loses access through `get` and sees only state and timestamp via `versions` at `registry.py:355–366,397–429`. | Explain how a publisher receives feedback and discovers the next version number. Consider a separate publisher-facing decision note if operator events must remain private. |
| Retention | Withdrawal, supersession, rejection, expiration and retraction affect visibility. The corresponding records and original reports persist in SQLite and snapshots. See `_database.py:41–63`, `registry.py:281–294,334–353`. | Distinguish removal from listings from physical erasure. Define snapshot retention, operator responsibility and recovery procedures before accepting contributions. |
| HTTP interoperability | Generated OpenAPI gives basic field types, but omits key limits, enums and destination derivation. `api.py:19,75–89,97–111,274–314` caps requests at 32,768 bytes. A locally valid profile using the maximum method, publisher, feature and dependency lengths encoded to 38,290 bytes on this checkout. | Document UTF-8 byte limits, Unix seconds, allowed choices, query bounds, the destination formula in `contracts.py:149–151` and optional `X-LibRSI-Destination`. Prefer local assessment for large profiles. |
| Host portability | The CLI describes mode 0600 in `__main__.py:32,61–73`. Windows filesystem ACL behavior differs. SQLite WAL is selected at `_database.py:202–205`. Tests currently assert POSIX mode bits in `tests/test_exchange_registry.py:15–20`. | Qualify the POSIX claim, document other platforms' directory permission expectations, and condition the exact mode assertion on POSIX. Verify the database and backup on local filesystems. |

## Existing guarantees worth preserving

Version approval is serialized with the supersession update. Two unique indexes constrain active and pending heads. Sequence pagination avoids duplicate rows when new packages arrive between reads. The client checks pinned destinations and response roots. The registry rechecks membership on each operation. The operator interface remains local. The host still controls local measurement, approval and use. These are sound foundations for small teams, with performance and finding retention caveats above.

## Review snapshot

All five hashes below identify the files read for this report. They are independent of the historical discovery release.

| File under `src/librsi/exchange/` | SHA-256 |
| --- | --- |
| `_database.py` | `7793167ce26064e43ac418eb31694268f3c7c3f5178e42cc50333231d42d5f33` |
| `registry.py` | `77cf2559ed6826316457383c54c5328f8fc52d77f9dfa2c0b5b499002874adb1` |
| `api.py` | `88f7d870c1365de63a913a33411456e52b12006b361fa173a6dde6320107e185` |
| `client.py` | `caf3ce7f7a3673a2a797c1f6189fe9ea6b6bc7b64f4af4ba298713cb24c6bfac` |
| `__main__.py` | `bf3addc30f2de66c465dfaa2ad25a64a23c57d803e79d00973636acc85a6b764` |
