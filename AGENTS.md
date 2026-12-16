# Before adding an improvement workflow

Read [the handoff](_dev/README.md), [current operating paths](docs/implementation/operations/current.md)
and [pinned capability inventory](docs/implementation/operations/capabilities.md).
Trace an existing public workflow and its evidence first. The Observatory launch
menu is a subset. Use [the current graph](docs/implementation/operations/README.md)
to identify dependencies, update the relevant receipts and keep old studies pinned.
Update the current guide with changed public paths and limits. Run
`python -IB docs/implementation/operations/plan.py` to regenerate the graph
and repeat with `--check` to verify it.

For distributed intelligence and knowledge transfer, follow the
[target architecture](docs/implementation/operations/intelligence/architecture.md).
Use `python -IB docs/implementation/operations/plan.py --ready` to pick work.
Preserve the separation between proposed advice, independently measured
outcomes, current authority and evidence from external deployments.

# Development validation

For a focused implementation assignment, select named tests that cross the
changed boundary and its failure paths. Start with [the resume procedure](_dev/README.md#establish-the-work-boundary).
Respect task-specific limits on suites and CI. Use the broader guidance below
when routine regression or release qualification is in scope.

Use `python -m pytest -m "not slow" --durations=15` for routine implementation
iterations, plus targeted tests for changed behavior. Include affected slow tests
when changing adoption, recovery, rollback, persistence, or shared workflows.
See [docs/testing.md](docs/testing.md) for the fast/full split and CI cadence.

Do not repeat the full suite merely because a commit, documentation update, or
implementation-block boundary was reached. Reuse passing evidence when its code
and test inputs are unchanged. Full regression with the unchanged 90% coverage
gate remains appropriate for broad runtime changes and release validation.
Use the two-worker full command in `docs/testing.md` on the GCP environment;
keep each test in one worker and combine coverage before enforcing the gate.

When bringing these test-efficiency changes into an active run, preserve ongoing
validation and its evidence. A test-selection or documentation change alone does
not require restarting a full regression run. Record what revision was tested,
and verify changed test fixtures separately before reusing earlier results.
