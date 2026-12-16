# Reconstruct the November SciFact investigation

**The generated formula ranked a relevant document first on 162 of 300
queries.** The starting rule did so on nine and a conventional BM25
control with a title bonus on 151. Both attempts to improve the proposer
instructions fell short. A later pass with unchanged instructions ranked
a relevant document first on 158 queries.

[Original study](../../../llm-search-benchmark.md) ·
[Published evidence](../../../benchmarks/llm-search/) ·
[Compiler](build.py) ·
[Data shown in Observatory](../../../../src/librsi/observatory/static/retrieval.json)

The November 11, 2026 experiment used libRSI's existing AdaptiveLoop.
The read-only view is an archived demonstration. Opening it does not
contact a provider, run a formula, load a learning store or change a
live strategy. No query text, query or document identifiers, individual
rankings, raw model prompts or credentials enter the display file.

## What the model and the host each did

The host measured term counts against known relevance judgments. It
provided training feedback and eight examples to the formula proposer.
The model wrote two arithmetic expressions under a grammar. The
ordinary selected expression was `idf*tf/(tf+0.3+0.9*length)`.
This weights rare terms more, reduces extra credit from repeated matches
and accounts for document length. The expression gives the conventional
BM25 order with k1 of 1.2 and b of 0.75 in exact arithmetic. It was
generated in this run. The evidence makes no priority claim for the
algorithm.

The two fixed expressions come from **the measured source snapshot**.
`BASE_FORMULA` in `examples/llm_search.py` is `tf`. The control in
`examples/benchmark_llm_search.py` adds
`2 * idf * minimum(title_tf, 1)` to BM25. Its title bonus distinguishes
it from the ordinary generated expression. The control was evaluated
after selection. All four expressions appear in the display data.

