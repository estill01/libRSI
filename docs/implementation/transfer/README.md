# Learning when a result transfers

Use a lesson from another project only when its assumptions survive local checks and its expected value clears the best available alternative. A shared claim can justify an investigation. The recipient still controls every measurement and every change.

**20 tasks · 36 dependencies · 8 waves**

Edit [register.json](register.json) and run `python plan.py` in this directory. Use `--check` to validate the graph, referenced evidence and generated view. Use `--ready` for unblocked work, `--remaining ID` for unfinished steps or `--impact ID` for dependent tasks.

[Interactive graph](graph.html) · [Scope and verification](method.md) · [Graph tool](plan.py)

## Parallel work

Tasks in a wave have no dependencies on each other. Start any task once its own parents clear. A checked item has focused behavioral evidence. A measured item has an experiment, including inconclusive and unfavorable results. External items require additional inputs or independent observations.

**Frontier** T-13, T-14

```mermaid
flowchart TD
    T-01["T-01 · Portable claim contract"]
    T-02["T-02 · Conditional evaluation"]
    T-01 --> T-02
    T-05["T-05 · Reviewed publications"]
    T-01 --> T-05
    T-17["T-17 · Historical assessment replay"]
    T-01 --> T-17
    T-03["T-03 · Revision and replay"]
    T-02 --> T-03
    T-04["T-04 · Independent subgroup checks"]
    T-02 --> T-04
    T-06["T-06 · Client and wire checks"]
    T-05 --> T-06
    T-07["T-07 · Compare local alternatives"]
    T-02 --> T-07
    T-16["T-16 · Scoped wire evaluation"]
    T-01 --> T-16
    T-02 --> T-16
    T-08["T-08 · Controlled trial"]
    T-03 --> T-08
    T-07 --> T-08
    T-10["T-10 · Learn operating conditions"]
    T-02 --> T-10
    T-07 --> T-10
    T-18["T-18 · Local registry watch"]
    T-06 --> T-18
    T-09["T-09 · Monitor local impact"]
    T-06 --> T-09
    T-08 --> T-09
    T-19["T-19 · Verify a received condition"]
    T-03 --> T-19
    T-10 --> T-19
    T-20["T-20 · Check study feasibility"]
    T-10 --> T-20
    T-11["T-11 · Equal-budget comparison"]
    T-04 --> T-11
    T-09 --> T-11
    T-12["T-12 · Installed consumer"]
    T-06 --> T-12
    T-09 --> T-12
    T-10 --> T-12
    T-16 --> T-12
    T-17 --> T-12
    T-18 --> T-12
    T-19 --> T-12
    T-20 --> T-12
    T-13["T-13 · Independent field evidence"]
    T-10 --> T-13
    T-11 --> T-13
    T-20 --> T-13
    T-14["T-14 · Independent compatibility review"]
    T-04 --> T-14
    T-12 --> T-14
    T-15["T-15 · Generalization decision"]
    T-13 --> T-15
    T-14 --> T-15
```

