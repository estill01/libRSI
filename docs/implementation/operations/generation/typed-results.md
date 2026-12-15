# Two model proposals reached experiments. Neither cleared selection.

**One local Qwen3 call produced two valid configurations from measured
feedback.** Both improved every development case. Neither met the
required lower bound. The model arm kept the original setting. The
direct rule passed verification in its own simulator. Neither arm made
a live application change.

[Design frozen before inference](https://github.com/estill01/libRSI/tree/9304eb4a5ebf42f8b249aecaecf1bb7508d0a2be/docs/implementation/operations/generation)
· [Protocol](typed-protocol.md) · [Receipt](typed-result.json) ·
[Independent checker](typed_verify.py)

## Why four wins were insufficient

The host supplied a constant policy family and a second family that can
reserve extra workers on a busy forecast. A grammar constrained the
response structure. The model chose the worker counts. A separate
proposer used empirical two-thirds quantiles of exactly the same four
demands. Each unserved job cost two points and each idle worker cost one.

| Strategy | Quiet / busy workers | Four development losses | Mean loss | Estimated gain and bounds |
| --- | ---: | --- | ---: | ---: |
| Original | 1 / 1 | 2, 6, 10, 14 | 8.00 | Reference |
| Model constant | 2 / 2 | 0, 4, 8, 12 | 6.00 | 2.00 [−3.164, 7.164] |
| Model conditional | 3 / 4 | 1, 2, 4, 8 | 3.75 | 4.25 [0.120, 8.380] |
| Direct constant | 6 / 6 | 4, 2, 0, 4 | 2.50 | 5.50 [1.961, 9.039] |
| Direct conditional | 4 / 8 | 2, 0, 2, 0 | 1.00 | 7.00 [3.841, 10.159] |

**Wins describe paired cases. The decision used unpaired bounds.**
The [default comparison](../../../../src/librsi/comparison/statistics.py)
puts one sample standard error on each side of each mean. For a loss,
subtract the candidate's upper endpoint from the baseline's lower
endpoint. For the model constant, every case saved exactly two points,
yet the lower estimate was `2 − 2.582 − 2.582 = −3.164`. These bounds
carry no 95% coverage claim. A paired design would ask a different
question and should be chosen prospectively.

The threshold was **0.5**. Neither model proposal advanced to shadow,
review or verification. The direct conditional policy repeated the
development result on the historical check, reached 4.138 on shadow
and passed independent review. Its disjoint verification panel gave
mean loss 3.25 against 8.00, with a lower gain estimate of 0.905.

## What the active policies earned

Each panel crossed ten demand and forecast combinations with three
worker capacities. The second inverted the forecast. The host capped
assignments on 15 of the direct policy's 30 batches in each panel.
There were zero capacity violations.

| Total loss over 30 batches | Ordinary | Inverted forecast |
| --- | ---: | ---: |
| Original and retained model-arm setting | 240 | 240 |
| Verified direct setting | 86 | 149 |
| Direct saving | **154** | **91** |

With the forecast inverted the direct policy missed 53 jobs instead of
32 and idled 43 workers instead of 22. Even its simpler constant
alternative would have scored 105 in either regime. These extra
diagnostics carry no selection credit. The model arm saved zero on
both panels. This single synthetic run does not establish general
model quality. The [three earlier unstructured attempts](README.md)
remain unsuccessful, with no scored candidates.

## Work and verification

Both arms paid for four development evaluations. The model arm made
12 more adapter calls and the direct arm 36 plus one review. External
checks covered 420 batches including diagnostic alternatives. Reopening
the stores added zero evaluations or model sends.

The local worker reported **2,701 tokens** from 2,591 input and 110
output, within a 6,782 token reservation. The router charged two
compute units. The configured provider rate gave a zero-dollar estimate.
Hardware, electricity and opportunity costs remain unpriced. Transport
took 29.646 seconds including 26.014 for inference. The three-thread
worker used 79.518 CPU seconds and peaked at 1.65 GiB resident memory.
The model arm took 33.304 wall seconds including that transport and
3.603 host CPU seconds. The direct arm took 11.703 wall and 11.570
host CPU seconds. These clocks overlap.

From the source root with Python 3.12, run

```sh
python -ISB docs/implementation/operations/generation/typed_verify.py --self-test
```

This reads the files as data and uses only the standard library.
It checks the publication, code, grammar and plan hashes, reconstructs
strategy and metric identities, recomputes all seven intervals and
capacity checks, reconciles charges and rejects twelve altered receipts.
The original local journals supplied the terminal, request and proposal
identities. Their digests bind the aggregate to that inspection. The
public receipt alone cannot regenerate the completion, independently
attest to weights or timings, or reproduce every private journal record.

## Inspect the study

Open **Demonstrations → Why two model proposals were held** in Observatory
(`#workers`). Expand a result for its four losses and the original
comparison record. Change the setting and forecast under **What if the
forecast is wrong?** to see the capped assignments. Reconstructed inputs
come from the fixed design. The browser cannot change the simulated
decision. The same projection ships in the standalone recording.

The [focused browser check](../browser.py) (`--only workers`) compared all
seven recorded criteria and 420 reconstructed assignments with the receipt
and a separate enumeration. It checked desktop and 360 px layouts, a
keyboard path, reload with a selected diagnostic, the packaged file against
the original bytes, a rejected altered response and GET-only activity.
The two original stores were also watched separately in read-only mode.
Their 11 and 16 step exports matched the two terminal result and active
strategy references. The model had two failed training comparisons. The
direct arm had five passing comparisons including verification. A reasoning
call represents an invocation of a proposer, which may be an ordinary
function. Only the model arm recorded provider usage in this study.