libRSI tested each generated formula on four batches of 15 training
queries. Its historical [selection rule](https://github.com/estill01/libRSI/blob/2bf57b975128c5e083d3f097cc7e04f792c33173/src/librsi/comparison/policy.py#L333)
ranked the conservative gain, calculated here as the mean gain minus
one standard error. The preliminary selection table itself is absent.
The compiler reconstructs that order from branch measurements and
checks the selected formula against the archived strategy and review.
The resulting limits describe this screening rule. They do not have
a stated 95% coverage guarantee.

| Pass | Formula | Mean training gain | Lower estimate | Advanced |
|---|---|---:|---:|---|
| Ordinary | First | +0.547222 | +0.512648 | Yes |
| Ordinary | Second | +0.540833 | +0.508264 | No |
| After the instruction study | First | +0.558889 | +0.525380 | No |
| After the instruction study | Second | +0.555833 | +0.534215 | Yes |

The last choice illustrates why the mean alone can mislead. Its
more consistent performance across batches outweighed its slightly
smaller average gain. Both selected expressions passed a separate
60-query shadow panel and a 60-query verification panel. The native
records bind a deterministic review and the active snapshot. No model
ranked documents or approved adoption.

## Effect on the 300 official test queries

MRR@5 credits the reciprocal of the first relevant rank, or zero beyond
rank five. A paired win means the left system earned more credit than
the right system on that query. This can change without either system
placing a relevant document first.

| Left compared with right | Mean difference | Wins | Ties | Losses |
|---|---:|---:|---:|---:|
| Generated vs starting rule | +0.558667 | 214 | 82 | 4 |
| Generated vs fixed BM25 with title bonus | +0.047667 | 51 | 219 | 30 |
| Later pass vs generated | −0.007778 | 19 | 254 | 27 |
| Later pass vs fixed BM25 with title bonus | +0.039889 | 53 | 217 | 30 |

The four consecutive groups of 75 follow the order in the frozen split
and native test records. They describe variation in these 300 queries.
They share the same corpus and fitted strategies. Counting them as
independent model replications would overstate the evidence.

## What happened at the next level

The model proposed two alternative instruction strings. Each instruction
and the original were used on two tasks with 50 tuning and 50 separate
scoring queries each. The baseline instruction earned 0.711667 and
0.655667. The compiler reconstructs the other scores from that reference
and the native paired differences. Their mean lifts were −0.0055
and −0.008333. The first branch was rejected. The second was retired
when the experiment budget ran out. Neither advanced to prospective
checking. The new downstream sample used the original instructions.

The measured run recorded nine completed model turns, 95,222 input
tokens, 5,662 output tokens and 8,420 query executions. Reasoning tokens
are included in output. One separate authentication preflight is
outside the measured run. The requested model alias was
`gpt-6-astra` with high reasoning effort. Model weights and billed cost
were unavailable. These results from a single public corpus cannot
establish reproducibility across model samples or an economic benefit
from recursive improvement.

## Inspect a comparison in Observatory

Choose **Demonstrations → How a model wrote a ranking formula**. The
**Paired comparison** selector changes the comparator and the four groups
of 75, leaving the absolute rank counts fixed. The default compares the
first generated formula with the fixed BM25 control. Expand each rank
summary to inspect the exact expression and rank histogram. The three stage
cards show the selection margin, independent checks and rejected revisions.

The page verifies the packaged projection with Web Crypto before displaying
any numbers. It works on the loopback service and in a secure document
context for offline copies. A digest mismatch withholds the comparison.
This check covers the data against the installed script. Run the compiler
below to check the upstream records independently. The [browser check](../browser.py)
also exercises all four pairs, altered data and offline navigation.

## Verify the evidence offline

Run from the repository root. No archived code or historical store is
executed. The compiler needs only Python's standard library. The
optional runtime hash also needs the historical commit in local Git.

```sh
python -ISB docs/implementation/operations/retrieval/build.py --check
python -ISB docs/implementation/operations/retrieval/build.py --check --verify-runtime
python -B -m pytest -q tests/test_operations_retrieval.py
```

1. The manifest at [e80034d](https://github.com/estill01/libRSI/tree/e80034d34d6824f592460db1e21ddd4ef1c44a84/docs/benchmarks/llm-search)
   pins byte counts, compressed and uncompressed digests for 12 files.
   The compiler pins that manifest, hashes the six archived source
   and split files, reconciles the disjoint assignments and checks
   the recorded corpus commitment. The local Git check reproduced
   the runtime digest from 157 Python files at the executing checkout
   `2bf57b975128c5e083d3f097cc7e04f792c33173`. Archived example files
   are checked against the run's snapshot separately.
2. The nine application prompt digests bind the canonical JSON string
   representation. The program matches transcript receipts, proposal
   roles, instructions, native hypotheses, stage totals, model usage
   and frozen strategies. It verifies retained v1 record identities as
   JSON data. Native review panels must reproduce their one-standard-error
   intervals from the measured trial values. The transcript records
   application exchanges and reported usage. It cannot attest to
   the full provider-side request.
3. All 1,200 ranking rows must have five distinct documents and
   permitted reciprocal credits. Repeated query/document pairs cannot
   imply contradictory relevant and irrelevant labels. Documents after
   a first relevant result have unknown relevance unless another
   ranking supplies evidence. Both generated strategies must also
   reproduce all eight native test batch ranking digests and measured
   effects. Scores and comparisons use exact reciprocal fractions
   before display. The pinned report supplies the two fixed controls.
4. The final check regenerates the small projection in memory and
   compares its bytes. Omit `--check` to regenerate the display file
   deliberately. The [eight focused tests](../../../../tests/test_operations_retrieval.py)
   include altered rankings that leave scores unchanged, contradictory
   credits, changed transcripts, corrupt evidence and stale display data.

**Limit of reconstruction.** The retained files contain rankings and
reciprocal credits. They omit the complete upstream corpus and query
relevance table. Accordingly this check reproduces scores from recorded
judgments. It cannot prove the upstream labels or rerank from document
text. If the exact local BEIR archive is available, the following
additional check verifies its SHA-256 and recomputes each recorded
credit from the original test labels without extracting files or
making model or network calls.

```sh
python -ISB docs/implementation/operations/retrieval/build.py --check --dataset /path/to/scifact.zip
```

Only an invented local ZIP exercised that optional path here. The
upstream archive was unavailable. All other checks passed on the
historical evidence. This demonstration remains separate from the
[later multi-depth study](../../../recursive-search-benchmark.md).

## Recompute rankings from the documents

With an authorized local copy of the original archive, use a separate
[scalar checker](rerank.py) to reconstruct the ordering itself.

```sh
python -ISB docs/implementation/operations/retrieval/rerank.py --dataset /path/to/scifact.zip
```

The command first checks the historical commitments and matches the exact
four expressions. It verifies the archive hash before reading the corpus,
test questions and labels from that same buffer. A standard-library
implementation counts words, computes document frequencies and scores
each term. It breaks ties by lexicographic document ID. All 6,000 positions
and all 1,200 first-relevant reciprocal credits must agree. Even swapping
two documents below the first relevant hit fails. The output contains
only commitments and counts.

The original archive remains unavailable in this environment. The
[controlled checks](../../../../tests/test_operations_rerank.py) exercise
the scorer against the existing NumPy index with 100 positions on eight
invented documents. They cover lexical ties, repeated and unknown terms,
multiple positive labels and changes to order, labels or corpus. The
historical command rejects that fixture. A [different application
protocol](guide-plan.md) uses the four fixed formulas on actual guide
links. [The comparison reversed](guides.md) against the title-aware control. No model calls or third-party text are needed for that check.
