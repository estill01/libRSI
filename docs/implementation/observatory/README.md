# libRSI Observatory

Run a bounded investigation, inspect what changed and why, and revisit the evidence without repeating the work. Local operation and provider choice stay under host control.

**36 tasks · 69 dependencies · 10 waves**

Edit [register.json](register.json) and run `python plan.py` in this directory. Use `--check` to validate the graph, referenced evidence and generated view. Use `--ready` for unblocked work, `--remaining ID` for unfinished steps or `--impact ID` for dependent tasks.

[Interactive graph](graph.html) · [Scope and verification](method.md) · [Graph tool](plan.py)

[Maintenance decision](assessment.md) · [Installed build](installation.md) · [Browser checks and screenshots](browser-notes.md) · [Seven-minute tour](../../observatory.md#give-a-seven-minute-tour)

## Parallel work

Tasks in a wave have no dependencies on each other. Start any task once its own parents clear. A checked item has focused behavioral evidence. A measured item has an experiment, including inconclusive and unfavorable results. External items require additional inputs or independent observations.

**Frontier** No local tasks ready

```mermaid
flowchart TD
    O-01["O-01 · Preserve the previous assessment"]
    O-02["O-02 · Define a public observation contract"]
    O-01 --> O-02
    O-20["O-20 · Register optional connections"]
    O-01 --> O-20
    O-25["O-25 · Opt in to a compatible registry"]
    O-01 --> O-25
    O-35["O-35 · Obtain independent transfer outcomes"]
    O-01 --> O-35
    O-03["O-03 · Keep a durable local history"]
    O-02 --> O-03
    O-04["O-04 · Run one real offline comparison"]
    O-02 --> O-04
    O-12["O-12 · Observe an existing workspace"]
    O-02 --> O-12
    O-13["O-13 · Ground a goal before spending"]
    O-02 --> O-13
    O-16["O-16 · Reopen experience after change"]
    O-02 --> O-16
    O-17["O-17 · Test applicability and exceptions"]
    O-02 --> O-17
    O-18["O-18 · Price further research"]
    O-02 --> O-18
    O-19["O-19 · Investigate the search procedure"]
    O-02 --> O-19
    O-21["O-21 · Route authorized reasoning"]
    O-20 --> O-21
    O-24["O-24 · Demonstrate two independent instances"]
    O-02 --> O-24
    O-05["O-05 · Launch and stop on loopback"]
    O-03 --> O-05
    O-04 --> O-05
    O-08["O-08 · Pause, cancel and recover"]
    O-03 --> O-08
    O-11["O-11 · Publish scoped human and JSON reports"]
    O-03 --> O-11
    O-14["O-14 · Run a bounded host investigation"]
    O-13 --> O-14
    O-03 --> O-14
    O-15["O-15 · Show autonomous exploration"]
    O-04 --> O-15
    O-13 --> O-15
    O-22["O-22 · Test learned routing and fallback"]
    O-02 --> O-22
    O-21 --> O-22
    O-06["O-06 · Separate observation from authority"]
    O-05 --> O-06
    O-07["O-07 · Watch a first investigation"]
    O-05 --> O-07
    O-23["O-23 · Use a provider in a real workflow"]
    O-14 --> O-23
    O-21 --> O-23
    O-30["O-30 · Curate and present the catalog"]
    O-04 --> O-30
    O-15 --> O-30
    O-16 --> O-30
    O-17 --> O-30
    O-18 --> O-30
    O-19 --> O-30
    O-22 --> O-30
    O-24 --> O-30
    O-31["O-31 · Document first use and extension"]
    O-05 --> O-31
    O-12 --> O-31
    O-14 --> O-31
    O-25 --> O-31
    O-09["O-09 · Compare measurements and cost"]
    O-07 --> O-09
    O-10["O-10 · Replay history without new work"]
    O-07 --> O-10
    O-08 --> O-10
    O-26["O-26 · Launch from a stated goal"]
    O-07 --> O-26
    O-14 --> O-26
    O-15 --> O-26
    O-28["O-28 · Configure models with explicit scope"]
    O-07 --> O-28
    O-20 --> O-28
    O-21 --> O-28
    O-23 --> O-28
    O-29["O-29 · See what crosses the network"]
    O-07 --> O-29
    O-24 --> O-29
    O-25 --> O-29
    O-33["O-33 · Rebuild and verify the installed experience"]
    O-30 --> O-33
    O-31 --> O-33
    O-27["O-27 · Make findings discoverable"]
    O-09 --> O-27
    O-10 --> O-27
    O-11 --> O-27
    O-32["O-32 · Check usability at two widths"]
    O-26 --> O-32
    O-27 --> O-32
    O-28 --> O-32
    O-29 --> O-32
    O-30 --> O-32
    O-34["O-34 · Assess maintenance readiness"]
    O-06 --> O-34
    O-08 --> O-34
    O-12 --> O-34
    O-32 --> O-34
    O-33 --> O-34
    O-36["O-36 · Qualify production deployment"]
    O-34 --> O-36
```

Wave | Work | Owner | Needs | Status
--- | --- | --- | --- | ---
1 | [O-01](#o-01) Preserve the previous assessment | Review | – | checked
2 | [O-02](#o-02) Define a public observation contract | Runtime | O-01 | checked
2 | [O-20](#o-20) Register optional connections | Models | O-01 | checked
2 | [O-25](#o-25) Opt in to a compatible registry | Network | O-01 | checked
2 | [O-35](#o-35) Obtain independent transfer outcomes | Evidence | O-01 | external
3 | [O-03](#o-03) Keep a durable local history | Runtime | O-02 | checked
3 | [O-04](#o-04) Run one real offline comparison | Demos | O-02 | measured
3 | [O-12](#o-12) Observe an existing workspace | Integration | O-02 | checked
3 | [O-13](#o-13) Ground a goal before spending | Integration | O-02 | checked
3 | [O-16](#o-16) Reopen experience after change | Demos | O-02 | measured
3 | [O-17](#o-17) Test applicability and exceptions | Demos | O-02 | checked
3 | [O-18](#o-18) Price further research | Demos | O-02 | checked
3 | [O-19](#o-19) Investigate the search procedure | Demos | O-02 | measured
3 | [O-21](#o-21) Route authorized reasoning | Models | O-20 | checked
3 | [O-24](#o-24) Demonstrate two independent instances | Network | O-02 | checked
4 | [O-05](#o-05) Launch and stop on loopback | Runtime | O-03, O-04 | checked
4 | [O-08](#o-08) Pause, cancel and recover | Runtime | O-03 | checked
4 | [O-11](#o-11) Publish scoped human and JSON reports | Runtime | O-03 | checked
4 | [O-14](#o-14) Run a bounded host investigation | Integration | O-13, O-03 | checked
4 | [O-15](#o-15) Show autonomous exploration | Demos | O-04, O-13 | measured
4 | [O-22](#o-22) Test learned routing and fallback | Models | O-02, O-21 | measured
5 | [O-06](#o-06) Separate observation from authority | Runtime | O-05 | checked
5 | [O-07](#o-07) Watch a first investigation | Interface | O-05 | checked
5 | [O-23](#o-23) Use a provider in a real workflow | Models | O-14, O-21 | checked
5 | [O-30](#o-30) Curate and present the catalog | Demos | O-04, O-15, O-16, O-17, O-18, O-19, O-22, O-24 | measured
5 | [O-31](#o-31) Document first use and extension | Integration | O-05, O-12, O-14, O-25 | checked
6 | [O-09](#o-09) Compare measurements and cost | Interface | O-07 | checked
6 | [O-10](#o-10) Replay history without new work | Interface | O-07, O-08 | checked
6 | [O-26](#o-26) Launch from a stated goal | Interface | O-07, O-14, O-15 | checked
6 | [O-28](#o-28) Configure models with explicit scope | Interface | O-07, O-20, O-21, O-23 | checked
6 | [O-29](#o-29) See what crosses the network | Interface | O-07, O-24, O-25 | measured
6 | [O-33](#o-33) Rebuild and verify the installed experience | Release | O-30, O-31 | checked
7 | [O-27](#o-27) Make findings discoverable | Interface | O-09, O-10, O-11 | checked
8 | [O-32](#o-32) Check usability at two widths | Release | O-26, O-27, O-28, O-29, O-30 | checked
9 | [O-34](#o-34) Assess maintenance readiness | Release | O-06, O-08, O-12, O-32, O-33 | checked
10 | [O-36](#o-36) Qualify production deployment | Evidence | O-34 | external

## Acceptance and limits

### O-01

Compare the existing launcher, session, goal, routing, tuning, projection and Exchange paths against the requested workflows. Pin all previous registers.

**Verification** · Reconcile Git revision, registers and public handoff.

History is evidence for its own build.

- [`method.md`](method.md)
- [`release.md`](../audit/release.md)
- [`qualification.sha256`](../audit/qualification.sha256)

### O-02

Accept bounded, versioned activity, experiments, costs, findings and a distinct terminal disposition. Keep provenance and separate observed, qualified, approved and active choices.

**Verification** · Exercise typed validation, native receipts and invalid observations.

Host callbacks must supply truthful aggregates.

- [`contracts.py`](../../../src/librsi/observatory/contracts.py)
- [`test_an_observation_copies_aggregate_evidence_and_checks_the_next_boundary`](../../../tests/test_observe_contracts.py)
- [`test_reject_incomplete_unbounded_and_private_observations`](../../../tests/test_observe_contracts.py)
- [`test_catalog_reads_cannot_execute_or_approve_a_proposal`](../../../tests/test_observe_contracts.py)

### O-20

Use named credential sources, fixed destinations and host extensions. Explicitly check availability, discover models, support manual entries and disable or remove connections.

**Verification** · Run deterministic provider fixtures and check pinning, status transitions, failures and privacy.

No hosted inference or live provider qualification without separate authority.

- [`connections.py`](../../../src/librsi/providers/connections.py)
- [`_model_sources.py`](../../../src/librsi/providers/_model_sources.py)
- [`test_catalog_never_discovers_or_calls_models_during_reads_and_no_raw_credentials`](../../../tests/test_observe_connections.py)
- [`test_local_openai_compatible_endpoint_and_redirect_refusal`](../../../tests/test_observe_connections.py)
- [`test_discovery_cannot_undo_concurrent_revocation`](../../../tests/test_observe_connections.py)
- [`observatory-models.md`](../../observatory-models.md)

### O-25

Connect only to approved registries. Discover, review, evaluate, share authorized information, inspect changes and disconnect.

**Verification** · Check denied operations, explicit refresh and independent local authority with the public registry contract.

Live network access is opt-in.

- [`network.py`](../../../src/librsi/observatory/network.py)
- [`test_disconnect_stops_future_callbacks_and_invalidates_queued_plan`](../../../tests/test_observe_network.py)
- [`test_revoke_during_pause_stops_even_the_first_prepaid_callback`](../../../tests/test_observe_network.py)
- [`test_no_publication_after_loss_of_grant_during_identity_check`](../../../tests/test_observe_network.py)
- [`bridge.py`](../../../src/librsi/exchange/bridge.py)
- [`observatory-network.md`](../../observatory-network.md)
- [`test_receipt_cannot_be_relabelled_by_reusing_a_trial_id`](../../../tests/test_observe_network.py)
- [`test_permission_ending_with_the_last_score_cannot_confirm_a_trial`](../../../tests/test_observe_network.py)
- [`test_paid_trial_with_late_change_preserves_evidence_without_eligibility`](../../../tests/test_observe_network.py)
- [`test_loss_of_local_access_discards_private_snapshot`](../../../tests/test_observe_network.py)
- [`test_reconnect_recovers_pending_without_disclosing_an_unsent_digest_and_never_resends`](../../../tests/test_observe_network.py)

### O-35

T-13 and T-14 require consenting independent projects and a separate source reviewer before any T-15 scope decision.

**Verification** · Review external responses, comparisons and protected groups.

Open pending independent participation.

- [`field-readiness.md`](../audit/field-readiness.md)
- [`README.md`](../audit/compatibility/README.md)
- [`exchange-field.md`](../../exchange-field.md)

### O-03

Store ordered observations per run in SQLite. Enforce exact submission replay, independent workspace identity, integrity checks and read-only snapshots.

**Verification** · Race submissions, interrupt a worker, reopen a journal and change one event.

A local disk and its operator are trusted.

- [`journal.py`](../../../src/librsi/observatory/journal.py)
- [`test_duplicate_concurrent_submission_restart_and_edit`](../../../tests/test_observe_workspace.py)
- [`test_interrupted_without_dispatch_or_mutating_read`](../../../tests/test_observe_workspace.py)
- [`test_inconsistent_invoice_stops_and_preserves_high_water`](../../../tests/test_observe_workspace.py)

### O-04

Package an objective, baselines, alternatives, protected answers and a separate qualification panel. Report an unchanged active default.

**Verification** · Run the installed comparison twice and reconcile its observations with native results.

Demonstration inputs do not measure production performance.

- [`_archive_demo.py`](../../../src/librsi/observatory/_archive_demo.py)
- [`example.json`](../../../src/librsi/observatory/static/example.json)
- [`test_archive_matches_independent_panel_and_recording`](../../../tests/test_observe_workspace.py)
- [`test_archive_decode_failures_remain_bound_to_the_measured_arm`](../../../tests/test_observe_archive.py)
- [`test_archive_records_partial_measurements_on_cancellation`](../../../tests/test_observe_archive.py)

### O-12

Expose a documented adapter for existing libRSI work and discover compatible local state within the selected scope. Allow external agents to report real progress.

**Verification** · Observe an independent producer, restart and verify zero additional evaluation calls.

No whole-disk scan or arbitrary code discovery.

- [`native.py`](../../../src/librsi/observatory/native.py)
- [`test_observe_real_investigation_during_measurement_then_restart_without_calls`](../../../tests/test_observe_native.py)
- [`test_wal_sidecars_never_read_a_stale_commit_or_create_new_files`](../../../tests/test_observe_native.py)
- [`test_verified_policy_activation_and_nested_runtime_have_distinct_evidence`](../../../tests/test_observe_native.py)
- [`observatory-native.md`](../../observatory-native.md)

### O-13

Preview an existing target or project using public intake. Resolve units and constraints and ask focused questions about missing evidence.

**Verification** · Try the cost and accuracy goal, ambiguity, an unsupported path and changed constraints.

A prompt alone cannot grant permission or supply an evaluator.

- [`goals.py`](../../../src/librsi/observatory/goals.py)
- [`test_preview_clarifies_missing_authority_without_scoring`](../../../tests/test_observe_goals.py)
- [`test_percentage_constraints_preserve_registered_floor_and_direction`](../../../tests/test_observe_goals_intake.py)
- [`test_static_map_never_executes_unknown_code_or_returns_private_names`](../../../tests/test_observe_goals_project.py)
- [`test_preview_keeps_a_small_effect_and_a_precise_constraint`](../../../tests/test_observe_goals.py)
- [`test_example_explains_the_actual_unit_before_approving_work`](../../../tests/test_observe_goals.py)

### O-16

Persist feedback, reuse earlier experience on new inputs and show an authorized recovery path after changed conditions.

**Verification** · Repeat with separate state and verify the selected procedure before and after restart.

Changes inside a sandbox carry no external authority.

- [`_recovery_demo.py`](../../../src/librsi/observatory/_recovery_demo.py)
- [`test_recovery_and_rollback_match_serving_and_learning_journals`](../../../tests/test_observe_learning_recovery.py)
- [`test_explicit_stop_is_distinct_from_demo_interruption`](../../../tests/test_observe_learning_recovery.py)
- [`observatory-learning.md`](../../observatory-learning.md)

### O-17

Learn a scoped condition on real measurements and preserve a counterexample, adverse results and independent reassessment.

**Verification** · Compare recorded local decisions under both contexts.

Generated cohorts cannot qualify external transfer.

- [`_context_demo.py`](../../../src/librsi/observatory/_context_demo.py)
- [`test_contextual_rule_preserves_harm_and_abstains_outside_scope`](../../../tests/test_observe_learning.py)

### O-18

Show a worthwhile choice and a hold against cheaper alternatives, verification and research charges. Separate estimates from observed performance.

**Verification** · Reconcile a short and long horizon and a refused spend.

The chosen valuation and horizon are assumptions.

- [`_economics_demo.py`](../../../src/librsi/observatory/_economics_demo.py)
- [`test_pricing_and_fresh_direct_comparison`](../../../tests/test_observe_learning.py)
- [`test_cancel_before_fresh_verification`](../../../tests/test_observe_learning.py)

### O-19

Exercise actual selector research, retain the direct competitor, overhead, refusal and any failed qualification.

**Verification** · Recheck decisions and costs. Compare interpretation with E2E-009.

No general recursive gain is assumed.

- [`_recursion_demo.py`](../../../src/librsi/observatory/_recursion_demo.py)
- [`test_paid_selector_reuse_direct_control_and_failure_on_shift`](../../../tests/test_observe_learning.py)
- [`test_damaged_history_blocks_reuse`](../../../tests/test_observe_learning.py)

### O-21

Use the existing router for automatic choices. Preserve no-model and manual modes, budgets, role and effort pins, disclosure and measured or unknown usage.

**Verification** · Exercise single and multiple choices, policy drift, restricted scope, failure and escalation against fixtures.

Discovery is insufficient evidence of model suitability or quota.

- [`_model_runtime.py`](../../../src/librsi/providers/_model_runtime.py)
- [`test_automatic_selection_multiple_accounts_capability_preference_and_role_pin`](../../../tests/test_observe_connections_routing.py)
- [`test_authorized_escalation_only_on_confirmed_inadequate_proposal`](../../../tests/test_observe_connections_routing.py)
- [`test_revoke_before_or_during_dispatch_and_overruns_keep_actual_bill`](../../../tests/test_observe_connections_routing.py)
- [`test_concurrent_sessions_share_one_budget_and_checkpoints_precede_calls`](../../../tests/test_observe_connections_routing.py)
- [`test_http_nonanswers_retain_reported_usage_and_never_escalate`](../../../tests/test_observe_connections_routing.py)
- [`test_native_qualified_router_overrides_auto_prior_and_suspension_restores_incumbent`](../../../tests/test_observe_connections_routing.py)
- [`_routing_runtime.py`](../../../src/librsi/discovery/_routing_runtime.py)
- [`test_conflicting_counters_never_refund_or_escalate`](../../../tests/test_observe_model_accounting.py)
- [`test_output_overrun_inside_total_budget_bills_and_stops`](../../../tests/test_observe_model_accounting.py)
- [`test_revocation_blocks_validation_or_withholds_native_success`](../../../tests/test_observe_model_accounting.py)
- [`test_no_phantom_model_call_on_denied_fallback`](../../../tests/test_observe_model_accounting.py)
- [`test_native_admission_interruption_releases_invoice_and_preserves_exception`](../../../tests/test_observe_model_accounting.py)

### O-24

Start separate journals and exchange an authorized measured finding over loopback. Independently check local value and contrasting conditions.

**Verification** · Verify HTTP communication, recipient costs, disjoint authority, adverse evidence, retirement and cleanup.

Local examples do not provide field evidence.

- [`_network_demo.py`](../../../src/librsi/observatory/_network_demo.py)
- [`test_real_http_transfer_matches_private_journals`](../../../tests/test_observe_network_demo.py)
- [`test_cancelling_mid_panel_shuts_down_server`](../../../tests/test_observe_network_demo.py)

### O-05

Offer observe and demo commands, project preparation, local URL, optional browser, port fallback and clean shutdown using the server extra.

**Verification** · Start on a busy port and a free one. Repeat from a clean environment and check help without optional dependencies.

No public multi-user control plane.

- [`observe.py`](../../../src/librsi/cli/observe.py)
- [`test_busy_port_falls_back_to_loopback`](../../../tests/test_observe_http.py)
- [`test_cli_reports_are_read_only_and_idempotent`](../../../tests/test_observe_http.py)
- [`first-run.md`](first-run.md)
- [`test_restart_reclaims_its_port_after_a_recent_http_connection`](../../../tests/test_observe_http.py)

### O-08

Gate new work at safe points, retain prior charges and interrupted events, avoid orphan operations, and never retry ambiguous work silently.

**Verification** · Test pause, resume, stop, loss of ownership and concurrent controls.

Already dispatched host operations can finish.

- [`supervisor.py`](../../../src/librsi/observatory/supervisor.py)
- [`test_pause_stop_and_retained_charges`](../../../tests/test_observe_workspace.py)
- [`test_inflight_final_bill_and_failure_privacy`](../../../tests/test_observe_workspace.py)
- [`test_full_queue_retries_and_immediate_cancellation`](../../../tests/test_observe_workspace.py)
- [`test_cooperative_host_stop_and_missing_workspace`](../../../tests/test_observe_workspace.py)

### O-11

Index substantive findings with decisions, contexts, revisions, constraints and costs. Export a consistent snapshot with traceable sources.

**Verification** · Read both reports and compare to the journal including negative and incomplete outcomes.

The host decides which information may be shared.

- [`reports.py`](../../../src/librsi/observatory/reports.py)
- [`test_passive_views_and_control_scope`](../../../tests/test_observe_http.py)
- [`browser-notes.md`](browser-notes.md)

### O-14

Bind the preview and authorized budget. Drive native evaluation to a terminal recommendation on independent cases with the registered host.

**Verification** · Use an external factory and an example target. Try altered bindings, insufficient budgets and a repeated request.

No deployment by default.

- [`_goal_run.py`](../../../src/librsi/observatory/_goal_run.py)
- [`test_factory_runs_live_and_protects_fresh_cases_on_reopen`](../../../tests/test_observe_goals.py)
- [`test_held_out_regression_is_never_approved`](../../../tests/test_observe_goals.py)
- [`test_two_launches_share_one_atomic_reservation_even_on_failure`](../../../tests/test_observe_goals.py)
- [`test_inspected_project_revalidates_source_and_relies_on_native_audit`](../../../tests/test_observe_goals_project.py)
- [`observatory-goals.md`](../../observatory-goals.md)
- [`test_no_qualification_after_typed_drift_or_a_stale_resume`](../../../tests/test_observe_goals_safety.py)
- [`test_project_cancel_closes_only_the_exact_local_bill`](../../../tests/test_observe_goals_safety.py)
- [`test_project_rechecks_source_after_pauses`](../../../tests/test_observe_goals_safety.py)
- [`test_registered_stop_closes_admitted_action_with_native_usage`](../../../tests/test_observe_goals_safety.py)

### O-15

Generate and test competing hypotheses for a registered example, show reasons to continue or stop, and retain limitations.

**Verification** · Inspect the sequence, rejected proposals and terminal evidence.

The demonstrated search space is bounded.

- [`_goal_classifier.py`](../../../src/librsi/observatory/_goal_classifier.py)
- [`test_demo_uses_native_screen_and_sealed_pairs`](../../../tests/test_observe_goals.py)

### O-22

Learn a selection rule against fixed and simple options, include acquisition and selection costs, assess fresh cases and monitor a change.

**Verification** · Recheck the incumbent, independent cases, simulated charges and recovery state.

Fixture costs are illustrative.

- [`_routing_demo.py`](../../../src/librsi/observatory/_routing_demo.py)
- [`test_fresh_paired_routes_and_independent_receipt_totals`](../../../tests/test_observe_routing.py)
- [`test_all_invoices_include_dispatch_check_and_learning`](../../../tests/test_observe_routing.py)
- [`test_drift_restores_only_the_prequalified_fallback_after_restart`](../../../tests/test_observe_routing.py)
- [`observatory-routing.md`](../../observatory-routing.md)

### O-06

Keep reads passive. Require explicit same-origin writes, scope projects at startup, deny arbitrary paths and isolate live work from examples.

**Verification** · Record journal, callback and provider state across read requests. Exercise invalid origins and revoked authority.

Loopback does not isolate a compromised operating system.

- [`test_passive_views_and_control_scope`](../../../tests/test_observe_http.py)
- [`test_http_preview_is_free_and_retry_never_reopens_used_cases`](../../../tests/test_observe_service.py)
- [`test_existing_runtime_and_redacted_checked_exports`](../../../tests/test_observe_service.py)
- [`test_explicit_provider_listing_and_stale_settings`](../../../tests/test_observe_service.py)
- [`test_explicit_registry_discovery_charges_once_and_disconnects`](../../../tests/test_observe_service.py)

### O-07

Show a useful first screen, a single launch, running activity, budget and an inspectable result without configuring a provider.

**Verification** · Operate an actual browser against the local server and inspect screenshots.

A short investigation can finish before the next poll.

- [`index.html`](../../../src/librsi/observatory/static/index.html)
- [`app.js`](../../../src/librsi/observatory/static/app.js)
- [`first-run.md`](first-run.md)

### O-23

Offer an explicitly authorized, scoped reasoning step. Bind selection and invoice and separate any model proposal from verified facts.

**Verification** · Run a fixture-assisted goal, a denial, and the same investigation with no model.

Inference cannot supply missing external evidence.

- [`_goal_reflection.py`](../../../src/librsi/observatory/_goal_reflection.py)
- [`test_model_authority_is_explicit_pinned_and_checked_before_start`](../../../tests/test_observe_goals_models.py)
- [`test_optional_reflection_sees_only_approved_aggregates_and_never_changes_result`](../../../tests/test_observe_goals_models.py)
- [`test_optional_inference_rechecks_approval_and_preserves_charges`](../../../tests/test_observe_goals_safety.py)

### O-30

Make each example available from CLI and UI, show prerequisites and limits, support repeatable isolated runs and provide a five to ten minute tour.

**Verification** · Run every catalog item, reopen results, repeat and verify cleanup.

Duration is a presentation estimate.

- [`README.md`](../../../examples/README.md)
- [`catalog.py`](../../../src/librsi/observatory/catalog.py)
- [`app.js`](../../../src/librsi/observatory/static/app.js)
- [`observatory.md`](../../observatory.md)
- [`browser-notes.md`](browser-notes.md)

### O-31

Update the README, inventory existing examples, and document installation, application registration, provider configuration, agent access, network participation and local control.

**Verification** · Follow the public commands outside the source tree and read a report.

No claim of publication to an index.

- [`README.md`](../../../README.md)
- [`README.md`](../../../examples/README.md)
- [`observatory_agent.py`](../../../examples/observatory_agent.py)
- [`observatory.md`](../../observatory.md)
- [`observatory-goals.md`](../../observatory-goals.md)
- [`observatory-native.md`](../../observatory-native.md)
- [`observatory-models.md`](../../observatory-models.md)
- [`observatory-network.md`](../../observatory-network.md)
- [`browser-notes.md`](browser-notes.md)
- [`test_cli_reports_are_read_only_and_idempotent`](../../../tests/test_observe_http.py)

### O-09

Connect an interactive experiment plot and evidence details to actual observations. Show outcomes, resource use, uncertainty, refusal and next step.

**Verification** · Match browser values to the journal and exercise empty and rejected trials.

Missing measurements remain unknown.

- [`app.js`](../../../src/librsi/observatory/static/app.js)
- [`browser-notes.md`](browser-notes.md)

### O-10

Support seek, stepping, speed and return to live view. Reconstruct the visible state at a given sequence without future findings.

**Verification** · Inspect a prefix before and after a refresh and compare run and cost counts.

Playback timing can be compressed.

- [`browser-notes.md`](browser-notes.md)
- [`test_archive_matches_independent_panel_and_recording`](../../../tests/test_observe_workspace.py)
- [`test_existing_runtime_and_redacted_checked_exports`](../../../tests/test_observe_service.py)

### O-26

Show available targets, interpreted goal, expected measurements, strategy, limits, missing information and start or control a real comparison.

**Verification** · Drive the goal form in a browser from initial entry to inspection of a result.

Host authorities and configured adapters determine available controls.

- [`goals.js`](../../../src/librsi/observatory/static/goals.js)
- [`test_http_preview_is_free_and_retry_never_reopens_used_cases`](../../../tests/test_observe_service.py)
- [`browser-notes.md`](browser-notes.md)

### O-28

Offer a simple connection flow, discovery, spending controls, defaults and advanced overrides. Show health, refusals and actual charges.

**Verification** · Configure a fixture in the browser and verify passive refresh and secret exclusion.

Users supply provider access outside the dashboard.

- [`models.js`](../../../src/librsi/observatory/static/models.js)
- [`_model_runtime.py`](../../../src/librsi/providers/_model_runtime.py)
- [`browser-notes.md`](browser-notes.md)
- [`test_observe_goals_models.py`](../../../tests/test_observe_goals_models.py)
- [`observatory-models.md`](../../observatory-models.md)
- [`test_shorter_request_cannot_expand_reviewed_model_scope`](../../../tests/test_observe_connections_routing.py)
- [`test_overrun_preserves_account_and_actual_cost_after_pending_request`](../../../tests/test_observe_goals_models.py)
- [`test_revoke_at_return_checkpoint_drops_advice_and_keeps_bill`](../../../tests/test_observe_goals_models.py)

### O-29

Display separate instances, disclosed evidence, local assessments, changes and withdrawals. Offer explicit connection and disconnection actions.

**Verification** · Walk through the network demo and inspect the public aggregates and local results.

External organizations keep their own governance.

- [`network.js`](../../../src/librsi/observatory/static/network.js)
- [`test_observe_network.py`](../../../tests/test_observe_network.py)
- [`fixture_network.py`](fixture_network.py)
- [`browser-notes.md`](browser-notes.md)

### O-33

Build the package, verify distributed assets, launch from the source and wheel in isolated environments and run with and without optional support.

**Verification** · Record artifacts, interpreter versions, precise commands, outcomes and limits.

No CI or broad regression run.

- [`installation.md`](installation.md)
- [`receipt.json`](receipt.json)
- [`build`](replay.py)
- [`check_events`](verify_replay.py)
- [`retry`](browser.py)
- [`reproducible_sdist.py`](../../../tools/reproducible_sdist.py)
- [`block26_release_audit.py`](../../../tests/block26_release_audit.py)

### O-27

Provide navigable history, finding details, linked experiments and human and machine reports without replaying work.

**Verification** · Inspect a negative result, link back to a trial and retrieve exports.

A later correction cannot edit an earlier snapshot.

- [`history.js`](../../../src/librsi/observatory/static/history.js)
- [`browser-notes.md`](browser-notes.md)
- [`replay.py`](replay.py)
- [`test_unclean_shutdown_warning_survives_a_successful_measurement`](../../../tests/test_observe_workspace.py)

### O-32

Exercise desktop and narrow layouts, live progress, ambiguous input, error states and historical playback. Retain screenshots and address material issues.

**Verification** · Run focused real-browser checks and review the rendered images.

Testing on a local browser is not universal accessibility certification.

- [`first_visit`](browser.py)
- [`control`](browser.py)
- [`retry`](browser.py)
- [`transfer`](browser.py)
- [`browser-notes.md`](browser-notes.md)
- [`observatory.png`](../../assets/observatory.png)
- [`goal.png`](screens/goal.png)
- [`network.png`](screens/network.png)
- [`replay.png`](screens/replay.png)
- [`mobile.png`](screens/mobile.png)

### O-34

Recheck actionable audit findings and document remaining production, field and scientific questions with the handoff.

**Verification** · Compare acceptance evidence to the saved baseline and independent observations.

A local demonstration alone does not authorize release or production use.

- [`assessment.md`](assessment.md)
- [`wheel-cases.json`](wheel-cases.json)
- [`installation.md`](installation.md)
- [`release.md`](../audit/release.md)
- [`retain.py`](../audit/retain.py)
- [`verify_predecessor.py`](../verify_predecessor.py)

### O-36

Establish deployment-level reliability and authorized rollbacks in representative supported environments.

**Verification** · Independent operational qualification and the deferred release gates.

Outside this local operational interface review.

- [`assessment.md`](assessment.md)
- [`release.md`](../audit/release.md)
