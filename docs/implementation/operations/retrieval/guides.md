# A ranking formula that won on SciFact lost on developer guides

[Plan fixed before scoring](https://github.com/estill01/libRSI/blob/d899f3b/docs/implementation/operations/retrieval/guide-plan.md) · [Consumer and checker](guides.py) · [Original investigation](guide-results.json) · [Source study](README.md)

**Keep the title-aware control.** The first model-generated formula found
the intended guide more often than raw term counts. Against BM25 with a
title bonus it put the intended guide first **27 fewer times** and lost
on average rank credit in both length panels. None of the four rules
changed a deployed index.

The direction of the comparison depends on the receiving application.
In the original study the generated expression placed relevant evidence
first 162 times against 151 for the title-aware control on 300 questions.
It is equivalent in exact ranking order to a conventional BM25 formula
without the title bonus. In the guide study the same expression placed
the intended page first 114 times against 141 on 350 link phrases.
The evidence does not isolate a causal reason for the reversal.

## What changed

The [application](guides.py) uses the [existing index](../../../../examples/llm_search.py)
and [ordinary measurement interface](../applications/panels.md).
The new inputs are short link phrases instead of scientific questions.
A correct answer is the page that an author linked. A different page
can be useful and earn zero credit. We removed parsed links from the
indexed text. Most of the documents are much longer than abstracts.
All four rules were fixed. No new model selected, generated or adapted
a formula in this investigation.

Each cell gives the number of first places followed by mean reciprocal
rank. A hit in second place earns half a point. A miss in the first five
earns zero. Every eligible query counts once.

| Frozen rule | 193 short phrases | 157 longer phrases | All 350 |
| --- | ---: | ---: | ---: |
| Term counts | 39 · 0.3323 | 24 · 0.2104 | 63 · 0.2776 |
| BM25 with title bonus | 69 · 0.4738 | 72 · 0.5516 | 141 · 0.5087 |
| First selected expression | 54 · 0.3939 | 60 · 0.5128 | 114 · 0.4472 |
| Later expression, diagnostic | 59 · 0.4346 | 66 · 0.5206 | 125 · 0.4732 |

The first formula cleared the required 0.01 gain over the original
term counts on both panels. The second comparison required a positive
gain against the stronger control. The first-place rate had a separate
zero-tolerance rule against each comparator.

| First formula against title bonus | Wins | Ties | Losses | Mean change | First places |
| --- | ---: | ---: | ---: | ---: | ---: |
| One or two terms | 24 | 134 | 35 | −0.0800 | −15 |
| Three or more | 20 | 113 | 24 | −0.0387 | −12 |

For longer phrases the first formula actually missed the top five less
often, 39 misses against 43. It still placed the intended page first
less often. Changing the metric after seeing the results would change
the decision problem. The diagnostic rule could not rescue the primary
one. The earlier instruction revisions also received no selection credit.

These are exact counts on the [frozen panel](guide-plan.md) of one
documentation snapshot. Link wording, repeated destinations and editorial
conventions limit the inference. The two lengths share documents. There
is no generalization interval, fresh SciFact rerun or independent
recipient study. This leaves the [field requirements](../transfer/README.md)
open.

## Inspect the original outcome

The first investigation ran the [committed host](https://github.com/estill01/libRSI/tree/0890bb7de519b0a685a03d06c524e0b98856b231)
using the [ab52039 base installation](../installed.md). A separate
interpreter with the service wheel read the same Git inputs and the
[scalar implementation](rerank.py). The application produced **1,400 rankings**.
The second implementation matched all **7,000 positions** via ordered result
commitments. It also reproduced the four panel projections, exact rational
means, paired contrasts and final decision. The two implementations share
the text extractor, gate definitions and panel verifier. This comparison
checks ranking arithmetic, without independent human relevance judgments.

| Operation | Wall seconds | CPU seconds | Rankings | New model calls |
| --- | ---: | ---: | ---: | ---: |
| First application run | 2.447 | 2.384 | 1,400 | 0 |
| Separate reconstruction | 1.069 | 1.042 | 1,400 | 0 |

These are single local measurements within the command after imports,
including input checks. Each control ran once per query and served both
challengers. Verification used additional work outside the application
budget. The study did not estimate cost savings or a latency advantage.

From a Git checkout containing the frozen revision and an installed
libRSI, check the original JSON. The first command checks its exact bytes
and public links. The second reconstructs results from the frozen inputs.

```sh
study=docs/implementation/operations/retrieval
librsi verify-export "$study/guide-results.json" \
  --sha256 a00260740d09e0e780eb86cb4ec77080c30c6644428649de7975a0916c05ce04
python -IB "$study/guides.py" --check "$study/guide-results.json"
```

To run a new study, use a new directory. IDs and hashes will differ.

```sh
python -IB "$study/guides.py" --workspace ./guide-study
python -IB "$study/guides.py" --check ./guide-study/report.json
librsi verify-export ./guide-study/report.json --workspace ./guide-study --viewer checked.html
```

Open **Find the intended guide → Measurements** in the saved view. Steps
8 and 9 compare the short phrases and share a total of 772 rankings.
Steps 14 and 15 share the final 1,400. The offline step 9 download
agreed with the source and included neither the long panel results nor
a terminal decision. To inspect the formulas themselves, open the four
preceding activity steps in each panel.
