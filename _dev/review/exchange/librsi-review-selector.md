# Matching recursive selector trials to profile search

The earlier controlled example gave x8 in the default search family, x0 with the actual family's grid prior and x1 after excluding the incumbent. The profile could therefore select an optimizer using a different portfolio from the one operating on its target.

## Changes

- src/librsi/autonomous/journal.py:115–118 pins the comparison rule for fresh recursive, adaptive investigations. Absent markers preserve the old rule on restart. Existing request identity still pins the target revision, scorer, seed, policy, cases and versioned strategy names. The journal already freezes the incumbent, selected transfer and starting selector before a comparison.
- src/librsi/autonomous/engine.py:24–141,212–260 and src/librsi/recursion.py:46–85,130–178,315 share the same validated incumbent and transfer exclusion list, target family, registered methods, prior history and programs at the target level. A lifted trial restores that history with the proposed knobs. Only the tunable settings cross into selector-space proposal searches. The result records target_search commitments. The generic low-level APIs keep their existing defaults.
- Each custom target trial gets the same downstream evaluation cap. A proposer that raises NotImplementedError or spends additional evaluations inside the trial causes explicit unsupported-strategy abstention with its charges retained. Normal proposer abstention remains available through None. Budget errors and target evaluator failures propagate. An interrupted new comparison is skipped on recovery with the original selector and recorded charges. A completed comparison stays frozen.
- src/librsi/autonomous/adaptation.py:206–212,299 and src/librsi/contextual.py:153–156 apply the incumbent exclusion equally to all contextual arms and commit the trial settings in the task descriptor. Contextual studies remain native-only. Generic task descriptors without a profile binding retain the old representation. docs/autonomous.md:181–205 explains the behavior.

## Verification

In tests/test_exchange_selector.py an ordinary two-level comparison inherited a positive rank-v1 prior. Every measured target leaf and the first production search after transfer selected x2 while excluding x0 and x1. Meta searches received no target histories, strategies or exclusions. Registered method renaming was rejected on replay. The admission/restart test uses x8 as incumbent and observes the old repeat for a pre-marker journal and one baseline measurement for the new version. In the contextual example the original random first draw was wait=15. With that point registered as incumbent the new selector comparisons never measured it again, the study completed with 54 selector evaluations, and restart reused the sealed decision. That task is a controlled integration test.

The focused invocation below passed all 22 tests. Ruff formatting, Ruff checks and mypy passed for the six Python files. No held benchmark, archived evidence or git index changes.

    cd /workspace/libRSI
    .venv/bin/python -B -m pytest -q -p no:cacheprovider tests/test_exchange_selector.py tests/test_exchange_journal.py tests/test_autonomous.py::test_recursive_arms_and_stopping_policy_are_charged_under_one_cap tests/test_autonomous.py::test_adaptive_selector_recovers_compatible_rewards_and_keeps_authority_separate tests/test_exchange_lifecycle.py::test_secondary_loss_never_earns_recursive_or_transfer_credit tests/test_contextual_profile.py::test_contextual_profile tests/test_contextual_profile.py::test_interrupted_selector_never_reopens_a_panel tests/test_contextual_profile.py::test_unresolved_selector_dispatch_is_fenced tests/test_contextual_recursion.py::test_native_family_and_lifted_comparison_cost tests/test_recursive_optimization.py::test_reserve_outer_comparison_before_lifting_and_count_only_outer_gain tests/test_recursive_optimization.py::test_real_selector_competition_separates_development_from_unseen_tasks
    F='src/librsi/autonomous/engine.py src/librsi/autonomous/journal.py src/librsi/autonomous/adaptation.py src/librsi/recursion.py src/librsi/contextual.py tests/test_exchange_selector.py'
    .venv/bin/python -B -m ruff format --check --no-cache $F
    .venv/bin/python -B -m ruff check --no-cache $F
    .venv/bin/python -B -m mypy --cache-dir=/tmp/rev-fnd-agDFln/fnd-mypy-2 $F

## Limits

The selector study still uses a short fixed allowance and one example per development group. Final search scores entire development cohorts and uses remaining budget. Host proposers must reconstruct decisions from their context and change their versioned registration when semantics change. Hidden mutable provider state and external charges after a hard process loss require host-side recovery. The patch removes an intervention mismatch. It makes no empirical claim that recursion will outperform a direct search. Scratch probes and the focused test log are in /tmp/rev-fnd-agDFln/selector-*. 
