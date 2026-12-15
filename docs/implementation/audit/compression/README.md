# When a second full encoding already costs too much

**Skip this three-probe design for E2E-009.** For the measured workloads,
even a selector given every outcome in advance would lose to one fixed
codec on every block if required to try two or three different encodings.
This development check screened a proposed experiment. It did not run a
recursive optimizer, select a deployment policy or evaluate any terminal data.

## Cost per block

Project-weighted mean milliseconds, lower is better. We model an immutable
block encoded once and delivered serially. One CPU nanosecond and one
estimated transmission nanosecond carry equal weight. These illustrative
payload rates and reuse counts were fixed locally before measurement.
They are neither observed network traffic nor a public preregistration.

Deliveries | Best fixed | Direct adaptive | Perfect 0–1 | Perfect 2 | Perfect 3
---|---:|---:|---:|---:|---:
4 at 100 Mbit/s | Zstd 3 · 5.826 | 5.949 | 5.819 | 6.102 | 6.661
4 at 1 Gbit/s | Zstd 3 · 1.085 | 1.227 | 1.060 | 1.365 | 1.977
32 at 100 Mbit/s | Zstd 9 · 41.483 | 41.619 | 41.483 | 41.762 | 42.075

Every paid probe includes encoding and a round-trip byte check, including
losing attempts. Raw bytes are always available. The delivery charge is
the copy count times the sum of payload length at 80 or 8 ns/byte and
measured decode-and-compare CPU. Raw uses the identity function. We took
the median across three rounds separately for encode, verification and
the mean of four further reads. The 32-copy case scales that read estimate.
No network ran. This model omits contention, overlap, memory prices and
external deployment costs.

- **Fixed** picks one codec per scenario. Leaving out each project in turn,
  minimizing training loss over either single choices or all 176 subsets
  of up to three codecs always recovered that same choice. A direct rule
  selects what to deliver by size and first verification time. We grant
  fixed choices free dispatch.
- **Direct adaptive** starts with the best training single. After each probe
  it uses size ratios and verification times to find the four nearest
  other projects, one block each. It can stop or add the codec predicted
  to minimize cost per byte up to three probes. It always stopped at one.
  Its additional measured decision CPU made it more expensive.
- **Perfect** gets free selection and uses actual read times. For each
  possible winner, add its own cost and the cheapest remaining distinct
  trial costs needed to reach the depth. Raw needs zero probes in the
  first column. This lower bound exactly matched full subset enumeration
  with integer arithmetic. Allowing optional stopping can still exploit
  the first column. It leaves at most 0.12%, 2.28% and 0% respectively
  before paying for prediction or acquiring history.

Dropping any one timing round kept all 32 three-probe losses in each
scenario. Letting every cost range independently over its observed extremes
while cancelling shared charges still leaves 32, 32 and 31 strict losses.
The exception is `fonttools-0` at 32 copies. The arithmetic is conditional
on this cost table. It supplies no confidence interval for another host,
an unseen project, shared encoder state or cheaper partial probes.

### Follow-up without a trial

Only the fast-link ceiling exceeded a 2% development screen. We then tried
predicting the codec by counting distinct byte values at stride 64. Each
fit excluded the entire destination project. Against a refitted single
including dispatch, four nearest projects cost 2.44% more, a split at 128
cost 0.47% more and choosing among seven thresholds cost 0.81% more.
The latter two can keep the unsplit fit. Each split needs three source
projects per side. None won after dropping any one round. This is a
post hoc diagnostic on the same panel.

## Inputs and verification

The [receipt](observations.json.gz) includes project, upstream, license,
version, package root, lockfile wheel identity, aggregate and block hashes,
sample features, all 1,056 trial records, decision clocks, choices and losses.
The convenience sample consists of 12 separately maintained PyPI projects
already available locally. Each project gets equal weight and each of its
blocks gets equal weight within it. The projects can share code and the
training folds overlap. There is no assumption of statistical independence.

The installed versions and wheel tags matched the recorded `uv.lock`
entries. We checked each included member against the installed `RECORD`
SHA-256 and size. The original wheel archives were not independently
reopened. The assembly concatenated 3,463 members under the package
roots in UTF-8 path order, excluding bytecode and cache directories.
Each header holds big-endian 32-bit path length and 64-bit file length,
then path and contents. From 142,932,357 assembled bytes we took the
first, middle and last disjoint 64 KiB ranges where possible, otherwise
two endpoints or one leading block of at most 64 KiB. All 32 samples
were distinct, totaling 2,073,371 bytes.

Python 3.12.14 assembled the samples. Python 3.14.10 measured raw,
Zstandard 1.5.7 levels 1/3/9/15, zlib 1.4 levels 1/6/9, bzip2 level 5
and LZMA presets 0/4. Digest-based rotations shifted by four positions
each round. The five recorded stages including assembly, all trials and
analysis used 6.197354 CPU seconds and 6.218593 elapsed. These successful
stage clocks exclude interpreter startup, development work and later
rechecks. They are separate from the modeled per-block costs. Even the
perfect single-choice saving on the primary mix would need about 918,000
blocks to cover that CPU if all five stages were charged to it.

Run the offline check from the repository root with Python 3.12+.

```sh
python -IS docs/implementation/audit/compression/verify.py
```

It checks the pinned receipt, identities, rotations, timing ledger, all
control choices and losses, omitted rounds and bounds. It cannot attest
to original clock accuracy or independently recover bytes from hashes.
For optional fresh measurements, supply an existing matching installation
directory as data and a new output filename. The [driver](collect.py)
combines the sampling and timing steps for replay. It verifies each bundle
and sample, imports no measured projects and writes new trial rows only.
Keep these host-specific observations separate from the original receipt.

```sh
python3.14 -IS docs/implementation/audit/compression/collect.py /path/to/site-packages fresh.jsonl
```
