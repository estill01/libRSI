# Discovery publication and recovery review

Read-only review of the in-progress application, acquisition, controller, store, rounds and publication paths. Tests used temporary profiles. Findings below identify the states observed while these files were under active revision. No changes were made to these modules.

## Issues reproduced

1. **High, a conflicting monitoring cohort permitted an unverified local activation.** In the original application approval path, checking for a remaining cohort did not claim it. With the real native proof, applying after a previously exposed cohort returned `stopped completed inadequate_evidence`, the new revision was active, the application remained `applied`, and rollback failed with `no active, settled artifact to withdraw`. The revised store now claims the exact monitoring keys in the approval transaction. This addresses the preflight race by inspection. Coverage should assert no adoption dispatch, approval consumption, charge or pointer change on conflict.

   Reproduce the conflict using `tests.test_dsc_controller._activation()` to start a session, then run the following before the ordinary exact approval.

   ```python
   from librsi.discovery.lineage import identifiers
   s.store.claim_evidence("s", "other-registered-check",
                          tuple(identifiers(h.cohorts.monitoring[0])))
   ```

2. **High, latest direct evidence contradicted the winning recommendation and approval still proceeded.** In `discovery.application.approve` the final audit was checked but the latest observation was ignored. With a two-cohort fixture, monitoring on the first cohort returned `recommendation_current=False`, `audit_supported=True` and `monitoring[-1].report.target_met=False`. An exact approval still reached `SessionStore.begin_application`. Reject stale recommendations before opening the transaction or consuming the next cohort. A fresh independent assessment can restore eligibility according to the registered policy.

   ```python
   from dataclasses import replace
   from tempfile import TemporaryDirectory
   from unittest.mock import patch
   from librsi.identity import digest
   from librsi.sessions import Request, Sessions
   from tests.test_dsc_controller import _activation

   base = _activation()
   def evaluate(point, group):
       if group.name == "after":
           return [{"accuracy": 0} for _ in group.cases]
       return base.evaluate(point, group)

   with TemporaryDirectory() as tmp, Sessions(tmp, replace(base, evaluate=evaluate)) as s:
       r = s.start("s", Request())
       m = s.monitor("s")
       assert not m["recommendation_current"] and m["audit_supported"]
       with patch.object(s.store, "begin_application", side_effect=RuntimeError("approval entered")):
           s.apply("s", artifact_root=digest(r["recommended"]),
                   target_root=r["active_version"], approval_id="owner")
   ```

3. **High, authority expiration strands dispatched adoption.** After interruption during the native proof, advancing a fake clock past the grant and replaying `.apply` entered the generic expiry branch in `Investigation.run`. The resulting state was `stopped completed expired`, application `approved`, one open adoption receipt. `.reconcile` rejects adoption, while exact replays no longer reach `publish`. Other activations on that target are blocked. The same ordering after a lifecycle CAS can strand a committed effect. Distinguish no-cost recovery from fresh dispatch before generic expiry handling. If the exact pass landed, reconstruct the publication from the registry, settle the existing invoice, and enable free rollback. Otherwise mark the already dispatched fixed-price attempt failed with a single invoice. An undispatched reservation can be released. On expiry during proof, the final authorize fence correctly prevents a new CAS but its failure must trigger the same accounting recovery.

   ```python
   from librsi.sessions.publication import _Review
   t = 100
   h = replace(_activation(), expires_at=150)
   with TemporaryDirectory() as tmp, Sessions(tmp, h, clock=lambda: t) as s:
       r = s.start("s", Request())
       args = dict(artifact_root=digest(r["recommended"]),
                   target_root=r["active_version"], approval_id="owner")
       with patch.object(_Review, "govern", side_effect=KeyboardInterrupt()):
           try:
               s.apply("s", **args)
           except KeyboardInterrupt:
               pass
       t = 151
       s.apply("s", **args)
       assert s.store.load("s")["open"] == 0
   ```

## Additional edge cases identified by inspection

- **Withdrawal and cancellation.** Monitor overruns call `SessionStore._record_minimum` or `.settle`, which cancel the account even when user cancellation is fenced. A verified activation can also be paused or cancelled later. Rejecting a cancelled account in `withdraw` prevents free restoration even after reconciliation. Permit exact withdrawal with no pending invoices while preserving cancelled or paused status and all bills. Use `run.save(token)` without a mandatory change when an overrun may have made room negative. A hold for zero still checks room. Recover an interrupted `withdrawal` through `.rollback` only, including when entered from running `post_application`. The updated `.answer` guard limiting continuation to `rounds` looks sound.
- **Source revocation between approval and publication.** `advance` checked the operational inquiry before `publish`. The proof can take many seconds. Recheck the grant after proof and just before the local authorization fence, with host revocation callbacks outside the SQLite transaction. Revocation must block new publication. A matching already-committed pass or invoice needs recovery even if the grant was withdrawn in the interim. Recovery must not dispatch new work with revoked data. Monitor-time checks already revalidate the pointer.
- **Competing work while recovering.** The sibling-session guard in `begin_application` prevents a second explicit activation with unresolved effects. A new session can still use the current lifecycle head as its baseline while the first interrupted application awaits verification. Consider guarding new baseline selection against a pending same-target application, withdrawal or automatic publication. The per-target owner lock serializes live callers only.
- **Acquisition accounting.** The pending-cost path includes acquisition when the question has no receipt or was released. Delayed and disputed requests retain their holds. Exact settlement binds the source, respondent and version, and use-time checks require an accepted invoiced release, retention and permission. No separate invoice bypass was found in these paths. Opaque references, permission changes, caller identity and provider cancellation remain host responsibilities.

## Scoped checks

No full test run. Temporary reproductions above used the repository virtual environment. The B44 and B45 suite and learning scenario separately passed 30 tests with 97.20% combined statement and branch coverage over their seven modules. Ruff and mypy passed over those sources and their tests and example.
