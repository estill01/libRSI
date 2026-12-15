# Could even perfect checkpoint choices pay for a new selector?

Preregistration for **checkpoint-selector-ceiling-v1**. Freeze this document and the [runner](../../../benchmarks/recursion/ceiling.py) in one commit before collecting outcomes. Retain the exact revision, commands, failures and complete archive. Any change after opening measurements is a separate analysis.

A host is considering a new search policy to pick one checkpoint interval per telemetry log. The [previous application study](../../batching-application.md) identified interval 32 on ordinary logs and measured losses after interruptions became frequent. Here the host can already use 32 or 8 for free. **Rule out buying a particular selector comparison when even perfect choices cannot beat an available direct option after costs.** A positive ceiling leaves the question open. This experiment estimates no effect of an actual learned policy and grants no authority to run or deploy one.

## Work and price

Run the [public rollup](../../../benchmarks/applications/batching.py) at every integer interval from 1 through 32. The host allows at most 32 uncommitted records. A fault occurs after processing its record and before committing it. Each fault fires once. A new pass reads from the last committed cursor. Require the exact final aggregates from an independent SQLite query on every invocation. A changed input, incorrect answer, invalid checkpoint, missing call or unreconciled invoice invalidates the study. Keep the failure and stop. No seed replacement or early success stop.

The unit is a logical byte. Call work includes all source reads, checkpoint writes and restores. A verification costs the full input plus the final checkpoint. Assume a fresh execution and verification on every setup call, including repeated settings between arms. Price all other operations at zero. This permits free proposal creation, prior history, data preparation, installation, downstream optimizer work and monitoring. Processor time, storage hardware, cash, availability and human effort lie outside this operating model.

Consider a complete [contextual comparison](../../contextual-recursion.md) of one proposal against its incumbent. The host requires two development, two qualification and two confirmation logs in that order. Each selector must run three distinct legal intervals on each log. That makes 36 checked calls. This is a condition on the comparison being priced. The library allows other contracts.

For each of the six source logs take the three cheapest **work plus verification** bills, sum them and multiply by two. Sum over logs to get the setup floor `C`. Each selector can do no better even if it knows the cheapest three probes in advance. They may both use the same probes. Their ability to qualify is ignored. Early refusals can cost less and deliver no revised policy. The bound does not apply to fewer probes, a shared cache, reused answers, fewer independent checks, a previously paid comparison, cheaper models of a call or a different proposal contract.

Freeze the four direct controls before opening any terminal log. Each grid minimizes total work on its assigned source logs, breaking ties toward smaller intervals. It pays work plus verification for every listed interval, even if the final choice was already available for free. Treat the six logs as development data in the independent reinvestment alternative.

| Direct alternative | Source comparison | Setup bill D |
| --- | --- | --- |
| Fixed 8 | None | 0 |
| Fixed 32 | None | 0 |
| Small grid | 8, 16, 32 on the first two logs | Six checked calls |
| Reinvest | 1, 4, 8, 16, 24, 32 on all six logs | 36 checked calls |

Reinvestment matches the count of candidate executions. Byte charges depend on the intervals. If direct setup is more expensive than the selector floor, retain that difference in full.

## Fixed observations and interruption model

Generate six ordinary source logs and 32 disjoint terminal payloads. Use the public application's JSON Lines generator with tenant ID SHA-256 of canonical JSON `[version, role, index]` for roles `source` and `terminal`, indexed from zero. Canonical JSON uses UTF-8, sorted keys and no padding. Seed Python's `random.Random` with the digest as an integer. Draw 128–192 rows, 6–12 meters, then a uniform meter and an integer from −500 to 500 per reading. Reject repeated tenant prefixes or payloads.

Apply both fault laws to each terminal payload. For the measured draws seed a fresh generator from the digest of `[tenant ID, law]`. Ordinary faults use a uniform count from 1 to 3, then distinct uniform one-based offsets. Under `interruptions`, start at zero and advance by independent uniform gaps from 3 to 9 until the next fault would be past the log. There are 70 traces and 2,240 checked calls. Report the full research byte bill separately. Each counterfactual host decision buys only its own setup.

For a log of length `n`, let `A[f]` be the byte length of its first `f` rows and `S[f]` the serialized checkpoint size at that prefix. Without faults, work is the whole input plus writes at zero, each positive multiple of interval `b` and the end, counting each offset once. A fault at `f` adds exactly

~~~text
k = b × floor((f − 1) / b)
extra(f) = A[f] − A[k] + S[k]
~~~

Even after prior failures, the same prefix is committed at `k`. Sum the additions over actual faults to independently reconcile reads, restores, writes and replay counts.

## Frozen endpoints

**Primary, before faults.** Give the selector the entire payload and the true fault law, with no information about the next random fault draw. For ordinary traffic each offset has fault probability `2/n`. For frequent interruptions set `p[0] = 1` and `p[f] = sum(p[f−d] for d in 3..9 if d ≤ f) / 7`. Add the probability-weighted extras to no-fault work. Linearity gives exact expected bytes despite dependence between faults. Take the smallest expectation across all 32 intervals separately for each payload. This favors the selector over any policy that must choose one interval before those faults. A policy that changes intervals during processing or observes advance fault signals falls outside the bound.

**Secondary, clairvoyant.** Take the minimum actual work across all intervals on each measured trace, granting knowledge of all its fault positions. This bounds savings on those traces. A single draw need not match or exceed the primary expected saving.

For each law, endpoint and direct option let `G` be its mean work minus the corresponding minimum, averaging uniformly across the 32 payloads. Both final answers must be identical, so any common final verification cancels. The upper limit on incremental bytes saved after `H` uses is `H × G − (C − D)`. Use exact fractions. Report all comparisons at 1 and 2,048 uses, the horizons of the earlier application study. **A nonpositive upper limit rules out a strict advantage over that direct option.** Beating all options requires clearing every one. For positive `G` the earliest possible integer horizon is `max(1, floor((C − D)/G) + 1)`. With zero saving it is one only if `C < D`, otherwise no horizon qualifies. Neither a possible horizon nor a favorable comparison with an expensive grid establishes that a selector can realize the saving.

These are conditional arithmetic bounds. The primary law redraws faults on the fixed uniform payload mix. The secondary law reuses the measured trace mix. Repetition does not supply more independent tenants. There is no population interval, hypothesis test or transfer claim.

## Execution and independent check

Use the frozen Python environment on the registered revision. Give the collector a fresh destination. Preserve the compressed digest from the report separately as `pin`.

~~~bash
python -m benchmarks.recursion.ceiling --run "$work/ceiling.json.gz" > "$work/report.json"
python -I -S benchmarks/recursion/ceiling.py --check "$work/ceiling.json.gz" \
  --sha256 "$pin" > "$work/checked.json"
cmp "$work/report.json" "$work/checked.json"
~~~

The standard-library check regenerates every input and every prefix, reconstructs the complete archive and requires exact agreement. It shares the endpoint formulas with the collector. The [practice checks](../../../tests/test_recursion_ceiling.py) enumerate both fault laws on a separate seven-row example. The digest binds the receipts to the archived file. It cannot attest to execution on an untrusted host.
