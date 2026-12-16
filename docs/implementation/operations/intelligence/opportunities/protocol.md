# Would this owner want the interruption?

Version 1 is a synthetic test of [notification advice](../../../../intelligence-demand.md#learn-which-leads-merit-attention).
The decision is which items to bring to the top of a private review
queue. Every authorized item stays in the inventory. Sending an alert,
paying for a license and deploying a change require separate decisions.

## Freeze before scoring

Freeze [design-v1.json](design-v1.json), [the generator](workload.py),
the decision code and scoring rules together in Git before evaluating
the two later windows. Use the seed as published, once, across all
rules. No model, external content or sample from a deployed system
is needed. A rerun checks reproducibility. Changes to the rules or
population require a new panel for any fresh comparison.

The example is a reader trying to reduce database reads. The 96
development reviews use distinct sources and families. Each later
window has 48 new family batches with fresh identifiers and publishers.
The protected tail has 12 batches per window. Its useful work relies on
cross-topic leads or a pair. The shift window stresses unreliable tags,
new intents and expensive mistakes. These are generated contrasts with
shared templates. They cannot estimate generalization to new domains.

Each batch has eight permitted items after excluding two other records,
one expired and one unavailable. Include empty results, a topical decoy,
a useful distant method, negative evidence and a pair of complementary
offers. Measure a miss even if the old rule never showed the item.
The order, permissions, assessments and independent workload outcomes are
fixed for every arm. Only approved metadata enters ranking. A local,
finite check can additionally evaluate the published capacity condition.
A positive condition is not proof the method will help. Record its errors
against a separate synthetic compatibility flag. Count a useful warning
separately from a successful method.

## Alternatives and prices

* Silence is the no-notification control. Chronological takes the first
  three. Topic takes up to three exact matches. Lexical counts distinct
  shared words. Structural filtering uses declared capability coverage.
  The bundle rule favors both members of the displayed complement before
  single methods. Preserve arrival order on tied scores.
* Screen evaluates a portable capacity requirement for each permitted
  candidate. Prioritize complete capability coverage among conditionally
  supported candidates. Withhold a missing or failing condition.
* Learned is the ordinary one-split rule, fitted only on reviewed
  development labels. Use at most its first three suggested alerts.
  Unfamiliar metadata combinations abstain. No rule sees held-out labels.
* Cap every active rule at eight records, eight finite screens and three
  alerts. Use fixed synthetic quarter units from the design. Each delivered
  useful item earns 32 ticks. Complementary items earn their credit only
  together. Each alert costs 8 in the primary analysis. Repeat accounting
  at 4 and 16 without refitting. Active scans cost 4 per batch. Screens
  cost 1 each. Charge the learned arm one tick per reviewed development
  label plus 8 for fitting, once in **each** window as a standalone trial.
  Silence costs zero. No actual financial return or invoice is observed.

## Measurements and decision

Report permitted coverage, conditional screen failures, input bytes,
notification count, empty batches, unwanted alerts, missed leads by
cause, joint delivery and protected recall. Precision is useful
notifications divided by notifications actually made. Recall uses all
useful items in the full eligible inventory. Also report yield over all
three slots per batch. A zero denominator is undefined. A relevant
complement counts in retrieval even when its partner is missing. Credit
in the utility calculation still requires both. Report separate measured
timings for the local process. They are descriptive and unpriced.

The synthetic oracle supplies all labels to the auditor. The partial
panel observes every historically exposed item and a deterministic
sample of unshown items. For incomplete reviews report attainable
precision and recall bounds and conservative paired utility bounds.
Missing labels never train the learner. Compare against **every** simple
control, including the best observed one, on the same batches. Use the
same 4,096 deterministic paired family resamples per window and report
the one-sided lower 5th percentile of total advantage after setup.
These are sensitivity estimates for this generator.

Retain the simpler choices unless, in **both** windows, learned utility
exceeds every control at every price, its primary lower paired estimate
and worst-case missing-label advantage are positive against each,
protected recall is no worse than the strongest primary utility control,
at least 60% of labels are reviewed, and no permission or resource bound
fails. Ties in naming the strongest control follow design order.
Passing would justify another controlled test only. Never change a
live setting from these results.
