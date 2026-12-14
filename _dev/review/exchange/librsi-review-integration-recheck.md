# Discovery and sessions integration recheck

I used small finite-panel registrations and local simulated invoices. The review covered the working tree and the fixes made during the review. No network traffic, providers, benchmark reruns, commits or broad regression suites were involved.

## Findings

- **High · An unfunded dependent experiment could receive a continuation approval.** With an $8 diagnostic, a $2 terminal search, $2 of direct checks and $1 of closing audit, a paused scheduled run offered a $9 total as funded. Reopening the profile and accepting $9 completed immediately as `insufficient_information` at zero spend. The $13 option worked. In least-cost mode with $2 preparation, the same mismatch was $11 versus $15. `src/librsi/sessions/rounds.py:580–649,685–725` now prices complete eligible paths for registered static economic and least-cost menus. It uses the largest review room for the menu, then checks each proposed increment against that room, the existing non-dollar allowances, period limits and closing reserve. The read path calls neither proposal nor research callbacks. The new tests verify that rejected dollar and token grants leave the checkpoint and receipts unchanged. Preparation occurs once over multiple workers, even when an approval ID is replayed.

- **High · Manual pause after consent could pay for an orphaned prerequisite.** If scope consent arrived before a scheduled slot, pausing again left a frozen diagnostic with a linked forecast. An accepted $9 increment actually spent $8 then stopped without funds for the rest of the experiment. The correction in `src/librsi/sessions/rounds.py:475–482,520–578,685–696` checks the exact linked panels and prices future steps from the frozen registered menu. Existing receipts and holds remain separate. A new $9 offer is unfunded and rejected before spend. $13 restores the ability to attempt the authorized diagnostic. Further scope changes still need their own consent.

- **Medium · The least expensive opening forecast could omit cheaper linked routes.** With an independently forecast $18 route alongside the $13 linked option, the explanatory opening minimum was $18, yet the complete run qualified at $13. Lowering the cap to $13 then revealed that cheaper forecast. `src/librsi/sessions/planning.py:543–594,670–684` compares feasible complete paths and standalone offers, prices setup and audit once, and prefers a standalone route on a tie. If the token cap excludes the linked route, the $18 option remains the minimum. The pinned physical minimum and existing plan identity are unchanged. The explanatory `resolution.opening` can be higher than the cheapest physical action.

- **High · Evidence consumed during a scope pause.** A second run could use the pending route's independent panels while the first waited for scope consent. The first run still advertised the terminal route as funded, spent $2 on search, then stopped for inadequate evidence. The controller owner added the fresh-panel recheck in `src/librsi/discovery/consent.py:87–114,141–142`, `src/librsi/discovery/insights.py:169–170` and `src/librsi/sessions/rounds.py:735–746`. A repeat of the same scratch case now reports `fresh_evidence_unavailable`, shows the offer as unfunded and rejects stale approval. Separate tests exercise ordinary continuation if a second run consumes the terminal panels. Read checks make no claims. The transactional reservation remains authoritative.

- **Medium · Valid invoice units could be omitted from discovery projections.** Numeric meters called `labels` and `rows` were suppressed alongside private observations. The registered charge remained on the ledger but could vanish from the preview, receipts, total spend and decision card. `src/librsi/discovery/reporting.py:36–86,100–165` now recognizes full paths to public amount maps, including stage totals, route prices, scope offers and replay invoices. The focused fixture verifies the final $13, four labels and two rows against replay and receipts under read, mutate and apply roles. Strings, booleans, nested private values and unrelated numeric fields sharing those names remain redacted. The read projection still excludes checkpoints.

## Bounds of the result

Forecasts provide prospective estimates. Future evidence, scope changes and permissions are still checked when work becomes executable. Generator-only routes cannot be forecast as if they were a uniquely bound static menu. Review cannot enumerate arbitrary unoffered work. An independent milestone and a successful audit remain separate facts. Where the target was achieved and no further action could fit, the existing policy could report `budget_exhausted` while both `target_met` and `audit_supported` were true. This follows the explicit stop priority in `src/librsi/sessions/policies.py:369–374` and was left unchanged.

## Reproduction and verification

The four small scripts in `/tmp/rev-sessions-recheck` run against the working tree. Their output now demonstrates the corrected behavior. Run from `/workspace/libRSI`.

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD:$PWD/src" TMPDIR=/tmp/rev-sessions-recheck
for script in recheck guardedpause scopeprobe redaction
do
    .venv/bin/python -B "$TMPDIR/$script.py"
done
.venv/bin/python -B -m pytest -q -p no:cacheprovider --no-cov \
  tests/test_discovery_paths.py::test_opening_compares_standalone_and_linked_forecasts \
  tests/test_discovery_paths.py::test_paused_path_needs_a_complete_new_allowance \
  tests/test_discovery_paths.py::test_priced_continuation_rechecks_terminal_evidence_before_setup \
  tests/test_discovery_paths.py::test_pausing_after_scope_acceptance_keeps_the_terminal_quote \
  tests/test_discovery_paths.py::test_discovery_public_costs_retain_registered_numeric_meters \
  tests/test_dsc_interfaces.py::test_discovery_public_projections_hide_private_material \
  tests/test_dsc_interfaces.py::test_dsc_067_report \
  tests/test_discovery_paths.py::test_each_leg_needs_independent_scope_consent \
  tests/test_exploration_sessions.py::test_exploration_preflight_while_round_in_progress \
  tests/test_discovery_paths.py::test_opening_plan_binds_complete_priced_forecast \
  tests/test_discovery_paths.py::test_one_preparation_and_one_audit_before_spending \
  tests/test_discovery_paths.py::test_scheduled_route_needs_a_slot_before_expiry \
  tests/test_exchange_sessions.py::test_manual_pause_prices_match_approval_after_reopen \
  tests/test_exchange_sessions.py::test_preview_never_generates_new_host_proposals \
  tests/test_exchange_sessions.py::test_forecasts_must_describe_one_affordable_opening_route \
  tests/test_exploration_sessions.py::test_exploration_each_approval_keeps_all_caps \
  tests/test_exchange_sessions.py::test_intervening_claim_prevents_new_authority
files=(src/librsi/sessions/{planning,rounds}.py tests/test_discovery_paths.py src/librsi/discovery/reporting.py)
.venv/bin/ruff check "${files[@]}"
.venv/bin/ruff format --check "${files[@]}"
.venv/bin/python -B -m mypy --cache-dir="$TMPDIR/mypy" "${files[@]}"
```

Twenty-one selected cases passed across the focused runs. Six cases are new in `tests/test_discovery_paths.py:92–270`. Ruff, formatting and mypy passed on all four touched files.

