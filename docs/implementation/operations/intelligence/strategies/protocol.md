# L13 · Matched acquisition protocol, version 1

Freeze [the design](design-v1.json), route procedures and analysis before
collecting the model suggestion or scoring any protected cases. Keep the
first result even if a simple method wins. All jobs are synthetic. The
question is whether choosing a source from earlier results covers the
cost of learning that choice under a change in conditions.

## Same decisions, different sources

Use the [metered fee rule](../metered/README.md) and the [two-installation
study's](../transfer/README.md) original finding. The host must choose
how many of 1,000 ranked requests to forward after a cheap first pass.
On each batch the first pass misses the first D requests. The full
model is exact. Forwarding k corrects the first min(D, k) mistakes.
A batch must have at least 950 correct answers. Fees are 3 per first
pass and 12 per full call. The direct incumbent only uses full calls.
A volume contract discounts the incumbent alone to 10. All prices
and values below are integer microUSD, including the price of delay.

For each of the three difficulty hints use four development families
(biases −23, −5, +5 and +14) and eight separate assessment families.
Each assessment has a second window with the same family, updated
observations and the fixed shift in the design. Use zero-based indices
within each hint for the economic and disclosure overrides, only on
assessment and later use. D is the hint plus family bias, window shift
and a batch residual. Generate the residual from the first byte of
SHA-256 of UTF-8 `seed/window/hint/index/panel/batch`, modulo 41, minus
20. Names are `development`, `assessment`, `later` and `probe`, `verify`,
`outcome`. Batch indices start at zero. The protected outcome cannot
enter the proposal or local verification. Deterministic synthetic
separation does not establish external blinding.

1. **Local search** finds the smallest allowed cutoff passing one local
   probe. Use the largest if none passes.
2. **Model** uses a single frozen proposal table for the three hints.
   Give only the hints, training distribution bounds, tariff, objective,
   loss rule and admissible actions to an optional model. Record only
   the validated cutoff table. If the interface is unavailable or the
   table is invalid, identify the fixed stand-in in the design. No calls
   during replay. Charge the declared hypothetical per-use quote in
   either case. It cannot establish an actual price or live model effect.
3. **Computation** evaluates the portable fee and quality graph for
   increasing cutoffs under the conditional premise D = hint + 10.
   Choose the first supported one or withhold.
4. **Retrieval** reopens the pinned original product through a current
   local owner, checks its conditions against the nominal hint and
   uses the source's mean forwarding count only when supported.
5. **Delegation** commissions an in-process worker on eight local probe
   counts. It checks the complete menu against all eight, selecting the
   cheapest passing cutoff or withholding. Bind the approved projection
   and verify settlement. The standalone local route sees probe zero.
6. **Automatic** learns once from the five fixed development arms and
   makes a fresh selection on each later task. It pays for and executes
   only the chosen route. It has no access to the matched rivals' scores.

## Eligibility, decisions and accounting

All arms include stopping at zero. The five fixed arms each appraise
one offer with the optimistic saving at the lowest cutoff, subject to
the same cash limit, delay price and consent. The restriction on sharing
blocks model and worker dispatch. The automatic arm uses each route's
mean realized development gross at the same hint, subtracts one quarter
of the observed range as a downside allowance and reprices relative to
the current incumbent. Use zero gross for a hold and the stipulated loss
for a later quality breach. Clip repriced benefits to the optimistic
ceiling. The selector quotes the full setup and operating allowance
before dispatch. Break ties using the public selection policy. Do not
train on protected outcomes or change the selector between windows.

A dispatched route incurs its acquisition fee and priced synthetic delay,
even if it withholds. A proposed cutoff incurs the verification fee.
Check every verification batch. Hold on any floor breach or nonpositive
gross savings after all quoted costs. A surviving choice incurs setup
and overhead over the 128-use horizon. Score the independent five-batch
outcome. Any breach voids the gain and incurs the fixed loss once.
Otherwise credit 128 times the per-batch saving. The assessment harness
is common and unpriced. These are finite, modeled cash flows. No
customer decision, live deployment, real invoice or field benefit is
measured. Include the entire development acquisition, verification,
delay and incurred implementation bill against the automatic strategy,
even for choices that failed. Allocate it evenly over the 48 protected
tasks for paired contrasts. Do not credit development gains. Report
the unamortized comparison as a diagnostic.

## Analysis

Retain every arm, the group key, proposal, selection identity, projected
and measured gains, vetoes, work counts, delay, expenses and final
disposition. Recompute the entire ledger from the design and the
normalized proposals with a separate standard-library reader. Report
losses, foregone gains against the best observed action including stop,
and totals by window. For each fixed strategy and stopping, compare
automatic minus that strategy after training. Bootstrap the 24 paired
family differences (both windows together) with replacement using
`random.Random`, 4,000 draws, reusing the same indices across contrasts.
Report the 2.5% and 97.5% ordered endpoints (indices 100 and 3899)
of the mean difference per task. These descriptive ranges summarize
variation across constructed families. No significance or population
claim follows from them.

## Recording conventions before scoring

The version 1 model interface returned no usable response. Freeze the
[predeclared stand-in](model-v1.json). A subsequent response would require
a new study. The stored proposal digest covers the exact synthetic prompt.
The numerical projection alone cannot establish where a response originated.

Record integer microUSD per task. Preserve the exact training total for
the paired calculation, rounding reported means and interval endpoints
to two decimal places only at display time. Ordered families are by
ascending hint then index. Use 24 successive `randrange(24)` calls
per draw. For each task report missed gain against the best fixed route
or zero. Include the automatic training share when reporting its missed
gain. Count gross savings only after verification and outcome checks.
Report acquired probe batches, evaluation counts, verification and
outcome batches, and the number of batches represented by each successful
implementation separately. Time is a synthetic quote in seconds. Development
uses the ordinary tariff, with disclosure allowed and no later shift.
