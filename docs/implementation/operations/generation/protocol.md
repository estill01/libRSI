# One-shot local proposal check

The question is whether one model can select an effective configuration
from aggregate development feedback under the same application contract
as a cheap rule. This is a finite exercise with an intentionally demanding
application gate. It cannot establish general model quality or deployment
readiness.

## Fixed before local inference

* Use the [existing registration](../../../../examples/session_generation.py)
  and the [same support simulator](../../../../examples/session_support.py).
  The host supplies dictionary depths 1–12. Depth zero remains the active
  baseline. Both arms count nonempty routes on 50 synthetic development
  messages at each depth. The direct rule takes the shallowest maximum.
  Only aggregate depth and count pairs accompany the model instruction.
* Request one decimal integer through the ordinary `candidate-generation`
  role. One local model, one attempt, no fallback or output repair, a
  4,096-token allowance, 16 output tokens and zero provider price. Record
  malformed, refused, truncated, unconfirmed and successful outcomes.
  Reopen each session with the same reviewed plan. Replay must issue no
  further sends. Unknown invoices require reconciliation.
* Compare any accepted proposal against the unchanged router with the
  simulator's original 10% relative accuracy target. Use native development,
  confirmation, verification and closing audit. Check the saved receipts
  and recommendation with the same Observatory `Native` reader an ordinary
  application can use. This is a comparison of registered choices.
* Separately exercise each recommended policy on nine ordinary requests and
  six requests flagged for specialist handling, using new message templates
  and known vocabulary. Count only the intended team as correct on ordinary
  requests. An automatic route on any protected request blocks adoption.
  Run both policies again with a host override that respects a trusted
  escalation flag. This flag is an assumed host input. No learned policy
  infers it. Compare with the unchanged rule and the guarded direct control.
  Keep deployment disabled in every case.

The [consumer](../../../../examples/model_proposals.py) fixes the input
templates and checks. Its SHA-256 before local inference was
`4609579eac3a7afa20aa29eefaf967a8925f76e7d34387fa3ccddb2202af9a38`.
The core reference was `2ed0d52f1fdccd079f697a48448e7b681250a921`.
The model was a local Qwen3 0.6B Q4_K_M GGUF, with deterministic decoding,
seed 1701, three CPU threads and thinking disabled. File SHA-256
`ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a`.
This records a setup decision. The client cannot attest to server weights.