Wave | Work | Owner | Needs | Status
--- | --- | --- | --- | ---
1 | [T-01](#t-01) Portable claim contract | Semantics | – | checked
2 | [T-02](#t-02) Conditional evaluation | Semantics | T-01 | checked
2 | [T-05](#t-05) Reviewed publications | Registry | T-01 | checked
2 | [T-17](#t-17) Historical assessment replay | Conformance | T-01 | checked
3 | [T-03](#t-03) Revision and replay | Runtime | T-02 | checked
3 | [T-04](#t-04) Independent subgroup checks | Conformance | T-02 | checked
3 | [T-06](#t-06) Client and wire checks | Transport | T-05 | checked
3 | [T-07](#t-07) Compare local alternatives | Decisions | T-02 | checked
3 | [T-16](#t-16) Scoped wire evaluation | Conformance | T-01, T-02 | checked
4 | [T-08](#t-08) Controlled trial | Recipient | T-03, T-07 | checked
4 | [T-10](#t-10) Learn operating conditions | Inference | T-02, T-07 | measured
4 | [T-18](#t-18) Local registry watch | Integration | T-06 | checked
5 | [T-09](#t-09) Monitor local impact | Recipient | T-06, T-08 | checked
5 | [T-19](#t-19) Verify a received condition | Conformance | T-03, T-10 | checked
5 | [T-20](#t-20) Check study feasibility | Inference | T-10 | checked
6 | [T-11](#t-11) Equal-budget comparison | Study | T-04, T-09 | measured
6 | [T-12](#t-12) Installed consumer | Integration | T-06, T-09, T-10, T-16, T-17, T-18, T-19, T-20 | checked
7 | [T-13](#t-13) Independent field evidence | Study | T-10, T-11, T-20 | external
7 | [T-14](#t-14) Independent compatibility review | Conformance | T-04, T-12 | external
8 | [T-15](#t-15) Generalization decision | Governance | T-13, T-14 | planned

## Acceptance and limits

### T-01

Pin source identity, revision, input meanings and units. Reject cycles, arbitrary instructions, unbounded graphs and inconsistent types before evaluation.

The vocabulary handles bounded integers, booleans and explicit claims. A reviewer still has to check whether each premise was encoded correctly.

- [`test_wire_language_rejects_open_ended_or_ill_typed_constructs`](../../../tests/test_exchange_portable.py)
- [`test_bounds_on_documents_typed_nodes_and_unit_complexity`](../../../tests/test_exchange_portable.py)
- [`_records.py`](../../../src/librsi/exchange/portable/_records.py)

### T-02

Resolve scoped assumptions, exceptions, requirements and effects. Distinguish a concrete failure from a missing premise, an expired source or a forecast.

A recomputation validates the derivation under the supplied inputs. It cannot establish source truth.

- [`test_missing_semantics_do_not_become_favorable_evidence`](../../../tests/test_exchange_portable.py)
- [`test_guard_failures_and_exceptions_are_scoped`](../../../tests/test_exchange_portable.py)
- [`test_two_domains_share_the_rule_and_produce_different_witnesses`](../../../tests/test_exchange_portable.py)

### T-05

Keep original release compatibility, require the publisher and an authorized reviewer, bind each version and restrict private reads. Withdrawal disables later retrieval.

Old copies remain in recipients’ possession. Consumers must refresh current state.

- [`test_pending_ownership_independent_review_and_visibility`](../../../tests/test_exchange_portable_registry.py)
- [`test_immutable_versions_review_rejection_and_backup`](../../../tests/test_exchange_portable_registry.py)
- [`test_live_parent_is_mandatory_even_after_a_successful_download`](../../../tests/test_exchange_portable_registry.py)

### T-17

Reconstruct the observed release, profile, assessment clock and optional local comparison. Recompute the complete assessment and detect a changed amount, numeric type, identity or version.

A historical snapshot can be valid and out of date. A projection remains conditional. Recheck current evidence, permissions, costs, the alternative and outcomes before any use.

- [`report.py`](../../../src/librsi/exchange/portable/report.py)
- [`exchange-report.md`](../../exchange-report.md)
- [`test_typed_report_replays_loss_and_incompatible_baseline`](../../../tests/test_exchange_report.py)
- [`test_report_requires_pinned_version_types_and_all_attribution`](../../../tests/test_exchange_report.py)

### T-03

Bind the graph, observations and current evidence. Invalidate only affected terms. Detect edits, expiry and arithmetic overflow even when using cached values.

A local receipt is neither a signature nor authorization to act.

- [`test_immutable_round_trip_and_canonical_replay_resist_edits`](../../../tests/test_exchange_portable.py)
- [`test_only_changed_dependencies_are_invalidated_and_expiry_is_a_dependency`](../../../tests/test_exchange_portable.py)
- [`test_integer_overflow_is_unresolved_even_with_a_warm_cache`](../../../tests/test_exchange_portable.py)

### T-04

Enumerate feasible correct counts for five base panels. Check ten controlled edits including definitions, revision, units, forecast, disputed and missing premises, expiry and an unrelated change.

This finite example provides a reproducible interoperability target. Its scope is one aggregate inference.

- [`test_conditional_guarantee_against_independent_enumeration`](../../../tests/test_exchange_transfer_contract.py)
- [`subgroup.json`](fixtures/subgroup.json)
- [`panels.json`](fixtures/panels.json)
- [`test_frozen_revision_vectors_and_selective_replay`](../../../tests/test_exchange_transfer_contract.py)
- [`contexts.json`](fixtures/contexts.json)

### T-06

Read and compare published snapshots through both embedded access and HTTP. Refuse changed audiences, unexpected fields and inconsistent responses.

Registry identities are scoped to the configured source. Protect the origin and credentials independently.

- [`test_real_http_client_and_registry_share_the_same_snapshots`](../../../tests/test_exchange_portable_registry.py)
- [`test_closed_http_and_openapi_boundaries`](../../../tests/test_exchange_portable_registry.py)
- [`test_client_rejects_inconsistent_responses_before_evaluation`](../../../tests/test_exchange_portable_registry.py)

### T-07

Compare the incumbent and independent local choices, including the costs of failure, setup, fallback and monitoring. Reserve capacity before a two-stage comparison. Preserve local evidence when repeated trials are barred.

Estimated success, future use and value per unit are local assumptions. An appealing estimate cannot override a failed evidence gate.

- [`test_an_independent_local_choice_sets_the_hurdle_and_failure_fallback`](../../../tests/test_exchange_recipient.py)
- [`test_every_hold_is_visible_and_no_graph_overrides_v1`](../../../tests/test_exchange_recipient.py)
- [`test_followup_survives_restart_and_only_accepts_the_planned_slate`](../../../tests/test_exchange_schedule.py)
- [`test_prescreen_needs_both_slots_and_cannot_rebind_an_existing_study`](../../../tests/test_exchange_schedule.py)
- [`test_concurrent_request_cannot_steal_a_followup`](../../../tests/test_exchange_schedule.py)
- [`test_prior_trial_remains_a_local_alternative_but_never_another_trial`](../../../tests/test_exchange_recipient_comparison.py)

### T-16

Evaluate ordered typed claims with independent observation commitments. Preserve version, scale, conflict precedence, explicit failures and bounded expansion in a canonical result. Keep raw observations in the local trace.

Matching the finite calculation cannot establish source accuracy or confer authority. The host pins the namespace and semantics separately. This profile has no implicit conversion to a published graph.

- [`scoped.py`](../../../src/librsi/exchange/portable/scoped.py)
- [`exchange-scoped.md`](../../exchange-scoped.md)
- [`test_independent_wire_identity_with_defaults_and_private_trace`](../../../tests/test_exchange_scoped.py)
- [`test_exact_measures_logic_and_strict_missing_operands`](../../../tests/test_exchange_scoped.py)
- [`test_depth_expansion_and_aggregate_limits_count_referenced_paths`](../../../tests/test_exchange_scoped.py)

### T-08

Require a current grant and a fresh, paired panel. Require the conservative incremental value to clear the upper bound for each feasible local comparator. Preserve charges and reject reused or altered evidence.

Trusted host hooks are responsible for measurements and real-world authority.

- [`test_prespecification_and_grants_are_independent_and_cannot_be_rebound`](../../../tests/test_exchange_recipient.py)
- [`test_changed_report_snapshot_blocks_before_billing`](../../../tests/test_exchange_recipient.py)
- [`test_expiry_and_interruption_consume_actual_exposures_without_retries`](../../../tests/test_exchange_recipient.py)
- [`test_a_local_comparison_cannot_be_reused_or_outlive_its_evidence`](../../../tests/test_exchange_recipient.py)
- [`test_standard_error_cannot_turn_a_local_loss_into_an_improvement`](../../../tests/test_exchange_recipient_comparison.py)

### T-10

Learn a bounded rule from signed advantage over local alternatives across independent families. Preserve adverse cases, compare against simpler rules and abstain without held-out support.

The check covers finite declared contexts. In the generated lookup study it saved an average of 46.97 probes per held-out panel over local selection. Probe counts do not measure runtime.

- [`test_controlled_measurement_learns_the_crossover_and_abstains_between_observations`](../../../tests/test_exchange_conditions.py)
- [`test_no_search_on_holdout_even_when_another_feature_would_fit`](../../../tests/test_exchange_conditions.py)
- [`test_compilation_cannot_erase_preexisting_gates_or_change_contracts`](../../../tests/test_exchange_conditions.py)
- [`test_policy_comparison_charges_every_screen_and_declines_profitable_blanket_use`](../../../tests/test_exchange_conditions.py)
- [`test_recipient_binding_requires_observed_net_values_on_a_common_panel`](../../../tests/test_exchange_conditions.py)
- [`learn_transfer_conditions.py`](../../../examples/learn_transfer_conditions.py)
- [`exchange-conditions.md`](../../exchange-conditions.md)

### T-18

Let a host opt in to one family and receive durable, deduplicated hints about revised evidence, eligibility and retirement. Pause on partial or unavailable records and respect local cancellation.

Polling exposes a family to the registry and can miss changes between reads. Hints cannot authorize action. Refresh the release and graph before use.

- [`exchange-watch.md`](../../exchange-watch.md)
- [`test_loopback_client_follows_reviewed_graph_updates_without_facts`](../../../tests/test_exchange_watch.py)
- [`test_late_poll_cannot_overwrite_newer_state_or_resurrect_cancelled_queue`](../../../tests/test_exchange_watch.py)
- [`test_partial_pages_and_unavailable_lookups_never_imply_retirement`](../../../tests/test_exchange_watch.py)

### T-09

Record forecasts, measured changes and protected strata separately. Withdraw advice on adverse drift, missing authorization, canceled monitoring or lost publication.

A lease influences the next eligible research choice. The application controls deployment and rollback.

- [`test_advice_tracks_projected_vs_observed_effect_and_falls_back_on_rare_harm`](../../../tests/test_exchange_recipient.py)
- [`test_package_and_knowledge_must_still_be_available_on_renewal`](../../../tests/test_exchange_recipient.py)
- [`test_cancelled_monitor_suspends_live_leases_and_cannot_be_reopened`](../../../tests/test_exchange_recipient.py)
- [`test_failures_and_breaches_remain_visible_without_complete_effect_estimates`](../../../tests/test_exchange_recipient.py)
- [`test_nonoverlapping_adverse_drift_withdraws_even_a_positive_effect`](../../../tests/test_exchange_recipient.py)
- [`test_monitor_must_still_beat_the_local_upper_bound`](../../../tests/test_exchange_recipient_comparison.py)
- [`test_legacy_eligibility_label_is_insufficient_for_a_new_lease`](../../../tests/test_exchange_recipient_comparison.py)

### T-19

Reconstruct an exact permitted graph under the pinned base and version. Separately replay both family rosters against a committed report, including reproducible holds.

Both directions can be valid programs. Only an authorized evidence review can establish which direction qualified. Replaying the computation cannot establish honest sampling.

- [`test_checked_shape_cannot_substitute_for_independent_study_replay`](../../../tests/test_exchange_conditions.py)
- [`test_compilation_cannot_erase_preexisting_gates_or_change_contracts`](../../../tests/test_exchange_conditions.py)
- [`exchange-conditions.md`](../../exchange-conditions.md)

### T-20

Identify impossible two-value studies before observation. Check minimum support, effect sizes, costs and allowed context shift against the exact later qualification rule.

The check bounds what ideal outcomes could achieve under the design. It cannot predict actual effectiveness or estimate power.

- [`test_per_cell_minimum_alone_does_not_imply_a_workable_study`](../../../tests/test_exchange_condition_capacity.py)
- [`test_preflight_matches_complete_endpoint_trials`](../../../tests/test_exchange_condition_capacity.py)
- [`learn_transfer_conditions.py`](../../../examples/learn_transfer_conditions.py)

### T-11

Freeze decisions and compare conditional transfer, blanket reuse and local selection under the same ceiling. Count errors, abstentions, fallback and costs using fresh groups.

Every transfer in the original comparison was held. The exploratory larger design admitted a harmful shift and missed a useful exception. Neither generated comparison establishes live benefit.

- [`test_benchmark_charges_a_failed_trial_and_detects_hidden_shift`](../../../tests/test_exchange_recipient.py)
- [`recipient_study.py`](../../../examples/recipient_study.py)
- [`recipient-benchmark.md`](../../recipient-benchmark.md)

### T-12

Run the critical path from a built wheel away from the source tree. Verify optional imports and the portable examples.

A focused installation check applies to the recorded interpreter and candidate. Historical release qualification remains attached to its original sources.

- [`verify_installed.py`](verify_installed.py)
- [`wheel.json`](wheel.json)

### T-13

Preregister independent project families, power, protected groups, censoring and cost ceilings. Compare against the strongest feasible local policy. Report every loss, hold and missed opportunity.

Needs consenting hosts with fresh observations. Repeated examples or synthetic panels cannot discharge this task.

### T-14

Independently review the supported semantics, reproduce the complete normalized vectors and challenge them with new recipient mappings, including adverse replications. Preserve disagreements and unsupported cases.

Controlled cross-implementation replay is positive evidence about compatibility. An independent reviewer still needs to confirm the scope, source binding and handling of corrections.

### T-15

Evaluate benefit net of all measured costs and uncertainty on the target populations, review error strata, and either narrow or retire the conditions when evidence fails.

Evidence in one population cannot establish general applicability.
