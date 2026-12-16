# Connect each decision to the work that actually ran

[Sessions and Discovery overview](sessions.md) · [Replay](../../../src/librsi/discovery/journal.py) · [Focused substitutions](../../../tests/test_session_round_links.py)

## Why the total is insufficient

In an isolated nine-round study at `eae3732`, search 1 improved the development score by 0.19 and search 2 by 0.15. Replacing the second measurement and its action reference with the first left the account total at 91 dollars. Both the session replay and the viewer's decision projection accepted the edited in-memory copy. The invoice correctly described the charges. The wrong measurement was attributed to a different attempt.

The controller's existing replay now checks these links for both ordinary sessions and Discovery. The native viewer consumes the same checked reconstruction. This change preserves the serialized replay v1 fields and requires no host callbacks or database migration.

| Record | What has to agree |
| --- | --- |
| Search | The round index, paid stage, plan, candidate, baseline and exact measurement or failed outcome. |
| Confirmation, verification | Each uses its own count of actual checks. After a failed confirmation the next successful attempt can consume an earlier verification index. |
| Two parallel arms | Compare child actions to the joined request, decision, arm and invoices. The join itself is a zero-charge operation. The original child invoices carry the cost. |
| Request for information | Bind the question to the native decision and session. A refusal can precede dispatch. When the request itself is the failed attempt it must not be invoiced again as a search. |
| Closing audit | The separately priced audit references a qualified round with that configuration. A closing score cannot be used to choose the winner. |
| Follow-up | Check the saved result, or the retained measurement digest if the information release became unavailable before the observation committed. |
| Prior history | Each v1 Discovery decision must bind the preceding development outcomes in order. The reader extends a single canonical JSON array hash with each result. It copies the running hash and adds the closing bracket to check each prefix. |

The [regression fixture](../../../tests/test_session_round_links.py) committed edited checkpoints through the store in isolated profiles, preserving the original receipts. Both readers rejected substituted search, confirmation and verification results. Other cases changed the candidate, baseline, plan, audit reference, counter, parallel request and a self-consistent proposal that omitted evidence. These checks establish local consistency. They cannot authenticate a host or independently validate its measurements.

## Focused replay checks

On the change based on `eae3732`, 25 selected cases passed across three runs. Repeat with a development installation using just these selectors.

```sh
python -m pytest -q \
  tests/test_session_round_links.py \
  tests/test_dsc_contracts.py::test_dsc_005_events \
  tests/test_dsc_parallel.py::test_parallel_registration_and_legacy_path \
  tests/test_observe_sessions.py::test_three_discovery_outcomes_from_dsc_048 \
  tests/test_observe_sessions.py::test_history_keeps_earlier_recommendation_and_recent_rounds \
  tests/test_observe_sessions.py::test_history_shows_failed_confirmation_without_releasing_direct_scores \
  tests/test_observe_sessions.py::test_applied_and_rolled_back_do_not_change_earlier_target_evidence \
  tests/test_observe_sessions.py::test_protected_overlap_withholds_the_development_comparison \
  tests/test_observe_inquiry.py::test_unusable_reply_or_reconciliation_bills_the_request_without_a_trial \
  tests/test_dsc_parallel.py::test_parallel_development_accounts_for_real_overlap \
  tests/test_observe_sessions.py::test_paused_scope_review_awaits_authority_and_decline_releases_no_new_trial \
  tests/test_observe_sessions.py::test_host_can_distinguish_a_qualified_learned_policy_from_exchange \
  tests/test_observe_inquiry.py::test_delayed_disputed_answer_settles_once_and_expires_at_the_saved_clock \
  tests/test_observe_sessions.py::test_pre_extension_pending_intent_reopens_without_relabeling \
  tests/test_observe_sessions.py::test_pending_charge_survives_cancellation_and_late_reconciliation
```

## Inspect all completed rounds

Open a watched Sessions or Discovery run at its final checkpoint. Look for
**What the controller learned** and expand any round. Pick a range for more
than eight rounds. Compare the selected proposal with the earlier recommendation.
Follow the links to individual receipts, including any parallel arms. The
separate audit link belongs to the round that was audited.

The JSON checkpoint adds `round_history` with schema `librsi.session-rounds/v1`
to the last event. It leaves the six-item summary, event count and source
journal unchanged. Each row exposes the recorded type, advice, development
comparison where available, gate outcomes and linked charges. Prices and
predictions are recorded at selection. The receipt positions start at one.
Use `events[step - 1]` to read a receipt. A missing gate result means no
recorded check. Only completed rounds appear here. Look in the invoice for
other expenses and work awaiting settlement. Sum charges only for additive
meters. Memory uses the conservative shared peak and sequential maximum.

### Evidence on the change based on `6a1344f`

* The [download check](../../../tests/test_observe_decision_reports.py)
  compared all nine choices with the owner account, replay and receipts.
  Round one remained best. Round two gained 0.12 on development, failed
  confirmation and had no verification. The compact view skipped round two.
  The full history preserved it and linked all 26 trial receipts exactly
  once. Trial charges of 89 and a closing audit of one matched the 90 simulated
  dollars in the account. Position 27 omitted the retrospective history.
* The [parallel fixture](../../../tests/test_dsc_parallel.py) kept the two
  arms and free join distinct. The paid round including both gates cost five
  of six dollars, four tokens and two evaluations, with a 7 MB shared peak.
  The [privacy checks](../../../tests/test_observe_sessions.py) withheld the
  development values on protected overlap and the failing confirmation score.
  These three checks, the ordinary rejection and the Discovery report check
  passed in a five-case run.
* `python -m docs.implementation.operations.browser --only rounds` with
  `--cli .venv/bin/librsi --browser /usr/bin/chromium --output /tmp/rounds`
  checked the two journal shapes at 1360 and 360 pixels. Keyboard paging,
  focus, opening a receipt, prefix and full downloads and source immutability
  passed. The browser fixtures use simulated meters and controlled scores.
