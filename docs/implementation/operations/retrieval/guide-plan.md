# Does the SciFact formula transfer to a documentation index?

**Plan fixed before computing retrieval outcomes.** Use the existing
[November study](README.md), its two generated expressions and its two
controls. The new question is whether the first expression is worth
testing further on a different application. No training, new inference,
rule selection on this panel or deployment is authorized.

## Population

Use [these frozen inputs](guide-inputs.json) from
[7638323](https://github.com/estill01/libRSI/tree/7638323805c6745c4d285b11ef3a14f3474fcf68).
The [extractor](guide_inputs.py) reads the root README and 113 direct
Markdown children of `docs` from Git. It drops matched fenced code and
uses parsed internal document links as the task. Given a link phrase,
find the intended destination. Exclude self-links, images, destinations
outside this set, anchors longer than 100 characters, anchors without
letters and destinations outside the simple inline-link grammar. Fragments
point to their containing document. Remove parsed inline links, including
text and destinations, from the searchable pages.

The 397 eligible references yield 354 unique sequences after splitting
lowercase to uppercase boundaries, lowercasing and extracting ASCII words
and numbers. Four have multiple destinations. Drop those completely.
Count each remaining query once. Freeze two panels by term count.

| Query length | Distinct queries | Distinct intended documents |
| --- | ---: | ---: |
| One or two terms | 193 | 89 |
| Three or more | 157 | 77 |

This is a census of extracted tasks from one source revision. Repeated
documents, shared authorship, titles, other mentions and writing conventions
can influence relevance. The simple parser can miss Markdown constructs.
The task captures a specific author-chosen destination. A different guide
can also be useful. This is neither independent user traffic nor a sample
of other projects. It cannot qualify T-13, T-14 or E2E-009.

## Comparisons and decision

Use the four frozen configurations exactly as published. Run the existing
[FormulaIndex](../../../../examples/llm_search.py) on the cleaned documents.
Use the first line as the title and lexicographic file order for tied
scores. Each case earns 1 divided by the destination's rank in the first
five and zero for a miss. The protected metric is the fraction at rank one.

1. The historical reference counts terms. Use fixed BM25 with a title
   bonus as the stronger incumbent in this study. No deployed application
   is assumed to use either rule.
2. Evaluate the first selected model formula as the primary challenger.
   To recommend further investigation require **all** of these on **each**
   length panel. Mean reciprocal rank must improve by at least 0.01 over
   raw counts, it must strictly beat the incumbent, and the fraction first
   must match or beat both controls. Apply the existing finite-panel
   [evaluation policy](../../../../src/librsi/sessions/metrics.py).
3. Report the later formula from the end of the instruction study under
   exactly the same criteria, as a diagnostic. Its score cannot rescue the
   primary decision. The instruction revisions had been rejected.
4. Keep the complete results including losses and ties. Show raw top-five
   identity commitments, rank histograms, mean reciprocal rank and
   win, tie and loss counts on matched queries. Summaries across both
   lengths are descriptive and cannot override either panel.

## Cost and reproduction

Run four rankings per query, reusing the two controls within a panel.
The application cap is 1,400 rankings and zero model calls. Record the
work performed once in the ordinary application journal. Report separate
process and wall times for the local investigation and the independent
check. Reading or verifying a saved result earns no new experimental
evidence. Do not attribute the November model's tokens to this application
or turn execution time into a projected monetary saving.

Use a second, scalar implementation of the four expressions to check
**all five ranks** and exact reciprocal credits for every comparison.
Have it consume the frozen inputs directly and compare the native
panel reports through `verify_comparison`. Keep the first run and
report any disagreement. No model or model-generated code is executed
by this verifier. Recomputing ranks from a user-supplied, hash-matched
SciFact ZIP is a separate optional check. A successful documentation
comparison will not establish a fresh replication of the original study.
