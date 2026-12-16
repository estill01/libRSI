# Two readers and a changing offer

A synthetic publisher releases the maximum number of table columns that a
method preserves. Each reader has its own target and a local alternative.
The publisher sees an authorized question about the same release. The reader
checks the signed answer, its build, request, revision and scope, then
interprets the bound locally. A favorable result can support comparison.
There is no payment, execution, contact, training or deployment.

[Actor](actor.py) · [Controller](run.py) · [Build](build-v1.json) · [Results](installed-v1.json) · [Owner review](qualification.md)

## What changed

| Case | Observed result |
| --- | --- |
| Empty scope, then new inventory | Both readers start with no item ID. Losing a computed page leaves reader one's head at zero. Its next process discovers the item. |
| One release, two private decisions | Six columns fit a limit of eight. Twelve do not. Reader two changes its goal to four and reconsiders the same release without counting another observation. |
| Correction during revocation | The publisher raises the limit to sixteen. Reader one loses access after the answer is computed. It falls back to measuring locally, keeps the old checkpoint through restart and cannot use cached support. Reader two can now use the method for twelve. |
| New authority and withdrawal | Reader one starts a new authorized stream at the current release. Repetition preserves two distinct observed releases. Withdrawal removes the offer for both. Each returns to local measurement. |

The [delivery path](../../../../../src/librsi/discovery/changes.py) checks
the signed prefix and the inventory reconstructed from the prior checkpoint.
The test publisher also answers fresh challenges for authority, inventory and
computation. Each reader replaces its checkpoint only after checking the
answer and current scope. The local outcome is conditional. Choosing
`reuse` means it leads the example comparison. Neither that choice nor the
cursor grants rights.

Fourteen exchanges use fresh processes and separate working directories
on a **single machine under one operator**. The controller knows the
synthetic widths and provisions temporary test identities. The publisher
sees a reader alias, permission scope, timing, released references and
opaque request handles. This is a test of message contents and local state.
It cannot establish operating-system isolation, anonymous access, independent
authorization, resilience to a malicious publisher or durability across a
power failure. Production hosts own authenticated transport, trust, atomic
state, revocation and data retention.

## Reproduce the installed run

Use a trusted checkout with the pinned source in Git history. This is a
review build, with the same version label as some older builds. Matching
the exact wheel and the complete installed inventory matters. A second
clean build reproduced the same wheel on Linux x86-64 with uv 0.13.9.

```bash
set -eu
umask 077
dir="$PWD/docs/implementation/operations/intelligence/recipients"
work=$(mktemp -d)
mkdir "$work/src"
git archive --format=tar -o "$work/source.tar" 39143ae05920b13116c0cb3503c73e2a86ac2b9d
cd "$work"
echo 'ffe0fe593aa7345d34e2cfe429612d47c45593aa87d50682af105dd81a931c93  source.tar' | sha256sum -c -
tar -xf source.tar -C src
uv venv --python 3.12.14 builder
uv pip install --python builder/bin/python build==1.6.1 setuptools==84.2.1 wheel==0.48.0 packaging==26.4 pyproject-hooks==1.3.3
SOURCE_DATE_EPOCH=1797292800 builder/bin/python -IB -m build --no-isolation --wheel --outdir wheels src
wheel=wheels/librsi-0.3.0-py3-none-any.whl
echo "9524940dcd2b5e10ff9c8c203af8a627fa1838dc90d9a5c17d945ff0fcbfbec6  $wheel" | sha256sum -c -
uv export --project src --locked --no-dev --no-emit-project -o requirements.txt > /dev/null
for role in source one two; do
  uv venv --python 3.12.14 "$role"
  uv pip install --python "$role/bin/python" --link-mode copy --require-hashes -r requirements.txt
  uv pip install --python "$role/bin/python" --link-mode copy --no-deps "$wheel"
  uv pip check --python "$role/bin/python"
done
builder/bin/python -ISB "$dir/run.py" --source source/bin/python --one one/bin/python --two two/bin/python --wheel "$wheel" > result.json
cmp result.json "$dir/installed-v1.json"
```

The [second build](build-v2.json) adds information pricing and participation
appraisals. Two clean builds matched, and [the same exercise](installed-v2.json)
reproduced all fourteen decisions and heads. To check it in its own fresh
directory, use these substitutions in the commands above.

| Input | Second build |
| --- | --- |
| Source revision | `cff38ffd19378b918cc3728819d1e9e2d367179e` |
| Source archive SHA-256 | `920fd757cc4e33933aea5a8a19b1e85ca2c095af8fcb8a6e5a140bac0642d090` |
| Wheel SHA-256 | `2efde10dffebf63064df7d14837300ee53ad9f069e420062bb3f1734ef8267a4` |
| Controller and comparison | Add `--version 2` after `"$dir/run.py"` and compare against `installed-v2.json` |

## A private meter and the later decision

The [third build](build-v3.json) adds [aggregate measurements](../../../../intelligence-demand.md#use-a-local-sum-and-count).
Two builds agreed. Three clean installations reproduced [the same
fourteen exchanges](installed-v3.json). The installed readers separately
ran [a follow-up exercise](meter.py) and reproduced [these results](meter-v1.json).

| Input | Third build |
| --- | --- |
| Source revision | `234540d2cafb4c43328f6792b78062b09f874f43` |
| Source archive SHA-256 | `ef301cd0d659d0303e979d09020f499c84eb3fdcb6152a629f76a63202fcdc65` |
| Wheel SHA-256 | `ca15dccbae73730b26c98ef258c52666722c5c6a45670af64fea665fef7dd2f6` |
| Controller and comparison | Add `--version 3` after `"$dir/run.py"` and compare against `installed-v3.json` |

In that third build directory, run the following with the same `dir`.

```bash
for reader in one two; do
  "$reader/bin/python" -IB "$dir/meter.py" > "$reader-meter.json"
  cmp "$reader-meter.json" "$dir/meter-v1.json"
done
```

Both simulated owners measured 240 reads over 20 requests against a
target of eight reads per request. Each had one measurement window.
The terms required eight ticks in cash, including verification and
implementation, with one further tick of estimated downside. Against a
benefit of twelve, the three remaining ticks beat the local trial's two.
Only one owner could afford this after confirming the premises. A stale
meter revision, corrected source or withdrawn permission stopped reuse.

The first simulated trial met the primary target but had an adverse
review. The second had no outcome. Each retained its original forecast.
The example host supplies a synthetic receipt, an independent observation
record and a separate trial decision. It takes no action. Neither trial
supplies training or field evidence.

For a fast check of the trace and two negative installation controls, run
`python -IB -m pytest -q tests/test_intelligence_recipients.py` in the
development checkout. Repeat the installed run when the actor, controller
or approved runtime changes.
