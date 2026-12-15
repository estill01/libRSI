# Can one structured model proposal improve worker reservations?

**D6 prospective protocol.** Freeze this design, the [consumer](typed_study.py),
the optional [local worker](typed_worker.py) and the
[offline tests](../../../../tests/test_typed_study.py) before the first
model call. Preserve all [earlier unsuccessful calls](README.md). This
exercise changes the task, context budget, provider binding, output
grammar and evaluation. A difference cannot be attributed to any single
change.

## Questions and stop

1. Can a local model propose two distinct bounded configurations in one
   native `hypothesis-generation` response? Count a success here only
   when the unmodified response passes the ordinary validator and both
   candidates receive training measurements. Separately record selection,
   review, application inside a simulator, verification and any rollback.
2. Does the resulting policy have lower loss than both unchanged behavior
   and a cheap direct use of the same information? Require native
   verification, a strictly positive total saving against each alternative
   on **both** external panels and zero protected capacity violations.
   Judge the setting left active in the simulation. Report all proposals
   separately even if they lose. No post-hoc choice among them.

Stop after **one model dispatch**, even if refused, truncated, late,
unconfirmed, invalid, unhelpful or interrupted. No extra generation,
fallback provider, repair or change to a live application. A refused
preflight allows zero sends. Stop on any inconsistent receipt. This is a
test of typed participation on one finite synthetic problem. It cannot
show that feedback caused a choice, prove historical novelty, establish
a model advantage elsewhere or demonstrate net financial benefit.

## Fixed experiment

Before seeing the demand of a batch, reserve `base` workers, plus
`boost` workers if a forecast marks it busy. Each worker serves one job.
Loss is **twice the number of unserved jobs plus idle workers**.
The current strategy always reserves one worker. Both arms receive
four actual measurements of that strategy through `AdaptiveLoop.run_task`.
Case IDs and payloads are distinct across the three native panels.

| Panel | Quiet demands | Busy demands | Visibility |
| --- | --- | --- | --- |
| Development | 2, 4 | 6, 8 | Both proposers |
| Forward shadow | 3, 5 | 5, 7 | Native checks only |
| Verification | 1, 6 | 4, 9 | Native checks only |

The first proposal sets a constant reservation between two and nine.
The second sets a base and positive boost each between one and nine.
This gives **648 possible pairs**. The grammar fixes the object structure,
these two policy families, count bounds, a short ASCII statement, one
of three directions for loss and a confidence in tenths. It supplies
no candidate list or winning counts. The host fixes the policy families
and baseline. The model chooses the three free integers. The model
receives the original structured request including the task, baseline,
policy and measured feedback. No control result or held-out input is in
that request. Model prose and confidence carry no decision authority.

The direct proposer takes the smallest empirical two-thirds quantile of
the demand, first pooled, then separately for quiet and busy batches.
The latter pair gives the base and the increase on busy batches.
An extra worker removes two points of cost when demand exceeds staffing
and adds one when it does not. The first staffing level covering at least
two thirds of observations minimizes this observed loss. Both proposers
receive an identical feedback digest. The direct proposer needs no
extra evaluation or model call.

Each arm has one new, compressed `LocalLearningStore` in a fresh output
directory. The consumer pauses at the native reasoning request to inspect
it before dispatch. Allow one proposal action, two candidates, up to
36 subsequent adapter calls and at most one independent review after the
four development calls. No follow-ups. Use the native comparison and
governance rules with a minimum effect of 0.5 loss points. The review
requires a passing shadow evaluation and a maximum of twelve workers for
any forecast. Enable application **only to the disposable simulator
profile** to exercise the native disjoint verification and rollback path.
The control and a synthetic transport fixture were run during development.
The direct policy verified. One valid fixture produced a rollback despite
passing review. Neither observation is model evidence.

## Independent capacity check

Enumerate quiet demand 1 through 5 and busy demand 5 through 9, crossed
with 3, 6 or 10 available workers. Repeat the same 30 batches with the
forecast inverted. Capacity represents an independent concurrent load.
Count requests above capacity. Before assignment, the host admits only
workers that fit. Count actual served jobs and idle workers individually
with a separate evaluator. Report guarded loss, missed jobs, idle workers
and all capacity violations. This assumes the available count is accurate.
These panels reuse demand levels and are deterministic stress tests.

Assess the initial policy once, each valid proposal once, and each arm's
final simulated policy once, including a restored baseline. Each check
costs 60 synthetic batches, at most 420 in all. These checks never feed
the proposer or override native selection.

## Permission, costs and replay

Use one `Connections` session limited to a single local typed provider,
one role, one call, two routing units, zero purchase price, 320 output
tokens and a 60-second account deadline. The transport has a 30-second
timeout. Record the reservation separately from reported tokens. An
ambiguous transport retains the full allowance. Retain the pending intent
on interruption and reconcile locally. The output directory must be new
and its exclusive intent marker prevents another send through that study.

Read the pass again after closing and reopening the store. The result,
active snapshot and callback counts must agree. Check against the
read-only `Native` view, the account and the reasoning receipt. The
portable receipt includes settings, comparisons, hashes and aggregate
costs. Keep the private journals outside the source tree. Exclude request
and completion text. Host clocks cover the pass, replay, verification
of receipts and external scoring of proposals and active policy. They
exclude development and preflight. Worker CPU, peak resident memory on
Linux, inference time and full transport elapsed time are separate.
Waiting time overlaps. Never add the nested clocks or duplicate a charge
from the same receipt. A zero provider rate leaves electricity, machine
and opportunity costs unpriced.

## Reproduce the preview

Use a checkout with libRSI installed and CPython 3.12.14. Plain preview
runs the synthetic observations without loading a model. The optional
second command uses a separate trusted interpreter with
`llama-cpp-python==0.3.38`, a local Qwen3 0.6B Q4_K_M file and vocabulary
only. It checks the grammar with a synthetic answer. No inference server,
network, download, key or new libRSI dependency is required.

```sh
study=docs.implementation.operations.generation.typed_study
python -B -m "$study"
python -B -m "$study" --worker-python "$WORKER" --gguf "$WEIGHTS"
python -B -m pytest -q tests/test_typed_study.py
```

The registered worker uses CPU with three threads, seed 1701,
temperature zero, ChatML with an empty thinking block and a context of
8,192. The SHA-256 of the GGUF is
`ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a`.
The preview measured 6,206 UTF-8 request bytes, 2,591 ChatML tokens
and 72 syntax-fixture tokens. Reserving one token per request byte,
256 for the envelope and 320 for output gives **6,782 tokens**.
No model completions were requested during preflight.

The reviewed authorization root is
`6c74aadee1f288018cc66467a82a712826a4a3962ce5eb7452045463cde89560`.
It binds both script hashes, the grammar, model, policy revision,
feedback, prompt, request and limits. The preview used the core at
`340619e0d73704f0c9db0559f4034ad9e9520bae`.
Only an explicitly authorized attempt adds
`--send NEW_DIRECTORY --expect REVIEWED_ROOT` to the second command.
A fresh directory would start a separate experiment.
