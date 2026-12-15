# Installed Observatory check

**Result on December 15, 2026** · A clean checkout, a local wheel with
the server extra and a base source distribution all ran outside the
development environment. [Start here](../../observatory.md) for the ordinary
launcher. The [build and run receipt](receipt.json) pins the evaluation
artifacts. These are local builds of version 0.3.0. There was no index
publication, tag, CI run or general regression run.

## What was built

The [source revision](https://github.com/estill01/libRSI/tree/cee69cbd3739cf20e9459b15ecaea03bb8631b8b)
includes the last change to the packaged interface. Subsequent evidence
under `docs/implementation` is excluded from both distributions.
Two separate Git exports used Linux x86-64, CPython 3.12.14, uv 0.13.9,
setuptools 84.2.1 and wheel 0.48.0. The build cache was populated.

Run from the repository in a shell with those tools. Use a fresh output
directory each time. If the build requirements are absent from the cache,
allow uv to fetch them by omitting `--offline`.

```sh
set -eu
out=$(mktemp -d)
rev=cee69cbd3739cf20e9459b15ecaea03bb8631b8b
export SOURCE_DATE_EPOCH=$(git show -s --format=%ct "$rev")
mkdir "$out/source"
git archive "$rev" | tar -x -C "$out/source"
cd "$out/source"
uv build --offline --out-dir "$out/raw"
python -IB tests/block26_release_audit.py "$out/raw" --license MIT
python -IB tools/reproducible_sdist.py "$out/raw/librsi-0.3.0.tar.gz" --out-dir "$out/release"
cp "$out/raw/"*.whl "$out/release/"
python -IB tests/block26_release_audit.py "$out/release" --license MIT
```

The wheels matched byte for byte. The original gzip archives differed
in metadata. Normalizing the source archives preserved 1,001 members and
produced identical files. Both raw and normalized pairs passed the package
audit. The output files have the following SHA-256 digests.

| File | SHA-256 |
| --- | --- |
| `librsi-0.3.0-py3-none-any.whl` | `bea5770046c55ff4ab0580875cff6e49fb5a0460e36d84a452950349288275e5` |
| `librsi-0.3.0.tar.gz` | `6da2a1e7b1939d4a31e8b7a927b73b776acdf9a0e813b67752b9fa6bdd1035e4` |

## Installation and lifecycle

Each pip command used its own new virtual environment with pip 25.0.1
and normal dependency resolution. The first command ran at a fresh
checkout, the other two in the release directory. `python -m pip check`
passed in each. The receipt lists installed dependencies, excluding libRSI.
The checkout and wheel resolved the same versions. All 432 files under
each installed `librsi` package matched the clean `src/librsi` directory
by relative path and SHA-256, excluding bytecode caches. The package map
digest covers sorted compact UTF-8 JSON mapping each path to its hex digest.

| Command | Observed outside the checkout |
| --- | --- |
| `python -m pip install '.[server]'` | Browser started all eight studies, followed the terminal events and retrieved both report formats. |
| `python -m pip install './librsi-0.3.0-py3-none-any.whl[server]'` | Installed launcher, [browser exercise](browser-notes.md#reproduce-the-browser-check), exported replay and plain Python client worked in new homes. |
| `python -m pip install ./librsi-0.3.0.tar.gz` | Seven available CLI studies completed. The catalog marked only `network` unavailable. Both `observe` and `demo network` exited 2 and explained the missing server extra. |

The base environment lacked FastAPI. An unrelated dependency already
installed uvicorn. A dependency cache or access to a package source is
necessary on first installation. An earlier unlocked offline resolution
lacked sufficient metadata for `jaz-lang`. The locked checkout command worked
offline with its dependencies cached. No external provider was configured.

The [README](../../../README.md#open-observatory) command
`uv run --isolated --locked --no-dev --extra server librsi observe`
and the installed wheel's `librsi observe` ran in separate foreground
pseudo-terminals. Both paused a running archive comparison at event 6.
Ctrl+C exited successfully, closed the listener, left no scratch directory
and preserved a cancelled report at event 8. The installed browser check
also restarted a read-only owner on the same port without changing stored
files. A prior [port-conflict exercise](first-run.md) used an occupied port.
Supervisors should signal the server or its foreground process group.
Killing only an outer command wrapper can leave its child running.

## Independent executions on one machine

The wheel called the public Python interface. The checkout installation
used Chromium against the actual server. The base environment used the CLI.
Each used a new workspace. Each full pass produced 152 events and 3,658
evaluations. The base pass produced 124 events and 554 evaluations.
The 23 run IDs were distinct. The plans, reported decision, baseline, best
observed and verified results, approval, active setting, event counts and
non-time meters agreed for each scenario across its available paths.
Run times, identifiers, receipts and some evidence fields vary.

| Demo | Events | Evaluations | Decision | What changed |
| --- | ---: | ---: | --- | --- |
| archive | 17 | 11 | Qualified | Smaller files cost extra encoding time. |
| discovery | 32 | 18 | Qualified | A tag index passed the fresh classification checks. |
| context | 12 | 272 | Qualified | Indexing helped at 32 queries and lost at one. |
| economics | 9 | 9 | Hold | A fixed choice eliminated the case for further search. |
| network | 28 | 3,104 | Withdrawn | New orders reversed the recipient's trial gain. |
| recursion | 12 | 122 | Hold | A single check beat the learned selector. |
| recovery | 18 | 26 | Withdrawn | The host restored the original plan. |
| routing | 24 | 96 | Withdrawn | Changed inputs defeated the shortcut. |

Each study stayed within its declared ceilings. Counts have workload-specific
units. The network's $15.52 is a scenario valuation. The 66 calls in routing
are deterministic fixture calls. All three passes used zero paid inference,
zero actual model calls and no deployment. The CLI returned byte-identical
JSON for a repeated request ID. The browser reports matched the server
snapshots and the text reports included the terminal revision and title.

## Replay the evidence

From a checkout with a server-enabled installation, choose a new destination.
The [builder](replay.py) runs the real catalog with temporary state and
writes eight JSON snapshots, eight text reports and one self-contained HTML
file. A new build has its own timings, identifiers and hashes.

```sh
python -IB docs/implementation/observatory/replay.py ./tour
python -IB docs/implementation/observatory/verify_replay.py ./tour
```

Open `tour/observatory.html` in a browser. The [checker](verify_replay.py)
runs offline using only the Python standard library. For the **original
delivered recording only**, add `--receipt docs/implementation/observatory/receipt.json`
to compare the HTML, text and JSON bytes against this checkout. The checker
recomputed event hashes and links, checked the final decisions against
their events, checked every frame for premature outcomes and compared
all eight exports. Copies with a substituted event, early outcome, duplicate
run or a changed pinned text report failed. Hashes establish consistency
relative to a trusted receipt. They do not authenticate an author.

Chromium loaded the HTML once over a static loopback connection. With
network access then disabled, the cost view, 8× replay, paused export,
finding search and network recording worked with no further requests.
Export at event 4 recovered all four event hashes and no final outcome.
Managed browsers may restrict opening local HTML. A static server bound to
loopback in the recording directory is sufficient. No libRSI process is
required to **read** a recording.

These checks cover one Linux machine and the recorded workflows. They
do not establish performance on other systems, live provider behavior,
independent field results or a supported production configuration.
