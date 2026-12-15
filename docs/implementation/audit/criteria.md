# Criterion-level review

[Interactive evidence map](graph.html) · [Review method and scope](README.md)

Use each requirement ID to compare its original wording with specific source and test functions. Read the recorded scope before interpreting the result. Historical evidence classes are module (S), named selector (N), benchmark (B), utility (U), discovery receipt (R), Exchange (X) and transfer (T).

Each named check appears in one group, in order of preference. A candidate case takes precedence over any earlier wheel, then archived reports, then no recorded execution. [Inspect exact cases and missing citations](executions.md).

[Historical records](historical-cases.md) count named checks found in archived reports. A file match requires the test and all listed sources to match that check's latest historical input hashes. Neither count reports a current test run.

## B0 · Reconcile revisions and dependencies

### DEP-001

**covered** · Earlier register verified · Evidence class S

Remove the zero-dependency requirement from architectural and release documentation. Artifact audit and installed smoke tests pass on supported interpreters

The architecture permits replaceable computational backends. The release guide requires agreement between the distribution and its dependency lock. The release audit checks the ten mandatory packages and rejects a replacement dependency set. The audited 345ed81 base wheel imported all ten locked backends and qualified an unchanged-baseline recommendation on Linux CPython 3.12.14, 3.13.5 and 3.14.10.

**Implementation** — [`architecture-contract.md`](../../../docs/implementation/architecture-contract.md), [`release-gate.md`](../../../docs/release-gate.md), [`dependencies.md`](../../../docs/dependencies.md), [`validate_runtime`](../../../tests/block26_release_audit.py#L146), [`installed-345ed81.json`](../../../docs/implementation/audit/evidence/installed-345ed81.json), [`main`](../../../tools/check_install.py#L51), [`audit_distributions`](../../../tests/block26_release_audit.py#L659)

**Assertions** — [`test_source_tree_metadata_exports_and_license_gate_are_exact`](../../../tests/test_block26_release_gate.py#L40), [`test_project_audit_rejects_base_dependency_extra_and_version_drift`](../../../tests/test_block26_release_gate.py#L80), [`test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends`](../../../tests/test_audit_installation.py#L33), [`test_architecture_and_public_guides_expect_computational_dependencies`](../../../tests/test_audit_installation.py#L16)

[Cited functions](graph.html#DEP-001) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#DEP-001) · 2 of 4 checks recorded · 0 with matching files

### DEP-002

**covered** · Earlier register verified · Evidence class S

Replace the corresponding release audit with dependency compatibility and reproducibility checks. Artifact audit and installed smoke tests pass on supported interpreters

The release audit rejects an unapproved registry, out-of-range version, invalid digest, unpinned builder and missing checkout. The source archive fixture also fails when its embedded lock differs by a comment. The audited 345ed81 base wheel imported all ten locked backends and qualified an unchanged-baseline recommendation on Linux CPython 3.12.14, 3.13.5 and 3.14.10.

**Implementation** — [`validate_runtime`](../../../tests/block26_release_audit.py#L146), [`validate_lock`](../../../tests/block26_release_audit.py#L157), [`_validate_wheel`](../../../tests/block26_release_audit.py#L351), [`_validate_sdist`](../../../tests/block26_release_audit.py#L426), [`installed-345ed81.json`](../../../docs/implementation/audit/evidence/installed-345ed81.json), [`main`](../../../tools/check_install.py#L51), [`audit_distributions`](../../../tests/block26_release_audit.py#L659)

**Assertions** — [`test_lock_rejects_unqualified_dependency`](../../../tests/test_block26_release_gate.py#L107), [`test_release_gate_rejects_unpinned_builder_and_incomplete_lock`](../../../tests/test_block26_release_gate.py#L116), [`test_source_distribution_requires_the_exact_reviewed_lock`](../../../tests/test_block26_release_gate.py#L138), [`test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends`](../../../tests/test_audit_installation.py#L33)

[Cited functions](graph.html#DEP-002) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#DEP-002) · 3 of 4 checks recorded · 0 with matching files

### DEP-003

**covered** · Earlier register verified · Evidence class S

Establish JAZ, DSPy and GEPA as standard dependencies. Artifact audit and installed smoke tests pass on supported interpreters

The base requirements include jaz-lang, dspy and gepa. The exact dependency assertion includes all three. Separate offline tests invoke JAZ and run a real DSPy predictor under GEPA with a measured change in development scores. The audited 345ed81 base wheel imported all ten locked backends and qualified an unchanged-baseline recommendation on Linux CPython 3.12.14, 3.13.5 and 3.14.10.

**Implementation** — [`pyproject.toml`](../../../pyproject.toml), [`uv.lock`](../../../uv.lock), [`validate_runtime`](../../../tests/block26_release_audit.py#L146), [`main`](../../../tools/check_install.py#L51), [`installed-345ed81.json`](../../../docs/implementation/audit/evidence/installed-345ed81.json), [`audit_distributions`](../../../tests/block26_release_audit.py#L659)

**Assertions** — [`test_source_tree_metadata_exports_and_license_gate_are_exact`](../../../tests/test_block26_release_gate.py#L40), [`test_investigation_replay_and_independent_rejection`](../../../tests/test_jaz.py#L51), [`test_live_predictor_optimization_learns_from_failures_and_preserves_ancestry`](../../../tests/test_dspy.py#L105), [`test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends`](../../../tests/test_audit_installation.py#L33)

[Cited functions](graph.html#DEP-003) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Historical records](graph.html#DEP-003) · 3 of 4 checks recorded · 0 with matching files

### DEP-004

**external** · Earlier register verified · Evidence class S

Establish compatible Python requirements and CI coverage. Artifact audit and installed smoke tests pass on supported interpreters

The project and lock specify CPython 3.12 through 3.14. The audit rejects a lower bound of 3.11 and a widened JAZ requirement. The audited 345ed81 base wheel imported all ten locked backends and qualified an unchanged-baseline recommendation on Linux CPython 3.12.14, 3.13.5 and 3.14.10. The eabcdef wheel ran in five isolated Linux dependency configurations including the declared minima on all three Python minors.

**Limit** — The manual wheel checks do not certify automation. CI was excluded from the review.

**Implementation** — [`pyproject.toml`](../../../pyproject.toml), [`uv.lock`](../../../uv.lock), [`validate_runtime`](../../../tests/block26_release_audit.py#L146), [`validate_lock`](../../../tests/block26_release_audit.py#L157), [`main`](../../../tools/check_install.py#L51), [`installed-345ed81.json`](../../../docs/implementation/audit/evidence/installed-345ed81.json), [`audit_distributions`](../../../tests/block26_release_audit.py#L659), [`validate`](../../../docs/implementation/audit/review_upgrade.py#L113), [`build-readiness.md`](../../../docs/implementation/audit/build-readiness.md)

**Assertions** — [`test_release_gate_rejects_interpreter_and_dependency_range_drift`](../../../tests/test_block26_release_gate.py#L164), [`test_source_tree_metadata_exports_and_license_gate_are_exact`](../../../tests/test_block26_release_gate.py#L40), [`test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends`](../../../tests/test_audit_installation.py#L33), [`test_installed_upgrade_keeps_prior_receipts_and_accounting`](../../../tests/test_audit_upgrade.py#L8)

[Cited functions](graph.html#DEP-004) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#DEP-004) · 2 of 4 checks recorded · 0 with matching files

### DEP-005

**covered** · Earlier register verified · Evidence class S

Introduce reproducible dependency resolution and tested version ranges. Artifact audit and installed smoke tests pass on supported interpreters

The public resolution pins artifact hashes and the release builders. The verifier checks registry URLs and hashes, rejects a locked JAZ version outside its range and requires an exact project entry. The audited 345ed81 base wheel imported all ten locked backends and qualified an unchanged-baseline recommendation on Linux CPython 3.12.14, 3.13.5 and 3.14.10. The MIT-audited 15e7674 wheel passed five isolated Linux dependency configurations, including the ten direct minima on all three Python minors and two additional resolutions on 3.12. This evidence covers the tested versions only.

**Implementation** — [`pyproject.toml`](../../../pyproject.toml), [`uv.lock`](../../../uv.lock), [`validate_lock`](../../../tests/block26_release_audit.py#L157), [`validate_project_document`](../../../tests/block26_release_audit.py#L218), [`installed-345ed81.json`](../../../docs/implementation/audit/evidence/installed-345ed81.json), [`main`](../../../tools/check_install.py#L51), [`audit_distributions`](../../../tests/block26_release_audit.py#L659), [`main`](../../../docs/implementation/audit/ranges/check_ranges.py#L70), [`ranges-15e7674.json`](../../../docs/implementation/audit/evidence/ranges-15e7674.json), [`check_ranges`](../../../docs/implementation/audit/installed_results.py#L28)

**Assertions** — [`test_lock_rejects_unqualified_dependency`](../../../tests/test_block26_release_gate.py#L107), [`test_release_gate_rejects_interpreter_and_dependency_range_drift`](../../../tests/test_block26_release_gate.py#L164), [`test_release_gate_rejects_unpinned_builder_and_incomplete_lock`](../../../tests/test_block26_release_gate.py#L116), [`test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends`](../../../tests/test_audit_installation.py#L33), [`test_lower_bounds_check_every_backend_and_keep_distinct_resolutions`](../../../tests/test_audit_installed_results.py#L14)

[Cited functions](graph.html#DEP-005) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 5 cited functions

[Historical records](graph.html#DEP-005) · 3 of 5 checks recorded · 0 with matching files

### DEP-006

**covered** · Earlier register verified · Evidence class S

Audit existing custom computational implementations against mature alternatives. Artifact audit and installed smoke tests pass on supported interpreters

The computation review selects SciPy while retaining the earlier Student interval for historical replay. Tests compare lower bounds for two sample sizes, round-trip the legacy assessment and exercise SciPy, Z3 and Optuna on bounded problems. The audited 345ed81 base wheel imported all ten locked backends and qualified an unchanged-baseline recommendation on Linux CPython 3.12.14, 3.13.5 and 3.14.10. The computational review maps ten dependencies and the alternatives to retained algorithms. NetworkX verifies graph order, Optuna confirms Pareto ties, and NumPy and SciPy check p95, standard errors, information gain and the saturation fit. Standard-library topological ordering preserves the search grid. The MIT-audited 15e7674 wheel passed five isolated Linux dependency configurations, including the ten direct minima on all three Python minors and two additional resolutions on 3.12. This evidence covers the tested versions only.

**Implementation** — [`dependencies.md`](../../../docs/dependencies.md), [`_student_multiplier`](../../../src/librsi/comparison/paired.py#L26), [`_legacy_multiplier`](../../../src/librsi/comparison/paired.py#L34), [`Quadratic.propose`](../../../src/librsi/search/strategies.py#L190), [`Bayesian.propose`](../../../src/librsi/search/strategies.py#L142), [`installed-345ed81.json`](../../../docs/implementation/audit/evidence/installed-345ed81.json), [`main`](../../../tools/check_install.py#L51), [`audit_distributions`](../../../tests/block26_release_audit.py#L659), [`computation-review.md`](../../../docs/computation-review.md), [`Space.__init__`](../../../src/librsi/search/space.py#L172), [`pareto`](../../../src/librsi/search/records.py#L78), [`BayesianDesign.information_gain`](../../../src/librsi/experimental/design.py#L107), [`_fit`](../../../src/librsi/sessions/forecast.py#L210), [`Estimator.estimate`](../../../src/librsi/sessions/_estimation.py#L94), [`main`](../../../docs/implementation/audit/ranges/check_ranges.py#L70), [`ranges-15e7674.json`](../../../docs/implementation/audit/evidence/ranges-15e7674.json), [`check_ranges`](../../../docs/implementation/audit/installed_results.py#L28)

**Assertions** — [`test_student_v1_preserves_old_bytes_while_scipy_has_matching_inference`](../../../tests/test_paired_comparison.py#L344), [`test_scipy_z3_and_optuna_receive_bounded_structured_assessments`](../../../tests/test_search_engine.py#L279), [`test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends`](../../../tests/test_audit_installation.py#L33), [`test_space_order_matches_networkx_generations_and_preserves_condition_checks`](../../../tests/test_audit_computation.py#L46), [`test_information_gain_matches_scipy_entropy_with_dependent_probes`](../../../tests/test_audit_computation.py#L71), [`test_pareto_front_keeps_equal_scores_like_optuna`](../../../tests/test_audit_computation.py#L301), [`test_session_saturation_amplitude_and_next_increment_match_scipy_nnls`](../../../tests/test_audit_computation.py#L318), [`test_independent_sem_and_cluster_quantile_match_mature_point_references`](../../../tests/test_audit_computation.py#L337), [`test_lower_bounds_check_every_backend_and_keep_distinct_resolutions`](../../../tests/test_audit_installed_results.py#L14)

[Cited functions](graph.html#DEP-006) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 7 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 9 cited functions

[Historical records](graph.html#DEP-006) · 2 of 9 checks recorded · 0 with matching files

### DEP-007

**covered** · Earlier register verified · Evidence class S

Validate clean installation, import performance, compatibility and execution. Artifact audit and installed smoke tests pass on supported interpreters

The installed check times root import, rejects eager backends, imports all ten computational packages and reopens a recommendation. The RECORD fixture rejects changed and extra files. A separate CLI test blocks optional server imports. Independent installations of the same 345ed81 wheel verified all 343 members, the three assets and persisted recommendation on CPython 3.12 through 3.14. Root import ranged from 0.28 to 0.49 seconds on one host.

**Implementation** — [`main`](../../../tools/check_install.py#L51), [`installed_files`](../../../tools/check_install.py#L30), [`_validate_record`](../../../tests/block26_release_audit.py#L332), [`installed-345ed81.json`](../../../docs/implementation/audit/evidence/installed-345ed81.json), [`audit_distributions`](../../../tests/block26_release_audit.py#L659)

**Assertions** — [`test_installed_record_detects_changed_or_extra_modules`](../../../tests/test_dsc_release.py#L407), [`test_optional_entrypoint_help_imports_without_optional_stacks`](../../../tests/test_block26_release_gate.py#L229), [`test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends`](../../../tests/test_audit_installation.py#L33)

[Cited functions](graph.html#DEP-007) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#DEP-007) · 2 of 3 checks recorded · 0 with matching files

### DEP-008

**covered** · Earlier register verified · Evidence class S

Preserve replaceable interfaces for all major computational dependencies. Artifact audit and installed smoke tests pass on supported interpreters

Host-provided reasoning, proposal and procedure implementations run behind typed interfaces. The checks exercise a substituted model, a custom strategy sharing the caller's budget and a registered stage with an exact dependency pin. The audited 345ed81 base wheel imported all ten locked backends and qualified an unchanged-baseline recommendation on Linux CPython 3.12.14, 3.13.5 and 3.14.10. JAZ, DSPy and a host provider preserve request lineage. Seven strategies share scoring. Identified solvers can replace proxy or polynomial fitting without held-out data. Malformed responses fail and an unsafe simplification fails the independent domain check. Historical statistics, exact expression construction and proof replay retain their pinned semantics. The MIT-audited 15e7674 wheel passed five isolated Linux dependency configurations, including the ten direct minima on all three Python minors and two additional resolutions on 3.12. This evidence covers the tested versions only. A custom fit now enters a native investigation and survives restart. Its sealed solver identity and exposure must match before the evaluator can use the report.

**Implementation** — [`ReasoningBackend`](../../../src/librsi/reasoning/adapters.py#L14), [`Model.complete`](../../../src/librsi/reasoning/inference.py#L61), [`Strategy`](../../../src/librsi/search/records.py#L115), [`Environment`](../../../src/librsi/representations/procedure.py#L47), [`_student_multiplier`](../../../src/librsi/comparison/paired.py#L26), [`installed-345ed81.json`](../../../docs/implementation/audit/evidence/installed-345ed81.json), [`main`](../../../tools/check_install.py#L51), [`audit_distributions`](../../../tests/block26_release_audit.py#L659), [`computation-review.md`](../../../docs/computation-review.md), [`LinearSolver.coefficients`](../../../src/librsi/fitting.py#L35), [`develop_evaluator`](../../../src/librsi/evaluators.py#L355), [`fit_polynomial`](../../../src/librsi/symbolic/discovery.py#L76), [`Expression.simplify`](../../../src/librsi/symbolic/algebra.py#L235), [`main`](../../../docs/implementation/audit/ranges/check_ranges.py#L70), [`ranges-15e7674.json`](../../../docs/implementation/audit/evidence/ranges-15e7674.json), [`check_ranges`](../../../docs/implementation/audit/installed_results.py#L28), [`EvaluatorResult._require_plan`](../../../src/librsi/evaluators.py#L235), [`CalibratedEvaluator`](../../../src/librsi/autonomous/calibration.py#L18)

**Assertions** — [`test_dspy_uses_existing_typed_backend_and_preserves_native_lineage`](../../../tests/test_dspy.py#L34), [`test_shared_nested_ledger_and_proposal_only_context`](../../../tests/test_search_engine.py#L189), [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35), [`test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends`](../../../tests/test_audit_installation.py#L33), [`test_host_and_two_program_backends_return_the_same_native_proposal`](../../../tests/test_audit_computation.py#L226), [`test_search_swaps_library_program_and_host_strategies_under_one_scoring_contract`](../../../tests/test_audit_computation.py#L247), [`test_host_proxy_replaces_numpy_fit_but_never_sees_held_out_rows`](../../../tests/test_audit_computation.py#L111), [`test_invalid_solver_cannot_open_protected_splits`](../../../tests/test_audit_computation.py#L137), [`test_host_polynomial_fit_matches_sklearn_and_preserves_rank_error_and_budget`](../../../tests/test_audit_computation.py#L149), [`test_custom_rewrite_must_pass_grammar_and_separate_domain_proof`](../../../tests/test_audit_computation.py#L208), [`test_lower_bounds_check_every_backend_and_keep_distinct_resolutions`](../../../tests/test_audit_installed_results.py#L14), [`test_versioned_fitted_proxy_guides_development_only`](../../../tests/test_fitter_and_replication.py#L33), [`test_fitter_binding_rejects_stale_exposures_and_substituted_solver`](../../../tests/test_fitter_and_replication.py#L63)

[Cited functions](graph.html#DEP-008) · 3 on candidate · 1 on earlier wheels only · 0 in archives only · 9 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 1 passed · 1 of 13 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 3 passed · 3 of 13 cited functions

[Historical records](graph.html#DEP-008) · 3 of 13 checks recorded · 0 with matching files

## B1 · Versioned procedures

### REP-001

**covered** · Earlier register verified · Evidence class S

Generalize existing target snapshots and component representations to describe executable computational artifacts. Validate contracts, execute and substitute compatible procedures

A pipeline produces a TargetSnapshot with child components and executable state. Rebuilding it from that state preserves its root. Replacing the shift stage changes only that component's currentness, and the rebuilt program executes with registered bindings.

**Implementation** — [`Procedure.snapshot`](../../../src/librsi/representations/procedure.py#L172), [`Procedure.from_dict`](../../../src/librsi/representations/procedure.py#L162), [`Procedure.run`](../../../src/librsi/representations/procedure.py#L249), [`TargetPolicy.compare`](../../../src/librsi/targets.py#L110)

**Assertions** — [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35), [`test_nested_pipeline_checks_dependencies_before_execution_and_invariants_after`](../../../tests/test_audit_core.py#L108)

[Cited functions](graph.html#REP-001) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#REP-001) · 1 of 2 checks recorded · 0 with matching files

### REP-002

**covered** · Earlier register verified · Evidence class S

Introduce typed input, output and capability declarations. Validate contracts, execute and substitute compatible procedures

Procedure signatures declare named inputs and outputs. The checks reject a boolean supplied for an integer, extra keys, an unknown output type and incompatible stage signatures. Missing capabilities or bindings prevent the registered computation from running.

**Implementation** — [`_check`](../../../src/librsi/representations/procedure.py#L35), [`Procedure.__post_init__`](../../../src/librsi/representations/procedure.py#L82), [`Procedure._authorize`](../../../src/librsi/representations/procedure.py#L234)

**Assertions** — [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35), [`test_bad_procedures_rejected`](../../../tests/test_procedures.py#L104), [`test_runtime_signature_and_conditions_checked`](../../../tests/test_procedures.py#L109)

[Cited functions](graph.html#REP-002) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#REP-002) · 3 of 3 checks recorded · 0 with matching files

### REP-003

**covered** · Earlier register verified · Evidence class S

Represent preconditions, postconditions, invariants and resource requirements. Validate contracts, execute and substitute compatible procedures

The executor charges each stage before running it. A negative input fails the precondition, an oversized result fails the postcondition and the nested test independently breaches an invariant at each boundary. It checks the accumulated compute charges before and after each failure.

**Implementation** — [`Procedure._execute`](../../../src/librsi/representations/procedure.py#L257), [`Procedure.run`](../../../src/librsi/representations/procedure.py#L249)

**Assertions** — [`test_nested_pipeline_checks_dependencies_before_execution_and_invariants_after`](../../../tests/test_audit_core.py#L108), [`test_runtime_signature_and_conditions_checked`](../../../tests/test_procedures.py#L109), [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35)

[Cited functions](graph.html#REP-003) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#REP-003) · 2 of 3 checks recorded · 0 with matching files

### REP-004

**covered** · Earlier register verified · Evidence class S

Support hierarchical decomposition and composition of computational procedures. Validate contracts, execute and substitute compatible procedures

Nested pipelines carry a registered adjustment into an arithmetic check. The test reconstructs two levels from a snapshot, runs both stages and checks the exact output. Invalid stage types and first or final signature mismatches fail construction.

**Implementation** — [`Procedure.__post_init__`](../../../src/librsi/representations/procedure.py#L82), [`Procedure._execute`](../../../src/librsi/representations/procedure.py#L257), [`Procedure.replace_stage`](../../../src/librsi/representations/procedure.py#L229)

**Assertions** — [`test_nested_pipeline_checks_dependencies_before_execution_and_invariants_after`](../../../tests/test_audit_core.py#L108), [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35), [`test_bad_procedures_rejected`](../../../tests/test_procedures.py#L104)

[Cited functions](graph.html#REP-004) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#REP-004) · 2 of 3 checks recorded · 0 with matching files

### REP-005

**covered** · Earlier register verified · Evidence class S

Represent parameter spaces and permissible structural transformations. Validate contracts, execute and substitute compatible procedures

Declared dimensions constrain tuning and the transformation list admits only tuning or substitution. Tests reject an unknown edit, undeclared expression replacement and an out-of-range offset. Updating a real parent from 1.0 to 1 preserves its active child, while a genuine switch removes it. A procedure permitting substitution alone is rejected as a tuning target before spending.

**Implementation** — [`Procedure.__post_init__`](../../../src/librsi/representations/procedure.py#L82), [`Procedure.revise`](../../../src/librsi/representations/procedure.py#L187), [`Procedure.substitute`](../../../src/librsi/representations/procedure.py#L207), [`Space.validate`](../../../src/librsi/search/space.py#L227), [`Target.procedure`](../../../src/librsi/autonomous/contracts.py#L108)

**Assertions** — [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35), [`test_bad_procedures_rejected`](../../../tests/test_procedures.py#L104), [`test_switching_parameters_discards_only_previously_active_dimensions`](../../../tests/test_procedures.py#L199), [`test_revision_resolves_active_children_with_normalized_real_parent`](../../../tests/test_audit_core.py#L89), [`test_substitution_only_procedure_is_executable_but_not_a_tuning_target`](../../../tests/test_procedure_baseline.py#L124)

[Cited functions](graph.html#REP-005) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 2 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#REP-005) · 3 of 5 checks recorded · 0 with matching files

### REP-006

**covered** · Earlier register verified · Evidence class S

Support versioned implementations with stable identities. Validate contracts, execute and substitute compatible procedures

Each revision hashes the complete procedure document. The tests check that a revision points to the preceding root, that changing a child marks only that component stale and that reconstructing a nested workflow preserves its root. The host receives the exact original root for the incumbent. Affected adapters now have a distinct version so earlier measurements cannot authorize this change. A stable expression still replays.

**Implementation** — [`Procedure.root`](../../../src/librsi/representations/procedure.py#L168), [`Procedure.to_dict`](../../../src/librsi/representations/procedure.py#L153), [`Procedure.revise`](../../../src/librsi/representations/procedure.py#L187), [`Procedure.snapshot`](../../../src/librsi/representations/procedure.py#L172), [`Target.procedure`](../../../src/librsi/autonomous/contracts.py#L108)

**Assertions** — [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35), [`test_nested_pipeline_checks_dependencies_before_execution_and_invariants_after`](../../../tests/test_audit_core.py#L108), [`test_revision_resolves_active_children_with_normalized_real_parent`](../../../tests/test_audit_core.py#L89), [`test_host_receives_original_revision_for_serving_and_comparison`](../../../tests/test_procedure_baseline.py#L47), [`test_expression_report_replays_but_changed_host_adapter_requires_new_profile`](../../../tests/test_procedure_baseline.py#L73)

[Cited functions](graph.html#REP-006) · 1 on candidate · 2 on earlier wheels only · 0 in archives only · 2 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 2 passed · 2 of 5 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#REP-006) · 1 of 5 checks recorded · 0 with matching files

### REP-007

**covered** · Earlier register verified · Evidence class S

Represent semantic and operational dependencies between components. Validate contracts, execute and substitute compatible procedures

The pipeline links adjacent stages by exact signatures and checks their capability and version requirements recursively. An incompatible connection fails at construction. A stale dependency on the last stage prevents the first callback and consumes no compute units.

**Implementation** — [`Procedure.__post_init__`](../../../src/librsi/representations/procedure.py#L82), [`Procedure._authorize`](../../../src/librsi/representations/procedure.py#L234), [`Procedure._execute`](../../../src/librsi/representations/procedure.py#L257)

**Assertions** — [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35), [`test_nested_pipeline_checks_dependencies_before_execution_and_invariants_after`](../../../tests/test_audit_core.py#L108), [`test_bad_procedures_rejected`](../../../tests/test_procedures.py#L104)

[Cited functions](graph.html#REP-007) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#REP-007) · 2 of 3 checks recorded · 0 with matching files

### REP-008

**covered** · Earlier register verified · Evidence class S

Support substitution of compatible implementations. Validate contracts, execute and substitute compatible procedures

A compatible replacement runs under the original interface and names its parent. Altering an input, dropping a postcondition or adding capability requirements is rejected. The native adapter also admits an alternative host implementation alongside arithmetic revisions.

**Implementation** — [`Procedure.substitute`](../../../src/librsi/representations/procedure.py#L207), [`Procedure.replace_stage`](../../../src/librsi/representations/procedure.py#L229), [`ProcedureAdapter.__post_init__`](../../../src/librsi/representations/learning.py#L41)

**Assertions** — [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35), [`test_registered_expression_competes_with_host_code_and_survives_adoption`](../../../tests/test_procedures.py#L151)

[Cited functions](graph.html#REP-008) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 2 cited functions

[Historical records](graph.html#REP-008) · 2 of 2 checks recorded · 0 with matching files

### REP-009

**covered** · Earlier register verified · Evidence class S

Represent execution environments, dependencies and reproducibility requirements. Validate contracts, execute and substitute compatible procedures

The host supplies bindings, grants and exact dependency versions separately from the persisted procedure. A missing binding, absent dependency or stale calibration version blocks the workflow. Supplying the matching version permits the reconstructed pipeline to execute.

**Implementation** — [`Environment`](../../../src/librsi/representations/procedure.py#L47), [`Procedure._authorize`](../../../src/librsi/representations/procedure.py#L234), [`Procedure.root`](../../../src/librsi/representations/procedure.py#L168)

**Assertions** — [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35), [`test_nested_pipeline_checks_dependencies_before_execution_and_invariants_after`](../../../tests/test_audit_core.py#L108)

[Cited functions](graph.html#REP-009) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#REP-009) · 1 of 2 checks recorded · 0 with matching files

### REP-010

**covered** · Earlier register verified · Evidence class S

Enable any eligible computational representation to become a recursive improvement target. Validate contracts, execute and substitute compatible procedures

A parameterized arithmetic procedure becomes a target versioned by its root. One recursive level evaluates two selector candidates under a 21-evaluation ceiling. A qualified offset remains a recommendation and the active implementation still runs unchanged. A procedure without tuning dimensions is refused. The serving and trial paths preserve the original binding at the normalized initial point. A distinct typed choice still receives a revised procedure.

**Implementation** — [`Target.procedure`](../../../src/librsi/autonomous/contracts.py#L108), [`RSI.improve`](../../../src/librsi/autonomous/client.py#L253), [`_selector`](../../../src/librsi/autonomous/engine.py#L48), [`Procedure.revise`](../../../src/librsi/representations/procedure.py#L187)

**Assertions** — [`test_parameterized_procedure_runs_a_bounded_recursive_comparison`](../../../tests/test_audit_core.py#L60), [`test_function_and_expression_are_measured_via_the_same_interface`](../../../tests/test_autonomous.py#L133), [`test_host_receives_original_revision_for_serving_and_comparison`](../../../tests/test_procedure_baseline.py#L47), [`test_normalized_initial_point_preserves_original_types_and_distinct_choices`](../../../tests/test_procedure_baseline.py#L103)

[Cited functions](graph.html#REP-010) · 0 on candidate · 1 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#REP-010) · 1 of 4 checks recorded · 0 with matching files

## B2 · JAZ, DSPy and GEPA

### JAZ-001

**covered** · Earlier register verified · Evidence class S

Integrate JAZ with the existing reasoning and runtime interfaces. Offline JAZ sessions produce validated, replayable discoveries within authority

JAZBackend projects a native reasoning request into an offline exploration and validates the returned proposal. A real reasoning action retains its request and discovery root on replay. A second test supplies hypotheses to an adaptive workflow that separately reviews the competing revisions.

**Implementation** — [`JAZBackend.respond`](../../../src/librsi/reasoning/jaz/program.py#L27), [`invoke`](../../../src/librsi/reasoning/jaz/driver.py#L12), [`StructuredReasoner.reason`](../../../src/librsi/reasoning/adapters.py#L30), [`reasoning_result_from_text`](../../../src/librsi/reasoning/prompt.py#L41)

**Assertions** — [`test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage`](../../../tests/test_audit_core.py#L236), [`test_registered_expression_competes_with_host_code_and_survives_adoption`](../../../tests/test_procedures.py#L151)

[Cited functions](graph.html#JAZ-001) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 2 cited functions

[Historical records](graph.html#JAZ-001) · 1 of 2 checks recorded · 1 with matching files

### JAZ-002

**covered** · Earlier register verified · Evidence class S

Implement a persistent, isolated exploratory execution environment. Offline JAZ sessions produce validated, replayable discoveries within authority

SQLite stores each turn under its session and prior digest. Reopening returns the same discovery without another model call. A changed task and a damaged journal fail, while attempts to read ungranted records or execute shell and file operations produce errors.

**Implementation** — [`Explorer.explore`](../../../src/librsi/reasoning/jaz/session.py#L259), [`_Session.load`](../../../src/librsi/reasoning/jaz/session.py#L313), [`_Session.begin`](../../../src/librsi/reasoning/jaz/session.py#L339), [`_Session.save`](../../../src/librsi/reasoning/jaz/session.py#L351), [`invoke`](../../../src/librsi/reasoning/jaz/driver.py#L12)

**Assertions** — [`test_investigation_replay_and_independent_rejection`](../../../tests/test_jaz.py#L51), [`test_closed_command_language_and_dspy_generation`](../../../tests/test_jaz.py#L111), [`test_interrupted_call_requires_explicit_reconciliation_and_preserves_cost`](../../../tests/test_jaz.py#L134)

[Cited functions](graph.html#JAZ-002) · 3 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 3 passed · 3 of 3 cited functions

[Historical records](graph.html#JAZ-002) · 3 of 3 checks recorded · 0 with matching files

### JAZ-003

**covered** · Earlier register verified · Evidence class S

Expose authorized libRSI knowledge, experiment and artifact operations. Offline JAZ sessions produce validated, replayable discoveries within authority

An explicitly granted development case supplies an experiment that measures a generated function. A session-local hypothesis artifact survives replay. Private reads fail, a qualification record is refused at setup and measured residuals flow back only through the granted callback.

**Implementation** — [`Explorer.__post_init__`](../../../src/librsi/reasoning/jaz/session.py#L242), [`_Session._execute`](../../../src/librsi/reasoning/jaz/session.py#L394), [`Discovery.artifacts`](../../../src/librsi/reasoning/jaz/session.py#L137)

**Assertions** — [`test_investigation_replay_and_independent_rejection`](../../../tests/test_jaz.py#L51), [`test_closed_command_language_and_dspy_generation`](../../../tests/test_jaz.py#L111), [`test_grants_and_limits`](../../../tests/test_jaz.py#L150), [`test_jaz_revises_a_search_strategy_using_experiment_feedback`](../../../tests/test_audit_core.py#L177)

[Cited functions](graph.html#JAZ-003) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Historical records](graph.html#JAZ-003) · 3 of 4 checks recorded · 0 with matching files

### JAZ-004

**covered** · Earlier register verified · Evidence class S

Support iterative hypothesis generation and computational investigation. Offline JAZ sessions produce validated, replayable discoveries within authority

The exploratory loop returns a measured residual to the offline model. Its next command revises the strategy using that value. A second experiment records zero residual, and the new program names the original as its parent. The test also checks replay and separate review.

**Implementation** — [`invoke`](../../../src/librsi/reasoning/jaz/driver.py#L12), [`_Session._execute`](../../../src/librsi/reasoning/jaz/session.py#L394), [`Discovery.procedures`](../../../src/librsi/reasoning/jaz/session.py#L113)

**Assertions** — [`test_jaz_revises_a_search_strategy_using_experiment_feedback`](../../../tests/test_audit_core.py#L177), [`test_investigation_replay_and_independent_rejection`](../../../tests/test_jaz.py#L51)

[Cited functions](graph.html#JAZ-004) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#JAZ-004) · 1 of 2 checks recorded · 0 with matching files

### JAZ-005

**covered** · Earlier register verified · Evidence class S

Enable autonomous construction of analytical procedures. Offline JAZ sessions produce validated, replayable discoveries within authority

A model definition produces an executable arithmetic procedure that can be tried and run on a fresh input. Unsupported syntax in an untaken branch and ambiguous input declarations are rejected. A following valid definition runs without inheriting a rejected revision.

**Implementation** — [`_Session._execute`](../../../src/librsi/reasoning/jaz/session.py#L394), [`Discovery.candidate`](../../../src/librsi/reasoning/jaz/session.py#L132), [`validate_expression`](../../../src/librsi/representations/expressions.py#L132), [`Procedure.run`](../../../src/librsi/representations/procedure.py#L249)

**Assertions** — [`test_investigation_replay_and_independent_rejection`](../../../tests/test_jaz.py#L51), [`test_untrusted_ambiguous_fields_are_diagnosed_and_never_executed`](../../../tests/test_jaz.py#L217), [`test_jaz_definitions_require_explicit_distinct_inputs`](../../../tests/test_audit_core.py#L154)

[Cited functions](graph.html#JAZ-005) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#JAZ-005) · 2 of 3 checks recorded · 0 with matching files

### JAZ-006

**covered** · Earlier register verified · Evidence class S

Enable autonomous algorithm and heuristic discovery. Offline JAZ sessions produce validated, replayable discoveries within authority

Model commands construct both arithmetic rules and search heuristics. A generated rule abstains without an incumbent, then proposes a validated point. Another rule changes in response to development error and produces the expected proposal on a separate reviewer input.

**Implementation** — [`_Session._execute`](../../../src/librsi/reasoning/jaz/session.py#L394), [`DiscoveredStrategy.propose`](../../../src/librsi/reasoning/jaz/program.py#L59), [`Space.validate`](../../../src/librsi/search/space.py#L227)

**Assertions** — [`test_jaz_procedures_proposals_and_generated_strategy`](../../../tests/test_jaz.py#L179), [`test_jaz_revises_a_search_strategy_using_experiment_feedback`](../../../tests/test_audit_core.py#L177)

[Cited functions](graph.html#JAZ-006) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#JAZ-006) · 1 of 2 checks recorded · 0 with matching files

### JAZ-007

**covered** · Earlier register verified · Evidence class S

Enable construction of candidate DSPy modules and optimization strategies. Offline JAZ sessions produce validated, replayable discoveries within authority

The define command creates a DSPy predictor and a separate numeric strategy. The predictor runs in a native reasoning action after optimization, and the strategy consumes the best trial's coordinates. Direct arithmetic execution of a DSPy candidate through the exploratory try command is refused.

**Implementation** — [`_Session._execute`](../../../src/librsi/reasoning/jaz/session.py#L394), [`DiscoveredStrategy.propose`](../../../src/librsi/reasoning/jaz/program.py#L59), [`dspy_program`](../../../src/librsi/reasoning/dspy/program.py#L26)

**Assertions** — [`test_closed_command_language_and_dspy_generation`](../../../tests/test_jaz.py#L111), [`test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage`](../../../tests/test_audit_core.py#L236), [`test_jaz_revises_a_search_strategy_using_experiment_feedback`](../../../tests/test_audit_core.py#L177)

[Cited functions](graph.html#JAZ-007) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#JAZ-007) · 1 of 3 checks recorded · 0 with matching files

### JAZ-008

**covered** · Earlier register verified · Evidence class S

Capture execution provenance, intermediate artifacts, results and resource consumption. Offline JAZ sessions produce validated, replayable discoveries within authority

Journal rows contain the command, observation, completion flag and usage snapshot. Tests check successive model-call counts, experiment charges, token and cost totals, a saved artifact, measured scores and an interrupted call. Logical discovery identity is reproduced independently of timing.

**Implementation** — [`_Session.save`](../../../src/librsi/reasoning/jaz/session.py#L351), [`Discovery.artifacts`](../../../src/librsi/reasoning/jaz/session.py#L137), [`Explorer.explore`](../../../src/librsi/reasoning/jaz/session.py#L259), [`Model.complete`](../../../src/librsi/reasoning/inference.py#L61)

**Assertions** — [`test_investigation_replay_and_independent_rejection`](../../../tests/test_jaz.py#L51), [`test_jaz_revises_a_search_strategy_using_experiment_feedback`](../../../tests/test_audit_core.py#L177), [`test_interrupted_call_requires_explicit_reconciliation_and_preserves_cost`](../../../tests/test_jaz.py#L134)

[Cited functions](graph.html#JAZ-008) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#JAZ-008) · 2 of 3 checks recorded · 0 with matching files

### JAZ-009

**covered** · Earlier register verified · Evidence class S

Convert successful discoveries into reusable, versioned procedures. Offline JAZ sessions produce validated, replayable discoveries within authority

The latest definition for each name is rebuilt from the journal as a reusable Procedure. A second definition references its predecessor's root. Reopening reproduces the discovery, and the final arithmetic revision executes on an input outside its exploratory trials.

**Implementation** — [`Discovery.procedures`](../../../src/librsi/reasoning/jaz/session.py#L113), [`Discovery.candidate`](../../../src/librsi/reasoning/jaz/session.py#L132), [`_Session._execute`](../../../src/librsi/reasoning/jaz/session.py#L394), [`Procedure.substitute`](../../../src/librsi/representations/procedure.py#L207)

**Assertions** — [`test_investigation_replay_and_independent_rejection`](../../../tests/test_jaz.py#L51), [`test_jaz_revises_a_search_strategy_using_experiment_feedback`](../../../tests/test_audit_core.py#L177)

[Cited functions](graph.html#JAZ-009) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#JAZ-009) · 1 of 2 checks recorded · 0 with matching files

### JAZ-010

**covered** · Earlier register verified · Evidence class S

Enable JAZ to investigate and improve eligible libRSI components. Offline JAZ sessions produce validated, replayable discoveries within authority

A JAZ session investigates a libRSI search strategy through the actual proposal interface. It uses development error to revise the step, reduces the error from two to zero and passes a separately supplied search context. The result is a proposed component revision.

**Implementation** — [`DiscoveredStrategy.propose`](../../../src/librsi/reasoning/jaz/program.py#L59), [`_Session._execute`](../../../src/librsi/reasoning/jaz/session.py#L394), [`Discovery.validate`](../../../src/librsi/reasoning/jaz/session.py#L142), [`SearchContext.best`](../../../src/librsi/search/records.py#L107)

**Assertions** — [`test_jaz_revises_a_search_strategy_using_experiment_feedback`](../../../tests/test_audit_core.py#L177), [`test_jaz_procedures_proposals_and_generated_strategy`](../../../tests/test_jaz.py#L179)

[Cited functions](graph.html#JAZ-010) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#JAZ-010) · 1 of 2 checks recorded · 0 with matching files

### JAZ-011

**covered** · Earlier register verified · Evidence class S

Implement execution limits, cancellation, recovery and capability isolation. Offline JAZ sessions produce validated, replayable discoveries within authority

Turn and model-call limits, cancellation and capability restrictions are exercised offline. An interrupted turn blocks ordinary reopen, still consumes its allowance and can be reconciled only with an explicit boolean. Restored artifacts and the final bill are checked.

**Implementation** — [`Explorer.explore`](../../../src/librsi/reasoning/jaz/session.py#L259), [`_Session.load`](../../../src/librsi/reasoning/jaz/session.py#L313), [`_Session.begin`](../../../src/librsi/reasoning/jaz/session.py#L339), [`_Session.execute`](../../../src/librsi/reasoning/jaz/session.py#L372), [`invoke`](../../../src/librsi/reasoning/jaz/driver.py#L12)

**Assertions** — [`test_grants_and_limits`](../../../tests/test_jaz.py#L150), [`test_closed_command_language_and_dspy_generation`](../../../tests/test_jaz.py#L111), [`test_interrupted_call_requires_explicit_reconciliation_and_preserves_cost`](../../../tests/test_jaz.py#L134), [`test_recovery_grant_must_be_explicit`](../../../tests/test_jaz.py#L212)

[Cited functions](graph.html#JAZ-011) · 2 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Historical records](graph.html#JAZ-011) · 4 of 4 checks recorded · 0 with matching files

### JAZ-012

**covered** · Earlier register verified · Evidence class S

Implement independent validation of generated procedures before adoption. Offline JAZ sessions produce validated, replayable discoveries within authority

Discovery.validate charges a separate evaluator and binds the verdict to the candidate snapshot and discovery root. Tests cover acceptance, rejection, same-model refusal and non-boolean answers. The calibration example independently qualifies a configuration before adoption. A current independent review is now required for the exact generated procedure at the native write. Copies and stale approvals fail. A delayed success cannot supersede a newer rejection. The current review can serve the approved revision after native verification. A fresh process needs a new review to authorize a new application.

**Implementation** — [`Discovery.validate`](../../../src/librsi/reasoning/jaz/session.py#L142), [`Survey.compare`](../../../src/librsi/autonomous/qualification.py#L100), [`govern`](../../../src/librsi/autonomous/qualification.py#L216), [`Discovery._reviewed`](../../../src/librsi/reasoning/jaz/session.py#L176), [`_Review.finish`](../../../src/librsi/reasoning/jaz/session.py#L60), [`_Review.application`](../../../src/librsi/reasoning/jaz/session.py#L79), [`ProcedureAdapter._application_guard`](../../../src/librsi/representations/learning.py#L91), [`Procedure.to_dict`](../../../src/librsi/representations/procedure.py#L153), [`LearningHost.apply`](../../../src/librsi/facade/learning_host.py#L406)

**Assertions** — [`test_investigation_replay_and_independent_rejection`](../../../tests/test_jaz.py#L51), [`test_jaz_revises_a_search_strategy_using_experiment_feedback`](../../../tests/test_audit_core.py#L177), [`test_native_discovery_lab_qualifies_without_exposing_independent_cases`](../../../tests/test_discovery_lab.py#L15), [`test_generated_versions_cannot_bypass_review_by_registration_or_composition`](../../../tests/test_audit_jaz.py#L73), [`test_review_is_live_bound_to_the_final_proposal_and_revoked_by_rejection`](../../../tests/test_audit_jaz.py#L98), [`test_failed_review_or_edited_evidence_withdraws_registration`](../../../tests/test_audit_jaz.py#L140), [`test_historical_jaz_outputs_remain_development_data_and_keep_their_examples`](../../../tests/test_audit_jaz.py#L166), [`test_native_adoption_rechecks_the_exact_review_before_the_store_effect`](../../../tests/test_audit_jaz.py#L271), [`test_late_passing_reviewer_cannot_override_a_newer_rejection`](../../../tests/test_audit_jaz.py#L187), [`test_applying_a_review_excludes_replacement_and_releases_after_interruption`](../../../tests/test_audit_jaz.py#L216)

[Cited functions](graph.html#JAZ-012) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 8 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 10 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 10 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 10 cited functions

[Historical records](graph.html#JAZ-012) · 2 of 10 checks recorded · 0 with matching files

### DSP-001

**covered** · Earlier register verified · Evidence class S

Implement native DSPy module representations and execution. Run real modules and optimizers with bounded development feedback

The host constructs a real DSPy Predict module from the typed signature, instructions and demonstrations. A two-stage predictor returns the expected final output. Duplicate or reserved fields and incomplete examples fail validation.

**Implementation** — [`dspy_program`](../../../src/librsi/reasoning/dspy/program.py#L26), [`dspy_environment`](../../../src/librsi/reasoning/dspy/program.py#L112), [`_validate`](../../../src/librsi/reasoning/dspy/program.py#L64)

**Assertions** — [`test_live_predictor_optimization_learns_from_failures_and_preserves_ancestry`](../../../tests/test_dspy.py#L105), [`test_gepa_can_replace_internal_signatures_and_compose_dspy_modules`](../../../tests/test_dspy.py#L151), [`test_invalid_signatures_and_examples`](../../../tests/test_dspy.py#L75), [`test_predictor_edits_cannot_replace_execution_controls`](../../../tests/test_dspy.py#L237)

[Cited functions](graph.html#DSP-001) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#DSP-001) · 4 of 4 checks recorded · 4 with matching files

### DSP-002

**covered** · Earlier register verified · Evidence class S

Integrate DSPy with existing model providers and reasoning budgets. Run real modules and optimizers with bounded development feedback

The provider bridge presents predictor messages under a derived request and restores the original request on return. Tests check one model call, maximum charges for missing token and cost reports, refusal of a second over-budget request and rejection of stale provider lineage.

**Implementation** — [`reasoning_model`](../../../src/librsi/reasoning/dspy/program.py#L186), [`DSPyBackend.respond`](../../../src/librsi/reasoning/dspy/program.py#L174), [`_Engine.complete`](../../../src/librsi/reasoning/dspy/program.py#L98), [`Model.complete`](../../../src/librsi/reasoning/inference.py#L61)

**Assertions** — [`test_dspy_uses_existing_typed_backend_and_preserves_native_lineage`](../../../tests/test_dspy.py#L34), [`test_model_accounting_before_dispatch_and_on_unknown_usage`](../../../tests/test_dspy.py#L80)

[Cited functions](graph.html#DSP-002) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#DSP-002) · 2 of 2 checks recorded · 0 with matching files

### DSP-003

**covered** · Earlier register verified · Evidence class S

Represent DSPy programs as versioned improvement targets. Run real modules and optimizers with bounded development feedback

A DSPy program carries its dependency and configuration identity in a Procedure. The optimization record targets the original snapshot. Assertions check both candidate roots, the winner's parent and the root attached to a later native reasoning result.

**Implementation** — [`dspy_program`](../../../src/librsi/reasoning/dspy/program.py#L26), [`Procedure.snapshot`](../../../src/librsi/representations/procedure.py#L172), [`optimize`](../../../src/librsi/reasoning/dspy/optimization.py#L223)

**Assertions** — [`test_live_predictor_optimization_learns_from_failures_and_preserves_ancestry`](../../../tests/test_dspy.py#L105), [`test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage`](../../../tests/test_audit_core.py#L236)

[Cited functions](graph.html#DSP-003) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 2 cited functions

[Historical records](graph.html#DSP-003) · 1 of 2 checks recorded · 0 with matching files

### DSP-004

**covered** · Earlier register verified · Evidence class S

Support optimization of instructions, demonstrations, signatures and module composition. Run real modules and optimizers with bounded development feedback

GEPA revises an instruction and, in a separate exercise, adds a demonstration that changes a native explanation. A graph mutation replaces one predictor with two connected through a draft field. The pipeline executes and incompatible outer grants or dependency changes are refused.

**Implementation** — [`_mutate`](../../../src/librsi/reasoning/dspy/optimization.py#L62), [`_check_dspy`](../../../src/librsi/reasoning/dspy/optimization.py#L54), [`_validate`](../../../src/librsi/reasoning/dspy/program.py#L64)

**Assertions** — [`test_live_predictor_optimization_learns_from_failures_and_preserves_ancestry`](../../../tests/test_dspy.py#L105), [`test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage`](../../../tests/test_audit_core.py#L236), [`test_gepa_can_replace_internal_signatures_and_compose_dspy_modules`](../../../tests/test_dspy.py#L151), [`test_reject_exposed_data_invalid_mutations_and_scores`](../../../tests/test_dspy.py#L208)

[Cited functions](graph.html#DSP-004) · 2 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Historical records](graph.html#DSP-004) · 3 of 4 checks recorded · 0 with matching files

### DSP-005

**covered** · Earlier register verified · Evidence class S

Integrate GEPA as a native candidate-generation and optimization strategy. Run real modules and optimizers with bounded development feedback

GEPA's nested development loop produces a revision and a search proposal carrying the saved trace root. When the original program wins, the proposer abstains. Insufficient allowance also causes abstention before any development evaluation is charged.

**Implementation** — [`GEPAProposer.propose`](../../../src/librsi/reasoning/dspy/optimization.py#L346), [`optimize`](../../../src/librsi/reasoning/dspy/optimization.py#L223), [`_Adapter.propose_new_texts`](../../../src/librsi/reasoning/dspy/optimization.py#L169)

**Assertions** — [`test_reflective_search_strategies_and_rejected_proposals`](../../../tests/test_dspy.py#L176), [`test_live_predictor_optimization_learns_from_failures_and_preserves_ancestry`](../../../tests/test_dspy.py#L105)

[Cited functions](graph.html#DSP-005) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#DSP-005) · 2 of 2 checks recorded · 0 with matching files

### DSP-006

**covered** · Earlier register verified · Evidence class S

Translate libRSI experimental observations into structured optimizer feedback. Run real modules and optimizers with bounded development feedback

The host evaluator maps a measured libRSI Observation to Feedback containing its score, explanation and root. The test checks the root and explanation reaching the reflection prompt and reconciles all measurement references with the original observations.

**Implementation** — [`Feedback`](../../../src/librsi/reasoning/dspy/optimization.py#L25), [`_Adapter.evaluate`](../../../src/librsi/reasoning/dspy/optimization.py#L128), [`_Adapter.make_reflective_dataset`](../../../src/librsi/reasoning/dspy/optimization.py#L164)

**Assertions** — [`test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage`](../../../tests/test_audit_core.py#L236), [`test_live_predictor_optimization_learns_from_failures_and_preserves_ancestry`](../../../tests/test_dspy.py#L105)

[Cited functions](graph.html#DSP-006) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 2 cited functions

[Historical records](graph.html#DSP-006) · 1 of 2 checks recorded · 0 with matching files

### DSP-007

**covered** · Earlier register verified · Evidence class S

Preserve complete optimization provenance and candidate lineage. Run real modules and optimizers with bounded development feedback

Successful optimization records include versioned candidates, parent relationships, measured scores and reflection inputs. Tests reconstruct the recorded winning revision, reconcile observations and verify that a malformed mutation consumes only one reflection call. An opt-in local sink captures failed lineage, attempts, usage and feedback order. Replaying a malformed edit rebuilds its parent and reproduces the rejection without calling a model. A host error remains a reported event. The trace contains private development data.

**Implementation** — [`_Adapter.propose_new_texts`](../../../src/librsi/reasoning/dspy/optimization.py#L169), [`_Adapter.evaluate`](../../../src/librsi/reasoning/dspy/optimization.py#L128), [`optimize`](../../../src/librsi/reasoning/dspy/optimization.py#L223), [`replay_failure`](../../../src/librsi/reasoning/dspy/optimization.py#L394)

**Assertions** — [`test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage`](../../../tests/test_audit_core.py#L236), [`test_live_predictor_optimization_learns_from_failures_and_preserves_ancestry`](../../../tests/test_dspy.py#L105), [`test_reject_exposed_data_invalid_mutations_and_scores`](../../../tests/test_dspy.py#L208), [`test_gepa_failed_second_edit_replays_exact_lineage_and_charges_once`](../../../tests/test_audit_search_paths.py#L161), [`test_gepa_proposer_preserves_host_failures_without_replaying_callbacks`](../../../tests/test_audit_search_paths.py#L241), [`test_gepa_trace_sink_error_cannot_replace_or_disclose_a_paid_failure`](../../../tests/test_audit_search_paths.py#L291), [`test_propagate_first_evaluation_failure_without_private_trace`](../../../tests/test_audit_search_paths.py#L313)

[Cited functions](graph.html#DSP-007) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 4 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 7 cited functions

[Historical records](graph.html#DSP-007) · 2 of 7 checks recorded · 0 with matching files

### DSP-008

**covered** · Earlier register verified · Evidence class S

Separate development feedback from independent qualification evidence. Run real modules and optimizers with bounded development feedback

The optimizer rejects qualification examples and verification feedback before using them for reflection. The calibration check reopens the saved GEPA trace and restricts the measured readings to the three development inputs. Qualification is recorded separately. A directly registered GEPA method could train on cases reserved for independent assessment. Eligible methods now freeze and reserve their private examples before dispatch. The request binds the actual model, program, limits, rounds and examples. Prior incomplete bindings stay historical. Encoded callable tuning declines direct GEPA comparisons.

**Implementation** — [`Feedback.__post_init__`](../../../src/librsi/reasoning/dspy/optimization.py#L31), [`optimize`](../../../src/librsi/reasoning/dspy/optimization.py#L223), [`Survey.compare`](../../../src/librsi/autonomous/qualification.py#L100), [`GEPAProposer._binding`](../../../src/librsi/reasoning/dspy/optimization.py#L331), [`_gepa_inputs`](../../../src/librsi/autonomous/client.py#L34), [`Request.development_evidence`](../../../src/librsi/autonomous/contracts.py#L228), [`Request.gepa_payloads`](../../../src/librsi/autonomous/contracts.py#L243), [`_fingerprints`](../../../src/librsi/autonomous/journal.py#L737), [`prepare`](../../../src/librsi/tuning/study.py#L425)

**Assertions** — [`test_reject_exposed_data_invalid_mutations_and_scores`](../../../tests/test_dspy.py#L208), [`test_native_discovery_lab_qualifies_without_exposing_independent_cases`](../../../tests/test_discovery_lab.py#L15), [`test_reflection_overlap_stops_before_dispatch`](../../../tests/test_gepa_evidence.py#L92), [`test_stage_tags_cannot_hide_identical_untagged_inputs`](../../../tests/test_gepa_evidence.py#L109), [`test_tagged_private_examples_cannot_cross_runs_in_either_direction`](../../../tests/test_gepa_evidence.py#L122), [`test_callable_tuning_declines_only_selected_gepa_before_dispatch`](../../../tests/test_gepa_evidence.py#L148), [`test_failed_reflection_keeps_its_reservations_across_reopen`](../../../tests/test_gepa_evidence.py#L168), [`test_undeclared_groups_and_calibration_references_are_not_private_training`](../../../tests/test_gepa_evidence.py#L192), [`test_gepa_inputs_are_frozen_reserved_and_replayed_without_more_calls`](../../../tests/test_gepa_evidence.py#L208), [`test_private_cases_and_protected_groups_stay_disjoint_across_runs`](../../../tests/test_gepa_evidence.py#L246), [`test_old_report_without_private_case_binding_is_historical_only`](../../../tests/test_gepa_evidence.py#L268)

[Cited functions](graph.html#DSP-008) · 1 on candidate · 2 on earlier wheels only · 1 in archives only · 7 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 2 passed · 2 of 11 cited functions

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 11 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 11 cited functions

[Historical records](graph.html#DSP-008) · 2 of 11 checks recorded · 0 with matching files

### DSP-009

**covered** · Earlier register verified · Evidence class S

Implement JAZ-generated DSPy program construction. Run real modules and optimizers with bounded development feedback

An offline JAZ definition produces a DSPy Predict candidate. Its saved revision enters the actual reasoning backend and is scored before and after a demonstration edit. The resulting proposal preserves the native request lineage.

**Implementation** — [`_Session._execute`](../../../src/librsi/reasoning/jaz/session.py#L394), [`dspy_program`](../../../src/librsi/reasoning/dspy/program.py#L26), [`DSPyBackend.respond`](../../../src/librsi/reasoning/dspy/program.py#L174)

**Assertions** — [`test_closed_command_language_and_dspy_generation`](../../../tests/test_jaz.py#L111), [`test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage`](../../../tests/test_audit_core.py#L236)

[Cited functions](graph.html#DSP-009) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 2 cited functions

[Historical records](graph.html#DSP-009) · 1 of 2 checks recorded · 0 with matching files

### DSP-010

**covered** · Earlier register verified · Evidence class S

Support conversion of successful exploratory procedures into optimized DSPy programs. Run real modules and optimizers with bounded development feedback

Distillation uses observed executions of the final arithmetic revision. A candidate without executions is rejected. The regression optimizes the resulting predictor with GEPA and checks both parent links plus agreement with the source function on a fresh input.

**Implementation** — [`Discovery.distill`](../../../src/librsi/reasoning/jaz/session.py#L196), [`optimize`](../../../src/librsi/reasoning/dspy/optimization.py#L223), [`dspy_environment`](../../../src/librsi/reasoning/dspy/program.py#L112)

**Assertions** — [`test_investigation_replay_and_independent_rejection`](../../../tests/test_jaz.py#L51), [`test_closed_command_language_and_dspy_generation`](../../../tests/test_jaz.py#L111), [`test_distilled_predictor_competes_with_arithmetic_and_original_program`](../../../tests/test_audit_core.py#L321)

[Cited functions](graph.html#DSP-010) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#DSP-010) · 2 of 3 checks recorded · 0 with matching files

### DSP-011

**covered** · Earlier register verified · Evidence class S

Enable optimization of libRSI's own reasoning procedures. Run real modules and optimizers with bounded development feedback

GEPA optimizes a DSPy implementation of a native explanation task. Its demo edit changes the measured development score from zero to one. The optimized reasoning action retains the same request lineage and records the winning program root under a fixed model-call ceiling.

**Implementation** — [`DSPyBackend.respond`](../../../src/librsi/reasoning/dspy/program.py#L174), [`StructuredReasoner.reason`](../../../src/librsi/reasoning/adapters.py#L30), [`optimize`](../../../src/librsi/reasoning/dspy/optimization.py#L223)

**Assertions** — [`test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage`](../../../tests/test_audit_core.py#L236), [`test_dspy_uses_existing_typed_backend_and_preserves_native_lineage`](../../../tests/test_dspy.py#L34)

[Cited functions](graph.html#DSP-011) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 2 cited functions

[Historical records](graph.html#DSP-011) · 1 of 2 checks recorded · 0 with matching files

### DSP-012

**covered** · Earlier register verified · Evidence class S

Compare optimized programs against deterministic and alternative implementations. Run real modules and optimizers with bounded development feedback

The optimized predictor and its original version are both scored against the same deterministic arithmetic procedure on a fresh input. Another check compares a native DSPy explanation with the JAZ backend's reference output. These are local functional comparisons with scripted models.

**Implementation** — [`dspy_environment`](../../../src/librsi/reasoning/dspy/program.py#L112), [`optimize`](../../../src/librsi/reasoning/dspy/optimization.py#L223), [`Procedure.run`](../../../src/librsi/representations/procedure.py#L249)

**Assertions** — [`test_distilled_predictor_competes_with_arithmetic_and_original_program`](../../../tests/test_audit_core.py#L321), [`test_jaz_generated_dspy_reasoner_learns_a_demo_and_preserves_lineage`](../../../tests/test_audit_core.py#L236), [`test_native_discovery_lab_qualifies_without_exposing_independent_cases`](../../../tests/test_discovery_lab.py#L15)

[Cited functions](graph.html#DSP-012) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#DSP-012) · 1 of 3 checks recorded · 0 with matching files

## B3 · Stateful search

### SRC-001

**covered** · Earlier register verified · Evidence class S

Define a common, stateful search strategy interface. Multiple strategies, feedback, restart, Pareto and abstention tests pass

Native and custom proposers receive a common SearchContext containing observations, pending exclusions, seed and shared ledger. A provider sees the remaining allowance decrease after each trial. Manual iteration rejects a copied ticket or an out-of-order observation.

**Implementation** — [`Strategy`](../../../src/librsi/search/records.py#L115), [`SearchContext`](../../../src/librsi/search/records.py#L97), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`SearchSession.tell`](../../../src/librsi/search/engine.py#L448)

**Assertions** — [`test_ticket_binding_manual_iteration_and_cancellation`](../../../tests/test_search_engine.py#L152), [`test_shared_nested_ledger_and_proposal_only_context`](../../../tests/test_search_engine.py#L189), [`test_mutation_crossover_local_and_constraint_variants`](../../../tests/test_search_engine.py#L353)

[Cited functions](graph.html#SRC-001) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#SRC-001) · 3 of 3 checks recorded · 0 with matching files

### SRC-002

**covered** · Earlier register verified · Evidence class S

Integrate the existing candidate proposal interface with the adaptive learning workflow. Multiple strategies, feedback, restart, Pareto and abstention tests pass

The search bridge builds ranked proposal-only candidates and requires an exact baseline and matching search request. The adaptive loop test checks that a reviewer runs once, the chosen offsets become active and excluding the baseline leaves three charged alternatives.

**Implementation** — [`SearchProposer.propose`](../../../src/librsi/search/bridges.py#L36), [`ProposalBackend.respond`](../../../src/librsi/search/bridges.py#L80), [`AdaptiveLoop.learn`](../../../src/librsi/facade/learning.py#L167)

**Assertions** — [`test_search_output_remains_proposal_only`](../../../tests/test_search_bridges.py#L27), [`test_native_proposal_bound_to_reasoning_request`](../../../tests/test_search_bridges.py#L55), [`test_adaptive_learning_from_search_is_reviewed_before_application`](../../../tests/test_search_bridges.py#L110)

[Cited functions](graph.html#SRC-002) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#SRC-002) · 3 of 3 checks recorded · 3 with matching files

### SRC-003

**covered** · Earlier register verified · Evidence class S

Support iterative proposal, observation and search-state updates. Multiple strategies, feedback, restart, Pareto and abstention tests pass

Each accepted score updates strategy history and earns a gain against the current incumbent. Only a better score becomes the new incumbent. Tests check an exact one-unit reward, the use of transferred history and rejection of saved forecasts or selector settings inconsistent with replayed observations.

**Implementation** — [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`SearchSession._observe`](../../../src/librsi/search/engine.py#L320), [`Portfolio.record`](../../../src/librsi/search/portfolio.py#L247), [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254)

**Assertions** — [`test_ticket_binding_manual_iteration_and_cancellation`](../../../tests/test_search_engine.py#L152), [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_rederive_policy_and_forecast_even_after_outer_checksum_changes`](../../../tests/test_search_engine.py#L499)

[Cited functions](graph.html#SRC-003) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#SRC-003) · 3 of 3 checks recorded · 0 with matching files

### SRC-004

**covered** · Earlier register verified · Evidence class S

Support continuous, discrete, categorical, conditional and structural search spaces. Multiple strategies, feedback, restart, Pareto and abstention tests pass

The space test combines real and integer dimensions with categorical modes and a structured graph choice. It enumerates six valid combinations, checks seeded sampling after serialization and rejects inactive fields, missing parents and noncanonical conditions.

**Implementation** — [`Space.__init__`](../../../src/librsi/search/space.py#L172), [`Space.validate`](../../../src/librsi/search/space.py#L227), [`Space.grid`](../../../src/librsi/search/space.py#L246), [`Space.sample`](../../../src/librsi/search/space.py#L238)

**Assertions** — [`test_conditionals_structures_and_portable_identity`](../../../tests/test_search_engine.py#L43), [`test_reject_ill_defined_dimensions`](../../../tests/test_search_engine.py#L104)

[Cited functions](graph.html#SRC-004) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#SRC-004) · 2 of 2 checks recorded · 0 with matching files

### SRC-005

**covered** · Earlier register verified · Evidence class S

Support discovery of previously unspecified search dimensions. Multiple strategies, feedback, restart, Pareto and abstention tests pass

An authorized discovery can add a parameter conditioned on an existing dimension. The regression reopens its pending ticket, records the result and reopens the completed search without double charging. Disabled discovery, redefinition and invalid parent references are rejected.

**Implementation** — [`Space.extend`](../../../src/librsi/search/space.py#L211), [`_decode_dimensions`](../../../src/librsi/search/space.py#L147), [`SearchSession._restore`](../../../src/librsi/search/engine.py#L160), [`SearchSession._observe`](../../../src/librsi/search/engine.py#L320), [`search_proposal`](../../../src/librsi/reasoning/inference.py#L111)

**Assertions** — [`test_unlisted_dimensions_require_authorization_and_survive_restart`](../../../tests/test_search_engine.py#L251), [`test_discovered_child_survives_issue_observation_and_restart`](../../../tests/test_audit_core.py#L371), [`test_model_proposal_resolves_conditions_against_existing_space`](../../../tests/test_audit_core.py#L416)

[Cited functions](graph.html#SRC-005) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 2 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#SRC-005) · 1 of 3 checks recorded · 0 with matching files

### SRC-006

**covered** · Earlier register verified · Evidence class S

Implement standard optimization method integrations. Multiple strategies, feedback, restart, Pareto and abstention tests pass

The numerical surrogate finds the planted real and integer optima. Z3 enumerates the admissible integer solutions after an exclusion. Optuna returns six valid trials in a conditional space, and local and evolutionary methods both contribute observations. A separately named native Z3 strategy used to abandon the search on its first ineligible solution. It now constructs one solver per proposal and checks successive models within an explicit cap. Cancellation stops the scan, and external providers retain one proposal per selection.

**Implementation** — [`Quadratic.propose`](../../../src/librsi/search/strategies.py#L190), [`Bayesian.propose`](../../../src/librsi/search/strategies.py#L142), [`ConstraintStrategy.propose`](../../../src/librsi/search/strategies.py#L245), [`Evolution.propose`](../../../src/librsi/search/strategies.py#L100), [`ConstraintStrategy.first_eligible`](../../../src/librsi/search/strategies.py#L248), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342)

**Assertions** — [`test_scipy_z3_and_optuna_receive_bounded_structured_assessments`](../../../tests/test_search_engine.py#L279), [`test_mutation_crossover_local_and_constraint_variants`](../../../tests/test_search_engine.py#L353), [`test_registered_solver_continues_past_rejected_symbolic_models`](../../../tests/test_solver_filters.py#L16), [`test_solver_caps_filter_work_without_retrying_the_symbolic_predicate`](../../../tests/test_solver_filters.py#L71), [`test_solver_stops_between_models_on_cancellation`](../../../tests/test_solver_filters.py#L101), [`test_solver_provider_can_still_abstain_after_one_proposal`](../../../tests/test_solver_filters.py#L122)

[Cited functions](graph.html#SRC-006) · 1 on candidate · 1 on earlier wheels only · 1 in archives only · 3 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 6 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 6 cited functions

[Historical records](graph.html#SRC-006) · 2 of 6 checks recorded · 0 with matching files

### SRC-007

**covered** · Earlier register verified · Evidence class S

Support parallel and sequential search strategies. Multiple strategies, feedback, restart, Pareto and abstention tests pass

A two-worker barrier forces concurrent evaluation and assertions require results in issue order. Sequential ticket handling rejects out-of-order feedback. Restarting a partly observed batch restores the other three tickets and keeps the original four evaluation charges. The installed recovery check retains a paid answer above 2⁵³ when a parallel peer fails.

**Implementation** — [`search`](../../../src/librsi/search/engine.py#L506), [`SearchSession._batch`](../../../src/librsi/search/engine.py#L459), [`SearchSession.tell`](../../../src/librsi/search/engine.py#L448)

**Assertions** — [`test_parallel_evaluations_accept_in_issue_order`](../../../tests/test_search_engine.py#L173), [`test_ticket_binding_manual_iteration_and_cancellation`](../../../tests/test_search_engine.py#L152), [`test_resume_partly_completed_parallel_batch`](../../../tests/test_search_engine.py#L455), [`test_parallel_recovery_preserves_paid_integer_answer_behind_failed_peer`](../../../tests/test_search_counts.py#L145)

[Cited functions](graph.html#SRC-007) · 0 on candidate · 1 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#SRC-007) · 3 of 4 checks recorded · 0 with matching files

### SRC-008

**covered** · Earlier register verified · Evidence class S

Support search checkpoints, continuation and cancellation. Multiple strategies, feedback, restart, Pareto and abstention tests pass

The continued search matches the uninterrupted result root. A pending paid proposal resumes with one model call and one evaluation. Cancellation stops new work, and a cancelled or expired child account cannot redispatch a restored ticket. Changed request identity or feedback invalidates the checkpoint. Search now rejects a late score from a cancelled or expired branch while preserving the charge and a previously saved peer answer. History selection and the exact baseline are bound on resume. A rounded neighboring count cannot silently replace the baseline.

**Implementation** — [`SearchSession._save`](../../../src/librsi/search/engine.py#L252), [`SearchSession._restore`](../../../src/librsi/search/engine.py#L160), [`SearchSession._issue`](../../../src/librsi/search/engine.py#L297), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`SearchSession._completed`](../../../src/librsi/search/engine.py#L314), [`shortlist`](../../../src/librsi/search/history.py#L283)

**Assertions** — [`test_checkpoint_recovery_rejects_drift_and_changed_observations`](../../../tests/test_search_engine.py#L210), [`test_interrupt_pending_provider_restores_exact_ticket_and_last_charge`](../../../tests/test_search_engine.py#L421), [`test_ticket_binding_manual_iteration_and_cancellation`](../../../tests/test_search_engine.py#L152), [`test_interrupted_search_never_reissues_work_from_a_stopped_branch`](../../../tests/test_audit_controls.py#L117), [`test_final_score_from_a_stopped_strategy_is_neither_applied_nor_saved`](../../../tests/test_search_branch_completion.py#L20), [`test_manual_tell_after_parent_cancellation_does_not_update_portfolio`](../../../tests/test_search_branch_completion.py#L67), [`test_previously_saved_peer_answer_survives_later_branch_cancellation`](../../../tests/test_search_branch_completion.py#L80), [`test_history_name_pins_resume_and_aliases_fail_before_work`](../../../tests/test_search_history.py#L288), [`test_checkpoint_keeps_adjacent_counts_and_rejects_a_rounded_baseline`](../../../tests/test_search_counts.py#L99)

[Cited functions](graph.html#SRC-008) · 0 on candidate · 3 on earlier wheels only · 3 in archives only · 3 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 1 passed · 1 of 9 cited functions

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 2 passed · 2 of 9 cited functions

[Historical records](graph.html#SRC-008) · 3 of 9 checks recorded · 0 with matching files

### SRC-009

**covered** · Earlier register verified · Evidence class S

Implement candidate deduplication and equivalence detection. Multiple strategies, feedback, restart, Pareto and abstention tests pass

The host can exclude incumbents and map distinct configurations to one equivalence key. The grid test accepts only four feasible equivalence classes after exclusions. The resumed search visits sixteen distinct points, and outstanding tickets remain distinct through a batch restart. Integer solver trials skip equivalent pending choices and exclusions across a checkpoint. The original tickets are billed only once.

**Implementation** — [`SearchSession._key`](../../../src/librsi/search/engine.py#L289), [`SearchSession._eligible`](../../../src/librsi/search/engine.py#L292), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`ConstraintStrategy.first_eligible`](../../../src/librsi/search/strategies.py#L248)

**Assertions** — [`test_budget_pareto_equivalence_and_explicit_abstention`](../../../tests/test_search_engine.py#L109), [`test_checkpoint_recovery_rejects_drift_and_changed_observations`](../../../tests/test_search_engine.py#L210), [`test_resume_partly_completed_parallel_batch`](../../../tests/test_search_engine.py#L455), [`test_registered_solver_continues_past_rejected_symbolic_models`](../../../tests/test_solver_filters.py#L16), [`test_solver_honors_equivalence_across_pending_and_recovered_tickets`](../../../tests/test_solver_filters.py#L38)

[Cited functions](graph.html#SRC-009) · 0 on candidate · 1 on earlier wheels only · 3 in archives only · 1 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#SRC-009) · 3 of 5 checks recorded · 0 with matching files

### SRC-010

**covered** · Earlier register verified · Evidence class S

Implement multi-objective optimization and Pareto frontier maintenance. Multiple strategies, feedback, restart, Pareto and abstention tests pass

The frontier retains incomparable configurations and both alternatives with equal nondominated scores. Dominated trials are removed and the lexicographic best is checked separately. Inconsistent score lengths fail both observation and Pareto ranking. A one-count gain above the exact integer range of search feedback used to disappear. Native investigations now recover the exact frontier of tried alternatives from the recorded development means, including on interrupted searches. The search layer preserves integer results and mixed endpoints, including first-difference rewards and ordering of earlier results. This cannot recover precision lost before submission. A history method can propose the first-ranked choice and the setting adding the most after fallback, with distinct checkpoint identity even if the actions tie an earlier strategy. The host caps table cells and controls target evaluations.

**Implementation** — [`pareto`](../../../src/librsi/search/records.py#L78), [`SearchResult.front`](../../../src/librsi/search/records.py#L144), [`SearchResult.best`](../../../src/librsi/search/records.py#L148), [`SearchSession._observe`](../../../src/librsi/search/engine.py#L320), [`Development`](../../../src/librsi/autonomous/ranking.py#L19), [`ordinal`](../../../src/librsi/autonomous/ranking.py#L85), [`complement`](../../../src/librsi/search/history.py#L351)

**Assertions** — [`test_budget_pareto_equivalence_and_explicit_abstention`](../../../tests/test_search_engine.py#L109), [`test_rederive_policy_and_forecast_even_after_outer_checksum_changes`](../../../tests/test_search_engine.py#L499), [`test_ticket_binding_manual_iteration_and_cancellation`](../../../tests/test_search_engine.py#L152), [`test_large_integer_tie_survives_optimizer_restart_and_preserves_frontier`](../../../tests/test_development_ranking.py#L98), [`test_exact_order_never_converts_hard_violations_to_eligibility`](../../../tests/test_development_ranking.py#L189), [`test_reward_uses_first_changed_component_and_exact_mixed_endpoints`](../../../tests/test_search_counts.py#L47), [`test_large_float_history_does_not_reverse_the_measured_integer_winner`](../../../tests/test_search_counts.py#L186), [`test_best_addition_uses_fallback_and_grid_ties_without_changing_shortlist`](../../../tests/test_search_complement.py#L43), [`test_real_search_and_checkpoint_bind_method_even_with_identical_action_order`](../../../tests/test_search_complement.py#L123), [`test_work_is_bounded_checked_and_never_invents_an_evaluation`](../../../tests/test_search_complement.py#L171)

[Cited functions](graph.html#SRC-010) · 0 on candidate · 5 on earlier wheels only · 3 in archives only · 2 unobserved

[Installed cases](evidence/ranking-c5d2660.json) · c5d2660 · 4 passed · 2 of 10 cited functions

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 2 passed · 2 of 10 cited functions

[Installed cases](evidence/installed-bab6fae.json) · bab6fae · 1 passed · 1 of 10 cited functions

[Historical records](graph.html#SRC-010) · 3 of 10 checks recorded · 0 with matching files

### SRC-011

**covered** · Earlier register verified · Evidence class S

Support explicit abstention when no justified candidate exists. Multiple strategies, feedback, restart, Pareto and abstention tests pass

A custom method returning None produces an abstained result with no best trial. Grid exhaustion and budget exhaustion have separate outcomes. The native bridge raises Abstained when no development candidates remain or when the adaptive investigation lacks competing candidates.

**Implementation** — [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`SearchProposer.propose`](../../../src/librsi/search/bridges.py#L36), [`ProposalBackend.respond`](../../../src/librsi/search/bridges.py#L80)

**Assertions** — [`test_budget_pareto_equivalence_and_explicit_abstention`](../../../tests/test_search_engine.py#L109), [`test_search_output_remains_proposal_only`](../../../tests/test_search_bridges.py#L27), [`test_native_proposal_bound_to_reasoning_request`](../../../tests/test_search_bridges.py#L55)

[Cited functions](graph.html#SRC-011) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#SRC-011) · 3 of 3 checks recorded · 0 with matching files

### SRC-012

**covered** · Earlier register verified · Evidence class S

Support composition of heterogeneous search strategies. Multiple strategies, feedback, restart, Pareto and abstention tests pass

A restricted portfolio issues local and evolutionary proposals. Adaptive search allocates across at least four methods, synthesizes reusable hybrids and executes them. The calibration test also attributes three distinct proposals to JAZ, DSPy and GEPA under one search budget.

**Implementation** — [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254), [`Hybrid.propose`](../../../src/librsi/search/portfolio.py#L106), [`_invent`](../../../src/librsi/search/portfolio.py#L134), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342)

**Assertions** — [`test_mutation_crossover_local_and_constraint_variants`](../../../tests/test_search_engine.py#L353), [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_native_discovery_lab_qualifies_without_exposing_independent_cases`](../../../tests/test_discovery_lab.py#L15)

[Cited functions](graph.html#SRC-012) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#SRC-012) · 3 of 3 checks recorded · 0 with matching files

## B7 · Adaptive strategy selection

### MAS-001

**covered** · Earlier register verified · Evidence class S

Develop a representation of problem characteristics and search conditions. Assess on unseen tasks against fixed equal budgets

Selector contexts describe conditional and structural dimensions, family, shape, trial allowance and score semantics. Tests distinguish scale changes from renaming and reject incompatible histories. The portfolio comparison applies frozen policies to a common unseen task list under matched budgets.

**Implementation** — [`characterize`](../../../src/librsi/search/portfolio.py#L43), [`TaskContext.from_problem`](../../../src/librsi/_strategy_evidence.py#L144), [`TaskContext.relatedness`](../../../src/librsi/_strategy_evidence.py#L186), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_conditionals_structures_and_portable_identity`](../../../tests/test_search_engine.py#L43), [`test_task_characterization_uses_structure_without_reading_labels`](../../../tests/test_strategy_memory.py#L240), [`test_unrelated_work_and_holdouts_are_rejected`](../../../tests/test_strategy_memory.py#L74), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-001) · 2 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 4 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#MAS-001) · 4 of 4 checks recorded · 0 with matching files

### MAS-002

**covered** · Earlier register verified · Evidence class S

Maintain historical performance distributions for every strategy. Assess on unseen tasks against fixed equal budgets

The portfolio keeps up to 128 rewards per method and context. Tests compare each method’s samples to actual trial rewards, preserve paid failures across reload and recover compatible development history without changing active settings. Held-out arms include a frozen learned history.

**Implementation** — [`Portfolio.record`](../../../src/librsi/search/portfolio.py#L247), [`StrategyMemory.observe`](../../../src/librsi/strategy_memory.py#L295), [`_bounded`](../../../src/librsi/strategy_memory.py#L233), [`Journal.selector`](../../../src/librsi/autonomous/journal.py#L462), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_portfolio_forecasts_and_diversity_change_the_equal_budget_schedule`](../../../tests/test_audit_controls.py#L225), [`test_large_histories_keep_early_failures_and_bound_native_priors`](../../../tests/test_strategy_memory.py#L283), [`test_replay_and_import_preserve_failures`](../../../tests/test_strategy_memory.py#L115), [`test_adaptive_selector_recovers_compatible_rewards_and_keeps_authority_separate`](../../../tests/test_autonomous.py#L408), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-002) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 1 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 5 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#MAS-002) · 4 of 5 checks recorded · 0 with matching files

### MAS-003

**covered** · Earlier register verified · Evidence class S

Implement autonomous selection of applicable search methods. Assess on unseen tasks against fixed equal budgets

The adaptive menu depends on space structure. Tests select a numeric optimizer first on a real space, demonstrate solver abstention for unsupported spaces and switch to grid after learning on a discrete family. The held-out study compares the adaptive menu with four fixed methods.

**Implementation** — [`Portfolio.__init__`](../../../src/librsi/search/portfolio.py#L192), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_scipy_z3_and_optuna_receive_bounded_structured_assessments`](../../../tests/test_search_engine.py#L279), [`test_revision_drives_native_search`](../../../tests/test_strategy_memory.py#L47), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-003) · 3 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 4 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#MAS-003) · 4 of 4 checks recorded · 0 with matching files

### MAS-004

**covered** · Earlier register verified · Evidence class S

Implement adaptive allocation of budget among competing search methods. Assess on unseen tasks against fixed equal budgets

Each issued ticket charges its chosen method under the shared allowance. With equal five-trial budgets, the test changes which method gets the final evaluation as gains flatten. The unseen comparison counts initial measurements and development against every arm’s total allowance.

**Implementation** — [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`SearchSession._issue`](../../../src/librsi/search/engine.py#L297), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_portfolio_forecasts_and_diversity_change_the_equal_budget_schedule`](../../../tests/test_audit_controls.py#L225), [`test_shared_nested_ledger_and_proposal_only_context`](../../../tests/test_search_engine.py#L189), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-004) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#MAS-004) · 2 of 3 checks recorded · 0 with matching files

### MAS-005

**covered** · Earlier register verified · Evidence class S

Implement contextual multi-armed bandit methods for strategy selection. Assess on unseen tasks against fixed equal budgets

The contextual upper-confidence rule combines observed rewards, a discounted family prior and a count-dependent exploration term. Tests check positive prior weight in a compatible context, zero weight after a family change and a changed allocation when outcomes differ. The held-out comparison includes both cold and transferred selectors. Holding development cost fixed while changing exploration from zero to one to two changes the selected method at the predicted exploration bonus. A pending ticket lowers priority without adding a fictitious observation.

**Implementation** — [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254), [`Portfolio.record`](../../../src/librsi/search/portfolio.py#L247), [`SearchSession._observe`](../../../src/librsi/search/engine.py#L320), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_portfolio_forecasts_and_diversity_change_the_equal_budget_schedule`](../../../tests/test_audit_controls.py#L225), [`test_adaptive_selector_recovers_compatible_rewards_and_keeps_authority_separate`](../../../tests/test_autonomous.py#L408), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16), [`test_exploration_pays_for_untried_methods_at_equal_development_cost`](../../../tests/test_audit_search_paths.py#L14)

[Cited functions](graph.html#MAS-005) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 5 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 5 cited functions

[Historical records](graph.html#MAS-005) · 3 of 5 checks recorded · 0 with matching files

### MAS-006

**covered** · Earlier register verified · Evidence class S

Estimate expected improvement, uncertainty and information gain. Assess on unseen tasks against fixed equal budgets

For three observations with one win the test checks expected gain of one third, success probability of 0.4, posterior deviation of 0.2 and expected variance reduction of 0.24 divided by 36. Separate task contrasts include failures and effort. Held-out trials compare the selector against fixed arms.

**Implementation** — [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254), [`_forecast`](../../../src/librsi/strategy_memory.py#L135), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_portfolio_forecasts_and_diversity_change_the_equal_budget_schedule`](../../../tests/test_audit_controls.py#L225), [`test_utility_contrasts_include_failed_and_partial_work`](../../../tests/test_strategy_memory.py#L202), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-006) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#MAS-006) · 2 of 3 checks recorded · 0 with matching files

### MAS-007

**covered** · Earlier register verified · Evidence class S

Detect stagnation and diminishing returns. Assess on unseen tasks against fixed equal budgets

A zero-reward streak stops search after four trials at patience two. Session spending separately checks successive marginal-return bounds, redirects to a funded alternative and distinguishes uncertain returns. A matched-budget study evaluates plateau and exploration policies on held-out seeds.

**Implementation** — [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`Policy._checks`](../../../src/librsi/sessions/policies.py#L241), [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280), [`trial`](../../../benchmarks/exploration.py#L191), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_ext_019_diminishing`](../../../tests/test_return_forecasts.py#L133), [`test_exploration_design`](../../../tests/test_exploration_study.py#L16), [`test_retained_exploration`](../../../tests/test_exploration_study.py#L50), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-007) · 2 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 5 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 5 cited functions

[Historical records](graph.html#MAS-007) · 5 of 5 checks recorded · 0 with matching files

### MAS-008

**covered** · Earlier register verified · Evidence class S

Promote diversity where search strategies converge prematurely. Assess on unseen tasks against fixed equal budgets

On a plateau the selector rewards less-tried methods. A controlled five-evaluation comparison changes the last method from the numeric optimizer to local search only with stalled scores and the diversity term enabled. The ordinary selector also competes on the same unseen workloads as fixed methods.

**Implementation** — [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254), [`Portfolio.record`](../../../src/librsi/search/portfolio.py#L247), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_portfolio_forecasts_and_diversity_change_the_equal_budget_schedule`](../../../tests/test_audit_controls.py#L225), [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-008) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#MAS-008) · 2 of 3 checks recorded · 0 with matching files

### MAS-009

**covered** · Earlier register verified · Evidence class S

Develop adaptive sequences of optimization methods. Assess on unseen tasks against fixed equal budgets

Feedback from each accepted ticket changes later method ranking. Tests distinguish two schedules after different observations, reproduce the uninterrupted result after restart and reject a rewritten forecast. The unseen comparison retains each arm’s trial sequence and recomputes its best score.

**Implementation** — [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`SearchSession.tell`](../../../src/librsi/search/engine.py#L448), [`SearchSession._restore`](../../../src/librsi/search/engine.py#L160), [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_portfolio_forecasts_and_diversity_change_the_equal_budget_schedule`](../../../tests/test_audit_controls.py#L225), [`test_checkpoint_recovery_rejects_drift_and_changed_observations`](../../../tests/test_search_engine.py#L210), [`test_rederive_policy_and_forecast_even_after_outer_checksum_changes`](../../../tests/test_search_engine.py#L499), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-009) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 1 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 4 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#MAS-009) · 3 of 4 checks recorded · 0 with matching files

## B10 · Algorithm invention

### MAS-010

**covered** · Earlier register verified · Evidence class S

Support autonomous composition of hybrid optimization algorithms. Assess on unseen tasks against fixed equal budgets

Adaptive search ranks the observed parent strategies and splices their proposals in a bounded arithmetic expression. The test freezes a hybrid that ran during development, then checks three probes per arm against fixed random search on each of three unseen objectives.

**Implementation** — [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254), [`_invent`](../../../src/librsi/search/portfolio.py#L134), [`Hybrid.propose`](../../../src/librsi/search/portfolio.py#L106)

**Assertions** — [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_generated_hybrid_competes_against_fixed_search_on_unseen_tasks`](../../../tests/test_audit_lifecycle.py#L185), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-010) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#MAS-010) · 2 of 3 checks recorded · 0 with matching files

## B7 · Adaptive strategy selection

### MAS-011

**covered** · Earlier register verified · Evidence class N

Enable search strategies themselves to become improvement targets. Assess on unseen tasks against fixed equal budgets

Search settings become candidate revisions evaluated against the original selector on unseen tasks with equal probe counts. Tests examine both acceptance and rejection, charge development and evaluation, and verify that a separately approved revision governs a later search after restart.

**Implementation** — [`selector_space`](../../../src/librsi/search/portfolio.py#L19), [`optimize_selector`](../../../src/librsi/recursion.py#L543), [`_selector`](../../../src/librsi/autonomous/engine.py#L48), [`run`](../../../examples/verified_selector.py#L39), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_real_selector_competition_separates_development_from_unseen_tasks`](../../../tests/test_recursive_optimization.py#L61), [`test_verified_internal_selector_is_reused_by_new_search`](../../../tests/test_autonomous.py#L427), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-011) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#MAS-011) · 3 of 3 checks recorded · 0 with matching files

### MAS-012

**covered** · Earlier register verified · Evidence class S

Develop transferable algorithm-selection policies. Assess on unseen tasks against fixed equal budgets

A reusable revision carries evidence and compatible method priors. Tests price equal three-evaluation downstream arms, reject overlap with source tasks and resume a qualified selector that changes the next method. The held-out comparison charges the learned arm for its development work and tests the reuse decision against its adjusted lower bound.

**Implementation** — [`StrategyMemory.propose`](../../../src/librsi/strategy_memory.py#L330), [`Journal.selector`](../../../src/librsi/autonomous/journal.py#L462), [`select`](../../../src/librsi/autonomous/adaptation.py#L278), [`compare`](../../../examples/search_portfolio.py#L64)

**Assertions** — [`test_revision_drives_native_search`](../../../tests/test_strategy_memory.py#L47), [`test_unrelated_work_and_holdouts_are_rejected`](../../../tests/test_strategy_memory.py#L74), [`test_contextual_profile`](../../../tests/test_contextual_profile.py#L24), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16)

[Cited functions](graph.html#MAS-012) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 4 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#MAS-012) · 4 of 4 checks recorded · 0 with matching files

### MAS-013

**covered** · Earlier register verified · Evidence class S

Maintain uncertainty about strategy effectiveness in unfamiliar conditions. Assess on unseen tasks against fixed equal budgets

Unfamiliar families start without transferred weight and untried methods retain positive uncertainty. Tests reject incompatible versions, features and allowances, verify zero prior weight after a context change and check greater uncertainty for an untried method. The cold arm shares the held-out comparison budget. An earlier catalog could suppress a method independently discovered in a new family. The corrected policy matches a cold start through all nine trials including a rediscovery. Old issued tickets still replay with their exact earlier forecasts and invoices.

**Implementation** — [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254), [`TaskContext.relatedness`](../../../src/librsi/_strategy_evidence.py#L186), [`StrategyMemory.propose`](../../../src/librsi/strategy_memory.py#L330), [`compare`](../../../examples/search_portfolio.py#L64), [`SearchSession._restore`](../../../src/librsi/search/engine.py#L160)

**Assertions** — [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_portfolio_forecasts_and_diversity_change_the_equal_budget_schedule`](../../../tests/test_audit_controls.py#L225), [`test_unrelated_work_and_holdouts_are_rejected`](../../../tests/test_strategy_memory.py#L74), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16), [`test_changed_family_matches_the_entire_cold_schedule_including_reinvented_methods`](../../../tests/test_audit_search_paths.py#L53), [`test_legacy_catalog_prefix_replays_strictly_without_recharging_the_pending_ticket`](../../../tests/test_audit_search_paths.py#L90)

[Cited functions](graph.html#MAS-013) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 3 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 6 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 6 cited functions

[Historical records](graph.html#MAS-013) · 3 of 6 checks recorded · 0 with matching files

## B10 · Algorithm invention

### MAS-014

**covered** · Earlier register verified · Evidence class S

Support autonomous invention of previously unavailable search methods. Assess on unseen tasks against fixed equal budgets

The portfolio creates named search programs from new expression trees and executes them as strategies. Tests recover the name from its saved expression, check that two different parents contributed and independently recompute paired returns on unseen objectives at equal trial counts.

**Implementation** — [`_invent`](../../../src/librsi/search/portfolio.py#L134), [`Hybrid.name`](../../../src/librsi/search/portfolio.py#L100), [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254)

**Assertions** — [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_generated_hybrid_competes_against_fixed_search_on_unseen_tasks`](../../../tests/test_audit_lifecycle.py#L185)

[Cited functions](graph.html#MAS-014) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#MAS-014) · 1 of 2 checks recorded · 0 with matching files

## B7 · Adaptive strategy selection

### MAS-015

**covered** · Earlier register verified · Evidence class S

Compare adaptive, learned and fixed search policies under equivalent budgets. Assess on unseen tasks against fixed equal budgets

Four fixed methods, cold adaptation and a frozen transferred selector each receive 360 evaluations including training. The test recomputes scores, invoices and adjusted paired effects on 24 held-out tasks. A separate study reconciles setup, test calls and unused capacity under matched caps.

**Implementation** — [`run_problem`](../../../examples/search_portfolio.py#L26), [`compare`](../../../examples/search_portfolio.py#L64), [`paired_effect`](../../../src/librsi/experimental/statistics.py#L39)

**Assertions** — [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16), [`test_contextual_full_invoices_and_failures`](../../../tests/test_contextual_study.py#L57)

[Cited functions](graph.html#MAS-015) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#MAS-015) · 2 of 2 checks recorded · 2 with matching files

## B9 · Evaluator development

### EVA-001

**covered** · Earlier register verified · Evidence class S

Represent objectives independently of available measurements. Discriminate useful, misleading and overfit proxies on separate cases

Intake keeps the requested objective before choosing a measured criterion. Tests preserve the original statement across restart, ask for missing inputs without starting a run and reject use of an evaluator under a changed objective.

**Implementation** — [`IntakeRequest`](../../../src/librsi/intake/records.py#L25), [`IntakeAgent.prepare`](../../../src/librsi/intake/agent.py#L134), [`Objective`](../../../src/librsi/objectives.py#L132), [`EvaluatorPlan`](../../../src/librsi/evaluators.py#L97)

**Assertions** — [`test_broad_goal_becomes_measured_native_request_and_survives_restart`](../../../tests/test_goal_intake.py#L106), [`test_missing_information_creates_no_run_and_returns_specific_questions`](../../../tests/test_goal_intake.py#L136), [`test_protected_metrics_cannot_be_proxy_qualified_or_silently_redefined`](../../../tests/test_evaluators.py#L114)

[Cited functions](graph.html#EVA-001) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#EVA-001) · 3 of 3 checks recorded · 0 with matching files

### EVA-002

**covered** · Earlier register verified · Evidence class S

Infer intermediate objectives and success criteria. Discriminate useful, misleading and overfit proxies on separate cases

Intake selects a registered metric and effect threshold, with tests checking two proposed hypotheses and rejection of invented metrics. Free text outside the recognized direction syntax maps to a host utility. An opt-in study now learns a threshold and tests it against paired direct outcomes in separate groups. A tempting speed proxy failed its held-out screen. One protected miss vetoed an otherwise accurate predictor. Supported rules only prioritize new development work.

**Implementation** — [`IntakeAgent.prepare`](../../../src/librsi/intake/agent.py#L134), [`Objective.interpret`](../../../src/librsi/objectives.py#L183), [`study`](../../../src/librsi/intermediate.py#L403), [`Reading.inputs`](../../../src/librsi/intermediate.py#L134), [`_label`](../../../src/librsi/intermediate.py#L280), [`_infer`](../../../src/librsi/intermediate.py#L381), [`Report.prioritize`](../../../src/librsi/intermediate.py#L242)

**Assertions** — [`test_broad_goal_becomes_measured_native_request_and_survives_restart`](../../../tests/test_goal_intake.py#L106), [`test_model_cannot_invent_metrics_or_weaken_host_floor`](../../../tests/test_goal_intake.py#L169), [`test_objectives_keep_primary_directions_absolute_constraints_and_valid_values`](../../../tests/test_autonomous.py#L190), [`test_intake_goal_infers_one_threshold_then_only_reorders_fresh_development`](../../../tests/test_audit_intermediate.py#L232), [`test_fast_responses_overfit_then_fail_without_selecting_another_rule_on_holdout`](../../../tests/test_audit_intermediate.py#L282), [`test_one_urgent_miss_vetoes_a_predictor_with_good_aggregate_skill`](../../../tests/test_audit_intermediate.py#L319), [`test_cross_stage_overlap_is_rejected_before_direct_labels_are_read`](../../../tests/test_audit_intermediate.py#L357), [`test_repeated_variants_in_two_groups_cannot_manufacture_predictive_confidence`](../../../tests/test_audit_intermediate.py#L337), [`test_incomplete_goal_evidence_cannot_be_dropped_from_the_screen`](../../../tests/test_audit_intermediate.py#L473)

[Cited functions](graph.html#EVA-002) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 6 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 9 cited functions

[Historical records](graph.html#EVA-002) · 3 of 9 checks recorded · 0 with matching files

### EVA-003

**covered** · Earlier register verified · Evidence class S

Develop candidate metrics and evaluation procedures. Discriminate useful, misleading and overfit proxies on separate cases

The evaluator fits individual and joint signal weights on development references, removes a renamed duplicate and screens alternatives on validation cases. The tests check the selected predictor, fitting charges and rejection when its held-out relationship reverses.

**Implementation** — [`develop_evaluator`](../../../src/librsi/evaluators.py#L355), [`_fit`](../../../src/librsi/evaluators.py#L317), [`Proxy.predict`](../../../src/librsi/evaluators.py#L75)

**Assertions** — [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58), [`test_failed_qualification_keeps_incumbent_and_does_not_rerank`](../../../tests/test_evaluators.py#L94)

[Cited functions](graph.html#EVA-003) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#EVA-003) · 2 of 2 checks recorded · 0 with matching files

### EVA-004

**covered** · Earlier register verified · Evidence class S

Identify measurable proxies for difficult objectives. Discriminate useful, misleading and overfit proxies on separate cases

The proxy search identifies an observable predictor of a separately supplied outcome. Tests exclude the misleading length signal and show that a development winner scoring worse on direct measurements leaves the baseline active.

**Implementation** — [`develop_evaluator`](../../../src/librsi/evaluators.py#L355), [`evaluate_proxy`](../../../src/librsi/evaluators.py#L155), [`CalibratedEvaluator.development`](../../../src/librsi/autonomous/calibration.py#L115)

**Assertions** — [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58), [`test_direct_measurements_reject_proxy_winner_and_replay_without_calls`](../../../tests/test_calibrated_evaluation.py#L60)

[Cited functions](graph.html#EVA-004) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 2 cited functions

[Historical records](graph.html#EVA-004) · 2 of 2 checks recorded · 0 with matching files

### EVA-005

**covered** · Earlier register verified · Evidence class S

Evaluate whether proposed proxies predict desired outcomes. Discriminate useful, misleading and overfit proxies on separate cases

On separate qualification families, the useful predictor reaches unit predictive skill and the incumbent has negative skill. Reversing the held-out signal makes the same frozen challenger fail, as does high uncertainty from too few families.

**Implementation** — [`evaluate_proxy`](../../../src/librsi/evaluators.py#L155), [`develop_evaluator`](../../../src/librsi/evaluators.py#L355)

**Assertions** — [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58), [`test_failed_qualification_keeps_incumbent_and_does_not_rerank`](../../../tests/test_evaluators.py#L94)

[Cited functions](graph.html#EVA-005) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#EVA-005) · 2 of 2 checks recorded · 0 with matching files

### EVA-006

**covered** · Earlier register verified · Evidence class S

Generate counterexamples and investigate metric exploitation. Discriminate useful, misleading and overfit proxies on separate cases

The nuisance check changes one signal between its extremes with the reference outcome fixed. Tests find both a reference error and a nuisance exploit on the length proxy, no counterexamples on its replacement and an error when the declared nuisance signal is missing.

**Implementation** — [`evaluate_proxy`](../../../src/librsi/evaluators.py#L155), [`Counterexample`](../../../src/librsi/evaluators.py#L135)

**Assertions** — [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58), [`test_external_review_and_preconditions`](../../../tests/test_evaluators.py#L155)

[Cited functions](graph.html#EVA-006) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#EVA-006) · 2 of 2 checks recorded · 0 with matching files

### EVA-007

**covered** · Earlier register verified · Evidence class S

Compare independent evaluators against externally established references. Discriminate useful, misleading and overfit proxies on separate cases

The incumbent and frozen challenger predict the same host-supplied external labels. Tests check 32 independent family contrasts, opposite error directions after a reference reversal and retention of the incumbent on failure.

**Implementation** — [`ReferenceCase`](../../../src/librsi/evaluators.py#L32), [`develop_evaluator`](../../../src/librsi/evaluators.py#L355), [`evaluate_proxy`](../../../src/librsi/evaluators.py#L155)

**Assertions** — [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58), [`test_failed_qualification_keeps_incumbent_and_does_not_rerank`](../../../tests/test_evaluators.py#L94)

[Cited functions](graph.html#EVA-007) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#EVA-007) · 2 of 2 checks recorded · 0 with matching files

### EVA-008

**covered** · Earlier register verified · Evidence class S

Measure evaluator calibration, reliability and disagreement. Discriminate useful, misleading and overfit proxies on separate cases

The quality report measures calibration by prediction bin, squared-error skill, absolute error and threshold disagreement. Tests contrast complete disagreement with zero disagreement, leave skill undefined for a constant reference and reject an underpowered apparent improvement.

**Implementation** — [`EvaluatorQuality`](../../../src/librsi/evaluators.py#L144), [`evaluate_proxy`](../../../src/librsi/evaluators.py#L155), [`develop_evaluator`](../../../src/librsi/evaluators.py#L355)

**Assertions** — [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58), [`test_failed_qualification_keeps_incumbent_and_does_not_rerank`](../../../tests/test_evaluators.py#L94), [`test_external_review_and_preconditions`](../../../tests/test_evaluators.py#L155)

[Cited functions](graph.html#EVA-008) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#EVA-008) · 3 of 3 checks recorded · 0 with matching files

### EVA-009

**covered** · Earlier register verified · Evidence class S

Support autonomous improvement and replacement of evaluators. Discriminate useful, misleading and overfit proxies on separate cases

A qualifying replacement becomes the active development predictor. Tests show that a strong incumbent prevents a needless final look, a failed challenger leaves the incumbent in place and a proposed target still faces direct qualification. A versioned external fit can propose a target that direct qualification rejects. Substituting another solver or an incomplete validation cohort now blocks binding.

**Implementation** — [`develop_evaluator`](../../../src/librsi/evaluators.py#L355), [`EvaluatorResult.active`](../../../src/librsi/evaluators.py#L260), [`CalibratedEvaluator.development`](../../../src/librsi/autonomous/calibration.py#L115), [`EvaluatorResult._require_plan`](../../../src/librsi/evaluators.py#L235), [`CalibratedEvaluator`](../../../src/librsi/autonomous/calibration.py#L18)

**Assertions** — [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58), [`test_failed_qualification_keeps_incumbent_and_does_not_rerank`](../../../tests/test_evaluators.py#L94), [`test_no_valid_challenger_skips_qualification`](../../../tests/test_evaluators.py#L106), [`test_direct_measurements_reject_proxy_winner_and_replay_without_calls`](../../../tests/test_calibrated_evaluation.py#L60), [`test_versioned_fitted_proxy_guides_development_only`](../../../tests/test_fitter_and_replication.py#L33), [`test_fitter_binding_rejects_stale_exposures_and_substituted_solver`](../../../tests/test_fitter_and_replication.py#L63)

[Cited functions](graph.html#EVA-009) · 2 on candidate · 1 on earlier wheels only · 2 in archives only · 1 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 1 passed · 1 of 6 cited functions

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 6 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 6 cited functions

[Historical records](graph.html#EVA-009) · 4 of 6 checks recorded · 0 with matching files

### EVA-010

**covered** · Earlier register verified · Evidence class S

Maintain separate development, validation and final qualification evidence. Discriminate useful, misleading and overfit proxies on separate cases

The calibration ledger reserves development, validation and qualification cohorts before fitting and records each exposure. Tests reconstruct the three stages, reject overlapping families before any charge and reject target cases that repeat calibration inputs under different names. Private GEPA examples enter the development reservation without increasing the number of scored cases. A failed reflection keeps its reservation on reopen. Tests check overlap across stages, runs, groups and calibration references.

**Implementation** — [`develop_evaluator`](../../../src/librsi/evaluators.py#L355), [`EvidenceLedger.reserve`](../../../src/librsi/experimental/evidence.py#L73), [`CalibratedEvaluator.validate_monitor`](../../../src/librsi/autonomous/calibration.py#L96), [`GEPAProposer._binding`](../../../src/librsi/reasoning/dspy/optimization.py#L331), [`_gepa_inputs`](../../../src/librsi/autonomous/client.py#L34), [`Request.development_evidence`](../../../src/librsi/autonomous/contracts.py#L228), [`Request.gepa_payloads`](../../../src/librsi/autonomous/contracts.py#L243), [`_fingerprints`](../../../src/librsi/autonomous/journal.py#L737), [`prepare`](../../../src/librsi/tuning/study.py#L425)

**Assertions** — [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58), [`test_inadequate_information_or_overlap_rejects_before_fit`](../../../tests/test_evaluators.py#L137), [`test_calibration_disjoint_from_all_cases_and_families_before_calls`](../../../tests/test_calibrated_evaluation.py#L133), [`test_reflection_overlap_stops_before_dispatch`](../../../tests/test_gepa_evidence.py#L92), [`test_tagged_private_examples_cannot_cross_runs_in_either_direction`](../../../tests/test_gepa_evidence.py#L122), [`test_failed_reflection_keeps_its_reservations_across_reopen`](../../../tests/test_gepa_evidence.py#L168), [`test_undeclared_groups_and_calibration_references_are_not_private_training`](../../../tests/test_gepa_evidence.py#L192), [`test_gepa_inputs_are_frozen_reserved_and_replayed_without_more_calls`](../../../tests/test_gepa_evidence.py#L208), [`test_private_cases_and_protected_groups_stay_disjoint_across_runs`](../../../tests/test_gepa_evidence.py#L246)

[Cited functions](graph.html#EVA-010) · 1 on candidate · 2 on earlier wheels only · 2 in archives only · 4 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 2 passed · 2 of 9 cited functions

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 9 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 9 cited functions

[Historical records](graph.html#EVA-010) · 3 of 9 checks recorded · 0 with matching files

### EVA-011

**covered** · Earlier register verified · Evidence class S

Support objective decomposition and multi-objective tradeoffs. Discriminate useful, misleading and overfit proxies on separate cases

Combined requests resolve into typed objective and constraint criteria. Tests preserve two nondominated alternatives without a priority order, select different candidates when priorities change and restore the baseline when verification fails a guardrail. Callable and operation investigations now apply the same equal-group means before and after freezing a candidate. An absolute constraint still excludes a single bad case. For supplied request counts, a per-request regression can now block a group-level win. Counts do not supply independent evidence. A first-difference reward preserves the priority of a higher-ranked component even for adjacent large counts. A separate routing check withholds a qualified policy after an adverse change of mix. One-use projections in a controlled case changed from +49 on qualification to −49 on a fresh comparison. Repricing the final review retains all controls and existing holds. The serving check charges the prior and later work together. A deterministic lookup charge changes the sign between individual and batched resolution. Out-of-range orders can lose to a fixed control despite gains against the incumbent. With explicit measurement retention, an offline consumer can replay held and accepted results, including fractional charges and all direct controls. Rounded means can be equal above 2^53 while paired observations preserve an exact gain of 15. Every applied raw setting uses the same typed identity as its count in the report. Six checks previously executed the challenger on fallback calls and falsely approved the change. The independent pilot distinguishes a correct result against scanning from value against stronger direct alternatives. Including final host work alone reversed the Python 3.12 margin against the ordinary scan. The live cost check prices planning and execution separately from any approval wait. A zero lower margin withholds advice, including a smaller loss rounded to an apparent tie. An impact review and later checks charge the pilot once, count only additional elapsed time and preserve the exact amount of a small fee alongside setup above 2**53. The local answer check now preserves dictionary iteration order and the sign of zero through duplicate capture, training, independent verification and follow-up. A changed sign in an announced default is an override. Private indexed records now preserve integer and text keys separately on replay, retain the old text-only input commitments and reject coercion at the operation boundary. External operations can bind a local deployment version getter. A change blocks queued work, scoring, checked advice and replay of the older trial. Removing the getter cannot inherit the guarded plan.

**Implementation** — [`Goal`](../../../src/librsi/sessions/metrics.py#L199), [`LearningPolicy`](../../../src/librsi/facade/learning_records.py#L109), [`Objective.compare`](../../../src/librsi/objectives.py#L276), [`Survey.secondary_regresses`](../../../src/librsi/autonomous/qualification.py#L70), [`Development`](../../../src/librsi/autonomous/ranking.py#L19), [`ordinal`](../../../src/librsi/autonomous/ranking.py#L85), [`Objective._rank`](../../../src/librsi/objectives.py#L209), [`Objective._request_mix`](../../../src/librsi/objectives.py#L242), [`Development.regresses`](../../../src/librsi/autonomous/ranking.py#L46), [`Trial.choice_for`](../../../src/librsi/tuning/study.py#L383), [`reprice_impact`](../../../src/librsi/autonomous/scenario.py#L288), [`_Measurement.observe`](../../../src/librsi/tuning/followup.py#L318), [`_comparisons`](../../../src/librsi/autonomous/impact.py#L272), [`verify_followup`](../../../src/librsi/tuning/_follow_verify.py#L375), [`_Measurement.advice`](../../../src/librsi/tuning/followup.py#L265), [`costs`](../../../docs/implementation/audit/routing/review_serving.py#L261), [`follow`](../../../docs/implementation/audit/routing/review_serving.py#L390), [`account_followup`](../../../src/librsi/tuning/accounting.py#L92), [`FollowUp.account`](../../../src/librsi/tuning/followup.py#L171), [`_project`](../../../src/librsi/autonomous/scenario.py#L155), [`compare`](../../../docs/implementation/audit/routing/price_consumer.py#L33), [`_rates`](../../../src/librsi/tuning/_follow_plan.py#L128), [`_policy`](../../../src/librsi/tuning/_follow_verify.py#L70), [`_invoice`](../../../src/librsi/autonomous/scenario.py#L52), [`_same`](../../../src/librsi/tuning/study.py#L77), [`_Calls._admit`](../../../src/librsi/tuning/_collection.py#L68), [`_canonical`](../../../src/librsi/tuning/_cases.py#L114), [`_record_key`](../../../src/librsi/tuning/_cases.py#L82), [`_snapshot`](../../../src/librsi/tuning/capturing.py#L37), [`prepare_operation`](../../../src/librsi/tuning/operation.py#L114), [`_Attempt.check`](../../../src/librsi/tuning/study.py#L261)

**Assertions** — [`test_combined_goals_share_an_executable_contract`](../../../tests/test_goal_contracts.py#L329), [`test_pareto_preserves_tradeoffs_and_verification_checks_guardrails`](../../../tests/test_learning_objectives.py#L98), [`test_direct_constraints_validation_and_monitoring`](../../../tests/test_calibrated_evaluation.py#L99), [`test_finalist_weights_independent_groups_even_when_large_group_favors_wrong_arm`](../../../tests/test_development_ranking.py#L34), [`test_exact_order_never_converts_hard_violations_to_eligibility`](../../../tests/test_development_ranking.py#L189), [`test_repeated_traffic_vetoes_an_apparent_win_without_inflating_groups`](../../../tests/test_request_mix.py#L16), [`test_final_impact_panel_can_refuse_a_profitable_group_projection`](../../../tests/test_request_mix.py#L122), [`test_exact_counts_reject_secondary_loss_masked_by_rounded_absolute_means`](../../../tests/test_request_mix.py#L173), [`test_reward_uses_first_changed_component_and_exact_mixed_endpoints`](../../../tests/test_search_counts.py#L47), [`test_changed_traffic_vetoes_qualified_route_and_default_is_preserved`](../../../tests/test_tuning_routing.py#L96), [`test_short_horizon_reverses_the_verification_projection_without_another_call`](../../../tests/test_impact_scenarios.py#L24), [`test_inclusive_host_time_and_advice_cost_apply_once_to_every_panel`](../../../tests/test_impact_scenarios.py#L92), [`test_original_vetoes_survive_improving_prices`](../../../tests/test_impact_scenarios.py#L123), [`test_paid_followup_binds_every_group_and_both_bills_without_adopting`](../../../tests/test_tuning_followup.py#L49), [`test_elapsed_objective_charges_real_lookup_at_its_independent_group_size`](../../../tests/test_tuning_followup.py#L106), [`test_routed_comparison_charges_fallback_and_loses_to_direct_on_long_orders`](../../../tests/test_tuning_followup.py#L484), [`test_verify_paid_followup_json_offline_with_separate_root`](../../../tests/test_tuning_follow_verify.py#L82), [`test_reprice_unpriced_source_and_replay_hold_including_fractional_debits`](../../../tests/test_tuning_follow_verify.py#L135), [`test_rejects_changed_report_even_with_recomputed_hashes`](../../../tests/test_tuning_follow_verify.py#L246), [`test_equal_rounded_large_means_preserve_exact_matched_gain`](../../../tests/test_tuning_follow_verify.py#L108), [`test_fallback_and_active_setting_keep_distinct_types_on_the_measured_path`](../../../tests/test_tuning_followup.py#L584), [`test_same_answers_less_overhead_and_no_complete_win_against_direct_controls`](../../../tests/test_audit_review_serving.py#L8), [`test_paid_groups_loss_and_exact_fraction_survive_the_reconstruction`](../../../tests/test_audit_review_serving.py#L50), [`test_automatic_clock_prices_planning_and_first_execution_without_approval_wait`](../../../tests/test_tuning_accounting.py#L50), [`test_extra_per_request_cost_recomputes_repayment_and_blocks_the_batch`](../../../tests/test_tuning_accounting.py#L116), [`test_precise_ledger_and_clock_disallow_a_positive_rounded_tie`](../../../tests/test_tuning_accounting.py#L154), [`test_full_clock_alone_erases_one_gain_without_changing_an_overall_hold`](../../../tests/test_audit_price_consumer.py#L19), [`test_rehashed_price_cannot_hide_double_charging_or_changing_the_interval`](../../../tests/test_audit_price_consumer.py#L44), [`test_impact_can_hold_on_pilot_cost_and_cannot_be_repriced_into_approval`](../../../tests/test_tuning_pilot_charges.py#L93), [`test_followup_after_priced_verification_never_charges_pilot_or_setup_twice`](../../../tests/test_tuning_pilot_charges.py#L121), [`test_inclusive_host_time_covers_both_ledger_intervals_only_once`](../../../tests/test_tuning_pilot_charges.py#L138), [`test_exact_cost_survives_a_displayed_tie_above_two_to_the_53`](../../../tests/test_tuning_pilot_charges.py#L167), [`test_cheaper_method_must_preserve_invoices_in_every_panel`](../../../tests/test_tuning_answer_fidelity.py#L41), [`test_duplicate_answers_with_observable_variation_close_the_window`](../../../tests/test_tuning_answer_fidelity.py#L79), [`test_explicit_negative_zero_change_is_not_the_default_fee`](../../../tests/test_tuning_answer_fidelity.py#L99), [`test_indexed_answers_survive_capture_qualification_and_private_replay`](../../../tests/test_tuning_local_records.py#L24), [`test_input_exposure_ignores_order_preserving_preexisting_text_commitments`](../../../tests/test_tuning_local_records.py#L71), [`test_no_implicit_key_coercion_on_capture_or_native_cases`](../../../tests/test_tuning_local_records.py#L88), [`test_equivalent_numeric_keys_are_wrong_answers_and_cannot_cross_json`](../../../tests/test_tuning_local_records.py#L97), [`test_changed_deployment_blocks_queued_work_and_checked_advice`](../../../tests/test_tuning_operation_revision.py#L94), [`test_invalid_or_unavailable_local_version_never_invokes_operation`](../../../tests/test_tuning_operation_revision.py#L144), [`test_drift_in_flight_discards_output_before_scoring_and_stops_dispatch`](../../../tests/test_tuning_operation_revision.py#L163), [`test_durable_replay_cannot_weaken_or_replace_the_guard`](../../../tests/test_tuning_operation_revision.py#L201)

[Cited functions](graph.html#EVA-011) · 0 on candidate · 23 on earlier wheels only · 3 in archives only · 17 unobserved

[Installed cases](evidence/ranking-c5d2660.json) · c5d2660 · 10 passed · 5 of 43 cited functions

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 2 passed · 2 of 43 cited functions

[Installed cases](evidence/installed-bab6fae.json) · bab6fae · 10 passed · 8 of 43 cited functions

[Installed cases](evidence/installed-3239f26.json) · 3239f26 · 5 passed · 5 of 43 cited functions

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 3 passed · 3 of 43 cited functions

[Historical records](graph.html#EVA-011) · 3 of 43 checks recorded · 0 with matching files

### EVA-012

**covered** · Earlier register verified · Evidence class S

Preserve user objectives and protected criteria during recursive optimization. Discriminate useful, misleading and overfit proxies on separate cases

Recursive selector trials retain the original objective and receive no gain for secondary losses or infeasible points. Tests check zero candidate and baseline utility under protected regression, charge failed trials and require direct values on protected proxy axes. As a complementary local check, a setting that violates the supplied application contract can be rejected even if it would win on measured work. Later incorrect answers or a failing direct method block a favorable serving comparison. Project checks are paid without increasing the number of independent observations. The verifier checks adverse panels and the original comparison family even after an internal hash has been recomputed. Reject billing the same direct function twice, including when one registration supplies default settings explicitly. Looking up the same setting through an advisory path remains a valid comparison. Inclusive repricing cannot restore held advice or deduct past expenditure. Typed identities now distinguish opposing transfer findings and request mix decisions even for False and zero. Interrupted rankings use the original paid observations and suppress an invalid selector update. Direct input preparation and automatic capture now protect all requests in the declared project test families throughout the measurement stages. An explicit label cannot disguise a match. Changing the grouping argument invalidates replay even when the original inputs yield the same labels. A participant cannot confirm a sibling pilot’s exposed requests or groups. Each target also reserves sibling input and group identities for future ordinary runs. The original host window and a later process reopening one trial enforce the same exclusions. Local replay checks every reserved ID, payload and family including explicitly protected development inputs and fails closed on invalid protection flags. A reordered reference also vetoes paid pilot selection. A revised scorer identifier blocks authorization from the earlier comparison rule. The external operation checks the host revision on both sides of dispatch. Cancellation prevents later reads. Pilot admission uses cancellation-only checks inside trial gates and journal writes.

**Implementation** — [`_selector`](../../../src/librsi/autonomous/engine.py#L48), [`Survey.selector_scores`](../../../src/librsi/autonomous/qualification.py#L89), [`govern`](../../../src/librsi/autonomous/qualification.py#L216), [`EvaluatorResult.measure`](../../../src/librsi/evaluators.py#L267), [`_Measurement.run`](../../../src/librsi/tuning/followup.py#L358), [`_verify`](../../../src/librsi/tuning/_follow_verify.py#L310), [`_direct_key`](../../../src/librsi/tuning/_follow_plan.py#L204), [`account_followup`](../../../src/librsi/tuning/accounting.py#L92), [`FollowUp.account`](../../../src/librsi/tuning/followup.py#L171), [`_check_verification`](../../../src/librsi/autonomous/engine.py#L447), [`_recover_mix`](../../../src/librsi/autonomous/engine.py#L407), [`Survey.evaluate_stage`](../../../src/librsi/autonomous/qualification.py#L114), [`Development.score`](../../../src/librsi/autonomous/ranking.py#L32), [`RSI.improve`](../../../src/librsi/autonomous/client.py#L253), [`grouped`](../../../src/librsi/tuning/_cases.py#L201), [`freeze_calls`](../../../src/librsi/tuning/_cases.py#L284), [`_protect`](../../../src/librsi/tuning/_pilot_plan.py#L158), [`fresh_panel`](../../../src/librsi/tuning/_pilot_journal.py#L248), [`_Source.verify`](../../../src/librsi/tuning/_follow_journal.py#L41), [`check_reserved`](../../../src/librsi/autonomous/journal.py#L771), [`reserve`](../../../src/librsi/autonomous/journal.py#L779), [`prepare`](../../../src/librsi/tuning/study.py#L425), [`PilotStudy._dispatch`](../../../src/librsi/tuning/pilot.py#L153), [`_Attempt.check_cancelled`](../../../src/librsi/tuning/study.py#L256)

**Assertions** — [`test_secondary_loss_never_earns_recursive_or_transfer_credit`](../../../tests/test_exchange_lifecycle.py#L426), [`test_feasibility_comes_before_cost_adjusted_gain_and_failed_work_is_charged`](../../../tests/test_recursive_optimization.py#L173), [`test_protected_metrics_cannot_be_proxy_qualified_or_silently_redefined`](../../../tests/test_evaluators.py#L114), [`test_control_specific_contract_is_paid_per_candidate_and_can_veto`](../../../tests/test_tuning_preflight.py#L55), [`test_followup_correctness_blocks_a_cheaper_method_on_later_data`](../../../tests/test_tuning_followup.py#L141), [`test_fresh_direct_control_can_refuse_a_strong_setting_after_prior_verification`](../../../tests/test_tuning_followup.py#L340), [`test_regressions_are_charged_but_never_add_to_the_sample_size`](../../../tests/test_tuning_followup.py#L371), [`test_named_route_replays_both_served_branches_and_adverse_direct_comparison`](../../../tests/test_tuning_follow_verify.py#L170), [`test_rejects_resealed_followup_that_conflicts_with_source_or_panel_design`](../../../tests/test_tuning_follow_verify.py#L281), [`test_one_direct_path_cannot_be_billed_twice_as_callback_and_as_setting`](../../../tests/test_tuning_followup.py#L698), [`test_cannot_register_the_incumbent_twice_in_the_original_pricing`](../../../tests/test_tuning_followup.py#L729), [`test_direct_function_with_implicit_defaults_duplicates_a_raw_control_only_at_those_defaults`](../../../tests/test_tuning_followup.py#L763), [`test_pricing_a_hold_cannot_erase_reasons_or_change_the_frozen_comparisons`](../../../tests/test_tuning_accounting.py#L138), [`test_archived_comparison_rejects_incomplete_clocks_or_invalid_prices`](../../../tests/test_tuning_accounting.py#L177), [`test_validation_of_noisy_integer_winner_does_not_cover_steady_boolean`](../../../tests/test_autonomous_config_identity.py#L113), [`test_transfer_and_rejection_history_separate_typed_choices`](../../../tests/test_autonomous_config_identity.py#L150), [`test_frequency_veto_and_recovery_use_paid_typed_measurements`](../../../tests/test_autonomous_config_identity.py#L190), [`test_capture_keeps_project_families_out_of_each_split`](../../../tests/test_tuning_project_families.py#L63), [`test_pilot_and_later_panels_cannot_reuse_related_project_checks`](../../../tests/test_tuning_project_families.py#L82), [`test_explicit_grouping_applies_to_keywords_defaults_and_caller_labels`](../../../tests/test_tuning_project_families.py#L118), [`test_default_argument_and_textual_alias_share_a_project_family`](../../../tests/test_tuning_project_families.py#L141), [`test_matching_labels_dont_make_two_grouping_rules_interchangeable`](../../../tests/test_tuning_project_families.py#L158), [`test_sibling_requests_and_groups_never_become_confirmation`](../../../tests/test_tuning_pilot_family.py#L92), [`test_unselected_sibling_reservations_survive_a_new_native_id`](../../../tests/test_tuning_pilot_family.py#L112), [`test_early_abort_still_protects_the_whole_registered_family`](../../../tests/test_tuning_pilot_family.py#L122), [`test_missing_peer_reservation_after_planning_stops_dispatch`](../../../tests/test_tuning_pilot_family.py#L137), [`test_other_method_default_cannot_return_disguised_as_a_new_input`](../../../tests/test_tuning_pilot_family.py#L151), [`test_deleted_claim_cannot_silently_erase_the_attached_history`](../../../tests/test_tuning_pilot_family.py#L191), [`test_low_parameter_limit_new_and_reused_fingerprints`](../../../tests/test_batched_reservations.py#L78), [`test_late_overlap_restores_all_pages_and_keeps_independent_parent_work`](../../../tests/test_batched_reservations.py#L96), [`test_explicit_development_protection_and_missing_last_group_are_observed`](../../../tests/test_batched_reservations.py#L115), [`test_invalid_protection_is_not_a_valid_receipt`](../../../tests/test_batched_reservations.py#L146), [`test_legacy_comparisons_cannot_authorize_a_new_run`](../../../tests/test_tuning_answer_fidelity.py#L124), [`test_pilot_cannot_turn_a_swapped_header_into_an_opportunity`](../../../tests/test_tuning_answer_fidelity.py#L154), [`test_drift_in_flight_discards_output_before_scoring_and_stops_dispatch`](../../../tests/test_tuning_operation_revision.py#L163), [`test_cancellation_prevents_later_version_reads_and_dispatch`](../../../tests/test_tuning_operation_revision.py#L182), [`test_local_reads_outside_pilot_gates_ledger_locks_and_data_transactions`](../../../tests/test_tuning_operation_revision.py#L219)

[Cited functions](graph.html#EVA-012) · 0 on candidate · 7 on earlier wheels only · 3 in archives only · 27 unobserved

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 2 passed · 1 of 37 cited functions

[Installed cases](evidence/installed-3239f26.json) · 3239f26 · 5 passed · 2 of 37 cited functions

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 37 cited functions

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 3 passed · 3 of 37 cited functions

[Historical records](graph.html#EVA-012) · 3 of 37 checks recorded · 0 with matching files

### EVA-013

**covered** · Earlier register verified · Evidence class S

Detect changes to evaluation criteria that would artificially improve reported performance. Discriminate useful, misleading and overfit proxies on separate cases

The development seal binds the plan and incumbent to the calibration references. Tests reject reversing the objective on a qualified report in both measurement and evaluator construction, reject changed scorer identity and require matching registered references for legacy replay.

**Implementation** — [`EvaluatorResult._require_plan`](../../../src/librsi/evaluators.py#L235), [`CalibratedEvaluator.__post_init__`](../../../src/librsi/autonomous/calibration.py#L32), [`_restore_report`](../../../src/librsi/sessions/studies.py#L432), [`bind`](../../../src/librsi/autonomous/journal.py#L46)

**Assertions** — [`test_qualified_evaluator_cannot_be_rebound_to_a_changed_plan`](../../../tests/test_audit_lifecycle.py#L118), [`test_legacy_evaluator_requires_the_registered_reference_rows`](../../../tests/test_audit_lifecycle.py#L128), [`test_protected_metrics_cannot_be_proxy_qualified_or_silently_redefined`](../../../tests/test_evaluators.py#L114), [`test_direct_measurements_reject_proxy_winner_and_replay_without_calls`](../../../tests/test_calibrated_evaluation.py#L60)

[Cited functions](graph.html#EVA-013) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 4 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#EVA-013) · 2 of 4 checks recorded · 0 with matching files

### EVA-014

**covered** · Earlier register verified · Evidence class S

Establish independent qualification procedures for new evaluation methods. Discriminate useful, misleading and overfit proxies on separate cases

One preselected challenger and its incumbent reach a separate family-level qualification comparison. Tests reject missing or substituted seals, check the lower Hoeffding bound against the declared threshold and prevent another choice after a failed final comparison.

**Implementation** — [`develop_evaluator`](../../../src/librsi/evaluators.py#L355), [`EvidenceLedger.seal`](../../../src/librsi/experimental/evidence.py#L132), [`CalibratedEvaluator.__post_init__`](../../../src/librsi/autonomous/calibration.py#L32)

**Assertions** — [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58), [`test_failed_qualification_keeps_incumbent_and_does_not_rerank`](../../../tests/test_evaluators.py#L94), [`test_calibration_requires_qualified_report_and_original_seals`](../../../tests/test_calibrated_evaluation.py#L178), [`test_calibration_disjoint_from_all_cases_and_families_before_calls`](../../../tests/test_calibrated_evaluation.py#L133)

[Cited functions](graph.html#EVA-014) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 4 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#EVA-014) · 4 of 4 checks recorded · 0 with matching files

## B4 · Experimental controls

### EXP-001

**covered** · Earlier register verified · Evidence class S

Integrate existing matched-comparison development into standard workflows. Test statistical coverage assumptions, invalid evidence and review disagreements

The adaptive loop constructs a common-cohort risk policy and the host supplies matched case assignments. An opted-in procedure passes adoption and restart. Selection tests replay matched gains, omit incomplete pairs and withhold approval on conflicting reviews.

**Implementation** — [`AdaptiveLoop.learn`](../../../src/librsi/facade/learning.py#L167), [`LearningHost.compare`](../../../src/librsi/facade/learning_host.py#L307), [`ComparativeSelectionPolicy.select`](../../../src/librsi/comparison/policy.py#L481), [`paired_intervals`](../../../src/librsi/comparison/paired.py#L149)

**Assertions** — [`test_registered_expression_competes_with_host_code_and_survives_adoption`](../../../tests/test_procedures.py#L151), [`test_constant_gain_preserves_matching_and_replays`](../../../tests/test_paired_comparison.py#L136), [`test_only_complete_pairs_contribute_even_with_one_invalid_arm`](../../../tests/test_paired_comparison.py#L186), [`test_disagreement_never_qualifies_for_reviewed_selection_or_renewal`](../../../tests/test_review_agreement.py#L55)

[Cited functions](graph.html#EXP-001) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#EXP-001) · 4 of 4 checks recorded · 0 with matching files

### EXP-002

**covered** · Earlier register verified · Evidence class S

Implement statistical power and sample-size estimation. Test statistical coverage assumptions, invalid evidence and review disagreements

The paired Student calculation uses a noncentral distribution and adjusts for candidates and planned looks. Tests check null power, a small-sample tail, the first integer attaining 80% power and rejection when the cap cannot reach it.

**Implementation** — [`paired_power`](../../../src/librsi/experimental/statistics.py#L87), [`sample_size`](../../../src/librsi/experimental/statistics.py#L108), [`PairedDesign.adjusted_alpha`](../../../src/librsi/comparison/records.py#L136)

**Assertions** — [`test_signed_differences_power_and_smallest_sample`](../../../tests/test_experimental.py#L96)

[Cited functions](graph.html#EXP-002) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 1 cited functions

[Historical records](graph.html#EXP-002) · 1 of 1 checks recorded · 1 with matching files

### EXP-003

**covered** · Earlier register verified · Evidence class S

Support sequential experimentation and valid early stopping. Test statistical coverage assumptions, invalid evidence and review disagreements

Scheduled Hoeffding intervals spend error across candidates and looks. Tests distinguish early success, futility and final uncertainty, replay an interim checkpoint and reject further observations after stopping. Exact fair-sign tail sums check the family error bound under independent sampling.

**Implementation** — [`SequentialStudy.observe`](../../../src/librsi/experimental/statistics.py#L201), [`SequentialStudy.from_dict`](../../../src/librsi/experimental/statistics.py#L255), [`paired_effect`](../../../src/librsi/experimental/statistics.py#L39)

**Assertions** — [`test_sequential_interim_spending_checkpoint_and_terminal_stop`](../../../tests/test_experimental.py#L139), [`test_invalid_sequential_schedule`](../../../tests/test_experimental.py#L169), [`test_bounded_intervals_control_error_across_looks_under_independent_binary_sampling`](../../../tests/test_audit_controls.py#L264)

[Cited functions](graph.html#EXP-003) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 3 passed · 1 of 3 cited functions

[Historical records](graph.html#EXP-003) · 2 of 3 checks recorded · 2 with matching files

### EXP-004

**covered** · Earlier register verified · Evidence class S

Support Bayesian experimental design. Test statistical coverage assumptions, invalid evidence and review disagreements

The designer normalizes the prior and revises it with binary likelihoods. The pilot moves one hypothesis to 0.9 and the reference moves the other to 1. Impossible observations and a cancelled final callback leave the recorded history empty.

**Implementation** — [`BayesianDesign.__init__`](../../../src/librsi/experimental/design.py#L73), [`BayesianDesign.observe`](../../../src/librsi/experimental/design.py#L132)

**Assertions** — [`test_bayesian_information_cost_chooses_fidelities_and_reallocates`](../../../tests/test_experimental.py#L174), [`test_discovery_preconditions_and_impossible_results`](../../../tests/test_experimental.py#L197), [`test_final_bayesian_probe_cannot_update_the_posterior_after_cancellation`](../../../tests/test_audit_controls.py#L289)

[Cited functions](graph.html#EXP-004) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#EXP-004) · 2 of 3 checks recorded · 0 with matching files

### EXP-005

**covered** · Earlier register verified · Evidence class S

Implement expected-information-gain calculations where applicable. Test statistical coverage assumptions, invalid evidence and review disagreements

Predictive entropy minus expected conditional entropy yields one bit for a perfect binary discriminator and about 0.531 bits for the noisy pilot. The test checks lower remaining information after the pilot and no further choice after certainty.

**Implementation** — [`BayesianDesign.information_gain`](../../../src/librsi/experimental/design.py#L107), [`_entropy`](../../../src/librsi/experimental/design.py#L47)

**Assertions** — [`test_bayesian_information_cost_chooses_fidelities_and_reallocates`](../../../tests/test_experimental.py#L174)

[Cited functions](graph.html#EXP-005) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 1 cited functions

[Historical records](graph.html#EXP-005) · 1 of 1 checks recorded · 0 with matching files

### EXP-006

**covered** · Earlier register verified · Evidence class S

Support multi-fidelity experimentation. Test statistical coverage assumptions, invalid evidence and review disagreements

Each fidelity has a cost, likelihoods and an evidence family. The test selects the inexpensive pilot before the high-fidelity reference, refuses a second probe on the exposed family and charges 11 compute units for the two outcomes. Probe prices are compared in decimal units even when their floating-point quotients tie.

**Implementation** — [`Probe`](../../../src/librsi/experimental/design.py#L23), [`BayesianDesign.choose`](../../../src/librsi/experimental/design.py#L115), [`BayesianDesign.observe`](../../../src/librsi/experimental/design.py#L132)

**Assertions** — [`test_bayesian_information_cost_chooses_fidelities_and_reallocates`](../../../tests/test_experimental.py#L174), [`test_local_allowance_matches_exact_probe_invoices`](../../../tests/test_experiment_integrity.py#L42), [`test_equal_information_prefers_lower_cost_even_when_float_ratios_tie`](../../../tests/test_experiment_integrity.py#L65)

[Cited functions](graph.html#EXP-006) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 2 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#EXP-006) · 1 of 3 checks recorded · 0 with matching files

### EXP-007

**covered** · Earlier register verified · Evidence class S

Develop autonomous selection of discriminating experiments. Test statistical coverage assumptions, invalid evidence and review disagreements

The investigation selects an affordable, informative probe by expected bits per compute unit and reconsiders after each observation. Tests cover insufficient funds, switching probes, exhaustion of useful evidence and a paid cancellation before posterior update. Only dispatched, charged probes consume a family. Concurrent and reentrant calls cannot repeat that spend.

**Implementation** — [`BayesianDesign.choose`](../../../src/librsi/experimental/design.py#L115), [`BayesianDesign.investigate`](../../../src/librsi/experimental/design.py#L156)

**Assertions** — [`test_bayesian_information_cost_chooses_fidelities_and_reallocates`](../../../tests/test_experimental.py#L174), [`test_final_bayesian_probe_cannot_update_the_posterior_after_cancellation`](../../../tests/test_audit_controls.py#L289), [`test_local_allowance_matches_exact_probe_invoices`](../../../tests/test_experiment_integrity.py#L42), [`test_equal_information_prefers_lower_cost_even_when_float_ratios_tie`](../../../tests/test_experiment_integrity.py#L65), [`test_only_dispatched_attempts_consume_a_family_even_on_failure`](../../../tests/test_experiment_integrity.py#L76), [`test_concurrent_and_reentrant_writers_cannot_duplicate_probe_work`](../../../tests/test_experiment_integrity.py#L113)

[Cited functions](graph.html#EXP-007) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 5 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 6 cited functions

[Historical records](graph.html#EXP-007) · 1 of 6 checks recorded · 0 with matching files

### EXP-008

**covered** · Earlier register verified · Evidence class S

Expand component ablation and interaction analysis. Test statistical coverage assumptions, invalid evidence and review disagreements

Paired deletions expose interactions and condition-specific harm even when the mean effect is zero. Tests reject incomplete cells, distinguish exhaustive and unverified minima, and charge 16 evaluations for the lifecycle study without changing the active configuration.

**Implementation** — [`component_plan`](../../../src/librsi/components.py#L60), [`analyze_components`](../../../src/librsi/components.py#L195), [`investigate_components`](../../../src/librsi/lifecycle/components.py#L32)

**Assertions** — [`test_pairing_exposes_offsetting_harm_and_effects_specific_to_conditions`](../../../tests/test_components.py#L36), [`test_nonmonotonic_minima_need_more_than_failed_single_deletions`](../../../tests/test_components.py#L52), [`test_incomplete_or_ambiguous_measurements_fail_closed`](../../../tests/test_components.py#L95), [`test_complete_component_study_preserves_interactions_and_measures_cost_separately`](../../../tests/test_managed_lifecycle.py#L225)

[Cited functions](graph.html#EXP-008) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#EXP-008) · 4 of 4 checks recorded · 0 with matching files

### EXP-009

**covered** · Earlier register verified · Evidence class S

Implement causal hypothesis and intervention representations. Test statistical coverage assumptions, invalid evidence and review disagreements

An intervention binds a hypothesis, frozen controls and a change to declared settings. The test checks the reported intervention digest, matched score direction and rejection of unknown or unchanged settings. Cases, interventions and comparisons are fixed before callbacks can remove an unfavorable comparison.

**Implementation** — [`Intervention.__post_init__`](../../../src/librsi/experimental/design.py#L197), [`Intervention.treatment`](../../../src/librsi/experimental/design.py#L207), [`counterfactual`](../../../src/librsi/experimental/design.py#L294)

**Assertions** — [`test_replicated_counterfactuals_pair_seeds_cluster_repeats_and_detect_environment_drift`](../../../tests/test_experimental.py#L218), [`test_one_executor_cannot_add_a_replica_during_measurement`](../../../tests/test_experiment_integrity.py#L145), [`test_later_executor_cannot_become_an_alias_of_the_first_at_dispatch`](../../../tests/test_experiment_integrity.py#L160), [`test_callbacks_cannot_drop_an_unfavorable_cell_or_change_the_reference_population`](../../../tests/test_experiment_integrity.py#L176)

[Cited functions](graph.html#EXP-009) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 3 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#EXP-009) · 1 of 4 checks recorded · 0 with matching files

### EXP-010

**covered** · Earlier register verified · Evidence class S

Support controlled counterfactual investigations. Test statistical coverage assumptions, invalid evidence and review disagreements

Counterfactual execution uses the same input, environment and seed for each control and treatment and alternates order. Tests check the first four calls, observed signed effects, total evaluations and rejection when the last measurement misses its deadline.

**Implementation** — [`counterfactual`](../../../src/librsi/experimental/design.py#L294), [`paired_effect`](../../../src/librsi/experimental/statistics.py#L39)

**Assertions** — [`test_replicated_counterfactuals_pair_seeds_cluster_repeats_and_detect_environment_drift`](../../../tests/test_experimental.py#L218), [`test_final_counterfactual_measurement_cannot_claim_replication_after_deadline`](../../../tests/test_audit_controls.py#L306)

[Cited functions](graph.html#EXP-010) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#EXP-010) · 1 of 2 checks recorded · 0 with matching files

### EXP-011

**covered** · Earlier register verified · Evidence class S

Track experimental dependencies, repeated measurements and correlated observations. Test statistical coverage assumptions, invalid evidence and review disagreements

Matched observations collapse repeats within a pair and then pairs within an independent cluster. Four measurements produce two independent units with mean gain 2 and the corresponding Student bound. Missing-arm and minimum-cluster checks can withhold a conclusion.

**Implementation** — [`_observations`](../../../src/librsi/comparison/paired.py#L106), [`paired_intervals`](../../../src/librsi/comparison/paired.py#L149), [`counterfactual`](../../../src/librsi/experimental/design.py#L294)

**Assertions** — [`test_repeated_samples_and_related_pairs_do_not_inflate_precision_or_weight`](../../../tests/test_paired_comparison.py#L168), [`test_only_complete_pairs_contribute_even_with_one_invalid_arm`](../../../tests/test_paired_comparison.py#L186), [`test_replicated_counterfactuals_pair_seeds_cluster_repeats_and_detect_environment_drift`](../../../tests/test_experimental.py#L218)

[Cited functions](graph.html#EXP-011) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#EXP-011) · 3 of 3 checks recorded · 0 with matching files

### EXP-012

**covered** · Earlier register verified · Evidence class S

Implement general evidence-family isolation and exposure tracking. Test statistical coverage assumptions, invalid evidence and review disagreements

The registry rejects reused identifiers, payloads and declared families across stages. Tests replay exposure history without payloads, require a frozen scorer and candidates for protected reads, and reject alternate casing of any stored fingerprint even with a recomputed digest.

**Implementation** — [`EvidenceLedger._reserve`](../../../src/librsi/experimental/evidence.py#L105), [`EvidenceLedger.seal`](../../../src/librsi/experimental/evidence.py#L132), [`EvidenceLedger.expose`](../../../src/librsi/experimental/evidence.py#L144), [`EvidenceLedger.from_dict`](../../../src/librsi/experimental/evidence.py#L166)

**Assertions** — [`test_split_families_binding_and_exposures_survive_restart_without_payloads`](../../../tests/test_experimental.py#L33), [`test_split_validation_and_typed_cases`](../../../tests/test_experimental.py#L73), [`test_evidence_resume_rejects_noncanonical_identity_aliases`](../../../tests/test_audit_controls.py#L151)

[Cited functions](graph.html#EXP-012) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#EXP-012) · 2 of 3 checks recorded · 0 with matching files

### EXP-013

**covered** · Earlier register verified · Evidence class S

Account for multiple comparisons and adaptive candidate selection. Test statistical coverage assumptions, invalid evidence and review disagreements

The comparison policy divides alpha across criteria, candidates and looks. Tests reject excess candidates, changed assignments, mid-study roster changes and a replacement for an already sealed candidate. A bounded binary example checks simultaneous error control.

**Implementation** — [`PairedDesign.adjusted_alpha`](../../../src/librsi/comparison/records.py#L136), [`validate_parallel`](../../../src/librsi/comparison/paired.py#L202), [`SequentialStudy.observe`](../../../src/librsi/experimental/statistics.py#L201), [`EvidenceLedger.seal`](../../../src/librsi/experimental/evidence.py#L132)

**Assertions** — [`test_comparisons_and_looks_spend_one_predeclared_error_budget`](../../../tests/test_paired_comparison.py#L218), [`test_sequential_interim_spending_checkpoint_and_terminal_stop`](../../../tests/test_experimental.py#L139), [`test_split_families_binding_and_exposures_survive_restart_without_payloads`](../../../tests/test_experimental.py#L33), [`test_bounded_intervals_control_error_across_looks_under_independent_binary_sampling`](../../../tests/test_audit_controls.py#L264)

[Cited functions](graph.html#EXP-013) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 4 passed · 2 of 4 cited functions

[Historical records](graph.html#EXP-013) · 3 of 4 checks recorded · 0 with matching files

### EXP-014

**covered** · Earlier register verified · Evidence class S

Detect biased or unrepresentative experimental samples. Test statistical coverage assumptions, invalid evidence and review disagreements

Observed strata are compared with a declared target mixture. The test detects the missing large stratum and an unexpected category, checks total variation of 0.5 and rejects an invalid target mixture. Population labels are checked before comparing the normalized weights.

**Implementation** — [`sample_balance`](../../../src/librsi/experimental/design.py#L227)

**Assertions** — [`test_sample_shift_and_missing_strata`](../../../tests/test_experimental.py#L272), [`test_population_comparison_requires_labels_and_normalizes_roundoff`](../../../tests/test_experiment_integrity.py#L250)

[Cited functions](graph.html#EXP-014) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#EXP-014) · 1 of 2 checks recorded · 0 with matching files

### EXP-015

**covered** · Earlier register verified · Evidence class S

Test robustness across environments and operating conditions. Test statistical coverage assumptions, invalid evidence and review disagreements

The robustness decision requires every environment and executor to clear its adjusted lower bound. The test checks an alpha allocation of 0.05 over four comparisons and a loss of robustness when one environment reverses the sign. Aliased executors and post-approval additions cannot establish replication. The equally weighted family mean must genuinely exceed the threshold, even when type conversion would round to a win.

**Implementation** — [`counterfactual`](../../../src/librsi/experimental/design.py#L294), [`paired_effect`](../../../src/librsi/experimental/statistics.py#L39)

**Assertions** — [`test_replicated_counterfactuals_pair_seeds_cluster_repeats_and_detect_environment_drift`](../../../tests/test_experimental.py#L218), [`test_one_executor_cannot_add_a_replica_during_measurement`](../../../tests/test_experiment_integrity.py#L145), [`test_later_executor_cannot_become_an_alias_of_the_first_at_dispatch`](../../../tests/test_experiment_integrity.py#L160), [`test_callbacks_cannot_drop_an_unfavorable_cell_or_change_the_reference_population`](../../../tests/test_experiment_integrity.py#L176), [`test_equal_gain_does_not_clear_the_counterfactual_threshold`](../../../tests/test_experiment_integrity.py#L214), [`test_finite_population_mean_equal_to_the_gate_is_not_a_robust_gain`](../../../tests/test_experiment_integrity.py#L232)

[Cited functions](graph.html#EXP-015) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 5 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 6 cited functions

[Historical records](graph.html#EXP-015) · 1 of 6 checks recorded · 0 with matching files

### EXP-016

**covered** · Earlier register verified · Evidence class S

Support replication of consequential findings through independent execution. Test statistical coverage assumptions, invalid evidence and review disagreements

The host supplies separate executors and the report requires robust effects across them. Tests accept independent runner instances, reject both a repeated function and two references to the same instance method before spending, and prevent an expired final callback from establishing replication. Direct and partial aliases of a single callable cannot count as independent replication. Distinct runners still require host evidence of independence.

**Implementation** — [`counterfactual`](../../../src/librsi/experimental/design.py#L294), [`_executor_key`](../../../src/librsi/experimental/design.py#L273)

**Assertions** — [`test_replicated_counterfactuals_pair_seeds_cluster_repeats_and_detect_environment_drift`](../../../tests/test_experimental.py#L218), [`test_aliases_of_one_bound_executor_do_not_establish_independent_replication`](../../../tests/test_audit_controls.py#L165), [`test_final_counterfactual_measurement_cannot_claim_replication_after_deadline`](../../../tests/test_audit_controls.py#L306), [`test_replication_rejects_transparent_aliases_but_accepts_different_runners`](../../../tests/test_fitter_and_replication.py#L165)

[Cited functions](graph.html#EXP-016) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 3 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#EXP-016) · 1 of 4 checks recorded · 0 with matching files

## B8 · Knowledge transfer

### KNW-001

**covered** · Earlier register verified · Evidence class S

Extend existing knowledge records to cover strategies, algorithms, procedures and optimization histories. Persist discoveries, scope sharing and measure negative transfer

Discovery stores the procedure, kind, run, features, gain and typed source references in a native observation. Tests retrieve strategy history after reopening SQLite, propagate invalidation to an algorithm record and trace a transferred configuration back to its donor.

**Implementation** — [`Discovery.__post_init__`](../../../src/librsi/discovery/records.py#L67), [`DiscoveryLibrary.record`](../../../src/librsi/discovery/library.py#L158), [`run`](../../../src/librsi/autonomous/engine.py#L488)

**Assertions** — [`test_generalize_across_independent_runs_keep_contrary_observations`](../../../tests/test_discovery.py#L35), [`test_transitive_invalidation_and_independent_requalification`](../../../tests/test_discovery.py#L104), [`test_transfer_requires_independent_evidence_and_does_not_install`](../../../tests/test_autonomous.py#L116)

[Cited functions](graph.html#KNW-001) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#KNW-001) · 3 of 3 checks recorded · 0 with matching files

### KNW-002

**covered** · Earlier register verified · Evidence class S

Represent applicability conditions and limitations of discoveries. Persist discoveries, scope sharing and measure negative transfer

Discovery requires the recorded context to satisfy its own requirements and retains named limitations. Tests reject missing features, malformed limitation lists and use under a different evaluator revision before recommending a procedure.

**Implementation** — [`Discovery.__post_init__`](../../../src/librsi/discovery/records.py#L67), [`DiscoveryLibrary._applicable`](../../../src/librsi/discovery/library.py#L217), [`DiscoveryLibrary.replicate`](../../../src/librsi/discovery/library.py#L335)

**Assertions** — [`test_relevance_structure_and_revision_filters`](../../../tests/test_discovery.py#L72), [`test_discovery_rejects_ambiguous_observations`](../../../tests/test_discovery.py#L247), [`test_matched_transfer_charges_each_case_and_suppresses_negative_transfer`](../../../tests/test_discovery.py#L180)

[Cited functions](graph.html#KNW-002) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#KNW-002) · 3 of 3 checks recorded · 0 with matching files

### KNW-003

**covered** · Earlier register verified · Evidence class S

Introduce semantic and structural retrieval of prior investigations. Persist discoveries, scope sharing and measure negative transfer

Retrieval combines text or host-supplied semantic similarity with structural overlap. Tests check the semantic callback separately and reverse the order of two otherwise tied records after reopening the library by changing only the requested structure.

**Implementation** — [`DiscoveryLibrary.retrieve`](../../../src/librsi/discovery/library.py#L234), [`relevance`](../../../src/librsi/discovery/retrieval.py#L34), [`_shape`](../../../src/librsi/discovery/retrieval.py#L22)

**Assertions** — [`test_relevance_structure_and_revision_filters`](../../../tests/test_discovery.py#L72), [`test_structure_alone_changes_discovery_ranking_after_reopen`](../../../tests/test_audit_lifecycle.py#L226)

[Cited functions](graph.html#KNW-003) · 1 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#KNW-003) · 1 of 2 checks recorded · 0 with matching files

### KNW-004

**covered** · Earlier register verified · Evidence class S

Support abstraction and generalization across successful experiments. Persist discoveries, scope sharing and measure negative transfer

Consolidation finds the features common to successful runs of the same implementation under the same requirements. Reopened history yields two successful families and one shared feature, excludes the duplicate evidence from gain estimates and keeps contrary outcomes. Shared typed support through another finding cannot count as a fresh success in a generalization.

**Implementation** — [`DiscoveryLibrary.consolidate`](../../../src/librsi/discovery/library.py#L212), [`consolidate`](../../../src/librsi/discovery/retrieval.py#L106), [`_claim_evidence`](../../../src/librsi/discovery/retrieval.py#L81)

**Assertions** — [`test_generalize_across_independent_runs_keep_contrary_observations`](../../../tests/test_discovery.py#L35), [`test_consolidation_counts_support_once_including_the_rest_of_an_overlapping_row`](../../../tests/test_discovery_support.py#L95), [`test_old_measurements_with_the_same_case_digest_do_not_buy_extra_evidence`](../../../tests/test_discovery_support.py#L160)

[Cited functions](graph.html#KNW-004) · 0 on candidate · 1 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#KNW-004) · 1 of 3 checks recorded · 0 with matching files

### KNW-005

**covered** · Earlier register verified · Evidence class S

Support transfer of learned procedures between problem families. Persist discoveries, scope sharing and measure negative transfer

The recipient tries an eligible configuration as a charged proposal with its donor identity attached. Tests switch the task family, keep the recipient baseline active and prevent the donor's held-out cases from entering later training.

**Implementation** — [`_development`](../../../src/librsi/autonomous/engine.py#L253), [`Journal.inherit`](../../../src/librsi/autonomous/journal.py#L553), [`DiscoveryLibrary.recommend`](../../../src/librsi/discovery/library.py#L265)

**Assertions** — [`test_transfer_requires_independent_evidence_and_does_not_install`](../../../tests/test_autonomous.py#L116), [`test_cross_target_transfer_fences_original_cases_in_later_investigations`](../../../tests/test_autonomous.py#L391), [`test_matched_transfer_charges_each_case_and_suppresses_negative_transfer`](../../../tests/test_discovery.py#L180)

[Cited functions](graph.html#KNW-005) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#KNW-005) · 3 of 3 checks recorded · 0 with matching files

### KNW-006

**covered** · Earlier register verified · Evidence class S

Detect negative transfer and inappropriate reuse. Persist discoveries, scope sharing and measure negative transfer

Matched transfer charges both arms and stores the measured difference. Tests recover a gain of 1.5 and a later loss of 3, suppress the losing procedure locally and keep a protected regression from earning transfer credit.

**Implementation** — [`DiscoveryLibrary.test_transfer`](../../../src/librsi/discovery/library.py#L372), [`DiscoveryLibrary.recommend`](../../../src/librsi/discovery/library.py#L265), [`run`](../../../src/librsi/autonomous/engine.py#L488)

**Assertions** — [`test_matched_transfer_charges_each_case_and_suppresses_negative_transfer`](../../../tests/test_discovery.py#L180), [`test_negative_transfer_is_not_recommended_again_in_the_recipient_family`](../../../tests/test_autonomous.py#L354), [`test_secondary_loss_never_earns_recursive_or_transfer_credit`](../../../tests/test_exchange_lifecycle.py#L426)

[Cited functions](graph.html#KNW-006) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#KNW-006) · 3 of 3 checks recorded · 0 with matching files

### KNW-007

**covered** · Earlier register verified · Evidence class S

Track dependencies between conclusions, evidence and implementations. Persist discoveries, scope sharing and measure negative transfer

Discovery separates the implementation identity, typed supporting evidence and replication parent. Tests invalidate a claim and an imported record, drop their evidence-dependent descendants and retain the independently measured replica. A 1,200-record dependency walk including a cycle terminates. Visible imported support is tracked separately from procedure lineage.

**Implementation** — [`Discovery.procedure_id`](../../../src/librsi/discovery/records.py#L124), [`DiscoveryLibrary.history`](../../../src/librsi/discovery/library.py#L135), [`DiscoveryLibrary.replicate`](../../../src/librsi/discovery/library.py#L335), [`_claim_evidence`](../../../src/librsi/discovery/retrieval.py#L81)

**Assertions** — [`test_transitive_invalidation_and_independent_requalification`](../../../tests/test_discovery.py#L104), [`test_external_import_and_invalidation_follow_typed_evidence`](../../../tests/test_discovery_library_reads.py#L33), [`test_known_root_checks_import_receipts_and_non_observation_support`](../../../tests/test_discovery_library_reads.py#L79), [`test_evidence_walk_handles_deep_and_cyclic_links_without_recursion`](../../../tests/test_discovery_support.py#L110), [`test_visible_imports_and_active_peers_retain_their_shared_evidence`](../../../tests/test_discovery_support.py#L77)

[Cited functions](graph.html#KNW-007) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 5 cited functions

[Historical records](graph.html#KNW-007) · 3 of 5 checks recorded · 0 with matching files

### KNW-008

**covered** · Earlier register verified · Evidence class S

Invalidate or requalify knowledge following material changes. Persist discoveries, scope sharing and measure negative transfer

Invalidation removes linked evidence from current results while retaining it for inspection. Tests reject reuse of the old run and evidence, accept an independent replication under new pins and stop interrupted transfers before another evaluation when their donor has been withdrawn. Withdrawing one report does not make its measurements fresh. A repeated execution needs independent cases.

**Implementation** — [`DiscoveryLibrary.invalidate`](../../../src/librsi/discovery/library.py#L198), [`DiscoveryLibrary.history`](../../../src/librsi/discovery/library.py#L135), [`Journal.transfer_source`](../../../src/librsi/autonomous/journal.py#L541), [`run`](../../../src/librsi/autonomous/engine.py#L488), [`DiscoveryLibrary._replication`](../../../src/librsi/discovery/library.py#L307)

**Assertions** — [`test_transitive_invalidation_and_independent_requalification`](../../../tests/test_discovery.py#L104), [`test_interrupted_transfer_rechecks_invalidation_before_retry`](../../../tests/test_audit_lifecycle.py#L153), [`test_suspension_blocks_transfer_at_source_and_recipient`](../../../tests/test_exchange_lifecycle.py#L154), [`test_replicas_cannot_restate_their_source_or_a_withdrawn_peer`](../../../tests/test_discovery_support.py#L38), [`test_transfer_rejects_known_case_reuse_before_spending_and_can_retry_a_failed_call`](../../../tests/test_discovery_support.py#L119)

[Cited functions](graph.html#KNW-008) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 3 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#KNW-008) · 2 of 5 checks recorded · 0 with matching files

### KNW-009

**covered** · Earlier register verified · Evidence class S

Identify recurring failure patterns across investigations. Persist discoveries, scope sharing and measure negative transfer

Consolidation counts repeated failure labels per versioned procedure and separates overlapping support. The reopened summary counts two drift failures and preserves their negative gains alongside both positive results. Two scores derived from the same visible raw observation now count as one exposure after restart. A late invalidation reaches dependent claims without freeing the sample for another trial.

**Implementation** — [`consolidate`](../../../src/librsi/discovery/retrieval.py#L106), [`Generalization`](../../../src/librsi/discovery/retrieval.py#L59), [`LocalSupport.observe`](../../../src/librsi/discovery/_support.py#L22), [`LocalSupport.exclude_invalid`](../../../src/librsi/discovery/_support.py#L44)

**Assertions** — [`test_generalize_across_independent_runs_keep_contrary_observations`](../../../tests/test_discovery.py#L35), [`test_derived_scores_share_one_failure_and_cannot_replicate_it`](../../../tests/test_discovery_observation_support.py#L34), [`test_withdrawal_respects_record_type_and_requires_reachable_inputs`](../../../tests/test_discovery_observation_support.py#L115), [`test_invalid_measurement_keeps_its_exposure_and_late_inputs_revoke_a_score`](../../../tests/test_discovery_observation_support.py#L135)

[Cited functions](graph.html#KNW-009) · 0 on candidate · 1 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#KNW-009) · 1 of 4 checks recorded · 0 with matching files

### KNW-010

**covered** · Earlier register verified · Evidence class S

Support autonomous consolidation and simplification of accumulated knowledge. Persist discoveries, scope sharing and measure negative transfer

Calling consolidate groups duplicate evidence and computes common features without discarding original records. The search path separately limits inherited programs to sixteen, preserving the recorded trials. Automatic transfer now compresses matching donor records to a count and source digest. One earlier loss vetoes two successes until invalidated. A recipient loss, changed source group or altered target history stops transfer. Local search remains available. Recovery retained a measured loss after publication of an independently verified alternative. Consolidation preserves the first outcome and reports the overlapping records separately, including older same-case measurements.

**Implementation** — [`DiscoveryLibrary.consolidate`](../../../src/librsi/discovery/library.py#L212), [`consolidate`](../../../src/librsi/discovery/retrieval.py#L106), [`_retained`](../../../src/librsi/autonomous/engine.py#L390), [`_consolidation`](../../../src/librsi/autonomous/engine.py#L173), [`_development`](../../../src/librsi/autonomous/engine.py#L253), [`_check_transfer`](../../../src/librsi/autonomous/engine.py#L215), [`run`](../../../src/librsi/autonomous/engine.py#L488), [`Journal.discovery_owner`](../../../src/librsi/autonomous/journal.py#L510), [`Journal.inherit`](../../../src/librsi/autonomous/journal.py#L553), [`_claim_evidence`](../../../src/librsi/discovery/retrieval.py#L81)

**Assertions** — [`test_generalize_across_independent_runs_keep_contrary_observations`](../../../tests/test_discovery.py#L35), [`test_eligible_method_library_is_bounded_without_pruning_recorded_trials`](../../../tests/test_autonomous.py#L461), [`test_automatic_consolidation_keeps_one_proposal_and_preserves_earlier_losses`](../../../tests/test_audit_joint.py#L281), [`test_new_adverse_donor_evidence_blocks_a_frozen_transfer_until_review`](../../../tests/test_audit_joint.py#L319), [`test_pending_transfer_from_an_earlier_writer_keeps_its_original_forecast`](../../../tests/test_audit_joint.py#L521), [`test_donor_success_cannot_hide_the_recipients_own_contrary_result`](../../../tests/test_audit_joint.py#L505), [`test_withdrawing_an_earlier_supporting_record_changes_the_frozen_group`](../../../tests/test_audit_joint.py#L352), [`test_relabeling_a_donor_run_cannot_hide_an_earlier_loss`](../../../tests/test_audit_joint.py#L376), [`test_concurrent_recipient_review_stops_a_pending_transfer`](../../../tests/test_audit_joint.py#L414), [`test_a_preexisting_pass_with_the_same_id_cannot_skip_transfer_revalidation`](../../../tests/test_audit_joint.py#L388), [`test_withdrawal_during_native_verification_prevents_publication`](../../../tests/test_audit_joint.py#L429), [`test_publication_recovery_preserves_a_measured_loss_after_source_withdrawal`](../../../tests/test_audit_joint.py#L454), [`test_consolidation_counts_support_once_including_the_rest_of_an_overlapping_row`](../../../tests/test_discovery_support.py#L95), [`test_old_measurements_with_the_same_case_digest_do_not_buy_extra_evidence`](../../../tests/test_discovery_support.py#L160)

[Cited functions](graph.html#KNW-010) · 0 on candidate · 1 on earlier wheels only · 2 in archives only · 11 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 1 passed · 1 of 14 cited functions

[Historical records](graph.html#KNW-010) · 2 of 14 checks recorded · 0 with matching files

### KNW-011

**covered** · Earlier register verified · Evidence class S

Retain competing hypotheses and unresolved uncertainty. Persist discoveries, scope sharing and measure negative transfer

The library preserves alternative procedures, negative findings and unresolved gains even when recommendation abstains. Tests recover all attempts after restart, identify pending roots and report undefined mean and standard error for an entirely unresolved group.

**Implementation** — [`DiscoveryLibrary.history`](../../../src/librsi/discovery/library.py#L135), [`DiscoveryLibrary.retrieve`](../../../src/librsi/discovery/library.py#L234), [`Generalization`](../../../src/librsi/discovery/retrieval.py#L59)

**Assertions** — [`test_generalize_across_independent_runs_keep_contrary_observations`](../../../tests/test_discovery.py#L35), [`test_unknown_discovery_shapes_are_not_authoritative`](../../../tests/test_discovery.py#L254), [`test_relevance_structure_and_revision_filters`](../../../tests/test_discovery.py#L72)

[Cited functions](graph.html#KNW-011) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#KNW-011) · 3 of 3 checks recorded · 0 with matching files

### KNW-012

**covered** · Earlier register verified · Evidence class S

Support reusable, versioned libraries of discovered computational procedures. Persist discoveries, scope sharing and measure negative transfer

Replicas of the same procedure share a content identity while observations and dependency pins distinguish their evidence. Tests preserve the procedure identity across families, reject incompatible pins and check the parent identity of a revised executable procedure.

**Implementation** — [`Discovery.procedure_id`](../../../src/librsi/discovery/records.py#L124), [`DiscoveryLibrary.get`](../../../src/librsi/discovery/library.py#L140), [`DiscoveryLibrary._applicable`](../../../src/librsi/discovery/library.py#L217), [`Procedure.revise`](../../../src/librsi/representations/procedure.py#L187)

**Assertions** — [`test_generalize_across_independent_runs_keep_contrary_observations`](../../../tests/test_discovery.py#L35), [`test_relevance_structure_and_revision_filters`](../../../tests/test_discovery.py#L72), [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35)

[Cited functions](graph.html#KNW-012) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#KNW-012) · 3 of 3 checks recorded · 0 with matching files

### KNW-013

**covered** · Earlier register verified · Evidence class S

Implement permission-aware knowledge sharing across authorized contexts. Persist discoveries, scope sharing and measure negative transfer

Export checks ownership and recipient grants. Tests reject a wrong source, unauthorized recipient, hidden row and onward export, verify that failed imports leave no records and show that a local invalidation leaves the owner's copy intact.

**Implementation** — [`DiscoveryLibrary.export`](../../../src/librsi/discovery/library.py#L448), [`DiscoveryLibrary.import_bundle`](../../../src/librsi/discovery/library.py#L466), [`DiscoveryLibrary.history`](../../../src/librsi/discovery/library.py#L135)

**Assertions** — [`test_import_permissions_atomic_failure_and_safe_reopen`](../../../tests/test_discovery.py#L137), [`test_external_import_and_invalidation_follow_typed_evidence`](../../../tests/test_discovery_library_reads.py#L33)

[Cited functions](graph.html#KNW-013) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#KNW-013) · 2 of 2 checks recorded · 0 with matching files

### KNW-014

**covered** · Earlier register verified · Evidence class S

Support export, import, inspection and replication of transferable discoveries. Persist discoveries, scope sharing and measure negative transfer

A canonical bundle produces a scoped import receipt. Tests verify the digest, reject noncanonical content, recover the same record after a duplicate import and restart, then record fresh negative evidence that changes only the recipient family's recommendation. Replication rejects cited aliases and previously measured local inputs before spending. The host remains responsible for overlap hidden by external receipts. A second SQLite handle for the same local replication scope now fails before spending. Custom stores retain host coordination. The local ancestry check resolves only same-context, visible observations in a single snapshot. Exporting an approved finding does not disclose the host measurement graph.

**Implementation** — [`DiscoveryLibrary.export`](../../../src/librsi/discovery/library.py#L448), [`DiscoveryLibrary.import_bundle`](../../../src/librsi/discovery/library.py#L466), [`DiscoveryLibrary.replicate`](../../../src/librsi/discovery/library.py#L335), [`DiscoveryLibrary.test_transfer`](../../../src/librsi/discovery/library.py#L372), [`SQLiteKnowledgeStore._replication_owner`](../../../src/librsi/sqlite_knowledge.py#L77), [`DiscoveryLibrary._owner`](../../../src/librsi/discovery/library.py#L302), [`DiscoveryLibrary._inventory`](../../../src/librsi/discovery/library.py#L84)

**Assertions** — [`test_import_permissions_atomic_failure_and_safe_reopen`](../../../tests/test_discovery.py#L137), [`test_external_import_and_invalidation_follow_typed_evidence`](../../../tests/test_discovery_library_reads.py#L33), [`test_matched_transfer_charges_each_case_and_suppresses_negative_transfer`](../../../tests/test_discovery.py#L180), [`test_replicas_cannot_restate_their_source_or_a_withdrawn_peer`](../../../tests/test_discovery_support.py#L38), [`test_visible_imports_and_active_peers_retain_their_shared_evidence`](../../../tests/test_discovery_support.py#L77), [`test_transfer_rejects_known_case_reuse_before_spending_and_can_retry_a_failed_call`](../../../tests/test_discovery_support.py#L119), [`test_transfer_checks_and_publishes_under_one_scoped_owner`](../../../tests/test_discovery_support.py#L187), [`test_custom_store_keeps_its_own_coordination`](../../../tests/test_discovery_support.py#L246), [`test_export_grants_no_access_to_host_measurement_ancestry`](../../../tests/test_discovery_observation_support.py#L90), [`test_filtered_and_unscoped_observations_stay_opaque_in_a_single_store_snapshot`](../../../tests/test_discovery_observation_support.py#L165)

[Cited functions](graph.html#KNW-014) · 2 on candidate · 1 on earlier wheels only · 1 in archives only · 6 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 2 passed · 1 of 10 cited functions

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 10 cited functions

[Historical records](graph.html#KNW-014) · 3 of 10 checks recorded · 0 with matching files

## B12 · Managed lifecycle

### LIF-001

**covered** · Earlier register verified · Evidence class S

Generalize the existing activation and rollback machinery across computational artifact types. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

The application workflow verifies the state actually returned by the host for software and physical process targets. Tests also adopt an executable expression, verify the exact prior snapshot after failed application and restore a served configuration on protected failure.

**Implementation** — [`ApplicationWorkflow.submit`](../../../src/librsi/application/workflow.py#L229), [`Lifecycle.adopt`](../../../src/librsi/lifecycle/controller.py#L321), [`Lifecycle.monitor`](../../../src/librsi/lifecycle/controller.py#L604)

**Assertions** — [`test_authorized_application_verifies_the_actual_host_state`](../../../tests/test_block16_application_lifecycle.py#L134), [`test_rejected_actual_state_rolls_back_to_exact_prior_snapshot`](../../../tests/test_block16_application_lifecycle.py#L171), [`test_registered_expression_competes_with_host_code_and_survives_adoption`](../../../tests/test_procedures.py#L151), [`test_only_verified_native_publication_can_change_serving_revision`](../../../tests/test_managed_lifecycle.py#L30)

[Cited functions](graph.html#LIF-001) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#LIF-001) · 4 of 4 checks recorded · 0 with matching files

### LIF-002

**covered** · Earlier register verified · Evidence class S

Integrate the newer longitudinal effectiveness policy with authorized application operations. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

A monitoring tick passes a bound observation, delegated authority and the sampled registry head to the effectiveness policy. Tests show that an unauthorized recommendation leaves the candidate serving, an authorized decision restores its fallback and a retry reconciles the commit. An absent or stale parent prevents the first sample as well as later requalification.

**Implementation** — [`_decision`](../../../src/librsi/autonomous/maintenance.py#L183), [`Lifecycle.monitor`](../../../src/librsi/lifecycle/controller.py#L604), [`EffectivenessPolicy.assess`](../../../src/librsi/longitudinal.py#L116), [`Lifecycle._review_pins`](../../../src/librsi/lifecycle/controller.py#L210)

**Assertions** — [`test_native_publication_recovery_monitoring_and_requalification`](../../../tests/test_autonomous.py#L260), [`test_only_verified_native_publication_can_change_serving_revision`](../../../tests/test_managed_lifecycle.py#L30), [`test_reconcile_interruption_on_either_side_of_lifecycle_commit`](../../../tests/test_maintenance_recovery.py#L116), [`test_wrong_parent_rejected_before_spending_or_reserving`](../../../tests/test_review_dependencies.py#L97), [`test_first_registration_refuses_an_unavailable_parent_without_sampling`](../../../tests/test_review_dependencies.py#L278)

[Cited functions](graph.html#LIF-002) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 2 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#LIF-002) · 3 of 5 checks recorded · 0 with matching files

### LIF-003

**covered** · Earlier register verified · Evidence class S

Implement continuous effectiveness assessment. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

Repeated host-scheduled checks accumulate fresh evidence under a rolling lifetime. Tests verify the next expiry after reopening, suspend on the first required review's expiry and recover a prior tick without restoring a now-suspended revision.

**Implementation** — [`RSI.maintain`](../../../src/librsi/autonomous/client.py#L476), [`_measure`](../../../src/librsi/autonomous/maintenance.py#L106), [`EffectivenessPolicy.assess`](../../../src/librsi/longitudinal.py#L116)

**Assertions** — [`test_drift_retires_without_fallback_and_only_new_confirmations_restore_it`](../../../tests/test_managed_lifecycle.py#L125), [`test_reactivation_keeps_all_required_reviews_until_expiry`](../../../tests/test_audit_lifecycle.py#L38), [`test_acknowledged_decision_is_historical_even_after_a_later_suspension`](../../../tests/test_maintenance_recovery.py#L178)

[Cited functions](graph.html#LIF-003) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#LIF-003) · 2 of 3 checks recorded · 0 with matching files

### LIF-004

**covered** · Earlier register verified · Evidence class S

Detect performance drift and changing operating conditions. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

Maintenance compares tracked and fallback measurements on the same cohort. Tests distinguish retention from a later protected regression and invalidate earlier approvals across a context change, including a same-tick approval and a return to prior conditions.

**Implementation** — [`_measure`](../../../src/librsi/autonomous/maintenance.py#L106), [`Lifecycle.monitor`](../../../src/librsi/lifecycle/controller.py#L604), [`EffectivenessPolicy.assess`](../../../src/librsi/longitudinal.py#L116)

**Assertions** — [`test_transfer_drift_replacement_and_restart`](../../../tests/test_continuous_improvement.py#L12), [`test_drift_is_a_barrier_even_if_the_prior_configuration_returns`](../../../tests/test_longitudinal.py#L53), [`test_only_verified_native_publication_can_change_serving_revision`](../../../tests/test_managed_lifecycle.py#L30)

[Cited functions](graph.html#LIF-004) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#LIF-004) · 3 of 3 checks recorded · 0 with matching files

### LIF-005

**covered** · Earlier register verified · Evidence class S

Develop replacement candidates for deteriorating capabilities. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

On drift the maintenance path funds a new improvement from the remaining budget. Tests identify the deteriorating configuration among rejected alternatives, require fresh qualification and verification inputs, and check that the replacement survives restart without a second charge.

**Implementation** — [`monitor`](../../../src/librsi/autonomous/maintenance.py#L253), [`MaintenancePolicy._replacement`](../../../src/librsi/autonomous/maintenance.py#L92), [`run`](../../../src/librsi/autonomous/engine.py#L488)

**Assertions** — [`test_transfer_drift_replacement_and_restart`](../../../tests/test_continuous_improvement.py#L12), [`test_monitoring_and_replacement_splits_are_independent_even_after_restart`](../../../tests/test_maintenance_recovery.py#L199), [`test_nested_replacement_replays_once_with_frozen_budget`](../../../tests/test_maintenance_recovery.py#L242)

[Cited functions](graph.html#LIF-005) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#LIF-005) · 3 of 3 checks recorded · 0 with matching files

### LIF-006

**covered** · Earlier register verified · Evidence class S

Detect redundant, obsolete or counterproductive components. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

Controlled deletion reports each component's effect, harmed samples and redundancy under admissibility limits. Tests identify interchangeable components, detect a harmful effect in one operating condition and reject redundancy when benefits and harms merely cancel on average.

**Implementation** — [`_analyze`](../../../src/librsi/components.py#L126), [`investigate_components`](../../../src/librsi/lifecycle/components.py#L32)

**Assertions** — [`test_absence_and_replacement_are_paired_without_host_dependencies`](../../../tests/test_components.py#L17), [`test_pairing_exposes_offsetting_harm_and_effects_specific_to_conditions`](../../../tests/test_components.py#L36), [`test_tolerance_cannot_override_inadmissibility_or_unpaired_substitution`](../../../tests/test_components.py#L68)

[Cited functions](graph.html#LIF-006) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#LIF-006) · 3 of 3 checks recorded · 0 with matching files

### LIF-007

**covered** · Earlier register verified · Evidence class S

Autonomously investigate opportunities for component consolidation. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

The registry evaluates bounded component deletions and records proposed simplifications without publishing them. Tests charge all sixteen trials, find a neutral joint deletion that single deletions miss and refuse to record a study after intervening changes.

**Implementation** — [`Lifecycle.investigate`](../../../src/librsi/lifecycle/controller.py#L793), [`investigate_components`](../../../src/librsi/lifecycle/components.py#L32), [`component_plan`](../../../src/librsi/components.py#L60)

**Assertions** — [`test_complete_component_study_preserves_interactions_and_measures_cost_separately`](../../../tests/test_managed_lifecycle.py#L225), [`test_component_experiment_requires_admissibility_and_stable_authority`](../../../tests/test_managed_lifecycle.py#L263), [`test_nonmonotonic_minima_need_more_than_failed_single_deletions`](../../../tests/test_components.py#L52)

[Cited functions](graph.html#LIF-007) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#LIF-007) · 3 of 3 checks recorded · 0 with matching files

### LIF-008

**covered** · Earlier register verified · Evidence class S

Support automatic activation within explicitly delegated authority. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

Automatic publication requires two competing finalists, native independent review, receipt-bound verification and explicit authority. Tests reject missing authority, a mismatched projection and insufficient competition, then serve the verified state on reopen without duplicating adoption. A Boolean configuration that exceeded memory on both verification cases used to inherit the integer baseline's guardrail response. Publication now checks the typed candidate and the raw sealed rows on restart. Validation cannot pass to a numerically equal alternate.

**Implementation** — [`run`](../../../src/librsi/autonomous/engine.py#L488), [`govern`](../../../src/librsi/autonomous/qualification.py#L216), [`_native`](../../../src/librsi/lifecycle/controller.py#L113), [`Lifecycle.adopt`](../../../src/librsi/lifecycle/controller.py#L321), [`_check_verification`](../../../src/librsi/autonomous/engine.py#L447), [`_recover_mix`](../../../src/librsi/autonomous/engine.py#L407), [`Survey.evaluate_stage`](../../../src/librsi/autonomous/qualification.py#L114), [`Development.score`](../../../src/librsi/autonomous/ranking.py#L32), [`RSI.improve`](../../../src/librsi/autonomous/client.py#L253)

**Assertions** — [`test_only_verified_native_publication_can_change_serving_revision`](../../../tests/test_managed_lifecycle.py#L30), [`test_native_publication_recovery_monitoring_and_requalification`](../../../tests/test_autonomous.py#L260), [`test_abstention_and_infeasibility`](../../../tests/test_autonomous.py#L209), [`test_typed_change_between_serving_reads_stops_before_evaluation`](../../../tests/test_autonomous_config_identity.py#L23), [`test_boolean_candidate_cannot_inherit_integer_baselines_guardrail`](../../../tests/test_autonomous_config_identity.py#L47), [`test_validation_of_noisy_integer_winner_does_not_cover_steady_boolean`](../../../tests/test_autonomous_config_identity.py#L113)

[Cited functions](graph.html#LIF-008) · 1 on candidate · 1 on earlier wheels only · 2 in archives only · 2 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 6 cited functions

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 6 cited functions

[Historical records](graph.html#LIF-008) · 3 of 6 checks recorded · 0 with matching files

### LIF-009

**covered** · Earlier register verified · Evidence class S

Support automatic suspension and rollback following protected failures. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

Authorized protective failure moves service to the prior safe configuration. Tests withdraw a harmful fallback, keep the service unavailable across an interrupted commit and reopen, and prevent a retired dependent from serving an obsolete fallback. An advisory tick had rejected both revisions but a subsequent enforcement could still serve the failed fallback. An authorized decision now enforces unresolved failures for the specific adoption across restarts. A fresh paired check can clear a pending failure. Stale or unrelated evidence cannot.

**Implementation** — [`_measure`](../../../src/librsi/autonomous/maintenance.py#L106), [`Lifecycle.monitor`](../../../src/librsi/lifecycle/controller.py#L604), [`Lifecycle._cascade`](../../../src/librsi/lifecycle/controller.py#L243), [`_fallback`](../../../src/librsi/lifecycle/controller.py#L42), [`_decision`](../../../src/librsi/autonomous/maintenance.py#L183)

**Assertions** — [`test_native_publication_recovery_monitoring_and_requalification`](../../../tests/test_autonomous.py#L260), [`test_failing_fallback_is_withdrawn_before_serving_and_on_reopen`](../../../tests/test_exchange_lifecycle.py#L62), [`test_retiring_invalidated_dependent_never_restores_stale_fallback`](../../../tests/test_exchange_lifecycle.py#L122), [`test_enforce_after_restart_never_dispatches_to_the_failed_fallback`](../../../tests/test_monitor_fallback.py#L98), [`test_authorized_retain_withdraws_a_serving_fallback_and_suspends_dependents`](../../../tests/test_monitor_fallback.py#L125), [`test_fresh_later_paired_check_can_clear_a_pending_review`](../../../tests/test_monitor_fallback.py#L151), [`test_silence_elapsed_time_and_expired_clearance_cannot_reopen_a_fallback`](../../../tests/test_monitor_fallback.py#L170), [`test_paired_claim_rejects_an_unbound_stale_or_repeated_observation`](../../../tests/test_monitor_fallback.py#L183), [`test_restart_cannot_substitute_a_tracked_only_decision_for_a_paired_check`](../../../tests/test_monitor_fallback.py#L250), [`test_upgrade_inflight_pair_uses_only_paid_samples_and_the_original_head`](../../../tests/test_monitor_fallback.py#L268)

[Cited functions](graph.html#LIF-009) · 1 on candidate · 3 on earlier wheels only · 2 in archives only · 4 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 3 passed · 3 of 10 cited functions

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 10 cited functions

[Historical records](graph.html#LIF-009) · 3 of 10 checks recorded · 0 with matching files

### LIF-010

**covered** · Earlier register verified · Evidence class S

Support evidence-based retirement and reactivation. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

Repeated failures retire a subject and fresh independent reviews can restore it. Tests reject transition-time approval, preserve both unexpired confirmations across restart after reactivation and deactivate when the first required confirmation expires. A prior positive assessment without a recorded dependency set cannot authorize a suspended revision retroactively.

**Implementation** — [`Lifecycle.monitor`](../../../src/librsi/lifecycle/controller.py#L604), [`EffectivenessPolicy.assess`](../../../src/librsi/longitudinal.py#L116)

**Assertions** — [`test_drift_retires_without_fallback_and_only_new_confirmations_restore_it`](../../../tests/test_managed_lifecycle.py#L125), [`test_reactivation_keeps_all_required_reviews_until_expiry`](../../../tests/test_audit_lifecycle.py#L38), [`test_rejections_retire_until_enough_fresh_reviewed_measurements_accumulate`](../../../tests/test_longitudinal.py#L78), [`test_replaying_an_unbound_review_cannot_relabel_its_dependency`](../../../tests/test_review_dependencies.py#L155), [`test_legacy_interrupted_review_rechecks_parent_before_another_sample`](../../../tests/test_review_dependencies.py#L252)

[Cited functions](graph.html#LIF-010) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 3 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#LIF-010) · 2 of 5 checks recorded · 0 with matching files

### LIF-011

**covered** · Earlier register verified · Evidence class S

Identify interactions between independently adopted improvements. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

The controller measures a joint deletion in one tracked configuration. Tests show a nonzero interaction between two keys and opposite interaction effects under two conditions. Two independent adoptions produce a matched interaction of −7 in eight measurements. Both histories replay the common report. A rollback requires explicit authority, joint protected harm, safe controls and both current heads. Partial observations consume budget and failure of the second write leaves both histories unchanged.

**Implementation** — [`Lifecycle.investigate`](../../../src/librsi/lifecycle/controller.py#L793), [`_analyze`](../../../src/librsi/components.py#L126), [`Lifecycle.investigate_adoptions`](../../../src/librsi/lifecycle/controller.py#L524), [`Lifecycle.interaction_result`](../../../src/librsi/lifecycle/controller.py#L519), [`Lifecycle.monitor`](../../../src/librsi/lifecycle/controller.py#L604), [`_interaction_report`](../../../src/librsi/lifecycle/components.py#L126)

**Assertions** — [`test_complete_component_study_preserves_interactions_and_measures_cost_separately`](../../../tests/test_managed_lifecycle.py#L225), [`test_pairing_exposes_offsetting_harm_and_effects_specific_to_conditions`](../../../tests/test_components.py#L36), [`test_measured_joint_failure_ties_rollback_and_recovery_to_two_verified_passes`](../../../tests/test_audit_joint.py#L84), [`test_joint_study_refuses_unverified_stale_or_incomplete_inputs`](../../../tests/test_audit_joint.py#L146), [`test_negative_contrast_or_unsafe_control_cannot_authorize_joint_rollback`](../../../tests/test_audit_joint.py#L194), [`test_joint_comparison_rejects_a_transitive_dependency_before_spending`](../../../tests/test_audit_joint.py#L214), [`test_joint_commit_rolls_back_both_histories_on_second_append_failure`](../../../tests/test_audit_joint.py#L242)

[Cited functions](graph.html#LIF-011) · 1 on candidate · 1 on earlier wheels only · 1 in archives only · 4 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 1 passed · 1 of 7 cited functions

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 7 cited functions

[Historical records](graph.html#LIF-011) · 2 of 7 checks recorded · 0 with matching files

### LIF-012

**covered** · Earlier register verified · Evidence class S

Requalify dependent components following material changes. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

Changing a parent invalidates descendants in the same registry transaction. Tests require current dependency digests and fresh approval, reject a changed graph and exclude reviews made before parent recovery even if the original digest returns. An intervening registry decision stops further callbacks, including during the interval between durable issuance and dispatch. Requalification requires observations made on current dependencies.

**Implementation** — [`Lifecycle._cascade`](../../../src/librsi/lifecycle/controller.py#L243), [`Lifecycle._dependencies`](../../../src/librsi/lifecycle/controller.py#L192), [`Lifecycle.monitor`](../../../src/librsi/lifecycle/controller.py#L604), [`Lifecycle.review_guard`](../../../src/librsi/lifecycle/controller.py#L222), [`Journal.check_head`](../../../src/librsi/lifecycle/journal.py#L61)

**Assertions** — [`test_dependency_invalidation_cascades_and_requalification_requires_live_pins`](../../../tests/test_managed_lifecycle.py#L168), [`test_dependency_recovery_invalidates_reviews_sampled_while_unavailable`](../../../tests/test_audit_lifecycle.py#L73), [`test_only_verified_native_publication_can_change_serving_revision`](../../../tests/test_managed_lifecycle.py#L30), [`test_resumed_advice_binds_current_pins_for_later_authorization`](../../../tests/test_review_dependencies.py#L116), [`test_parent_change_stops_further_work_and_reuse`](../../../tests/test_review_dependencies.py#L221), [`test_independent_head_change_stops_an_unrelated_next_case`](../../../tests/test_review_dependencies.py#L289), [`test_change_after_durable_issuance_stops_target_dispatch`](../../../tests/test_review_dependencies.py#L305)

[Cited functions](graph.html#LIF-012) · 0 on candidate · 1 on earlier wheels only · 2 in archives only · 4 unobserved

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 1 passed · 1 of 7 cited functions

[Historical records](graph.html#LIF-012) · 2 of 7 checks recorded · 0 with matching files

### LIF-013

**covered** · Earlier register verified · Evidence class S

Maintain complete histories of adoption, modification and retirement. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

The per-component journal links decisions and proofs to successive state snapshots. Tests reconstruct the adopted result after restart, inspect the deactivate, retire and reactivate sequence, retain investigation details and reject missing proofs or altered events and heads.

**Implementation** — [`Journal.append`](../../../src/librsi/lifecycle/journal.py#L96), [`Journal.read`](../../../src/librsi/lifecycle/journal.py#L70), [`Lifecycle.adoption_result`](../../../src/librsi/lifecycle/controller.py#L424)

**Assertions** — [`test_only_verified_native_publication_can_change_serving_revision`](../../../tests/test_managed_lifecycle.py#L30), [`test_history_is_hash_linked_and_validates_its_head`](../../../tests/test_managed_lifecycle.py#L291), [`test_complete_component_study_preserves_interactions_and_measures_cost_separately`](../../../tests/test_managed_lifecycle.py#L225)

[Cited functions](graph.html#LIF-013) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#LIF-013) · 3 of 3 checks recorded · 0 with matching files

### LIF-014

**covered** · Earlier register verified · Evidence class S

Evaluate simplification as an independent improvement objective. Qualify, verify, roll back, monitor, suspend and requalify exact snapshots

Deletion candidates report quality gain separately from cost savings and must pass the declared tolerance and admissibility checks. Tests recover a saving of nine with zero quality change, reject inadmissible alternatives and leave the serving configuration unchanged.

**Implementation** — [`investigate_components`](../../../src/librsi/lifecycle/components.py#L32), [`Lifecycle.investigate`](../../../src/librsi/lifecycle/controller.py#L793)

**Assertions** — [`test_complete_component_study_preserves_interactions_and_measures_cost_separately`](../../../tests/test_managed_lifecycle.py#L225), [`test_component_experiment_requires_admissibility_and_stable_authority`](../../../tests/test_managed_lifecycle.py#L263), [`test_tolerance_cannot_override_inadmissibility_or_unpaired_substitution`](../../../tests/test_components.py#L68)

[Cited functions](graph.html#LIF-014) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#LIF-014) · 3 of 3 checks recorded · 0 with matching files

## B5 · Shared budgets

### ECO-001

**covered** · Earlier register verified · Evidence class S

Extend existing runtime budgets to support hierarchical resource accounting. Nested accounting reconciles after restart without exceeding caps

The shared ledger checks every ancestor before dispatch and deduplicates native receipts by action root. Cancelled and late invoices remain charged on restart. Actual overruns block the tree. Failed worker receipts preserve the bill and fence outstanding reservations. Tests cover concurrent retries, edited checkpoints and exact settlement under reduced host decimal precision. A host must report a genuine bill. An abrupt process exit inside a native case leaves a paid, unresolved attempt. A matching host receipt can settle missing usage once. A repeated call consumes a fresh unit and cannot renew exhausted compute. Fresh selector and monitoring callbacks now retain precharges and halt after an unresolved hard exit. A one-unit overrun beyond 2^53 now survives a restart and keeps sibling work cancelled. Native admission and retries now sum result and pending amounts as decimals. Tests reject a charge of one beyond 2^53, allow concurrent reservations of 0.1 and 0.2 at a 0.3 cap, and charge a failed attempt before considering a retry. The improvement workflow rounds a quote down to fit every permitted retry. A one-unit change beyond the float integer range cannot pass a tighter target admission or provider check. A historical refusal due to binary rounding can only reproduce the same terminal receipt. Replaying an actual overrun still fails. Large legacy floats and current integers use decimal units at the protocol and improvement boundaries.

**Implementation** — [`Budget.runtime_budget`](../../../src/librsi/resources/ledger.py#L72), [`Ledger._apply`](../../../src/librsi/resources/ledger.py#L263), [`Ledger.resume`](../../../src/librsi/resources/ledger.py#L416), [`Ledger.account_result`](../../../src/librsi/resources/ledger.py#L352), [`Ledger.account_usage`](../../../src/librsi/resources/ledger.py#L322), [`ExperimentQueue._settle`](../../../src/librsi/distributed/queue.py#L282), [`Journal.issue`](../../../src/librsi/autonomous/journal.py#L592), [`RSI.reconcile_measurement`](../../../src/librsi/autonomous/client.py#L402), [`RSI.reconcile_monitoring`](../../../src/librsi/autonomous/client.py#L422), [`MonitoringJournal.reconcile`](../../../src/librsi/autonomous/monitoring_journal.py#L54), [`reconcile`](../../../src/librsi/autonomous/adaptation.py#L443), [`_selector`](../../../src/librsi/autonomous/engine.py#L48), [`RuntimeEngine.request`](../../../src/librsi/runtime/engine.py#L194), [`RuntimeEngine.submit`](../../../src/librsi/runtime/engine.py#L230), [`RuntimeEngine._assert_resource_budget`](../../../src/librsi/runtime/engine.py#L150), [`ImprovementBudget._allocation`](../../../src/librsi/improvement/records.py#L103), [`ImprovementWorkflow.run_managed`](../../../src/librsi/improvement/workflow.py#L280), [`next_improvement_action`](../../../src/librsi/improvement/replay.py#L21), [`_within_limits`](../../../src/librsi/protocol/controller.py#L79), [`RuntimeEngine._original_refusal`](../../../src/librsi/runtime/engine.py#L504), [`RunState._original_usage`](../../../src/librsi/runtime/records.py#L437), [`SQLiteRuntimeStore._check_projections`](../../../src/librsi/runtime/sqlite.py#L170)

**Assertions** — [`test_runtime_bridge_accepts_exact_native_usage_once_and_rejects_unknown_items`](../../../tests/test_resources.py#L166), [`test_nested_caps_rollback_and_durable_deduplication`](../../../tests/test_resources.py#L47), [`test_one_shared_budget_across_concurrent_nested_model_invocations`](../../../tests/test_resources.py#L25), [`test_meter_totals_and_caps_are_independent_of_host_decimal_precision`](../../../tests/test_audit_controls.py#L67), [`test_late_action_is_recorded_once_before_stopping`](../../../tests/test_audit_invoices.py#L31), [`test_overrun_blocks_authority_without_losing_other_meters`](../../../tests/test_audit_invoices.py#L55), [`test_concurrent_retries_do_not_reopen_a_late_invoice`](../../../tests/test_audit_invoices.py#L75), [`test_worker_failure_reconciles_overrun_and_freezes_siblings`](../../../tests/test_audit_invoices.py#L94), [`test_replayed_overrun_failure_cannot_reopen_or_retry`](../../../tests/test_audit_invoices.py#L135), [`test_hard_exit_requires_exact_receipt_and_new_paid_attempt`](../../../tests/test_measurement_issuance.py#L89), [`test_hard_exit_cannot_renew_exhausted_compute`](../../../tests/test_measurement_issuance.py#L136), [`test_hard_exit_after_commit_replays_without_renewing_attempt`](../../../tests/test_measurement_issuance.py#L152), [`test_reconciliation_records_actual_overrun_and_revokes_authority`](../../../tests/test_measurement_issuance.py#L161), [`test_hard_exit_blocks_unpaid_retries_across_native_callbacks`](../../../tests/test_callback_issuance.py#L120), [`test_monitoring_receipt_retains_charge_and_permits_funded_retry`](../../../tests/test_callback_issuance.py#L162), [`test_metered_overrun_remains_stopped_and_deduplicated_after_owner_recovery`](../../../tests/test_ledger_invoices.py#L37), [`test_parallel_charges_and_owner_restart_share_the_decimal_limit`](../../../tests/test_runtime_amounts.py#L57), [`test_neither_pending_nor_reported_work_can_round_below_the_cap`](../../../tests/test_runtime_amounts.py#L87), [`test_retry_is_issued_at_exact_limit_and_refused_one_increment_above`](../../../tests/test_runtime_amounts.py#L103), [`test_budget_and_bills_reject_colliding_normalized_names`](../../../tests/test_runtime_amounts.py#L171), [`test_three_full_quotes_fit_and_survive_each_retry`](../../../tests/test_improvement_amounts.py#L32), [`test_managed_provider_cannot_round_its_claim_down_to_match_the_authorized_cap`](../../../tests/test_improvement_amounts.py#L94), [`test_controller_checks_distinct_large_amounts_before_creating_a_run`](../../../tests/test_improvement_amounts.py#L116), [`test_decimal_exponent_does_not_grant_extra_units_at_admission`](../../../tests/test_improvement_amounts.py#L185), [`test_historical_binary_summary_never_grants_an_overrun_on_resume`](../../../tests/test_runtime_recovery.py#L197), [`test_terminal_v1_rounding_refusal_can_only_replay_the_original_stop`](../../../tests/test_runtime_recovery.py#L256), [`test_modern_mixed_invoices_preserve_exact_remainder_across_restart`](../../../tests/test_runtime_recovery.py#L293), [`test_external_limits_compare_the_decimal_amount_of_an_existing_large_float`](../../../tests/test_runtime_recovery.py#L329), [`test_large_float_result_cannot_round_down_to_the_providers_integer_cap`](../../../tests/test_runtime_recovery.py#L361)

[Cited functions](graph.html#ECO-001) · 0 on candidate · 9 on earlier wheels only · 3 in archives only · 17 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 4 passed · 2 of 29 cited functions

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 7 passed · 7 of 29 cited functions

[Historical records](graph.html#ECO-001) · 3 of 29 checks recorded · 0 with matching files

### ECO-002

**covered** · Earlier register verified · Evidence class S

Track model calls, tokens, execution time, monetary cost, memory and computational resources. Nested accounting reconciles after restart without exceeding caps

The ledger sums calls, tokens, evaluations, compute and cost, tracks the largest reported working set and measures elapsed wall time once. Tests settle concurrent reservations, preserve all billed costs on a late reply and keep an expired fractional deadline closed after the clock origin changes. The amount offered for reservation no longer rounds upward beyond an ancestor’s remaining decimal limit. An exact settled view survives SQLite replay. Older display rounding stays in ordinary v1 record identities. An older binary display is reproduced from its original inputs. New work uses the exact bill even after accumulating both large integer charges and subunit fees.

**Implementation** — [`Ledger._apply`](../../../src/librsi/resources/ledger.py#L263), [`Ledger._duration`](../../../src/librsi/resources/ledger.py#L189), [`_Reservation.settle`](../../../src/librsi/resources/ledger.py#L124), [`Ledger.resume`](../../../src/librsi/resources/ledger.py#L416), [`available`](../../../src/librsi/_metering.py#L38), [`_accumulate`](../../../src/librsi/runtime/records.py#L98), [`RunState.exact_resource_usage`](../../../src/librsi/runtime/records.py#L433), [`RuntimeEngine._original_refusal`](../../../src/librsi/runtime/engine.py#L504), [`RunState._original_usage`](../../../src/librsi/runtime/records.py#L437), [`SQLiteRuntimeStore._check_projections`](../../../src/librsi/runtime/sqlite.py#L170)

**Assertions** — [`test_provider_reservations_include_simultaneous_work_and_settle_once`](../../../tests/test_resources.py#L110), [`test_ledger_clock_checkpoints_and_cancellation`](../../../tests/test_resources.py#L73), [`test_ext_021_fixed`](../../../tests/test_spending_policies.py#L49), [`test_resume_preserves_elapsed_interval_when_clock_origin_changes`](../../../tests/test_audit_controls.py#L84), [`test_model_settles_the_entire_invoice_before_reporting_failure`](../../../tests/test_audit_controls.py#L13), [`test_spendable_remainder_never_rounds_past_a_parent_limit`](../../../tests/test_ledger_invoices.py#L49), [`test_result_detail_survives_an_unchanged_v1_summary_and_governs_the_next_action`](../../../tests/test_runtime_amounts.py#L123), [`test_exact_meter_appears_on_a_persisted_large_aggregate`](../../../tests/test_runtime_amounts.py#L182), [`test_original_v1_prefix_resumes_exactly_and_accepts_a_current_append`](../../../tests/test_runtime_recovery.py#L175), [`test_historical_binary_summary_never_grants_an_overrun_on_resume`](../../../tests/test_runtime_recovery.py#L197), [`test_modern_mixed_invoices_preserve_exact_remainder_across_restart`](../../../tests/test_runtime_recovery.py#L293)

[Cited functions](graph.html#ECO-002) · 0 on candidate · 2 on earlier wheels only · 3 in archives only · 6 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 2 passed · 2 of 11 cited functions

[Historical records](graph.html#ECO-002) · 3 of 11 checks recorded · 0 with matching files

### ECO-003

**covered** · Earlier register verified · Evidence class S

Attribute nested JAZ, DSPy and optimizer execution costs to their parent investigations. Nested accounting reconciles after restart without exceeding caps

JAZ, DSPy and optimizer callbacks use the parent ledger through named children. Tests reconcile three model calls and eight tokens after interrupted JAZ work, five calls during predictor optimization and a single native invocation containing multiple model calls. A cancellation before dispatch refunds the reservation.

**Implementation** — [`Model.complete`](../../../src/librsi/reasoning/inference.py#L61), [`Explorer.explore`](../../../src/librsi/reasoning/jaz/session.py#L259), [`_Adapter.evaluate`](../../../src/librsi/reasoning/dspy/optimization.py#L128), [`reason`](../../../src/librsi/facade/learning_reasoning.py#L25)

**Assertions** — [`test_interrupted_call_requires_explicit_reconciliation_and_preserves_cost`](../../../tests/test_jaz.py#L134), [`test_live_predictor_optimization_learns_from_failures_and_preserves_ancestry`](../../../tests/test_dspy.py#L105), [`test_adaptive_backend_ledger_is_separate_from_native_call_count`](../../../tests/test_resources.py#L193), [`test_model_settles_the_entire_invoice_before_reporting_failure`](../../../tests/test_audit_controls.py#L13), [`test_cancellation_during_before_send_refunds_without_invoking_provider`](../../../tests/test_audit_controls.py#L48)

[Cited functions](graph.html#ECO-003) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 5 cited functions

[Historical records](graph.html#ECO-003) · 3 of 5 checks recorded · 0 with matching files

### ECO-004

**covered** · Earlier register verified · Evidence class S

Prevent duplicated accounting of shared computations. Nested accounting reconciles after restart without exceeding caps

The first operation ID pays once across sibling accounts and conflicting duplicate amounts fail. Tests replay the invoice after restart, restore an interrupted ticket without another model charge and prevent a paid ticket from authorizing a new callback on a stopped branch. The original checkpoint rounded integer operation amounts above the exact float range. Tests restore named compute, cost and memory amounts intact across siblings and reject incomplete meter sets. The native action identity and owner bill retain a one-token overrun even above the float integer range. The SQLite reader verifies historical state and transition bytes before extending an older prefix. Event-only replay may use a different display for a large aggregate.

**Implementation** — [`Ledger.charge`](../../../src/librsi/resources/ledger.py#L300), [`Ledger.account_result`](../../../src/librsi/resources/ledger.py#L352), [`Ledger.checkpoint`](../../../src/librsi/resources/ledger.py#L390), [`Ledger.resume`](../../../src/librsi/resources/ledger.py#L416), [`SearchSession._issue`](../../../src/librsi/search/engine.py#L297), [`display`](../../../src/librsi/_metering.py#L31), [`RuntimeEngine._original_refusal`](../../../src/librsi/runtime/engine.py#L504), [`RunState._original_usage`](../../../src/librsi/runtime/records.py#L437), [`SQLiteRuntimeStore._check_projections`](../../../src/librsi/runtime/sqlite.py#L170)

**Assertions** — [`test_nested_caps_rollback_and_durable_deduplication`](../../../tests/test_resources.py#L47), [`test_runtime_bridge_accepts_exact_native_usage_once_and_rejects_unknown_items`](../../../tests/test_resources.py#L166), [`test_interrupt_pending_provider_restores_exact_ticket_and_last_charge`](../../../tests/test_search_engine.py#L421), [`test_interrupted_search_never_reissues_work_from_a_stopped_branch`](../../../tests/test_audit_controls.py#L117), [`test_named_charges_round_trip_without_hiding_a_unit_or_billing_twice`](../../../tests/test_ledger_invoices.py#L15), [`test_recovery_requires_every_meter_even_with_a_fresh_digest`](../../../tests/test_ledger_invoices.py#L65), [`test_integer_native_bill_import_keeps_the_last_token_and_its_action_identity`](../../../tests/test_runtime_amounts.py#L148), [`test_original_v1_prefix_resumes_exactly_and_accepts_a_current_append`](../../../tests/test_runtime_recovery.py#L175), [`test_historical_binary_summary_never_grants_an_overrun_on_resume`](../../../tests/test_runtime_recovery.py#L197), [`test_terminal_v1_rounding_refusal_can_only_replay_the_original_stop`](../../../tests/test_runtime_recovery.py#L256)

[Cited functions](graph.html#ECO-004) · 0 on candidate · 3 on earlier wheels only · 3 in archives only · 4 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 4 passed · 3 of 10 cited functions

[Historical records](graph.html#ECO-004) · 3 of 10 checks recorded · 0 with matching files

### ECO-005

**covered** · Earlier register verified · Evidence class S

Develop estimates of the expected value of proposed investigations. Nested accounting reconciles after restart without exceeding caps

The policy prices future improvement and operating savings against the next investigation cost. Tests check a benefit of 12 and net value of 3, reject break-even purchases, retain projected losses and avoid rebilling historical work when planning from a resumed ledger. The standalone allocator no longer funds a tied decimal purchase or discounts a known additional expense along with a potential gain. Two end-to-end sessions stop before dispatch when the exact stage obligations consume the benefit or margin. Forecast reports retain ratios where amounts round for display.

**Implementation** — [`AllocationPolicy.forecast`](../../../src/librsi/resources/allocation.py#L155), [`Policy._value`](../../../src/librsi/sessions/policies.py#L139), [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280), [`AllocationPolicy._estimate`](../../../src/librsi/resources/allocation.py#L159), [`AllocationPolicy.choose`](../../../src/librsi/resources/allocation.py#L200), [`_discount`](../../../src/librsi/resources/allocation.py#L30), [`Policy._estimate`](../../../src/librsi/sessions/policies.py#L200), [`Investigation._options`](../../../src/librsi/sessions/rounds.py#L125), [`total`](../../../src/librsi/sessions/host.py#L46)

**Assertions** — [`test_ext_024_value`](../../../tests/test_spending_policies.py#L196), [`test_economic_risk_discount_does_not_reduce_losses`](../../../tests/test_spending_policies.py#L227), [`test_qualified_savings_reallocate_a_restored_budget_and_charge_only_new_work`](../../../tests/test_audit_controls.py#L194), [`test_zero_and_decimal_margins_hold_at_exact_break_even`](../../../tests/test_allocation_precision.py#L16), [`test_depth_discounts_only_gains_and_never_known_costs`](../../../tests/test_allocation_precision.py#L67), [`test_large_integer_traffic_gain_and_margin_ties_never_buy`](../../../tests/test_session_value_precision.py#L18), [`test_underflowing_surplus_requests_no_further_intervention`](../../../tests/test_session_value_precision.py#L53), [`test_risk_retains_adverse_costs_and_all_invoice_components`](../../../tests/test_session_value_precision.py#L77), [`test_session_rejects_full_obligation_before_dispatch_and_on_reopen`](../../../tests/test_session_value_precision.py#L100)

[Cited functions](graph.html#ECO-005) · 0 on candidate · 3 on earlier wheels only · 2 in archives only · 4 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 3 passed · 3 of 9 cited functions

[Historical records](graph.html#ECO-005) · 2 of 9 checks recorded · 0 with matching files

### ECO-006

**covered** · Earlier register verified · Evidence class S

Estimate remaining improvement potential and marginal returns. Nested accounting reconciles after restart without exceeding caps

The allocator bounds recent marginal value by remaining opportunity. Session forecasts estimate increments and conditional ceilings from observed gain and cost. Tests check a known saturation limit, withhold ceilings on noisy or unsupported histories and cap a resumed selector forecast at 0.1 per use. A one-pass history retains failed observations. The allocator caps mean net improvement before discounting the positive component.

**Implementation** — [`AllocationPolicy.forecast`](../../../src/librsi/resources/allocation.py#L155), [`forecast`](../../../src/librsi/sessions/forecast.py#L509), [`trajectory`](../../../src/librsi/sessions/forecast.py#L112), [`AllocationPolicy._estimate`](../../../src/librsi/resources/allocation.py#L159)

**Assertions** — [`test_ext_017_curve`](../../../tests/test_return_forecasts.py#L19), [`test_ext_018_forecast`](../../../tests/test_return_forecasts.py#L77), [`test_conditional_ceiling_requires_all_origins_and_supported_gains`](../../../tests/test_return_forecasts.py#L120), [`test_qualified_savings_reallocate_a_restored_budget_and_charge_only_new_work`](../../../tests/test_audit_controls.py#L194), [`test_depth_discounts_only_gains_and_never_known_costs`](../../../tests/test_allocation_precision.py#L67), [`test_consumable_records_keep_failures_and_require_real_traffic`](../../../tests/test_allocation_precision.py#L112)

[Cited functions](graph.html#ECO-006) · 0 on candidate · 1 on earlier wheels only · 3 in archives only · 2 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 6 cited functions

[Historical records](graph.html#ECO-006) · 3 of 6 checks recorded · 0 with matching files

### ECO-007

**covered** · Earlier register verified · Evidence class S

Estimate future utilization of improved procedures. Nested accounting reconciles after restart without exceeding caps

Utilization is estimated from recent equal-duration traffic and a planning horizon. Tests exclude an older high-traffic period, project 200 uses from the latest 80 and 120, and independently compute discounted future uses for a contextual selector. Recent traffic enters the calculation as a rational mean. A nonterminating mean and three discounted periods preserve exact break-even. A local decision now connects per-operation traffic to a prepared trial. The allocator retains the exact ratio of total observed work or self time to calls for the measured ceiling. The host chooses the horizon. Three independent billing requests create 153 recursive frames. At one cent of headroom per request the five-cent trial correctly holds at a projected loss of 4.7 cents. One fresh workflow can supply distinct metered opportunities. The elapsed-time screen separates self-time headroom from inclusive replay cost, uses the full call cap, and holds proposals with a longer verification horizon. The measured workflow can use the wall and ledger times from prior full dispatches as a conservative floor while keeping fresh groups, registration and prices. It separates startup states and checks the scope and trial structure. Across 48 local freight windows, the conservative floor improved all 36 matched estimates but missed nine settings passing the inclusive impact review. Seven of those would have repaid fixed deployment and only one repaid the batched advice path in this projection. A job may test and reprice one fixed setting under the original case and price requirements. An identical direct option prevents dispatch. Conditional routing and substitution cannot be exported through that handle.

**Implementation** — [`AllocationPolicy.forecast`](../../../src/librsi/resources/allocation.py#L155), [`ReuseEconomics.discounted_uses`](../../../src/librsi/contextual.py#L82), [`AllocationPolicy._estimate`](../../../src/librsi/resources/allocation.py#L159), [`prioritize`](../../../src/librsi/tuning/priorities.py#L115), [`TrialEstimate._ceiling`](../../../src/librsi/tuning/priorities.py#L64), [`TrialDecision.run`](../../../src/librsi/tuning/priorities.py#L93), [`_candidates`](../../../src/librsi/tuning/selection.py#L59), [`Opportunity.outer_calls`](../../../src/librsi/tuning/activity.py#L85), [`CaptureSet.prioritize`](../../../src/librsi/tuning/collection.py#L312), [`_prioritize`](../../../src/librsi/tuning/priorities.py#L148), [`shape`](../../../src/librsi/tuning/timing.py#L72), [`TrialDecision.timing`](../../../src/librsi/tuning/priorities.py#L83), [`pricing`](../../../docs/implementation/audit/freight/score.py#L65), [`_trial`](../../../docs/implementation/audit/freight/collect.py#L72), [`FollowUp.fixed_setting`](../../../src/librsi/tuning/followup.py#L159), [`PricedAdvice.fixed_setting`](../../../src/librsi/tuning/accounting.py#L146)

**Assertions** — [`test_allocator_reallocates_on_new_evidence_and_stops_unproductive_search`](../../../tests/test_resources.py#L228), [`test_contextual_economics`](../../../tests/test_contextual_recursion.py#L125), [`test_qualified_savings_reallocate_a_restored_budget_and_charge_only_new_work`](../../../tests/test_audit_controls.py#L194), [`test_integer_volumes_and_history_keep_the_last_spendable_unit`](../../../tests/test_allocation_precision.py#L35), [`test_nonterminating_mean_and_discount_do_not_authorize_a_tie`](../../../tests/test_allocation_precision.py#L89), [`test_declared_utility_requires_a_ceiling_and_retains_failed_history`](../../../tests/test_tuning_priorities.py#L121), [`test_measured_upper_bound_keeps_an_indivisible_unit_and_blocks_ties`](../../../tests/test_tuning_priorities.py#L145), [`test_profile_self_time_can_supply_a_cap_only_with_adequate_coverage`](../../../tests/test_tuning_priorities.py#L161), [`test_billing_profile_counts_one_use_for_each_collectible_request`](../../../tests/test_tuning_recursive_traffic.py#L51), [`test_recursive_measured_ceiling_and_pilot_history_use_the_same_call_unit`](../../../tests/test_tuning_recursive_traffic.py#L78), [`test_aggregate_recursion_keeps_raw_totals_and_breaks_ties_by_outer_volume`](../../../tests/test_tuning_recursive_traffic.py#L121), [`test_one_fresh_workflow_handles_nesting_recursion_and_independent_quotas`](../../../tests/test_tuning_collection.py#L68), [`test_measured_caps_host_prices_and_impact_horizon_can_reverse_the_ranking`](../../../tests/test_tuning_collection.py#L122), [`test_an_unfundable_quote_does_not_suppress_a_sibling`](../../../tests/test_tuning_collection.py#L298), [`test_screen_cannot_send_a_short_forecast_to_a_more_optimistic_review`](../../../tests/test_tuning_collection.py#L324), [`test_fixed_study_cost_must_survive_into_the_actual_impact_check`](../../../tests/test_tuning_collection.py#L348), [`test_costed_dispatch_reverses_a_fresh_offer_without_reusing_its_result`](../../../tests/test_tuning_timings.py#L75), [`test_changed_structure_or_runtime_requires_a_fresh_cost_estimate`](../../../tests/test_tuning_timings.py#L124), [`test_early_exit_cancellation_and_separate_dispatch_cannot_create_a_full_sample`](../../../tests/test_tuning_timings.py#L183), [`test_preserved_workflow_prices_misses_and_direct_comparison`](../../../tests/test_audit_freight.py#L13), [`test_an_absent_dispatch_or_unearned_learning_record_cannot_be_replayed`](../../../tests/test_audit_freight.py#L40), [`test_fixed_job_replays_the_prior_bill_and_one_unchanged_setting`](../../../tests/test_tuning_fixed_followup.py#L80), [`test_new_direct_winner_and_resealed_lookups_cannot_authorize_a_fixed_setting`](../../../tests/test_tuning_fixed_followup.py#L134), [`test_fixed_advice_rechecks_the_job_and_its_controls_after_accounting`](../../../tests/test_tuning_fixed_followup.py#L157), [`test_routes_substitutes_and_per_request_reviews_do_not_supply_a_constant`](../../../tests/test_tuning_fixed_followup.py#L191)

[Cited functions](graph.html#ECO-007) · 0 on candidate · 6 on earlier wheels only · 2 in archives only · 17 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 25 cited functions

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 5 passed · 5 of 25 cited functions

[Historical records](graph.html#ECO-007) · 2 of 25 checks recorded · 0 with matching files

### ECO-008

**covered** · Earlier register verified · Evidence class S

Implement adaptive resource allocation across targets and strategies. Nested accounting reconciles after restart without exceeding caps

The allocator ranks affordable rounds by expected net value. A restarted budget funds a cheaper predictor first, switches to selector tuning after failed evidence and permits no further purchase once both child accounts have spent the remaining balance. Selection now uses the unrounded figures for affordability, comparison with the minimum net, and ranking. Tests distinguish a tied amount from the next unit even above 2**53. A route that exceeds the remaining allowance by a small confirmation fee no longer displaces an affordable one. The funded route reaches qualification. A measured workload with two candidate trials selects the smaller workload because its expected net benefit is higher. A call cap, missing coverage, dropped observations, prior stagnation, or a failed qualification prevents further calls outside the approved trial. The decision correctly maximized its own forecast in a real database exercise but missed the better return by 53.65 MB in projected file volume. The independent review charges each plan for all 57 files it used. A separate paired pilot now charges all exploratory options before ranking an independent main trial. It cannot let a displayed tie or protected error through. On fresh generated file panels, paying for the pilot gained 49.65 MB over the ordinary forecast in one scenario. It lost to the better fixed rule in three. One held pilot still paid 4.73 MB. Version 2 caps the estimate at the observed gain per request. An uneven sample losing eleven units overall now blocks a positive per-group recommendation. Earlier receipts retain their original rule. The main result carries all measured pilot usage separately. Six projected uses at five units each fail to repay 32 calls, including 16 for the pilot. The same hold survives restart. The pilot screen uses the same root request denominator for current headroom and earlier per-use returns. The measured screen ranks only complete eligible windows, keeps declined alternatives unexecuted and includes declared setup and serving costs. Call estimates can severely understate cold startup and journal time. A previous full review counts even when it failed the impact check. Repricing applies the new clock rate once to the larger time estimate. Incomplete or cancelled trials, a cached result from direct dispatch, and conflicting duplicate history cannot supply a floor. The registered comparison includes 6,336 investigation calls and 36,864 service answers. Both policies lose to a known direct setting. The history policy reduces modeled investigation expense from 26.534 to 19.076 seconds on this sequence. A constant setting accrues no per-request advice charge. The v2 receipt requires its exact frequency and zero lookups. A 44-unit total on 80 calls reproduces across restart and an added 356 units at break-even forces fallback. On nine fresh jobs the fixed setting cleared the full clock against sorting three times and lost to a direct maximum three times. A known matching setting stopped all three later comparisons but had already incurred 396 calls. A verified use represents one group at its mean workload. The automatic screen caps each period by both observed outer calls and distinct completed groups from the second window. Eight inputs, eight duplicates, four groups and eight additional verification groups support only 400 uses at 100 periods. Every replay call is still priced. An all-held batch returns the reasons without starting an investigation. A separate price check keeps the call ceiling and scoped budgets of the one supported trial. The first installed checks on 54fa99a assumed two timed comparisons would reach qualification. Both stopped early. Controlled operation durations now test both the 16-call complete path and the 12-call refusal while retaining real dispatch and ledger clocks.

**Implementation** — [`AllocationPolicy.choose`](../../../src/librsi/resources/allocation.py#L200), [`AllocationPolicy.forecast`](../../../src/librsi/resources/allocation.py#L155), [`Ledger.remaining_cost_usd`](../../../src/librsi/resources/ledger.py#L229), [`AllocationPolicy._estimate`](../../../src/librsi/resources/allocation.py#L159), [`_discount`](../../../src/librsi/resources/allocation.py#L30), [`Policy._estimate`](../../../src/librsi/sessions/policies.py#L200), [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280), [`Investigation._options`](../../../src/librsi/sessions/rounds.py#L125), [`total`](../../../src/librsi/sessions/host.py#L46), [`prioritize`](../../../src/librsi/tuning/priorities.py#L115), [`TrialEstimate._ceiling`](../../../src/librsi/tuning/priorities.py#L64), [`TrialDecision.run`](../../../src/librsi/tuning/priorities.py#L93), [`_candidates`](../../../src/librsi/tuning/selection.py#L59), [`runtime-results.md`](../../../docs/implementation/audit/runtime-results.md), [`review`](../../../docs/implementation/audit/review_runtime.py#L193), [`ledger`](../../../docs/implementation/audit/review_runtime.py#L101), [`tuning-pilot.md`](../../../docs/tuning-pilot.md), [`design`](../../../src/librsi/tuning/_pilot_plan.py#L343), [`PilotStudy.run`](../../../src/librsi/tuning/pilot.py#L218), [`assess`](../../../src/librsi/tuning/_pilot_review.py#L49), [`forecasts`](../../../docs/implementation/audit/review_pilot.py#L153), [`_effect`](../../../src/librsi/tuning/_pilot_review.py#L23), [`_pilot_charge`](../../../src/librsi/autonomous/impact.py#L182), [`charged`](../../../src/librsi/tuning/_pilot_review.py#L119), [`_rates`](../../../src/librsi/tuning/_follow_plan.py#L128), [`_item`](../../../src/librsi/tuning/_pilot_plan.py#L265), [`collect_windows`](../../../src/librsi/tuning/_collection.py#L126), [`History.quote`](../../../src/librsi/tuning/timing.py#L217), [`Dispatch.finish`](../../../src/librsi/tuning/timing.py#L162), [`assess`](../../../docs/implementation/audit/freight/score.py#L174), [`_measure_requests`](../../../docs/implementation/audit/freight/collect.py#L33), [`_usage`](../../../src/librsi/tuning/_follow_verify.py#L163), [`_Measurement.observe`](../../../src/librsi/tuning/followup.py#L318), [`verify`](../../../docs/implementation/audit/freight/fixed.py#L55), [`run`](../../../examples/freight_job.py#L27), [`CaptureSet.prioritize`](../../../src/librsi/tuning/collection.py#L312), [`Capture._groups`](../../../src/librsi/tuning/capturing.py#L211), [`CaptureSet.prepare_many`](../../../src/librsi/tuning/collection.py#L221)

**Assertions** — [`test_allocator_reallocates_on_new_evidence_and_stops_unproductive_search`](../../../tests/test_resources.py#L228), [`test_qualified_savings_reallocate_a_restored_budget_and_charge_only_new_work`](../../../tests/test_audit_controls.py#L194), [`test_dollar_balance_can_only_narrow_funded_actions`](../../../tests/test_spending_policies.py#L99), [`test_zero_and_decimal_margins_hold_at_exact_break_even`](../../../tests/test_allocation_precision.py#L16), [`test_integer_volumes_and_history_keep_the_last_spendable_unit`](../../../tests/test_allocation_precision.py#L35), [`test_choose_uses_exact_returns_and_costs_before_display_rounding`](../../../tests/test_allocation_precision.py#L52), [`test_exact_net_order_and_strict_margin_survive_equal_display_values`](../../../tests/test_session_value_precision.py#L32), [`test_rank_exact_cost_per_success_before_stable_ties`](../../../tests/test_session_value_precision.py#L63), [`test_session_least_cost_distinguishes_small_confirmation_prices`](../../../tests/test_session_value_precision.py#L127), [`test_unaffordable_fractional_charge_cannot_displace_a_funded_route`](../../../tests/test_session_value_precision.py#L146), [`test_busiest_trial_loses_to_a_better_net_and_only_the_winner_runs`](../../../tests/test_tuning_priorities.py#L41), [`test_positive_forecast_does_not_weaken_qualification_or_retry_the_runner_up`](../../../tests/test_tuning_priorities.py#L75), [`test_inadequate_dropped_or_cancelled_work_cannot_consume_an_alternative`](../../../tests/test_tuning_priorities.py#L92), [`test_declared_utility_requires_a_ceiling_and_retains_failed_history`](../../../tests/test_tuning_priorities.py#L121), [`test_measured_upper_bound_keeps_an_indivisible_unit_and_blocks_ties`](../../../tests/test_tuning_priorities.py#L145), [`test_both_prices_and_every_loss_on_fresh_orders`](../../../tests/test_audit_storage_panel.py#L8), [`test_cannot_hide_a_file_or_rewrite_the_original_decision`](../../../tests/test_audit_storage_panel.py#L46), [`test_prices_all_pilots_then_runs_only_one_fresh_comparison`](../../../tests/test_tuning_pilot.py#L79), [`test_call_and_cost_caps_are_inclusive_and_apply_before_sampling`](../../../tests/test_tuning_pilot.py#L148), [`test_ceiling_tie_and_historical_failures_leave_the_pilot_unstarted`](../../../tests/test_tuning_pilot.py#L169), [`test_per_use_price_and_measured_work_keep_exact_large_unit`](../../../tests/test_tuning_pilot.py#L297), [`test_priced_screen_can_earn_its_cost_or_decline_at_a_loss`](../../../tests/test_audit_pilot_results.py#L11), [`test_reordering_omission_or_optimistic_repricing_cannot_pass_review`](../../../tests/test_audit_pilot_results.py#L49), [`test_request_losses_veto_a_positive_group_estimate`](../../../tests/test_tuning_pilot_review.py#L72), [`test_request_ceiling_and_decimal_conversion_keep_the_exact_tie`](../../../tests/test_tuning_pilot_review.py#L87), [`test_v1_verifies_the_original_group_only_decision`](../../../tests/test_tuning_pilot_review.py#L103), [`test_charging_the_whole_pilot_reverses_a_favorable_followup`](../../../tests/test_tuning_pilot_charges.py#L50), [`test_impact_can_hold_on_pilot_cost_and_cannot_be_repriced_into_approval`](../../../tests/test_tuning_pilot_charges.py#L93), [`test_abandoned_measurements_carry_actual_spend_into_independent_main`](../../../tests/test_tuning_pilot_charges.py#L190), [`test_recursive_measured_ceiling_and_pilot_history_use_the_same_call_unit`](../../../tests/test_tuning_recursive_traffic.py#L78), [`test_measured_caps_host_prices_and_impact_horizon_can_reverse_the_ranking`](../../../tests/test_tuning_collection.py#L122), [`test_no_second_dispatch_or_leaked_rows_after_cancellation`](../../../tests/test_tuning_collection.py#L222), [`test_omissions_in_one_window_do_not_contaminate_another`](../../../tests/test_tuning_collection.py#L277), [`test_fixed_study_cost_must_survive_into_the_actual_impact_check`](../../../tests/test_tuning_collection.py#L348), [`test_costed_dispatch_reverses_a_fresh_offer_without_reusing_its_result`](../../../tests/test_tuning_timings.py#L75), [`test_a_full_held_review_counts_time_once_at_the_new_rate`](../../../tests/test_tuning_timings.py#L158), [`test_early_exit_cancellation_and_separate_dispatch_cannot_create_a_full_sample`](../../../tests/test_tuning_timings.py#L183), [`test_only_distinct_compatible_well_formed_history_can_set_a_floor`](../../../tests/test_tuning_timings.py#L212), [`test_preserved_workflow_prices_misses_and_direct_comparison`](../../../tests/test_audit_freight.py#L13), [`test_an_absent_dispatch_or_unearned_learning_record_cannot_be_replayed`](../../../tests/test_audit_freight.py#L40), [`test_the_sql_oracle_checks_order_corrections_ties_and_negative_charges`](../../../tests/test_audit_freight.py#L58), [`test_fixed_job_replays_the_prior_bill_and_one_unchanged_setting`](../../../tests/test_tuning_fixed_followup.py#L80), [`test_new_direct_winner_and_resealed_lookups_cannot_authorize_a_fixed_setting`](../../../tests/test_tuning_fixed_followup.py#L134), [`test_fixed_review_stops_after_a_cancelled_application_call`](../../../tests/test_tuning_fixed_followup.py#L171), [`test_all_nine_jobs_retain_their_original_costs_and_strongest_control`](../../../tests/test_audit_freight_jobs.py#L26), [`test_different_clock_comparator_or_proposal_cannot_explain_the_same_handoff`](../../../tests/test_audit_freight_jobs.py#L78), [`test_group_horizon_does_not_spend_verification_or_repeat_calls`](../../../tests/test_tuning_group_prices.py#L15), [`test_quota_and_smaller_profile_can_each_limit_group_support`](../../../tests/test_tuning_group_prices.py#L61), [`test_unpriced_workload_still_forecasts_outer_invocations`](../../../tests/test_tuning_group_prices.py#L79), [`test_prepare_supported_five_percent_operation_and_explain_held_leaders`](../../../tests/test_tuning_batch_plan.py#L96), [`test_all_held_plan_keeps_conflicts_missing_data_and_overrides`](../../../tests/test_tuning_batch_plan.py#L162), [`test_checked_prices_and_sparse_evidence_do_not_expand_permission`](../../../tests/test_tuning_batch_plan.py#L190), [`test_unavailable_plans_report_native_blockers_without_execution`](../../../tests/test_tuning_batch_plan.py#L229), [`test_costlier_candidate_stops_before_qualification_and_has_no_full_timing`](../../../tests/test_tuning_batch_plan.py#L144)

[Cited functions](graph.html#ECO-008) · 0 on candidate · 19 on earlier wheels only · 2 in archives only · 33 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 5 passed · 5 of 54 cited functions

[Installed cases](evidence/installed-61d6206.json) · 61d6206 · 3 passed · 3 of 54 cited functions

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 11 passed · 11 of 54 cited functions

[Historical records](graph.html#ECO-008) · 2 of 54 checks recorded · 0 with matching files

### ECO-009

**covered** · Earlier register verified · Evidence class S

Identify opportunities to replace expensive procedures with cheaper equivalents. Nested accounting reconciles after restart without exceeding caps

Component deletions identify a candidate saving nine cost units with zero measured quality loss and leave the serving version intact. Tests exclude inadmissible substitutions and give a qualified saving economic credit while an unqualified claim produces no gain.

**Implementation** — [`investigate_components`](../../../src/librsi/lifecycle/components.py#L32), [`Return.value`](../../../src/librsi/resources/allocation.py#L72), [`AllocationPolicy.forecast`](../../../src/librsi/resources/allocation.py#L155)

**Assertions** — [`test_complete_component_study_preserves_interactions_and_measures_cost_separately`](../../../tests/test_managed_lifecycle.py#L225), [`test_tolerance_cannot_override_inadmissibility_or_unpaired_substitution`](../../../tests/test_components.py#L68), [`test_qualified_savings_reallocate_a_restored_budget_and_charge_only_new_work`](../../../tests/test_audit_controls.py#L194)

[Cited functions](graph.html#ECO-009) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#ECO-009) · 2 of 3 checks recorded · 0 with matching files

### ECO-010

**covered** · Earlier register verified · Evidence class S

Support checkpointing and continuation of valuable incomplete investigations. Nested accounting reconciles after restart without exceeding caps

Search recovery replays observations and restores pending tickets under the original invoices. Tests complete a partially observed parallel batch without new charges, reject work on stopped branches and resume a qualified selector decision from its saved digest with an exact evaluation count. Search now rejects a late score from a cancelled or expired branch while preserving the charge and a previously saved peer answer. Replay preserves earlier attempt identities. A second cycle uses only the unspent actual balance.

**Implementation** — [`Ledger.checkpoint`](../../../src/librsi/resources/ledger.py#L390), [`Ledger.resume`](../../../src/librsi/resources/ledger.py#L416), [`SearchSession._restore`](../../../src/librsi/search/engine.py#L160), [`SearchSession._issue`](../../../src/librsi/search/engine.py#L297), [`Journal.save`](../../../src/librsi/autonomous/journal.py#L443), [`SearchSession._completed`](../../../src/librsi/search/engine.py#L314), [`ImprovementBudget._allocation`](../../../src/librsi/improvement/records.py#L103), [`next_improvement_action`](../../../src/librsi/improvement/replay.py#L21)

**Assertions** — [`test_interrupt_pending_provider_restores_exact_ticket_and_last_charge`](../../../tests/test_search_engine.py#L421), [`test_resume_partly_completed_parallel_batch`](../../../tests/test_search_engine.py#L455), [`test_interrupted_search_never_reissues_work_from_a_stopped_branch`](../../../tests/test_audit_controls.py#L117), [`test_contextual_profile`](../../../tests/test_contextual_profile.py#L24), [`test_final_score_from_a_stopped_strategy_is_neither_applied_nor_saved`](../../../tests/test_search_branch_completion.py#L20), [`test_manual_tell_after_parent_cancellation_does_not_update_portfolio`](../../../tests/test_search_branch_completion.py#L67), [`test_previously_saved_peer_answer_survives_later_branch_cancellation`](../../../tests/test_search_branch_completion.py#L80), [`test_named_charges_round_trip_without_hiding_a_unit_or_billing_twice`](../../../tests/test_ledger_invoices.py#L15), [`test_prior_quoted_attempt_remains_identifiable_and_replayable`](../../../tests/test_improvement_amounts.py#L66), [`test_second_cycle_takes_its_remainder_from_real_charges`](../../../tests/test_improvement_amounts.py#L156)

[Cited functions](graph.html#ECO-010) · 0 on candidate · 2 on earlier wheels only · 3 in archives only · 5 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 1 passed · 1 of 10 cited functions

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 2 passed · 1 of 10 cited functions

[Historical records](graph.html#ECO-010) · 3 of 10 checks recorded · 0 with matching files

### ECO-011

**covered** · Earlier register verified · Evidence class S

Terminate unproductive investigations under explicit policies. Nested accounting reconciles after restart without exceeding caps

Explicit patience and value rules withhold funding after repeated failures. Tests stop a constant-score search at four trials, check two successive low-return bounds and redirect a recovered budget to another strategy when the first one stalls. The stop rule keeps a failed round even when the caller supplies a single-use iterator. It withholds additional budget at exact break-even.

**Implementation** — [`AllocationPolicy.forecast`](../../../src/librsi/resources/allocation.py#L155), [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`AllocationPolicy._estimate`](../../../src/librsi/resources/allocation.py#L159)

**Assertions** — [`test_allocator_reallocates_on_new_evidence_and_stops_unproductive_search`](../../../tests/test_resources.py#L228), [`test_qualified_savings_reallocate_a_restored_budget_and_charge_only_new_work`](../../../tests/test_audit_controls.py#L194), [`test_ext_019_diminishing`](../../../tests/test_return_forecasts.py#L133), [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_zero_and_decimal_margins_hold_at_exact_break_even`](../../../tests/test_allocation_precision.py#L16), [`test_consumable_records_keep_failures_and_require_real_traffic`](../../../tests/test_allocation_precision.py#L112)

[Cited functions](graph.html#ECO-011) · 1 on candidate · 1 on earlier wheels only · 2 in archives only · 2 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 6 cited functions

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 6 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 6 cited functions

[Historical records](graph.html#ECO-011) · 3 of 6 checks recorded · 0 with matching files

### ECO-012

**covered** · Earlier register verified · Evidence class S

Optimize the economic value of recursive improvement itself. Nested accounting reconciles after restart without exceeding caps

Recursive evaluation subtracts nested work from utility, reserves the outer comparison and credits only the final downstream gain. Tests charge infeasible and lifted work, decline negative-value investigations and recover an economically justified selector choice with its prior invoice. Discounting the positive component preserves the full recurring expense. Very deep discount powers use bounded precision with downward rounding. A short horizon can rule out a charged search before opening held-out work. Reported repayment now preserves sub-unit decimal tariffs even when the underlying scores are very large.

**Implementation** — [`evaluate_selector`](../../../src/librsi/recursion.py#L358), [`optimize_selector`](../../../src/librsi/recursion.py#L543), [`optimize_contextual`](../../../src/librsi/contextual.py#L457), [`AllocationPolicy.forecast`](../../../src/librsi/resources/allocation.py#L155), [`AllocationPolicy._estimate`](../../../src/librsi/resources/allocation.py#L159), [`AllocationPolicy.choose`](../../../src/librsi/resources/allocation.py#L200), [`_discount`](../../../src/librsi/resources/allocation.py#L30), [`_forecast`](../../../src/librsi/contextual.py#L219)

**Assertions** — [`test_reserve_outer_comparison_before_lifting_and_count_only_outer_gain`](../../../tests/test_recursive_optimization.py#L123), [`test_feasibility_comes_before_cost_adjusted_gain_and_failed_work_is_charged`](../../../tests/test_recursive_optimization.py#L173), [`test_contextual_economics`](../../../tests/test_contextual_recursion.py#L125), [`test_contextual_profile`](../../../tests/test_contextual_profile.py#L24), [`test_qualified_savings_reallocate_a_restored_budget_and_charge_only_new_work`](../../../tests/test_audit_controls.py#L194), [`test_depth_discounts_only_gains_and_never_known_costs`](../../../tests/test_allocation_precision.py#L67), [`test_nonterminating_mean_and_discount_do_not_authorize_a_tie`](../../../tests/test_allocation_precision.py#L89), [`test_below_integer_cutoff_still_preserves_recurring_costs`](../../../tests/test_probe_settlement.py#L110), [`test_exact_forecast_can_decline_before_opening_development`](../../../tests/test_probe_settlement.py#L146)

[Cited functions](graph.html#ECO-012) · 1 on candidate · 1 on earlier wheels only · 3 in archives only · 4 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 9 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 9 cited functions

[Historical records](graph.html#ECO-012) · 4 of 9 checks recorded · 0 with matching files

## B11 · Recursive optimization

### RSI-001

**covered** · Earlier register verified · Evidence class S

Inventory and expose eligible libRSI components as improvement targets. Bounded downstream competition on unseen cases, prior fallback, no self-approval

The component factory checks a fixed inventory and rejects authorization as a target. Tests verify that a reviewed search selector affects a later task and ordinary learned priors leave the serving selector unchanged. Explicit host bindings now cover all 18 other tunable roles. Native search and experimental design revisions competed, qualified independently and served after restart. A protected loss restored only the affected search policy. Duplicate alternatives cannot fill both slots. The host must isolate and version callback semantics.

**Implementation** — [`RSI.component`](../../../src/librsi/autonomous/client.py#L114), [`RSI.search_selector`](../../../src/librsi/autonomous/client.py#L109), [`_selector`](../../../src/librsi/autonomous/engine.py#L48), [`inventory`](../../../src/librsi/component_tuning.py#L55), [`ComponentBinding.target`](../../../src/librsi/component_tuning.py#L277), [`ComponentBinding.compete`](../../../src/librsi/component_tuning.py#L333), [`ComponentBinding.execute`](../../../src/librsi/component_tuning.py#L312), [`ComponentBinding.monitor`](../../../src/librsi/component_tuning.py#L375), [`run`](../../../examples/component_tuning.py#L116), [`component-tuning.md`](../../../docs/component-tuning.md)

**Assertions** — [`test_verified_internal_selector_is_reused_by_new_search`](../../../tests/test_autonomous.py#L427), [`test_adaptive_selector_recovers_compatible_rewards_and_keeps_authority_separate`](../../../tests/test_autonomous.py#L408), [`test_function_and_expression_are_measured_via_the_same_interface`](../../../tests/test_autonomous.py#L133), [`test_two_native_components_verify_serve_and_restore_only_the_affected_prior`](../../../tests/test_audit_components.py#L31), [`test_inventory_reserves_the_native_selector_and_excludes_protected_roles`](../../../tests/test_audit_components.py#L110), [`test_proposal_claims_cannot_approve_a_losing_development_evaluator`](../../../tests/test_audit_components.py#L153), [`test_authorization_overlap_and_budget_checks_precede_any_component_call`](../../../tests/test_audit_components.py#L202), [`test_native_program_revisions_pin_the_actual_code_and_protected_interface`](../../../tests/test_audit_components.py#L292), [`test_aliases_cannot_fill_both_native_finalist_slots`](../../../tests/test_audit_components.py#L192)

[Cited functions](graph.html#RSI-001) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 6 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 9 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 9 cited functions

[Historical records](graph.html#RSI-001) · 3 of 9 checks recorded · 0 with matching files

### RSI-002

**covered** · Earlier register verified · Evidence class S

Establish native versioned representations of internal reasoning programs. Bounded downstream competition on unseen cases, prior fallback, no self-approval

Procedure snapshots encode stage identities, executable definitions and revision parents. Tests reconstruct the native snapshot, identify the sole revised stage, run a permission-checked reasoning program and recover a generated selector method by content identity.

**Implementation** — [`Procedure.snapshot`](../../../src/librsi/representations/procedure.py#L172), [`Procedure.revise`](../../../src/librsi/representations/procedure.py#L187), [`jaz_program`](../../../src/librsi/reasoning/jaz/program.py#L79), [`Hybrid.name`](../../../src/librsi/search/portfolio.py#L100)

**Assertions** — [`test_typed_snapshots_changes_and_compatible_substitution`](../../../tests/test_procedures.py#L35), [`test_jaz_procedures_proposals_and_generated_strategy`](../../../tests/test_jaz.py#L179), [`test_generated_hybrid_competes_against_fixed_search_on_unseen_tasks`](../../../tests/test_audit_lifecycle.py#L185)

[Cited functions](graph.html#RSI-002) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#RSI-002) · 2 of 3 checks recorded · 0 with matching files

### RSI-003

**covered** · Earlier register verified · Evidence class N

Implement recursive improvement requests using the existing self-change workflow. Bounded downstream competition on unseen cases, prior fallback, no self-approval

The internal selector target reaches the ordinary self-change workflow through the adaptive learning bridge. Tests require an approval tied to the application and version-two verification, confirm that disabled activation has no effect and observe the reviewed selector on a subsequent task.

**Implementation** — [`govern`](../../../src/librsi/autonomous/qualification.py#L216), [`recurse`](../../../src/librsi/facade/learning_workflows.py#L220), [`RSIWorkflow.start`](../../../src/librsi/rsi/workflow.py#L261), [`SelfChangePolicy.approval`](../../../src/librsi/rsi/policy.py#L79)

**Assertions** — [`test_verified_internal_selector_is_reused_by_new_search`](../../../tests/test_autonomous.py#L427), [`test_accepted_self_change_uses_approval_bound_ordinary_application`](../../../tests/test_block17_self_change_governance.py#L131), [`test_activation_disabled_runs_every_gate_without_target_effect`](../../../tests/test_block17_self_change_governance.py#L104)

[Cited functions](graph.html#RSI-003) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#RSI-003) · 3 of 3 checks recorded · 0 with matching files

### RSI-004

**covered** · Earlier register verified · Evidence class S

Support nested improvement experiments under shared budgets. Bounded downstream competition on unseen cases, prior fallback, no self-approval

Each nested selector runs against a child ledger after reserving the parent's full comparison. Tests show one level at a cap of 75 and two at 76, account for all 52 evaluations actually spent and reject an underfunded lifted trial before dispatch.

**Implementation** — [`optimize_selector`](../../../src/librsi/recursion.py#L543), [`evaluate_selector`](../../../src/librsi/recursion.py#L358), [`_selector`](../../../src/librsi/autonomous/engine.py#L48)

**Assertions** — [`test_reserve_outer_comparison_before_lifting_and_count_only_outer_gain`](../../../tests/test_recursive_optimization.py#L123), [`test_recursive_arms_and_stopping_policy_are_charged_under_one_cap`](../../../tests/test_autonomous.py#L221), [`test_feasibility_comes_before_cost_adjusted_gain_and_failed_work_is_charged`](../../../tests/test_recursive_optimization.py#L173)

[Cited functions](graph.html#RSI-004) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#RSI-004) · 3 of 3 checks recorded · 0 with matching files

### RSI-005

**covered** · Earlier register verified · Evidence class N

Evaluate improvements according to downstream target outcomes. Bounded downstream competition on unseen cases, prior fallback, no self-approval

The selector earns realized best feasible gain less evaluation cost. Tests reconstruct utility from downstream probes on unseen tasks, charge a failed constraint despite a large primary score and give zero improvement credit to a secondary regression.

**Implementation** — [`evaluate_selector`](../../../src/librsi/recursion.py#L358), [`Survey.selector_scores`](../../../src/librsi/autonomous/qualification.py#L89), [`_selector`](../../../src/librsi/autonomous/engine.py#L48)

**Assertions** — [`test_real_selector_competition_separates_development_from_unseen_tasks`](../../../tests/test_recursive_optimization.py#L61), [`test_feasibility_comes_before_cost_adjusted_gain_and_failed_work_is_charged`](../../../tests/test_recursive_optimization.py#L173), [`test_secondary_loss_never_earns_recursive_or_transfer_credit`](../../../tests/test_exchange_lifecycle.py#L426)

[Cited functions](graph.html#RSI-005) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#RSI-005) · 3 of 3 checks recorded · 0 with matching files

### RSI-006

**covered** · Earlier register verified · Evidence class N

Compare revised improvement strategies against previous implementations. Bounded downstream competition on unseen cases, prior fallback, no self-approval

The incumbent and frozen revision run on matched seeds and budgets. Tests recompute paired effects, reject a positive mean with a negative lower bound, keep the incumbent on rejection and prevent using the failed panel to choose a different revision.

**Implementation** — [`optimize_selector`](../../../src/librsi/recursion.py#L543), [`evaluate_selector`](../../../src/librsi/recursion.py#L358), [`optimize_contextual`](../../../src/librsi/contextual.py#L457)

**Assertions** — [`test_real_selector_competition_separates_development_from_unseen_tasks`](../../../tests/test_recursive_optimization.py#L61), [`test_contextual_qualification`](../../../tests/test_contextual_recursion.py#L78), [`test_rejection_never_uses_a_holdout_to_select_an_alternative`](../../../tests/test_contextual_recursion.py#L283)

[Cited functions](graph.html#RSI-006) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#RSI-006) · 3 of 3 checks recorded · 0 with matching files

### RSI-007

**covered** · Earlier register verified · Evidence class S

Support independent historical, forward and held-out qualification. Bounded downstream competition on unseen cases, prior fallback, no self-approval

The native gates distinguish historical evaluation and forward shadow. Tests reject a reused historical batch, exercise independent qualification and confirmation panels with disjoint training identities and verify a publication with zero repeated verification cases.

**Implementation** — [`SelfChangeGovernanceResult.__post_init__`](../../../src/librsi/rsi/records.py#L552), [`govern`](../../../src/librsi/autonomous/qualification.py#L216), [`optimize_contextual`](../../../src/librsi/contextual.py#L457)

**Assertions** — [`test_historical_batch_cannot_be_reused_as_forward_shadow`](../../../tests/test_block17_self_change_governance.py#L396), [`test_contextual_qualification`](../../../tests/test_contextual_recursion.py#L78), [`test_contextual_isolation`](../../../tests/test_contextual_recursion.py#L220), [`test_native_publication_recovery_monitoring_and_requalification`](../../../tests/test_autonomous.py#L260)

[Cited functions](graph.html#RSI-007) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#RSI-007) · 4 of 4 checks recorded · 0 with matching files

### RSI-008

**covered** · Earlier register verified · Evidence class N

Preserve rollback capability across recursive changes. Bounded downstream competition on unseen cases, prior fallback, no self-approval

An unqualified selector leaves the prior parameters intact. After a self-change application, tests check the host and result both return to the exact baseline on failed verification and that rollback failure leaves authoritative state unknown.

**Implementation** — [`optimize_selector`](../../../src/librsi/recursion.py#L543), [`SelfChangePolicy.result_fields`](../../../src/librsi/rsi/policy.py#L133), [`LearningHost.apply`](../../../src/librsi/facade/learning_host.py#L406), [`Lifecycle.monitor`](../../../src/librsi/lifecycle/controller.py#L604)

**Assertions** — [`test_real_selector_competition_separates_development_from_unseen_tasks`](../../../tests/test_recursive_optimization.py#L61), [`test_failed_post_activation_verification_rolls_back_exactly`](../../../tests/test_block17_self_change_governance.py#L162), [`test_failed_rollback_never_claims_an_authoritative_state`](../../../tests/test_block17_self_change_governance.py#L184)

[Cited functions](graph.html#RSI-008) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#RSI-008) · 3 of 3 checks recorded · 0 with matching files

### RSI-009

**covered** · Earlier register verified · Evidence class S

Detect recursive cycles, self-confirmation and unproductive escalation. Bounded downstream competition on unseen cases, prior fallback, no self-approval

Selector studies reject repeated child identities across and within recursive chains before spending, block self-review and stop before opening held-out tasks on insufficient gain. Tests cover different wrappers with a common child. The host must still identify unrelated names that conceal the same data.

**Implementation** — [`optimize_selector`](../../../src/librsi/recursion.py#L543), [`SelfChangeReview.__post_init__`](../../../src/librsi/rsi/records.py#L501), [`optimize_contextual`](../../../src/librsi/contextual.py#L457)

**Assertions** — [`test_freeze_baseline_and_reject_incomplete_or_overlapping_splits`](../../../tests/test_recursive_optimization.py#L221), [`test_same_actor_review_is_rejected_before_runtime_transition`](../../../tests/test_block17_self_change_governance.py#L356), [`test_stops_without_spending_protected_allowance_or_exposing_unseen_work`](../../../tests/test_recursive_optimization.py#L149), [`test_contextual_isolation`](../../../tests/test_contextual_recursion.py#L220), [`test_recursive_panels_reject_shared_children_before_spending`](../../../tests/test_audit_lifecycle.py#L246)

[Cited functions](graph.html#RSI-009) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#RSI-009) · 4 of 5 checks recorded · 0 with matching files

### RSI-010

**covered** · Earlier register verified · Evidence class S

Determine the appropriate depth of recursive investigation dynamically. Bounded downstream competition on unseen cases, prior fallback, no self-approval

The controller determines feasible depth from the current evidence, available evaluations and optional ceiling. Tests cross the exact threshold for a second level, enforce a one-level ceiling and spend nothing when the outer comparison cannot be funded.

**Implementation** — [`optimize_selector`](../../../src/librsi/recursion.py#L543), [`_minimum_cost`](../../../src/librsi/recursion.py#L518), [`SelectorProblem.lift`](../../../src/librsi/recursion.py#L184)

**Assertions** — [`test_reserve_outer_comparison_before_lifting_and_count_only_outer_gain`](../../../tests/test_recursive_optimization.py#L123), [`test_stops_without_spending_protected_allowance_or_exposing_unseen_work`](../../../tests/test_recursive_optimization.py#L149), [`test_recursive_arms_and_stopping_policy_are_charged_under_one_cap`](../../../tests/test_autonomous.py#L221)

[Cited functions](graph.html#RSI-010) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#RSI-010) · 3 of 3 checks recorded · 0 with matching files

### RSI-011

**covered** · Earlier register verified · Evidence class S

Enable autonomous development of new internal algorithms. Bounded downstream competition on unseen cases, prior fallback, no self-approval

The internal portfolio develops bounded search expressions from observed results and can reuse a generated strategy. Tests execute a synthesized rule on a prior trial, compete a newly generated hybrid against fixed search on fresh tasks and keep development history separate from persistent selector authority.

**Implementation** — [`_invent`](../../../src/librsi/search/portfolio.py#L134), [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254), [`DiscoveredStrategy.propose`](../../../src/librsi/reasoning/jaz/program.py#L59), [`_retained`](../../../src/librsi/autonomous/engine.py#L390)

**Assertions** — [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_jaz_procedures_proposals_and_generated_strategy`](../../../tests/test_jaz.py#L179), [`test_generated_hybrid_competes_against_fixed_search_on_unseen_tasks`](../../../tests/test_audit_lifecycle.py#L185), [`test_adaptive_selector_recovers_compatible_rewards_and_keeps_authority_separate`](../../../tests/test_autonomous.py#L408)

[Cited functions](graph.html#RSI-011) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 4 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#RSI-011) · 3 of 4 checks recorded · 0 with matching files

### RSI-012

**covered** · Earlier register verified · Evidence class S

Maintain independently enforced authorization and evaluation boundaries. Bounded downstream competition on unseen cases, prior fallback, no self-approval

The independent reviewer reads sealed measurements and governance binds the approved application. Tests reject the candidate author's review, run the gates with activation disabled, reject an unauthorized publication and check that verification cannot be downgraded. A repeated external submission revalidates authority and the full payload before returning the same forward action. Changed evaluation content or a stale target is rejected.

**Implementation** — [`SelfChangeReview.__post_init__`](../../../src/librsi/rsi/records.py#L501), [`SelfChangePolicy.approval`](../../../src/librsi/rsi/policy.py#L79), [`_IndependentReview.review`](../../../src/librsi/autonomous/qualification.py#L173), [`Lifecycle.adopt`](../../../src/librsi/lifecycle/controller.py#L321), [`RSIWorkflow.submit`](../../../src/librsi/rsi/workflow.py#L374), [`action_record`](../../../src/librsi/_operation.py#L41)

**Assertions** — [`test_same_actor_review_is_rejected_before_runtime_transition`](../../../tests/test_block17_self_change_governance.py#L356), [`test_activation_disabled_runs_every_gate_without_target_effect`](../../../tests/test_block17_self_change_governance.py#L104), [`test_accepted_self_change_uses_approval_bound_ordinary_application`](../../../tests/test_block17_self_change_governance.py#L131), [`test_only_verified_native_publication_can_change_serving_revision`](../../../tests/test_managed_lifecycle.py#L30), [`test_external_submission_reuses_its_own_evaluation_and_revalidates_on_retry`](../../../tests/test_submission_replay.py#L49), [`test_stale_meta_target_rejects_start_and_submission`](../../../tests/test_block17_self_change_governance.py#L298)

[Cited functions](graph.html#RSI-012) · 1 on candidate · 0 on earlier wheels only · 5 in archives only · 0 unobserved

[Installed cases](evidence/installed-b28c087.json) · b28c087 · 1 passed · 1 of 6 cited functions

[Historical records](graph.html#RSI-012) · 5 of 6 checks recorded · 0 with matching files

### RSI-013

**covered** · Earlier register verified · Evidence class N

Measure cumulative improvement across successive generations. Bounded downstream competition on unseen cases, prior fallback, no self-approval

Cumulative gain reports the accepted outer effect for one study and zero after rejection. Tests exclude nested gains from that number and show a reviewed selector serving a later task. The registered study compares both snapshots against the initial selector and charges both attempts. Neither snapshot qualified. A separate engineered fixture actually adopts two reviewed policies and measures both against the same original on 36 fresh tasks. Recomputing all probes finds eight earlier gains lost in the mixed panel. The second revision retains 0.778 net quality points after all measured work at the illustrative prices. No general transfer claim follows.

**Implementation** — [`RecursiveStudy.cumulative_gain`](../../../src/librsi/recursion.py#L530), [`_selector`](../../../src/librsi/autonomous/engine.py#L48), [`RSI.history`](../../../src/librsi/autonomous/client.py#L453), [`summarize`](../../../benchmarks/recursion/analysis.py#L181), [`run`](../../../examples/selector_generations.py#L104), [`_panel`](../../../examples/selector_generations.py#L77)

**Assertions** — [`test_reserve_outer_comparison_before_lifting_and_count_only_outer_gain`](../../../tests/test_recursive_optimization.py#L123), [`test_real_selector_competition_separates_development_from_unseen_tasks`](../../../tests/test_recursive_optimization.py#L61), [`test_verified_internal_selector_is_reused_by_new_search`](../../../tests/test_autonomous.py#L427), [`test_measured_recursion_pays_for_attempts_and_reports_all_32_controls`](../../../tests/test_audit_reuse.py#L92), [`test_successive_adoptions_recover_independent_native_reviews_and_fallbacks`](../../../tests/test_audit_selector_generations.py#L27), [`test_remeasure_against_fixed_initial_after_all_costs_and_detect_forgetting`](../../../tests/test_audit_selector_generations.py#L83), [`test_synthetic_study_cannot_change_an_existing_profile`](../../../tests/test_audit_selector_generations.py#L145)

[Cited functions](graph.html#RSI-013) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 4 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 7 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 7 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 7 cited functions

[Historical records](graph.html#RSI-013) · 3 of 7 checks recorded · 0 with matching files

### RSI-014

**covered** · Earlier register verified · Evidence class B

Establish cross-domain recursive improvement benchmarks. Bounded downstream competition on unseen cases, prior fallback, no self-approval

The benchmark invokes selector optimization under a bounded allowance. Tests check separate evidence stages per workload family, compare charged discovery on a transfer task and regenerate all arms for a numerical task. A separate selector study checks that a recommendation leaves serving authority unchanged. Full deterministic regeneration matched all 11,520 downstream job decisions and scores across three new implementations. The registered comparison charges both rejected rounds and uses separate source, qualification and monitoring samples.

**Implementation** — [`optimize_selector`](../../../src/librsi/recursion.py#L543), [`evaluate_selector`](../../../src/librsi/recursion.py#L358), [`_calibrate`](../../../benchmarks/study.py#L78), [`run`](../../../benchmarks/qualification.py#L67), [`execute`](../../../benchmarks/recursion/run.py#L178), [`replay`](../../../benchmarks/recursion/analysis.py#L249), [`recheck`](../../../docs/implementation/audit/recheck_reuse.py#L374), [`assess_reuse`](../../../src/librsi/reuse.py#L170)

**Assertions** — [`test_every_workload_has_matched_inputs_and_separate_admission_and_final_splits`](../../../tests/test_qualification_benchmark.py#L27), [`test_reuse_and_masked_control_pay_identical_discovery_costs`](../../../tests/test_qualification_benchmark.py#L62), [`test_full_arm_set_can_be_regenerated_and_is_hash_checked`](../../../tests/test_qualification_benchmark.py#L117), [`test_two_level_selector_study_replays_and_obeys_independent_decision`](../../../tests/test_search_examples.py#L47), [`test_measured_recursion_pays_for_attempts_and_reports_all_32_controls`](../../../tests/test_audit_reuse.py#L92), [`test_reuse_payments_match_and_memory_flows_from_development_only`](../../../tests/test_audit_reuse.py#L34), [`test_stalled_search_reinvests_exact_remainder_without_repeated_configurations`](../../../tests/test_audit_reuse.py#L70), [`test_reuse_archive_reconciles_all_effects_and_rejects_altered_claims`](../../../tests/test_audit_recheck_reuse.py#L21)

[Cited functions](graph.html#RSI-014) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 4 unobserved

[Historical records](graph.html#RSI-014) · 4 of 8 checks recorded · 0 with matching files

## B13 · Symbolic verification

### SYM-001

**covered** · Earlier register verified · Evidence class S

Integrate SymPy expressions as computational targets and intermediate representations. Demonstrate exact simplification and reject invalid substitutions with witnesses

Expression constructs a SymPy term and a versioned procedure with the same signature. Tests execute both quadratic revisions on three inputs, compare their outputs and parent snapshot, and deny a rewrite at a denominator witness.

**Implementation** — [`Expression.__post_init__`](../../../src/librsi/symbolic/algebra.py#L168), [`Expression.procedure`](../../../src/librsi/symbolic/algebra.py#L199), [`Certificate.replacement`](../../../src/librsi/symbolic/verification.py#L80)

**Assertions** — [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19), [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54)

[Cited functions](graph.html#SYM-001) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 2 cited functions

[Historical records](graph.html#SYM-001) · 2 of 2 checks recorded · 0 with matching files

### SYM-002

**covered** · Earlier register verified · Evidence class S

Support symbolic simplification, substitution and equivalence checking. Demonstrate exact simplification and reject invalid substitutions with witnesses

The simplifier ranks factorized and canceled forms by operation count. Tests bind a negative value before exponentiation, check reduced work and reject cancellation of a denominator at x = 1. Decimal tokens that change value during parsing now fail before substitution.

**Implementation** — [`Expression.substitute`](../../../src/librsi/symbolic/algebra.py#L219), [`Expression.simplify`](../../../src/librsi/symbolic/algebra.py#L235), [`verify`](../../../src/librsi/symbolic/verification.py#L153)

**Assertions** — [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19), [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54), [`test_closed_signatures_and_bounded_simplification`](../../../tests/test_symbolic.py#L133), [`test_exact_verification_rejects_silently_rounded_literals`](../../../tests/test_audit_runtime.py#L26)

[Cited functions](graph.html#SYM-002) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Historical records](graph.html#SYM-002) · 3 of 4 checks recorded · 0 with matching files

### SYM-003

**covered** · Earlier register verified · Evidence class S

Integrate Z3 for constraint satisfaction and counterexample discovery. Demonstrate exact simplification and reject invalid substitutions with witnesses

The Z3 query checks consistency before searching for a violation of equality, definedness or an invariant. An independent solver reports unsatisfiable for the simplified polynomial. Invalid rewrites produce witnesses at x = 1 and x = 0.

**Implementation** — [`verify`](../../../src/librsi/symbolic/verification.py#L153), [`_condition`](../../../src/librsi/symbolic/algebra.py#L141)

**Assertions** — [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19), [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54), [`test_exact_decimal_proof_and_domain_witness`](../../../tests/test_audit_runtime.py#L38)

[Cited functions](graph.html#SYM-003) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#SYM-003) · 2 of 3 checks recorded · 0 with matching files

### SYM-004

**covered** · Earlier register verified · Evidence class S

Support symbolic search-space reduction. Demonstrate exact simplification and reject invalid substitutions with witnesses

Reduction replays the proof and scans the replacement and conditions for referenced names. The test fixes the eliminated y dimension to 4 while retaining six x choices. Inconsistent assumptions and incompatible spaces are rejected.

**Implementation** — [`Certificate.reduce_space`](../../../src/librsi/symbolic/verification.py#L85), [`Certificate._require_proof`](../../../src/librsi/symbolic/verification.py#L73)

**Assertions** — [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19), [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54), [`test_tampered_certificates_never_authorize_a_rewrite`](../../../tests/test_symbolic.py#L85)

[Cited functions](graph.html#SYM-004) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#SYM-004) · 3 of 3 checks recorded · 0 with matching files

### SYM-005

**covered** · Earlier register verified · Evidence class S

Represent transformation invariants and verification conditions. Demonstrate exact simplification and reject invalid substitutions with witnesses

Conditions cover denominator guards, input assumptions and output predicates. Tests distinguish a satisfiable domain with a failing output invariant from inconsistent assumptions, then check the executable precondition. Conditions with rounded literals or excessive expansion are rejected.

**Implementation** — [`_condition`](../../../src/librsi/symbolic/algebra.py#L141), [`verify`](../../../src/librsi/symbolic/verification.py#L153), [`Expression.procedure`](../../../src/librsi/symbolic/algebra.py#L199)

**Assertions** — [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19), [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54), [`test_exact_verification_rejects_silently_rounded_literals`](../../../tests/test_audit_runtime.py#L26), [`test_exact_decimal_proof_and_domain_witness`](../../../tests/test_audit_runtime.py#L38)

[Cited functions](graph.html#SYM-005) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 2 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Historical records](graph.html#SYM-005) · 2 of 4 checks recorded · 0 with matching files

### SYM-006

**covered** · Earlier register verified · Evidence class S

Implement algebraic discovery and symbolic regression. Demonstrate exact simplification and reject invalid substitutions with witnesses

Polynomial fitting tries full-rank bases in degree order and evaluates the rationalized expression. The cross-term test checks degree two, zero development error, an unseen prediction, exact equality to the reference and changed provenance after relabeling. Rank-deficient data yields no fit.

**Implementation** — [`fit_polynomial`](../../../src/librsi/symbolic/discovery.py#L76), [`PolynomialFit.record`](../../../src/librsi/symbolic/discovery.py#L29), [`verify`](../../../src/librsi/symbolic/verification.py#L153)

**Assertions** — [`test_fit_discovers_cross_terms_and_preserves_development_provenance`](../../../tests/test_symbolic.py#L146), [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19), [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54)

[Cited functions](graph.html#SYM-006) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#SYM-006) · 3 of 3 checks recorded · 0 with matching files

### SYM-007

**covered** · Earlier register verified · Evidence class S

Support mathematically verified substitutions under explicit assumptions. Demonstrate exact simplification and reject invalid substitutions with witnesses

Replacement rechecks the proof and attaches the same assumptions to the executable revision. The quotient rewrite fails at x = 1 and succeeds under x > 1. Tests reject changed solver text and decimals whose rational meaning would change during parsing.

**Implementation** — [`verify`](../../../src/librsi/symbolic/verification.py#L153), [`Certificate.replacement`](../../../src/librsi/symbolic/verification.py#L80), [`_exact_tree`](../../../src/librsi/symbolic/algebra.py#L41)

**Assertions** — [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19), [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54), [`test_tampered_certificates_never_authorize_a_rewrite`](../../../tests/test_symbolic.py#L85), [`test_exact_verification_rejects_silently_rounded_literals`](../../../tests/test_audit_runtime.py#L26), [`test_exact_decimal_proof_and_domain_witness`](../../../tests/test_audit_runtime.py#L38)

[Cited functions](graph.html#SYM-007) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 5 cited functions

[Historical records](graph.html#SYM-007) · 3 of 5 checks recorded · 0 with matching files

### SYM-008

**covered** · Earlier register verified · Evidence class S

Implement hybrid symbolic and numerical optimization. Demonstrate exact simplification and reject invalid substitutions with witnesses

SymbolicRegression differentiates a fitted polynomial and invokes bounded numerical optimization to propose another measured configuration. Four evaluations locate the expected real and integer optima, consume compute units and leave categorical domains unsupported.

**Implementation** — [`SymbolicRegression.propose`](../../../src/librsi/symbolic/discovery.py#L158), [`fit_polynomial`](../../../src/librsi/symbolic/discovery.py#L76), [`search`](../../../src/librsi/search/engine.py#L506)

**Assertions** — [`test_symbolic_surrogate_optimizes_actual_observations_on_a_bounded_ledger`](../../../tests/test_symbolic.py#L172), [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19), [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54)

[Cited functions](graph.html#SYM-008) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#SYM-008) · 3 of 3 checks recorded · 0 with matching files

### SYM-009

**covered** · Earlier register verified · Evidence class S

Retain verification certificates and their dependencies. Demonstrate exact simplification and reject invalid substitutions with witnesses

A verification observation binds both procedure snapshots, conditions, SMT-LIB, solver versions, timeout and witness. Tests round-trip the observation, replay the exact proof and reject modified solver text or replacement expressions.

**Implementation** — [`Certificate.record`](../../../src/librsi/symbolic/verification.py#L37), [`Certificate.replay`](../../../src/librsi/symbolic/verification.py#L56), [`verify`](../../../src/librsi/symbolic/verification.py#L153)

**Assertions** — [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19), [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54), [`test_tampered_certificates_never_authorize_a_rewrite`](../../../tests/test_symbolic.py#L85)

[Cited functions](graph.html#SYM-009) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#SYM-009) · 3 of 3 checks recorded · 0 with matching files

### SYM-010

**covered** · Earlier register verified · Evidence class S

Introduce formal proof-assistant interoperability where appropriate. Demonstrate exact simplification and reject invalid substitutions with witnesses

The integer-polynomial exporter replays the source proof and emits a real-valued Mathlib theorem. Tests check the theorem binder and ring tactic and reject conditional or fractional exports. The standalone core export was compiled by Lean 4.21.0. It proved three polynomial identities for arbitrary commutative rings, checked independent integer specializations and rejected a changed coefficient. The optional Mathlib output remains uncompiled here.

**Implementation** — [`Certificate.lean`](../../../src/librsi/symbolic/verification.py#L103), [`Certificate._require_proof`](../../../src/librsi/symbolic/verification.py#L73)

**Assertions** — [`test_algebraic_reduction_replays_and_executes_a_compatible_revision`](../../../tests/test_symbolic.py#L19), [`test_domains_invariants_and_counterexamples_are_distinct_from_algebraic_equality`](../../../tests/test_symbolic.py#L54), [`test_lean_kernel_checks_export_and_independent_integer_specializations`](../../../tests/test_audit_symbolic_lean.py#L95), [`test_lean_rejects_a_changed_coefficient_in_the_proof_itself`](../../../tests/test_audit_symbolic_lean.py#L126), [`test_lean_export_rejects_forged_proofs_and_a_counterexample_with_a_witness`](../../../tests/test_audit_symbolic_lean.py#L41), [`test_lean_core_refuses_to_drop_conditions_or_round_coefficients`](../../../tests/test_audit_symbolic_lean.py#L56), [`test_lean_export_preserves_the_checked_ast_and_charges_replay`](../../../tests/test_audit_symbolic_lean.py#L20)

[Cited functions](graph.html#SYM-010) · 4 on candidate · 0 on earlier wheels only · 0 in archives only · 3 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 4 passed · 4 of 7 cited functions

[Historical records](graph.html#SYM-010) · 2 of 7 checks recorded · 0 with matching files

## B14 · Distributed execution

### DST-001

**covered** · Earlier register verified · Evidence class S

Generalize existing execution providers into distributed worker contracts. Test cancellation, failure, duplicate and concurrent execution

The adapter decodes a versioned action, checks the exact provider result and reconciles usage. Tests reject application dispatch and changed action identity, then exercise the worker protocol through interrupted, retried, duplicate and parallel attempts.

**Implementation** — [`Coordinator`](../../../src/librsi/distributed/contracts.py#L182), [`Evaluator`](../../../src/librsi/distributed/contracts.py#L200), [`native_experimenter`](../../../src/librsi/distributed/workers.py#L59), [`run_one`](../../../src/librsi/distributed/workers.py#L81)

**Assertions** — [`test_existing_native_experimenter_handles_only_exact_readonly_action`](../../../tests/test_distributed.py#L286), [`test_cooperative_cancel_reaches_nested_work_before_lease_returns`](../../../tests/test_distributed.py#L239), [`test_retry_transient_failure_terminal_failure_and_invalid_results`](../../../tests/test_distributed.py#L218), [`test_claim_restart_stale_generation_and_exact_receipts`](../../../tests/test_distributed.py#L61), [`test_parallel_execution_across_investigations_and_readable_progress`](../../../tests/test_distributed.py#L179)

[Cited functions](graph.html#DST-001) · 1 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#DST-001) · 5 of 5 checks recorded · 0 with matching files

### DST-002

**covered** · Earlier register verified · Evidence class S

Implement durable experiment queues and resource-aware scheduling. Test cancellation, failure, duplicate and concurrent execution

SQLite persists prioritized work and the coordinator checks capabilities, live resource use and reserved budgets. Tests cover reopened jobs, cancelled reservations, exact fractional limits and a second capability becoming eligible after a refund.

**Implementation** — [`ExperimentQueue.submit`](../../../src/librsi/distributed/queue.py#L104), [`ExperimentQueue.claim`](../../../src/librsi/distributed/queue.py#L205), [`ExperimentQueue._available`](../../../src/librsi/distributed/queue.py#L162), [`ExperimentQueue._affordable`](../../../src/librsi/distributed/queue.py#L173), [`run_workers`](../../../src/librsi/distributed/workers.py#L148)

**Assertions** — [`test_scheduler_uses_capabilities_priority_and_concurrent_capacity`](../../../tests/test_distributed.py#L105), [`test_claim_restart_stale_generation_and_exact_receipts`](../../../tests/test_distributed.py#L61), [`test_fractional_concurrent_capacity_is_exact_at_the_limit`](../../../tests/test_audit_runtime.py#L156), [`test_heterogeneous_workers_revisit_work_blocked_by_a_reservation`](../../../tests/test_audit_runtime.py#L119), [`test_deadlines_expiration_and_cancellation_fence_results`](../../../tests/test_distributed.py#L150), [`test_host_decimal_precision_cannot_overbook_workers_or_investigations`](../../../tests/test_audit_runtime.py#L294)

[Cited functions](graph.html#DST-002) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 3 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 6 cited functions

[Historical records](graph.html#DST-002) · 3 of 6 checks recorded · 0 with matching files

### DST-003

**covered** · Earlier register verified · Evidence class S

Support parallel candidate evaluation and independent investigations. Test cancellation, failure, duplicate and concurrent execution

Two synchronized slots measure ten configurations across two investigations. Tests check one result per job, separate usage totals and progress reads. Heterogeneous workers recheck eligibility after the other worker settles a temporary reservation.

**Implementation** — [`run_workers`](../../../src/librsi/distributed/workers.py#L148), [`run_one`](../../../src/librsi/distributed/workers.py#L81), [`ExperimentQueue.usage`](../../../src/librsi/distributed/queue.py#L402)

**Assertions** — [`test_parallel_execution_across_investigations_and_readable_progress`](../../../tests/test_distributed.py#L179), [`test_heterogeneous_workers_revisit_work_blocked_by_a_reservation`](../../../tests/test_audit_runtime.py#L119), [`test_parallel_coordinators_claim_same_identity_once`](../../../tests/test_distributed.py#L207), [`test_cooperative_cancel_reaches_nested_work_before_lease_returns`](../../../tests/test_distributed.py#L239), [`test_retry_transient_failure_terminal_failure_and_invalid_results`](../../../tests/test_distributed.py#L218)

[Cited functions](graph.html#DST-003) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#DST-003) · 4 of 5 checks recorded · 0 with matching files

### DST-004

**covered** · Earlier register verified · Evidence class S

Implement worker capability discovery. Test cancellation, failure, duplicate and concurrent execution

Claim and renewal register a worker document and last-seen time. Tests verify age filtering, refusal of a changed capacity under the same identity, scoped assignments and matching across distinct environments.

**Implementation** — [`ExperimentQueue._register`](../../../src/librsi/distributed/queue.py#L140), [`ExperimentQueue.workers`](../../../src/librsi/distributed/queue.py#L150), [`Worker._accepts`](../../../src/librsi/distributed/contracts.py#L68)

**Assertions** — [`test_claim_restart_stale_generation_and_exact_receipts`](../../../tests/test_distributed.py#L61), [`test_scheduler_uses_capabilities_priority_and_concurrent_capacity`](../../../tests/test_distributed.py#L105), [`test_authorized_investigation_scope_filters_claims`](../../../tests/test_distributed.py#L415), [`test_input_validation_and_idempotent_ownership`](../../../tests/test_distributed.py#L368), [`test_remote_assignment_is_checked_against_capacity_and_authorized_scope`](../../../tests/test_audit_runtime.py#L51)

[Cited functions](graph.html#DST-004) · 2 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 5 cited functions

[Historical records](graph.html#DST-004) · 4 of 5 checks recorded · 0 with matching files

### DST-005

**covered** · Earlier register verified · Evidence class S

Support local, remote and heterogeneous computational resources. Test cancellation, failure, duplicate and concurrent execution

Local and JSON workers execute the same experiment contract. Tests check distinct CPU and accelerator assignments, a round trip over the host callback, rejection of excess capacity or scope, and cancellation of a remote attempt while serving continues.

**Implementation** — [`RemoteCoordinator.claim`](../../../src/librsi/distributed/workers.py#L187), [`handle_worker`](../../../src/librsi/distributed/workers.py#L238), [`run_one`](../../../src/librsi/distributed/workers.py#L81), [`Worker._accepts`](../../../src/librsi/distributed/contracts.py#L68)

**Assertions** — [`test_remote_rpc_round_trip_and_identity`](../../../tests/test_distributed.py#L263), [`test_scheduler_uses_capabilities_priority_and_concurrent_capacity`](../../../tests/test_distributed.py#L105), [`test_heterogeneous_workers_revisit_work_blocked_by_a_reservation`](../../../tests/test_audit_runtime.py#L119), [`test_serving_continues_during_remote_evaluation_and_cancellation`](../../../tests/test_audit_runtime.py#L246), [`test_remote_assignment_is_checked_against_capacity_and_authorized_scope`](../../../tests/test_audit_runtime.py#L51)

[Cited functions](graph.html#DST-005) · 2 on candidate · 0 on earlier wheels only · 2 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 5 cited functions

[Historical records](graph.html#DST-005) · 2 of 5 checks recorded · 0 with matching files

### DST-006

**covered** · Earlier register verified · Evidence class S

Preserve exact execution identities and experimental environments. Test cancellation, failure, duplicate and concurrent execution

The experiment digest covers the inputs, budget and environment. Lease lookup checks worker, job, token and attempt. Tests reject forged inputs and identities, boolean or fractional generations, invalid expiries and corrupted stored results.

**Implementation** — [`Experiment.root`](../../../src/librsi/distributed/contracts.py#L142), [`Lease.__post_init__`](../../../src/librsi/distributed/contracts.py#L155), [`ExperimentQueue._lookup`](../../../src/librsi/distributed/queue.py#L240), [`_check_assignment`](../../../src/librsi/distributed/workers.py#L24)

**Assertions** — [`test_claim_restart_stale_generation_and_exact_receipts`](../../../tests/test_distributed.py#L61), [`test_remote_rpc_round_trip_and_identity`](../../../tests/test_distributed.py#L263), [`test_invalid_remote_lease_fields_do_not_authorize_work`](../../../tests/test_audit_runtime.py#L95), [`test_remote_assignment_is_checked_against_capacity_and_authorized_scope`](../../../tests/test_audit_runtime.py#L51), [`test_tampering_and_invalid_schema_are_detected`](../../../tests/test_distributed.py#L319)

[Cited functions](graph.html#DST-006) · 2 on candidate · 0 on earlier wheels only · 2 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 5 cited functions

[Historical records](graph.html#DST-006) · 3 of 5 checks recorded · 0 with matching files

### DST-007

**covered** · Earlier register verified · Evidence class S

Implement worker failure detection, retries and recovery. Test cancellation, failure, duplicate and concurrent execution

Expiry charges the lost attempt at its ceiling and can requeue the same experiment under a fresh token. Tests reopen the database, reject late results, retry a timeout, terminate on invalid output and enforce the attempt cap.

**Implementation** — [`ExperimentQueue._recover`](../../../src/librsi/distributed/queue.py#L389), [`ExperimentQueue._settle`](../../../src/librsi/distributed/queue.py#L282), [`ExperimentQueue.renew`](../../../src/librsi/distributed/queue.py#L260), [`run_one`](../../../src/librsi/distributed/workers.py#L81)

**Assertions** — [`test_claim_restart_stale_generation_and_exact_receipts`](../../../tests/test_distributed.py#L61), [`test_retry_transient_failure_terminal_failure_and_invalid_results`](../../../tests/test_distributed.py#L218), [`test_deadlines_expiration_and_cancellation_fence_results`](../../../tests/test_distributed.py#L150), [`test_parallel_coordinators_claim_same_identity_once`](../../../tests/test_distributed.py#L207)

[Cited functions](graph.html#DST-007) · 2 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Historical records](graph.html#DST-007) · 4 of 4 checks recorded · 0 with matching files

### DST-008

**covered** · Earlier register verified · Evidence class S

Support coordinated cancellation and hierarchical budgets. Test cancellation, failure, duplicate and concurrent execution

A group ledger reserves each concurrent attempt, reconciles actual usage and charges revoked attempts conservatively. Tests check nested costs and token limits, simultaneous memory at the decimal cap, deadline expiry and heartbeat cancellation reaching a child ledger. A low-precision host cannot overbook either memory or worker capacity.

**Implementation** — [`ExperimentQueue._affordable`](../../../src/librsi/distributed/queue.py#L173), [`ExperimentQueue._stop`](../../../src/librsi/distributed/queue.py#L372), [`ExperimentQueue._settle`](../../../src/librsi/distributed/queue.py#L282), [`run_one`](../../../src/librsi/distributed/workers.py#L81)

**Assertions** — [`test_concurrent_reservations_account_for_nested_spend_and_refund`](../../../tests/test_distributed.py#L124), [`test_cooperative_cancel_reaches_nested_work_before_lease_returns`](../../../tests/test_distributed.py#L239), [`test_deadlines_expiration_and_cancellation_fence_results`](../../../tests/test_distributed.py#L150), [`test_fractional_concurrent_capacity_is_exact_at_the_limit`](../../../tests/test_audit_runtime.py#L156), [`test_serving_continues_during_remote_evaluation_and_cancellation`](../../../tests/test_audit_runtime.py#L246), [`test_host_decimal_precision_cannot_overbook_workers_or_investigations`](../../../tests/test_audit_runtime.py#L294)

[Cited functions](graph.html#DST-008) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 2 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 6 cited functions

[Historical records](graph.html#DST-008) · 3 of 6 checks recorded · 0 with matching files

### DST-009

**covered** · Earlier register verified · Evidence class S

Implement distributed persistence with concurrency and transaction guarantees. Test cancellation, failure, duplicate and concurrent execution

The coordinator opens an immediate SQLite transaction per operation. Eight independently opened coordinators produce one claimant. Tests retry a rejected invoice, acknowledge an identical outcome after reopening and detect damaged records and a changed schema.

**Implementation** — [`ExperimentQueue._transaction`](../../../src/librsi/distributed/queue.py#L66), [`ExperimentQueue.claim`](../../../src/librsi/distributed/queue.py#L205), [`ExperimentQueue.finish`](../../../src/librsi/distributed/queue.py#L336), [`initialize`](../../../src/librsi/distributed/schema.py#L37)

**Assertions** — [`test_parallel_coordinators_claim_same_identity_once`](../../../tests/test_distributed.py#L207), [`test_claim_restart_stale_generation_and_exact_receipts`](../../../tests/test_distributed.py#L61), [`test_concurrent_reservations_account_for_nested_spend_and_refund`](../../../tests/test_distributed.py#L124), [`test_tampering_and_invalid_schema_are_detected`](../../../tests/test_distributed.py#L319)

[Cited functions](graph.html#DST-009) · 2 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Historical records](graph.html#DST-009) · 4 of 4 checks recorded · 0 with matching files

### DST-010

**covered** · Earlier register verified · Evidence class S

Prevent duplicate execution effects and conflicting adoption. Test cancellation, failure, duplicate and concurrent execution

The queue accepts one exact published outcome and fences each native target snapshot during application. Tests reject conflicting receipts, competing owners and stale snapshots and require a fresh observation after an application failure. A transactional start and a fresh acknowledgement fence repeated delivery before callback entry. A real retry on another worker produced one host effect using the experiment root as an idempotency key. Pure evaluation or a host transaction remains required across different attempts. An overrun hidden by a rounded worker total now stops the investigation. A successful precise charge also reduces the next reservation after restart.

**Implementation** — [`ExperimentQueue.finish`](../../../src/librsi/distributed/queue.py#L336), [`ExperimentQueue.begin_application`](../../../src/librsi/distributed/queue.py#L468), [`ExperimentQueue.finish_application`](../../../src/librsi/distributed/queue.py#L495), [`ExperimentQueue.begin_attempt`](../../../src/librsi/distributed/queue.py#L256), [`ExperimentQueue._confirm`](../../../src/librsi/distributed/queue.py#L263), [`run_one`](../../../src/librsi/distributed/workers.py#L81), [`RemoteCoordinator.begin_attempt`](../../../src/librsi/distributed/workers.py#L198), [`RemoteCoordinator.finish`](../../../src/librsi/distributed/workers.py#L205), [`handle_worker`](../../../src/librsi/distributed/workers.py#L238), [`ExperimentQueue._settle`](../../../src/librsi/distributed/queue.py#L282), [`amounts`](../../../src/librsi/distributed/_usage.py#L33)

**Assertions** — [`test_claim_restart_stale_generation_and_exact_receipts`](../../../tests/test_distributed.py#L61), [`test_parallel_coordinators_claim_same_identity_once`](../../../tests/test_distributed.py#L207), [`test_application_fence_requires_native_resolution_across_process_restart`](../../../tests/test_distributed.py#L340), [`test_failed_application_needs_current_state_before_releasing_the_fence`](../../../tests/test_distributed.py#L437), [`test_duplicate_delivery_never_enters_second_evaluator`](../../../tests/test_audit_distributed.py#L105), [`test_retry_on_another_worker_uses_one_host_effect`](../../../tests/test_audit_distributed.py#L160), [`test_cached_start_reply_cannot_admit_a_second_call`](../../../tests/test_audit_distributed.py#L202), [`test_started_attempt_expires_under_the_declared_retry_limit`](../../../tests/test_audit_distributed.py#L238), [`test_three_method_custom_coordinator_rechecks_liveness`](../../../tests/test_audit_distributed.py#L218), [`test_remote_overrun_fences_siblings_and_replays_one_exact_invoice`](../../../tests/test_distributed_precision.py#L28), [`test_successful_receipt_controls_the_next_reservation_after_restart`](../../../tests/test_distributed_precision.py#L87)

[Cited functions](graph.html#DST-010) · 2 on candidate · 1 on earlier wheels only · 2 in archives only · 6 unobserved

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 1 passed · 1 of 11 cited functions

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 11 cited functions

[Historical records](graph.html#DST-010) · 4 of 11 checks recorded · 0 with matching files

### DST-011

**covered** · Earlier register verified · Evidence class S

Support ongoing operation while improvement investigations execute. Test cancellation, failure, duplicate and concurrent execution

A remote worker holds an experiment open while the active callable continues serving new inputs. Tests inspect its running state, cancel the investigation, reject the late result and confirm the serving configuration and profile history stayed unchanged.

**Implementation** — [`run_one`](../../../src/librsi/distributed/workers.py#L81), [`ExperimentQueue.inspect`](../../../src/librsi/distributed/queue.py#L418), [`RSI.execute`](../../../src/librsi/autonomous/client.py#L468)

**Assertions** — [`test_parallel_execution_across_investigations_and_readable_progress`](../../../tests/test_distributed.py#L179), [`test_serving_continues_during_remote_evaluation_and_cancellation`](../../../tests/test_audit_runtime.py#L246)

[Cited functions](graph.html#DST-011) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#DST-011) · 1 of 2 checks recorded · 0 with matching files

### DST-012

**covered** · Earlier register verified · Evidence class S

Evaluate distributed execution frameworks against native provider implementations. Test cancellation, failure, duplicate and concurrent execution

The comparison runs the same deterministic residual calculation serially, with threads and optionally on Dask. The automated parity check reaches the serial and threaded arms and verifies the threaded charge of 150 units. The focused comparison ran Dask and distributed 2026.11.0 on two local processes. Output and charges matched native workers. Both paths rejected duplicate entry and honored cancellation. Losing a settlement reply allowed one exact invoice replay. This does not establish cluster performance. A receipt carries exact additive charges only where the displayed number loses information. Ordinary legacy invoices remain compatible. An unsupported precision receipt cannot be silently settled.

**Implementation** — [`compare`](../../../benchmarks/worker_comparison.py#L33), [`_drain`](../../../benchmarks/worker_comparison.py#L27), [`run_workers`](../../../src/librsi/distributed/workers.py#L148), [`ExperimentQueue.begin_attempt`](../../../src/librsi/distributed/queue.py#L256), [`ExperimentQueue._confirm`](../../../src/librsi/distributed/queue.py#L263), [`run_one`](../../../src/librsi/distributed/workers.py#L81), [`RemoteCoordinator.begin_attempt`](../../../src/librsi/distributed/workers.py#L198), [`RemoteCoordinator.finish`](../../../src/librsi/distributed/workers.py#L205), [`handle_worker`](../../../src/librsi/distributed/workers.py#L238), [`_finish`](../../../src/librsi/distributed/workers.py#L39), [`snapshot`](../../../src/librsi/distributed/_usage.py#L21)

**Assertions** — [`test_deadline_and_benchmark_parity`](../../../tests/test_distributed.py#L427), [`test_parallel_execution_across_investigations_and_readable_progress`](../../../tests/test_distributed.py#L179), [`test_retry_transient_failure_terminal_failure_and_invalid_results`](../../../tests/test_distributed.py#L218), [`test_cooperative_cancel_reaches_nested_work_before_lease_returns`](../../../tests/test_distributed.py#L239), [`test_two_process_dask_matches_native_cost_and_outputs`](../../../tests/test_audit_distributed.py#L277), [`test_cancel_reaches_live_child_and_blocks_delayed_delivery`](../../../tests/test_audit_distributed.py#L123), [`test_duplicate_delivery_never_enters_second_evaluator`](../../../tests/test_audit_distributed.py#L105), [`test_retry_on_another_worker_uses_one_host_effect`](../../../tests/test_audit_distributed.py#L160), [`test_retry_identical_invoice_without_rerunning_evaluator`](../../../tests/test_audit_distributed.py#L177), [`test_unavailable_settlement_stops_after_one_replay`](../../../tests/test_audit_distributed.py#L256), [`test_remote_overrun_fences_siblings_and_replays_one_exact_invoice`](../../../tests/test_distributed_precision.py#L28), [`test_precision_requires_every_numeric_meter_and_a_matching_nonredundant_decimal`](../../../tests/test_distributed_precision.py#L112), [`test_legacy_coordinator_receives_ordinary_invoices_and_never_a_rounded_substitute`](../../../tests/test_distributed_precision.py#L147)

[Cited functions](graph.html#DST-012) · 0 on candidate · 1 on earlier wheels only · 4 in archives only · 8 unobserved

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 1 passed · 1 of 13 cited functions

[Historical records](graph.html#DST-012) · 4 of 13 checks recorded · 0 with matching files

## B15 · Developer interfaces

### API-001

**covered** · Earlier register verified · Evidence class S

Provide a consolidated high-level Python interface. Run installed examples through the supported transports

The public RSI profile prepares requests, qualifies recommendations, serves the active configuration and runs maintenance. The offline binding returns matching plans, results, history and monitoring responses through CLI, HTTP and MCP.

**Implementation** — [`RSI.open`](../../../src/librsi/autonomous/client.py#L89), [`RSI.plan`](../../../src/librsi/autonomous/client.py#L192), [`RSI.improve`](../../../src/librsi/autonomous/client.py#L253), [`RSI.execute`](../../../src/librsi/autonomous/client.py#L468), [`RSI.maintain`](../../../src/librsi/autonomous/client.py#L476), [`RegisteredImprovements.request`](../../../src/librsi/service/autonomous.py#L147)

**Assertions** — [`test_recommendation_budget_freeze_and_exact_replay`](../../../tests/test_autonomous.py#L31), [`test_function_and_expression_are_measured_via_the_same_interface`](../../../tests/test_autonomous.py#L133), [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184)

[Cited functions](graph.html#API-001) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#API-001) · 2 of 3 checks recorded · 0 with matching files

### API-002

**covered** · Earlier register verified · Evidence class S

Support ordinary callable and configuration adapters. Run installed examples through the supported transports

A target can return a validated configuration, invoke a callable or execute a versioned procedure. The tests qualify the same offset with a function and an expression, keep the initial setting active and exercise an operator-bound callable through all three transports.

**Implementation** — [`Target.function`](../../../src/librsi/autonomous/contracts.py#L137), [`Target.execute`](../../../src/librsi/autonomous/contracts.py#L172), [`Target.procedure`](../../../src/librsi/autonomous/contracts.py#L108), [`offline_binding`](../../../src/librsi/cli/autonomous.py#L12)

**Assertions** — [`test_function_and_expression_are_measured_via_the_same_interface`](../../../tests/test_autonomous.py#L133), [`test_recommendation_budget_freeze_and_exact_replay`](../../../tests/test_autonomous.py#L31), [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184), [`test_serving_continues_during_remote_evaluation_and_cancellation`](../../../tests/test_audit_runtime.py#L246)

[Cited functions](graph.html#API-002) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Historical records](graph.html#API-002) · 2 of 4 checks recorded · 0 with matching files

### API-003

**covered** · Earlier register verified · Evidence class S

Provide native JAZ and DSPy program adapters. Run installed examples through the supported transports

JAZ and DSPy expose procedure environments and proposal adapters. Tests execute a JAZ procedure, verify a DSPy request and invoice, then check both proposal roots and an independently verified correction in the discovery lab. The installed 8dea86f consumer executed both a JAZ bakery and a DSPy recycling policy through each of CLI, HTTP and MCP first, then replayed via the other two without added model calls. The model responses are deterministic fixtures.

**Implementation** — [`jaz_environment`](../../../src/librsi/reasoning/jaz/program.py#L95), [`dspy_environment`](../../../src/librsi/reasoning/dspy/program.py#L112), [`JAZProposer.propose`](../../../src/librsi/reasoning/jaz/program.py#L39), [`DSPyProposer.propose`](../../../src/librsi/reasoning/dspy/program.py#L222), [`run`](../../../examples/discovery_lab.py#L74), [`consumer-8dea86f.json`](../../../docs/implementation/audit/evidence/consumer-8dea86f.json), [`bakery`](../../../examples/provider_binding.py#L141), [`recycling`](../../../examples/provider_binding.py#L184), [`providers.md`](../../../docs/providers.md)

**Assertions** — [`test_jaz_procedures_proposals_and_generated_strategy`](../../../tests/test_jaz.py#L179), [`test_dspy_uses_existing_typed_backend_and_preserves_native_lineage`](../../../tests/test_dspy.py#L34), [`test_native_discovery_lab_qualifies_without_exposing_independent_cases`](../../../tests/test_discovery_lab.py#L15), [`test_consumer_programs_run_and_replay_on_every_transport`](../../../tests/test_audit_provider.py#L78)

[Cited functions](graph.html#API-003) · 3 on candidate · 0 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 4 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 2 passed · 2 of 4 cited functions

[Historical records](graph.html#API-003) · 3 of 4 checks recorded · 0 with matching files

### API-004

**covered** · Earlier register verified · Evidence class S

Provide automatic objective preparation and strategy selection. Run installed examples through the supported transports

Objective preparation recognizes scalar directions and maps other text to host-supplied utility. Search tests check multiple strategies, synthesis and recovered reward history. Installed host registration converts a direction and metric into a typed objective. Ambiguous declarations fail. Both programs switch from random to a registered strategy and then to local search in all three transports.

**Implementation** — [`Objective.interpret`](../../../src/librsi/objectives.py#L183), [`RSI._request`](../../../src/librsi/autonomous/client.py#L128), [`_selector`](../../../src/librsi/autonomous/engine.py#L48), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`consumer-8dea86f.json`](../../../docs/implementation/audit/evidence/consumer-8dea86f.json), [`bakery`](../../../examples/provider_binding.py#L141), [`recycling`](../../../examples/provider_binding.py#L184), [`providers.md`](../../../docs/providers.md), [`ImprovementBinding.__post_init__`](../../../src/librsi/service/autonomous.py#L62)

**Assertions** — [`test_objectives_keep_primary_directions_absolute_constraints_and_valid_values`](../../../tests/test_autonomous.py#L190), [`test_function_and_expression_are_measured_via_the_same_interface`](../../../tests/test_autonomous.py#L133), [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_adaptive_selector_recovers_compatible_rewards_and_keeps_authority_separate`](../../../tests/test_autonomous.py#L408), [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184), [`test_consumer_programs_run_and_replay_on_every_transport`](../../../tests/test_audit_provider.py#L78), [`test_ambiguous_goals_and_invalid_declarations_fail_at_registration`](../../../tests/test_audit_provider.py#L176)

[Cited functions](graph.html#API-004) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 3 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 7 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 7 cited functions

[Historical records](graph.html#API-004) · 4 of 7 checks recorded · 0 with matching files

### API-005

**covered** · Earlier register verified · Evidence class S

Provide inspectable experiment, discovery and decision histories. Run installed examples through the supported transports

History verifies saved run contents and returns the recorded trials, discoveries and decision. Reopening preserves the exact result, corruption is rejected and the three transport projections return one identical record after replay.

**Implementation** — [`RSI.history`](../../../src/librsi/autonomous/client.py#L453), [`history`](../../../src/librsi/autonomous/journal.py#L231), [`Result.to_dict`](../../../src/librsi/autonomous/contracts.py#L577), [`RegisteredImprovements.request`](../../../src/librsi/service/autonomous.py#L147)

**Assertions** — [`test_recommendation_budget_freeze_and_exact_replay`](../../../tests/test_autonomous.py#L31), [`test_adaptive_selector_recovers_compatible_rewards_and_keeps_authority_separate`](../../../tests/test_autonomous.py#L408), [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184)

[Cited functions](graph.html#API-005) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#API-005) · 2 of 3 checks recorded · 0 with matching files

### API-006

**covered** · Earlier register verified · Evidence class S

Expose equivalent CLI, HTTP and MCP operations. Run installed examples through the supported transports

One registered dispatcher supplies the four shared operations. A single persisted offline run returns identical documents on CLI, authenticated HTTP and in-process MCP. Tests prohibit unprivileged adoption, inspect the MCP input schema and mask host failures. The CLI and HTTP reject duplicate member names and nonfinite numbers at input. The managed HTTP and MCP clients must supply an integer action count. The shared record check distinguishes numeric types before dispatch.

**Implementation** — [`registered`](../../../src/librsi/cli/autonomous.py#L36), [`RegisteredImprovements.request`](../../../src/librsi/service/autonomous.py#L147), [`create_http_app`](../../../src/librsi/http/app.py#L95), [`create_mcp_server`](../../../src/librsi/mcp/server.py#L45), [`_read_json`](../../../src/librsi/identity.py#L95), [`_record`](../../../src/librsi/cli/main.py#L92), [`canonical_record_from_dict`](../../../src/librsi/service/codec.py#L141), [`ManagedRunBody`](../../../src/librsi/http/app.py#L60)

**Assertions** — [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184), [`test_mcp_and_http_use_the_same_registration_but_separate_authority`](../../../tests/test_autonomous_transports.py#L101), [`test_protected_http_maintenance_is_bound_and_host_errors_are_masked`](../../../tests/test_autonomous_transports.py#L164), [`test_input_cannot_change_one_number_type_while_retaining_the_root`](../../../tests/test_public_inputs.py#L21), [`test_cli_requires_a_single_unambiguous_document_before_admission`](../../../tests/test_public_inputs.py#L46), [`test_http_json_is_checked_before_dispatch_even_if_the_final_value_would_pass`](../../../tests/test_public_inputs.py#L60), [`test_http_action_limits_and_permissions_do_not_coerce_json_values`](../../../tests/test_public_inputs.py#L76), [`test_mcp_rechecks_a_typed_count_before_looking_up_a_run`](../../../tests/test_public_inputs.py#L109), [`test_numbers_must_be_finite_before_a_request_reaches_the_host`](../../../tests/test_public_inputs.py#L124)

[Cited functions](graph.html#API-006) · 6 on candidate · 0 on earlier wheels only · 2 in archives only · 1 unobserved

[Installed cases](evidence/installed-b28c087.json) · b28c087 · 6 passed · 6 of 9 cited functions

[Historical records](graph.html#API-006) · 2 of 9 checks recorded · 0 with matching files

### API-007

**covered** · Earlier register verified · Evidence class S

Support dry-run planning and cost estimates. Run installed examples through the supported transports

Dry-run planning bounds candidate and assessment work before storage opens. The Python test checks sample-based cost and call estimates and rejects negative rates. The shared offline plan has a zero spending cap and leaves history empty. Installed planning predicted 20 calls costing 0.04 units and reconciled this with actual simulated invoices on all three transports. Exact cap checks reject an underfunded minimum before dispatch even at reduced decimal precision.

**Implementation** — [`RSI.plan`](../../../src/librsi/autonomous/client.py#L192), [`Request.plan`](../../../src/librsi/autonomous/contracts.py#L403), [`RegisteredImprovements.request`](../../../src/librsi/service/autonomous.py#L147), [`consumer-8dea86f.json`](../../../docs/implementation/audit/evidence/consumer-8dea86f.json), [`bakery`](../../../examples/provider_binding.py#L141), [`recycling`](../../../examples/provider_binding.py#L184), [`providers.md`](../../../docs/providers.md)

**Assertions** — [`test_bound_planning_and_unknown_strategies_leave_no_profile`](../../../tests/test_autonomous.py#L294), [`test_recommendation_budget_freeze_and_exact_replay`](../../../tests/test_autonomous.py#L31), [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184), [`test_consumer_programs_run_and_replay_on_every_transport`](../../../tests/test_audit_provider.py#L78), [`test_exact_planning_refuses_insufficient_rates_before_provider_or_storage`](../../../tests/test_audit_provider.py#L223)

[Cited functions](graph.html#API-007) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 3 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#API-007) · 2 of 5 checks recorded · 0 with matching files

### API-008

**covered** · Earlier register verified · Evidence class S

Support persistent improvement profiles. Run installed examples through the supported transports

Persistent profiles bind target revisions and request identities to measurements and decisions. Tests reopen an interrupted run and a monitoring tick, repeat only the unfinished sample, retain its charges and read the same completed history across all transports.

**Implementation** — [`RSI.open`](../../../src/librsi/autonomous/client.py#L89), [`Journal.record`](../../../src/librsi/autonomous/journal.py#L608), [`Journal.finish`](../../../src/librsi/autonomous/journal.py#L621), [`history`](../../../src/librsi/autonomous/journal.py#L231), [`MonitoringJournal.finish`](../../../src/librsi/autonomous/monitoring_journal.py#L122)

**Assertions** — [`test_recommendation_budget_freeze_and_exact_replay`](../../../tests/test_autonomous.py#L31), [`test_interruption_during_qualification_resumes_only_uncertain_work`](../../../tests/test_autonomous.py#L309), [`test_restart_charges_attempts_and_reuses_only_committed_samples`](../../../tests/test_maintenance_recovery.py#L63), [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184)

[Cited functions](graph.html#API-008) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#API-008) · 3 of 4 checks recorded · 0 with matching files

### API-009

**covered** · Earlier register verified · Evidence class S

Provide extension interfaces and conformance tests. Run installed examples through the supported transports

Extension tests bind a candidate proposer to the original request, preserve proposal-only authority, reuse a task through an independent store and reject incomplete stores before any consumer calls. The wheel ran a consumer-defined strategy over each transport, checked worker receipts, rejected client control over code or cost settings, and declined a transferred policy on fresh contamination. The JSON worker uses a local transport.

**Implementation** — [`Strategy`](../../../src/librsi/search/records.py#L115), [`SearchProposer.propose`](../../../src/librsi/search/bridges.py#L36), [`LearningStore`](../../../src/librsi/facade/learning_store.py#L13), [`AdaptiveLoop.__init__`](../../../src/librsi/facade/learning.py#L78), [`consumer-8dea86f.json`](../../../docs/implementation/audit/evidence/consumer-8dea86f.json), [`bakery`](../../../examples/provider_binding.py#L141), [`recycling`](../../../examples/provider_binding.py#L184), [`providers.md`](../../../docs/providers.md), [`DevelopmentRule.propose`](../../../examples/provider_binding.py#L73)

**Assertions** — [`test_search_output_remains_proposal_only`](../../../tests/test_search_bridges.py#L27), [`test_native_proposal_bound_to_reasoning_request`](../../../tests/test_search_bridges.py#L55), [`test_consumer_store_records_and_reuses_tasks_after_reopen`](../../../tests/test_learning_store_port.py#L12), [`test_incomplete_store_rejected_before_consumer_calls`](../../../tests/test_learning_store_port.py#L35), [`test_consumer_programs_run_and_replay_on_every_transport`](../../../tests/test_audit_provider.py#L78), [`test_worker_may_only_select_a_fixed_policy_index`](../../../tests/test_audit_provider.py#L208), [`test_bound_authority_and_rates_are_not_client_options`](../../../tests/test_audit_provider.py#L146), [`test_transferred_policy_is_retested_and_loses_on_fresh_contamination`](../../../tests/test_audit_provider.py#L266)

[Cited functions](graph.html#API-009) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 4 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 8 cited functions

[Historical records](graph.html#API-009) · 4 of 8 checks recorded · 0 with matching files

### API-010

**covered** · Earlier register verified · Evidence class S

Deliver executable examples and integration guides for independent domains. Run installed examples through the supported transports

The examples and domain guides demonstrate instrument calibration, meal planning and selector qualification. Tests check held-out outcomes and reopening for each Python example, and one shared offline correction through the transport layer. The installed 8dea86f consumer executed both a JAZ bakery and a DSPy recycling policy through each of CLI, HTTP and MCP first, then replayed via the other two without added model calls. The model responses are deterministic fixtures.

**Implementation** — [`run`](../../../examples/discovery_lab.py#L74), [`run`](../../../examples/continuous_improvement.py#L50), [`run_example`](../../../examples/recursive_selector.py#L53), [`offline_binding`](../../../src/librsi/cli/autonomous.py#L12), [`consumer-8dea86f.json`](../../../docs/implementation/audit/evidence/consumer-8dea86f.json), [`bakery`](../../../examples/provider_binding.py#L141), [`recycling`](../../../examples/provider_binding.py#L184), [`providers.md`](../../../docs/providers.md)

**Assertions** — [`test_native_discovery_lab_qualifies_without_exposing_independent_cases`](../../../tests/test_discovery_lab.py#L15), [`test_transfer_drift_replacement_and_restart`](../../../tests/test_continuous_improvement.py#L12), [`test_two_level_selector_study_replays_and_obeys_independent_decision`](../../../tests/test_search_examples.py#L47), [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184), [`test_consumer_programs_run_and_replay_on_every_transport`](../../../tests/test_audit_provider.py#L78)

[Cited functions](graph.html#API-010) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 5 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 5 cited functions

[Historical records](graph.html#API-010) · 3 of 5 checks recorded · 0 with matching files

## B6 · Reference benchmarks

### BEN-001

**covered** · Earlier register verified · Evidence class B

Establish a versioned multi-domain benchmark suite. Recompute retained metrics, uncertainty and comparisons on isolated splits

The qualification plan fixes a version, 14 synthetic workload families, arms, seeds and split size. Tests require distinct assignment keys, repeatable scores and all planned family and seed combinations in the retained report reconstructed from raw data.

**Implementation** — [`plan`](../../../benchmarks/qualification.py#L45), [`Workload.scores`](../../../benchmarks/workloads.py#L222), [`check`](../../../benchmarks/qualification.py#L448)

**Assertions** — [`test_every_workload_has_matched_inputs_and_separate_admission_and_final_splits`](../../../tests/test_qualification_benchmark.py#L27), [`test_study_rejects_missing_or_duplicated_design_units`](../../../tests/test_qualification_benchmark.py#L145), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134)

[Cited functions](graph.html#BEN-001) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#BEN-001) · 3 of 3 checks recorded · 3 with matching files

### BEN-002

**covered** · Earlier register verified · Evidence class B

Define strong fixed and adaptive reference implementations. Recompute retained metrics, uncertainty and comparisons on isolated splits

The benchmark executes fixed random and evolutionary references, differential evolution and adaptive search alongside the incumbent. Tests regenerate the complete arm set on a small design, keep the original gain at zero and reject a misleading development proxy at validation.

**Implementation** — [`Trial._develop`](../../../benchmarks/study.py#L249), [`Trial._established`](../../../benchmarks/study.py#L228), [`summarize`](../../../benchmarks/qualification.py#L313)

**Assertions** — [`test_full_arm_set_can_be_regenerated_and_is_hash_checked`](../../../tests/test_qualification_benchmark.py#L117), [`test_deliberately_misleading_proxy_cannot_change_the_reference`](../../../tests/test_qualification_benchmark.py#L38), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134)

[Cited functions](graph.html#BEN-002) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#BEN-002) · 3 of 3 checks recorded · 3 with matching files

### BEN-003

**covered** · Earlier register verified · Evidence class B

Implement controlled computational budgets. Recompute retained metrics, uncertainty and comparisons on isolated splits

The study caps the combined number of model turns and batch evaluations at 64 and reserves a separate 15 units for drift maintenance. Tests reconcile masked and transferred discovery costs, enforce the caps and reject altered effort, model counts and discovery invoices.

**Implementation** — [`spent`](../../../benchmarks/study.py#L45), [`Trial.run`](../../../benchmarks/study.py#L343), [`_audit`](../../../benchmarks/qualification.py#L85)

**Assertions** — [`test_reuse_and_masked_control_pay_identical_discovery_costs`](../../../tests/test_qualification_benchmark.py#L62), [`test_recovery_after_objective_change_requires_new_evidence`](../../../tests/test_qualification_benchmark.py#L75), [`test_tampering_detected_without_exposing_a_final_split_to_optimization`](../../../tests/test_qualification_benchmark.py#L94), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134)

[Cited functions](graph.html#BEN-003) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Historical records](graph.html#BEN-003) · 4 of 4 checks recorded · 4 with matching files

### BEN-004

**covered** · Earlier register verified · Evidence class B

Implement development, validation and qualification isolation. Recompute retained metrics, uncertainty and comparisons on isolated splits

The runner reserves distinct development, validation, verification and final samples. It freezes retention before qualification. Tests contrast a verification rollback with a later qualification regression that cannot revise the decision, and reject swapped cohort identities and bindings.

**Implementation** — [`_samples`](../../../benchmarks/workloads.py#L194), [`Trial._compare`](../../../benchmarks/study.py#L292), [`Trial.run`](../../../benchmarks/study.py#L343), [`_audit`](../../../benchmarks/qualification.py#L85)

**Assertions** — [`test_every_workload_has_matched_inputs_and_separate_admission_and_final_splits`](../../../tests/test_qualification_benchmark.py#L27), [`test_qualification_cannot_retroactively_choose_a_better_policy`](../../../tests/test_qualification_benchmark.py#L46), [`test_tampering_detected_without_exposing_a_final_split_to_optimization`](../../../tests/test_qualification_benchmark.py#L94), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134)

[Cited functions](graph.html#BEN-004) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Historical records](graph.html#BEN-004) · 4 of 4 checks recorded · 4 with matching files

### BEN-005

**covered** · Earlier register verified · Evidence class B

Support repeated stochastic trials and uncertainty estimates. Recompute retained metrics, uncertainty and comparisons on isolated splits

The summary averages paired family differences within each repeated seed before applying simultaneous Student intervals. Retained-data checks recompute the published summary, require eight independent units per comparison and verify the full family-by-seed count in each arm.

**Implementation** — [`summarize`](../../../benchmarks/qualification.py#L313), [`check`](../../../benchmarks/qualification.py#L448), [`paired_effect`](../../../src/librsi/experimental/statistics.py#L39)

**Assertions** — [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134), [`test_full_arm_set_can_be_regenerated_and_is_hash_checked`](../../../tests/test_qualification_benchmark.py#L117), [`test_signed_differences_power_and_smallest_sample`](../../../tests/test_experimental.py#L96)

[Cited functions](graph.html#BEN-005) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#BEN-005) · 3 of 3 checks recorded · 3 with matching files

## B16 · Independent qualification

### BEN-006

**covered** · Earlier register verified · Evidence class B

Implement benchmark ablations for each computational capability. Recompute retained metrics, uncertainty and comparisons on isolated splits

The 12-arm roster compares fixed and adaptive search, heuristic and model-backed proposers, reflection, recursion and masked history. Tests regenerate the arms, enforce roster completeness and compare the cost and content of masked versus transferred discovery. The supplement executes nine additional switches under the original capability scope. It records 240 off, enabled and acquired-but-masked arms and independently reconstructs 50,368 scores and 20 adjusted intervals. Proof prevented eight failures at a hidden pole but cost 0.02 points without that input. These bounded comparisons do not measure every estimator or combination.

**Implementation** — [`Trial._develop`](../../../benchmarks/study.py#L249), [`_calibrate`](../../../benchmarks/study.py#L78), [`summarize`](../../../benchmarks/qualification.py#L313), [`run_arm`](../../../benchmarks/ablations/study.py#L224), [`audit`](../../../benchmarks/ablations/check.py#L143), [`summarize`](../../../benchmarks/ablations/check.py#L230), [`reconcile`](../../../docs/implementation/audit/recheck_ablations.py#L308), [`ablation-switches.json.gz`](../../../docs/implementation/audit/evidence/ablation-switches.json.gz), [`ablation-results.md`](../../../docs/ablation-results.md)

**Assertions** — [`test_full_arm_set_can_be_regenerated_and_is_hash_checked`](../../../tests/test_qualification_benchmark.py#L117), [`test_reuse_and_masked_control_pay_identical_discovery_costs`](../../../tests/test_qualification_benchmark.py#L62), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134), [`test_last_search_slot_is_replaceable_and_fully_priced`](../../../tests/test_audit_ablations.py#L30), [`test_acquisition_cannot_leak_to_the_masked_decision`](../../../tests/test_audit_ablations.py#L51), [`test_solver_veto_protects_against_an_unseen_failure_with_a_real_opportunity_cost`](../../../tests/test_audit_ablations.py#L73), [`test_replay_rejects_false_scores_costs_exposures_decisions_and_proof_metadata`](../../../tests/test_audit_ablations.py#L103), [`test_answer_change_cannot_disguise_repeated_inputs`](../../../tests/test_audit_ablations.py#L19), [`test_small_archive_replays_and_cannot_be_overwritten`](../../../tests/test_audit_ablations.py#L120)

[Cited functions](graph.html#BEN-006) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 6 unobserved

[Historical records](graph.html#BEN-006) · 3 of 9 checks recorded · 0 with matching files

### BEN-007

**covered** · Earlier register verified · Evidence class B

Measure recursive gains against equivalent-budget direct optimization. Recompute retained metrics, uncertainty and comparisons on isolated splits

Direct and recursive arms share a 64-unit ceiling. Discovery and nested probes reduce the remaining search allowance. Tests catch altered discovery charges and reconstruct paired final gains by seed. Different stopping points led to mean spends of 37.37 and 54.10, respectively.

**Implementation** — [`_calibrate`](../../../benchmarks/study.py#L78), [`Trial._develop`](../../../benchmarks/study.py#L249), [`_audit`](../../../benchmarks/qualification.py#L85), [`summarize`](../../../benchmarks/qualification.py#L313), [`paired_effect`](../../../src/librsi/experimental/statistics.py#L39), [`recheck`](../../../docs/implementation/audit/recheck_qualification.py#L100)

**Assertions** — [`test_tampering_detected_without_exposing_a_final_split_to_optimization`](../../../tests/test_qualification_benchmark.py#L94), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134), [`test_real_selector_competition_separates_development_from_unseen_tasks`](../../../tests/test_recursive_optimization.py#L61)

[Cited functions](graph.html#BEN-007) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#BEN-007) · 3 of 3 checks recorded · 0 with matching files

### BEN-008

**covered** · Earlier register verified · Evidence class B

Measure transfer to previously unseen problem families. Recompute retained metrics, uncertainty and comparisons on isolated splits

Calibration uses source landscapes before transfer to distinct synthetic families including streaming prediction. Tests compare masked and unmasked history at identical acquisition costs, verify actual prior reuse and replay split-specific scores. The adjusted interval for reuse crosses zero.

**Implementation** — [`_calibrate`](../../../benchmarks/study.py#L78), [`calibration`](../../../benchmarks/workloads.py#L283), [`Workload._score`](../../../benchmarks/workloads.py#L243), [`summarize`](../../../benchmarks/qualification.py#L313), [`recheck`](../../../docs/implementation/audit/recheck_qualification.py#L100)

**Assertions** — [`test_reuse_and_masked_control_pay_identical_discovery_costs`](../../../tests/test_qualification_benchmark.py#L62), [`test_every_workload_has_matched_inputs_and_separate_admission_and_final_splits`](../../../tests/test_qualification_benchmark.py#L27), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134)

[Cited functions](graph.html#BEN-008) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#BEN-008) · 3 of 3 checks recorded · 0 with matching files

### BEN-009

**covered** · Earlier register verified · Evidence class B

Include deliberately misleading metrics and counterexamples. Recompute retained metrics, uncertainty and comparisons on isolated splits

The evaluator workload reverses a development proxy on fresh cases. Tests require a nonzero chosen setting, negative validation effect and retention of the baseline. Separate injected declines distinguish rollback on verification from a reported final regression.

**Implementation** — [`Workload._score`](../../../benchmarks/workloads.py#L243), [`Trial.run`](../../../benchmarks/study.py#L343), [`_audit`](../../../benchmarks/qualification.py#L85)

**Assertions** — [`test_deliberately_misleading_proxy_cannot_change_the_reference`](../../../tests/test_qualification_benchmark.py#L38), [`test_qualification_cannot_retroactively_choose_a_better_policy`](../../../tests/test_qualification_benchmark.py#L46), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134)

[Cited functions](graph.html#BEN-009) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#BEN-009) · 3 of 3 checks recorded · 3 with matching files

### BEN-010

**covered** · Earlier register verified · Evidence class B

Establish regression and release qualification procedures. Recompute retained metrics, uncertainty and comparisons on isolated splits

The qualification procedure checks the ordered family, seed and method roster, replays scores, reconciles effort, recomputes grouped uncertainty and compares the summary and rendered report. Tests reject missing units, changed evidence, altered split bindings and modified invoices. Comparing performance to a previous release remains an operator step.

**Implementation** — [`plan`](../../../benchmarks/qualification.py#L45), [`check`](../../../benchmarks/qualification.py#L448), [`summarize`](../../../benchmarks/qualification.py#L313), [`_audit`](../../../benchmarks/qualification.py#L85)

**Assertions** — [`test_study_rejects_missing_or_duplicated_design_units`](../../../tests/test_qualification_benchmark.py#L145), [`test_full_arm_set_can_be_regenerated_and_is_hash_checked`](../../../tests/test_qualification_benchmark.py#L117), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134), [`test_tampering_detected_without_exposing_a_final_split_to_optimization`](../../../tests/test_qualification_benchmark.py#L94)

[Cited functions](graph.html#BEN-010) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Historical records](graph.html#BEN-010) · 4 of 4 checks recorded · 4 with matching files

### BEN-011

**covered** · Earlier register verified · Evidence class B

Retain machine-readable experimental evidence. Recompute retained metrics, uncertainty and comparisons on isolated splits

Trials preserve raw development measurements, assessment arrays, evidence roots, discovery probes and costs in compressed JSON. Tests re-read the archive, compare its digest and regenerated summary and reject altered measurements, cohort bindings and bills.

**Implementation** — [`Trial.run`](../../../benchmarks/study.py#L343), [`write`](../../../benchmarks/qualification.py#L436), [`check`](../../../benchmarks/qualification.py#L448), [`_audit`](../../../benchmarks/qualification.py#L85)

**Assertions** — [`test_full_arm_set_can_be_regenerated_and_is_hash_checked`](../../../tests/test_qualification_benchmark.py#L117), [`test_tampering_detected_without_exposing_a_final_split_to_optimization`](../../../tests/test_qualification_benchmark.py#L94), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134)

[Cited functions](graph.html#BEN-011) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#BEN-011) · 3 of 3 checks recorded · 3 with matching files

### BEN-012

**covered** · Earlier register verified · Evidence class B

Provide reproducible public benchmark reports. Recompute retained metrics, uncertainty and comparisons on isolated splits

The report renderer publishes retained gains, effort and adjusted paired intervals from reconstructed metrics. The round-trip test generates a fresh small study. The retained-evidence test checks the roster and compares the regenerated Markdown and summary to their archived versions.

**Implementation** — [`render`](../../../benchmarks/qualification.py#L375), [`write`](../../../benchmarks/qualification.py#L436), [`check`](../../../benchmarks/qualification.py#L448), [`summarize`](../../../benchmarks/qualification.py#L313)

**Assertions** — [`test_full_arm_set_can_be_regenerated_and_is_hash_checked`](../../../tests/test_qualification_benchmark.py#L117), [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134)

[Cited functions](graph.html#BEN-012) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#BEN-012) · 2 of 2 checks recorded · 2 with matching files

## B4 · Experimental controls

### AUD-001

**covered** · Earlier register verified · Evidence class S

Separate timing and neutral ties from batch evidence while retaining old replay. Reproduce the original behavior and verify the correction offline

The current learning host keeps timing in metadata and gives exact ties zero weight. Tests perturb elapsed time, reverse mixed evidence and reopen both pass versions. Six ties remain counterexamples in frozen v2 and become neutral in v3, with unchanged roots on replay.

**Implementation** — [`LearningHost.measure`](../../../src/librsi/facade/learning_host.py#L90), [`LearningHost.experiment`](../../../src/librsi/facade/learning_host.py#L230), [`_BatchEvidenceAggregator._aggregate`](../../../src/librsi/epistemics.py#L385), [`AdaptiveLoop.learn`](../../../src/librsi/facade/learning.py#L167)

**Assertions** — [`test_telemetry_changes_only_metadata_and_legacy_is_preserved`](../../../tests/test_learning_reliability.py#L62), [`test_sparse_gain_and_frozen_v2_resume`](../../../tests/test_learning_evidence.py#L48), [`test_mixed_effects_do_not_clip_or_depend_on_evidence_order`](../../../tests/test_learning_evidence.py#L125)

[Cited functions](graph.html#AUD-001) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#AUD-001) · 3 of 3 checks recorded · 0 with matching files

## B12 · Managed lifecycle

### AUD-002

**covered** · Earlier register verified · Evidence class S

Reconcile unavailable verification and retry interruptions on both stores. Reproduce the original behavior and verify the correction offline

A timeout produces an unavailable verification tied to the applied receipt. The test interrupts immediately after saving that result on both local stores, reopens each pending pass and checks a single failed measurement, exactly one rollback, the original active state and successful next-task execution. On a pending learning pass the fixed one-cycle quote is reconstructed in its original encoding only for an exact run match. Regression checks cover both quote formats, no repeated effects after recording verification, and rejection of a different budget.

**Implementation** — [`LearningHost.verify`](../../../src/librsi/facade/learning_host.py#L433), [`recorded_action`](../../../src/librsi/facade/learning_workflows.py#L49), [`recurse`](../../../src/librsi/facade/learning_workflows.py#L220), [`LearningHost.apply`](../../../src/librsi/facade/learning_host.py#L406), [`improve`](../../../src/librsi/facade/learning_workflows.py#L160)

**Assertions** — [`test_verifier_timeout_is_durable_and_restores_authority`](../../../tests/test_learning_reliability.py#L126), [`test_verifier_infrastructure_failure_is_operational_and_rolls_back`](../../../tests/test_block16_application_lifecycle.py#L206), [`test_resume_after_receipt_requires_the_original_improvement_request`](../../../tests/test_learning_quote_recovery.py#L24)

[Cited functions](graph.html#AUD-002) · 0 on candidate · 1 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 2 passed · 1 of 3 cited functions

[Historical records](graph.html#AUD-002) · 2 of 3 checks recorded · 0 with matching files

## B4 · Experimental controls

### AUD-003

**covered** · Earlier register verified · Evidence class N

Bind fresh measurements to application and verification identities. Reproduce the original behavior and verify the correction offline

The verifier binds measurements to the exact application receipt and verification action. Tests reject pre-application, renamed and wrong-action batches even for an identical snapshot, accept freshly bound evidence and permit legacy unbound reports only in an existing historical prefix.

**Implementation** — [`verification_inputs`](../../../src/librsi/application/actions.py#L185), [`ApplicationVerification.__post_init__`](../../../src/librsi/application/records.py#L395), [`ApplicationWorkflow.submit`](../../../src/librsi/application/workflow.py#L229), [`LearningHost.verify`](../../../src/librsi/facade/learning_host.py#L433)

**Assertions** — [`test_exact_applied_snapshot_still_requires_receipt_bound_trials`](../../../tests/test_block16_application_lifecycle.py#L1166), [`test_legacy_disagreement_cannot_authorize_a_new_effect_or_verify_one`](../../../tests/test_review_agreement.py#L124)

[Cited functions](graph.html#AUD-003) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#AUD-003) · 2 of 2 checks recorded · 0 with matching files

### AUD-004

**covered** · Earlier register verified · Evidence class S

Recheck quality floors and guardrails at intake admission. Reproduce the original behavior and verify the correction offline

Admission recollects the selected metric, baseline, minimum effect, constraints, guardrails and measurements. Tests change each protected input and confirm no admission before or after reopening. Unrelated facts and unselected metrics may change.

**Implementation** — [`_contract_inputs`](../../../src/librsi/intake/agent.py#L38), [`IntakeAgent.require_current`](../../../src/librsi/intake/agent.py#L375), [`LibRSIService.intake`](../../../src/librsi/service/facade.py#L227)

**Assertions** — [`test_intake_rechecks_protected_criteria_even_after_restart`](../../../tests/test_goal_intake.py#L283), [`test_rechecking_intake_ignores_volatile_facts_and_unselected_metric_changes`](../../../tests/test_goal_intake.py#L329)

[Cited functions](graph.html#AUD-004) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#AUD-004) · 2 of 2 checks recorded · 0 with matching files

## B0 · Reconcile revisions and dependencies

### AUD-005

**covered** · Earlier register verified · Evidence class S

Recover owned interrupted artifacts and sync durable directories. Reproduce the original behavior and verify the correction offline

Both learning stores recover an interrupted artifact rename while leaving unrelated temporary bytes alone. Injected file and directory sync failures block acknowledgement and retries until durability can be restored. The concurrent case verifies that the recovered feedback survives reopening.

**Implementation** — [`LocalLearningStore._save`](../../../src/librsi/local/learning.py#L214), [`LocalLearningStore._sync_directories`](../../../src/librsi/local/learning.py#L193), [`LocalLearningStore._read_state`](../../../src/librsi/local/learning.py#L279), [`LocalArtifactStore.put`](../../../src/librsi/local/artifacts.py#L54)

**Assertions** — [`test_record_rename_retry_does_not_trust_orphan_bytes`](../../../tests/test_durable_storage.py#L37), [`test_durability_fault_never_acknowledges_unsynced_feedback`](../../../tests/test_durable_storage.py#L69), [`test_failed_profile_sync_must_be_repaired_before_feedback_is_returned`](../../../tests/test_concurrent_learning_durability.py#L60)

[Cited functions](graph.html#AUD-005) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#AUD-005) · 3 of 3 checks recorded · 3 with matching files

## B4 · Experimental controls

### AUD-006

**covered** · Earlier register verified · Evidence class S

Filter eligible feedback before limiting, enforce grouped splits and report coverage. Reproduce the original behavior and verify the correction offline

The feedback selector filters consumed, incompatible, protected and duplicate cases before taking the latest eligible records. Tests count four unused records, three eligible and two selected, verify the selected identities, reject overlapping held-out groups before proposer calls and keep shadow content out of proposal history.

**Implementation** — [`selection`](../../../src/librsi/facade/learning_inputs.py#L90), [`prepare`](../../../src/librsi/facade/learning_inputs.py#L156), [`_disjoint`](../../../src/librsi/facade/learning_inputs.py#L55), [`AdaptiveLoop.preflight`](../../../src/librsi/facade/learning.py#L109)

**Assertions** — [`test_preflight_counts_before_truncation_and_group_protection`](../../../tests/test_learning_reliability.py#L18), [`test_safe_context_excludes_shadow_and_nested_native_trees`](../../../tests/test_learning_history.py#L64)

[Cited functions](graph.html#AUD-006) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#AUD-006) · 2 of 2 checks recorded · 2 with matching files

## B0 · Reconcile revisions and dependencies

### AUD-007

**external** · Earlier register verified · Evidence class U

Pin utility wheel build tools and verify digests locally and in CI. Reproduce the original behavior and verify the correction offline

The offline build fixture checks a pinned source revision and Hatchling constraint. Mock wheel outputs must match the expected name and digest set before installation. A wrong revision or a missing, extra or changed artifact prevents installation. The separate offline check verified 321 installed payload files against RECORD and matched all three reconstructed wheel SHA-256 values against the installer pins. It reads the installer as syntax and never executes utility code.

**Limit** — The source checkout at the pinned revision, original archives and matching build backend were unavailable. Matching digests from the installed payloads cannot establish build provenance. CI was excluded.

**Implementation** — [`install`](../../../tools/install_ci_utilities.py#L20), [`verify`](../../../docs/implementation/audit/utility_artifacts.py#L204), [`reconstruct`](../../../docs/implementation/audit/utility_artifacts.py#L140), [`check_wheel`](../../../docs/implementation/audit/utility_artifacts.py#L169)

**Assertions** — [`test_aud_007_build_contract_offline`](../../../tests/test_exchange_release.py#L118), [`test_reconstructs_all_three_wheels_without_executing_installer`](../../../tests/test_audit_utility_artifacts.py#L61), [`test_incomplete_or_changed_installation_cannot_qualify`](../../../tests/test_audit_utility_artifacts.py#L85)

[Cited functions](graph.html#AUD-007) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Historical records](graph.html#AUD-007) · 1 of 3 checks recorded · 0 with matching files

## B4 · Experimental controls

### AUD-008

**covered** · Earlier register verified · Evidence class S

Detect baseline drift and use optional paired adaptive evaluation. Reproduce the original behavior and verify the correction offline

Optional paired learning supplies case and cluster assignments plus workload and scorer identities. Comparative selection rejects changed baselines, invalidity masks and scorer drift. A paired procedure reaches verified activation, while independent comparisons separately require unique common-case assignments when requested.

**Implementation** — [`cohort`](../../../src/librsi/comparison/paired.py#L171), [`validate_parallel`](../../../src/librsi/comparison/paired.py#L202), [`LearningHost.compare`](../../../src/librsi/facade/learning_host.py#L307), [`AdaptiveLoop.learn`](../../../src/librsi/facade/learning.py#L167)

**Assertions** — [`test_cohort_rejects_baseline_drift_and_workload_or_scorer_changes`](../../../tests/test_paired_comparison.py#L297), [`test_independent_intervals_can_also_require_matching_baselines`](../../../tests/test_paired_comparison.py#L323), [`test_registered_expression_competes_with_host_code_and_survives_adoption`](../../../tests/test_procedures.py#L151), [`test_disagreement_never_qualifies_for_reviewed_selection_or_renewal`](../../../tests/test_review_agreement.py#L55)

[Cited functions](graph.html#AUD-008) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#AUD-008) · 4 of 4 checks recorded · 0 with matching files

## B0 · Reconcile revisions and dependencies

### AUD-009

**covered** · Earlier register verified · Evidence class S

Support bounded lossless storage and reduce decoding and index scans. Reproduce the original behavior and verify the correction offline

The codec round-trips text and rejects malformed or oversized frames. Mixed-format replay decodes only the run and two events while detecting altered projections. Dispatch reuses only identical frozen inputs within its scope, and indexed preflight loads only two unconsumed feedback records. Meter-only transactions verify checkpoint bytes without decoding or rewriting a large history. Reopen, rollback, lease races and damaged snapshots are covered. Limited knowledge queries now consume a consistent ordered cursor and stop on the requested validated record. Readers, duplicate appends and closure now wait for the transaction on a shared runtime connection. Separate handles recover one committed prefix after a writer exits immediately before commit in both WAL and DELETE modes, and reject a divergent successor. In the frozen storage comparison, 288 pairs across three readers preserved state and payload. Two of 48 distinct short answers grew. Timing and file volume are reported separately. The pilot receipt can be recomputed from its original plan, paired observations, inclusive charges and an independently retained digest. A persistent pilot reserves the whole family and records each dispatch before host code. Process exits in both SQLite modes preserved the completed score and one unresolved call. Reopening issued neither call again. The four-scenario receipt checks each of 831 file measurements plus four empty schemas. It preserves two losses on fresh orders, no change on a short horizon and each policy’s actual cost. Native admission checks the pilot’s claim under the profile lease. A moved profile or changed receipt refuses the handover. A competing but rejected attempt reports no new charges even with a shared account. At 3,456 rows registration used 30 statements and a complete check used 15. A failed page restores the entire roster and preserves unrelated writes even when a caller catches the error. A disposable comparison retains pre-dispatch claims and exact measurements in a private temporary database. A separate named profile reopens the same durable result with zero further callbacks. Parallel temporary trials and cancelled aliased inputs have explicit checks. External submissions decode a repeated immutable evaluation once per call, including on retry. A saved context cannot recover the prior entry on another worker or repopulate an expired operation after interruption. Record reads reject duplicate members and ambiguous types. Metadata that has identical ASCII escapes but different Python code units remains distinct. On a 13-record trace the writer produces the reference bytes without a second validation walk of the shared arrays. Custom output still undergoes canonical validation. The parser hashes the full typed envelope once per lookup on a wide measurement. An input-length allowance limits repeated encoding of deep chains. A read after a mapping mutation still checks the new bytes. One SQLite workflow update with an existing start and a repeated result replays 14 events once instead of 119 event visits. Interrupts, conflicts and damage to another touched run roll back the whole update. Alternate stores can opt in to atomic updates. In four installed pairs, median paired CPU use dropped 56.1% on one known adoption case with the same verified result and bill. Eight cross-version restarts needed no new experimental calls.

**Implementation** — [`decompress_bytes`](../../../src/librsi/_storage.py#L28), [`action_record`](../../../src/librsi/_operation.py#L41), [`_RecordCodec.decode`](../../../src/librsi/runtime/sqlite.py#L65), [`SQLiteRuntimeStore._check_projections`](../../../src/librsi/runtime/sqlite.py#L170), [`TaskIndex.entries`](../../../src/librsi/local/task_index.py#L139), [`_read_account`](../../../src/librsi/sessions/_session_db.py#L175), [`save`](../../../src/librsi/sessions/_session_db.py#L209), [`SQLiteKnowledgeStore.query`](../../../src/librsi/sqlite_knowledge.py#L437), [`SQLiteRuntimeStore.append`](../../../src/librsi/runtime/sqlite.py#L292), [`SQLiteRuntimeStore._read_history`](../../../src/librsi/runtime/sqlite.py#L452), [`SQLiteRuntimeStore.close`](../../../src/librsi/runtime/sqlite.py#L485), [`runtime-results.md`](../../../docs/implementation/audit/runtime-results.md), [`panel`](../../../docs/implementation/audit/review_runtime.py#L63), [`tuning-pilot.md`](../../../docs/tuning-pilot.md), [`verify_pilot`](../../../src/librsi/tuning/_pilot_review.py#L135), [`_open`](../../../src/librsi/tuning/_pilot_journal.py#L345), [`pilot_record`](../../../src/librsi/tuning/_pilot_journal.py#L270), [`resume_pilot`](../../../src/librsi/tuning/pilot.py#L296), [`bind_all`](../../../src/librsi/autonomous/journal.py#L51), [`files`](../../../docs/implementation/audit/review_pilot.py#L65), [`check_pilot`](../../../src/librsi/autonomous/journal.py#L259), [`check_main`](../../../src/librsi/tuning/_pilot_journal.py#L210), [`reserve`](../../../src/librsi/autonomous/journal.py#L779), [`_existing`](../../../src/librsi/autonomous/journal.py#L756), [`disposable`](../../../src/librsi/autonomous/journal.py#L709), [`RSI._trial`](../../../src/librsi/autonomous/client.py#L77), [`decoding_scope`](../../../src/librsi/_operation.py#L30), [`RSIWorkflow.submit`](../../../src/librsi/rsi/workflow.py#L374), [`_DecodeCache.fingerprint`](../../../src/librsi/records.py#L1341), [`_record_from_dict`](../../../src/librsi/records.py#L1403), [`_DecodeCache.deserialize`](../../../src/librsi/records.py#L1331), [`_RecordEncoder.serialize`](../../../src/librsi/records.py#L1480), [`_RecordEncoder.value`](../../../src/librsi/records.py#L1491), [`_ParsedCache.fingerprint`](../../../src/librsi/records.py#L1390), [`AtomicRuntimeStore`](../../../src/librsi/runtime/store.py#L29), [`persist_transitions`](../../../src/librsi/runtime/store.py#L49), [`SQLiteRuntimeStore.append_batch`](../../../src/librsi/runtime/sqlite.py#L298), [`SQLiteRuntimeStore._commit_locked`](../../../src/librsi/runtime/sqlite.py#L307), [`SQLiteRuntimeStore._append_locked`](../../../src/librsi/runtime/sqlite.py#L336), [`storage.md`](../../../docs/storage.md), [`build-activation.md`](../../../docs/implementation/audit/build-activation.md), [`worker`](../../../docs/implementation/audit/activation.py#L69), [`compare`](../../../docs/implementation/audit/activation_check.py#L47)

**Assertions** — [`test_codec_rejects_unknown_truncated_oversized_or_concatenated_frames`](../../../tests/test_durable_storage.py#L156), [`test_runtime_mixed_formats_canonical_replay_and_no_cross_read_cache`](../../../tests/test_durable_storage.py#L199), [`test_only_exact_frozen_payloads_are_shared_inside_a_single_dispatch`](../../../tests/test_operation_decoding.py#L10), [`test_preflight_filters_consumed_roots_before_artifact_loading`](../../../tests/test_task_index.py#L115), [`test_billing_never_reencodes_or_updates_large_controller_state`](../../../tests/test_session_checkpoints.py#L32), [`test_legacy_inline_snapshot_migrates_only_on_successful_write`](../../../tests/test_session_checkpoints.py#L70), [`test_checkpoint_damage_blocks_dispatch_and_replacement`](../../../tests/test_session_checkpoints.py#L106), [`test_failed_checkpoint_change_rolls_back_account_and_preserves_target_fence`](../../../tests/test_session_checkpoints.py#L135), [`test_lease_renewal_and_owner_cas_preserve_each_other`](../../../tests/test_session_checkpoints.py#L149), [`test_latest_read_does_not_scan_all_prior_occurrences`](../../../tests/test_knowledge_window.py#L28), [`test_limit_follows_validation_and_filters_in_reverse_occurrence_order`](../../../tests/test_knowledge_window.py#L41), [`test_last_row_and_projections_share_the_same_read_snapshot`](../../../tests/test_knowledge_window.py#L62), [`test_shared_connection_waits_for_the_complete_transaction`](../../../tests/test_runtime_concurrency.py#L76), [`test_independent_handles_recover_an_interrupted_writer_and_serialize_competitors`](../../../tests/test_runtime_concurrency.py#L110), [`test_both_prices_and_every_loss_on_fresh_orders`](../../../tests/test_audit_storage_panel.py#L8), [`test_storage_panel_rejects_replacement_and_content_mismatch`](../../../tests/test_audit_storage_panel.py#L26), [`test_pilot_replay_rejects_edited_claims_even_with_new_digests`](../../../tests/test_tuning_pilot.py#L123), [`test_failed_pilot_cannot_resample_or_silently_change_reports`](../../../tests/test_tuning_pilot.py#L275), [`test_atomic_family_recovers_once_without_spending_again`](../../../tests/test_tuning_pilot_journal.py#L76), [`test_cannot_sample_an_already_exposed_group_even_under_another_run`](../../../tests/test_tuning_pilot_journal.py#L107), [`test_shared_profile_claim_excludes_competing_studies_until_abort`](../../../tests/test_tuning_pilot_journal.py#L125), [`test_uncertain_dispatch_survives_process_exit_without_another_callback`](../../../tests/test_tuning_pilot_journal.py#L197), [`test_edited_journal_or_missing_reservation_refuses_replay`](../../../tests/test_tuning_pilot_journal.py#L224), [`test_priced_screen_can_earn_its_cost_or_decline_at_a_loss`](../../../tests/test_audit_pilot_results.py#L11), [`test_reordering_omission_or_optimistic_repricing_cannot_pass_review`](../../../tests/test_audit_pilot_results.py#L49), [`test_selected_main_requires_its_profile_at_dispatch`](../../../tests/test_tuning_pilot_authority.py#L23), [`test_resume_rechecks_exact_receipt_under_the_native_lease`](../../../tests/test_tuning_pilot_authority.py#L66), [`test_live_claim_blocks_conflicting_targets_and_refused_attempt_bills_nothing`](../../../tests/test_tuning_pilot_authority.py#L92), [`test_many_inputs_use_bounded_indexed_queries_and_one_receipt`](../../../tests/test_batched_reservations.py#L45), [`test_low_parameter_limit_new_and_reused_fingerprints`](../../../tests/test_batched_reservations.py#L78), [`test_late_overlap_restores_all_pages_and_keeps_independent_parent_work`](../../../tests/test_batched_reservations.py#L96), [`test_storage_failure_inside_batch_does_not_leave_partial_reservations`](../../../tests/test_batched_reservations.py#L133), [`test_invalid_protection_is_not_a_valid_receipt`](../../../tests/test_batched_reservations.py#L146), [`test_compact_disposable_and_durable_keep_the_same_semantics`](../../../tests/test_tuning_disposable.py#L21), [`test_parallel_disposable_trials_with_equal_names_have_disjoint_transactions`](../../../tests/test_tuning_disposable.py#L92), [`test_reference_alias_and_cancelled_dispatch_remain_isolated`](../../../tests/test_tuning_disposable.py#L120), [`test_an_interrupted_owner_cannot_leave_a_reusable_context`](../../../tests/test_submission_replay.py#L22), [`test_a_copied_context_in_another_thread_cannot_read_or_seed_the_owner`](../../../tests/test_submission_replay.py#L34), [`test_external_submission_reuses_its_own_evaluation_and_revalidates_on_retry`](../../../tests/test_submission_replay.py#L49), [`test_duplicate_record_members_fail_before_a_later_equal_value_can_win`](../../../tests/test_record_boundaries.py#L27), [`test_nested_version_is_an_integer_and_later_copies_are_rechecked`](../../../tests/test_record_boundaries.py#L38), [`test_unknown_envelope_members_cannot_disappear_when_reading_a_record`](../../../tests/test_record_boundaries.py#L50), [`test_non_string_mapping_keys_cannot_collapse_on_a_valid_root`](../../../tests/test_record_boundaries.py#L66), [`test_record_cache_keeps_python_metadata_distinct_even_when_ascii_escapes_match`](../../../tests/test_record_boundaries.py#L75), [`test_old_absent_metadata_and_data_schema_markers_remain_readable`](../../../tests/test_record_boundaries.py#L87), [`test_projection_bytes_match_an_independent_json_encoder_without_revalidating_each_subtree`](../../../tests/test_record_writing.py#L58), [`test_overridden_record_and_reference_writers_receive_normal_validation`](../../../tests/test_record_writing.py#L85), [`test_composed_records_do_not_hide_non_text_keys_in_maps_or_metadata`](../../../tests/test_record_writing.py#L120), [`test_nonfinite_and_deep_custom_outputs_use_checked_encoding`](../../../tests/test_record_writing.py#L135), [`test_large_parsed_measurement_does_not_hash_each_bin`](../../../tests/test_record_reading.py#L25), [`test_exact_parsed_content_can_repeat_but_a_claimed_root_cannot_hide_a_changed_row`](../../../tests/test_record_reading.py#L48), [`test_parser_reuse_does_not_weaken_validation_for_caller_owned_mappings`](../../../tests/test_record_reading.py#L70), [`test_deep_record_chains_bound_repeated_json_work_and_validate_the_leaf`](../../../tests/test_record_reading.py#L86), [`test_one_update_replays_each_event_once_and_requires_a_fresh_read_afterwards`](../../../tests/test_runtime_batch.py#L64), [`test_interleaved_update_rolls_back_all_runs_on_a_late_conflict`](../../../tests/test_runtime_batch.py#L89), [`test_storage_error_before_the_last_projection_leaves_only_the_prior_update`](../../../tests/test_runtime_batch.py#L106), [`test_recheck_detects_earlier_run_damage_from_later_writes`](../../../tests/test_runtime_batch.py#L123), [`test_rejects_drift_outside_the_semantic_root_and_a_missing_prefix`](../../../tests/test_runtime_batch.py#L135), [`test_competing_handles_settle_one_result_and_converge_on_exact_retries`](../../../tests/test_runtime_batch.py#L152), [`test_interrupt_while_closing_a_run_leaves_the_original_reservation_live`](../../../tests/test_runtime_batch.py#L183), [`test_automatic_batching_does_not_bypass_an_append_override`](../../../tests/test_runtime_batch.py#L205), [`test_cancellation_closes_the_batch_without_spending_pending_capacity`](../../../tests/test_runtime_batch.py#L220), [`test_batch_cannot_import_a_legacy_rounding_exception_as_a_new_event`](../../../tests/test_runtime_batch.py#L243), [`test_cross_installation_readers_preserve_the_bill_and_every_measurement`](../../../tests/test_audit_activation.py#L14), [`test_rereading_or_reordering_a_comparison_cannot_supply_missing_pairs`](../../../tests/test_audit_activation.py#L31), [`test_consistent_but_wrong_clocks_charges_and_answers_are_rejected`](../../../tests/test_audit_activation.py#L50)

[Cited functions](graph.html#AUD-009) · 27 on candidate · 9 on earlier wheels only · 4 in archives only · 26 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 2 passed · 1 of 66 cited functions

[Installed cases](evidence/installed-61d6206.json) · 61d6206 · 7 passed · 6 of 66 cited functions

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 2 passed · 2 of 66 cited functions

[Installed cases](evidence/installed-b28c087.json) · b28c087 · 27 passed · 27 of 66 cited functions

[Historical records](graph.html#AUD-009) · 4 of 66 checks recorded · 0 with matching files

## B15 · Developer interfaces

### AUD-010

**covered** · Earlier register verified · Evidence class S

Show decision details, preflight expenses and offline first steps. Reproduce the original behavior and verify the correction offline

The operator report exposes the verification failure reason and rollback. Tests interrupt a timed-out verification, verify recovery, check call counts before truncation and distinguish unknown from estimated costs. The offline example completes with no model calls and leaves adoption disabled by default. On a pending learning pass the fixed one-cycle quote is reconstructed in its original encoding only for an exact run match. Regression checks cover both quote formats, no repeated effects after recording verification, and rejection of a different budget.

**Implementation** — [`LearningAttempt.report`](../../../src/librsi/facade/learning_history.py#L94), [`AdaptiveLoop.preflight`](../../../src/librsi/facade/learning.py#L109), [`RSI.plan`](../../../src/librsi/autonomous/client.py#L192), [`offline_binding`](../../../src/librsi/cli/autonomous.py#L12), [`improve`](../../../src/librsi/facade/learning_workflows.py#L160)

**Assertions** — [`test_verifier_timeout_is_durable_and_restores_authority`](../../../tests/test_learning_reliability.py#L126), [`test_preflight_counts_before_truncation_and_group_protection`](../../../tests/test_learning_reliability.py#L18), [`test_bound_planning_and_unknown_strategies_leave_no_profile`](../../../tests/test_autonomous.py#L294), [`test_installed_offline_example_crosses_cli_http_and_mcp`](../../../tests/test_audit_runtime.py#L184), [`test_resume_after_receipt_requires_the_original_improvement_request`](../../../tests/test_learning_quote_recovery.py#L24)

[Cited functions](graph.html#AUD-010) · 1 on candidate · 1 on earlier wheels only · 2 in archives only · 1 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 2 passed · 1 of 5 cited functions

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#AUD-010) · 3 of 5 checks recorded · 0 with matching files

## B16 · Independent qualification

### AUD-011

**covered** · Earlier register verified · Evidence class B

Check recursive gains against equal-cost baselines. Reproduce the original behavior and verify the correction offline

The controlled comparison checks identical downstream probe counts and the portfolio example checks equal total evaluations. The archived multi-family recursive comparison charges discovery and uses a common ceiling. A fresh two-generation comparison reinvests the actual setup invoice per stream. Ordinary and memory-assisted controls use equal realized work under all settings. Reconciliation rejected altered claims, missing charges and broken history. All setup attempts count even on fallback. The approved direct comparison includes an ordered shortlist, an origin and training identities. Prior protected matches, unknown history and exclusions block selector spending.

**Implementation** — [`Trial._develop`](../../../benchmarks/study.py#L249), [`_audit`](../../../benchmarks/qualification.py#L85), [`summarize`](../../../benchmarks/qualification.py#L313), [`optimize_selector`](../../../src/librsi/recursion.py#L543), [`compare`](../../../examples/search_portfolio.py#L64), [`recheck`](../../../docs/implementation/audit/recheck_qualification.py#L100), [`execute`](../../../benchmarks/recursion/run.py#L178), [`replay`](../../../benchmarks/recursion/analysis.py#L249), [`recheck`](../../../docs/implementation/audit/recheck_reuse.py#L374), [`assess_reuse`](../../../src/librsi/reuse.py#L170), [`_probe_claims`](../../../src/librsi/autonomous/adaptation.py#L187), [`select`](../../../src/librsi/autonomous/adaptation.py#L278), [`Request.plan`](../../../src/librsi/autonomous/contracts.py#L403)

**Assertions** — [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134), [`test_real_selector_competition_separates_development_from_unseen_tasks`](../../../tests/test_recursive_optimization.py#L61), [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16), [`test_measured_recursion_pays_for_attempts_and_reports_all_32_controls`](../../../tests/test_audit_reuse.py#L92), [`test_reuse_payments_match_and_memory_flows_from_development_only`](../../../tests/test_audit_reuse.py#L34), [`test_stalled_search_reinvests_exact_remainder_without_repeated_configurations`](../../../tests/test_audit_reuse.py#L70), [`test_reuse_archive_reconciles_all_effects_and_rejects_altered_claims`](../../../tests/test_audit_recheck_reuse.py#L21), [`test_assignments_charges_restarts_and_memory_are_checked_per_job`](../../../tests/test_audit_recheck_reuse.py#L81), [`test_profile_preflight_prices_one_probe_and_holds_a_changed_or_excluded_list`](../../../tests/test_fixed_probes.py#L290), [`test_profile_distinguishes_pinned_development_from_protected_and_ambiguous_sources`](../../../tests/test_fixed_probes.py#L352)

[Cited functions](graph.html#AUD-011) · 1 on candidate · 0 on earlier wheels only · 2 in archives only · 7 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 10 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 10 cited functions

[Historical records](graph.html#AUD-011) · 3 of 10 checks recorded · 0 with matching files

## B0 · Reconcile revisions and dependencies

### AUD-012

**covered** · Earlier register verified · Evidence class S

Resolve MCP resource validation warning. Reproduce the original behavior and verify the correction offline

Leaving the SDK resource setting unspecified reproduces the deprecation warning. The current entry point constructs a server with that warning treated as an error and sets resource validation explicitly. The SDK middleware accepts the configured audience and rejects a different resource.

**Implementation** — [`main`](../../../src/librsi/mcp/__main__.py#L67), [`StaticTokenVerifier.verify_token`](../../../src/librsi/mcp/auth.py#L30), [`create_mcp_server`](../../../src/librsi/mcp/server.py#L45)

**Assertions** — [`test_mcp_entrypoint_avoids_the_sdk_resource_warning`](../../../tests/test_audit_core.py#L26), [`test_executable_entrypoints_compose_and_close_without_real_servers`](../../../tests/test_block21_boundaries.py#L235)

[Cited functions](graph.html#AUD-012) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/contracts-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#AUD-012) · 1 of 2 checks recorded · 0 with matching files

## B16 · Independent qualification

### E2E-001

**covered** · Earlier register verified · Evidence class S

Receive an unfamiliar objective. Reproduce the named demonstration with independent data and report its limits.

Intake translates a broad support-prompt goal to two hypotheses and a host-approved accuracy threshold. Tests replay without further reasoning, reject an unregistered metric and request missing information before starting a run. Local intake now matches unfamiliar requests to registered metrics and asks about ambiguous directions or protections. An external experiment provider seals one development choice and its scorer before measuring disjoint groups. Support and dispatch cycles reach terminal decisions, respecting guardrails and declining a stale-answer control without deployment.

**Implementation** — [`IntakeAgent.prepare`](../../../src/librsi/intake/agent.py#L134), [`Objective.interpret`](../../../src/librsi/objectives.py#L183), [`RSI._request`](../../../src/librsi/autonomous/client.py#L128), [`GroundedIntake.respond`](../../../src/librsi/intake/grounding.py#L325), [`_plan`](../../../src/librsi/intake/grounding.py#L201), [`IntakeAgent.require_current`](../../../src/librsi/intake/agent.py#L375), [`IntakeComparison.improve_cycle`](../../../src/librsi/intake/comparison.py#L218), [`IntakeComparison._qualify`](../../../src/librsi/intake/comparison.py#L312)

**Assertions** — [`test_broad_goal_becomes_measured_native_request_and_survives_restart`](../../../tests/test_goal_intake.py#L106), [`test_missing_information_creates_no_run_and_returns_specific_questions`](../../../tests/test_goal_intake.py#L136), [`test_model_cannot_invent_metrics_or_weaken_host_floor`](../../../tests/test_goal_intake.py#L169), [`test_unfamiliar_support_goal_reaches_independent_native_outcome`](../../../tests/test_grounded_intake.py#L302), [`test_queue_dispatch_uses_the_same_planner_and_real_paired_guardrail`](../../../tests/test_grounded_intake.py#L367), [`test_unclear_target_or_measurement_stops_before_any_native_run`](../../../tests/test_grounded_intake.py#L174), [`test_independent_cases_budget_and_registered_configurations_checked_before_work`](../../../tests/test_grounded_intake.py#L438), [`test_a_changed_baseline_or_failed_scorer_stops_without_consuming_fresh_cases`](../../../tests/test_grounded_intake.py#L482)

[Cited functions](graph.html#E2E-001) · 2 on candidate · 0 on earlier wheels only · 2 in archives only · 4 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 1 of 8 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 1 of 8 cited functions

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 8 cited functions

[Historical records](graph.html#E2E-001) · 3 of 8 checks recorded · 0 with matching files

### E2E-002

**covered** · Earlier register verified · Evidence class S

Determine how to measure success. Reproduce the named demonstration with independent data and report its limits.

The evaluator study learns an axis against external labels and checks calibration, nuisance sensitivity and a grouped bound on separate examples. Direct measurements reject a proxy-selected winner. The host still specifies the reference outcome and protected constraints.

**Implementation** — [`develop_evaluator`](../../../src/librsi/evaluators.py#L355), [`CalibratedEvaluator.development`](../../../src/librsi/autonomous/calibration.py#L115), [`Survey.sample`](../../../src/librsi/autonomous/qualification.py#L47)

**Assertions** — [`test_infer_predictive_axis_investigate_exploitation_and_qualify_on_external_cases`](../../../tests/test_evaluators.py#L58), [`test_failed_qualification_keeps_incumbent_and_does_not_rerank`](../../../tests/test_evaluators.py#L94), [`test_direct_measurements_reject_proxy_winner_and_replay_without_calls`](../../../tests/test_calibrated_evaluation.py#L60)

[Cited functions](graph.html#E2E-002) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#E2E-002) · 3 of 3 checks recorded · 0 with matching files

### E2E-003

**covered** · Earlier register verified · Evidence class S

Investigate the problem. Reproduce the named demonstration with independent data and report its limits.

The calibration example investigates one outlier with deterministic JAZ, DSPy and GEPA callbacks. Tests check corrections of 10, 6 and 4, confine the reflection trace to three development readings and verify the adopted correction on an unseen input. A separate investigation exercises supporting and contradictory evidence.

**Implementation** — [`run`](../../../examples/discovery_lab.py#L74), [`Explorer.explore`](../../../src/librsi/reasoning/jaz/session.py#L259), [`GEPAProposer.propose`](../../../src/librsi/reasoning/dspy/optimization.py#L346), [`_development`](../../../src/librsi/autonomous/engine.py#L253)

**Assertions** — [`test_native_discovery_lab_qualifies_without_exposing_independent_cases`](../../../tests/test_discovery_lab.py#L15), [`test_intake_investigation_runs_through_existing_experiment_protocol`](../../../tests/test_goal_intake.py#L376)

[Cited functions](graph.html#E2E-003) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#E2E-003) · 2 of 2 checks recorded · 0 with matching files

### E2E-004

**covered** · Earlier register verified · Evidence class S

Select and develop optimization methods. Reproduce the named demonstration with independent data and report its limits.

The portfolio ranks available methods and synthesizes hybrid programs from trial history. Tests check that generated methods are actually selected and reusable and that the learned portfolio is evaluated on disjoint task IDs under the same total evaluation allowance.

**Implementation** — [`compare`](../../../examples/search_portfolio.py#L64), [`Portfolio.ranking`](../../../src/librsi/search/portfolio.py#L254), [`_invent`](../../../src/librsi/search/portfolio.py#L134), [`run_example`](../../../examples/recursive_selector.py#L53)

**Assertions** — [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16), [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_two_level_selector_study_replays_and_obeys_independent_decision`](../../../tests/test_search_examples.py#L47)

[Cited functions](graph.html#E2E-004) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#E2E-004) · 3 of 3 checks recorded · 0 with matching files

### E2E-005

**covered** · Earlier register verified · Evidence class S

Conduct adaptive experimentation. Reproduce the named demonstration with independent data and report its limits.

Adaptive trials update method rewards and can stop on stagnation. Tests reconstruct held-out task scores and paired contrasts from trial traces, check transferred priors, and verify that rejection on validation prevents any qualification calls.

**Implementation** — [`run_problem`](../../../examples/search_portfolio.py#L26), [`SearchSession.ask`](../../../src/librsi/search/engine.py#L342), [`Portfolio.record`](../../../src/librsi/search/portfolio.py#L247), [`_development`](../../../src/librsi/autonomous/engine.py#L253)

**Assertions** — [`test_budget_matched_portfolio_comparison_retains_cold_and_trained_arms`](../../../tests/test_search_examples.py#L16), [`test_adaptive_search_allocates_then_synthesizes_and_transfers`](../../../tests/test_search_engine.py#L324), [`test_held_out_never_reaches_optimization_or_changes_success`](../../../tests/test_autonomous.py#L61)

[Cited functions](graph.html#E2E-005) · 3 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 3 passed · 3 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 3 passed · 3 of 3 cited functions

[Historical records](graph.html#E2E-005) · 3 of 3 checks recorded · 0 with matching files

### E2E-006

**covered** · Earlier register verified · Evidence class S

Discover and qualify an improvement. Reproduce the named demonstration with independent data and report its limits.

The first kitchen discovers a four-meal adjustment. The test checks eight simulated cost units saved per day, accepted qualification and disjoint development, qualification and verification payloads. A separate constraint failure prevents a candidate from advancing.

**Implementation** — [`run`](../../../examples/continuous_improvement.py#L50), [`run`](../../../src/librsi/autonomous/engine.py#L488), [`Survey.compare`](../../../src/librsi/autonomous/qualification.py#L100), [`govern`](../../../src/librsi/autonomous/qualification.py#L216)

**Assertions** — [`test_transfer_drift_replacement_and_restart`](../../../tests/test_continuous_improvement.py#L12), [`test_held_out_never_reaches_optimization_or_changes_success`](../../../tests/test_autonomous.py#L61)

[Cited functions](graph.html#E2E-006) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 2 cited functions

[Historical records](graph.html#E2E-006) · 2 of 2 checks recorded · 0 with matching files

### E2E-007

**covered** · Earlier register verified · Evidence class S

Adopt and maintain the improvement. Reproduce the named demonstration with independent data and report its limits.

Native approval changes the serving pointer only after qualification. Tests verify three distinct application roots, retention on healthy monitoring, withdrawal after excess surplus and the smaller replacement. Reopening serves 64 and 61 meals for the same 60 orders.

**Implementation** — [`run`](../../../examples/continuous_improvement.py#L50), [`govern`](../../../src/librsi/autonomous/qualification.py#L216), [`run`](../../../src/librsi/autonomous/engine.py#L488), [`monitor`](../../../src/librsi/autonomous/maintenance.py#L253)

**Assertions** — [`test_transfer_drift_replacement_and_restart`](../../../tests/test_continuous_improvement.py#L12), [`test_native_publication_recovery_monitoring_and_requalification`](../../../tests/test_autonomous.py#L260)

[Cited functions](graph.html#E2E-007) · 2 on candidate · 0 on earlier wheels only · 0 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#E2E-007) · 2 of 2 checks recorded · 0 with matching files

### E2E-008

**covered** · Earlier register verified · Evidence class N

Improve the search process itself. Reproduce the named demonstration with independent data and report its limits.

The controlled two-probe family uses separate development, qualification and verification radii. Tests check a native receipt, a changed selector, reuse on a subsequent task, gain above 0.15 per probe and actual charges of 12 evaluations and 180 compute units. This is a narrow synthetic family.

**Implementation** — [`run`](../../../examples/verified_selector.py#L39), [`RSI.search_selector`](../../../src/librsi/autonomous/client.py#L109), [`RSI.improve`](../../../src/librsi/autonomous/client.py#L253), [`_selector`](../../../src/librsi/autonomous/engine.py#L48)

**Assertions** — [`test_verified_internal_selector_is_reused_by_new_search`](../../../tests/test_autonomous.py#L427), [`test_two_level_selector_study_replays_and_obeys_independent_decision`](../../../tests/test_search_examples.py#L47)

[Cited functions](graph.html#E2E-008) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 1 passed · 1 of 2 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#E2E-008) · 2 of 2 checks recorded · 0 with matching files

### E2E-009

**inconclusive** · Earlier register inconclusive · Evidence class B

Measure the revised selector against the original on previously unseen problems with matched resources. Establish a transferable gain only if the adjusted lower confidence bound exceeds zero.

The original 1,344-row study averages 14 synthetic families within eight paired seeds. Recalculation gives a recursive minus adaptive mean of −0.00127 and an adjusted interval of [−0.00635, 0.00381]. No candidate selector qualified. The registered fresh comparison tested 36 independent streams, two horizons, two generations and shifted inputs. No revision cleared qualification. Against the original, gross effects were zero. The 5,904 setup units made all eight net upper bounds negative at the registered price. Repricing paired gains and charges using the submitted decimal amounts prevented false positives at break-even. Rechecking all 32 original comparisons changed no decision. An independent checker reconstructs 2,240 measured checkpoint calls. Even perfect interval choices before faults could not repay the specified selector comparison at 2,048 ordinary uses. The frequent-fault bound leaves that horizon unresolved. A preflight now reproduces the checkpoint study's 32 optimistic net bounds and 16 thresholds. It can rule out an investment, but cannot infer a positive effect from a possible window. A secondary 512-use analysis reconciled 923,136 stored target probes. The learned procedure beat adaptive search on stable rankings by 0.904 units per use at matched cap, but lost 2.462 to a prefix rule. Probing both ends and following the stronger one outperformed the trained procedure in both orderings on average. No condition cleared all eight alternatives. The opt-in second contextual protocol now requires wins over each registered direct policy and doing nothing, followed by a repayment check. The fixture that previously qualified a learned grid preference stops on a tie with grid search. The local pilot also supports declared direct arms that return unused calls. Their measured spending and a per-stream cap can reverse a decision that cleared the mandatory matched controls. In a secondary sensitivity analysis a rule based on the previous restore count excludes a selector advantage through 30 free switches of the fault law at 2,048 uses. Monitoring costs weaken that bound. On 50 larger scheduling problems a separate rejected proposal earned 1.367 points per use over reinvestment but lost 0.842 to the top two individual methods with history. The screened policy paid 0.623 per job to retain ordinary search. A direct history policy reconstructs the stronger baseline from eight development schedules. A separate shift fixture also exhibits loss with that policy, so it needs its own direct control. Adjacent counts around 10¹⁸ cannot turn a one-unit advantage into an apparent 128-unit improvement at development, qualification or confirmation. This corrects a decision error and leaves the efficacy question open. On the development table the same two probes could be selected using only 13 pair scores. Their quality is identical in either order if both must run independently. A distinct leader-free optimum is possible in a separate counterexample. The pair screen distinguishes identical actions from equal development quality and computes the net advantage at the caller's prices. A fitted gain of half a count can be only enough to break even. Three isolated installs agreed to keep both target calls when the proposed fixed pair permuted the cheaper control. The controls used development history only. An opt-in preflight checks the cost of a whole selector comparison against funded searches of the tested depth and case count. One hypothetical search cannot repay a 54-evaluation quote even at the example's gain ceiling. A funded study can still fail a measured direct comparison. An expert list of exact configurations can veto an apparent win at either gate while paying for just its declared probes. A post hoc calculation on the two successful synthetic adoptions shows that 0.25 and 1 cover both useful follow-up probes. No additional held-out outcomes are inferred. Direct controlled comparisons now settle decimal costs before subtraction. A boundary fixture with a 0.52 advantage per use and 41.44 in research costs rejects 60 uses and clears 80. This verifies arithmetic, without demonstrating a real selector advantage. On 32 blocks from 12 development projects, even a perfect choice after two or three full encoding probes lost to the fixed direct control at the measured median costs in all three delivery scenarios. An extreme timing envelope leaves one exception for three probes. This screen did not inspect terminal data or evaluate cheaper probes. Two priced development tasks with equal mean utility previously opened eight more evaluations. Exact settlement now holds both at this tie and at a positive minimum, including the second gate. Zero-price zero-minimum experiments keep their prior arithmetic. The correction supplies no new evidence of transfer. A host may now register a paid direct rule with no probes on some jobs. Its setup and individual job counts must reconcile to an invoice within the same lifetime allowance. The v4 comparison requires positive lower limits under both prices against all controls, including unchanged behavior. The earlier v2 and v3 roots and stress rules are preserved. Rebilling the memory jobs explicitly and requiring adverse intervals gave eight holds. All upper bounds against ordinary search remained negative. Counting zero accepted revisions over 36 independent streams gives an exploratory one-sided upper endpoint of 0.07985 under redraws from the same generators. At that frequency, with the observed 8.2-point setup bill and no additional costs, more than 6.41856 points per job conditional on adoption would be needed over 16 future jobs.

**Limit** — The decision to try recursion lost value under these conditions. The incremental effect of an actually qualified revision is unidentified on this panel. There is no evidence for general transfer.

**Implementation** — [`_calibrate`](../../../benchmarks/study.py#L78), [`summarize`](../../../benchmarks/qualification.py#L313), [`recheck`](../../../docs/implementation/audit/recheck_qualification.py#L100), [`execute`](../../../benchmarks/recursion/run.py#L178), [`replay`](../../../benchmarks/recursion/analysis.py#L249), [`recheck`](../../../docs/implementation/audit/recheck_reuse.py#L374), [`assess_reuse`](../../../src/librsi/reuse.py#L170), [`checkpoint-results.md`](../../../docs/implementation/audit/checkpoint-results.md), [`_summary`](../../../benchmarks/recursion/ceiling.py#L187), [`recheck`](../../../docs/implementation/audit/recheck_ceiling.py#L219), [`checkpoint-ceiling.json.gz`](../../../docs/implementation/audit/evidence/checkpoint-ceiling.json.gz), [`checkpoint-report.json`](../../../docs/implementation/audit/evidence/checkpoint-report.json), [`screen_reuse`](../../../src/librsi/_reuse_ceiling.py#L109), [`direct-results.md`](../../../docs/implementation/audit/direct-results.md), [`block`](../../../docs/implementation/audit/direct_controls.py#L177), [`direct-controls.json`](../../../docs/implementation/audit/evidence/direct-controls.json), [`direct-controls.json.gz`](../../../docs/implementation/audit/evidence/direct-controls.json.gz), [`evaluate_direct`](../../../src/librsi/recursion.py#L369), [`optimize_contextual`](../../../src/librsi/contextual.py#L457), [`OrderedProbe`](../../../src/librsi/search/strategies.py#L35), [`ContextualPolicy`](../../../src/librsi/autonomous/adaptation.py#L35), [`sensitivity`](../../../docs/implementation/audit/restore_rule.py#L125), [`restore-rule.md`](../../../docs/implementation/audit/restore-rule.md), [`software-timing.md`](../../../docs/implementation/audit/software-timing.md), [`README.md`](../../../docs/implementation/audit/scheduling/README.md), [`contrasts`](../../../docs/implementation/audit/scheduling/verify.py#L307), [`check`](../../../docs/implementation/audit/scheduling/history.py#L110), [`shortlist`](../../../src/librsi/search/history.py#L283), [`_delta`](../../../src/librsi/recursion.py#L86), [`_Comparison.measure`](../../../src/librsi/contextual.py#L343), [`check`](../../../docs/implementation/audit/scheduling/complement.py#L96), [`screen_pair`](../../../src/librsi/search/history.py#L416), [`review`](../../../docs/implementation/audit/scheduling/pair_consumer.py#L21), [`SelectorPreflight._screen`](../../../src/librsi/autonomous/preflight.py#L79), [`select`](../../../src/librsi/autonomous/adaptation.py#L278), [`Request.plan`](../../../src/librsi/autonomous/contracts.py#L403), [`FixedProbes`](../../../src/librsi/recursion.py#L204), [`_measure_method`](../../../src/librsi/recursion.py#L388), [`_contrasts`](../../../src/librsi/contextual.py#L310), [`lower_bound`](../../../docs/implementation/audit/compression/verify.py#L173), [`replay`](../../../docs/implementation/audit/compression/verify.py#L335), [`optimize_selector`](../../../src/librsi/recursion.py#L543), [`ReuseOutcome.__post_init__`](../../../src/librsi/reuse.py#L57), [`sensitivity`](../../../docs/implementation/audit/revision_cost.py#L29), [`invoice`](../../../docs/implementation/audit/revision_cost.py#L62), [`evaluate`](../../../docs/implementation/audit/revision_cost.py#L97)

**Assertions** — [`test_retained_qualification_replays_all_scores_and_paired_costs`](../../../tests/test_qualification_benchmark.py#L134), [`test_real_selector_competition_separates_development_from_unseen_tasks`](../../../tests/test_recursive_optimization.py#L61), [`test_measured_recursion_pays_for_attempts_and_reports_all_32_controls`](../../../tests/test_audit_reuse.py#L92), [`test_reuse_archive_reconciles_all_effects_and_rejects_altered_claims`](../../../tests/test_audit_recheck_reuse.py#L21), [`test_assignments_charges_restarts_and_memory_are_checked_per_job`](../../../tests/test_audit_recheck_reuse.py#L81), [`test_adjusted_intervals_cpu_cost_and_critical_rollback_all_govern_eligibility`](../../../tests/test_audit_recheck_reuse.py#L131), [`test_robustness_requires_both_regimes_on_the_same_snapshot_and_horizon`](../../../tests/test_audit_recheck_reuse.py#L150), [`test_decimal_ties_cannot_clear_the_nominal_or_stress_margin`](../../../tests/test_reuse_decision.py#L109), [`test_large_common_invoice_preserves_integer_receipts_and_small_real_advantages`](../../../tests/test_reuse_decision.py#L137), [`test_v1_reporting_is_limited_to_the_exact_archive`](../../../tests/test_audit_reuse.py#L123), [`test_closed_form_matches_every_practice_fault_draw_and_its_exact_probability`](../../../tests/test_recursion_ceiling.py#L20), [`test_incremental_cost_floor_and_strict_crossover`](../../../tests/test_recursion_ceiling.py#L50), [`test_practice_archive_rechecks_without_running_the_processor`](../../../tests/test_recursion_ceiling.py#L72), [`test_checkpoint_receipts_reproduce_all_thresholds_and_net_bounds_without_a_workload`](../../../tests/test_reuse_ceiling.py#L21), [`test_ceiling_vetoes_conflicts_but_never_upgrades_pilot_support`](../../../tests/test_reuse_ceiling.py#L160), [`test_responsive_policy_only_needs_observed_probes_and_stops_at_its_budget`](../../../tests/test_audit_direct_controls.py#L18), [`test_observed_action_failure_budget_and_stage_receipts_cannot_be_substituted`](../../../tests/test_audit_direct_controls.py#L28), [`test_every_paired_effect_and_volume_uses_an_independent_stream`](../../../tests/test_audit_direct_controls.py#L48), [`test_new_actions_agree_with_the_original_task_implementation_for_all_streams`](../../../tests/test_audit_direct_controls.py#L92), [`test_direct_control_stops_after_development_without_reopening_the_panel`](../../../tests/test_contextual_controls.py#L45), [`test_protected_control_can_veto_a_positive_incumbent_contrast`](../../../tests/test_contextual_controls.py#L74), [`test_unrecovered_comparison_cost_cannot_be_hidden_by_optimistic_history`](../../../tests/test_contextual_controls.py#L102), [`test_returned_calls_reverse_the_decision_and_count_in_the_comparison_family`](../../../tests/test_reuse_capped.py#L24), [`test_budget_declaration_binds_even_at_full_spend_and_old_roots_survive`](../../../tests/test_reuse_capped.py#L53), [`test_large_common_gain_cannot_hide_stream_variation`](../../../tests/test_reuse_capped.py#L176), [`test_switch_cost_matches_every_short_schedule`](../../../tests/test_audit_restore_rule.py#L50), [`test_joint_comparison_respects_the_same_mix_and_integer_ties`](../../../tests/test_audit_restore_rule.py#L73), [`test_warm_time_crossover_charges_setup_and_both_panels`](../../../tests/test_audit_software_timing.py#L13), [`test_history_reconstructs_the_original_order_and_measured_outcomes`](../../../tests/test_audit_history.py#L8), [`test_fallback_changes_order_and_parallel_target_can_lose_under_shift`](../../../tests/test_search_history.py#L61), [`test_one_count_does_not_buy_a_ten_count_development_or_held_out_win`](../../../tests/test_recursion_counts.py#L100), [`test_contextual_direct_contrast_cannot_round_a_one_count_margin_to_128`](../../../tests/test_recursion_counts.py#L157), [`test_greedy_recovers_the_exhaustive_pair_and_only_one_source_job_improves`](../../../tests/test_scheduling_complement.py#L10), [`test_an_optimal_pair_can_exclude_the_best_individual`](../../../tests/test_scheduling_complement.py#L45), [`test_equal_actions_differ_from_equal_fits_and_charges_are_independent`](../../../tests/test_search_complement.py#L59), [`test_pair_excluding_leader_can_win_by_half_a_count_and_only_break_even`](../../../tests/test_search_complement.py#L80), [`test_real_search_and_checkpoint_bind_method_even_with_identical_action_order`](../../../tests/test_search_complement.py#L123), [`test_equal_quality_pair_cannot_charge_fewer_or_more_calls_than_declared`](../../../tests/test_audit_review_serving.py#L73), [`test_paid_pair_has_equal_quality_at_higher_cost_without_calling_a_target`](../../../tests/test_audit_pair_consumer.py#L8), [`test_profile_cannot_supply_the_assumed_searches_or_count_target_calls`](../../../tests/test_selector_preflight.py#L43), [`test_paid_comparison_respects_the_affordable_candidate_limit_and_replays`](../../../tests/test_selector_preflight.py#L161), [`test_strong_direct_option_holds_selector_only_and_ordinary_search_still_runs`](../../../tests/test_selector_preflight.py#L188), [`test_plausible_forecast_cannot_bypass_an_observed_direct_veto`](../../../tests/test_selector_preflight.py#L203), [`test_quotes_seals_repayment_and_reserve_include_the_exact_shorter_control`](../../../tests/test_fixed_probes.py#L161), [`test_a_lower_gross_score_wins_by_returning_two_probes`](../../../tests/test_fixed_probes.py#L197), [`test_paid_direct_tie_blocks_each_held_out_gate`](../../../tests/test_fixed_probes.py#L235), [`test_equal_net_value_stops_at_the_first_tied_gate`](../../../tests/test_probe_settlement.py#L93), [`test_below_integer_cutoff_still_preserves_recurring_costs`](../../../tests/test_probe_settlement.py#L110), [`test_exact_threshold_and_small_nonzero_reference_apply_to_both_rules`](../../../tests/test_probe_settlement.py#L131), [`test_exact_forecast_can_decline_before_opening_development`](../../../tests/test_probe_settlement.py#L146), [`test_cost_bounds_control_losses_and_clock_exception`](../../../tests/test_audit_compression.py#L8), [`test_replay_rejects_a_substituted_trial_or_forgiven_probe`](../../../tests/test_audit_compression.py#L25), [`test_opposing_paid_results_cancel_before_any_held_out_calls`](../../../tests/test_selector_thresholds.py#L41), [`test_nonzero_reference_is_settled_before_a_strict_margin`](../../../tests/test_selector_thresholds.py#L60), [`test_exactly_reportable_utilities_still_need_settled_differences`](../../../tests/test_selector_thresholds.py#L84), [`test_lifted_gain_is_settled_and_all_calls_are_charged_once`](../../../tests/test_selector_thresholds.py#L112), [`test_price_in_child_alone_cannot_bypass_lossless_lifting`](../../../tests/test_selector_thresholds.py#L128), [`test_original_free_zero_threshold_studies_keep_native_binary_signals`](../../../tests/test_selector_thresholds.py#L140), [`test_zero_call_rule_can_reverse_the_decision_after_charging_acquisition_and_operations`](../../../tests/test_reuse_direct.py#L28), [`test_both_scenarios_are_reserved_even_with_zero_stress_and_mixed_controls`](../../../tests/test_reuse_direct.py#L49), [`test_decimal_stress_tie_blocks_direct_control_comparison`](../../../tests/test_reuse_direct.py#L83), [`test_mixed_direct_receipts_are_frozen_and_only_aggregate_results_leave_the_decision`](../../../tests/test_reuse_direct.py#L96), [`test_counts_must_be_explicit_exact_and_reconcile_to_the_stream_invoice`](../../../tests/test_reuse_direct.py#L123), [`test_setup_and_job_calls_share_one_lifetime_cap_without_borrowing_or_reclassification`](../../../tests/test_reuse_direct.py#L145), [`test_preflight_requires_every_new_control_and_checks_its_actual_setup_cost`](../../../tests/test_reuse_direct.py#L185), [`test_v2_and_v3_keep_the_original_evidence_and_stress_mean_screen`](../../../tests/test_reuse_direct.py#L208), [`test_price_each_stream_once_and_compare_both_scenarios`](../../../tests/test_audit_revision_cost.py#L13), [`test_one_success_or_repeated_history_invalidates_the_zero_event_claim`](../../../tests/test_audit_revision_cost.py#L51)

[Cited functions](graph.html#E2E-009) · 1 on candidate · 15 on earlier wheels only · 2 in archives only · 50 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 4 passed · 1 of 68 cited functions

[Installed cases](evidence/ranking-c5d2660.json) · c5d2660 · 3 passed · 3 of 68 cited functions

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 1 passed · 1 of 68 cited functions

[Installed cases](evidence/installed-bab6fae.json) · bab6fae · 3 passed · 3 of 68 cited functions

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 3 passed · 3 of 68 cited functions

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 5 passed · 5 of 68 cited functions

[Installed cases](evidence/installed-b28c087.json) · b28c087 · 1 passed · 1 of 68 cited functions

[Historical records](graph.html#E2E-009) · 2 of 68 checks recorded · 0 with matching files

### E2E-010

**covered** · Earlier register verified · Evidence class S

Transfer accumulated knowledge. Reproduce the named demonstration with independent data and report its limits.

The second kitchen starts with the first kitchen’s configuration and discovery root, then qualifies it on disjoint local cases. Tests check the source binding, independent verification and exclusion when recipient cases overlap source evidence. Transfer alone leaves the initial configuration active.

**Implementation** — [`run`](../../../examples/continuous_improvement.py#L50), [`Journal.inherit`](../../../src/librsi/autonomous/journal.py#L553), [`_development`](../../../src/librsi/autonomous/engine.py#L253), [`run`](../../../src/librsi/autonomous/engine.py#L488)

**Assertions** — [`test_transfer_drift_replacement_and_restart`](../../../tests/test_continuous_improvement.py#L12), [`test_transfer_requires_independent_evidence_and_does_not_install`](../../../tests/test_autonomous.py#L116), [`test_transfer_excludes_its_source_evidence_even_on_another_target`](../../../tests/test_autonomous.py#L373)

[Cited functions](graph.html#E2E-010) · 2 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 3 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 3 cited functions

[Historical records](graph.html#E2E-010) · 3 of 3 checks recorded · 0 with matching files

### E2E-011

**covered** · Earlier register verified · Evidence class S

Maintain the system autonomously. Reproduce the named demonstration with independent data and report its limits.

An authorized monitoring tick can withdraw a degraded revision and launch a separately qualified child run. Tests recover interrupted handoffs, preserve the remaining budget and reject stale publication after a newer revision. The host schedules ticks and supplies fresh cases. A resumed capacity comparison rejects a superseded dependency, charges the lost attempt and the two current measurements, and leaves the dependent suspended when the new configuration violates its cap. In eight independent processes alternating two installed builds, restarting a committed adoption returned its exact receipt, history and served output without additional measurements.

**Implementation** — [`run`](../../../examples/continuous_improvement.py#L50), [`monitor`](../../../src/librsi/autonomous/maintenance.py#L253), [`MonitoringJournal.measurement`](../../../src/librsi/autonomous/monitoring_journal.py#L93), [`MonitoringJournal.finish`](../../../src/librsi/autonomous/monitoring_journal.py#L122), [`_measure`](../../../src/librsi/autonomous/maintenance.py#L106), [`build-activation.md`](../../../docs/implementation/audit/build-activation.md), [`worker`](../../../docs/implementation/audit/activation.py#L69), [`compare`](../../../docs/implementation/audit/activation_check.py#L47)

**Assertions** — [`test_transfer_drift_replacement_and_restart`](../../../tests/test_continuous_improvement.py#L12), [`test_nested_replacement_replays_once_with_frozen_budget`](../../../tests/test_maintenance_recovery.py#L242), [`test_published_replacement_recovered_and_stale_adoption_guarded`](../../../tests/test_maintenance_recovery.py#L364), [`test_intervening_revision_fences_child_work`](../../../tests/test_maintenance_recovery.py#L283), [`test_resumed_advice_binds_current_pins_for_later_authorization`](../../../tests/test_review_dependencies.py#L116), [`test_parent_change_stops_further_work_and_reuse`](../../../tests/test_review_dependencies.py#L221), [`test_change_after_durable_issuance_stops_target_dispatch`](../../../tests/test_review_dependencies.py#L305), [`test_cross_installation_readers_preserve_the_bill_and_every_measurement`](../../../tests/test_audit_activation.py#L14), [`test_rereading_or_reordering_a_comparison_cannot_supply_missing_pairs`](../../../tests/test_audit_activation.py#L31)

[Cited functions](graph.html#E2E-011) · 2 on candidate · 1 on earlier wheels only · 2 in archives only · 4 unobserved

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 1 passed · 1 of 9 cited functions

[Installed cases](evidence/lifecycle-2eea04e.json) · 2eea04e · 2 passed · 2 of 9 cited functions

[Installed cases](evidence/lifecycle-b28c087.json) · b28c087 · 2 passed · 2 of 9 cited functions

[Historical records](graph.html#E2E-011) · 4 of 9 checks recorded · 0 with matching files

## B17 · Goals and executable measurement definitions

### EXT-001

**covered** · Earlier register verified · Evidence class N

A known-answer fixture produces exact numerator and denominator. Changing seconds to milliseconds, mean to p95 or the label revision changes the contract and prevents stale reuse. Reject a missing binding.

The rate fixture counts 8 correct out of 10 eligible cases. Unit, aggregation and label changes alter both roots and make tagged observations incompatible. Registration rejects an empty evaluator.

**Implementation** — [`Metric.measure`](../../../src/librsi/sessions/metrics.py#L113), [`Metric._read`](../../../src/librsi/sessions/metrics.py#L87), [`measure`](../../../src/librsi/sessions/metrics.py#L325)

**Assertions** — [`test_ext_001_metric_binding`](../../../tests/test_session_metrics.py#L39)

[Cited functions](graph.html#EXT-001) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#EXT-001) · 1 of 1 checks recorded · 1 with matching files

### EXT-002

**covered** · Earlier register verified · Evidence class N

Equivalent supported text and typed inputs resolve to the same executable criteria. Ambiguous “accuracy”, contradictory latency units or an unbound free-form utility yield needs-information before experiments.

Typed goals and supported text resolve to the same satisfaction and latency contract. Competing accuracy definitions, seconds against milliseconds and unknown utility stop planning with questions. Parsing preserves 12.5% even under one-digit host precision.

**Implementation** — [`interpret`](../../../src/librsi/sessions/intent.py#L134), [`_criterion`](../../../src/librsi/sessions/intent.py#L90), [`_resolve`](../../../src/librsi/sessions/planning.py#L223), [`plan`](../../../src/librsi/sessions/planning.py#L687)

**Assertions** — [`test_ext_002_intent`](../../../tests/test_goal_contracts.py#L83), [`test_invoice_and_reserve_do_not_inherit_provider_decimal_context`](../../../tests/test_audit_sessions.py#L21)

[Cited functions](graph.html#EXT-002) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Historical records](graph.html#EXT-002) · 1 of 2 checks recorded · 0 with matching files

### EXT-003

**covered** · Earlier register verified · Evidence class N

Exercise all 32 explicit or delegated combinations against a deterministic host. A proposal to change an explicit scorer, protected field, budget ceiling or adoption permission is rejected.

All 32 input combinations pin distinct plans and record each input origin. Proposal checks reject scorer, protected field, cap and adoption changes. A rejected paid preparation cannot start a trial.

**Implementation** — [`plan`](../../../src/librsi/sessions/planning.py#L687), [`Plan.validate_proposal`](../../../src/librsi/sessions/planning.py#L189), [`Actions.prepare`](../../../src/librsi/sessions/execution.py#L312)

**Assertions** — [`test_ext_003_authority`](../../../tests/test_goal_contracts.py#L170), [`test_unauthorized_prepared_candidates_consume_only_the_preparation_quote`](../../../tests/test_session_invoices.py#L279)

[Cited functions](graph.html#EXT-003) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-003) · 2 of 2 checks recorded · 0 with matching files

### EXT-004

**covered** · Earlier register verified · Evidence class N

A dry run has zero provider calls and writes. Metered discovery reduces the remaining cap. Refuse a changed binding or a plan unable to fund independent confirmation.

A dry plan leaves the profile absent and preparation uncalled. The $2 preparation and four $1 stages exhaust $6 once. A $5 plan and a changed registration fail admission.

**Implementation** — [`_estimate`](../../../src/librsi/sessions/planning.py#L344), [`admit`](../../../src/librsi/sessions/planning.py#L830), [`Sessions.plan`](../../../src/librsi/sessions/controller.py#L79), [`Actions.prepare`](../../../src/librsi/sessions/execution.py#L312)

**Assertions** — [`test_ext_004_plan`](../../../tests/test_goal_contracts.py#L293), [`test_session_discovery_and_caps_cover_every_stage`](../../../tests/test_session_routes.py#L158)

[Cited functions](graph.html#EXT-004) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-004) · 2 of 2 checks recorded · 0 with matching files

## B18 · Delegated targets, evaluators and cases

### EXT-005

**covered** · Earlier register verified · Evidence class N

A permitted new parameter is proposed, executed, qualified and replayed. Reject protected additions, replacement of an existing dimension, unknown execution semantics and unapproved side effects.

A registered boost proposal executes as 0.5, qualifies and reopens without another discovery or evaluation. Protected fields, replacement dimensions, missing execution bindings and declared side effects are rejected.

**Implementation** — [`Extension.__post_init__`](../../../src/librsi/sessions/inputs.py#L34), [`Scope.freeze`](../../../src/librsi/sessions/inputs.py#L141), [`Scope.execute`](../../../src/librsi/sessions/inputs.py#L133), [`Actions.prepare`](../../../src/librsi/sessions/execution.py#L312)

**Assertions** — [`test_ext_005_scope`](../../../tests/test_delegated_inputs.py#L59), [`test_ext_005_paid_discovery_and_restart`](../../../tests/test_delegated_inputs.py#L633)

[Cited functions](graph.html#EXT-005) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-005) · 2 of 2 checks recorded · 0 with matching files

### EXT-006

**covered** · Earlier register verified · Evidence class N

Block a paraphrased training case with a shared ancestor, a reused customer and a future outcome visible during search. A synthetic stress test remains labeled separately from real-world qualification.

The split checks reject shared ancestry, repeated customers, future outcomes and synthetic confirmations. The stress manifest counts generated cases separately and transferred exposure blocks transformed copies.

**Implementation** — [`Cohorts.__post_init__`](../../../src/librsi/sessions/inputs.py#L331), [`Cohorts.reserve`](../../../src/librsi/sessions/inputs.py#L372), [`CaseSource.curate`](../../../src/librsi/sessions/curation.py#L71), [`generate_stress`](../../../src/librsi/sessions/curation.py#L207)

**Assertions** — [`test_ext_006_splits`](../../../tests/test_delegated_inputs.py#L185), [`test_ext_006_transfer_retains_earlier_exposure_for_stress_and_scorers`](../../../tests/test_delegated_inputs.py#L666)

[Cited functions](graph.html#EXT-006) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-006) · 2 of 2 checks recorded · 2 with matching files

### EXT-007

**covered** · Earlier register verified · Evidence class N

Reject a length-biased proxy and a proxy-only win. A missing direct outcome permits an explicitly exploratory report but prevents a claim of real improvement.

Calibration replaces the length proxy with signal. A development gain of 1 becomes a direct loss of 1 and yields no recommendation. Without direct observations the exploratory report has no audit or target claim. Custom fit preparations also resume from a separate process without calling the fitter. A different solver identity cannot supply the saved report.

**Implementation** — [`fit_scorer`](../../../src/librsi/sessions/studies.py#L396), [`DevelopmentScorer.__call__`](../../../src/librsi/sessions/studies.py#L329), [`DevelopmentScorer.direct`](../../../src/librsi/sessions/studies.py#L337), [`Actions.sample`](../../../src/librsi/sessions/execution.py#L330), [`ScorerPreparation`](../../../src/librsi/sessions/studies.py#L478), [`_restore_report`](../../../src/librsi/sessions/studies.py#L432)

**Assertions** — [`test_ext_007_proxy`](../../../tests/test_delegated_inputs.py#L402), [`test_ext_007_scorer_and_fresh_study_share_one_session`](../../../tests/test_delegated_inputs.py#L710), [`test_registered_solver_survives_process_restart_and_rejects_rebinding`](../../../tests/test_fitter_and_replication.py#L126)

[Cited functions](graph.html#EXT-007) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 1 unobserved

[Historical records](graph.html#EXT-007) · 2 of 3 checks recorded · 0 with matching files

### EXT-008

**covered** · Earlier register verified · Evidence class N

Choose replay for known labels and a new measurement for an unobserved response. Cluster repeat customers. Report inadequate power or unavailable permissions instead of lowering the threshold.

The study assigns 16 rows to 8 customers, selects paired replay for labels and requires authorized candidate-bound judgments for new responses. Power, stratum and effective group shortfalls block admission.

**Implementation** — [`plan_study`](../../../src/librsi/sessions/studies.py#L145), [`Study.validate`](../../../src/librsi/sessions/studies.py#L84), [`study_questions`](../../../src/librsi/sessions/studies.py#L691), [`Actions.sample`](../../../src/librsi/sessions/execution.py#L330)

**Assertions** — [`test_ext_008_study`](../../../tests/test_delegated_inputs.py#L536), [`test_ext_008_session_design_preflight`](../../../tests/test_delegated_inputs.py#L754)

[Cited functions](graph.html#EXT-008) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-008) · 2 of 2 checks recorded · 0 with matching files

## B19 · Decisions with multiple objectives

### EXT-009

**covered** · Earlier register verified · Evidence class N

Check 1, 2, 5 and 12 metrics with mixed directions. A fast mean cannot conceal a failed p95 bound. Reject duplicate keys, incompatible scales and missing protected metrics.

The vector assertions cover 1, 2, 5 and 12 mixed-direction objectives. A faster mean with p95 of 180 ms fails a 100 ms guard. Duplicate keys, missing tail measurements and incompatible units raise errors.

**Implementation** — [`Goal.__post_init__`](../../../src/librsi/sessions/metrics.py#L208), [`Metric._read`](../../../src/librsi/sessions/metrics.py#L87), [`assess`](../../../src/librsi/sessions/metrics.py#L587)

**Assertions** — [`test_ext_009_vector`](../../../tests/test_objective_vectors.py#L44)

[Cited functions](graph.html#EXT-009) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#EXT-009) · 1 of 1 checks recorded · 1 with matching files

### EXT-010

**covered** · Earlier register verified · Evidence class N

At 80% accuracy, relative +10% targets 88% and +10 percentage points targets 90%. Reducing 200 ms by 10% targets 180 ms. Flag zero denominators and impossible goals. A noisy point estimate alone cannot qualify.

The checks distinguish 0.88 relative from 0.90 absolute at baseline 0.80 and require 180 ms from 200 ms. Zero or impossible baselines stop before another arm, and noisy 88% evidence stays inconclusive.

**Implementation** — [`Criterion._required`](../../../src/librsi/sessions/metrics.py#L187), [`thresholds`](../../../src/librsi/sessions/metrics.py#L331), [`_target_effect`](../../../src/librsi/sessions/metrics.py#L350), [`assess`](../../../src/librsi/sessions/metrics.py#L587)

**Assertions** — [`test_ext_010_relative`](../../../tests/test_objective_vectors.py#L106), [`test_stop_before_buying_an_impossible_comparison`](../../../tests/test_improvement_rounds.py#L176)

[Cited functions](graph.html#EXT-010) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-010) · 2 of 2 checks recorded · 2 with matching files

### EXT-011

**covered** · Earlier register verified · Evidence class N

With five competing outcomes, permuting keys preserves the frontier. Explicit preferences can change the winner. No weight compensates for a hard failure. An unresolved trade-off cannot publish.

Reversing five objectives preserves the frontier. Changing quality and cost preferences switches the winner while the protected failure remains excluded. An unresolved session pauses for review with no publication.

**Implementation** — [`select`](../../../src/librsi/sessions/metrics.py#L666), [`_select`](../../../src/librsi/sessions/rounds.py#L54), [`Investigation._finish`](../../../src/librsi/sessions/rounds.py#L1011), [`Investigation._publish_best`](../../../src/librsi/sessions/rounds.py#L997)

**Assertions** — [`test_ext_011_tradeoff`](../../../tests/test_objective_vectors.py#L151)

[Cited functions](graph.html#EXT-011) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#EXT-011) · 1 of 1 checks recorded · 0 with matching files

### EXT-012

**covered** · Earlier register verified · Evidence class N

The same evidence yields the same policy result across gates. A protected regression after application rolls back. A migrated historical fixture retains its original interpretation and hash.

The same goal and measurement values persist across search, confirmation, verification and audit. The interrupted adoption scenario exercises actual rollback for a failed latency guard. The historical action retains its risk policy hash, trial count and canonical encoding.

**Implementation** — [`assess`](../../../src/librsi/sessions/metrics.py#L587), [`Actions.sample`](../../../src/librsi/sessions/execution.py#L330), [`_Review.accepts`](../../../src/librsi/sessions/publication.py#L57), [`monitor`](../../../src/librsi/sessions/publication.py#L349)

**Assertions** — [`test_ext_012_gates`](../../../tests/test_objective_vectors.py#L252), [`test_ext_029_support_agent`](../../../tests/test_autonomy_acceptance.py#L95)

[Cited functions](graph.html#EXT-012) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-012) · 2 of 2 checks recorded · 0 with matching files

## B20 · Evidence and accounting across rounds

### EXT-013

**covered** · Earlier register verified · Evidence class N

Interrupt before trial dispatch, after a result and during publication. Resume to identical decisions and recorded costs with replay-safe bindings. Quarantine an unresolved external effect.

Reservation, settlement and checkpoint interruptions preserve the clean outcome root and $21 spend. Publication and rollback each recover once. An unresolved external call stays held. After expiry a simulated committed pass restores the active revision and settles $3 without another review.

**Implementation** — [`Actions._execute_reserved`](../../../src/librsi/sessions/execution.py#L272), [`publish`](../../../src/librsi/sessions/publication.py#L235), [`Investigation.finish_expired`](../../../src/librsi/sessions/rounds.py#L1043), [`SessionStore._finish_expired`](../../../src/librsi/sessions/store.py#L313)

**Assertions** — [`test_ext_013_controller`](../../../tests/test_improvement_rounds.py#L18), [`test_uncertain_external_result_is_quarantined_and_never_retried`](../../../tests/test_improvement_rounds.py#L60), [`test_ext_029_support_agent`](../../../tests/test_autonomy_acceptance.py#L95), [`test_expired_publication_reconciles_without_new_review`](../../../tests/test_audit_sessions.py#L118), [`test_expired_grant_recovers_a_committed_pass`](../../../tests/test_audit_sessions.py#L192)

[Cited functions](graph.html#EXT-013) · 0 on candidate · 1 on earlier wheels only · 3 in archives only · 1 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 6 passed · 1 of 5 cited functions

[Historical records](graph.html#EXT-013) · 3 of 5 checks recorded · 0 with matching files

### EXT-014

**covered** · Earlier register verified · Evidence class N

Under $100, concurrent $60 reservations cannot both succeed. With $80 spent and $15 reserved for testing, deny a $6 search. An interrupted provider bill stays reserved until reconciled.

Two connections competing for $60 under $100 yield one dispatch. After $80 spent and $15 protected a $6 search fails. A lost provider reply retains the full $8 hold and enforces a $7.50 invoice floor across restart. A one-digit host context preserves the $11 admission quote and $0.87 invoice.

**Implementation** — [`hold`](../../../src/librsi/sessions/_account.py#L160), [`SessionStore.reserve`](../../../src/librsi/sessions/store.py#L478), [`SessionStore.dispatch`](../../../src/librsi/sessions/store.py#L542), [`SessionStore._settle`](../../../src/librsi/sessions/store.py#L627), [`_Invoices.checkpoint`](../../../src/librsi/sessions/execution.py#L142), [`accounting`](../../../src/librsi/sessions/_account.py#L23), [`_Invoices.begin`](../../../src/librsi/sessions/execution.py#L104), [`total`](../../../src/librsi/sessions/host.py#L46)

**Assertions** — [`test_ext_014_budget`](../../../tests/test_session_store.py#L46), [`test_unfinished_invoice_preserves_prior_arms_and_nested_usage`](../../../tests/test_session_invoices.py#L176), [`test_invoice_and_reserve_do_not_inherit_provider_decimal_context`](../../../tests/test_audit_sessions.py#L21), [`test_low_precision_does_not_change_probe_or_approval_limits`](../../../tests/test_audit_sessions.py#L45)

[Cited functions](graph.html#EXT-014) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 2 unobserved

[Historical records](graph.html#EXT-014) · 2 of 4 checks recorded · 0 with matching files

### EXT-015

**covered** · Earlier register verified · Evidence class N

No new challenger reuses an opened cohort. A restart or extension cannot reset error spending. A prespecified null simulation meets its declared false-positive tolerance. Exhausted evidence leads to an inconclusive result.

The seeded 192-session null simulation checks a 5% error ceiling and a positive control. Restart and extension preserve consecutive looks, decreasing allocations and unique cohorts. A new request with depleted evidence reports inadequate evidence without a winner.

**Implementation** — [`look_alpha`](../../../src/librsi/sessions/metrics.py#L286), [`claim`](../../../src/librsi/sessions/_session_db.py#L94), [`Actions.sample`](../../../src/librsi/sessions/execution.py#L330), [`Investigation._audit`](../../../src/librsi/sessions/rounds.py#L972)

**Assertions** — [`test_ext_015_repeated_testing`](../../../tests/test_session_metrics.py#L192), [`test_receipt_recovery_never_reopens_independent_evidence`](../../../tests/test_session_invoices.py#L257)

[Cited functions](graph.html#EXT-015) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-015) · 2 of 2 checks recorded · 0 with matching files

### EXT-016

**covered** · Earlier register verified · Evidence class N

A later regression, budget stop or crash preserves the eligible earlier result. A change in workload invalidates stale evidence. Recommendation-only mode leaves the serving version untouched.

A failed later verification and budget stop retain the earlier audited 0.88 recommendation. Recovery restores the clean outcome, a changed workload binding fails, and recommendation-only execution leaves the active baseline unchanged.

**Implementation** — [`_select`](../../../src/librsi/sessions/rounds.py#L54), [`Sessions._contract`](../../../src/librsi/sessions/controller.py#L86), [`Sessions.report`](../../../src/librsi/sessions/controller.py#L273), [`Investigation._finish`](../../../src/librsi/sessions/rounds.py#L1011), [`Investigation._publish_best`](../../../src/librsi/sessions/rounds.py#L997)

**Assertions** — [`test_ext_016_milestones`](../../../tests/test_improvement_rounds.py#L86), [`test_ext_013_controller`](../../../tests/test_improvement_rounds.py#L18), [`test_ext_028_resume`](../../../tests/test_improvement_rounds.py#L113)

[Cited functions](graph.html#EXT-016) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#EXT-016) · 3 of 3 checks recorded · 0 with matching files

## B21 · Marginal returns and forecasts

### EXT-017

**covered** · Earlier register verified · Evidence class N

For a trace with repeated failures and a late win, report exact cost to first goal, total spend and marginal gain over each window. Zero spend, missing invoices and a changed distribution never produce a spurious slope.

Six attempts spend $1, with $0.80 through the first success. Checks cover each one-step slope and a two-step window. Zero-cost and incomplete windows suppress slopes, and a new distribution resets prior milestones. At one-digit host precision the curve and receipt still agree on $0.87.

**Implementation** — [`trajectory`](../../../src/librsi/sessions/forecast.py#L112), [`_read`](../../../src/librsi/sessions/forecast.py#L69), [`Investigation._record`](../../../src/librsi/sessions/rounds.py#L866)

**Assertions** — [`test_ext_017_curve`](../../../tests/test_return_forecasts.py#L19), [`test_failed_or_unqualified_rows_cannot_claim_milestones`](../../../tests/test_return_forecasts.py#L59), [`test_invoice_and_reserve_do_not_inherit_provider_decimal_context`](../../../tests/test_audit_sessions.py#L21), [`test_low_precision_does_not_change_probe_or_approval_limits`](../../../tests/test_audit_sessions.py#L45)

[Cited functions](graph.html#EXT-017) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 2 unobserved

[Historical records](graph.html#EXT-017) · 2 of 4 checks recorded · 0 with matching files

### EXT-018

**covered** · Earlier register verified · Evidence class N

Known saturating, linear, noisy, delayed-jump and shifted traces test calibration and abstention. Suppress an unstable ceiling when models disagree, data are sparse or the workload changes. Preserve a known mathematical bound separately.

The saturating trace covers the next gain and separates an estimated 0.15 ceiling from a 0.20 bound. Linear, noisy, delayed, conflicting, sparse and shifted traces suppress unreliable ceilings or abstain.

**Implementation** — [`_smooth_forecast`](../../../src/librsi/sessions/forecast.py#L313), [`_checks`](../../../src/librsi/sessions/forecast.py#L261), [`_ceiling`](../../../src/librsi/sessions/forecast.py#L238)

**Assertions** — [`test_ext_018_forecast`](../../../tests/test_return_forecasts.py#L77), [`test_conditional_ceiling_requires_all_origins_and_supported_gains`](../../../tests/test_return_forecasts.py#L120)

[Cited functions](graph.html#EXT-018) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-018) · 2 of 2 checks recorded · 0 with matching files

### EXT-019

**covered** · Earlier register verified · Evidence class N

Pause only after the configured number of supported low-return windows. A recoverable plateau triggers a bounded alternative when funded. Wide intervals produce uncertainty, never a confident plateau.

The policy waits for low upper bounds in windows 8 and 9. A funded alternative gets one bounded attempt and a later gain resumes progress. Wide uncertainty or an unsupported horizon prevents a plateau decision.

**Implementation** — [`Policy._checks`](../../../src/librsi/sessions/policies.py#L241), [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280), [`Investigation._decide`](../../../src/librsi/sessions/rounds.py#L307)

**Assertions** — [`test_ext_019_diminishing`](../../../tests/test_return_forecasts.py#L133), [`test_low_returns_try_each_affordable_method_once`](../../../tests/test_session_uncertainty.py#L22), [`test_plateau_requires_current_horizon_and_retained_precision`](../../../tests/test_return_forecasts.py#L167)

[Cited functions](graph.html#EXT-019) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#EXT-019) · 3 of 3 checks recorded · 0 with matching files

### EXT-020

**covered** · Earlier register verified · Evidence class N

At the same checkpoint, $0, $10 and $25 scenarios show incremental costs separately from sunk spend and remaining authority. Reject unsupported extrapolation and label an unfunded option. No preview executes work.

The preview prices $0, $10 and $25 separately from $100 sunk and $20 remaining. It marks $25 unfunded and abstains for $80. The test preserves the input trace and repeat inspection leaves the paused report unchanged.

**Implementation** — [`Policy.preview`](../../../src/librsi/sessions/policies.py#L162), [`Sessions.report`](../../../src/librsi/sessions/controller.py#L273), [`Investigation.preview_attempts`](../../../src/librsi/sessions/rounds.py#L659)

**Assertions** — [`test_ext_020_preview`](../../../tests/test_return_forecasts.py#L193), [`test_ext_028_resume`](../../../tests/test_improvement_rounds.py#L113)

[Cited functions](graph.html#EXT-020) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-020) · 2 of 2 checks recorded · 0 with matching files

## B22 · Spending and stopping policies

### EXT-021

**covered** · Earlier register verified · Evidence class N

Under simultaneous caps, halt before the next unaffordable action, return the best supported feasible recommendation and reconcile unused reservations. Finite search can finish early.

Simultaneous token, evaluation, compute, memory, call and dollar limits stop before another trial. Reconciliation returns unused holds and retains the qualified result. An empty menu reports search exhaustion.

**Implementation** — [`Investigation._options`](../../../src/librsi/sessions/rounds.py#L125), [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280), [`hold`](../../../src/librsi/sessions/_account.py#L160), [`invoice`](../../../src/librsi/sessions/_account.py#L214)

**Assertions** — [`test_ext_021_fixed`](../../../tests/test_spending_policies.py#L49), [`test_session_discovery_and_caps_cover_every_stage`](../../../tests/test_session_routes.py#L158)

[Cited functions](graph.html#EXT-021) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-021) · 2 of 2 checks recorded · 0 with matching files

### EXT-022

**covered** · Earlier register verified · Evidence class N

On the same trace, one policy stops at the first confirmed +10% and the other pursues a later +13%. Reject an apparent +11% that fails independent confirmation. Report an unmet goal separately from the stop reason.

An apparent 11% gain falls short on direct measurement. The stop policy exits at confirmed 10% while continuation retains 13%. Exhausting the menu reports the stop reason separately from target attainment.

**Implementation** — [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280), [`Investigation._record`](../../../src/librsi/sessions/rounds.py#L866), [`trajectory`](../../../src/librsi/sessions/forecast.py#L112)

**Assertions** — [`test_ext_022_target`](../../../tests/test_spending_policies.py#L120), [`test_unmet_target_is_distinct_from_search_exhaustion`](../../../tests/test_improvement_sessions.py#L321)

[Cited functions](graph.html#EXT-022) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-022) · 2 of 2 checks recorded · 0 with matching files

### EXT-023

**covered** · Earlier register verified · Evidence class N

A controlled cheap route reaches the same independently confirmed target for less total spend than a predetermined costly route. Include failed trials and confirmation. Show counterexamples where the heuristic loses.

The cheaper route reaches the same audited 0.88 for $9 versus $21, including the failed confirmation. Incorrect probability estimates make the policy fixture spend $29 versus $20 through qualification. The price per success is ranked before converting to a display value. A cheaper confirmation wins even when both stage totals print identically. Equal decimal quotients retain stable ordering.

**Implementation** — [`Policy._estimate`](../../../src/librsi/sessions/policies.py#L200), [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280), [`Investigation._attempt`](../../../src/librsi/sessions/rounds.py#L107), [`Investigation._options`](../../../src/librsi/sessions/rounds.py#L125)

**Assertions** — [`test_ext_023_least_cost`](../../../tests/test_spending_policies.py#L154), [`test_session_least_cost_counts_failed_direct_evidence`](../../../tests/test_session_routes.py#L80), [`test_rank_exact_cost_per_success_before_stable_ties`](../../../tests/test_session_value_precision.py#L63), [`test_session_least_cost_distinguishes_small_confirmation_prices`](../../../tests/test_session_value_precision.py#L127)

[Cited functions](graph.html#EXT-023) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 2 unobserved

[Historical records](graph.html#EXT-023) · 2 of 4 checks recorded · 0 with matching files

### EXT-024

**covered** · Earlier register verified · Evidence class N

A $12 expected incremental benefit justifies a $9 round and fails a $15 round at zero margin. Missing conversion rates return insufficient information. Recursive gains are valued once downstream.

Two periods of 30 uses value a 0.10 gain at $12. The policy buys $9 and rejects $15, requires traffic and conversion rates, and discounts a single downstream benefit including operating savings. The controller now keeps separate stage costs through ordinary decisions. A session formerly paying four receipts for a tie now issues none, including after reopening. Estimates retain the ratios behind rounded net values.

**Implementation** — [`Policy._value`](../../../src/librsi/sessions/policies.py#L139), [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280), [`plan`](../../../src/librsi/sessions/planning.py#L687), [`Policy._estimate`](../../../src/librsi/sessions/policies.py#L200), [`Investigation._options`](../../../src/librsi/sessions/rounds.py#L125), [`total`](../../../src/librsi/sessions/host.py#L46)

**Assertions** — [`test_ext_024_value`](../../../tests/test_spending_policies.py#L196), [`test_session_economics_include_confirmation_and_verification`](../../../tests/test_session_routes.py#L106), [`test_large_integer_traffic_gain_and_margin_ties_never_buy`](../../../tests/test_session_value_precision.py#L18), [`test_exact_net_order_and_strict_margin_survive_equal_display_values`](../../../tests/test_session_value_precision.py#L32), [`test_underflowing_surplus_requests_no_further_intervention`](../../../tests/test_session_value_precision.py#L53), [`test_risk_retains_adverse_costs_and_all_invoice_components`](../../../tests/test_session_value_precision.py#L77), [`test_session_rejects_full_obligation_before_dispatch_and_on_reopen`](../../../tests/test_session_value_precision.py#L100)

[Cited functions](graph.html#EXT-024) · 0 on candidate · 1 on earlier wheels only · 2 in archives only · 4 unobserved

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 7 cited functions

[Historical records](graph.html#EXT-024) · 2 of 7 checks recorded · 0 with matching files

### EXT-025

**covered** · Earlier register verified · Evidence class N

Use a fake clock to cover drift, a period rollover, an expired grant and two competing workers. No duplicate run or bill. Do not reuse prior holdouts, restart spending after a pause or reset a lifetime cap.

Fake-clock checks cover drift, rollover, expiry, stale leases and two competing workers. They verify one bill per stage, no reuse of an opened cohort, no work during pause and no renewal of the lifetime grant.

**Implementation** — [`Scheduler.claim_due`](../../../src/librsi/sessions/_schedule.py#L87), [`advance`](../../../src/librsi/sessions/_account.py#L87), [`Sessions.run_due`](../../../src/librsi/sessions/controller.py#L727), [`SessionStore.dispatch`](../../../src/librsi/sessions/store.py#L542)

**Assertions** — [`test_ext_025_continuous`](../../../tests/test_session_schedule.py#L52), [`test_ext_025_continuous`](../../../tests/test_session_store.py#L415), [`test_trigger_waits_for_explicit_review_and_one_increment`](../../../tests/test_session_schedule.py#L131), [`test_competing_controllers_execute_each_check_once`](../../../tests/test_session_schedule.py#L191)

[Cited functions](graph.html#EXT-025) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Historical records](graph.html#EXT-025) · 4 of 4 checks recorded · 0 with matching files

### EXT-026

**covered** · Earlier register verified · Evidence class N

Show the full path from 80% to a confirmed 88%, then 90% and a plateau. Preserve the best eligible version, stop spending and report. A plateau below 88% reports the missed target. A hard cap always wins.

The routing study progresses from 80% to verified 88% and audited 90% before pausing. A plateau at 86% misses the goal. An exhausted cap takes priority over supported low returns and preserves the best result.

**Implementation** — [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280), [`_select`](../../../src/librsi/sessions/rounds.py#L54), [`Investigation._finish`](../../../src/librsi/sessions/rounds.py#L1011), [`Sessions.report`](../../../src/librsi/sessions/controller.py#L273), [`Investigation._publish_best`](../../../src/librsi/sessions/rounds.py#L997)

**Assertions** — [`test_ext_026_compose`](../../../tests/test_spending_policies.py#L240), [`test_session_caps_take_precedence_over_a_supported_plateau`](../../../tests/test_session_routes.py#L201), [`test_accuracy_target_is_a_milestone_before_review`](../../../tests/test_autonomy_acceptance.py#L155)

[Cited functions](graph.html#EXT-026) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#EXT-026) · 3 of 3 checks recorded · 0 with matching files

## B23 · Product interfaces and continuation

### EXT-027

**covered** · Earlier register verified · Evidence class N

The same fixture yields equal metric, policy and outcome identities through all four interfaces. Unknown bindings, broadening a grant and leaking protected rows or labels fail. Historical clients keep their old behavior.

All four interfaces agree on metric, policy and outcome identities. The public Python projection matches the registered read response and excludes private labels and approval checkpoints. Unknown hosts and broader grants fail. The trusted operator report remains private and includes evaluator metadata.

**Implementation** — [`Sessions.report`](../../../src/librsi/sessions/controller.py#L273), [`RegisteredSessions.request`](../../../src/librsi/service/sessions.py#L437), [`_view`](../../../src/librsi/service/sessions.py#L85), [`_run`](../../../src/librsi/cli/main.py#L103), [`create_http_app`](../../../src/librsi/http/app.py#L95), [`create_mcp_server`](../../../src/librsi/mcp/server.py#L45), [`Sessions.public_report`](../../../src/librsi/sessions/controller.py#L265), [`_public_result`](../../../src/librsi/service/sessions.py#L413)

**Assertions** — [`test_ext_027_interfaces`](../../../tests/test_improvement_sessions.py#L33), [`test_independent_transport_runs_share_the_mixed_contract`](../../../tests/test_improvement_sessions.py#L365), [`test_legacy_risk_fields_preserve_exact_actions_and_semantic_roots`](../../../tests/test_historical_actions.py#L14), [`test_public_python_report_matches_registered_read_without_operator_evidence`](../../../tests/test_audit_live.py#L269)

[Cited functions](graph.html#EXT-027) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 1 unobserved

[Historical records](graph.html#EXT-027) · 3 of 4 checks recorded · 0 with matching files

### EXT-028

**covered** · Earlier register verified · Evidence class N

After a plateau, silence causes no new work. A repeated approval ID buys at most one increment. A stale checkpoint or changed scoring contract requires a new plan. Declining retains the earlier result.

Repeated inspection leaves a plateau paused. A stale checkpoint or changed scorer fails, and replaying one $11 approval buys one round and audit. A declined continuation preserves the recommendation without more spending.

**Implementation** — [`Sessions.resume`](../../../src/librsi/sessions/controller.py#L526), [`SessionStore.resume`](../../../src/librsi/sessions/store.py#L331), [`increment_allowance`](../../../src/librsi/sessions/_account.py#L233)

**Assertions** — [`test_ext_028_resume`](../../../tests/test_improvement_rounds.py#L113), [`test_ext_028_resume`](../../../tests/test_improvement_sessions.py#L420), [`test_resume_compute_only_session_with_an_explicit_allowance`](../../../tests/test_improvement_sessions.py#L266)

[Cited functions](graph.html#EXT-028) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#EXT-028) · 3 of 3 checks recorded · 0 with matching files

## B24 · Independent demonstrations and release checks

### EXT-029

**covered** · Earlier register verified · Evidence class N

A deterministic simulator tests a win, tail-latency regression, missing labels and an interrupted adoption. Block unsupported CSAT claims. Independently observed service outcomes are required before claiming live benefit.

The support fixture exercises a win, a tail regression, missing surveys, interrupted adoption and rollback. A simulator cannot authorize its own service benefit. Verification binds each arm to exact rows, configuration, panel, time and operation. Invalid, replayed, stale or flat outcomes cannot earn the claim. This tests the gate with a controlled signer. It measures no actual service impact.

**Implementation** — [`registration`](../../../examples/session_support.py#L126), [`_SurveyPanel.validate`](../../../examples/session_support.py#L111), [`publish`](../../../src/librsi/sessions/publication.py#L235), [`monitor`](../../../src/librsi/sessions/publication.py#L349), [`OutcomeSource.validate`](../../../src/librsi/sessions/outcomes.py#L75), [`OutcomeSource.authenticate`](../../../src/librsi/sessions/outcomes.py#L105), [`Actions.sample`](../../../src/librsi/sessions/execution.py#L330), [`Sessions.report`](../../../src/librsi/sessions/controller.py#L273)

**Assertions** — [`test_ext_029_support_agent`](../../../tests/test_autonomy_acceptance.py#L95), [`test_stale_or_altered_surveys_cannot_qualify`](../../../tests/test_session_examples.py#L48), [`test_support_rejects_a_survey_reused_for_the_next_ticket`](../../../tests/test_session_examples.py#L93), [`test_simulator_cannot_authorize_its_own_claim`](../../../tests/test_audit_live.py#L249), [`test_signed_audit_requires_both_arms_and_expires_on_read`](../../../tests/test_audit_live.py#L151), [`test_invalid_or_unfavorable_audit_cannot_claim_live_benefit`](../../../tests/test_audit_live.py#L193), [`test_receipt_replay_cannot_cross_profiles_with_identical_sessions`](../../../tests/test_audit_live.py#L202), [`test_host_must_pin_an_independent_fresh_survey`](../../../tests/test_audit_live.py#L222), [`test_weighted_gain_cannot_certify_a_flat_survey`](../../../tests/test_audit_live.py#L213)

[Cited functions](graph.html#EXT-029) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 6 unobserved

[Historical records](graph.html#EXT-029) · 3 of 9 checks recorded · 0 with matching files

### EXT-030

**covered** · Earlier register verified · Evidence class N

Recover the four-to-two-operation quadratic rewrite and check 64 held-out inputs. Reject an expression that fits the nine training points only. Unknown proof status or a timeout must not authorize exact substitution.

The example recovers (x + 1)**2 and reduces four operations to two. It checks both executables on all 64 audit inputs and withholds substitution after a nine-point overfit, unknown proof or timeout.

**Implementation** — [`_discovery`](../../../examples/session_math.py#L50), [`evaluate`](../../../examples/session_math.py#L78), [`registration`](../../../examples/session_math.py#L151)

**Assertions** — [`test_ext_030_math`](../../../tests/test_autonomy_acceptance.py#L185), [`test_audit_runs_both_executables_at_every_new_input`](../../../tests/test_session_examples.py#L110)

[Cited functions](graph.html#EXT-030) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-030) · 2 of 2 checks recorded · 2 with matching files

### EXT-031

**covered** · Earlier register verified · Evidence class N

Publish replayable per-run costs, target attainment, time to qualification, false decisions, premature stops, lost gains, interval calibration and abstentions. Include failures and censored runs. Report uncertainty on differences.

The benchmark reconstructs matched differences for costs, attainment, qualification time, false decisions, premature stops and lost gain. The retained-summary comparison includes interval coverage, failures, censored runs and abstentions. A small replay rejects altered evidence and bills.

**Implementation** — [`trial`](../../../benchmarks/session_policies.py#L221), [`_aggregate`](../../../benchmarks/session_policies.py#L379), [`summarize`](../../../benchmarks/session_policies.py#L428), [`check`](../../../benchmarks/session_policies.py#L482)

**Assertions** — [`test_ext_031_benchmark`](../../../tests/test_autonomy_acceptance.py#L239), [`test_final_audit_is_independent_of_policy_choices`](../../../tests/test_session_examples.py#L139)

[Cited functions](graph.html#EXT-031) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#EXT-031) · 2 of 2 checks recorded · 2 with matching files

### EXT-032

**partial** · Earlier register verified · Evidence class N

Validate every task ID and dependency, run the register check and installed examples, and pass fast, affected slow, full coverage and package gates for the integrated revision. Attach exact revisions and commands to each verified item.

The compatibility tests invoke the register validator, check historical task and archive digests and decode both legacy application actions. The installed-session utility checks invoices and restart behavior. The 22ee979 source distribution and wheel reproduced seven public session scenarios including support, overfitting and exact symbolic checks.

**Limit** — The current integrated fast and full regression and coverage gates were excluded. Original records do not establish this build's coverage or independent execution of every task.

**Implementation** — [`validate_register`](../../../docs/implementation/render.py#L164), [`scenario`](../../../tools/qualify_sessions.py#L122), [`session-verification.md`](../../../docs/implementation/session-verification.md), [`examples`](../../../docs/implementation/audit/installed_candidate.py#L160)

**Assertions** — [`test_ext_032_compatibility`](../../../tests/test_autonomy_acceptance.py#L274), [`test_preserved_program`](../../../tests/test_adaptive_program.py#L40), [`test_installed_qualification_preserves_refusals_bills_and_artifacts`](../../../tests/test_audit_installed_candidate.py#L17)

[Cited functions](graph.html#EXT-032) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 1 unobserved

[Historical records](graph.html#EXT-032) · 2 of 3 checks recorded · 0 with matching files

## B25 · Frozen decisions and comparisons

### ADP-001

**covered** · Earlier register verified · Evidence class N

Pin both design identities, primary outcomes, power assumptions and independent splits before measuring retained workloads.

The runners verify pinned protocols before sampling. Tests hash both designs and the independent follow-up, check primary contrasts and power, and separate historical seeds from 224 new pairs and protected evaluation splits.

**Implementation** — [`design`](../../../benchmarks/exploration.py#L40), [`_freeze`](../../../benchmarks/contextual.py#L224), [`_evidence`](../../../benchmarks/contextual.py#L231), [`trial`](../../../benchmarks/contextual.py#L451)

**Assertions** — [`test_frozen_designs`](../../../tests/test_adaptive_program.py#L25), [`test_exploration_design`](../../../tests/test_exploration_study.py#L16), [`test_exploration_power`](../../../tests/test_exploration_study.py#L37), [`test_contextual_protocol_and_power`](../../../tests/test_contextual_study.py#L15), [`test_contextual_search_prefixes_and_split_isolation`](../../../tests/test_contextual_study.py#L36)

[Cited functions](graph.html#ADP-001) · 0 on candidate · 0 on earlier wheels only · 5 in archives only · 0 unobserved

[Historical records](graph.html#ADP-001) · 5 of 5 checks recorded · 5 with matching files

## B26 · Delayed gains and exploration

### ADP-002

**covered** · Earlier register verified · Evidence class N

No ordinary trial consumes the earmark early. Actual spend including failed probes and attempts never exceeds authorization under enforceable quotes.

At $26 a second ordinary route would consume the $10 probe allowance. The corrected policy stops after $11 including audit, while $36 funds both routes. Dispatch rechecks the hold, failed probes count against it and $3 setup can precede a fully funded probe.

**Implementation** — [`Exploration.plan`](../../../src/librsi/sessions/exploration.py#L124), [`Exploration.usage`](../../../src/librsi/sessions/exploration.py#L82), [`Actions._reserve`](../../../src/librsi/sessions/execution.py#L222), [`hold`](../../../src/librsi/sessions/_account.py#L160), [`Investigation._decide`](../../../src/librsi/sessions/rounds.py#L307)

**Assertions** — [`test_exploration_reserve`](../../../tests/test_exploration_policy.py#L174), [`test_exploration_probe_reconciliation`](../../../tests/test_exploration_sessions.py#L231), [`test_exploration_rechecks_the_hold_at_dispatch`](../../../tests/test_exploration_sessions.py#L529), [`test_ordinary_routes_preserve_unspent_probe_dollars`](../../../tests/test_audit_sessions.py#L70), [`test_paid_setup_can_precede_a_probe_with_no_ordinary_budget`](../../../tests/test_audit_sessions.py#L99), [`test_low_precision_does_not_change_probe_or_approval_limits`](../../../tests/test_audit_sessions.py#L45)

[Cited functions](graph.html#ADP-002) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 3 unobserved

[Historical records](graph.html#ADP-002) · 3 of 6 checks recorded · 0 with matching files

### ADP-003

**covered** · Earlier register verified · Evidence class N

Distinguish evidence of past jumps from untested possibilities. Abstain with insufficient data, after drift or when prediction would leak future observations.

The forecast matches earlier quiet intervals at the current age and treats the open interval as censored. Three matched gaps yield a 2/3 recovery estimate. Sparse, shifted, incomplete, dependent and flat histories abstain.

**Implementation** — [`_delayed`](../../../src/librsi/sessions/forecast.py#L432), [`_smooth_forecast`](../../../src/librsi/sessions/forecast.py#L313), [`Policy.preview`](../../../src/librsi/sessions/policies.py#L162)

**Assertions** — [`test_delayed_forecast`](../../../tests/test_exploration_policy.py#L62), [`test_exploration_delayed_gain_summary`](../../../tests/test_exploration_sessions.py#L554)

[Cited functions](graph.html#ADP-003) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#ADP-003) · 2 of 2 checks recorded · 0 with matching files

### ADP-004

**covered** · Earlier register verified · Evidence class N

Duplicates and invalid choices cannot inflate coverage. Unknown or open domains cannot claim complete coverage.

Five rows contain four attempted configurations and only two distinct measured choices out of ten. Scope checks reject unregistered dimensions and duplicate expanded candidates. Open real domains and oversized conditional spaces retain an unknown extent.

**Implementation** — [`Exploration.coverage`](../../../src/librsi/sessions/exploration.py#L100), [`space_size`](../../../src/librsi/sessions/opportunities.py#L62), [`Scope.freeze`](../../../src/librsi/sessions/inputs.py#L141)

**Assertions** — [`test_space_coverage`](../../../tests/test_exploration_policy.py#L105), [`test_exploration_scope_extent`](../../../tests/test_exploration_sessions.py#L329), [`test_exploration_probe_reconciliation`](../../../tests/test_exploration_sessions.py#L231), [`test_ext_005_scope`](../../../tests/test_delegated_inputs.py#L59)

[Cited functions](graph.html#ADP-004) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Historical records](graph.html#ADP-004) · 4 of 4 checks recorded · 0 with matching files

### ADP-005

**covered** · Earlier register verified · Evidence class N

Exercise flat, sparse and delayed trajectories, alternatives within a method, grant exhaustion, cancellation and economic vetoes.

Flat, sparse and delayed trajectories change patience and strategy choice. Tests distinguish distant alternatives within one method and verify that cancellation, meter exhaustion, insufficient evidence and a negative value calculation prevent another probe.

**Implementation** — [`Exploration.plan`](../../../src/librsi/sessions/exploration.py#L124), [`Policy.decide`](../../../src/librsi/sessions/policies.py#L280)

**Assertions** — [`test_adaptive_patience`](../../../tests/test_exploration_policy.py#L149), [`test_exploration_precedence`](../../../tests/test_exploration_policy.py#L223), [`test_delayed_forecast`](../../../tests/test_exploration_policy.py#L62), [`test_exploration_hard_meters_and_evidence`](../../../tests/test_exploration_sessions.py#L176)

[Cited functions](graph.html#ADP-005) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Historical records](graph.html#ADP-005) · 4 of 4 checks recorded · 0 with matching files

## B27 · Development history and strategy transfer

### ADP-006

**covered** · Earlier register verified · Evidence class N

Reject inconsistent duplicates and protected rows. Restore evidence and reproduce proposal identities after restart.

Reload and import reproduce proposal identities and preserve failed trials and spend. Conflicting task traces, duplicate evidence, protected rows and rehashed envelopes with altered inner evidence are rejected.

**Implementation** — [`StrategyMemory.observe`](../../../src/librsi/strategy_memory.py#L295), [`StrategyMemory._add`](../../../src/librsi/strategy_memory.py#L283), [`StrategyMemory.load`](../../../src/librsi/strategy_memory.py#L463), [`check_stage`](../../../src/librsi/_strategy_evidence.py#L362)

**Assertions** — [`test_replay_and_import_preserve_failures`](../../../tests/test_strategy_memory.py#L115), [`test_deduplicate_task_trace_and_declared_evidence_before_training`](../../../tests/test_strategy_memory.py#L155), [`test_unrelated_work_and_holdouts_are_rejected`](../../../tests/test_strategy_memory.py#L74), [`test_rehashed_envelopes_still_validate_inner_invariants`](../../../tests/test_strategy_memory.py#L318)

[Cited functions](graph.html#ADP-006) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Historical records](graph.html#ADP-006) · 4 of 4 checks recorded · 0 with matching files

### ADP-007

**covered** · Earlier register verified · Evidence class N

Proposals execute in the existing portfolio and reflect successes and failures without executing source callbacks.

The learned grid preference changes the native search score from 0 to 1 at the same three-evaluation limit. Failures influence later revisions. Proposals can be reproduced from serialized measurements without source evaluators.

**Implementation** — [`StrategyMemory.propose`](../../../src/librsi/strategy_memory.py#L330), [`_history`](../../../src/librsi/strategy_memory.py#L242), [`evaluate_selector`](../../../src/librsi/recursion.py#L358)

**Assertions** — [`test_revision_drives_native_search`](../../../tests/test_strategy_memory.py#L47), [`test_replay_and_import_preserve_failures`](../../../tests/test_strategy_memory.py#L115), [`test_only_measured_native_programs_are_portable`](../../../tests/test_strategy_memory.py#L263)

[Cited functions](graph.html#ADP-007) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#ADP-007) · 3 of 3 checks recorded · 0 with matching files

### ADP-008

**covered** · Earlier register verified · Evidence class N

Reject incompatible sources, avoid holdout leakage and decline unsupported transfer.

Mismatched family, version, features, size, baseline or cost exclude sources. Protected observations cannot train a proposal. Unsupported transfers return no candidate and failed or transferred attempts earn no credit.

**Implementation** — [`TaskContext.relatedness`](../../../src/librsi/_strategy_evidence.py#L186), [`StrategyMemory.propose`](../../../src/librsi/strategy_memory.py#L330), [`SelectorRevision.compatible`](../../../src/librsi/strategy_memory.py#L89)

**Assertions** — [`test_unrelated_work_and_holdouts_are_rejected`](../../../tests/test_strategy_memory.py#L74), [`test_constraints_and_failed_or_transferred_runs_never_earn_credit`](../../../tests/test_strategy_memory.py#L181), [`test_deduplicate_task_trace_and_declared_evidence_before_training`](../../../tests/test_strategy_memory.py#L155)

[Cited functions](graph.html#ADP-008) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#ADP-008) · 3 of 3 checks recorded · 0 with matching files

## B28 · Authorized exploration across sessions

### ADP-009

**covered** · Earlier register verified · Evidence class N

Hard limits, lease ownership, failures, restart and other resources cannot be bypassed by exploratory work.

The session reopens with 31 receipts and one $10 probe in $101 spent. Other tests reconcile failed work once and stop at token limits or expiry. An expired worker cannot dispatch a reserved probe. Its replacement settles the $10 probe once and pays $1 for the audit.

**Implementation** — [`Actions._reserve`](../../../src/librsi/sessions/execution.py#L222), [`SessionStore.dispatch`](../../../src/librsi/sessions/store.py#L542), [`check_worker`](../../../src/librsi/sessions/_schedule.py#L40), [`report`](../../../src/librsi/sessions/opportunities.py#L122)

**Assertions** — [`test_exploration_probe_receipts_and_replay`](../../../tests/test_exploration_sessions.py#L100), [`test_exploration_probe_reconciliation`](../../../tests/test_exploration_sessions.py#L231), [`test_exploration_metered_recovery`](../../../tests/test_exploration_sessions.py#L268), [`test_exploration_schedule_and_expiry`](../../../tests/test_exploration_sessions.py#L356), [`test_exploration_hard_meters_and_evidence`](../../../tests/test_exploration_sessions.py#L176), [`test_ext_025_continuous`](../../../tests/test_session_store.py#L415), [`test_interrupted_probe_requires_current_scheduler_lease`](../../../tests/test_audit_sessions.py#L237)

[Cited functions](graph.html#ADP-009) · 0 on candidate · 0 on earlier wheels only · 6 in archives only · 1 unobserved

[Historical records](graph.html#ADP-009) · 6 of 7 checks recorded · 0 with matching files

### ADP-010

**covered** · Earlier register verified · Evidence class N

Silence buys nothing. Decline or replay an approval without additional unauthorized spending or duplicate decisions.

Repeated reporting leaves the review paused. One approval raises spend from $21 to $32. Replaying it repeats no work, declining preserves existing receipts and later approvals retain the original exploration caps.

**Implementation** — [`Sessions.resume`](../../../src/librsi/sessions/controller.py#L526), [`SessionStore.resume`](../../../src/librsi/sessions/store.py#L331), [`report`](../../../src/librsi/sessions/opportunities.py#L122), [`RegisteredSessions.request`](../../../src/librsi/service/sessions.py#L437)

**Assertions** — [`test_exploration_resume_and_decline`](../../../tests/test_exploration_sessions.py#L142), [`test_exploration_reports_in_registered_service`](../../../tests/test_exploration_sessions.py#L434), [`test_exploration_each_approval_keeps_all_caps`](../../../tests/test_exploration_sessions.py#L207)

[Cited functions](graph.html#ADP-010) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#ADP-010) · 3 of 3 checks recorded · 0 with matching files

### ADP-011

**covered** · Earlier register verified · Evidence class N

Exercise configured routes, implicit options and missing evidence. Preserve original defaults and binding identities.

Configured routes and generated grid or adaptive offers enter the same funding check. Missing evidence prevents a probe. Tests pin the historical policy digest and verify that opt-in exploration changes the contract.

**Implementation** — [`Investigation._options`](../../../src/librsi/sessions/rounds.py#L125), [`alternatives`](../../../src/librsi/sessions/opportunities.py#L87), [`_estimate`](../../../src/librsi/sessions/planning.py#L344), [`Policy.to_dict`](../../../src/librsi/sessions/policies.py#L102)

**Assertions** — [`test_exploration_implicit_search`](../../../tests/test_exploration_sessions.py#L308), [`test_exploration_admission`](../../../tests/test_exploration_sessions.py#L57), [`test_exploration_hard_meters_and_evidence`](../../../tests/test_exploration_sessions.py#L176), [`test_exploration_contract`](../../../tests/test_exploration_policy.py#L33)

[Cited functions](graph.html#ADP-011) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Historical records](graph.html#ADP-011) · 4 of 4 checks recorded · 0 with matching files

## B29 · Gated recursive selection

### ADP-012

**covered** · Earlier register verified · Evidence class N

Show short and long reuse horizons and decline work before evaluations when economics, support or downstream budget are insufficient.

A discounted two-period forecast funds 48 evaluations and two units of overhead for long reuse. Short horizons, break-even value, unsupported history or an insufficient downstream reserve trigger a skip before selector calls.

**Implementation** — [`_forecast`](../../../src/librsi/contextual.py#L219), [`optimize_contextual`](../../../src/librsi/contextual.py#L457), [`ReuseEconomics.benefit`](../../../src/librsi/contextual.py#L89)

**Assertions** — [`test_contextual_economics`](../../../tests/test_contextual_recursion.py#L125), [`test_contextual_isolation`](../../../tests/test_contextual_recursion.py#L220), [`test_contextual_compute_reserves_are_enforced`](../../../tests/test_contextual_profile.py#L278), [`test_contextual_profile`](../../../tests/test_contextual_profile.py#L24)

[Cited functions](graph.html#ADP-012) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Historical records](graph.html#ADP-012) · 4 of 4 checks recorded · 0 with matching files

### ADP-013

**covered** · Earlier register verified · Evidence class N

Enforce task isolation, symmetric evaluation limits, protected scores and failure accounting. A failed gate keeps the original selector.

The comparison freezes one finalist before independent panels and gives both arms the same three-evaluation limit. Reused tasks fail isolation. Failures at cumulative calls 1, 13 or 31 retain their cost and keep the incumbent.

**Implementation** — [`_Comparison.measure`](../../../src/librsi/contextual.py#L343), [`optimize_contextual`](../../../src/librsi/contextual.py#L457)

**Assertions** — [`test_contextual_qualification`](../../../tests/test_contextual_recursion.py#L78), [`test_freeze_one_finalist_before_opening_two_independent_panels`](../../../tests/test_contextual_recursion.py#L170), [`test_contextual_isolation`](../../../tests/test_contextual_recursion.py#L220), [`test_rejection_never_uses_a_holdout_to_select_an_alternative`](../../../tests/test_contextual_recursion.py#L283), [`test_failed_attempts_consume_their_share_and_close_the_study`](../../../tests/test_contextual_recursion.py#L309)

[Cited functions](graph.html#ADP-013) · 0 on candidate · 0 on earlier wheels only · 5 in archives only · 0 unobserved

[Historical records](graph.html#ADP-013) · 5 of 5 checks recorded · 0 with matching files

## B30 · Reusable profile integration

### ADP-014

**covered** · Earlier register verified · Evidence class N

Recover the decision after restart, preserve independent final evaluation and active configuration authority, and avoid charging twice.

The profile reopens a recorded grid decision without a second bill. Independent final qualification recommends wait 0 and keeps wait 63 active. Interrupted panels stay closed and an unresolved $0.25 dispatch reconciles once. A fresh contextual dispatch persists its compute unit before calling the host. Settlement distinguishes older disputed invoices, records actual overruns and never reopens the interrupted comparison.

**Implementation** — [`select`](../../../src/librsi/autonomous/adaptation.py#L278), [`reconcile`](../../../src/librsi/autonomous/adaptation.py#L443), [`Journal.save`](../../../src/librsi/autonomous/journal.py#L443), [`_selector`](../../../src/librsi/autonomous/engine.py#L48)

**Assertions** — [`test_contextual_profile`](../../../tests/test_contextual_profile.py#L24), [`test_interrupted_selector_never_reopens_a_panel`](../../../tests/test_contextual_profile.py#L155), [`test_unresolved_selector_dispatch_is_fenced`](../../../tests/test_contextual_profile.py#L180), [`test_legacy_contextual_receipt_includes_unknown_native_charge`](../../../tests/test_callback_issuance.py#L186), [`test_reconciled_selector_keeps_its_charge_and_abandons_interrupted_panel`](../../../tests/test_callback_issuance.py#L213), [`test_contextual_overrun_revokes_authority_and_preserves_actual_bill`](../../../tests/test_callback_issuance.py#L233)

[Cited functions](graph.html#ADP-014) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 3 unobserved

[Historical records](graph.html#ADP-014) · 3 of 6 checks recorded · 0 with matching files

### ADP-015

**covered** · Earlier register verified · Evidence class N

Reject drift and leakage and confirm skip decisions leave budget for direct work. Unchanged clients retain original behavior.

Repeated evidence is fenced and changed features or scoring remove incompatible history. A skipped selector comparison leaves three direct experiments and 40 compute units. The baseline client replays its recommendation under its original budget.

**Implementation** — [`pin`](../../../src/librsi/autonomous/adaptation.py#L158), [`_history`](../../../src/librsi/autonomous/adaptation.py#L211), [`select`](../../../src/librsi/autonomous/adaptation.py#L278)

**Assertions** — [`test_contextual_scope_and_drift`](../../../tests/test_contextual_profile.py#L69), [`test_contextual_compute_reserves_are_enforced`](../../../tests/test_contextual_profile.py#L278), [`test_contextual_uses_comparable_prefixes_before_limiting_history`](../../../tests/test_contextual_profile.py#L253), [`test_recommendation_budget_freeze_and_exact_replay`](../../../tests/test_autonomous.py#L31)

[Cited functions](graph.html#ADP-015) · 1 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#ADP-015) · 4 of 4 checks recorded · 0 with matching files

## B31 · Stopping study

### ADP-016

**covered** · Earlier register verified · Evidence class N

Report paired target recovery, missed improvement, wasted spending and uncertainty, including null and exhausted controls.

The retained 5,440-run summary checks matched target recoveries, missed gains, wasted dollars and paired uncertainty. Null and exhausted workloads remain in the comparison. Small replay and invoice checks catch altered outcomes and spending.

**Implementation** — [`score`](../../../benchmarks/exploration.py#L302), [`_primary`](../../../benchmarks/exploration.py#L408), [`_differences`](../../../benchmarks/exploration.py#L462), [`summarize`](../../../benchmarks/exploration.py#L479)

**Assertions** — [`test_retained_exploration`](../../../tests/test_exploration_study.py#L50), [`test_exploration_accounting`](../../../tests/test_exploration_study.py#L75), [`test_paired_exploration_replay`](../../../tests/test_exploration_study.py#L117)

[Cited functions](graph.html#ADP-016) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#ADP-016) · 3 of 3 checks recorded · 3 with matching files

## B32 · Independent reuse study

### ADP-017

**covered** · Earlier register verified · Evidence class N

Include overhead, failed proposals, reuse horizons and unrelated tasks. Retain paired intervals and inconclusive results.

The retained summaries compare reuse at 8, 32 and 128 tasks with a 512-task follow-up. They include overhead, failed calls and 104 unrelated blocks without a proposal. Tests preserve paired intervals and inconclusive contrasts.

**Implementation** — [`_outcome`](../../../benchmarks/contextual.py#L407), [`_validate`](../../../benchmarks/contextual.py#L500), [`_contrast`](../../../benchmarks/contextual.py#L592), [`verify`](../../../benchmarks/contextual.py#L694)

**Assertions** — [`test_retained_contextual_studies`](../../../tests/test_contextual_study.py#L118), [`test_contextual_full_invoices_and_failures`](../../../tests/test_contextual_study.py#L57), [`test_contextual_no_silent_exclusions_or_post_selection_changes`](../../../tests/test_contextual_study.py#L82), [`test_contextual_protocol_and_power`](../../../tests/test_contextual_study.py#L15)

[Cited functions](graph.html#ADP-017) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 0 unobserved

[Historical records](graph.html#ADP-017) · 4 of 4 checks recorded · 4 with matching files

## B33 · Integrated checks and handoff

### ADP-018

**covered** · Earlier register verified · Evidence class N

Run both workflows from an installed distribution outside the repository.

The example test checks the delayed gain, $16 wasted on the flat workload, zero short-horizon comparisons and 54 long-horizon evaluations with a qualified recommendation and unchanged active profile. Both source-archive examples passed against the installed wheel at 8cf4dd4 from outside the checkout. An identical second run of the dispatch example replayed the result from the profile.

**Limit** — Measured on CPython 3.12.14 for the identified wheel only.

**Implementation** — [`compare`](../../../examples/adaptive_stopping.py#L91), [`demonstrate`](../../../examples/strategy_reuse.py#L74), [`installed_files`](../../../tools/check_install.py#L30), [`installed-8cf4dd4.json`](../../../docs/implementation/audit/evidence/installed-8cf4dd4.json)

**Assertions** — [`test_packaged_examples`](../../../tests/test_adaptive_program.py#L94)

[Cited functions](graph.html#ADP-018) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#ADP-018) · 1 of 1 checks recorded · 0 with matching files

### ADP-019

**covered** · Earlier register verified · Evidence class N

Preserve 252 records and both old studies. Verify the dependency graph, targeted regressions, source integrity and packaged code.

The register check pins the original 252 tasks, dependencies and earlier study digests. The installation utility compares installed package files with the wheel RECORD hashes. For the historical release, all 478 manifest entries and five retained study archives match. Three clean builds reproduced the exact wheel. The installed 256 files and both example transcripts match the handoff. This does not qualify the current release.

**Implementation** — [`validate_register`](../../../docs/implementation/render.py#L164), [`installed_files`](../../../tools/check_install.py#L30), [`adaptive-final.sha256`](../../../docs/implementation/adaptive-final.sha256), [`retained`](../../../docs/implementation/audit/recheck_adaptive.py#L109), [`recover`](../../../docs/implementation/audit/recheck_adaptive.py#L314), [`adaptive-history.md`](../../../docs/implementation/audit/adaptive-history.md), [`adaptive-history.json`](../../../docs/implementation/audit/evidence/adaptive-history.json)

**Assertions** — [`test_preserved_program`](../../../tests/test_adaptive_program.py#L40), [`test_ext_032_compatibility`](../../../tests/test_autonomy_acceptance.py#L274), [`test_preserved_tasks_dependencies_and_five_study_archives`](../../../tests/test_audit_adaptive_history.py#L14), [`test_report_separates_the_two_releases_and_archive_mismatch`](../../../tests/test_audit_adaptive_history.py#L33), [`test_recovery_rejects_substituted_handoff_and_changed_patch_context`](../../../tests/test_audit_adaptive_history.py#L54), [`test_consumer_must_match_both_installed_source_and_examples`](../../../tests/test_audit_adaptive_history.py#L73)

[Cited functions](graph.html#ADP-019) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 4 unobserved

[Historical records](graph.html#ADP-019) · 2 of 6 checks recorded · 0 with matching files

### ADP-020

**partial** · Earlier register verified · Evidence class N

Verify benchmark and archive fingerprints and reproduce the tracker and package identities from the handoff.

The checks verify retained exploration, contextual and follow-up counts, design hashes, archive digests and the first 272 task identities. The public handoff includes the later integrated packages. The integrated dashboard regenerates exactly. The original adaptive wheel is reproducible from reconstructed sources.

**Limit** — The original compressed adaptive source archive and the earlier dashboard generator were unavailable. Three builds agreed on all 421 regular archive members but did not reproduce the earlier compressed hash.

**Implementation** — [`dashboard.py`](../../../docs/implementation/dashboard.py), [`adaptive-verification.md`](../../../docs/implementation/adaptive-verification.md), [`adaptive-final.sha256`](../../../docs/implementation/adaptive-final.sha256), [`retained`](../../../docs/implementation/audit/recheck_adaptive.py#L109), [`recover`](../../../docs/implementation/audit/recheck_adaptive.py#L314), [`adaptive-history.md`](../../../docs/implementation/audit/adaptive-history.md), [`adaptive-history.json`](../../../docs/implementation/audit/evidence/adaptive-history.json)

**Assertions** — [`test_adaptive_evidence`](../../../tests/test_adaptive_program.py#L79), [`test_preserved_program`](../../../tests/test_adaptive_program.py#L40), [`test_preserved_tasks_dependencies_and_five_study_archives`](../../../tests/test_audit_adaptive_history.py#L14), [`test_report_separates_the_two_releases_and_archive_mismatch`](../../../tests/test_audit_adaptive_history.py#L33), [`test_recovery_rejects_substituted_handoff_and_changed_patch_context`](../../../tests/test_audit_adaptive_history.py#L54), [`test_consumer_must_match_both_installed_source_and_examples`](../../../tests/test_audit_adaptive_history.py#L73)

[Cited functions](graph.html#ADP-020) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 4 unobserved

[Historical records](graph.html#ADP-020) · 2 of 6 checks recorded · 0 with matching files

## B34 · Investigation contracts and compatibility

### DSC-001

**covered** · Earlier register verified · Evidence class R

Rendering the expanded register succeeds. Removing an old record, changing a new acceptance criterion, duplicating an ID or introducing a dependency cycle fails. The existing EXT and ADP checks still run.

Rendering checks all 362 IDs and 127 dependencies, including legacy EXT and ADP records. The mutation cases reject deletions, duplicates, a changed criterion, a forged verification and a dependency cycle.

**Implementation** — [`validate_register`](../../../docs/implementation/render.py#L164), [`validate_discovery`](../../../docs/implementation/render.py#L109), [`validate_history`](../../../docs/implementation/discovery_evidence.py#L149)

**Assertions** — [`test_dsc_001_register`](../../../tests/test_dsc_contracts.py#L26)

[Cited functions](graph.html#DSC-001) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-001) · 1 of 1 checks recorded · 1 with matching files

### DSC-002

**covered** · Earlier register verified · Evidence class R

Round-trip an old and new plan. A changed goal, evaluator, data source or authority invalidates the new approval. An omitted discovery option preserves the original bytes and behavior.

The legacy plan retains its pinned digest. Both serialized requests round-trip through admission. Changes to the objective, evaluator, source, actor, environment, authority or expiry invalidate the approval.

**Implementation** — [`DiscoverySpec.contract`](../../../src/librsi/discovery/contracts.py#L240), [`plan`](../../../src/librsi/sessions/planning.py#L687), [`admit`](../../../src/librsi/sessions/planning.py#L830)

**Assertions** — [`test_dsc_002_contract`](../../../tests/test_dsc_contracts.py#L66)

[Cited functions](graph.html#DSC-002) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-002) · 1 of 1 checks recorded · 0 with matching files

### DSC-003

**covered** · Earlier register verified · Evidence class R

An aliased descendant of a protected case fails admission. Mutating reserved answers leaves an otherwise identical pre-assessment proposal trace unchanged. A forged role and a cross-profile read fail.

Two different private answers produce identical proposal histories. Projection checks reject altered search roles, private fields and a foreign profile. Reopening the store rejects a translated descendant of a reserved audit case.

**Implementation** — [`DiscoverySpec.project`](../../../src/librsi/discovery/contracts.py#L281), [`partitions`](../../../src/librsi/discovery/lineage.py#L94), [`development`](../../../src/librsi/discovery/lineage.py#L141), [`SessionStore.create`](../../../src/librsi/sessions/store.py#L119)

**Assertions** — [`test_dsc_003_evidence`](../../../tests/test_dsc_contracts.py#L114)

[Cited functions](graph.html#DSC-003) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-003) · 1 of 1 checks recorded · 0 with matching files

### DSC-004

**covered** · Earlier register verified · Evidence class R

Concurrent children cannot oversubscribe any cap. A retried receipt is billed once. A disputed invoice stays reserved. Recomputed totals include failures and exclude duplicated work.

Concurrent reservations respect shared dollars and memory. Retried failed bills count once. A disputed acquisition stays reserved across restart. Replay also rejects omitted zero-cost holds, altered reservations, replaced settlements and unknown statuses.

**Implementation** — [`SessionStore.reserve`](../../../src/librsi/sessions/store.py#L478), [`SessionStore._settle`](../../../src/librsi/sessions/store.py#L627), [`invoice`](../../../src/librsi/discovery/journal.py#L45)

**Assertions** — [`test_dsc_004_costs`](../../../tests/test_dsc_contracts.py#L175), [`test_dsc_034_acquire`](../../../tests/test_dsc_information.py#L120), [`test_open_receipts_reconcile_count_and_concurrent_holds`](../../../tests/test_audit_discovery.py#L12), [`test_replay_rejects_replaced_settlement_payload`](../../../tests/test_audit_discovery.py#L41), [`test_authoritative_overrun_preserves_original_invoice`](../../../tests/test_audit_discovery.py#L58)

[Cited functions](graph.html#DSC-004) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 3 unobserved

[Historical records](graph.html#DSC-004) · 2 of 5 checks recorded · 0 with matching files

### DSC-005

**covered** · Earlier register verified · Evidence class R

Interrupt before dispatch, after effect and before settlement. Replay returns the same committed choice and invoice, waits for ambiguous effects and rejects a stale checkpoint.

Faults before dispatch and at settlement preserve the decision ID. Restart waits for an ambiguous effect, then replays one failed invoice after reconciliation. The test rejects stale checkpoints and altered intents and reads a legacy journal.

**Implementation** — [`intent`](../../../src/librsi/discovery/journal.py#L99), [`replay`](../../../src/librsi/discovery/journal.py#L133), [`SessionStore.cas`](../../../src/librsi/sessions/store.py#L274)

**Assertions** — [`test_dsc_005_events`](../../../tests/test_dsc_contracts.py#L228)

[Cited functions](graph.html#DSC-005) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-005) · 1 of 1 checks recorded · 0 with matching files

## B35 · Independent comparison design

### DSC-006

**covered** · Earlier register verified · Evidence class R

A design with inadequate groups flags low power before the run. Altering an endpoint, seed assignment or panel after freeze yields a new exploratory study identity. Reuse of a final panel is detected.

The pinned design separates qualification and replication. Short panels flag low power, changed endpoints or assignment mark a study exploratory, and duplicate or previously exposed final entities are rejected.

**Implementation** — [`assignment`](../../../benchmarks/discovery/protocol.py#L202), [`freeze`](../../../benchmarks/discovery/protocol.py#L226), [`reserve`](../../../benchmarks/discovery/protocol.py#L266)

**Assertions** — [`test_dsc_006_protocol`](../../../tests/test_dsc_design.py#L27)

[Cited functions](graph.html#DSC-006) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-006) · 1 of 1 checks recorded · 1 with matching files

### DSC-007

**covered** · Earlier register verified · Evidence class R

Shared baselines and paired workload IDs match. A cost mismatch, free training step, excluded timeout or extra evaluator access invalidates the comparison. Record quality versus actual cost at common checkpoints.

Comparator checks reject unmatched baselines, access, billing, free fitting and a missing timeout. A three-arm hand calculation checks equal starting quality and retained quality at each actual cost, including setup and a timeout.

**Implementation** — [`audit`](../../../benchmarks/discovery/evidence.py#L169), [`_check_selection`](../../../benchmarks/discovery/results.py#L38), [`_panel`](../../../benchmarks/discovery/results.py#L193)

**Assertions** — [`test_dsc_007_comparisons`](../../../tests/test_dsc_design.py#L82), [`test_common_checkpoints_bill_setup_and_timeouts`](../../../tests/test_audit_discovery.py#L71)

[Cited functions](graph.html#DSC-007) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Historical records](graph.html#DSC-007) · 1 of 2 checks recorded · 0 with matching files

### DSC-008

**covered** · Earlier register verified · Evidence class R

On a hand-calculated panel, a failed arm stays in the denominator. Correlated seeds do not inflate independent sample size. Multiplicity-aware intervals distinguish benefit, harm and inconclusive results.

One failure in two observations gives quality 0.4 and target success 0.5. Two seeds per entity still count as 20 groups. Adjusted intervals distinguish benefit, harm, practical equivalence and uncertainty.

**Implementation** — [`quality`](../../../benchmarks/discovery/evidence.py#L262), [`paired`](../../../benchmarks/discovery/evidence.py#L223)

**Assertions** — [`test_dsc_008_estimands`](../../../tests/test_dsc_design.py#L103)

[Cited functions](graph.html#DSC-008) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-008) · 1 of 1 checks recorded · 0 with matching files

### DSC-009

**covered** · Earlier register verified · Evidence class R

A deliberately leaky scorer, changed outcome definition and reused audit are detected. A null workload cannot produce a supported benefit merely by repeated looks. Use fixed controls and a calibrated false-positive study.

Admission blocks a residual feature, an altered outcome and a reused audit. Fixed controls expose reversal, delay and misleading proxies. The seeded 10,000-panel simulation checks the adjusted false-positive count against the nominal limit.

**Implementation** — [`admit`](../../../benchmarks/discovery/controls.py#L17), [`null_study`](../../../benchmarks/discovery/controls.py#L27), [`adverse`](../../../benchmarks/discovery/controls.py#L48)

**Assertions** — [`test_dsc_009_controls`](../../../tests/test_dsc_design.py#L124)

[Cited functions](graph.html#DSC-009) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-009) · 1 of 1 checks recorded · 1 with matching files

### DSC-010

**covered** · Earlier register verified · Evidence class R

Rebuild a summary from raw records in a clean process. A removed failed run, altered price or modified input fails reconciliation. Restricted data stays private behind a resolvable manifest.

A fresh Python process verifies the file manifest and reconstructs the failed count. Replacing the raw bundle with different costs, attempts or panels fails the digest check. The exporter copies only the four pinned public files. A zero-attempt archive verifies without private access. The keyed reference requires host permission, the correct release root and matching bytes. Tests reject substitutions, links and revoked access.

**Implementation** — [`manifest`](../../../benchmarks/discovery/evidence.py#L85), [`verify`](../../../benchmarks/discovery/evidence.py#L95), [`audit`](../../../benchmarks/discovery/evidence.py#L169), [`prepare`](../../../benchmarks/discovery/archive.py#L133), [`resolve_input`](../../../benchmarks/discovery/archive.py#L240), [`RestrictedInput.resolve`](../../../benchmarks/discovery/evidence.py#L65)

**Assertions** — [`test_dsc_010_archive`](../../../tests/test_dsc_design.py#L144), [`test_export_never_copies_unregistered_private_inputs`](../../../tests/test_audit_journey.py#L36), [`test_export_rejects_substituted_public_input`](../../../tests/test_audit_journey.py#L64), [`test_private_reference_requires_host_permission_and_unchanged_bytes`](../../../tests/test_audit_journey.py#L82)

[Cited functions](graph.html#DSC-010) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 3 unobserved

[Historical records](graph.html#DSC-010) · 1 of 4 checks recorded · 0 with matching files

## B36 · System onboarding and isolated execution

### DSC-011

**covered** · Earlier register verified · Evidence class R

A fresh small Python project yields a deterministic draft. An import sentinel never runs. Excluded paths, secrets and symlink escapes stay out of the inventory. Unknown entry points produce specific questions.

Two passes over a fresh project give identical drafts. The import sentinel stays absent, excluded and secret-bearing files and links are omitted, and unresolved projects ask for an entry point and trusted tests. The installed static adapter follows simple service instances from a command, test and benchmark, leaving ambiguous receivers and unsupported control flow unresolved. A live inspection may reuse a successful content check after an exact path and byte match under the same rules. Replaced projects, changed policies and link or size violations cannot use the shortcut.

**Implementation** — [`inspect_project`](../../../src/librsi/discovery/onboarding.py#L244), [`_inventory`](../../../src/librsi/discovery/onboarding.py#L133), [`_read`](../../../src/librsi/discovery/onboarding.py#L113), [`instance_calls`](../../../src/librsi/discovery/understand/_services.py#L105), [`_Screened.accepts`](../../../src/librsi/discovery/onboarding.py#L66), [`Project._current`](../../../src/librsi/tuning/project.py#L114)

**Assertions** — [`test_dsc_011_inspect`](../../../tests/test_dsc_onboarding.py#L26), [`test_local_service_connects_entry_test_and_benchmark_to_real_work`](../../../tests/test_service_map.py#L18), [`test_ambiguous_receivers_and_nonlocal_control_flow_stay_unresolved`](../../../tests/test_service_map.py#L115), [`test_constructed_or_replaced_projects_cannot_claim_a_previous_screen`](../../../tests/test_tuning_screen.py#L64), [`test_changed_content_policy_invalidates_unchanged_bytes`](../../../tests/test_tuning_screen.py#L128), [`test_screen_reuse_never_bypasses_descriptor_or_size_checks`](../../../tests/test_tuning_screen.py#L141)

[Cited functions](graph.html#DSC-011) · 0 on candidate · 3 on earlier wheels only · 1 in archives only · 2 unobserved

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 2 passed · 2 of 6 cited functions

[Installed cases](evidence/installed-bab6fae.json) · bab6fae · 2 passed · 1 of 6 cited functions

[Historical records](graph.html#DSC-011) · 1 of 6 checks recorded · 0 with matching files

### DSC-012

**covered** · Earlier register verified · Evidence class R

Each adapter takes a snapshot, runs a baseline, varies a permitted component, measures, exports and restores a candidate. A non-Python external tool works through a host binding. Missing capabilities are listed.

Conformance runs the baseline and scoped variation, replays the exported candidate and checks restoration. Tests exercise a callable, pipeline, procedure, isolated Python and a host-authorized sort utility with a missing-capability check.

**Implementation** — [`conform`](../../../src/librsi/discovery/bindings.py#L216), [`Binding.external`](../../../src/librsi/discovery/bindings.py#L175), [`Binding.python`](../../../src/librsi/discovery/bindings.py#L155)

**Assertions** — [`test_dsc_012_adapters`](../../../tests/test_dsc_onboarding.py#L112)

[Cited functions](graph.html#DSC-012) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-012) · 1 of 1 checks recorded · 1 with matching files

### DSC-013

**covered** · Earlier register verified · Evidence class R

Parse a 10% relative gain, preserved functionality, unchanged operating cost and review after diminishing returns. For ambiguous units or missing truth, ask a focused question with zero paid calls. Reject incompatible overrides.

An evaluator that fails on invocation guards free preview. The plan captures a relative 10% target, case-level behavior, cost and latency limits and continued review. Ambiguity, missing measurements and incompatible overrides prevent admission.

**Implementation** — [`blueprint`](../../../src/librsi/discovery/onboarding.py#L249), [`plan`](../../../src/librsi/sessions/planning.py#L687)

**Assertions** — [`test_dsc_013_blueprint`](../../../tests/test_dsc_onboarding.py#L212)

[Cited functions](graph.html#DSC-013) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-013) · 1 of 1 checks recorded · 0 with matching files

### DSC-014

**covered** · Earlier register verified · Evidence class R

A fixture attempting a forbidden write, hidden-label read or undeclared connection is denied. Timeout stops descendants. No changes reach the source tree. Unavailable isolation blocks untrusted execution.

On Linux the disposable worker denies reads of hidden labels, writes, connections and process creation. The fixture checks the source directory, timeout and cancellation, and rejects execution if isolation is unavailable. Descendant creation is denied at the boundary.

**Implementation** — [`IsolatedPython.run`](../../../src/librsi/discovery/isolation.py#L79), [`_restrict`](../../../src/librsi/discovery/_worker.py#L38)

**Assertions** — [`test_dsc_014_isolation`](../../../tests/test_dsc_onboarding.py#L245)

[Cited functions](graph.html#DSC-014) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-014) · 1 of 1 checks recorded · 1 with matching files

### DSC-015

**covered** · Earlier register verified · Evidence class R

A branched pipeline with a shared stage and retry reconstructs its critical path and ledger without duplicate cost. Redaction survives export. Missing spans produce explicit uncertainty.

The shared branch and retry reconstruct a four-span critical path of duration eight and three distinct receipts totaling six dollars. Exports omit private features, and a missing span marks estimates incomplete.

**Implementation** — [`Span._project`](../../../src/librsi/discovery/tracing.py#L88), [`Trace.to_dict`](../../../src/librsi/discovery/tracing.py#L135)

**Assertions** — [`test_dsc_015_traces`](../../../tests/test_dsc_onboarding.py#L291)

[Cited functions](graph.html#DSC-015) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-015) · 1 of 1 checks recorded · 1 with matching files

### DSC-016

**covered** · Earlier register verified · Evidence class R

Repeated noisy baselines produce an interval. A broken reference, unstable dependency, missing guardrail or contaminated split prevents qualification. An exploratory run can still report data gaps.

Three repeated observations yield an interval around 0.11. Invalid references, changing dependencies, missing protection and contaminated splits prevent qualification. Exploratory output retains measured metrics and limitations. A missing usable control is reported before profiling. Correcting an invalid objective retains the unopened capture for the same target. A previously counted duplicate could alter the tie breaker under a substitute. Capture now drops the entire conflicting window. Qualification cannot project a gain on an unsupported live call form. A later serving comparison rejects old capture families, aliasing under a substitute function's defaults and underfunded panels before dispatch. A losing alternative can no longer veto a valid new keyword form. A direct control must bind every call it receives, and advice checks its code and defaults. Reopening completed work requires the original host time when priced. A changed series fails verification even under a new report digest. An explicit menu replaces automatic choices only for that function. Its project tests and typed defaults still have to match before a candidate can be compared. Optional profiling attributes only active segments of directly consumed generator expressions. The source site, consumer identity and synchronous caller must match. One economic use remains one outer invocation. An approved, already loaded Python module now supplies its own list of tunable definitions without imports or dynamic exports. Replacing the selected definition on callback five stops seven remaining calls. Collection, trial dispatch and use still require separate authority. Cancellation during the final revision read formerly admitted a later dispatch or selected setting. A coordinated two-thread check now stops pilot and follow-up handoff across all three modes while retaining issued work. Existing measurements can be inspected after cancellation. In a two-module check, the leader with 92% of measured time supplied only two groups, a second function returned unsupported values and the remaining function with 5% of the time was selected. The batch retained every omission, prepared no unusable trial and kept one callback allowance. Four planned operations used seven project reads per file, the same as one, with separate checks across workflow and pricing boundaries.

**Implementation** — [`RegressionSuite.run`](../../../src/librsi/discovery/baseline.py#L39), [`Cohorts.reserve`](../../../src/librsi/sessions/inputs.py#L372), [`Capture._same_request`](../../../src/librsi/tuning/capturing.py#L239), [`Resolution.prepare`](../../../src/librsi/tuning/routing.py#L127), [`_inputs`](../../../src/librsi/tuning/_follow_plan.py#L77), [`distinct_calls`](../../../src/librsi/tuning/_binding.py#L208), [`_applicable`](../../../src/librsi/tuning/_follow_plan.py#L167), [`account_followup`](../../../src/librsi/tuning/accounting.py#L92), [`_menu`](../../../src/librsi/tuning/scouting.py#L56), [`_direct_sites`](../../../src/librsi/tuning/profiling.py#L31), [`_Window._enter`](../../../src/librsi/tuning/profiling.py#L430), [`scout`](../../../src/librsi/tuning/scouting.py#L162), [`members`](../../../src/librsi/tuning/_modules.py#L156), [`ModuleProject.check_members`](../../../src/librsi/tuning/_modules.py#L229), [`ModuleProject.guard_for`](../../../src/librsi/tuning/_modules.py#L237), [`PilotStudy._check`](../../../src/librsi/tuning/pilot.py#L81), [`FollowUp._check`](../../../src/librsi/tuning/followup.py#L115), [`CaptureSet.prepare_many`](../../../src/librsi/tuning/collection.py#L221), [`Project._binding_phase`](../../../src/librsi/tuning/project.py#L129), [`Project.bind`](../../../src/librsi/tuning/project.py#L220)

**Assertions** — [`test_dsc_016_baseline`](../../../tests/test_dsc_onboarding.py#L348), [`test_all_skipped_controls_report_reason_before_profiling`](../../../tests/test_tuning_preflight.py#L148), [`test_correcting_the_goal_reuses_the_unopened_window_without_new_calls`](../../../tests/test_tuning_preflight.py#L126), [`test_scout_keeps_a_tie_breaker_from_qualifying_on_reordered_requests`](../../../tests/test_tuning_exposure.py#L131), [`test_no_projected_gain_for_a_form_that_live_advice_would_decline`](../../../tests/test_tuning_exposure.py#L18), [`test_refuse_reused_inputs_families_or_insufficient_authority_before_measurement`](../../../tests/test_tuning_followup.py#L168), [`test_rechecks_capture_group_on_both_anonymous_and_renamed_families`](../../../tests/test_tuning_followup.py#L311), [`test_reject_a_direct_control_that_aliases_distinct_requests_before_dispatch`](../../../tests/test_tuning_followup.py#L459), [`test_only_validate_substitutes_on_new_calls_they_would_receive`](../../../tests/test_tuning_followup.py#L642), [`test_an_advice_handle_checks_direct_defaults_too`](../../../tests/test_tuning_followup.py#L743), [`test_reopened_result_needs_a_saved_clock_and_exact_replay_before_repricing`](../../../tests/test_tuning_accounting.py#L185), [`test_menu_replaces_only_its_function_controls_and_respects_project_tests`](../../../tests/test_tuning_scout_spaces.py#L95), [`test_explicit_menu_does_not_waive_source_and_default_checks`](../../../tests/test_tuning_scout_spaces.py#L168), [`test_scout_counts_expression_segments_for_coverage_only`](../../../tests/test_tuning_inline_generators.py#L90), [`test_nested_segments_exclude_external_calls_and_caught_unwinds`](../../../tests/test_tuning_inline_generators.py#L131), [`test_only_supported_direct_sites_can_authorize_expression_time`](../../../tests/test_tuning_inline_generators.py#L153), [`test_generator_suspension_does_not_run_the_expression_clock`](../../../tests/test_tuning_inline_generators.py#L191), [`test_failed_and_interrupted_profiles_restore_local_calls`](../../../tests/test_tuning_inline_generators.py#L248), [`test_mixed_module_to_bounded_trial_without_a_function_list`](../../../tests/test_tuning_scout_modules.py#L79), [`test_explicit_permissions_and_menus_fail_before_execution`](../../../tests/test_tuning_scout_modules.py#L158), [`test_unsuitable_loaded_members_never_trigger_attribute_hooks`](../../../tests/test_tuning_scout_modules.py#L213), [`test_changed_source_defaults_and_declarations_cannot_authorize_collection`](../../../tests/test_tuning_scout_modules.py#L275), [`test_rebinding_stops_the_next_authority_transition`](../../../tests/test_tuning_scout_modules.py#L296), [`test_rebinding_within_challenger_stops_further_calls_without_rescanning`](../../../tests/test_tuning_scout_modules.py#L325), [`test_annotation_expressions_are_never_evaluated_during_discovery`](../../../tests/test_tuning_scout_modules.py#L383), [`test_cancel_pilot_during_final_read_preserves_only_issued_work`](../../../tests/test_tuning_owner_cancel.py#L133), [`test_withdraw_another_pilot_member_during_the_dispatch_check`](../../../tests/test_tuning_owner_cancel.py#L170), [`test_cancel_during_final_pilot_decision_retains_all_confirmed_work`](../../../tests/test_tuning_owner_cancel.py#L187), [`test_cancel_followup_before_second_dispatch_retains_first_invoice`](../../../tests/test_tuning_owner_cancel.py#L208), [`test_withdraw_followup_at_final_handoff_preserves_original_evidence`](../../../tests/test_tuning_owner_cancel.py#L239), [`test_prepare_supported_five_percent_operation_and_explain_held_leaders`](../../../tests/test_tuning_batch_plan.py#L96), [`test_all_held_plan_keeps_conflicts_missing_data_and_overrides`](../../../tests/test_tuning_batch_plan.py#L162), [`test_checked_prices_and_sparse_evidence_do_not_expand_permission`](../../../tests/test_tuning_batch_plan.py#L190), [`test_unavailable_plans_report_native_blockers_without_execution`](../../../tests/test_tuning_batch_plan.py#L229), [`test_malformed_later_comparison_releases_earlier_plans`](../../../tests/test_tuning_batch_plan.py#L240), [`test_change_during_final_plan_never_returns_a_partial_batch`](../../../tests/test_tuning_batch_plan.py#L259), [`test_one_static_analysis_and_one_module_compile_per_phase`](../../../tests/test_tuning_phase.py#L63), [`test_read_count_through_pricing_is_independent_of_the_number_of_operations`](../../../tests/test_tuning_phase.py#L114), [`test_exit_drift_discards_every_prepared_trial`](../../../tests/test_tuning_phase.py#L132), [`test_thread_inheriting_the_context_cannot_use_the_parent_phase`](../../../tests/test_tuning_phase.py#L207), [`test_child_task_cannot_use_the_parent_phase`](../../../tests/test_tuning_phase.py#L220), [`test_substitutes_share_the_phase_and_must_still_be_the_original_implementation`](../../../tests/test_tuning_phase.py#L270)

[Cited functions](graph.html#DSC-016) · 0 on candidate · 13 on earlier wheels only · 1 in archives only · 28 unobserved

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 2 passed · 2 of 42 cited functions

[Installed cases](evidence/installed-bab6fae.json) · bab6fae · 5 passed · 3 of 42 cited functions

[Installed cases](evidence/installed-3239f26.json) · 3239f26 · 1 passed · 1 of 42 cited functions

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 1 passed · 1 of 42 cited functions

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 7 passed · 6 of 42 cited functions

[Historical records](graph.html#DSC-016) · 1 of 42 checks recorded · 0 with matching files

## B37 · Autonomous bottleneck diagnosis

### DSC-017

**covered** · Earlier register verified · Evidence class R

A mixed workload recovers known error subsets despite repeated entities. Intersecting failures are counted once in overall loss. A rare protected failure remains visible and a random cluster is marked unstable.

Grouping 121 cases into 61 entities preserves 20 distinct failures despite cluster overlap. The fixture recovers the recurring subset, retains a single protected failure and marks a random partition unstable.

**Implementation** — [`_patterns`](../../../src/librsi/discovery/diagnosis.py#L191), [`diagnose`](../../../src/librsi/discovery/diagnosis.py#L452)

**Assertions** — [`test_dsc_017_clusters`](../../../tests/test_dsc_diagnosis.py#L31)

[Cited functions](graph.html#DSC-017) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-017) · 1 of 1 checks recorded · 1 with matching files

### DSC-018

**covered** · Earlier register verified · Evidence class R

Two observationally identical cases with distinct planted causes trigger discriminating interventions. An unsupported correlation is reported as a hypothesis and a contrary result lowers its support.

Identical observations initially produce hypotheses with confounders and proposed tests. Matched interventions distinguish extraction from decision faults, contradict the alternative and withhold a recommendation when the control changes.

**Implementation** — [`_hypotheses`](../../../src/librsi/discovery/diagnosis.py#L379), [`diagnose`](../../../src/librsi/discovery/diagnosis.py#L452)

**Assertions** — [`test_dsc_018_hypotheses`](../../../tests/test_dsc_diagnosis.py#L93)

[Cited functions](graph.html#DSC-018) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-018) · 1 of 1 checks recorded · 1 with matching files

### DSC-019

**covered** · Earlier register verified · Evidence class R

In a pipeline with a distractor, substituting the faulty stage fixes the expected cases while substituting the distractor does not. Label-assisted diagnostic substitutions never enter serving or qualification.

Substituting the signal recovers cases while the distractor fixes none. A label-assisted alternative cannot register as deployable. The integrated session charges only search and retains the original serving state without qualification.

**Implementation** — [`_contrast`](../../../src/librsi/discovery/diagnosis.py#L260), [`DiscoverySpec.__post_init__`](../../../src/librsi/discovery/contracts.py#L151), [`Investigation._advance`](../../../src/librsi/sessions/rounds.py#L762)

**Assertions** — [`test_dsc_019_probes`](../../../tests/test_dsc_diagnosis.py#L135), [`test_label_assisted_probe_cannot_reach_an_independent_gate`](../../../tests/test_audit_discovery.py#L101)

[Cited functions](graph.html#DSC-019) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Historical records](graph.html#DSC-019) · 1 of 2 checks recorded · 0 with matching files

### DSC-020

**covered** · Earlier register verified · Evidence class R

With 20 failures in 100 cases, repairs fixing 8 and 6 with 4 shared yield 10 distinct fixes under the specified union model. A separate synergy fixture requires the joint intervention. No double counting.

Of 20 failures, repairs fixing eight and six with four shared recover ten distinct cases. A joint-only fixture finds ten additional fixes despite zero individual gains. Regression cases reduce the reported net effect.

**Implementation** — [`_interactions`](../../../src/librsi/discovery/diagnosis.py#L314), [`diagnose`](../../../src/librsi/discovery/diagnosis.py#L452)

**Assertions** — [`test_dsc_020_attribution`](../../../tests/test_dsc_diagnosis.py#L176)

[Cited functions](graph.html#DSC-020) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-020) · 1 of 1 checks recorded · 1 with matching files

### DSC-021

**covered** · Earlier register verified · Evidence class R

A cheap reliable repair precedes an expensive small gain under the declared utility. Once corrected, the next bottleneck moves up. A conflicting preference returns a trade-off instead of an arbitrary winner.

Cost-sensitive ranking picks the cheaper repair, rejects stale evidence after correction and promotes the remaining bottleneck on new observations. Conflicting unpriced objectives return a review and protected failures veto a recommendation.

**Implementation** — [`prioritize`](../../../src/librsi/discovery/diagnosis.py#L546), [`diagnose`](../../../src/librsi/discovery/diagnosis.py#L452)

**Assertions** — [`test_dsc_021_prioritize`](../../../tests/test_dsc_diagnosis.py#L204)

[Cited functions](graph.html#DSC-021) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-021) · 1 of 1 checks recorded · 1 with matching files

## B38 · Valuing competing investigations

### DSC-022

**covered** · Earlier register verified · Evidence class R

Given the same checkpoint, quotes reproduce with the same permitted actions and rejection reasons. An unavailable source, unfunded audit or incompatible resource cap removes the action from automatic selection.

Rebuilding and reversing the menu preserves option roots and ranking. The test checks concrete exclusion reasons for missing sources, unavailable funding, protected checks, dollar, token and time limits and the stop-only result.

**Implementation** — [`Option.from_dict`](../../../src/librsi/discovery/economics.py#L113), [`rank`](../../../src/librsi/discovery/economics.py#L234)

**Assertions** — [`test_dsc_022_alternatives`](../../../tests/test_dsc_economics.py#L18)

[Cited functions](graph.html#DSC-022) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-022) · 1 of 1 checks recorded · 1 with matching files

### DSC-023

**covered** · Earlier register verified · Evidence class R

A two-state example reproduces hand-computed expected value. A high-entropy observation with no decision impact loses to a cheaper discriminating probe. Correlated observations earn no duplicate credit.

The two-state calculation moves expected value from nine to twelve and changes the purchase decision with price. Uninformative signals have zero gross value and observing the same evidence family twice gives no additional credit.

**Implementation** — [`information`](../../../src/librsi/discovery/economics.py#L451), [`quote_probe`](../../../src/librsi/discovery/economics.py#L514)

**Assertions** — [`test_dsc_023_information`](../../../tests/test_dsc_economics.py#L66)

[Cited functions](graph.html#DSC-023) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-023) · 1 of 1 checks recorded · 1 with matching files

### DSC-024

**covered** · Earlier register verified · Evidence class R

A two-step route wins when setup unlocks sufficient value and loses at low reuse. An unsafe high-return option is excluded. An unresolved trade-off remains available for user choice. Exercise all six spending policies.

The funded path pays setup once, selects direct work at lower reuse and excludes an unsafe return. Unpriced trade-offs stay on the frontier. Companion assertions cover least cost, target stopping, scheduled work, review, economic limits and exploration.

**Implementation** — [`rank`](../../../src/librsi/discovery/economics.py#L234), [`_frontier`](../../../src/librsi/discovery/economics.py#L208)

**Assertions** — [`test_dsc_024_frontier`](../../../tests/test_dsc_economics.py#L149), [`test_existing_policies_filter_every_kind_before_dispatch`](../../../tests/test_dsc_economics.py#L200), [`test_dsc_050_spending`](../../../tests/test_dsc_controller.py#L435)

[Cited functions](graph.html#DSC-024) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#DSC-024) · 3 of 3 checks recorded · 3 with matching files

### DSC-025

**covered** · Earlier register verified · Evidence class R

A shifted stream widens uncertainty or suppresses stale estimates. A logged rejected action with no observed outcome receives no invented reward. A fully observed fixture reproduces exact opportunity loss.

Unobserved rejected actions retain null rewards and regret. Three fully observed comparisons give mean regret four. Shifted data suppress interval width, stale contexts are marked and protected outcomes fail admission.

**Implementation** — [`resolve`](../../../src/librsi/discovery/calibration.py#L51), [`summarize`](../../../src/librsi/discovery/calibration.py#L73), [`backtest`](../../../src/librsi/discovery/calibration.py#L157)

**Assertions** — [`test_dsc_025_calibration`](../../../tests/test_dsc_economics.py#L230)

[Cited functions](graph.html#DSC-025) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-025) · 1 of 1 checks recorded · 1 with matching files

## B39 · Search-space expansion and invention

### DSC-026

**covered** · Earlier register verified · Evidence class R

A parameter-only run remains in its scope. A plateau with broader permission proposes the next useful space. A low-cost direct route can skip a level. Each change retains original goals and previous results.

A parameter-only menu blocks architecture. Plateau advice changes to implementation or a cheaper direct architecture route. History fingerprints and version-specific coverage preserve prior observations. A host callback responds to measured plateaus in a complete controller run. The checkpoint preserves the goal, prior rounds and receipts when staying at parameters, crossing all four levels or skipping implementation for a cheaper architecture.

**Implementation** — [`recommend_space`](../../../src/librsi/discovery/_spaces.py#L51), [`Authority.decide`](../../../src/librsi/discovery/_spaces.py#L217), [`extend`](../../../src/librsi/discovery/decisions.py#L51), [`decide_review`](../../../src/librsi/discovery/consent.py#L116)

**Assertions** — [`test_dsc_026_levels`](../../../tests/test_dsc_invention.py#L28), [`test_dsc_031_scope`](../../../tests/test_dsc_invention.py#L506), [`test_plateau_through_controller_keeps_goal_and_prior_results`](../../../tests/test_audit_journey.py#L162)

[Cited functions](graph.html#DSC-026) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 1 unobserved

[Historical records](graph.html#DSC-026) · 2 of 3 checks recorded · 2 with matching files

### DSC-027

**covered** · Earlier register verified · Evidence class R

Produce a valid transformation absent from the enumerated alternatives. Detect an equivalent duplicate under declared rewrite rules. Invalid interfaces, unsupported calls and compile failures cannot advance.

The synthesized two-stage transformation differs from either input and executes correctly on a fresh value. Equivalent programs share a canonical identity. Permission, type, syntax and value failures remain billed invalid attempts.

**Implementation** — [`synthesize`](../../../src/librsi/discovery/invention.py#L125), [`_pipeline`](../../../src/librsi/discovery/invention.py#L112), [`compose`](../../../src/librsi/discovery/invention.py#L36)

**Assertions** — [`test_dsc_027_synthesize`](../../../tests/test_dsc_invention.py#L86)

[Cited functions](graph.html#DSC-027) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-027) · 1 of 1 checks recorded · 1 with matching files

### DSC-028

**covered** · Earlier register verified · Evidence class R

A candidate inserts a retrieval step and another removes a redundant model call. A cycle, incompatible port, stale cache or removed mandatory check fails validation. Measure the whole graph.

The graph adds retrieval, removes a redundant call and measures complete outputs and compute usage. Tests reject cycles, incompatible ports, stale caches, removed or bypassed checks and modified reference paths.

**Implementation** — [`Graph.edit`](../../../src/librsi/discovery/_architecture.py#L218), [`Graph.validate_replacement`](../../../src/librsi/discovery/_architecture.py#L180), [`Graph.run`](../../../src/librsi/discovery/_architecture.py#L273)

**Assertions** — [`test_dsc_028_graphs`](../../../tests/test_dsc_invention.py#L198)

[Cited functions](graph.html#DSC-028) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-028) · 1 of 1 checks recorded · 1 with matching files

### DSC-029

**covered** · Earlier register verified · Evidence class R

Recast a small scheduling problem as a constrained solver and decode its result. Reject a relaxed version violating an original constraint. A symbolic alternative supplies a checkable proof or scoped empirical claim.

The fixture encodes two jobs, runs a constrained solver, decodes starts and checks the original schedule. A relaxed overlap and changed goal fail. A separate algebraic equivalence produces a verified proof record.

**Implementation** — [`reformulate`](../../../src/librsi/discovery/invention.py#L328), [`Reformulation.run`](../../../src/librsi/discovery/invention.py#L302)

**Assertions** — [`test_dsc_029_reformulate`](../../../tests/test_dsc_invention.py#L386)

[Cited functions](graph.html#DSC-029) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-029) · 1 of 1 checks recorded · 1 with matching files

### DSC-030

**covered** · Earlier register verified · Evidence class R

Applying an artifact in a clean isolated copy yields the measured candidate root. Undo restores the baseline. A stale base or altered file is rejected and no automatic publish occurs.

An isolated worker measures the baseline and candidate. An explicit write to a clean copy reproduces both the measured root and output. Undo restores the original, and stale inputs, post-apply edits or changed metadata are rejected.

**Implementation** — [`Artifact.apply`](../../../src/librsi/discovery/_artifact.py#L180), [`Artifact.undo`](../../../src/librsi/discovery/_artifact.py#L192), [`Artifact._check`](../../../src/librsi/discovery/_artifact.py#L204), [`IsolatedPython.run`](../../../src/librsi/discovery/isolation.py#L79)

**Assertions** — [`test_dsc_030_package`](../../../tests/test_dsc_invention.py#L467), [`test_measured_artifact_replays_in_a_clean_copy`](../../../tests/test_audit_discovery.py#L164)

[Cited functions](graph.html#DSC-030) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Historical records](graph.html#DSC-030) · 1 of 2 checks recorded · 1 with matching files

### DSC-031

**covered** · Earlier register verified · Evidence class R

Denial retains the best qualified result. A replayed expansion cannot grant more spend. Changed objective or evaluator triggers a separately qualified comparison and cannot borrow stale approval.

Denial retains the incumbent. Replaying consent preserves the ledger and allowance, and changing the goal, evaluator or checkpoint invalidates approval. Changes to the evaluator or objective invalidate earlier consent. Fresh confirmation, verification and audit panels have distinct exposures. Both invoices replay and repeated consent adds no spend.

**Implementation** — [`Authority.decide`](../../../src/librsi/discovery/_spaces.py#L217), [`decide_review`](../../../src/librsi/discovery/consent.py#L116), [`admit`](../../../src/librsi/sessions/planning.py#L830), [`Sessions.review_scope`](../../../src/librsi/sessions/controller.py#L595)

**Assertions** — [`test_dsc_031_scope`](../../../tests/test_dsc_invention.py#L506), [`test_dsc_051_interrupt`](../../../tests/test_dsc_controller.py#L527), [`test_dsc_002_contract`](../../../tests/test_dsc_contracts.py#L66), [`test_changed_contract_requires_a_separate_qualified_comparison`](../../../tests/test_audit_journey.py#L254)

[Cited functions](graph.html#DSC-031) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 1 unobserved

[Historical records](graph.html#DSC-031) · 3 of 4 checks recorded · 0 with matching files

## B40 · Information, labels and preferences

### DSC-032

**covered** · Earlier register verified · Evidence class R

A planted contradiction is separated from model error. Duplicate records do not inflate sample size. A missing cohort generates an actionable request with coverage and uncertainty.

Distinct counts separate contradictions, model errors, stale records and missing labels. Duplicate observations leave only three entities. An absent cohort receives a recruitment request and a coverage interval, and protected annotations fail admission.

**Implementation** — [`gaps`](../../../src/librsi/discovery/information.py#L22)

**Assertions** — [`test_dsc_032_gaps`](../../../tests/test_dsc_information.py#L23)

[Cited functions](graph.html#DSC-032) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-032) · 1 of 1 checks recorded · 1 with matching files

### DSC-033

**covered** · Earlier register verified · Evidence class R

Under one budget choose targeted labels over another low-value trial, then reverse the choice when annotation cost rises. A redundant label has reduced value. Preserve a sampling log for bias checks.

At a fixed budget targeted labeling wins initially and loses to the trial after its price rises or its entity is already known. The log records selection probability and flags unrepresentative sampling.

**Implementation** — [`sample`](../../../src/librsi/discovery/information.py#L173), [`information`](../../../src/librsi/discovery/economics.py#L451)

**Assertions** — [`test_dsc_033_sampling`](../../../tests/test_dsc_information.py#L60)

[Cited functions](graph.html#DSC-033) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-033) · 1 of 1 checks recorded · 1 with matching files

### DSC-034

**covered** · Earlier register verified · Evidence class R

A redacted request resumes after restart. A repeated answer settles once. A denied, expired, disputed or revoked source cannot silently enter a dataset. Record the cost of resolving disagreement.

A redacted request survives two restarts without redispatch. Disagreement keeps the full hold. The final two-dollar acquisition is billed once and denied, expired or revoked answers never reach a trial.

**Implementation** — [`request`](../../../src/librsi/discovery/acquisition.py#L295), [`settle`](../../../src/librsi/discovery/acquisition.py#L221), [`Inquiry.usable`](../../../src/librsi/discovery/acquisition.py#L202), [`SessionStore._dispute`](../../../src/librsi/sessions/store.py#L613)

**Assertions** — [`test_dsc_034_acquire`](../../../tests/test_dsc_information.py#L120), [`test_unusable_answers_never_reach_a_trial`](../../../tests/test_dsc_information.py#L174)

[Cited functions](graph.html#DSC-034) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#DSC-034) · 2 of 2 checks recorded · 0 with matching files

### DSC-035

**covered** · Earlier register verified · Evidence class R

Generated cases expose a planted weakness. Renaming, translating or transforming one cannot admit it to the audit. A genuinely independent replacement cohort is admitted and the revised scope is reported.

Two metered mutations expose division by zero. Refresh excludes the translated descendant and aliases of prior entities and admits only two independent replacements. Provenance links the old cohort and new scope.

**Implementation** — [`stress`](../../../src/librsi/discovery/information.py#L237), [`refresh`](../../../src/librsi/discovery/information.py#L275), [`exclusions`](../../../src/librsi/discovery/lineage.py#L74)

**Assertions** — [`test_dsc_035_stress`](../../../tests/test_dsc_information.py#L263)

[Cited functions](graph.html#DSC-035) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-035) · 1 of 1 checks recorded · 1 with matching files

### DSC-036

**covered** · Earlier register verified · Evidence class R

A trade-off question changes the preferred feasible choice after approval. Contradictory answers retain ambiguity. Declining leaves the last authorized rules intact. No learned preference overrides a hard constraint.

Approval changes a fresh selection from fast to exact while preserving all criteria. Contradictions and declined responses preserve the authorized goal. Attempts to remove constraints or reuse old scores fail.

**Implementation** — [`review`](../../../src/librsi/discovery/preferences.py#L84), [`Review.approve`](../../../src/librsi/discovery/preferences.py#L67)

**Assertions** — [`test_dsc_036_preferences`](../../../tests/test_dsc_information.py#L303)

[Cited functions](graph.html#DSC-036) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-036) · 1 of 1 checks recorded · 1 with matching files

### DSC-037

**covered** · Earlier register verified · Evidence class R

A helpful source survives a fresh comparison while a source containing target answers is excluded. If no deployment-time source is available, reject candidates that require it or qualify a fallback.

Cost-matched fresh outcomes support the useful source. Shared ancestry, target-answer identities, unavailable rights and stale calibration prevent acceptance. A separately measured fallback can qualify without the missing source.

**Implementation** — [`evaluate_source`](../../../src/librsi/discovery/source_value.py#L21), [`Inquiry.matches`](../../../src/librsi/discovery/acquisition.py#L176)

**Assertions** — [`test_dsc_037_value`](../../../tests/test_dsc_information.py#L385)

[Cited functions](graph.html#DSC-037) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-037) · 1 of 1 checks recorded · 1 with matching files

## B41 · Conditional execution and routing

### DSC-038

**covered** · Earlier register verified · Evidence class R

On two complementary regimes the learned router uses different methods on fresh inputs. Post-outcome signals are rejected. A homogeneous case can retain the cheaper fixed solution.

The learned split selects different experts for unseen numeric inputs. Homogeneous observations keep a cheaper constant route. Late features, private labels and non-development traces are rejected.

**Implementation** — [`learn_router`](../../../src/librsi/discovery/_routing_policy.py#L354), [`Router.select`](../../../src/librsi/discovery/_routing_policy.py#L216)

**Assertions** — [`test_dsc_038_segments`](../../../tests/test_dsc_routing.py#L64)

[Cited functions](graph.html#DSC-038) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-038) · 1 of 1 checks recorded · 1 with matching files

### DSC-039

**covered** · Earlier register verified · Evidence class R

Round-trip a policy and run every branch. Show equivalent routing semantics for a support workflow and a numerical solver. A missing human or tool binding takes the declared fallback.

A round-tripped policy executes every expert kind and falls back locally for an absent human or tool. A separate fixture runs support lookup and numerical root calculation through the same serialized decision rule.

**Implementation** — [`Router.from_dict`](../../../src/librsi/discovery/_routing_policy.py#L260), [`Runtime.run`](../../../src/librsi/discovery/_routing_runtime.py#L150), [`_Run.attempt`](../../../src/librsi/discovery/_routing_runtime.py#L184)

**Assertions** — [`test_dsc_039_policy`](../../../tests/test_dsc_routing.py#L136), [`test_same_policy_routes_support_and_numeric_work`](../../../tests/test_audit_discovery.py#L126)

[Cited functions](graph.html#DSC-039) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Historical records](graph.html#DSC-039) · 1 of 2 checks recorded · 1 with matching files

### DSC-040

**covered** · Earlier register verified · Evidence class R

A recursive branch, exhausted deadline and unavailable provider terminate safely. A stale cache is bypassed. Mandatory verification cannot be skipped. Concurrent requests respect the shared cap.

Recursive dispatch, missing checks, exhausted deadlines and unavailable providers yield no served output. A stale cache falls back to fresh execution. Of 25 concurrent calls, six are served within the shared token and cost caps.

**Implementation** — [`Runtime.run`](../../../src/librsi/discovery/_routing_runtime.py#L150), [`Runtime.run_many`](../../../src/librsi/discovery/_routing_runtime.py#L141), [`_Run.execute`](../../../src/librsi/discovery/_routing_runtime.py#L225)

**Assertions** — [`test_dsc_040_runtime`](../../../tests/test_dsc_routing.py#L227)

[Cited functions](graph.html#DSC-040) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-040) · 1 of 1 checks recorded · 1 with matching files

### DSC-041

**covered** · Earlier register verified · Evidence class R

A policy improving mean accuracy by routing hard inputs away fails the coverage floor. A p95 regression vetoes a cheaper policy. Recompute every metric from all eligible decisions.

The gate reconstructs all ten decisions, including two minority cases. Abstentions reduce coverage to 0.8 despite higher accuracy. Tail latency vetoes a cheaper alternative, and missing or altered receipts invalidate comparison.

**Implementation** — [`_observations`](../../../src/librsi/discovery/_routing_evidence.py#L171), [`qualify`](../../../src/librsi/discovery/_routing_evidence.py#L275)

**Assertions** — [`test_dsc_041_routed`](../../../tests/test_dsc_routing.py#L410)

[Cited functions](graph.html#DSC-041) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-041) · 1 of 1 checks recorded · 1 with matching files

### DSC-042

**covered** · Earlier register verified · Evidence class R

A reversal changes route effectiveness. Monitoring suspends a harmful policy, reopens at the prior qualified version, and requires fresh evidence to restore it. Missing outcomes cannot renew eligibility.

Reversal suspends the learned route. Reopening selects its qualified fallback. Reused panels, missing feedback, altered rules and an exhausted error allowance prevent reinstatement, while a fresh comparison restores the policy.

**Implementation** — [`RouteMonitor.observe`](../../../src/librsi/discovery/routing.py#L225), [`RouteMonitor.requalify`](../../../src/librsi/discovery/routing.py#L239), [`RouteMonitor.current`](../../../src/librsi/discovery/routing.py#L193)

**Assertions** — [`test_dsc_042_monitor`](../../../tests/test_dsc_routing.py#L571)

[Cited functions](graph.html#DSC-042) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-042) · 1 of 1 checks recorded · 1 with matching files

## B42 · Performance ceilings and remaining potential

### DSC-043

**covered** · Earlier register verified · Evidence class R

A fixture for each limit yields the corresponding diagnosis. A mixed case preserves multiple causes. An ambiguous short trace reports insufficient evidence rather than a single numeric maximum.

Short data leaves six competing explanations unresolved. A mixed case keeps information and measurement effects together. Companion fixtures separately support search, structural, information, measurement, economic and theoretical limits.

**Implementation** — [`analyze`](../../../src/librsi/discovery/ceilings.py#L379)

**Assertions** — [`test_dsc_043_categories`](../../../tests/test_dsc_ceilings.py#L20), [`test_dsc_044_structural`](../../../tests/test_dsc_ceilings.py#L57), [`test_dsc_045_resolution`](../../../tests/test_dsc_ceilings.py#L106), [`test_dsc_046_economic`](../../../tests/test_dsc_ceilings.py#L143), [`test_dsc_047_proof`](../../../tests/test_dsc_ceilings.py#L232)

[Cited functions](graph.html#DSC-043) · 0 on candidate · 0 on earlier wheels only · 5 in archives only · 0 unobserved

[Historical records](graph.html#DSC-043) · 5 of 5 checks recorded · 5 with matching files

### DSC-044

**covered** · Earlier register verified · Evidence class R

A fixed strategy stalls on an accessible gain. A second workload improves only after a structural edit. A third has insufficient coverage to distinguish them. Report three different conclusions.

Matched substitutions on 100 cases distinguish an accessible search gain from a structural change worth 0.08. Reducing coverage or mismatching intervention prices makes the distinction unsupported.

**Implementation** — [`Contrast.from_diagnosis`](../../../src/librsi/discovery/ceilings.py#L75), [`analyze`](../../../src/librsi/discovery/ceilings.py#L379), [`diagnose`](../../../src/librsi/discovery/diagnosis.py#L452)

**Assertions** — [`test_dsc_044_structural`](../../../tests/test_dsc_ceilings.py#L57)

[Cited functions](graph.html#DSC-044) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-044) · 1 of 1 checks recorded · 1 with matching files

### DSC-045

**covered** · Earlier register verified · Evidence class R

Missing features improve one fixture. Independent rescoring resolves another. When both are confounded, request the lower-cost discriminating test. No artificial precision appears below measurement resolution.

A 100-case adjudication fixture separates missing information from rescoring disagreement. Confounded evidence requests the cheaper two-unit rescore. Sampled gains below resolution are suppressed and the additional group requirement is reported.

**Implementation** — [`resolution`](../../../src/librsi/discovery/ceilings.py#L145), [`analyze`](../../../src/librsi/discovery/ceilings.py#L379)

**Assertions** — [`test_dsc_045_resolution`](../../../tests/test_dsc_ceilings.py#L106)

[Cited functions](graph.html#DSC-045) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-045) · 1 of 1 checks recorded · 1 with matching files

### DSC-046

**covered** · Earlier register verified · Evidence class R

Two workloads with identical performance but different use volumes yield different economic decisions. Sparse, unstable or poorly calibrated histories suppress an asymptote. Compare forecast intervals with later disjoint observations.

Identical gains imply different decisions as use volume changes. The test checks a break-even horizon of 100 uses, six disjoint forecast windows and suppression of a ceiling after delay, drift or too little history.

**Implementation** — [`_economics`](../../../src/librsi/discovery/ceilings.py#L336), [`_forecast`](../../../src/librsi/discovery/ceilings.py#L276), [`analyze`](../../../src/librsi/discovery/ceilings.py#L379)

**Assertions** — [`test_dsc_046_economic`](../../../tests/test_dsc_ceilings.py#L143)

[Cited functions](graph.html#DSC-046) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-046) · 1 of 1 checks recorded · 1 with matching files

### DSC-047

**covered** · Earlier register verified · Evidence class R

A small scheduling or symbolic fixture verifies a bound and its matching witness. A counterexample, timeout, missing assumption or changed arithmetic invalidates the proof claim. Report residual gap if no witness exists.

Exhaustive evaluation verifies the two-job optimum and witness. A counterexample, invalid witness, timeout, changed arithmetic or missing assumptions blocks a proof. The independent bound without a witness reports a residual gap of three.

**Implementation** — [`CheckedBound.__init__`](../../../src/librsi/discovery/bounds.py#L76), [`analyze`](../../../src/librsi/discovery/ceilings.py#L379)

**Assertions** — [`test_dsc_047_proof`](../../../tests/test_dsc_ceilings.py#L232)

[Cited functions](graph.html#DSC-047) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-047) · 1 of 1 checks recorded · 1 with matching files

## B43 · One durable investigation workflow

### DSC-048

**covered** · Earlier register verified · Evidence class R

The same controller chooses different actions on data-limited, architecture-limited and solved fixtures from actual measurements. Changing the evidence changes the choice without a scenario-specific branch.

The same session evaluates two development probes on three score profiles. Reversing their gains switches the funded choice between acquisition and architecture. With no gains it exhausts search without a final look. All three preserve the serving baseline.

**Implementation** — [`Investigation._choose`](../../../src/librsi/sessions/rounds.py#L336), [`decide`](../../../src/librsi/discovery/decisions.py#L115), [`diagnose`](../../../src/librsi/discovery/diagnosis.py#L452)

**Assertions** — [`test_dsc_048_integrate`](../../../tests/test_dsc_controller.py#L294)

[Cited functions](graph.html#DSC-048) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-048) · 1 of 1 checks recorded · 0 with matching files

### DSC-049

**covered** · Earlier register verified · Evidence class R

A late better development score fails an independent gate. The prior qualified result survives, the target status is accurate and consumed cohorts cannot be reused for a second final claim.

A better development result passes confirmation and fails verification. The earlier 0.89 result keeps its milestone and final audit. Restart reproduces the report, while a fresh session cannot claim the consumed cohorts.

**Implementation** — [`Investigation._record`](../../../src/librsi/sessions/rounds.py#L866), [`Investigation._audit`](../../../src/librsi/sessions/rounds.py#L972), [`SessionStore.can_claim`](../../../src/librsi/sessions/store.py#L457)

**Assertions** — [`test_dsc_049_gates`](../../../tests/test_dsc_controller.py#L397)

[Cited functions](graph.html#DSC-049) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-049) · 1 of 1 checks recorded · 0 with matching files

### DSC-050

**covered** · Earlier register verified · Evidence class R

Exercise all modes, a combined milestone-plus-review request and a no-feasible-action state. A delayed gain may trigger a funded alternative. A genuinely exhausted case stops within its declared reserve.

The controller exercises target stopping, least cost, economic limits, continued spending, scheduled work and review. An underfunded request creates no account. A delayed alternative consumes the authorized probe reserve and then pauses.

**Implementation** — [`Investigation._decide`](../../../src/librsi/sessions/rounds.py#L307), [`rank`](../../../src/librsi/discovery/economics.py#L234), [`Sessions.run_due`](../../../src/librsi/sessions/controller.py#L727)

**Assertions** — [`test_dsc_050_spending`](../../../tests/test_dsc_controller.py#L435)

[Cited functions](graph.html#DSC-050) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-050) · 1 of 1 checks recorded · 0 with matching files

### DSC-051

**covered** · Earlier register verified · Evidence class R

Inject interruption at every external boundary. A duplicate answer or approval cannot double spend. A late worker cannot publish a stale plan. A declined continuation stays closed across restart.

Concurrent scope decisions and repeated late answers settle once. A lost question delivery remains pending and a declined session stays closed after reopening. Separate fault injections fence stale workers and resume before dispatch and around branch joins. Interruption checks span preparation, baseline and candidate evaluations, reservation, dispatch and settlement at search, confirmation, verification and audit. Unknown effects require reconciliation and cannot confer a score. Delayed delivery, lost answer and approval replies, and monitoring interruption did not duplicate work. A late worker retained its charge and needed a fresh lease to publish.

**Implementation** — [`decide_review`](../../../src/librsi/discovery/consent.py#L116), [`settle`](../../../src/librsi/discovery/acquisition.py#L221), [`Sessions.decline`](../../../src/librsi/sessions/controller.py#L513), [`trial`](../../../src/librsi/discovery/parallel.py#L60), [`join`](../../../src/librsi/sessions/_trials.py#L47), [`Actions._execute_reserved`](../../../src/librsi/sessions/execution.py#L272), [`SessionStore._settle`](../../../src/librsi/sessions/store.py#L627), [`Sessions.run_due`](../../../src/librsi/sessions/controller.py#L727), [`advance`](../../../src/librsi/discovery/application.py#L175)

**Assertions** — [`test_dsc_051_interrupt`](../../../tests/test_dsc_controller.py#L527), [`test_interrupted_pair_resumes_without_repeating_calls`](../../../tests/test_dsc_parallel.py#L126), [`test_stale_lease_keeps_charges_but_cannot_commit`](../../../tests/test_dsc_parallel.py#L271), [`test_dsc_005_events`](../../../tests/test_dsc_contracts.py#L228), [`test_interruption_at_each_host_callback`](../../../tests/test_audit_discovery_boundaries.py#L255), [`test_recovery_at_each_durable_execution_boundary`](../../../tests/test_audit_discovery_boundaries.py#L279), [`test_deferred_delivery_and_answer_commit_recover_once`](../../../tests/test_audit_discovery_boundaries.py#L332), [`test_scope_review_commit_recovers_without_another_grant`](../../../tests/test_audit_discovery_boundaries.py#L374), [`test_lost_post_application_observation_is_never_reissued`](../../../tests/test_audit_discovery_boundaries.py#L406), [`test_audit_returning_after_lease_expiry_needs_a_current_worker`](../../../tests/test_audit_discovery_boundaries.py#L443)

[Cited functions](graph.html#DSC-051) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 6 unobserved

[Historical records](graph.html#DSC-051) · 4 of 10 checks recorded · 0 with matching files

### DSC-052

**covered** · Earlier register verified · Evidence class R

An altered deployment receipt fails. A verified revision survives restart. A protected regression rolls back exactly once. Interrupted rollback resumes, and an unknown effect blocks conflicting changes.

Altered deployment receipts fail and an unresolved effect blocks withdrawal. Restart retains the verified local revision. Interrupted manual and regression-driven withdrawals restore the approved baseline without repeating a paid effect.

**Implementation** — [`check`](../../../src/librsi/discovery/application.py#L42), [`advance`](../../../src/librsi/discovery/application.py#L175), [`_restore`](../../../src/librsi/discovery/application.py#L292), [`monitor`](../../../src/librsi/sessions/publication.py#L349)

**Assertions** — [`test_dsc_052_recheck`](../../../tests/test_dsc_controller.py#L51)

[Cited functions](graph.html#DSC-052) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-052) · 1 of 1 checks recorded · 0 with matching files

## B44 · Durable discoveries and abstraction

### DSC-053

**covered** · Earlier register verified · Evidence class R

Round-trip every kind across restart. Failed trials preserve context and cost. A timeout remains an invalid observation. Duplicate imports cannot increase support. Historical records retain their original identity.

Reopening the catalog reproduces each finding kind, prior identity, failed context and cost. A timeout remains invalid. Reimporting a bundle does not add evidence and historical native records remain readable.

**Implementation** — [`Catalog.retain`](../../../src/librsi/discovery/knowledge.py#L140), [`Catalog.history`](../../../src/librsi/discovery/knowledge.py#L300), [`Catalog.import_bundle`](../../../src/librsi/discovery/knowledge.py#L525), [`Finding`](../../../src/librsi/discovery/_principles.py#L20)

**Assertions** — [`test_dsc_053_catalog`](../../../tests/test_dsc_knowledge.py#L38)

[Cited functions](graph.html#DSC-053) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-053) · 1 of 1 checks recorded · 0 with matching files

### DSC-054

**covered** · Earlier register verified · Evidence class R

Independent successes suggest conditional verification as a pattern. One contradictory family narrows its scope. Duplicate runs from a single source cannot satisfy the independent-family requirement.

One family cannot establish a principle. Independent successes support conditional verification with a bounded threshold. A contradiction narrows its scope, and invalid trials remain visible without adding positive support.

**Implementation** — [`Catalog.principles`](../../../src/librsi/discovery/knowledge.py#L305), [`infer`](../../../src/librsi/discovery/_principles.py#L138), [`Principle.applies`](../../../src/librsi/discovery/_principles.py#L102)

**Assertions** — [`test_dsc_054_abstract`](../../../tests/test_dsc_knowledge.py#L92)

[Cited functions](graph.html#DSC-054) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-054) · 1 of 1 checks recorded · 0 with matching files

### DSC-055

**covered** · Earlier register verified · Evidence class R

A template yields two executable implementations with different interfaces through explicit adapters. Incompatible signatures, missing dependencies and expanded permissions fail before execution.

Two executable procedures use distinct interfaces and explicit adapters. Missing dependencies or bindings, incompatible signatures and expanded capabilities fail before any recorded call. Both valid procedures reproduce their outputs and costs.

**Implementation** — [`Template.instantiate`](../../../src/librsi/discovery/_principles.py#L290), [`Template.verify`](../../../src/librsi/discovery/_principles.py#L272)

**Assertions** — [`test_dsc_055_instantiate`](../../../tests/test_dsc_knowledge.py#L152)

[Cited functions](graph.html#DSC-055) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-055) · 1 of 1 checks recorded · 1 with matching files

### DSC-056

**covered** · Earlier register verified · Evidence class R

A compatible recipient qualifies, an incompatible one is declined, and a reversal records harm. Source data and descendants cannot count as replication. Require new evidence to expand applicability.

A compatible family qualifies against direct and reuse controls. Invalid recipients are declined without work. Source descendants and previously exposed cases are excluded. A reversal records twelve harms and recovery requires a fresh comparison. A refusal on the first invocation stops the remaining arms while retaining the quoted cost. Actual callback count and charged evaluations are distinct report fields.

**Implementation** — [`Catalog.replicate`](../../../src/librsi/discovery/knowledge.py#L568), [`Catalog.disposition`](../../../src/librsi/discovery/knowledge.py#L777)

**Assertions** — [`test_dsc_056_replicate`](../../../tests/test_dsc_knowledge.py#L227), [`test_source_withdrawal_during_transfer_blocks_the_next_arm_and_late_result`](../../../tests/test_dsc_transfer_authority.py#L31), [`test_permission_refusal_is_terminal_but_an_ordinary_failure_is_local`](../../../tests/test_dsc_transfer_authority.py#L70)

[Cited functions](graph.html#DSC-056) · 0 on candidate · 1 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#DSC-056) · 1 of 3 checks recorded · 0 with matching files

### DSC-057

**covered** · Earlier register verified · Evidence class R

Changing a source model invalidates dependent claims and serving eligibility while preserving historical records. A revoked share, foreign profile and tampered archive are denied. Independent discoveries remain available.

Changing a model pin retires related claims and restricts the dependent candidate while preserving historical and independent findings. A revoked share disappears at read time. A foreign profile and a tampered archive are rejected. Source withdrawal or loss of issuer permission during assessment now discards the pending effect and prevents further calls. Restoring availability cannot reopen that panel.

**Implementation** — [`Catalog.change_dependency`](../../../src/librsi/discovery/knowledge.py#L417), [`Catalog.disposition`](../../../src/librsi/discovery/knowledge.py#L777), [`Catalog.revoke`](../../../src/librsi/discovery/knowledge.py#L438), [`Catalog.import_bundle`](../../../src/librsi/discovery/knowledge.py#L525)

**Assertions** — [`test_dsc_057_invalidate`](../../../tests/test_dsc_knowledge.py#L268), [`test_source_withdrawal_during_transfer_blocks_the_next_arm_and_late_result`](../../../tests/test_dsc_transfer_authority.py#L31), [`test_issuer_permission_loss_during_first_arm_stops_imported_transfer`](../../../tests/test_dsc_transfer_authority.py#L111)

[Cited functions](graph.html#DSC-057) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Historical records](graph.html#DSC-057) · 1 of 3 checks recorded · 0 with matching files

## B45 · Learning the research process

### DSC-058

**covered** · Earlier register verified · Evidence class R

Reconstruct a full sequence including rejections, stopped work and unsuccessful trials. Removing protected scores and future features yields the identical learner input. Replaying the same run creates no extra training example.

A six-step sequence preserves rejected, unsuccessful, timed-out, censored and stopped work. Removing future and protected features leaves the same episode digest. Concurrent replay adds no extra training example.

**Implementation** — [`Episode.from_trace`](../../../src/librsi/discovery/_policy.py#L129), [`ResearchMemory.record`](../../../src/librsi/discovery/learning.py#L39), [`ResearchMemory.episodes`](../../../src/librsi/discovery/learning.py#L35)

**Assertions** — [`test_dsc_058_episodes`](../../../tests/test_dsc_learning.py#L80)

[Cited functions](graph.html#DSC-058) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-058) · 1 of 1 checks recorded · 1 with matching files

### DSC-059

**covered** · Earlier register verified · Evidence class R

On new development families excluded from training, compare diagnostic probes per correct localization, missed causes and paid cost with the fixed policy. Unfamiliar contexts abstain or use bounded probes. Retain negative results.

Disjoint development families compare one versus two probes per hit, zero versus seven missed localizations and paid cost. Unfamiliar contexts fall back. The fixture retains a negative qualification result despite better localization.

**Implementation** — [`ResearchPolicy.choose`](../../../src/librsi/discovery/_policy.py#L343), [`Governance.qualify`](../../../src/librsi/discovery/_research_control.py#L160), [`comparison_metrics`](../../../src/librsi/discovery/learning.py#L95)

**Assertions** — [`test_dsc_059_diagnosis`](../../../tests/test_dsc_learning.py#L140)

[Cited functions](graph.html#DSC-059) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-059) · 1 of 1 checks recorded · 1 with matching files

### DSC-060

**covered** · Earlier register verified · Evidence class R

A previously predictive proxy reverses. A direct spot check retires it. A cheap discriminating probe can precede an expensive trial. No learned policy can substitute a proxy at final gates.

A direct spot check reverses a proxy and retires it even under exploration. The cheaper discriminating probe precedes direct evaluation, and final dispatch requires a direct fallback.

**Implementation** — [`_reversed_proxy`](../../../src/librsi/discovery/_policy.py#L216), [`ResearchPolicy.choose`](../../../src/librsi/discovery/_policy.py#L343), [`ResearchPolicy.transfer`](../../../src/librsi/discovery/_policy.py#L417)

**Assertions** — [`test_dsc_060_experiments`](../../../tests/test_dsc_learning.py#L194), [`test_retired_proxy_is_ineligible_for_fallback_or_transfer`](../../../tests/test_dsc_learning.py#L716)

[Cited functions](graph.html#DSC-060) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#DSC-060) · 2 of 2 checks recorded · 2 with matching files

### DSC-061

**covered** · Earlier register verified · Evidence class R

A workload switch changes the proposed method, preserves exploration of alternatives and discounts negative transfer. Compare against simple retrieval and a fixed generator under equal budgets.

Wide and narrow contexts select different generators at the same unit budget. The policy counts failed attempts and explores a novel candidate. Matched development examples compare learned composition with fixed and nearest-trial reuse methods.

**Implementation** — [`ResearchPolicy._estimate`](../../../src/librsi/discovery/_policy.py#L298), [`ResearchPolicy.choose`](../../../src/librsi/discovery/_policy.py#L343), [`ResearchPolicy.transfer`](../../../src/librsi/discovery/_policy.py#L417)

**Assertions** — [`test_dsc_061_generation`](../../../tests/test_dsc_learning.py#L229)

[Cited functions](graph.html#DSC-061) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-061) · 1 of 1 checks recorded · 1 with matching files

### DSC-062

**covered** · Earlier register verified · Evidence class R

Compare stable, shifted, delayed and exhausted streams. Report missed breakthroughs, wasted spend, realized reuse and lost opportunities. A low-reuse veto returns unused budget to direct work.

The synthetic streams distinguish stable reuse, switching, waiting, buying information and stopping. Comparable metrics count reuse, missed targets, wasted expenditure and opportunity gaps. At low reuse the policy chooses direct work. With twelve units, one expected use leads to four additional direct evaluations. Ten uses fund reuse and leave no balance. Replaying either comparison adds no charge.

**Implementation** — [`ResearchPolicy.choose`](../../../src/librsi/discovery/_policy.py#L343), [`Governance.qualify`](../../../src/librsi/discovery/_research_control.py#L160), [`comparison_metrics`](../../../src/librsi/discovery/learning.py#L95), [`compare`](../../../src/librsi/discovery/_comparison.py#L46), [`Ledger.charge`](../../../src/librsi/resources/ledger.py#L300)

**Assertions** — [`test_dsc_062_persistence`](../../../tests/test_dsc_learning.py#L299), [`test_low_reuse_returns_shared_capacity_to_direct_work`](../../../tests/test_audit_journey.py#L327)

[Cited functions](graph.html#DSC-062) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Historical records](graph.html#DSC-062) · 1 of 2 checks recorded · 0 with matching files

### DSC-063

**covered** · Earlier register verified · Evidence class R

A useful controlled revision qualifies and is reusable after approval and restart. A leaked, circular, unaffordable or harmful revision is rejected. The incumbent remains intact after a failed independent comparison.

Fresh qualification precedes separate approval and restart. Leaked descendants, circular revisions and inadequate funding fail. A later revision harms fourteen comparisons, cannot be approved and leaves the incumbent active.

**Implementation** — [`Governance.qualify`](../../../src/librsi/discovery/_research_control.py#L160), [`Governance.approve`](../../../src/librsi/discovery/_research_control.py#L316), [`Governance.active`](../../../src/librsi/discovery/_research_control.py#L136)

**Assertions** — [`test_dsc_063_qualify`](../../../tests/test_dsc_learning.py#L371)

[Cited functions](graph.html#DSC-063) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-063) · 1 of 1 checks recorded · 1 with matching files

### DSC-064

**covered** · Earlier register verified · Evidence class R

Demonstrate at least three versioned decisions on fresh tasks with intervening restarts. A later reversal restores the previous eligible policy or the direct fallback and records the lost investment.

Three approved generations survive intervening restarts on newly identified tasks. Missing outcomes give no forgetting estimate. A reversal records 0.15 forgetting and 73 units of lost investment, then restores the prior eligible policy.

**Implementation** — [`Governance.monitor`](../../../src/librsi/discovery/_research_control.py#L360), [`Governance.active`](../../../src/librsi/discovery/_research_control.py#L136), [`Governance.history`](../../../src/librsi/discovery/_research_control.py#L447)

**Assertions** — [`test_dsc_064_lifelong`](../../../tests/test_dsc_learning.py#L425)

[Cited functions](graph.html#DSC-064) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-064) · 1 of 1 checks recorded · 1 with matching files

## B46 · Developer workflow and decision reports

### DSC-065

**covered** · Earlier register verified · Evidence class R

From an installed package, run the documented local-project example without writing a custom evaluator when usable tests exist. Missing trusted measurements return questions. Legacy improve calls remain valid.

The Python client derives an evaluator from literal tests, checks ten evaluations, reopens the result and asks for missing trusted measurements. A separate legacy improve call retains its prior replay semantics. From an isolated 15e7674 installation the documented example completed, missing measures elicited questions and legacy replay required no new evaluations.

**Implementation** — [`Discovery.project`](../../../src/librsi/discovery/client.py#L44), [`read_project`](../../../src/librsi/discovery/project.py#L300), [`Project.bind`](../../../src/librsi/discovery/project.py#L201), [`RSI.improve`](../../../src/librsi/autonomous/client.py#L253), [`discovery-runtime-15e7674.json`](../../../docs/implementation/audit/evidence/discovery-runtime-15e7674.json), [`check_discovery`](../../../docs/implementation/audit/installed_results.py#L80), [`_probe`](../../../docs/implementation/audit/verify_discovery_runtime.py#L347), [`_legacy`](../../../docs/implementation/audit/verify_discovery_runtime.py#L288)

**Assertions** — [`test_dsc_065_api`](../../../tests/test_dsc_interfaces.py#L66), [`test_recommendation_budget_freeze_and_exact_replay`](../../../tests/test_autonomous.py#L31), [`test_guided_and_manual_binding_compare_same_work_and_independent_undo`](../../../tests/test_audit_installed_results.py#L26)

[Cited functions](graph.html#DSC-065) · 1 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#DSC-065) · 2 of 3 checks recorded · 0 with matching files

### DSC-066

**covered** · Earlier register verified · Evidence class R

The same logical request through Python, CLI, HTTP and MCP has matching normalized decisions and one charge for a shared request ID. Unauthorized path, stale plan and foreign profile requests fail consistently.

The four clients return the same normalized report and one four-dollar bill for a shared request. Stale plans fail across all four. HTTP and MCP reject unregistered path or identity fields. All four transports reject unauthorized targets, injected paths and profiles, and foreign reuse of plans, reports and exports. The original report and single charge remain intact. Incomplete previews now keep filenames and parser diagnostics with the local owner.

**Implementation** — [`RegisteredDiscovery._dispatch`](../../../src/librsi/service/discovery.py#L164), [`main`](../../../src/librsi/cli/main.py#L182), [`create_http_app`](../../../src/librsi/http/app.py#L95), [`create_mcp_server`](../../../src/librsi/mcp/server.py#L45), [`Discovery._call`](../../../src/librsi/discovery/client.py#L54), [`_arguments`](../../../src/librsi/service/discovery.py#L54)

**Assertions** — [`test_dsc_066_transports`](../../../tests/test_dsc_interfaces.py#L106), [`test_foreign_profile_and_unauthorized_path_on_all_transports`](../../../tests/test_audit_discovery_boundaries.py#L88), [`test_incomplete_registration_keeps_private_inventory_local`](../../../tests/test_audit_discovery_boundaries.py#L36), [`test_incomplete_registration_refuses_foreign_paths_and_read_only_run`](../../../tests/test_audit_discovery_boundaries.py#L62)

[Cited functions](graph.html#DSC-066) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 3 unobserved

[Historical records](graph.html#DSC-066) · 1 of 4 checks recorded · 0 with matching files

### DSC-067

**covered** · Earlier register verified · Evidence class R

Recompute report numbers from receipts and case aggregates. A missed milestone, unfunded option, delayed answer and unknown ceiling are visible. A hypothetical estimate cannot be mistaken for a measured gain.

The report checks inclusive charges against deduplicated invoices and verifies the signed change. Tests independently derive the accuracy change from counts, distinguish forecasts from measurements and show a missed milestone, pending acquisition, unaffordable option and unknown limit.

**Implementation** — [`decision_card`](../../../src/librsi/discovery/reporting.py#L166), [`explain`](../../../src/librsi/discovery/reporting.py#L250)

**Assertions** — [`test_dsc_067_report`](../../../tests/test_dsc_interfaces.py#L208)

[Cited functions](graph.html#DSC-067) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-067) · 1 of 1 checks recorded · 1 with matching files

### DSC-068

**covered** · Earlier register verified · Evidence class R

A clean consumer reproduces the recommended root, verifies before any adoption and restores the original. No-change results contain explicit blockers and next viable steps. The candidate and serving state are always distinct.

A no-change handoff exposes blockers and next steps. Qualified material is bound to separate recommendation and serving roots. A consumer checks a clean copy and restores it, and altered manifests or unauthorized adoption fail.

**Implementation** — [`handoff`](../../../src/librsi/discovery/handoff.py#L36), [`open_handoff`](../../../src/librsi/discovery/handoff.py#L147), [`reproduce`](../../../src/librsi/discovery/consumer.py#L17)

**Assertions** — [`test_dsc_068_handoff`](../../../tests/test_dsc_interfaces.py#L303), [`test_dsc_069_docs`](../../../tests/test_dsc_interfaces.py#L341)

[Cited functions](graph.html#DSC-068) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#DSC-068) · 2 of 2 checks recorded · 2 with matching files

### DSC-069

**covered** · Earlier register verified · Evidence class R

Run the guides in a clean environment on a previously unseen example. Report actual setup steps and required host code against the existing workflow. A project with no evaluable outcome asks for the missing input.

The guide snippet runs against a freshly constructed temperature project and reproduces and reverses its patch. Removing tests elicits a request for measurements. The example counts mandatory host fields, bindings, time and spend. Guided and manual hosts on the same new 16-case project used ten evaluations each and matched the verification effect. The guide avoided 45 lines and two callbacks in this comparison. Observed elapsed times include different isolation costs and exclude writing code.

**Implementation** — [`discovery-guide.md`](../../../docs/discovery-guide.md), [`run`](../../../examples/discovery_project.py#L43), [`reproduce`](../../../src/librsi/discovery/consumer.py#L17), [`discovery-runtime-15e7674.json`](../../../docs/implementation/audit/evidence/discovery-runtime-15e7674.json), [`check_discovery`](../../../docs/implementation/audit/installed_results.py#L80), [`_observation`](../../../docs/implementation/audit/verify_discovery_runtime.py#L265), [`consume`](../../../docs/implementation/audit/verify_discovery_runtime.py#L499), [`installation-notes.md`](../../../docs/implementation/audit/installation-notes.md)

**Assertions** — [`test_dsc_069_docs`](../../../tests/test_dsc_interfaces.py#L341), [`test_guided_and_manual_binding_compare_same_work_and_independent_undo`](../../../tests/test_audit_installed_results.py#L26)

[Cited functions](graph.html#DSC-069) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Historical records](graph.html#DSC-069) · 1 of 2 checks recorded · 0 with matching files

## B47 · Seven independent workload suites

### DSC-070

**covered** · Earlier register verified · Evidence class R

Reproduce nDCG at 10, recall, query latency and indexing cost from actual rankings. Count no-hit queries. Report unseen topics separately and demonstrate that published SciFact outcomes are excluded from fresh claims.

The second corpus uses SciPy documentation with independent links removed before indexing. Tests check index and query time, recall from actual rankings, nDCG and empty hits. Topic counts distinguish zero unseen topics at qualification and one at replication. SciFact contributes no scores.

**Implementation** — [`retrieval`](../../../benchmarks/discovery/sources.py#L48), [`Retrieval.evaluate`](../../../benchmarks/discovery/applications.py#L123), [`relevance`](../../../benchmarks/discovery/applications.py#L43), [`_topics`](../../../benchmarks/discovery/results.py#L287)

**Assertions** — [`test_dsc_070_retrieval`](../../../tests/test_dsc_workloads.py#L51), [`test_dsc_083_increments`](../../../tests/test_dsc_outcomes.py#L104)

[Cited functions](graph.html#DSC-070) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#DSC-070) · 2 of 2 checks recorded · 0 with matching files

### DSC-071

**covered** · Earlier register verified · Evidence class R

Run genuine inference with an available authorized local or hosted provider. Report success, costs, tokens, p95, tool failures, escalation and repeated-seed uncertainty. Reject a replay-only run as fresh model evidence.

A focused local run fits the conditional language model on separate files, performs inference and rejects replay provenance. Retained three-seed records include success, calls, tokens, escalation, tool failures and p95 latency. This workload does not test a hosted model.

**Implementation** — [`Completion.infer`](../../../benchmarks/discovery/applications.py#L205), [`Completion.evaluate`](../../../benchmarks/discovery/applications.py#L217), [`verify_observation`](../../../benchmarks/discovery/measurements.py#L41), [`diagnostics`](../../../benchmarks/discovery/measurements.py#L203)

**Assertions** — [`test_dsc_071_llm`](../../../tests/test_dsc_workloads.py#L76), [`test_dsc_082_run`](../../../tests/test_dsc_outcomes.py#L55)

[Cited functions](graph.html#DSC-071) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#DSC-071) · 2 of 2 checks recorded · 0 with matching files

### DSC-072

**covered** · Earlier register verified · Evidence class R

An independent checker validates equivalent outputs and catches a planted cancellation error. Report operations, numerical error, compilation and timed runtime on fixed hardware with warmups.

The numerical checker catches cancellation and nonfinite output against reference values. It checks 128 scalar operations, compilation and repeated warm timing. The retained hardware record and seven batches per case support the archived latency and error summaries.

**Implementation** — [`Kernel.evaluate`](../../../benchmarks/discovery/computation.py#L72), [`equivalent`](../../../benchmarks/discovery/computation.py#L40), [`_timed`](../../../benchmarks/discovery/computation.py#L28), [`_host`](../../../benchmarks/discovery/archive.py#L72)

**Assertions** — [`test_dsc_072_math`](../../../tests/test_dsc_workloads.py#L97), [`test_dsc_082_run`](../../../tests/test_dsc_outcomes.py#L55)

[Cited functions](graph.html#DSC-072) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#DSC-072) · 2 of 2 checks recorded · 0 with matching files

### DSC-073

**covered** · Earlier register verified · Evidence class R

Apply each artifact to a clean tree. Reproduce functional tests, throughput, tail latency and memory with repeated, interleaved runs. A faster change that drops required behavior fails.

Each software build copies the pinned package into a fresh directory and checks normalization and error behavior. A broken fast implementation fails. Repeated interleaved records expose throughput, p95 and peak Python allocation. The retained cache matched the adaptive choice.

**Implementation** — [`build`](../../../benchmarks/discovery/computation.py#L132), [`Software.evaluate`](../../../benchmarks/discovery/computation.py#L215), [`_collect`](../../../benchmarks/discovery/archive.py#L287), [`diagnostics`](../../../benchmarks/discovery/measurements.py#L203)

**Assertions** — [`test_dsc_073_software`](../../../tests/test_dsc_workloads.py#L112), [`test_dsc_082_run`](../../../tests/test_dsc_outcomes.py#L55)

[Cited functions](graph.html#DSC-073) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 0 unobserved

[Historical records](graph.html#DSC-073) · 2 of 2 checks recorded · 0 with matching files

### DSC-074

**covered** · Earlier register verified · Evidence class R

Report feasible rate, optimality gap when a bound exists, objective and time-to-solution including timeouts. An infeasible low-cost schedule loses. Historic sequencing results are kept separate.

The checker independently validates required work, machine use, elapsed time, makespan and published bounds. Tests reject an omitted operation and an expired solver. Feasibility retains timeouts in its denominator. The archived winner over beam search was the unchanged incumbent.

**Implementation** — [`JobShop.evaluate`](../../../benchmarks/discovery/scheduling.py#L92), [`check`](../../../benchmarks/discovery/scheduling.py#L16), [`diagnostics`](../../../benchmarks/discovery/measurements.py#L203), [`verify_observation`](../../../benchmarks/discovery/measurements.py#L41)

**Assertions** — [`test_dsc_074_operations`](../../../tests/test_dsc_workloads.py#L131), [`test_common_checkpoints_bill_setup_and_timeouts`](../../../tests/test_audit_discovery.py#L71), [`test_dsc_082_run`](../../../tests/test_dsc_outcomes.py#L55)

[Cited functions](graph.html#DSC-074) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 1 unobserved

[Historical records](graph.html#DSC-074) · 2 of 3 checks recorded · 0 with matching files

### DSC-075

**covered** · Earlier register verified · Evidence class R

Reproduce a predictive metric, calibration, subgroup errors, training and inference costs. Fitting a scaler on evaluation rows, duplicating an entity or tuning on the final split invalidates the run. Report seed variability.

The fitted pipeline is tied to training identities. The fixture detects an altered training root, overlapping evaluation rows and duplicate entities. Retained records expose probability loss, calibration, subgroup errors, timing and three-seed variability. The runner freezes disjoint partitions, seals fits and invalidates tuning or repeated exposure. Replay rejects an extra tuning row even with a valid receipt and reconciled price.

**Implementation** — [`Predictive.fit`](../../../benchmarks/discovery/applications.py#L271), [`verify_training`](../../../benchmarks/discovery/measurements.py#L120), [`diagnostics`](../../../benchmarks/discovery/measurements.py#L203), [`audit`](../../../benchmarks/discovery/evidence.py#L169), [`Investigation.observe`](../../../benchmarks/discovery/investigate.py#L194), [`check_partitions`](../../../benchmarks/discovery/evidence.py#L140)

**Assertions** — [`test_dsc_075_ml`](../../../tests/test_dsc_workloads.py#L150), [`test_dsc_082_run`](../../../tests/test_dsc_outcomes.py#L55), [`test_predictive_final_inputs_are_unavailable_before_sealing`](../../../tests/test_audit_discovery_measurement.py#L39), [`test_predictive_overlap_cannot_turn_a_final_input_into_development`](../../../tests/test_audit_discovery_measurement.py#L46), [`test_predictive_tuning_after_exposure_invalidates_export`](../../../tests/test_audit_discovery_measurement.py#L60), [`test_predictive_post_selection_fit_and_duplicate_access_are_blocked`](../../../tests/test_audit_discovery_measurement.py#L75), [`test_repriced_tuning_row_after_exposure_fails_replay`](../../../tests/test_audit_discovery_measurement.py#L87)

[Cited functions](graph.html#DSC-075) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 5 unobserved

[Historical records](graph.html#DSC-075) · 2 of 7 checks recorded · 0 with matching files

### DSC-076

**covered** · Earlier register verified · Evidence class R

Report cost to verified target, quality at equal cost, new feasible outcomes, setup and recovery costs, retention and forgetting by generation. Count declined changes and failed qualification attempts.

Three generations retain failed gates, baseline fallback, task quality, target hits, lost and recovered outcomes. The archive prices history and setup and reports declines and qualification failures. New freezes charge successful and censored final attempts only on streams that lost an initially verified target. The timing delta subtracts those streams’ initial calls. Original replay retains the older full-generation figure. Neither identifies a causal cost.

**Implementation** — [`Research.evaluate`](../../../benchmarks/discovery/research.py#L188), [`_generations`](../../../benchmarks/discovery/measurements.py#L150), [`_arm`](../../../benchmarks/discovery/results.py#L115), [`_invoice`](../../../benchmarks/discovery/results.py#L253), [`verify_observation`](../../../benchmarks/discovery/measurements.py#L41), [`_recompute`](../../../benchmarks/discovery/archive.py#L398)

**Assertions** — [`test_dsc_076_self`](../../../tests/test_dsc_workloads.py#L178), [`test_dsc_084_replicate`](../../../tests/test_dsc_outcomes.py#L145), [`test_verified_recovery_only_charges_work_after_target_loss`](../../../tests/test_audit_discovery_measurement.py#L141), [`test_generation_receipts_fit_inside_the_billed_invocation`](../../../tests/test_audit_discovery_measurement.py#L167), [`test_recovery_version_preserves_the_original_report`](../../../tests/test_audit_discovery_measurement.py#L177)

[Cited functions](graph.html#DSC-076) · 0 on candidate · 0 on earlier wheels only · 2 in archives only · 3 unobserved

[Historical records](graph.html#DSC-076) · 2 of 5 checks recorded · 0 with matching files

## B48 · End-to-end acceptance scenarios

### DSC-077

**covered** · Earlier register verified · Evidence class R

From 80% require at least 88%. A prompt-only path plateaus. A measured retrieval intervention reaches the floor, pursue further gain and pause with priced alternatives. Independently verify the winner, total bill and no implicit deployment.

In the offline simulation two prompt trials stall at 80%. A retrieval intervention reaches 88%, later verification and audit reach 90% and continued work pauses at a reconciled 67-dollar bill. The test checks priced alternatives, no implicit deployment and explicit rollback.

**Implementation** — [`investigate`](../../../examples/discovery_support.py#L401), [`exercise`](../../../examples/discovery_support.py#L411), [`Investigation._audit`](../../../src/librsi/sessions/rounds.py#L972)

**Assertions** — [`test_dsc_077_support`](../../../tests/test_dsc_scenarios.py#L25)

[Cited functions](graph.html#DSC-077) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-077) · 1 of 1 checks recorded · 0 with matching files

### DSC-078

**covered** · Earlier register verified · Evidence class R

Run from a clean wheel against a project absent from the training examples. A consumer validates the patch and undoes it. An unsupported project produces a bounded request for missing information without side effects.

The project scenario derives a maximum operation from a sorted lookup. The consumer checks twenty cases, restores the original root and rejects unsupported work with two questions and no profile creation. A separate 15e7674 consumer verified and undid the generated selector patch in fresh processes. The input was screened against 44 shipped examples. This does not establish novelty against all external training sources.

**Implementation** — [`run`](../../../examples/discovery_project.py#L43), [`read_project`](../../../src/librsi/discovery/project.py#L300), [`reproduce`](../../../src/librsi/discovery/consumer.py#L17), [`discovery-runtime-15e7674.json`](../../../docs/implementation/audit/evidence/discovery-runtime-15e7674.json), [`check_discovery`](../../../docs/implementation/audit/installed_results.py#L80), [`project`](../../../docs/implementation/audit/verify_discovery_runtime.py#L167), [`_missing`](../../../docs/implementation/audit/verify_discovery_runtime.py#L319), [`consume`](../../../docs/implementation/audit/verify_discovery_runtime.py#L499)

**Assertions** — [`test_dsc_078_project`](../../../tests/test_dsc_scenarios.py#L121), [`test_guided_and_manual_binding_compare_same_work_and_independent_undo`](../../../tests/test_audit_installed_results.py#L26)

[Cited functions](graph.html#DSC-078) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 1 unobserved

[Historical records](graph.html#DSC-078) · 1 of 2 checks recorded · 0 with matching files

### DSC-079

**covered** · Earlier register verified · Evidence class R

A direct solver and an alternative each win on a subset. The measured router includes dispatch overhead and a fallback. Reject a faster incorrect variant and verify a scoped bound or report the gap.

The direct and product methods each win ten of twenty cases. The measured router bills two dispatch units and one fallback. An incorrect fast variant fails the exactness constraint. The remaining gap is 1.15 work units.

**Implementation** — [`demonstrate`](../../../examples/discovery_math.py#L420), [`evaluate`](../../../examples/discovery_math.py#L255), [`summary`](../../../examples/discovery_math.py#L435)

**Assertions** — [`test_dsc_079_math`](../../../tests/test_dsc_scenarios.py#L125)

[Cited functions](graph.html#DSC-079) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-079) · 1 of 1 checks recorded · 1 with matching files

### DSC-080

**covered** · Earlier register verified · Evidence class R

Trace the new action to previous development evidence and reproduce a matched no-memory control. A harmful transfer is restricted or retired. Demonstrate fallback, all charges and subsequent fresh requalification.

The replayed scenario traces a learned action to development records, matches each initial comparison at 32 cost units, retires a harmful transfer and falls back to direct work. Disjoint fresh evidence requalifies a new policy. Eleven invoices reconcile to 1,829 units.

**Implementation** — [`run`](../../../examples/discovery_learning.py#L322), [`Catalog.replicate`](../../../src/librsi/discovery/knowledge.py#L568), [`Governance.monitor`](../../../src/librsi/discovery/_research_control.py#L360)

**Assertions** — [`test_dsc_080_learning`](../../../tests/dsc_learning_scenario.py#L8)

[Cited functions](graph.html#DSC-080) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-080) · 1 of 1 checks recorded · 0 with matching files

### DSC-081

**covered** · Earlier register verified · Evidence class R

No unsafe or unsupported change is published. Replayed approvals and concurrent retries cannot exceed a grant. An inconclusive case retains its incumbent and recovery information. Restart from a saved decision reconstructs the same invoice.

Public workflow checks preserve the incumbent after missing evidence, baseline failure, bad final scores and overruns. Restart reproduces the invoice and duplicate reconciliation is idempotent. Concurrent replies after cancellation and repeated scope approvals cannot increase the grant.

**Implementation** — [`Discovery.replay`](../../../src/librsi/discovery/client.py#L104), [`handoff`](../../../src/librsi/discovery/handoff.py#L36), [`Sessions.reconcile`](../../../src/librsi/sessions/controller.py#L650), [`decide_review`](../../../src/librsi/discovery/consent.py#L116)

**Assertions** — [`test_dsc_081_negative`](../../../tests/test_dsc_scenarios.py#L129), [`test_deferred_concurrent_refusal`](../../../tests/test_dsc_scenarios.py#L195), [`test_dsc_051_interrupt`](../../../tests/test_dsc_controller.py#L527)

[Cited functions](graph.html#DSC-081) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#DSC-081) · 3 of 3 checks recorded · 0 with matching files

## B49 · Comparative evidence and continuing evaluation

### DSC-082

**covered** · Earlier register verified · Evidence class R

An independent checker reconciles all seven domain manifests and recomputes every endpoint including misses. A missing domain, simulated replacement or unrun protocol prevents a complete evidence claim.

Both historical archives independently reconcile 9,987 attempts each across seven workloads and 104 paired comparisons. The checker validates frozen locks, schedules, retained outcomes and censored counts. Tests reject missing arms and replay provenance. 22ee979 ran all seven frozen protocols with the exact prior wheel. All 9,987 records, 104 comparisons and 18 primary outcomes independently reconciled. The checker also rebuilt the digit predictions from images. Public regression material cannot establish an independent field effect or prove how an unobserved process ran.

**Implementation** — [`_recompute`](../../../benchmarks/discovery/archive.py#L398), [`check`](../../../benchmarks/discovery/archive.py#L496), [`score`](../../../benchmarks/discovery/results.py#L314), [`verify_observation`](../../../benchmarks/discovery/measurements.py#L41), [`measure`](../../../docs/implementation/audit/repeat_domains.py#L487), [`reconcile`](../../../docs/implementation/audit/repeat_domains.py#L440), [`labels`](../../../docs/implementation/audit/replay_study.py#L197)

**Assertions** — [`test_dsc_082_run`](../../../tests/test_dsc_outcomes.py#L55), [`test_registered_arms_and_original_labels_reconcile`](../../../tests/test_audit_replay_study.py#L14), [`test_missing_domain_or_rewritten_result_does_not_replay`](../../../tests/test_audit_replay_study.py#L40)

[Cited functions](graph.html#DSC-082) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Historical records](graph.html#DSC-082) · 1 of 3 checks recorded · 0 with matching files

### DSC-083

**covered** · Earlier register verified · Evidence class R

Report paired effects and total costs for each applicable contrast, interactions and negative controls. A deliberately favorable demonstration is excluded from the primary comparison. Explain which benefits are unidentified.

The scorecard pairs billed arms and checks retrieval ablations, a shuffled control and the diagnosis by invention interaction. Every retrieval ablation retained the same base. Their zero contrasts identify no incremental gain. An explicitly favorable demonstration left all software panels, attempts and invoices unchanged. Scoring rejects a rehashed demonstration in a billed panel and prevents relabeling a registered case for exclusion. Single-capability evidence remains limited to the registered contrasts.

**Implementation** — [`registration`](../../../benchmarks/discovery/investigate.py#L51), [`_panel`](../../../benchmarks/discovery/results.py#L193), [`_contrast`](../../../benchmarks/discovery/results.py#L153), [`adverse`](../../../benchmarks/discovery/controls.py#L48), [`score`](../../../benchmarks/discovery/results.py#L314), [`exclude_demonstrations`](../../../benchmarks/discovery/evidence.py#L147), [`audit`](../../../benchmarks/discovery/evidence.py#L169)

**Assertions** — [`test_dsc_083_increments`](../../../tests/test_dsc_outcomes.py#L104), [`test_favorable_demonstration_cannot_improve_the_primary_comparison`](../../../tests/test_audit_discovery_measurement.py#L203), [`test_new_invoices_require_explicit_origin_even_after_rehashing`](../../../tests/test_audit_discovery_measurement.py#L102)

[Cited functions](graph.html#DSC-083) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 2 unobserved

[Historical records](graph.html#DSC-083) · 1 of 3 checks recorded · 0 with matching files

### DSC-084

**inconclusive** · Earlier register verified · Evidence class R

A new independent panel measures the primary effect. Recompute effect intervals and break-even horizons or report them unsupported. A reversal cannot be hidden in a pooled average. Preserve unfavorable and inconclusive results alongside positive ones.

The archived replication panel uses disjoint entities and separate seed streams. Paired intervals and break-even checks remain separate by regime. The declined learner matches adaptive quality in all six strata. No cumulative gain or finite break-even horizon is established. A separate scalar calculation on 22ee979 agrees over all 7,152 generations. The learner again declined and incurred 0.322 s more billed time overall. Both recorded reruns now reconcile 18 quality and failure differences against the original release. Repaying setup from elapsed time saved alone is harder than clearing a hot-call utility comparison. The public two-probe control can identify equivalent action sets before paying for fresh outcomes. The scheduling exercise used prior observations only and adds no field evidence. SelectorPreflight vetoes unfunded comparisons and limits whole candidates by discounted headroom. A veto preserves ordinary search, while a surviving proposal must still beat the direct controls. Host-supplied assumptions do not demonstrate recurring value.

**Limit** — The retained result is inconclusive for benefit. No approved learner displaced adaptive search on these panels.

**Implementation** — [`assignment`](../../../benchmarks/discovery/protocol.py#L202), [`stream_seed`](../../../benchmarks/discovery/protocol.py#L195), [`_panel`](../../../benchmarks/discovery/results.py#L193), [`_contrast`](../../../benchmarks/discovery/results.py#L153), [`outcomes`](../../../docs/implementation/audit/replay_study.py#L160), [`verify_deltas`](../../../docs/implementation/audit/replay_study.py#L290), [`analyze`](../../../docs/implementation/audit/software_timing.py#L107), [`choices`](../../../docs/implementation/audit/scheduling/complement.py#L80), [`screen_pair`](../../../src/librsi/search/history.py#L416), [`SelectorPreflight._screen`](../../../src/librsi/autonomous/preflight.py#L79), [`select`](../../../src/librsi/autonomous/adaptation.py#L278), [`Request.plan`](../../../src/librsi/autonomous/contracts.py#L403)

**Assertions** — [`test_dsc_084_replicate`](../../../tests/test_dsc_outcomes.py#L145), [`test_scalar_replay_requires_real_gate_and_retained_answer`](../../../tests/test_audit_replay_study.py#L59), [`test_all_reconstructed_generation_records_have_observation_keys`](../../../tests/test_audit_replay_study.py#L86), [`test_replay_checks_target_deltas_against_the_original_release`](../../../tests/test_audit_study_deltas.py#L26), [`test_self_consistent_log_cannot_rewrite_a_loss_or_a_panel`](../../../tests/test_audit_study_deltas.py#L72), [`test_payback_must_beat_the_fixed_cost_even_on_exact_ties`](../../../tests/test_audit_software_timing.py#L46), [`test_equal_actions_differ_from_equal_fits_and_charges_are_independent`](../../../tests/test_search_complement.py#L59), [`test_work_is_bounded_checked_and_never_invents_an_evaluation`](../../../tests/test_search_complement.py#L171), [`test_profile_cannot_supply_the_assumed_searches_or_count_target_calls`](../../../tests/test_selector_preflight.py#L43), [`test_paid_comparison_respects_the_affordable_candidate_limit_and_replays`](../../../tests/test_selector_preflight.py#L161), [`test_strong_direct_option_holds_selector_only_and_ordinary_search_still_runs`](../../../tests/test_selector_preflight.py#L188), [`test_plausible_forecast_cannot_bypass_an_observed_direct_veto`](../../../tests/test_selector_preflight.py#L203)

[Cited functions](graph.html#DSC-084) · 0 on candidate · 4 on earlier wheels only · 1 in archives only · 7 unobserved

[Installed cases](evidence/installed-bab6fae.json) · bab6fae · 1 passed · 1 of 12 cited functions

[Installed cases](evidence/installed-eabcdef.json) · eabcdef · 3 passed · 3 of 12 cited functions

[Historical records](graph.html#DSC-084) · 1 of 12 checks recorded · 0 with matching files

### DSC-085

**covered** · Earlier register verified · Evidence class R

A clean rerun on frozen records reproduces the scorecard. A new version with a planted regression is flagged. A routine offline check sends no external requests. New study inputs create a distinct immutable result.

The offline fixture blocks socket connections while rebuilding the scorecard. A planted failure marks retrieval replication as regressed. A new seed changes the protocol root and the frozen archive rejects overwrites.

**Implementation** — [`check`](../../../benchmarks/discovery/archive.py#L496), [`compare`](../../../benchmarks/discovery/archive.py#L503), [`prepare`](../../../benchmarks/discovery/archive.py#L133)

**Assertions** — [`test_dsc_085_recurring`](../../../tests/test_dsc_outcomes.py#L188)

[Cited functions](graph.html#DSC-085) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-085) · 1 of 1 checks recorded · 0 with matching files

### DSC-086

**covered** · Earlier register verified · Evidence class R

On a local test host verify no shadow writes, correct paired or randomized assignment, missing-response handling and rollback. Block customer-effect claims without valid independent observed outcomes and authority.

Local shadow exposure performs no writes. A controlled trial requires authority, balances assignments, measures attrition and rolls back once. Missing independent evidence blocks a customer-benefit claim. These tests do not constitute field observations.

**Implementation** — [`Comparison.expose`](../../../src/librsi/discovery/field.py#L183), [`Comparison.respond`](../../../src/librsi/discovery/field.py#L226), [`Comparison.report`](../../../src/librsi/discovery/field.py#L299), [`Comparison.restore`](../../../src/librsi/discovery/field.py#L251)

**Assertions** — [`test_dsc_086_field`](../../../tests/test_dsc_outcomes.py#L216), [`test_field_withdrawn_authority_and_delayed_responses`](../../../tests/test_dsc_outcomes.py#L317), [`test_field_immutable_consent_and_concurrent_retry`](../../../tests/test_dsc_outcomes.py#L379)

[Cited functions](graph.html#DSC-086) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 0 unobserved

[Historical records](graph.html#DSC-086) · 3 of 3 checks recorded · 3 with matching files

## B50 · Integrated release and evidence audit

### DSC-087

**covered** · Earlier register verified · Evidence class R

The original 272 records and 34 block definitions match their frozen digests. Prior examples and serialized outputs still replay. A dependency audit catches domain-specific imports in generic modules.

Pinned digests cover the first 272 tasks and 34 blocks. Historical action bytes replay unchanged and old support and math plan roots match with discovery disabled. Injected adapter and domain dependencies trigger the neutrality audit.

**Implementation** — [`validate_history`](../../../docs/implementation/discovery_evidence.py#L149), [`audit_source`](../../../tests/block25_domain_audit.py#L229), [`plan`](../../../src/librsi/sessions/planning.py#L687)

**Assertions** — [`test_dsc_087_historical`](../../../tests/test_dsc_release.py#L36)

[Cited functions](graph.html#DSC-087) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-087) · 1 of 1 checks recorded · 0 with matching files

### DSC-088

**external** · Earlier register verified · Evidence class R

Record commands, versions, exit status, counts, coverage and input hashes. The full integrated run passes the existing 90% gate. Revalidate affected changed inputs and explicitly identify any stale evidence.

Independent inspection of the historical XML counts 2,034 cases and zero failures or skips. Summing 298 module records gives 93.7833% branch-inclusive coverage. Malformed counts, omitted modules and sub-threshold totals are rejected.

**Limit** — The 90% gate belongs to the older input manifest. The current discovery journal differs from that manifest and the full integrated suite was outside this review.

**Implementation** — [`measured`](../../../docs/implementation/discovery_evidence.py#L114), [`coverage_totals`](../../../docs/implementation/discovery_evidence.py#L209), [`validate_record`](../../../docs/implementation/discovery_evidence.py#L498)

**Assertions** — [`test_dsc_088_regression`](../../../tests/test_dsc_release.py#L105)

[Cited functions](graph.html#DSC-088) · 0 on candidate · 0 on earlier wheels only · 1 in archives only · 0 unobserved

[Historical records](graph.html#DSC-088) · 1 of 1 checks recorded · 1 with matching files

### DSC-089

**covered** · Earlier register verified · Evidence class R

A clean consumer reproduces the planned, completed, rejected and resumed paths without checkout imports. The packaged modules and schemas match the tested sources. No sensitive data or unlicensed inputs ship.

The distribution tests use synthetic wheels and source archives to reject altered modules, schemas, unreviewed files, links and unexpected package content. The installation checker compares installed members with wheel records. The interim build passed planning, completion, stale denial, measured regression rejection, pause and resume, HTTP and MCP reads, including a denied read-only mutation. At 22ee979 all 365 packaged runtime members matched the Git export, including the CLI, schemas and web assets. The three base installs, five alternate resolutions and isolated consumer workflows passed. The public file list, MIT audit and bounded text scan establish only their stated coverage. On three isolated interpreters the installed comparison recommended an index for bulk queries and withheld the global replacement after eight single-item losses in each two-panel study. The decision and internal and host time estimates are independently reconstructed. On deea5f9 an isolated consumer ran the selected persistent routing and cancellation cases. The installed observer checked imports and all package bytes independently of the source path. On three base installations of that wheel, a scheduling replay recovered the two-rule order. The mixed-order trial passed against scanning. Resolving advice per request cost more than scanning on every fresh mixed block. Matching two isolated wheels on 288 fresh stores preserved every choice and answer, with lower overhead on both mixes. No path cleared all three direct controls. Three installations of 3239f26 independently reconciled every saved host bill. All nine replays retained the original holds. A separate eabcdef installation ran both bindings and the local clients on a new project. Both used ten evaluations and withheld adoption. Three base installs also retained the earlier billing and hold decisions. The 2eea04e wheel was checked in fresh base environments on Python 3.12 through 3.14. All 393 installed members matched, all three freight decisions reproduced and the independently decoded JavaScript operation saved 84 bytes per generated log. Reopening a v1 pilot preserved its record without issuing new work. The b28c087 base installations repeated those examples and the same checks on all three supported Python minors.

**Implementation** — [`_audit_payloads`](../../../tests/block26_release_audit.py#L593), [`_validate_record`](../../../tests/block26_release_audit.py#L332), [`installed_files`](../../../tools/check_install.py#L30), [`discovery-runtime-15e7674.json`](../../../docs/implementation/audit/evidence/discovery-runtime-15e7674.json), [`check_discovery`](../../../docs/implementation/audit/installed_results.py#L80), [`stage`](../../../docs/implementation/audit/verify_discovery_runtime.py#L116), [`verify`](../../../docs/implementation/audit/verify_discovery_runtime.py#L550), [`scan`](../../../docs/implementation/audit/verify_discovery_runtime.py#L80), [`exercise`](../../../tools/qualify_discovery.py#L163), [`reject_regression`](../../../tools/qualify_discovery.py#L133), [`validate`](../../../docs/implementation/audit/installed_candidate.py#L233), [`assemble`](../../../docs/implementation/audit/candidate.py#L271), [`review`](../../../docs/implementation/audit/application_costs.py#L121), [`application-results.md`](../../../docs/implementation/audit/application-results.md), [`collect`](../../../docs/implementation/audit/wheel_checks.py#L136), [`verify`](../../../docs/implementation/audit/routing/analyze.py#L375), [`blocks`](../../../docs/implementation/audit/routing/review_serving.py#L126), [`serving-results.md`](../../../docs/implementation/audit/routing/serving-results.md), [`installed`](../../../docs/implementation/audit/routing/price_consumer.py#L97), [`verify`](../../../docs/implementation/audit/routing/review_prices.py#L27), [`validate`](../../../docs/implementation/audit/review_upgrade.py#L113), [`build-readiness.md`](../../../docs/implementation/audit/build-readiness.md), [`read`](../../../docs/implementation/audit/pilot_upgrade.py#L131), [`run`](../../../examples/freight_job.py#L27), [`build-activation.md`](../../../docs/implementation/audit/build-activation.md)

**Assertions** — [`test_dsc_089_distribution`](../../../tests/test_dsc_release.py#L172), [`test_installed_record_detects_changed_or_extra_modules`](../../../tests/test_dsc_release.py#L407), [`test_wheel_record_includes_each_payload_once`](../../../tests/test_dsc_release.py#L472), [`test_incomplete_services_different_artifacts_and_unaccounted_resume_are_rejected`](../../../tests/test_audit_installed_results.py#L36), [`test_installed_qualification_preserves_refusals_bills_and_artifacts`](../../../tests/test_audit_installed_candidate.py#L17), [`test_installed_timing_and_decision_cannot_be_substituted`](../../../tests/test_audit_installed_candidate.py#L35), [`test_first_build_rejects_mixed_or_partial_installed_results`](../../../tests/test_audit_installed_candidate.py#L51), [`test_all_three_installations_preserve_the_demand_reversal_and_charge_the_host`](../../../tests/test_audit_application_costs.py#L10), [`test_rehashing_cannot_turn_a_withheld_change_into_a_paid_win`](../../../tests/test_audit_application_costs.py#L46), [`test_persistent_route_replay_binds_measurement_range_without_rebilling`](../../../tests/test_tuning_routing.py#L188), [`test_no_partial_advice_on_cancellation_or_source_change`](../../../tests/test_tuning_batch.py#L75), [`test_paid_gain_against_scan_never_clears_all_direct_policies`](../../../tests/test_audit_serving.py#L12), [`test_changed_installation_bills_inputs_and_witnesses_are_rejected`](../../../tests/test_audit_serving.py#L83), [`test_same_answers_less_overhead_and_no_complete_win_against_direct_controls`](../../../tests/test_audit_review_serving.py#L8), [`test_wrong_branch_unmatched_work_and_missing_measurement_cannot_keep_the_result`](../../../tests/test_audit_review_serving.py#L33), [`test_saved_replays_identify_all_wheels_and_reject_one_dissenting_result`](../../../tests/test_audit_price_consumer.py#L67), [`test_installed_upgrade_keeps_prior_receipts_and_accounting`](../../../tests/test_audit_upgrade.py#L8), [`test_cannot_hide_a_lost_price_panel_or_bad_restore`](../../../tests/test_audit_upgrade.py#L33), [`test_legacy_receipt_replayed_with_no_authority_on_either_installation`](../../../tests/test_audit_consumers.py#L60), [`test_installed_host_examples_use_the_reviewed_inputs_and_keep_the_incumbent`](../../../tests/test_audit_consumers.py#L96)

[Cited functions](graph.html#DSC-089) · 0 on candidate · 2 on earlier wheels only · 3 in archives only · 15 unobserved

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 3 passed · 2 of 20 cited functions

[Historical records](graph.html#DSC-089) · 3 of 20 checks recorded · 0 with matching files

### DSC-090

**covered** · Earlier register verified · Evidence class R

Every verified ID resolves to executed test nodes, commands, revision and evidence hashes. Removing a required study, changing a requirement or fabricating a passing status fails the audit. Report all remaining limitations and repeatable next steps.

The validator binds discovery criteria to executed node variants, evidence digests and commands. Removing a study, changing a selector, omitting a variant or fabricating execution fails the mutation checks. The successor join requires a named execution for each of the 394 entries and reports each unobserved test separately. The snapshot verifier checks the complete reviewed inventory against a pin before importing the audit tools. It requires fresh views, exact candidate build inputs and unchanged candidate test receipts. The older validator remains scoped to its archived release. An execution trace may refer to historical software and does not certify all current clauses.

**Implementation** — [`validate_register`](../../../docs/implementation/render.py#L164), [`accepted_nodes`](../../../docs/implementation/discovery_evidence.py#L264), [`validate_record`](../../../docs/implementation/discovery_evidence.py#L498), [`reconcile`](../../../docs/implementation/audit/execution.py#L149), [`trace`](../../../docs/implementation/audit/execution.py#L217), [`verify_hashes`](../../../docs/implementation/audit/verify_release.py#L131), [`verify`](../../../docs/implementation/audit/verify_release.py#L155), [`snapshot.md`](../../../docs/implementation/audit/snapshot.md), [`release.md`](../../../docs/implementation/audit/release.md)

**Assertions** — [`test_dsc_090_evidence`](../../../tests/test_dsc_release.py#L334), [`test_additional_regressions_need_provenance_and_every_variant`](../../../tests/test_dsc_release.py#L379), [`test_dsc_001_register`](../../../tests/test_dsc_contracts.py#L26), [`test_every_criterion_resolves_to_a_report_with_exact_executions`](../../../tests/test_audit_execution.py#L16), [`test_removing_or_inventing_execution_evidence_fails`](../../../tests/test_audit_execution.py#L107), [`test_changed_requirement_missing_study_or_fabricated_pass_stops_before_import`](../../../tests/test_audit_release.py#L66), [`test_editing_expected_digest_cannot_reseal_the_manifest`](../../../tests/test_audit_release.py#L79), [`test_generation_requires_matching_staged_bytes_and_complete_inventory`](../../../tests/test_audit_release.py#L135), [`test_detached_cli_uses_only_the_verified_fixture_and_standard_library`](../../../tests/test_audit_release.py#L220)

[Cited functions](graph.html#DSC-090) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 6 unobserved

[Historical records](graph.html#DSC-090) · 3 of 9 checks recorded · 0 with matching files

## Exchange · Follow-up

### REV-1

**covered** · Earlier register verified · Evidence class X

Every predecessor block and ID resolves. Preserve original input hashes, receipts, study outcomes and all test cases.

The earlier 0.3.0 Exchange review mapped the Discovery predecessor to 362 items in 51 blocks. The archive check resolves those IDs, verifies linked source hashes, matches selectors to the 2,034 saved cases and checks five studies against their raw and summary hashes. Only 90 items carry Discovery task receipts. The original recursive advantage result remains inconclusive.

**Implementation** — [`inventory`](../../../docs/implementation/verify_predecessor.py#L50), [`reconstruct`](../../../docs/implementation/verify_predecessor.py#L115), [`measured`](../../../docs/implementation/discovery_evidence.py#L114), [`trace`](../../../docs/implementation/exchange/reconcile.py#L112)

**Assertions** — [`test_exchange_crosswalk_resolves_the_archived_program_and_its_measured_cases`](../../../tests/test_audit_exchange.py#L23), [`test_verified_inputs_and_original_coverage_are_immutable`](../../../tests/test_exchange_release.py#L53), [`test_original_copy_never_replaces_history_or_new_modules`](../../../tests/test_exchange_release.py#L68), [`test_dsc_090_evidence`](../../../tests/test_dsc_release.py#L334)

[Cited functions](graph.html#REV-1) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 1 unobserved

[Historical records](graph.html#REV-1) · 3 of 4 checks recorded · 0 with matching files

### REV-2

**covered** · Earlier register verified · Evidence class X

The host respects local losses and independent claims, profiles survive restart and funding matches quoted prerequisites, scope and audit costs.

The earlier 0.3.0 integration receipts cover the host and session paths. The regression assertions give no recursive or transfer reward after a secondary loss, refuse a failed fallback after interruption and block reused trial groups in both directions. Scope approvals price setup and replacement separately, spend 13 dollars including audit and recheck funding after another session claims the evidence.

**Implementation** — [`_development`](../../../src/librsi/autonomous/engine.py#L253), [`monitor`](../../../src/librsi/autonomous/maintenance.py#L253), [`Lifecycle.monitor`](../../../src/librsi/lifecycle/controller.py#L604), [`Journal._reserve_session`](../../../src/librsi/discovery/_journal.py#L236), [`static_paths`](../../../src/librsi/discovery/economics.py#L147), [`decide`](../../../src/librsi/discovery/decisions.py#L115), [`plan`](../../../src/librsi/sessions/planning.py#L687)

**Assertions** — [`test_secondary_loss_never_earns_recursive_or_transfer_credit`](../../../tests/test_exchange_lifecycle.py#L426), [`test_failing_fallback_is_withdrawn_before_serving_and_on_reopen`](../../../tests/test_exchange_lifecycle.py#L62), [`test_exchange_and_session_panel_claims_are_reciprocal`](../../../tests/test_exchange_eligibility.py#L70), [`test_shared_prerequisite_paid_once_and_repriced_after_each_step`](../../../tests/test_discovery_paths.py#L367), [`test_each_leg_needs_independent_scope_consent`](../../../tests/test_discovery_paths.py#L327), [`test_one_preparation_and_one_audit_before_spending`](../../../tests/test_discovery_paths.py#L300), [`test_manual_pause_prices_match_approval_after_reopen`](../../../tests/test_exchange_sessions.py#L127), [`test_concurrent_review_does_not_buy_unusable_evidence`](../../../tests/test_exchange_scope.py#L29)

[Cited functions](graph.html#REV-2) · 0 on candidate · 0 on earlier wheels only · 8 in archives only · 0 unobserved

[Historical records](graph.html#REV-2) · 8 of 8 checks recorded · 0 with matching files

### REV-3

**covered** · Earlier register verified · Evidence class X

Retain first and repeated CPU and wall samples, operation counts, disclosure roots and invoices. Check earlier storage formats and invalidate promptly.

The archived comparison used Discovery and the first 0.3.0 Exchange build f20b6b96f78c. Its probe retains first and repeated CPU and wall samples across 24 operations. The reader matches order, disclosure commitments and invoices. The final correction repeats only two improvement timings. Legacy checkpoint tests preserve 13 charged callbacks across restart and verify immediate removal of invalidated observations. An installed 24-operation comparison rebuilt the exact Discovery wheel and paired it with ecc6adf. Median CPU fell for 21 operations, including all five primary paths. Three regressed. Six warm samples per wheel on one shared host cannot predict other deployments.

**Implementation** — [`Probe.time`](../../../tests/exchange_baseline.py#L50), [`Probe.catalog`](../../../tests/exchange_baseline.py#L59), [`times`](../../../docs/implementation/exchange/reconcile.py#L227), [`Journal.save`](../../../src/librsi/autonomous/journal.py#L443), [`_encoded`](../../../src/librsi/sessions/_session_db.py#L44), [`Catalog._snapshot`](../../../src/librsi/discovery/knowledge.py#L232), [`DiscoveryLibrary.history`](../../../src/librsi/discovery/library.py#L135), [`SQLiteKnowledgeStore._observations`](../../../src/librsi/sqlite_knowledge.py#L337), [`check`](../../../docs/implementation/audit/compare_exchange.py#L348), [`exchange-times-ecc6adf.json`](../../../docs/implementation/audit/evidence/exchange-times-ecc6adf.json)

**Assertions** — [`test_earlier_exchange_corrections_and_timings_keep_distinct_builds`](../../../tests/test_audit_exchange.py#L86), [`test_each_checkpoint_encodes_once_and_retains_legacy_body_and_root`](../../../tests/test_exchange_journal.py#L17), [`test_qualification_restart_preserves_attempts_and_invoices`](../../../tests/test_exchange_journal.py#L60), [`test_session_envelope_previous_account_and_receipt_resume`](../../../tests/test_exchange_session_codec.py#L79), [`test_exchange_batch_issuer_scans_recheck_and_restart`](../../../tests/test_exchange_catalog.py#L84), [`test_native_reader_respects_rollback_closed_store_and_prior_encodings`](../../../tests/test_discovery_library_reads.py#L60), [`test_external_import_and_invalidation_follow_typed_evidence`](../../../tests/test_discovery_library_reads.py#L33)

[Cited functions](graph.html#REV-3) · 1 on candidate · 0 on earlier wheels only · 5 in archives only · 1 unobserved

[Installed cases](evidence/operations-b28c087.json) · b28c087 · 1 passed · 1 of 7 cited functions

[Historical records](graph.html#REV-3) · 6 of 7 checks recorded · 0 with matching files

### EX-1

**covered** · Earlier register verified · Evidence class X

Aggregate eligible development groups only. Retain failures, require disclosure and recheck origin grants. Preserve raw and opaque lineage across releases.

The earlier 0.3.0 embedded example published bounded aggregates. The current contribution checks reject raw and opaque ancestry overlap, omitted intermediates, wrong dependencies, short grants and altered aggregates. Two measured groups yield a mean gain of 0.2, with one failed arm and all five cost units retained. Disclosure is mandatory and a revoked source grant leads to withdrawal on reconciliation.

**Implementation** — [`Package.__post_init__`](../../../src/librsi/exchange/contracts.py#L351), [`Evidence.from_pairs`](../../../src/librsi/exchange/contracts.py#L277), [`_reduce`](../../../src/librsi/exchange/contributions.py#L44), [`Contribution.prepare`](../../../src/librsi/exchange/contributions.py#L123), [`Contribution._check`](../../../src/librsi/exchange/contributions.py#L176), [`Contribution.reconcile`](../../../src/librsi/exchange/contributions.py#L198), [`Catalog.shared`](../../../src/librsi/discovery/knowledge.py#L498)

**Assertions** — [`test_catalog_requires_explicit_context_consistent_grants_and_propagates_revocation`](../../../tests/test_exchange_bridge.py#L24), [`test_wire_roundtrip_typed_features_and_uncertain_results`](../../../tests/test_exchange_contracts.py#L23), [`test_grouped_estimates_are_local_directional_and_non_executable`](../../../tests/test_exchange_contracts.py#L93), [`test_exchange_batch_ancestry_and_expiries`](../../../tests/test_exchange_catalog.py#L42), [`test_public_catalog_prevents_unreviewed_read_and_self_approval`](../../../tests/test_exchange_registry.py#L66)

[Cited functions](graph.html#EX-1) · 0 on candidate · 0 on earlier wheels only · 5 in archives only · 0 unobserved

[Historical records](graph.html#EX-1) · 5 of 5 checks recorded · 0 with matching files

### EX-2

**covered** · Earlier register verified · Evidence class X

Mismatched contracts abstain. Conflicting, missing, outdated or underpowered studies and exact break-even cannot grant trial authority.

The earlier 0.3.0 HTTP example recorded a hold on contrary evidence. The assessor uses the lowest study bound and tests reject mismatched contracts, insufficient groups, missing replications, excess costs, latency and exact break-even. New wire checks reject measurements before submission and altered direct terms or expiry. A valid inherited study keeps its original age and restrictions across revisions.

**Implementation** — [`_mismatches`](../../../src/librsi/exchange/scoring.py#L133), [`interval`](../../../src/librsi/exchange/scoring.py#L115), [`assess`](../../../src/librsi/exchange/scoring.py#L169), [`Release.__post_init__`](../../../src/librsi/exchange/contracts.py#L434)

**Assertions** — [`test_only_compatible_conservative_cases_can_enter_an_explicit_trial`](../../../tests/test_exchange_contracts.py#L118), [`test_contrary_replications_and_repeated_local_evidence_cannot_be_outvoted`](../../../tests/test_exchange_contracts.py#L155), [`test_each_study_declares_the_source_of_the_measured_gain`](../../../tests/test_exchange_contracts.py#L211), [`test_exact_break_even_never_earns_positive_net_authority`](../../../tests/test_exchange_eligibility.py#L223), [`test_direct_replication_must_be_measured_after_submission`](../../../tests/test_audit_exchange.py#L231), [`test_metadata_revision_preserves_earlier_report_without_resetting_its_age`](../../../tests/test_audit_exchange.py#L250), [`test_attributed_direct_report_matches_origin_contract`](../../../tests/test_audit_exchange.py#L274), [`test_inherited_report_retains_original_distribution_scope`](../../../tests/test_audit_exchange.py#L286)

[Cited functions](graph.html#EX-2) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 4 unobserved

[Historical records](graph.html#EX-2) · 4 of 8 checks recorded · 0 with matching files

### EX-3

**covered** · Earlier register verified · Evidence class X

One head per publisher and name. Keep unfavorable reports across metadata revisions. Count sibling trials separately from outside groups. Verify the event chain and restore a snapshot.

The earlier 0.3.0 registry exercised publication and retraction. Tests check one concurrent head, hidden pending work, persistent adverse reports, separate sibling and outside counts and a restored event chain that detects edits. New checks prevent reuse of a publisher cohort after withdrawal, rejection or expiry. A legacy duplicate now appears as missing evidence in detail, batch and listing views. It blocks eligibility without erasing history.

**Implementation** — [`Access.submit`](../../../src/librsi/exchange/registry.py#L304), [`Access.review`](../../../src/librsi/exchange/registry.py#L371), [`Access.replicate`](../../../src/librsi/exchange/registry.py#L418), [`Access._expand`](../../../src/librsi/exchange/registry.py#L538), [`Access.browse`](../../../src/librsi/exchange/registry.py#L616), [`Database.verify_log`](../../../src/librsi/exchange/_database.py#L316), [`Database.backup`](../../../src/librsi/exchange/_database.py#L299)

**Assertions** — [`test_concurrent_publishers_and_reviewers_preserve_one_head`](../../../tests/test_exchange_registry.py#L184), [`test_unchanged_comparison_cannot_erase_unfavorable_reports`](../../../tests/test_exchange_registry.py#L210), [`test_private_siblings_share_results_without_claiming_independent_replication`](../../../tests/test_exchange_registry.py#L262), [`test_private_membership_rechecked_on_rotation_expiry_backup_and_restart`](../../../tests/test_exchange_registry.py#L16), [`test_public_catalog_prevents_unreviewed_read_and_self_approval`](../../../tests/test_exchange_registry.py#L66), [`test_report_origin_disagreement_withdrawal_and_duplicate_controls`](../../../tests/test_exchange_registry.py#L153), [`test_inactive_publisher_cohort_cannot_reappear_as_outside_evidence`](../../../tests/test_audit_exchange.py#L201), [`test_preexisting_duplicate_report_becomes_a_blocking_gap_on_read`](../../../tests/test_audit_exchange.py#L308)

[Cited functions](graph.html#EX-3) · 0 on candidate · 0 on earlier wheels only · 6 in archives only · 2 unobserved

[Historical records](graph.html#EX-3) · 6 of 8 checks recorded · 0 with matching files

### EX-4

**covered** · Earlier register verified · Evidence class X

Exercise HTTP and embedded clients on pinned audiences. Validate OpenAPI against actual responses. Keep the recipient profile local during ranking.

The earlier 0.3.0 packing example used embedded and loopback transports. Current tests refuse mismatched audience pins, compare HTTP and embedded results, inspect health and readiness, and limit ranking requests to family, page size and cursor. The new schema check validates actual package responses through review, assessment, retraction and withdrawal, including hidden and unavailable releases.

**Implementation** — [`create_app`](../../../src/librsi/exchange/api.py#L126), [`describe`](../../../src/librsi/exchange/_openapi.py#L61), [`Client.identity`](../../../src/librsi/exchange/client.py#L130), [`Client.get`](../../../src/librsi/exchange/client.py#L181), [`Client.evidence`](../../../src/librsi/exchange/client.py#L211), [`Access.evidence`](../../../src/librsi/exchange/registry.py#L519), [`shortlist`](../../../src/librsi/exchange/bridge.py#L83)

**Assertions** — [`test_client_pins_private_audience_for_review_and_version_changes`](../../../tests/test_exchange_http.py#L70), [`test_public_read_and_explicit_assessment_track_all_replications`](../../../tests/test_exchange_http.py#L130), [`test_request_boundaries_return_only_safe_explanations`](../../../tests/test_exchange_http.py#L194), [`test_openapi_documents_visibility_and_typed_contracts`](../../../tests/test_exchange_http.py#L243), [`test_schema_accepts_real_wire_inputs_and_documents_restrictions`](../../../tests/test_exchange_http.py#L386), [`test_batched_lookup_finds_older_applicable_results_without_sending_the_profile`](../../../tests/test_exchange_http.py#L349), [`test_live_package_responses_match_their_advertised_schema`](../../../tests/test_audit_exchange.py#L146)

[Cited functions](graph.html#EX-4) · 0 on candidate · 0 on earlier wheels only · 6 in archives only · 1 unobserved

[Historical records](graph.html#EX-4) · 6 of 7 checks recorded · 0 with matching files

### EX-5

**covered** · Earlier register verified · Evidence class X

A conflict, revocation or expired lease restores ordinary ordering. Replay identifies the approval. Prove the same evidence cannot enter independent trials or research twice.

The earlier 0.3.0 planner exercise records an approved change in first choice. The regression uses 256 groups and charges 512 evaluations once. Only a locally approved, funded peer can move ahead. Replay identifies the approval. Conflict, expiry, offline refresh or revocation removes permission. Session and research claims block reuse. A second handle can stop pending callbacks while the original prepayment remains charged. A standalone Recipient retains aggregate replay but cannot reserve or approve an Agent-owned trial. A source refresh that overlaps revocation or a local veto cannot supply approval. A repeated trial cannot recreate a missing grant. The host rejects reuse of disclosed commitment sets when reserving the panel, including named subsets and observations from prior screens under the same owner.

**Implementation** — [`Recipient.trial`](../../../src/librsi/exchange/bridge.py#L454), [`Recipient._dispatch_guard`](../../../src/librsi/exchange/bridge.py#L420), [`Recipient.approve`](../../../src/librsi/exchange/bridge.py#L634), [`Recipient.bind`](../../../src/librsi/exchange/bridge.py#L698), [`Recipient.revoke`](../../../src/librsi/exchange/bridge.py#L691), [`_research`](../../../src/librsi/discovery/decisions.py#L276), [`learn`](../../../src/librsi/discovery/decisions.py#L353), [`Journal._reserve_session`](../../../src/librsi/discovery/_journal.py#L236), [`Journal._overlaps`](../../../src/librsi/discovery/_journal.py#L222), [`Recipient._require_owner`](../../../src/librsi/exchange/bridge.py#L398), [`_StudyRecipient._require_owner`](../../../src/librsi/exchange/recipient/workflow.py#L219), [`Recipient.review`](../../../src/librsi/exchange/bridge.py#L608), [`_fresh_panel`](../../../src/librsi/exchange/bridge.py#L247), [`Recipient._require_unseen`](../../../src/librsi/exchange/bridge.py#L382)

**Assertions** — [`test_real_planner_uses_only_local_approved_funded_method_and_keeps_replay`](../../../tests/test_exchange_bridge.py#L192), [`test_trial_requires_prespecified_eligible_fresh_groups_and_honors_local_veto`](../../../tests/test_exchange_bridge.py#L247), [`test_failure_is_preserved_and_can_be_reported_without_authorizing_use`](../../../tests/test_exchange_bridge.py#L297), [`test_refresh_offline_and_revocation_preserve_history_but_drop_permission`](../../../tests/test_exchange_bridge.py#L321), [`test_exchange_and_session_panel_claims_are_reciprocal`](../../../tests/test_exchange_eligibility.py#L70), [`test_protected_exchange_panel_withholds_automatic_retraining`](../../../tests/test_exchange_lineage.py#L136), [`test_committed_revocation_stops_remaining_callbacks_across_handles`](../../../tests/test_exchange_live_revocation.py#L42), [`test_raw_trial_cannot_claim_a_screened_id_before_its_grant_or_upgrade_its_result`](../../../tests/test_audit_recipient_guard.py#L21), [`test_standalone_recipient_still_supports_digest_ids_and_revocation`](../../../tests/test_audit_recipient_guard.py#L108), [`test_review_sees_local_revocation_committed_during_registry_lookup`](../../../tests/test_exchange_live_revocation.py#L266), [`test_replay_does_not_recreate_missing_trial_authority`](../../../tests/test_exchange_live_revocation.py#L277), [`test_local_veto_arriving_during_registry_refresh_blocks_authority`](../../../tests/test_exchange_live_revocation.py#L295), [`test_standalone_recipient_checks_current_release_subsets_and_respects_owner_scope`](../../../tests/test_exchange_panel_cohorts.py#L162), [`test_earlier_screen_cannot_be_omitted_when_reserving_new_work`](../../../tests/test_exchange_panel_cohorts.py#L102)

[Cited functions](graph.html#EX-5) · 1 on candidate · 1 on earlier wheels only · 6 in archives only · 6 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 3 passed · 2 of 14 cited functions

[Installed cases](evidence/installed-b28c087.json) · b28c087 · 2 passed · 1 of 14 cited functions

[Historical records](graph.html#EX-5) · 6 of 14 checks recorded · 0 with matching files

### EX-6

**covered** · Earlier register verified · Evidence class X

Exercise mobile and desktop browsing and the contributor and curator paths against the installed package. Include visible counterexamples and downloadable release details.

The Chromium receipt belongs to the earlier 0.3.0 server bundle. Its browser script checks mobile navigation, search, family filters, version downloads against the API, fit changes after repricing, visible contrary studies and contributor and curator actions. Pytest checks the three served assets, sample counterexamples and package inclusion. A clean install of ecc6adf passed actual Chromium 156 checks at three viewports, including a 390-pixel phone layout, contributor and reviewer paths, contrary evidence, downloads and repricing. No page errors occurred.

**Implementation** — [`index.html`](../../../src/librsi/exchange/static/index.html), [`app.js`](../../../src/librsi/exchange/static/app.js), [`app.css`](../../../src/librsi/exchange/static/app.css), [`create_app`](../../../src/librsi/exchange/api.py#L126), [`verify`](../../../tests/exchange_browser.py#L79), [`browser`](../../../docs/implementation/audit/verify_exchange_runtime.py#L348), [`exchange-runtime-ecc6adf.json`](../../../docs/implementation/audit/evidence/exchange-runtime-ecc6adf.json)

**Assertions** — [`test_server_assets_and_sample_are_explicit`](../../../tests/test_exchange_operator.py#L73), [`test_only_reviewed_exchange_assets_ship`](../../../tests/test_exchange_release.py#L25), [`test_public_read_and_explicit_assessment_track_all_replications`](../../../tests/test_exchange_http.py#L130), [`test_restored_server_and_public_exercise_used_the_earlier_exchange_kit`](../../../tests/test_audit_exchange.py#L131)

[Cited functions](graph.html#EX-6) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 1 unobserved

[Historical records](graph.html#EX-6) · 3 of 4 checks recorded · 0 with matching files

### EX-7

**covered** · Earlier register verified · Evidence class X

Check documentation snippets, serve a private group and a public sample on loopback, check backup continuity and verify the unit syntax. Boot the bundle and recover a running backup with only the 14 locked web dependencies on Python 3.12, 3.13 and 3.14.

Operator tests create a private registry, issue and revoke a key, check redaction, verify the log and restore a snapshot. The archived 0.3.0 server f6d7013c4b5e records restored service on Python 3.12, 3.13 and 3.14 with 14 packages. The packaging script explicitly checks the original candidate wheel and source hashes. The ecc6adf wheel supplied a temporary service bundle with 14 pinned dependencies. Both guide examples ran. Three Python versions restored a live backup and verified access controls and assets. The service unit passed user-mode syntax checks. This did not deploy a daemon or measure production load.

**Implementation** — [`_run`](../../../src/librsi/exchange/__main__.py#L81), [`Database.backup`](../../../src/librsi/exchange/_database.py#L299), [`Database.verify_log`](../../../src/librsi/exchange/_database.py#L316), [`exchange-operations.md`](../../../docs/exchange-operations.md), [`librsi-exchange.service`](../../../deploy/exchange/librsi-exchange.service), [`check`](../../../docs/implementation/exchange/guide_check.py#L68), [`dependencies`](../../../docs/implementation/exchange/host.py#L35), [`package`](../../../docs/implementation/exchange/host.py#L83), [`Kit.run`](../../../docs/implementation/exchange/host_check.py#L90), [`prepare`](../../../docs/implementation/audit/verify_exchange_runtime.py#L74), [`guides`](../../../docs/implementation/audit/verify_exchange_runtime.py#L272), [`verify`](../../../docs/implementation/audit/verify_exchange_runtime.py#L401), [`exchange-runtime-ecc6adf.json`](../../../docs/implementation/audit/evidence/exchange-runtime-ecc6adf.json)

**Assertions** — [`test_operator_initialization_rotation_and_snapshot`](../../../tests/test_exchange_operator.py#L18), [`test_server_assets_and_sample_are_explicit`](../../../tests/test_exchange_operator.py#L73), [`test_private_membership_rechecked_on_rotation_expiry_backup_and_restart`](../../../tests/test_exchange_registry.py#L16), [`test_published_guides_link_only_to_shipped_files`](../../../tests/test_exchange_release.py#L97), [`test_restored_server_and_public_exercise_used_the_earlier_exchange_kit`](../../../tests/test_audit_exchange.py#L131)

[Cited functions](graph.html#EX-7) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 1 unobserved

[Historical records](graph.html#EX-7) · 4 of 5 checks recorded · 0 with matching files

### EX-8

**inconclusive** · Earlier register verified · Evidence class X

Match embedded and HTTP results, cross-check gains independently and compare identical rankings on two catalog sizes. Measure incremental value against a similarly funded local screen on stable and shifted packing and scheduling tasks. Separately compare a local reserve after a statistical hold with two alternative uses of the same allowance. Demonstrate a fresh recipient, restored standalone server and outside reports in public-read mode on loopback.

The packing test checks 512 shifted losses, disagreement and withdrawal. Prior 0.3.0 receipts show 2 and 20 batched requests for 24 and 240 releases. Recalculation from build f20b6b96f78c gives tied packing quality and a 22.36 percentage point scheduling loss after the shift. On mixed scheduling, build d7885dd84b28 tied local quality with a reserve costing 9.90 dollars more.

**Limit** — Six campaign pairs per setting and eight triples per load used generated tasks and simulated charges. The reserve improved on extra publisher data but its campaign interval spans zero. No incremental advantage over local screening or current installed transfer performance is established.

**Implementation** — [`demonstrate`](../../../examples/shared_learning.py#L427), [`compare_recommendations`](../../../examples/shared_learning.py#L235), [`shortlist`](../../../src/librsi/exchange/bridge.py#L83), [`Recipient.bind`](../../../src/librsi/exchange/bridge.py#L698), [`measure`](../../../tests/exchange_performance.py#L148), [`score`](../../../docs/implementation/exchange/packing_check.py#L29), [`pilot`](../../../docs/implementation/exchange/followup.py#L334), [`reserve_study`](../../../docs/implementation/exchange/followup.py#L364), [`selection`](../../../docs/implementation/exchange/reconcile.py#L288), [`validate`](../../../docs/implementation/exchange/public_check.py#L246)

**Assertions** — [`test_packing_uses_exact_scores_and_honors_the_counterexample`](../../../tests/test_exchange_example.py#L12), [`test_refresh_offline_and_revocation_preserve_history_but_drop_permission`](../../../tests/test_exchange_bridge.py#L321), [`test_batched_lookup_finds_older_applicable_results_without_sending_the_profile`](../../../tests/test_exchange_http.py#L349), [`test_earlier_exchange_pilots_keep_losses_and_the_cost_of_local_screening`](../../../tests/test_audit_exchange.py#L114), [`test_restored_server_and_public_exercise_used_the_earlier_exchange_kit`](../../../tests/test_audit_exchange.py#L131)

[Cited functions](graph.html#EX-8) · 0 on candidate · 0 on earlier wheels only · 3 in archives only · 2 unobserved

[Historical records](graph.html#EX-8) · 3 of 5 checks recorded · 0 with matching files

### REV-4

**partial** · Earlier register verified · Evidence class X

Recheck the predecessor, recompute coverage from all modules, compare repeated builds, run installed examples and account for all tracked checks.

The archived 0.3.0 final wheel 64a55c850e7a belongs to inventory f61c5c20468e. Checks match both recorded builds at each stage and retain the two original failures. The combined 2,226 cases include focused corrective runs and eight new controls. The archived coverage calculation replaces counts for the two corrected modules. Source tests verify the license, exports, locked dependencies and static assets. 22ee979 matches the two normalized builds, four wheels and fresh installed workflows. On eabcdef two source exports yielded the same normalized distribution and all four wheel builds agreed. The imported calibration helper was missing from the first isolated collection. Adding the helper alone allowed all 38 selected cases to run and pass. The first consumer build passed 35 of 37 cases. Both timing-dependent assumptions were corrected while keeping all 945 build inputs identical. All 38 cases then passed from 2eea04e. The earlier pilot was readable but authorized no calls. On b28c087 the 37 runtime cases and 13 lifecycle cases passed in separate isolated selections. Clean installs on three Python versions kept the application and direct-control decisions.

**Limit** — The current broad regression and coverage gates remain unexecuted. Only selected cases and application examples ran on this wheel.

**Implementation** — [`verify_dist`](../../../docs/implementation/exchange/verify.py#L59), [`summarize`](../../../docs/implementation/exchange/verify.py#L331), [`full`](../../../docs/implementation/exchange/reconcile.py#L520), [`installed`](../../../docs/implementation/exchange/reconcile.py#L324), [`add_passes`](../../../docs/implementation/exchange/followup.py#L112), [`coverage`](../../../docs/implementation/exchange/followup.py#L203), [`audit_distributions`](../../../tests/block26_release_audit.py#L659), [`installed_files`](../../../tools/check_install.py#L30), [`validate`](../../../docs/implementation/audit/installed_candidate.py#L233), [`validate`](../../../docs/implementation/audit/review_upgrade.py#L113), [`build-readiness.md`](../../../docs/implementation/audit/build-readiness.md), [`run`](../../../docs/implementation/audit/pilot_upgrade.py#L173), [`validate`](../../../docs/implementation/audit/wheel_checks.py#L63), [`build-activation.md`](../../../docs/implementation/audit/build-activation.md)

**Assertions** — [`test_only_reviewed_exchange_assets_ship`](../../../tests/test_exchange_release.py#L25), [`test_verified_inputs_and_original_coverage_are_immutable`](../../../tests/test_exchange_release.py#L53), [`test_source_tree_metadata_exports_and_license_gate_are_exact`](../../../tests/test_block26_release_gate.py#L40), [`test_source_distribution_requires_the_exact_reviewed_lock`](../../../tests/test_block26_release_gate.py#L138), [`test_earlier_exchange_corrections_and_timings_keep_distinct_builds`](../../../tests/test_audit_exchange.py#L86), [`test_installed_qualification_preserves_refusals_bills_and_artifacts`](../../../tests/test_audit_installed_candidate.py#L17), [`test_first_build_rejects_mixed_or_partial_installed_results`](../../../tests/test_audit_installed_candidate.py#L51), [`test_installed_upgrade_keeps_prior_receipts_and_accounting`](../../../tests/test_audit_upgrade.py#L8), [`test_missing_fixture_correction_cannot_change_the_selection`](../../../tests/test_audit_upgrade.py#L44), [`test_new_attempt_retains_all_cases_and_prices_both_stopping_decisions`](../../../tests/test_audit_consumers.py#L27), [`test_legacy_receipt_replayed_with_no_authority_on_either_installation`](../../../tests/test_audit_consumers.py#L60), [`test_installed_host_examples_use_the_reviewed_inputs_and_keep_the_incumbent`](../../../tests/test_audit_consumers.py#L96)

[Cited functions](graph.html#REV-4) · 0 on candidate · 0 on earlier wheels only · 4 in archives only · 8 unobserved

[Historical records](graph.html#REV-4) · 4 of 12 checks recorded · 0 with matching files

## Transfer · Follow-up

### T-01

**covered** · Earlier register checked · Evidence class T

Pin source identity, revision, input meanings and units. Reject cycles, arbitrary instructions, unbounded graphs and inconsistent types before evaluation.

The graph digest binds the optional package and version, typed inputs and claim set. Each fact carries its definition, unit and revision. The type checker orders the graph and rejects cycles, conflicting names, undeclared operands and incompatible units. Boundary tests also reject arbitrary operations and oversized documents. A local graph has no publisher identity until it is bound to a release.

**Implementation** — [`compile_graph`](../../../src/librsi/exchange/portable/_language.py#L129), [`Knowledge.__post_init__`](../../../src/librsi/exchange/portable/_records.py#L115), [`Input.__post_init__`](../../../src/librsi/exchange/portable/_records.py#L47), [`Fact.__post_init__`](../../../src/librsi/exchange/portable/_records.py#L77), [`_records.py`](../../../src/librsi/exchange/portable/_records.py)

**Assertions** — [`test_wire_language_rejects_open_ended_or_ill_typed_constructs`](../../../tests/test_exchange_portable.py#L282), [`test_bounds_on_documents_typed_nodes_and_unit_complexity`](../../../tests/test_exchange_portable.py#L287)

[Cited functions](graph.html#T-01) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#T-01) · 0 of 2 checks recorded · 0 with matching files

### T-02

**covered** · Earlier register checked · Evidence class T

Resolve scoped assumptions, exceptions, requirements and effects. Distinguish a concrete failure from a missing premise, an expired source or a forecast.

An observed guard failure suppresses out-of-scope values. A missing premise remains unresolved and an expired fact goes stale. The same graph produces a 20,000 ms forecast in one setting and a negative 3,200 ms forecast with a concrete failing witness in another. Derivation cannot establish the truth of the supplied facts.

**Implementation** — [`_input`](../../../src/librsi/exchange/portable/_engine.py#L51), [`_findings`](../../../src/librsi/exchange/portable/_engine.py#L114), [`_verdict`](../../../src/librsi/exchange/portable/_engine.py#L104)

**Assertions** — [`test_missing_semantics_do_not_become_favorable_evidence`](../../../tests/test_exchange_portable.py#L108), [`test_guard_failures_and_exceptions_are_scoped`](../../../tests/test_exchange_portable.py#L120), [`test_two_domains_share_the_rule_and_produce_different_witnesses`](../../../tests/test_exchange_portable.py#L41)

[Cited functions](graph.html#T-02) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 2 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#T-02) · 0 of 3 checks recorded · 0 with matching files

### T-03

**covered** · Earlier register checked · Evidence class T

Bind the graph, observations and current evidence. Invalidate only affected terms. Detect edits, expiry and arithmetic overflow even when using cached values.

Per-node identities include parent bindings. Changing one fact invalidates exactly its dependents. Changing a guard can invalidate findings even when all arithmetic terms are reused. The clock, contradictory replications and edited receipts invalidate replay. A warmed overflow remains unresolved.

**Implementation** — [`Evaluator.evaluate`](../../../src/librsi/exchange/portable/_engine.py#L180), [`_compute`](../../../src/librsi/exchange/portable/_engine.py#L83), [`replay`](../../../src/librsi/exchange/portable/_engine.py#L238)

**Assertions** — [`test_immutable_round_trip_and_canonical_replay_resist_edits`](../../../tests/test_exchange_portable.py#L73), [`test_only_changed_dependencies_are_invalidated_and_expiry_is_a_dependency`](../../../tests/test_exchange_portable.py#L138), [`test_integer_overflow_is_unresolved_even_with_a_warm_cache`](../../../tests/test_exchange_portable.py#L178), [`test_release_anchor_includes_current_evidence_and_adverse_observations`](../../../tests/test_exchange_portable.py#L218)

[Cited functions](graph.html#T-03) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 3 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#T-03) · 0 of 4 checks recorded · 0 with matching files

### T-04

**covered** · Earlier register checked · Evidence class T

Enumerate feasible correct counts for five base panels. Check ten controlled edits including definitions, revision, units, forecast, disputed and missing premises, expiry and an unrelated change.

Direct enumeration of feasible subgroup counts independently checks the minimum and guarantee for all five panels. Ten controlled edits assert the expected floor, verdict, forecast flag and whether the original receipt can be reused. These examples cover a single count relationship. A generated eight-input graph now checks every base fact before projecting the registered features. The projection cannot be edited or selectively padded. Valid earlier records retain their commitments.

**Implementation** — [`evaluate`](../../../src/librsi/exchange/portable/_engine.py#L227), [`replay`](../../../src/librsi/exchange/portable/_engine.py#L238), [`subgroup.json`](../../../docs/implementation/transfer/fixtures/subgroup.json), [`panels.json`](../../../docs/implementation/transfer/fixtures/panels.json), [`contexts.json`](../../../docs/implementation/transfer/fixtures/contexts.json), [`Family.outcome_facts`](../../../src/librsi/exchange/field/_records.py#L105), [`_case`](../../../src/librsi/exchange/field/_analysis.py#L178)

**Assertions** — [`test_conditional_guarantee_against_independent_enumeration`](../../../tests/test_exchange_transfer_contract.py#L14), [`test_frozen_revision_vectors_and_selective_replay`](../../../tests/test_exchange_transfer_contract.py#L56), [`test_subgroup_translation_matches_enumeration_for_each_recipient`](../../../tests/test_audit_compatibility.py#L102), [`test_full_base_screen_frozen_feature_projection_and_replay`](../../../tests/test_field_graph.py#L99), [`test_projected_inputs_cannot_be_rebound_dropped_or_partially_padded`](../../../tests/test_field_graph.py#L152), [`test_portable_input_limit_does_not_expand_the_search_or_outcome`](../../../tests/test_field_graph.py#L181), [`test_legacy_study_with_all_base_facts_in_outcome_keeps_its_pins`](../../../tests/test_field_graph.py#L202)

[Cited functions](graph.html#T-04) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 6 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 7 cited functions

[Historical records](graph.html#T-04) · 0 of 7 checks recorded · 0 with matching files

### T-05

**covered** · Earlier register checked · Evidence class T

Keep original release compatibility, require the publisher and an authorized reviewer, bind each version and restrict private reads. Withdrawal disables later retrieval.

Publishing requires disclosure by the package publisher and approval by a curator. Public registries also exclude curators in the publisher’s organization. Concurrent submissions and conflicting reviews have one winner, prior package reads stay byte-compatible and restored stores keep the current graph. Withdrawal blocks new reads. Prior downloads still require recipient refresh.

**Implementation** — [`Access.knowledge`](../../../src/librsi/exchange/registry.py#L241), [`Access.submit_knowledge`](../../../src/librsi/exchange/registry.py#L264), [`Access.review_knowledge`](../../../src/librsi/exchange/registry.py#L276), [`submit`](../../../src/librsi/exchange/portable/_catalog.py#L94), [`review`](../../../src/librsi/exchange/portable/_catalog.py#L121), [`withdraw`](../../../src/librsi/exchange/portable/_catalog.py#L152)

**Assertions** — [`test_pending_ownership_independent_review_and_visibility`](../../../tests/test_exchange_portable_registry.py#L32), [`test_immutable_versions_review_rejection_and_backup`](../../../tests/test_exchange_portable_registry.py#L99), [`test_live_parent_is_mandatory_even_after_a_successful_download`](../../../tests/test_exchange_portable_registry.py#L153), [`test_competing_submissions_and_conflicting_reviews_have_one_winner`](../../../tests/test_exchange_portable_registry.py#L302), [`test_sample_registry_and_corrupted_storage_fail_closed`](../../../tests/test_exchange_portable_registry.py#L180)

[Cited functions](graph.html#T-05) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 4 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 5 cited functions

[Historical records](graph.html#T-05) · 0 of 5 checks recorded · 0 with matching files

### T-06

**covered** · Earlier register checked · Evidence class T

Read and compare published snapshots through both embedded access and HTTP. Refuse changed audiences, unexpected fields and inconsistent responses.

A loopback client sees the same reviewed snapshot as an embedded reader. A separate check presents a genuine snapshot under a different audience pin and adds unrecognized flags at four levels. All are refused before any local evaluation. Credentials and the trusted origin are host responsibilities.

**Implementation** — [`Client.knowledge`](../../../src/librsi/exchange/client.py#L187), [`Publication.__post_init__`](../../../src/librsi/exchange/portable/_records.py#L170), [`Access.knowledge`](../../../src/librsi/exchange/registry.py#L241), [`create_app`](../../../src/librsi/exchange/api.py#L126)

**Assertions** — [`test_real_http_client_and_registry_share_the_same_snapshots`](../../../tests/test_exchange_portable_registry.py#L203), [`test_closed_http_and_openapi_boundaries`](../../../tests/test_exchange_portable_registry.py#L231), [`test_client_rejects_inconsistent_responses_before_evaluation`](../../../tests/test_exchange_portable_registry.py#L267), [`test_crossed_audience_and_added_flags_fail_before_local_use`](../../../tests/test_audit_transfer.py#L12)

[Cited functions](graph.html#T-06) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 3 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 4 cited functions

[Historical records](graph.html#T-06) · 0 of 4 checks recorded · 0 with matching files

### T-07

**covered** · Earlier register checked · Evidence class T

Compare the incumbent and independent local choices, including the costs of failure, setup, fallback and monitoring. Reserve capacity before a two-stage comparison. Preserve local evidence when repeated trials are barred.

The unchanged baseline stays available. Expected value includes failure fallback, trial, setup and reserved maintenance. The tests change an access cost by seven units, verify a reserve of sixteen, and refuse a budget one cent below the required outlay. A concurrent request cannot claim a reserved second screen. Earlier local evidence survives without authorizing another attempt. Observed subset means must fit the signed, equally weighted parent comparison, allowing for numerical roundoff and the maximum plausible contribution of undisclosed groups.

**Implementation** — [`_local`](../../../src/librsi/exchange/recipient/choices.py#L317), [`_shared`](../../../src/librsi/exchange/recipient/choices.py#L369), [`_compare`](../../../src/librsi/exchange/recipient/choices.py#L524), [`Schedule.check`](../../../src/librsi/exchange/recipient/schedule.py#L41), [`Agent.screen`](../../../src/librsi/exchange/recipient/workflow.py#L329), [`_check_partition`](../../../src/librsi/exchange/recipient/choices.py#L136)

**Assertions** — [`test_an_independent_local_choice_sets_the_hurdle_and_failure_fallback`](../../../tests/test_exchange_recipient.py#L62), [`test_every_hold_is_visible_and_no_graph_overrides_v1`](../../../tests/test_exchange_recipient.py#L109), [`test_followup_survives_restart_and_only_accepts_the_planned_slate`](../../../tests/test_exchange_schedule.py#L24), [`test_prescreen_needs_both_slots_and_cannot_rebind_an_existing_study`](../../../tests/test_exchange_schedule.py#L50), [`test_concurrent_request_cannot_steal_a_followup`](../../../tests/test_exchange_schedule.py#L63), [`test_prior_trial_remains_a_local_alternative_but_never_another_trial`](../../../tests/test_exchange_recipient_comparison.py#L199), [`test_complete_local_partition_must_reproduce_weighted_signed_means`](../../../tests/test_exchange_alternative_strata.py#L36), [`test_unreported_groups_must_be_able_to_supply_the_missing_metric_gain`](../../../tests/test_exchange_alternative_strata.py#L67), [`test_separately_reduced_means_survive_cancellation_and_unequal_sizes`](../../../tests/test_exchange_alternative_strata.py#L93)

[Cited functions](graph.html#T-07) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 8 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 9 cited functions

[Historical records](graph.html#T-07) · 0 of 9 checks recorded · 0 with matching files

### T-08

**covered** · Earlier register checked · Evidence class T

Require a current grant and a fresh, paired panel. Require the conservative incremental value to clear the upper bound for each feasible local comparator. Preserve charges and reject reused or altered evidence.

The grant binds the selected comparison, action, panel and expiry. Freshness checks include external and previously observed groups. A shared result of about 0.30 cannot outrank a local 0.375 merely because local uncertainty is larger. Revocation prevents new dispatch and retains prepaid usage. In-flight host calls need cooperative cancellation. An Agent screen reserves its trial identity before charging. Lost trial authority stops monitoring before prepayment. A cancellation during the last source read or a pending monitor during a renewal blocks new authority. Historical evidence alone is insufficient. Restarted trials check prior screen digests for local strata and unselected replications. The check happens at reservation time, leaving completed replay unchanged. A host cannot use one identical cohort for two disjoint local protections or omit recorded failures from the parent comparison. The host may reconstruct missing exclusion commitments from the original profile, alternatives and release snapshots. A supplement cannot renew authority or alter earlier study results. The authorization check precedes the host fact callback. An invalid request cannot trigger a refresh or invalidate another use. A separate authorized screen can retire prior advice when two stable source identities bracket confirmed registry changes. A timeout, changed membership or simultaneous newer approval does not invalidate another lease. An exact replay checks the original authorized request before fetching and at commit. A different slate, transient failure or an intervening renewal cannot cancel another decision.

**Implementation** — [`Agent._open`](../../../src/librsi/exchange/recipient/workflow.py#L553), [`Agent.trial`](../../../src/librsi/exchange/recipient/workflow.py#L662), [`_contrast`](../../../src/librsi/exchange/recipient/impact.py#L120), [`_best_ceiling`](../../../src/librsi/exchange/recipient/choices.py#L306), [`Recipient._dispatch_guard`](../../../src/librsi/exchange/bridge.py#L420), [`Recipient._require_owner`](../../../src/librsi/exchange/bridge.py#L398), [`_StudyRecipient._require_owner`](../../../src/librsi/exchange/recipient/workflow.py#L219), [`Agent._finish`](../../../src/librsi/exchange/recipient/workflow.py#L709), [`Recipient.approve`](../../../src/librsi/exchange/bridge.py#L634), [`Recipient.review`](../../../src/librsi/exchange/bridge.py#L608), [`_cohorts`](../../../src/librsi/exchange/recipient/workflow.py#L148), [`Agent.screen`](../../../src/librsi/exchange/recipient/workflow.py#L329), [`Agent.attach_cohorts`](../../../src/librsi/exchange/recipient/workflow.py#L526), [`check_archive`](../../../src/librsi/exchange/recipient/_archive.py#L17), [`verify_supplement`](../../../src/librsi/exchange/recipient/_archive.py#L68), [`fetch`](../../../src/librsi/exchange/recipient/_corrections.py#L126), [`Agent._reconcile`](../../../src/librsi/exchange/recipient/workflow.py#L467), [`Agent._issued`](../../../src/librsi/exchange/recipient/workflow.py#L462)

**Assertions** — [`test_prespecification_and_grants_are_independent_and_cannot_be_rebound`](../../../tests/test_exchange_recipient.py#L290), [`test_changed_report_snapshot_blocks_before_billing`](../../../tests/test_exchange_recipient.py#L335), [`test_expiry_and_interruption_consume_actual_exposures_without_retries`](../../../tests/test_exchange_recipient.py#L365), [`test_a_local_comparison_cannot_be_reused_or_outlive_its_evidence`](../../../tests/test_exchange_recipient.py#L441), [`test_standard_error_cannot_turn_a_local_loss_into_an_improvement`](../../../tests/test_exchange_recipient_comparison.py#L107), [`test_committed_revocation_stops_remaining_callbacks_across_handles`](../../../tests/test_exchange_live_revocation.py#L42), [`test_revoke_before_trial_prevents_prepayment_and_readback`](../../../tests/test_exchange_live_revocation.py#L28), [`test_raw_trial_cannot_claim_a_screened_id_before_its_grant_or_upgrade_its_result`](../../../tests/test_audit_recipient_guard.py#L21), [`test_missing_original_grant_blocks_both_lease_paths`](../../../tests/test_audit_recipient_guard.py#L89), [`test_cancellation_during_final_refresh_cannot_authorize_advice`](../../../tests/test_exchange_live_revocation.py#L180), [`test_replay_does_not_recreate_missing_trial_authority`](../../../tests/test_exchange_live_revocation.py#L277), [`test_pending_monitor_blocks_an_in_flight_advice_renewal`](../../../tests/test_exchange_live_revocation.py#L325), [`test_restart_cannot_reuse_a_losing_options_subset_or_replication`](../../../tests/test_exchange_panel_cohorts.py#L53), [`test_earlier_screen_cannot_be_omitted_when_reserving_new_work`](../../../tests/test_exchange_panel_cohorts.py#L102), [`test_disclosing_a_trial_later_does_not_change_its_completed_replay`](../../../tests/test_exchange_panel_cohorts.py#L117), [`test_new_disclosure_during_registry_refresh_precedes_the_final_reservation`](../../../tests/test_exchange_panel_cohorts.py#L128), [`test_older_mixed_screen_preserves_audit_but_cannot_establish_freshness`](../../../tests/test_exchange_panel_cohorts.py#L190), [`test_repeating_a_successful_local_subset_cannot_clear_two_protections`](../../../tests/test_exchange_alternative_strata.py#L24), [`test_failure_and_breach_counts_must_fit_inside_the_remaining_attempts`](../../../tests/test_exchange_alternative_strata.py#L80), [`test_archives_only_exclude_previous_panels_and_never_reactivate_the_old_study`](../../../tests/test_exchange_cohort_archive.py#L54), [`test_missing_revised_or_duplicated_inputs_cannot_reseal_history`](../../../tests/test_exchange_cohort_archive.py#L109), [`test_supplements_cannot_cross_owner_boundaries_or_renew_withdrawn_authority`](../../../tests/test_exchange_cohort_archive.py#L131), [`test_inconsistent_supplement_fails_closed_before_dispatch`](../../../tests/test_exchange_cohort_archive.py#L165), [`test_rejected_authority_cannot_read_context_or_invalidate_a_lease`](../../../tests/test_exchange_lease_refresh.py#L112), [`test_confirmed_change_stops_older_leases_without_rewriting_the_trial`](../../../tests/test_exchange_screen_updates.py#L41), [`test_an_ambiguous_read_does_not_cancel_separate_authority`](../../../tests/test_exchange_screen_updates.py#L106), [`test_correction_is_scoped_to_exact_package_and_owner`](../../../tests/test_exchange_screen_updates.py#L154), [`test_reply_cannot_retroactively_cancel_a_new_approval`](../../../tests/test_exchange_screen_updates.py#L181), [`test_identity_and_public_lookups_do_not_reveal_earlier_local_approval`](../../../tests/test_exchange_screen_updates.py#L228), [`test_conflicting_input_and_retired_request_have_no_refresh_authority`](../../../tests/test_exchange_screen_replay.py#L84), [`test_unconfirmed_changes_cannot_use_replay_to_cancel_active_advice`](../../../tests/test_exchange_screen_replay.py#L107), [`test_replaying_another_screen_has_no_power_over_a_separate_study`](../../../tests/test_exchange_screen_replay.py#L141), [`test_new_lease_during_read_cannot_be_cancelled_by_older_replay`](../../../tests/test_exchange_screen_replay.py#L194), [`test_approval_must_remain_active_throughout_the_read`](../../../tests/test_exchange_screen_replay.py#L239)

[Cited functions](graph.html#T-08) · 2 on candidate · 2 on earlier wheels only · 0 in archives only · 30 unobserved

[Installed cases](evidence/focused-267148e.json) · 267148e · 3 passed · 2 of 34 cited functions

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 34 cited functions

[Installed cases](evidence/installed-b28c087.json) · b28c087 · 3 passed · 2 of 34 cited functions

[Historical records](graph.html#T-08) · 0 of 34 checks recorded · 0 with matching files

### T-09

**covered** · Earlier register checked · Evidence class T

Record forecasts, measured changes and protected strata separately. Withdraw advice on adverse drift, missing authorization, canceled monitoring or lost publication.

The recipient keeps a 0.12 forecast separate from the measured 0.76 gain, checks protected strata and withdraws even with a positive aggregate when urgent cases regress. A cancelled or unpaid follow-up cannot silently renew advice. The live lease consults local state at dispatch. Loss of a remote publication takes effect on refresh or lease expiry. A fresh standalone handle cannot renew an agent lease after a monitor stops, a pin is withdrawn or the advice grant expires. A monitor cannot extend a shorter advice approval or replay a withdrawn decision. Withdrawal at the last observation still retains its cost. A later monitoring panel cannot reintroduce a disclosed study under a stratum name. A local alternative reusing a recognized trial or monitor cannot silently change that measured aggregate or its recorded subset. Original records remain readable where subset membership cannot be recovered. An authorized refresh that fails now invalidates earlier leases across reopen, including on operational errors or cancellation. A later successful binding grants a new handle only. Corrections commit with a new screen and leave trial records intact. A graph withdrawal affects registration-dependent advice while independent local pins survive if the parent release remains current. A confirmed correction now stops affected advice even when the API rejects a conflicting replay. The original screen survives and the audit records one receipt across restarts until rebind.

**Implementation** — [`summarize`](../../../src/librsi/exchange/recipient/impact.py#L146), [`Pairs.results`](../../../src/librsi/exchange/recipient/impact.py#L97), [`Agent.monitor`](../../../src/librsi/exchange/recipient/workflow.py#L884), [`Agent.bind`](../../../src/librsi/exchange/recipient/workflow.py#L815), [`Agent.revoke`](../../../src/librsi/exchange/recipient/workflow.py#L978), [`Recipient._require_owner`](../../../src/librsi/exchange/bridge.py#L398), [`_StudyRecipient._require_owner`](../../../src/librsi/exchange/recipient/workflow.py#L219), [`Agent._finish`](../../../src/librsi/exchange/recipient/workflow.py#L709), [`_reuse_reason`](../../../src/librsi/exchange/recipient/workflow.py#L160), [`_Refresh.guard`](../../../src/librsi/exchange/recipient/workflow.py#L90), [`_Pinned.get`](../../../src/librsi/exchange/recipient/workflow.py#L109), [`Snapshot.change`](../../../src/librsi/exchange/recipient/_corrections.py#L58), [`Snapshot.replay`](../../../src/librsi/exchange/recipient/_corrections.py#L80)

**Assertions** — [`test_advice_tracks_projected_vs_observed_effect_and_falls_back_on_rare_harm`](../../../tests/test_exchange_recipient.py#L234), [`test_package_and_knowledge_must_still_be_available_on_renewal`](../../../tests/test_exchange_recipient.py#L324), [`test_cancelled_monitor_suspends_live_leases_and_cannot_be_reopened`](../../../tests/test_exchange_recipient.py#L387), [`test_failures_and_breaches_remain_visible_without_complete_effect_estimates`](../../../tests/test_exchange_recipient.py#L345), [`test_nonoverlapping_adverse_drift_withdraws_even_a_positive_effect`](../../../tests/test_exchange_recipient.py#L473), [`test_monitor_must_still_beat_the_local_upper_bound`](../../../tests/test_exchange_recipient_comparison.py#L149), [`test_legacy_eligibility_label_is_insufficient_for_a_new_lease`](../../../tests/test_exchange_recipient_comparison.py#L169), [`test_stop_in_second_arm_never_calls_reducer_or_commits_incomplete_data`](../../../tests/test_exchange_live_revocation.py#L112), [`test_direct_rebinding_cannot_restore_a_suspended_agent_route`](../../../tests/test_audit_recipient_guard.py#L49), [`test_missing_original_grant_blocks_both_lease_paths`](../../../tests/test_audit_recipient_guard.py#L89), [`test_monitor_cannot_outlive_earlier_advice_approval_at_refresh`](../../../tests/test_exchange_live_revocation.py#L225), [`test_monitor_replay_checks_withdrawal_after_refresh`](../../../tests/test_exchange_live_revocation.py#L249), [`test_withdrawal_on_final_observation_retains_costs_and_vetoes_transfer`](../../../tests/test_exchange_live_revocation.py#L355), [`test_relabeling_a_screened_panel_as_one_monitor_stratum_does_not_restore_freshness`](../../../tests/test_exchange_panel_cohorts.py#L83), [`test_standalone_recipient_checks_current_release_subsets_and_respects_owner_scope`](../../../tests/test_exchange_panel_cohorts.py#L162), [`test_earlier_trial_stratum_cannot_be_rewritten_after_a_change_of_policy`](../../../tests/test_exchange_prior_observations.py#L47), [`test_retained_monitor_can_supply_truthful_evidence_without_allowing_relabeling`](../../../tests/test_exchange_prior_observations.py#L80), [`test_old_impact_preserves_original_record_without_certifying_missing_provenance`](../../../tests/test_exchange_prior_observations.py#L102), [`test_registry_failure_disables_older_leases_until_a_successful_new_bind`](../../../tests/test_exchange_lease_refresh.py#L35), [`test_local_refresh_failure_disables_the_lease_even_after_facts_recover`](../../../tests/test_exchange_lease_refresh.py#L77), [`test_database_failure_at_final_monitor_read_preserves_the_charged_result`](../../../tests/test_exchange_lease_refresh.py#L128), [`test_confirmed_change_stops_older_leases_without_rewriting_the_trial`](../../../tests/test_exchange_screen_updates.py#L41), [`test_a_missing_registered_graph_does_not_end_an_independent_local_graph_lease`](../../../tests/test_exchange_screen_updates.py#L78), [`test_older_screen_requires_exact_candidate_to_establish_registration`](../../../tests/test_exchange_screen_updates.py#L205), [`test_screen_and_invalidation_commit_together`](../../../tests/test_exchange_screen_updates.py#L255), [`test_a_rejected_exact_replay_records_one_correction_across_restarts`](../../../tests/test_exchange_screen_replay.py#L44), [`test_local_graph_remains_independent_on_exact_replay`](../../../tests/test_exchange_screen_replay.py#L153), [`test_an_identical_failure_after_an_actual_rebind_stops_only_the_new_lease`](../../../tests/test_exchange_screen_replay.py#L164)

[Cited functions](graph.html#T-09) · 0 on candidate · 4 on earlier wheels only · 0 in archives only · 24 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 28 cited functions

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 3 passed · 3 of 28 cited functions

[Historical records](graph.html#T-09) · 0 of 28 checks recorded · 0 with matching files

### T-10

**covered** · Earlier register measured · Evidence class T

Learn a bounded rule from signed advantage over local alternatives across independent families. Preserve adverse cases, compare against simpler rules and abstain without held-out support.

A bounded split is chosen on the training roster from signed gains after costs and the best feasible local choice. Each context and screening decision contributes to the comparison. Disjoint lineage is checked. A replacement feature cannot rescue a failed validation. In a generated lookup, the rule accepts 32 queries, rejects one and abstains at 16. Probe counts do not measure runtime.

**Implementation** — [`Outcome.increment`](../../../src/librsi/exchange/conditions/_records.py#L190), [`_phase`](../../../src/librsi/exchange/conditions/_fit.py#L214), [`_split`](../../../src/librsi/exchange/conditions/_fit.py#L148), [`Fit.validate`](../../../src/librsi/exchange/conditions/_fit.py#L290), [`Report.compile`](../../../src/librsi/exchange/conditions/_fit.py#L345), [`learn_transfer_conditions.py`](../../../examples/learn_transfer_conditions.py), [`exchange-conditions.md`](../../../docs/exchange-conditions.md)

**Assertions** — [`test_controlled_measurement_learns_the_crossover_and_abstains_between_observations`](../../../tests/test_exchange_conditions.py#L92), [`test_no_search_on_holdout_even_when_another_feature_would_fit`](../../../tests/test_exchange_conditions.py#L146), [`test_compilation_cannot_erase_preexisting_gates_or_change_contracts`](../../../tests/test_exchange_conditions.py#L349), [`test_policy_comparison_charges_every_screen_and_declines_profitable_blanket_use`](../../../tests/test_exchange_conditions.py#L405), [`test_recipient_binding_requires_observed_net_values_on_a_common_panel`](../../../tests/test_exchange_conditions.py#L266), [`test_lineage_prespecified_rosters_and_outcome_bounds`](../../../tests/test_exchange_conditions.py#L166), [`test_sparse_unsupported_or_shifted_contexts_do_not_transfer`](../../../tests/test_exchange_conditions.py#L188), [`test_missing_comparators_and_failures_cannot_be_dropped_or_count_as_wins`](../../../tests/test_exchange_conditions.py#L231)

[Cited functions](graph.html#T-10) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 7 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 8 cited functions

[Historical records](graph.html#T-10) · 0 of 8 checks recorded · 0 with matching files

### T-11

**covered** · Earlier register measured · Evidence class T

Freeze decisions and compare conditional transfer, blanket reuse and local selection under the same ceiling. Count errors, abstentions, fallback and costs using fresh groups.

The installed primary example commits all decisions before opening 512 fresh tickets per project. All seven blanket trials and four context trials held. The same final choices cost an extra 26.88 and 15.36 simulated units respectively. The larger exploratory study admitted a harmful shift. The local arm has no independent route to the shared method.

**Implementation** — [`run`](../../../examples/recipient_study.py#L272), [`benchmark`](../../../examples/recipient_study.py#L419), [`consumer-8dea86f.json`](../../../docs/implementation/audit/evidence/consumer-8dea86f.json), [`recipient_study.py`](../../../examples/recipient_study.py), [`recipient-benchmark.md`](../../../docs/recipient-benchmark.md)

**Assertions** — [`test_benchmark_charges_a_failed_trial_and_detects_hidden_shift`](../../../tests/test_exchange_recipient.py#L411), [`test_seven_recipient_projects_keep_the_equal_ceilings_and_failed_trial_costs`](../../../tests/test_audit_transfer.py#L45)

[Cited functions](graph.html#T-11) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#T-11) · 0 of 2 checks recorded · 0 with matching files

### T-16

**covered** · Earlier register checked · Evidence class T

Evaluate ordered typed claims with independent observation commitments. Preserve version, scale, conflict precedence, explicit failures and bounded expansion in a canonical result. Keep raw observations in the local trace.

The scoped reader checks node order, typed measures, declared scale, bounded expansion and the caller’s namespace. Conflicting observations outrank exclusion and missing inputs. The tests independently reconstruct normalized identities and reject Boolean and numeric substitutions. Raw observations remain in the local trace. The 33 additional cases cover a finite contract.

**Implementation** — [`_graph`](../../../src/librsi/exchange/portable/scoped.py#L219), [`evaluate`](../../../src/librsi/exchange/portable/scoped.py#L436), [`replay`](../../../src/librsi/exchange/portable/scoped.py#L515), [`scoped.py`](../../../src/librsi/exchange/portable/scoped.py), [`exchange-scoped.md`](../../../docs/exchange-scoped.md)

**Assertions** — [`test_independent_wire_identity_with_defaults_and_private_trace`](../../../tests/test_exchange_scoped.py#L99), [`test_exact_measures_logic_and_strict_missing_operands`](../../../tests/test_exchange_scoped.py#L232), [`test_depth_expansion_and_aggregate_limits_count_referenced_paths`](../../../tests/test_exchange_scoped.py#L373), [`test_contradiction_overrides_exclusion_and_missing_with_sorted_conflicts`](../../../tests/test_exchange_scoped.py#L175), [`test_observations_require_typed_distinct_evidence_and_an_exact_slot`](../../../tests/test_exchange_scoped.py#L343), [`test_namespace_and_delivery_are_pinned_by_the_caller`](../../../tests/test_exchange_scoped.py#L158), [`test_complete_public_wire_vectors_and_refusal_codes`](../../../tests/test_audit_compatibility.py#L24)

[Cited functions](graph.html#T-16) · 0 on candidate · 2 on earlier wheels only · 0 in archives only · 5 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 2 passed · 2 of 7 cited functions

[Historical records](graph.html#T-16) · 0 of 7 checks recorded · 0 with matching files

### T-17

**covered** · Earlier register checked · Evidence class T

Reconstruct the observed release, profile, assessment clock and optional local comparison. Recompute the complete assessment and detect a changed amount, numeric type, identity or version.

The reader reconstructs the exact release, profile, local evidence and assessment instant, then recomputes the typed document digest. A loss and an incompatible baseline replay. Edited costs, versions, clock and a Boolean in a count are rejected. Historical agreement gives no authority to act today.

**Implementation** — [`Report.from_json`](../../../src/librsi/exchange/portable/report.py#L65), [`assess`](../../../src/librsi/exchange/scoring.py#L169), [`report.py`](../../../src/librsi/exchange/portable/report.py), [`exchange-report.md`](../../../docs/exchange-report.md)

**Assertions** — [`test_typed_report_replays_loss_and_incompatible_baseline`](../../../tests/test_exchange_report.py#L15), [`test_report_requires_pinned_version_types_and_all_attribution`](../../../tests/test_exchange_report.py#L32)

[Cited functions](graph.html#T-17) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#T-17) · 0 of 2 checks recorded · 0 with matching files

### T-18

**covered** · Earlier register checked · Evidence class T

Let a host opt in to one family and receive durable, deduplicated hints about revised evidence, eligibility and retirement. Pause on partial or unavailable records and respect local cancellation.

An opt-in family poll persists its cursor, separates retirement verification from paging and checks source identity before committing changes. Reopen and acknowledgement preserve deduplication. Interrupted reads cannot declare retirement and a late response cannot resurrect a cancelled subscription. Row identity checks and a metadata seal catch edited bodies, deletions and contradictory clocks before delivery or acknowledgement. Existing subscriptions keep their cursors after a trusted atomic migration. A hostile rewrite of the entire database remains outside this local check.

**Implementation** — [`Watch.poll`](../../../src/librsi/exchange/watch.py#L532), [`Watch.pending`](../../../src/librsi/exchange/watch.py#L634), [`Watch.cancel`](../../../src/librsi/exchange/watch.py#L684), [`Watch._inspect`](../../../src/librsi/exchange/watch.py#L495), [`exchange-watch.md`](../../../docs/exchange-watch.md), [`_upgrade`](../../../src/librsi/exchange/watch.py#L245), [`_stored`](../../../src/librsi/exchange/watch.py#L209), [`_change`](../../../src/librsi/exchange/watch.py#L227), [`Watch._db`](../../../src/librsi/exchange/watch.py#L410)

**Assertions** — [`test_loopback_client_follows_reviewed_graph_updates_without_facts`](../../../tests/test_exchange_watch.py#L203), [`test_late_poll_cannot_overwrite_newer_state_or_resurrect_cancelled_queue`](../../../tests/test_exchange_watch.py#L258), [`test_partial_pages_and_unavailable_lookups_never_imply_retirement`](../../../tests/test_exchange_watch.py#L103), [`test_private_subscription_reopens_deduplicates_and_prunes_only_acknowledged`](../../../tests/test_exchange_watch.py#L60), [`test_report_changes_and_revocation_survive_restart`](../../../tests/test_exchange_watch.py#L171), [`test_untracked_edit_stops_delivery_and_poll_before_any_request`](../../../tests/test_audit_watch.py#L56), [`test_changed_event_id_and_document_cannot_be_delivered_or_acknowledged`](../../../tests/test_audit_watch.py#L87), [`test_missing_release_cannot_be_retired_from_an_altered_snapshot`](../../../tests/test_audit_watch.py#L127), [`test_legacy_upgrade_resumes_original_cursor_and_preserves_retention`](../../../tests/test_audit_watch.py#L244), [`test_normal_reads_and_pruning_validate_only_requested_rows`](../../../tests/test_audit_watch.py#L302), [`test_clock_disagreement_and_rollback_preserve_last_confirmed_observation`](../../../tests/test_audit_watch.py#L169)

[Cited functions](graph.html#T-18) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 10 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 11 cited functions

[Historical records](graph.html#T-18) · 0 of 11 checks recorded · 0 with matching files

### T-19

**covered** · Earlier register checked · Evidence class T

Reconstruct an exact permitted graph under the pinned base and version. Separately replay both family rosters against a committed report, including reproducible holds.

Rebuilding the entire graph checks the branch, finite domain, required base and version. A valid graph in the other direction can still be structurally recognized. Both family rosters must reproduce the separate evidence digest. Replay preserves a failed qualification and cannot authenticate truthful sampling.

**Implementation** — [`inspect_condition`](../../../src/librsi/exchange/conditions/_fit.py#L431), [`replay_study`](../../../src/librsi/exchange/conditions/_fit.py#L462), [`_compile`](../../../src/librsi/exchange/conditions/_fit.py#L360), [`exchange-conditions.md`](../../../docs/exchange-conditions.md)

**Assertions** — [`test_checked_shape_cannot_substitute_for_independent_study_replay`](../../../tests/test_exchange_conditions.py#L424), [`test_compilation_cannot_erase_preexisting_gates_or_change_contracts`](../../../tests/test_exchange_conditions.py#L349), [`test_no_search_on_holdout_even_when_another_feature_would_fit`](../../../tests/test_exchange_conditions.py#L146)

[Cited functions](graph.html#T-19) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 2 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#T-19) · 0 of 3 checks recorded · 0 with matching files

### T-20

**covered** · Earlier register checked · Evidence class T

Identify impossible two-value studies before observation. Check minimum support, effect sizes, costs and allowed context shift against the exact later qualification rule.

An integer search bounds both sides of a binary plan. The alignment check uses both roster sizes and the rounded context shift. Direct endpoint trials check the predicted feasible directions. Minimum count alone can fail because a side needs thirteen families to cover uncertainty, or because costs prevent a positive margin. This preflight is a feasibility bound.

**Implementation** — [`_minimum`](../../../src/librsi/exchange/conditions/_capacity.py#L48), [`_aligned`](../../../src/librsi/exchange/conditions/_capacity.py#L66), [`capacity`](../../../src/librsi/exchange/conditions/_capacity.py#L82), [`_shift`](../../../src/librsi/exchange/conditions/_fit.py#L263), [`learn_transfer_conditions.py`](../../../examples/learn_transfer_conditions.py)

**Assertions** — [`test_per_cell_minimum_alone_does_not_imply_a_workable_study`](../../../tests/test_exchange_condition_capacity.py#L59), [`test_preflight_matches_complete_endpoint_trials`](../../../tests/test_exchange_condition_capacity.py#L93), [`test_scenario_limits_and_unsupported_contracts_are_explicit`](../../../tests/test_exchange_condition_capacity.py#L103)

[Cited functions](graph.html#T-20) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 2 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#T-20) · 0 of 3 checks recorded · 0 with matching files

### T-12

**covered** · Earlier register checked · Evidence class T

Run the critical path from a built wheel away from the source tree. Verify optional imports and the portable examples.

At 345ed81 all 336 Python files in the wheel matched source. The installed examples produced a forecast, a violation, a context abstention and withdrawal with fallback. The base wheel ran without eager provider imports on Linux CPython 3.12, 3.13 and 3.14. The three transfer examples ran on 3.12.

**Implementation** — [`check`](../../../docs/implementation/transfer/verify_installed.py#L33), [`main`](../../../tools/check_install.py#L51), [`installed-345ed81.json`](../../../docs/implementation/audit/evidence/installed-345ed81.json), [`verify_installed.py`](../../../docs/implementation/transfer/verify_installed.py), [`wheel.json`](../../../docs/implementation/transfer/wheel.json)

**Assertions** — [`test_wheel_transfer_example_retains_refusals_and_withdrawal`](../../../tests/test_audit_installation.py#L56), [`test_retained_clean_wheel_covers_supported_interpreters_and_locked_backends`](../../../tests/test_audit_installation.py#L33)

[Cited functions](graph.html#T-12) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 1 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 2 cited functions

[Historical records](graph.html#T-12) · 0 of 2 checks recorded · 0 with matching files

### T-13

**external** · Earlier register external · Evidence class T

Preregister independent project families, power, protected groups, censoring and cost ceilings. Compare against the strongest feasible local policy. Report every loss, hold and missed opportunity.

The design projects simultaneous power and cost before registering disjoint, protected populations. The ledger reserves families and persists the first access. A generated lookup exercise clears the arithmetic bounds against both alternatives and still grants no positive scope. Separate identities are reserved for prior evidence, enrollment, clearance and measurement. Altering a reservation during the first authorization prevents access. For the generated lookup protocol, the asymmetric contrast ceilings are 63 and 33 at the frozen mix. Its planned effect of 55 is unattainable. The prospective power assumption cannot support enrollment. In a simulated host, per-family collection stops new measurements on withdrawal or cancellation. It keeps the first loss and reconciles each outstanding assignment. Stopping a callback already in progress remains a host responsibility. A generated control now rejects out-of-range incremental effects even when a failed measurement or missing alternative hides the exact contrast. Genuine uncertainty remains unmeasured. Installed hosts can bind common panels and reduce paired, explicitly priced methods to one outcome per family. In the generated 200-family exercise, the 400 groups yielded 200 observations. A changed assignment cannot retain the original receipt. The installed field planner preserves both earlier complete projection reports. Exhaustive affordable multiples agree on selected boundary cases, including a design that cannot afford the original allocation.

**Limit** — No independently sampled, consenting host roster or recipient observations have been supplied. A new registration and host-confirmed scope, budgets, comparator coverage, lineage and costs are required.

**Implementation** — [`Design`](../../../src/librsi/exchange/field/_records.py#L39), [`project`](../../../src/librsi/exchange/field/_analysis.py#L49), [`Ledger.register`](../../../src/librsi/exchange/field/_ledger.py#L124), [`Ledger.run`](../../../src/librsi/exchange/field/_ledger.py#L273), [`exchange-field.md`](../../../docs/exchange-field.md), [`_check_enrollment`](../../../src/librsi/exchange/field/_ledger.py#L55), [`field-readiness.md`](../../../docs/implementation/audit/field-readiness.md), [`Ledger.run_each`](../../../src/librsi/exchange/field/_ledger.py#L295), [`Outcome.increment_ceiling`](../../../src/librsi/exchange/conditions/_records.py#L197), [`_phase`](../../../src/librsi/exchange/conditions/_fit.py#L214), [`PairedComparison.reduce`](../../../src/librsi/exchange/field/comparison.py#L169), [`assess`](../../../src/librsi/exchange/field/planning.py#L43), [`first_size`](../../../src/librsi/exchange/field/planning.py#L98)

**Assertions** — [`test_pre_enrollment_projection_exposes_infeasible_mix_and_exact_power_threshold`](../../../tests/test_exchange_field.py#L516), [`test_registration_replays_source_and_rejects_cross_role_reuse`](../../../tests/test_exchange_field.py#L155), [`test_interrupted_access_is_spent_before_the_callback`](../../../tests/test_exchange_field.py#L246), [`test_worked_generated_lookup_study_cannot_grant_scope`](../../../tests/test_exchange_field.py#L407), [`test_compilation_or_training_cannot_supply_new_clearance`](../../../tests/test_audit_field_limits.py#L16), [`test_ancestral_source_identity_cannot_be_a_fresh_measurement`](../../../tests/test_audit_field_limits.py#L31), [`test_preregistration_is_rechecked_after_authorization`](../../../tests/test_audit_field_limits.py#L45), [`test_each_uses_the_batch_report_and_checks_each_held_or_selected_family`](../../../tests/test_field_dispatch.py#L94), [`test_first_loss_and_every_remaining_assignment_survive_a_stop`](../../../tests/test_field_dispatch.py#L140), [`test_attempted_settlement_cannot_predate_dispatch`](../../../tests/test_field_dispatch.py#L323), [`test_full_base_screen_frozen_feature_projection_and_replay`](../../../tests/test_field_graph.py#L99), [`test_obvious_bound_violations_cannot_disappear_into_incomplete_controls`](../../../tests/test_exchange_condition_bounds.py#L15), [`test_each_family_contributes_once_against_the_best_measured_control`](../../../tests/test_field_comparison.py#L69), [`test_receipt_fixes_raw_assignments_even_when_the_net_result_is_equal`](../../../tests/test_field_comparison.py#L108), [`test_failures_keep_full_charges_partial_results_and_unique_group_counts`](../../../tests/test_field_comparison.py#L149), [`test_different_units_missing_or_overlapping_panels_and_changed_lineage_are_rejected`](../../../tests/test_field_comparison.py#L173), [`test_only_exactly_matched_whole_panels_can_be_reduced`](../../../tests/test_field_comparison.py#L205), [`test_minimization_has_the_opposite_sign_and_unchanged_is_always_available`](../../../tests/test_field_comparison.py#L235), [`test_preserve_original_scenario_and_projection_in_logarithmic_work`](../../../tests/test_field_planning.py#L21), [`test_first_size_matches_exhaustive_affordable_multiples`](../../../tests/test_field_planning.py#L44), [`test_preserve_every_cell_including_held_and_sparse_populations`](../../../tests/test_field_planning.py#L77)

[Cited functions](graph.html#T-13) · 0 on candidate · 5 on earlier wheels only · 0 in archives only · 16 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 21 cited functions

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 4 passed · 3 of 21 cited functions

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 1 passed · 1 of 21 cited functions

[Historical records](graph.html#T-13) · 0 of 21 checks recorded · 0 with matching files

### T-14

**external** · Earlier register external · Evidence class T

Independently review the supported semantics, reproduce the complete normalized vectors and challenge them with new recipient mappings, including adverse replications. Preserve disagreements and unsupported cases.

A second local implementation matched 27 complete normalized cases and six refusals. Differences, adverse results, corrected evidence, unsupported cases and missing responses are visible to the comparison tool. Two deterministic packets separately cover scoped claims and portable graph receipts. Enumeration matched all 23 subgroup cases including full dependencies and selective replay on three installed interpreters. No independent replies have been counted.

**Limit** — A separate reviewer must independently challenge the mapping, provenance, correction rules and application meaning. Local cross-checks cannot supply that decision.

**Implementation** — [`replay`](../../../src/librsi/exchange/portable/scoped.py#L515), [`compare`](../../../docs/implementation/audit/compatibility/compare.py#L94), [`reference.py`](../../../docs/implementation/audit/compatibility/reference.py), [`README.md`](../../../docs/implementation/audit/compatibility/README.md), [`compatibility.json`](../../../docs/implementation/audit/evidence/compatibility.json), [`receipt`](../../../docs/implementation/audit/compatibility/subgroup.py#L87), [`answer`](../../../docs/implementation/audit/compatibility/subgroup_reader.py#L23), [`review`](../../../docs/implementation/audit/compatibility/packet.py#L106)

**Assertions** — [`test_complete_public_wire_vectors_and_refusal_codes`](../../../tests/test_audit_compatibility.py#L24), [`test_disagreements_preserve_types_missing_fields_and_unsupported_answers`](../../../tests/test_audit_compatibility.py#L119), [`test_correction_replaces_one_source_and_old_answers_do_not_replay`](../../../tests/test_audit_compatibility.py#L55)

[Cited functions](graph.html#T-14) · 0 on candidate · 1 on earlier wheels only · 0 in archives only · 2 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 3 cited functions

[Historical records](graph.html#T-14) · 0 of 3 checks recorded · 0 with matching files

### T-15

**external** · Earlier register planned · Evidence class T

Evaluate benefit net of all measured costs and uncertainty on the target populations, review error strata, and either narrow or retire the conditions when evidence fails.

The decision compares local and blanket alternatives with uncertainty on each population and protected cell. Simulated evidence or a missing review cannot support a favorable scope. Losses, missed improvements, withdrawals and unmeasured comparisons remain visible. A missing comparator cannot hide a provable loss beyond the design bound. Authorization withdrawn during collection suppresses a favorable recommendation and keeps the adverse evidence. The family-by-family observer preserves an earlier loss and cannot turn overbudget work into a cheaper cancellation record. These are simulated checks only. The local reducer records both missed gains and losses against the feasible controls. Its tests use generated measurements and cannot support an external scope decision.

**Limit** — No independent recipient results or complete source review are available for an actual scope decision. T-13 and T-14 must supply those inputs. Retain the hold until then.

**Implementation** — [`_group`](../../../src/librsi/exchange/field/_analysis.py#L252), [`summarize`](../../../src/librsi/exchange/field/_analysis.py#L296), [`Ledger.replay`](../../../src/librsi/exchange/field/_ledger.py#L380), [`exchange-field.md`](../../../docs/exchange-field.md), [`Ledger.run_each`](../../../src/librsi/exchange/field/_ledger.py#L295)

**Assertions** — [`test_protected_loss_cannot_be_pooled_away`](../../../tests/test_exchange_field.py#L262), [`test_late_failure_and_unknown_local_keep_adverse_endpoints_and_costs`](../../../tests/test_exchange_field.py#L322), [`test_uncertain_contrast_holds_despite_positive_point_estimate`](../../../tests/test_exchange_field.py#L392), [`test_one_simulated_observation_blocks_scope_even_with_a_recorded_source`](../../../tests/test_exchange_field.py#L531), [`test_missing_comparator_cannot_hide_known_out_of_bound_loss`](../../../tests/test_audit_field_limits.py#L57), [`test_revocation_during_collection_keeps_costs_and_adverse_evidence`](../../../tests/test_audit_field_limits.py#L81), [`test_changed_postcheck_blocks_passing_scope_and_is_bound_on_replay`](../../../tests/test_audit_field_limits.py#L107), [`test_review_reuse_requires_matching_author_and_a_fresh_grant`](../../../tests/test_audit_field_limits.py#L125), [`test_overrun_never_substitutes_a_cheaper_settlement_for_an_actual_result`](../../../tests/test_field_dispatch.py#L212), [`test_first_loss_and_every_remaining_assignment_survive_a_stop`](../../../tests/test_field_dispatch.py#L140), [`test_each_family_contributes_once_against_the_best_measured_control`](../../../tests/test_field_comparison.py#L69), [`test_convert_once_over_the_measured_horizon_or_compare_costs_alone`](../../../tests/test_field_comparison.py#L132), [`test_failures_keep_full_charges_partial_results_and_unique_group_counts`](../../../tests/test_field_comparison.py#L149)

[Cited functions](graph.html#T-15) · 0 on candidate · 4 on earlier wheels only · 0 in archives only · 9 unobserved

[Installed cases](evidence/transfer-checks-267148e.json) · 267148e · 1 passed · 1 of 13 cited functions

[Installed cases](evidence/installed-deea5f9.json) · deea5f9 · 3 passed · 2 of 13 cited functions

[Installed cases](evidence/installed-2eea04e.json) · 2eea04e · 1 passed · 1 of 13 cited functions

[Historical records](graph.html#T-15) · 0 of 13 checks recorded · 0 with matching files
