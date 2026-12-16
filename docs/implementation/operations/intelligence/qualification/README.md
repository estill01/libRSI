# Independent qualification handoff

**L14 and L15 are open.** [The operator worksheet](operators.md) separates
the two decisions. Copy it to each owner's private review space. Nobody
needs a language model to check L14. L15 includes an actual model arm on
permitted workloads. Neither the example below nor the [synthetic study](../strategies/README.md)
can supply independent approvals or field outcomes.

## From contribution to correction on three installations

The [controller](rehearsal.py) runs the server on a temporary private
loopback registry. Separate installations of the public wheel act as
[producer and recipient](participant.py). They communicate over the
Exchange API. Only the registry process opens its database. Each party
reopens its own store in new processes. The same controller and operating
system account control the local roles and the generated grants. These
are synthetic roles, including the curator. This exercise cannot establish
independent operation, independent permissions or remote authentication.

1. An author measures 64 generated pairs. The curator checks the complete
   submitted package, including terms, destination and evidence, against
   the [metered control](../metered/publication-v1.json). A reader cannot
   fetch the pending submission. The curator then checks and reviews the
   exact attached graph separately.
2. The recipient pins the registry, package, graph and current publication.
   It refuses the high setup cost and the operating cost veto. A fresh,
   affordable comparison measures 1,560 microUSD saved per batch with a
   950/1,000 quality floor. A separate shifted panel breaches the floor
   on all 64 batches. The host issues a short advice lease only on the
   eligible trial. No operational change occurs.
3. A separate synthetic grant lets a sibling application report only
   the shifted aggregate. The client refuses a submission without explicit
   disclosure consent. A same-organization warning carries **zero outside
   corroborations**. It still changes the release snapshot, invalidates
   renewal and leaves the published conclusion unresolved. Both historical
   measurements survive reopening.
4. The author narrows the limitations in version two in response to that
   report. The curator checks the new package and attachment. Neither the
   procedure nor the publisher's original evidence changed. The adverse
   report follows the comparison across versions, including attribution
   to its original package. A new recipient screen retains the incumbent.
5. The source revokes one underlying grant. The author explicitly
   reconciles both contributions. Requests for either attached publication
   now receive HTTP 410 and the reader still cannot renew the lease.
   Withdrawal cannot recall data already disclosed.

The first three screens use the same economic controls as the embedded
metered study. The fresh recipient budgets a **fourth screen before any
trial** so it can review a correction. The three-screen policy refused
the additional request. At 64 groups and two planned looks the simultaneous
radius is `3,000 × sqrt(2 × ln(4 × screens / 0.05) / 64)` microUSD. Four
screens give 312,289 forecast and 72,289 conditional net microUSD, rounded
over 1,000 uses. Three screens give 344,457 and 104,457. The change prices
uncertainty. The observations and fees are identical. This conditional
projection uses a different horizon and pricing policy from L13.

## Inspect the saved evidence without contacting a server

[Exact publications and build profiles](archive-v1.json) · [Stable decisions](rehearsal-v1.json) · [Offline reader](replay.py)

Run from the repository root using a base installation from the
[public build recipe](../transfer/README.md). The archive has SHA-256
`91514c132209476de73228cef7b00a3d89ef39f7034c430d1af52cccde3b8b14`.
The reader verifies the three publication snapshots, attachment and
evaluation identities, private audience, report origin and version change.
The decision record separately retains the observed withdrawal responses.
A byte comparison cannot reproduce an online withdrawal or authorize use.

```bash
dir=docs/implementation/operations/intelligence/qualification
python -IB "$dir/replay.py"
```

## Run a new synthetic rehearsal

Use the [two-client procedure](../transfer/README.md) first, retaining
`work` and its source archive, clients and wheel. The third installation
adds the locked server extra. The subject is revision
`40dd9c51320285e9fce80d5f015b27039d711853` in all three roles. Use the
current checkout of this harness outside the installations.

```bash
set -eu
umask 077
dir=docs/implementation/operations/intelligence/qualification
uv export --project "$work/src" --locked --no-dev --no-emit-project --extra server -o "$work/server.txt" >/dev/null
uv venv --python 3.12.14 "$work/server"
uv pip install --python "$work/server/bin/python" --link-mode copy --require-hashes -r "$work/server.txt"
wheel="$work/wheels/librsi-0.3.0-py3-none-any.whl"
uv pip install --python "$work/server/bin/python" --link-mode copy --no-deps "$wheel"
uv pip check --python "$work/server/bin/python"
"$work/server/bin/python" -IB "$dir/rehearsal.py" \
  --producer "$work/producer/bin/python" --recipient "$work/recipient/bin/python" \
  --wheel "$wheel" --bindings "$work/archive.json" > "$work/decisions.json"
cmp "$dir/rehearsal-v1.json" "$work/decisions.json"
sha256sum "$work/archive.json"
```

The stable decisions SHA-256 is
`3215925afe3f8b262e16e65848fd5f4da22d6c0bff9aaf27ed70529c9bf2f841`.
Preserve the **fresh** archive digest separately at creation. The registry
receives a new destination on every run. Package, report, graph and
publication roots must change. An independent reviewer can run
`replay.py --archive PATH --expected SHA256` with a separately received
digest. The registration, publication and observations here are generated
examples. Never pass private credentials, workloads or live service
addresses to this harness.

For local development with the server extra, `python -IB "$dir/rehearsal.py"
--development` exercises separate processes on one installation. The
archive records no installed builds in that mode. The installed reader
refuses it. See the [focused checks](../../../../../tests/test_intelligence_qualification.py).

## Follow two generations of dependent findings

The [lineage check](lineage.py) uses two isolated client installations and
the same original tariff as the [installed transfer](../transfer/README.md).
The expanded audience changes the original native findings. Use the
[separate pins](lineage-pins-v1.json) for this scenario. Each source has
its own catalog and signing key. The two sources and the first derivative
author run on one installation. The downstream reader runs on the other.
One controller provisions the verification keys on local pipes at startup.
All roles restart between phases.

The first author receives two original measurements and contributes a fresh
eight-pair comparison, binding both parents before capture. The reader
needs its own current access to **each original** and a fresh response from
`Library.respond_derivative`. It checks the two independent sources on
their own. Adding a shared descendant connects the two evidence groups.
The full manifest thus counts as one group and never increases support.
The reader measures eight new pairs and binds its own local result to
all three inputs.

| Phase | Findings offered by live issuers | Blocked in incoming pack | Blocked including local result |
| --- | --- | ---: | ---: |
| Receive and reopen | Both originals and first derivative | 0 | 0 |
| Revoke one original's grant to the first author only | Both originals | 1 | 2 |
| Receive an authenticated correction notice in the local harness | Both original grants still answer | 2 | 3 |
| Withdraw the corrected original at its source | Unaffected replication | 2 | 3 |

The correction identifies a different, twelve-pair product. It replaces
neither the reader's historical measurements nor its current approvals.
The trusted controller conveys the correction. Operators must authenticate
such notices separately in the field. The reader replays its historical
gain of 1,560 microUSD per batch throughout, even after further use is
blocked. No real deployment or independent qualification follows.

Run with the two clients and wheel prepared above. Omitting all three
arguments gives a development replay on one installation. The
[stable output](lineage-v1.json) contains no build approval.

```bash
"$work/recipient/bin/python" -IB "$dir/lineage.py" \
  --producer "$work/producer/bin/python" --recipient "$work/recipient/bin/python" \
  --wheel "$wheel" > "$work/lineage.json"
cmp "$dir/lineage-v1.json" "$work/lineage.json"
```
