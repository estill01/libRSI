# Should a recipient use another host's discovery?

A synthetic inference service runs a cheap first pass and forwards uncertain
requests. Two sources save 1,800 microUSD per 1,000 requests. The recipient
forwards more requests and measures **1,560 microUSD** of savings. Under its
standard contract it accepts the method for a generated batch. A costlier
installation or a better local contract changes that decision.

[Source controls](../metered/README.md) · [Installed run](installed-v1.json) · [Independent checks](../../../../../tests/test_intelligence_transfer.py) · [L12](../../graph.html#L12) · [L22](../../graph.html#L22)

## Follow the decision

1. [Two producer journals](producer.py) each record eight disjoint generated
   pairs and a separate audit probe. Each [comparison](experiment.py) captures
   a native finding and a replayable product under a distinct source grant.
   Reusing an identical audit report would give the findings shared ancestry
   and interfere with independent withdrawal. The tariff and procedure stay
   the same. The underlying panels and their audit commitments differ.
2. [The reader](recipient.py) checks the product, finding and manifest against
   [trusted pins](pins-v1.json). It imports through a live issuer and registers
   both products in one explicitly mapped pack. It rechecks the conditions
   using the recipient's own facts. Missing quality, an incompatible audit or
   a minimum bill withholds the comparison. Worse fees or inadequate quality
   refute the claim. The reader requires two eligible evidence groups.
3. The host allows 64 new pairs, then 64 on a separate shifted panel.
   It charges a bounded ledger once per pair. At 955 correct answers the
   local trial clears the 950 floor. At 949 the shifted trial breaches
   every batch. The shift has no usable aggregate gain. The two panels
   together cost 0.128 synthetic USD for 256 arm evaluations.
4. [Three counterfactual price schedules](decision.py) reprice the same
   successful comparison. A local volume contract charges ten microUSD
   for each full call with unchanged answers. The host permits a single
   batch under the standard decision. A new local product binds both
   parents before capture. Its ordinary export and a contribution to a
   third party without the required grants both fail.
5. Both processes restart at every transition. A new signed challenge is
   required for each use. Expiry, a different destination, purpose or
   revision, replay, a wrong verification key and disconnection each hide
   the affected finding alone. Withdrawing one original blocks that member
   and the derivative. The independent replication stays visible until
   its share is revoked. The recipient falls back to direct inference.
   The original comparison still replays as improved. Observatory
   projections verify the historical assessment, prices and changed
   eligibility against the retained records without issuing a new trial.

For an illustrative 1,000 further uses, the recipient computes
`1,000 × (1,560 − 100) − 100,000 − 64,000 − setup` in microUSD. The first
deduction covers ongoing overhead, then acquisition and one replication.
The bulk alternative uses `1,000 × (12,000 − 10,000) − 64,000`. Stopping is
worth zero. The other panel is a separate stress test. Neither the
producer's research costs nor that stress test enter the price of an
individual replication. The audit probes and sandbox checks have no
additional study fee. These are conditional projections at fixed prices.

| Host contract | Cascade net (microUSD) | Best decision |
| --- | ---: | --- |
| Standard setup of 50,000 | 1,246,000 | Try the cascade on the sandbox batch |
| Setup of 1,600,000 | −304,000 | Keep the incumbent |
| Standard with local volume pricing | 1,246,000 | Prefer local at 1,936,000 |

## Run it

Use the public lock and Python 3.12 from the repository root. The development
command uses separate processes with one interpreter. It compares every
phase with the saved vectors and emits an empty `installed` map.

```sh
dir=docs/implementation/operations/intelligence/transfer
python -IB "$dir/run.py"
python -m pytest -q tests/test_intelligence_transfer.py
```

**Installed matrix v1.** Both roles use the exact source revision
`40dd9c51320285e9fce80d5f015b27039d711853`, libRSI 0.3.0 on Linux x86-64,
CPython 3.12.14 and uv 0.13.9. Each has its own non-editable copy of 100
distributions. [Build pins](build-v1.json) cover the Git archive, wheel,
Python tree, portable evaluator, complete 510-file package and sorted
distribution names and versions. A second run using one installation
for both roles and a separate check with a changed dependency inventory
were refused. The wheel build is sensitive to the process umask. A build
with 022 retained the same package tree but failed the archive identity
check. Keep that artifact out of the installed trial.

Reproduce from a trusted copy of this harness and a repository with the
pinned commit. Use a fresh private working directory. Keep this harness
outside the wheel. The receiver checks the wheel against the independently
supplied build record before running the experiment.

```bash
set -eu
umask 077
dir="$PWD/docs/implementation/operations/intelligence/transfer"
work=$(mktemp -d)
mkdir "$work/src"
git archive --format=tar -o "$work/source.tar" 40dd9c51320285e9fce80d5f015b27039d711853
cd "$work"
echo 'aef0f2226bb757968b6289599880619bc43e2f5e6707a800426eeed040e98a1e  source.tar' | sha256sum -c -
tar -xf source.tar -C src
uv venv --python 3.12.14 builder
uv pip install --python builder/bin/python build==1.6.1 setuptools==84.2.1 wheel==0.48.0 packaging==26.4 pyproject-hooks==1.3.0
SOURCE_DATE_EPOCH=1797292800 builder/bin/python -IB -m build --no-isolation --wheel --outdir wheels src
wheel=wheels/librsi-0.3.0-py3-none-any.whl
echo "7b8f59f3211d90d9bb8f0aa0cff6aa3c72b112067e51eb37a02f3f671f2aaef5  $wheel" | sha256sum -c -
uv export --project src --locked --no-dev --no-emit-project -o requirements.txt > /dev/null
for role in producer recipient; do
  uv venv --python 3.12.14 "$role"
  uv pip install --python "$role/bin/python" --link-mode copy --require-hashes -r requirements.txt
  uv pip install --python "$role/bin/python" --link-mode copy --no-deps "$wheel"
  uv pip check --python "$role/bin/python"
done
builder/bin/python -IB "$dir/run.py" --producer producer/bin/python --recipient recipient/bin/python --wheel "$wheel" > result.json
cmp result.json "$dir/installed-v1.json"
```

The exact installed output SHA-256 is
`9445be49e0303e9543e0c17b0e2ee86ba77c9c70419549625be91aad5781cafb`.
The pipes carry ephemeral Ed25519 verification keys from trusted process
startup. Only the issuer signs. The generated clock, rights, labels, fees,
and local pipe assume one trusted controller and one OS account. Each
side reopens its own store. The host, private data and source code are
not isolated from a malicious process on the same machine. A real host
must authenticate peers and provision verifier keys and action permissions
independently. A pack never supplies a publication or deployment grant.
This checks local reproducibility. Independent application value, transport
and operating approval remain open.
