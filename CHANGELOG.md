# Changelog

All notable changes are recorded here. Version `0.3.0` is a release candidate and has
not been published or tagged by this tracker run.

## 0.3.0 - Unreleased

### Observatory

- Launch an optional [local dashboard](docs/observatory.md) with `librsi observe`
  using the existing `server` extra. Run bounded examples with `librsi demo`.
  Seven work with the base installation. The two-instance HTTP demonstration
  also needs `server`.
- Inspect live journals and replay history. Compare evidence and export a
  point-in-time report. [Register an application](docs/observatory-goals.md)
  to investigate a goal under the host's authority.
- Add [model connections](docs/observatory-models.md) and
  [network participation](docs/observatory-network.md) explicitly. Neither
  integration is required for local comparisons.

### Upgrading a working profile

Stop all writers, reconcile outstanding effects and back up the whole profile
before changing versions. Upgrade readers and workers together. New writes to
[large sessions](docs/session-storage.md) can use a separate checkpoint that
older clients reject. The native [compact checkpoint](docs/journal.md) is
opt-in. Old interruptions can lack an operation ID. Check external records
before restarting. An unresolved charge must never be counted as a free retry.

[Search](docs/search.md) preserves built-in integer counts at and above
the exact float boundary. A change from rounded observations to exact
counts requires a fresh checkpoint and a versioned problem. Prior
observations can only replay at the precision originally stored.

### Added

- [Request routing](docs/tuning-route.md) can retain the original setting
  for small or unfamiliar inputs. Resolve advice for a single call or a
  batch. Test its cost separately from the tuned operation.
- [Local search history](docs/search-history.md) ranks a fixed menu from
  complete development groups. Its proposals still require fresh scoring.
- [Field collection](docs/exchange-field.md) can recheck authorization
  around each family and stop future measurements on withdrawal. Hosts
  must account for unresolved work before completing a stopped study.
- [Local tuning](docs/tuning.md) can start from a single function, an observed
  workflow or an explicit objective. [Workspace inspection](docs/tuning-workspace.md)
  includes Python, Node, Cargo and Go declarations. [Scouting](docs/tuning-scout.md)
  keeps profiling, capture and comparison separately authorized.
- [Operation adapters](docs/tuning-operation.md) accept independent hosts.
  [Impact analysis](docs/tuning-impact.md) includes fresh groups, costs,
  stronger controls and protected outcomes. [Application studies](docs/application-evaluations.md)
  report held-out gains and losses alongside the original decisions.
- [Persistent comparisons](docs/journal.md) reserve work before measurement,
  retain interrupted monitoring costs and require explicit reconciliation.
  Revoking a study stops subsequent dispatch. The host remains responsible for
  stopping calls already in flight and settling their bills.
- [Field comparisons](docs/exchange-field.md) distinguish independent populations,
  semantic challenges and the evidence required to extend a decision. A
  [matched pilot](docs/reuse.md) estimates whether tuning a search policy
  pays for its extra work.

- Added [local registry watches](docs/exchange-watch.md) with durable change
  records and [two-stage screening](docs/exchange.md#reserve-a-second-comparison).
  A measured transfer must clear the strongest eligible local upper bound
  before a host may grant advice.

- Added optional [portable claims](docs/exchange-portable.md) with explicit
  definitions, bounded evaluation, review, current evidence and replay.
- Added [scoped expression checks](docs/exchange-scoped.md) and
  [assessment replay](docs/exchange-report.md) across process boundaries.
- Added [recipient comparisons](docs/exchange-recipient.md) with local
  alternatives, monitored grants and protected subgroups. The
  [conditions study](docs/exchange-conditions.md) and [routing study](docs/recipient-benchmark.md)
  illustrate different effects of selective reuse on constructed workloads.
- Added [libRSI Exchange](docs/exchange.md) for reviewed, versioned research
  packages. A private service can collect evidence from one owner's
  applications. Public-read services require open distribution terms and
  review outside the publisher's organization. The HTTP API, Python client
  and browser share the same storage, roles and quantitative assessments.
- Added opt-in, metered local replications with independent panels, explicit
  expiry and revocation, and per-decision attribution in discovery replay.
  The [packing example](examples/shared_learning.py) demonstrates successful
  reuse followed by contradictory internal evidence and withdrawal.
- Introduced optional autonomous discovery for registered applications.
  The existing session journal now supports development-only probes,
  executable proposals, acquisition receipts, opt-in parallel trials,
  scope review, fresh evidence and separately approved local activation.
- Added a constrained Python project adapter, typed synthesis, conditional
  routing, research memory, ceiling analysis and portable restoration bundles.
  Python, CLI, HTTP and MCP clients share the same plan and spending controls.
- Added four [discovery examples](docs/discovery-workflow.md), an offline
  [comparison protocol and study archive](docs/discovery-studies.md) and
  a field adapter that requires explicit authority and observed outcomes.
- Archived the completed setup and native scheduling studies from PR #47,
  with offline plots, a deterministic scheduling example and regression
  checks for tied evidence. The historical meta pass retained its original
  instructions. The proposed follow-up had no published results.
- Optional exploration reserves for sessions, with coverage estimates,
  delayed-gain diagnostics, alternative probes and approval on exhaustion.
- Contextual search revisions from development trials, explicit transfer
  pools, prospective reuse economics and two independent comparisons.
  Profiles preserve paid attempts and support local invoice reconciliation.
- Matched stopping and strategy studies with replayable data. See
  [adaptive search](docs/adaptive-search.md) for assumptions and examples.
- `librsi.sessions` for registered, bounded multi-round investigations. The
  host can delegate goal interpretation, case curation, scorer preparation,
  candidate search and allocation. Each decision uses a versioned measurement
  contract, fresh evidence and a durable invoice. Existing calls retain their
  original defaults.
- Mixed text and typed criteria, automatic study selection within authorized
  designs, exact census comparisons and weighted progress tracking. The
  customer example includes combined goals and rejection controls. Run
  `python -I tools/qualify_sessions.py` in the source distribution to check
  the complete offline workflows against an installation.
- Six composable spending policies, forecasts with explicit abstention,
  renewable schedules, checkpoint approvals and a common Python, CLI, HTTP
  and MCP interface. Added simulated support and exact polynomial examples
  and a matched 768-run policy study.
- `librsi.autonomous.RSI` profiles with a recommendation default, opt-in
  native adoption, drift monitoring, transfer and a bounded selector study.
  Operators can expose registered investigations through CLI, HTTP and MCP.
- Versioned procedures, bounded JAZ exploration, DSPy and GEPA optimization,
  adaptive numerical and symbolic search, evaluation proxies, matched
  experiments, a discovery library and metered worker queues.
- Reproducible comparative studies on 14 synthetic families, including
  equal-budget comparisons, costs, rejections and fresh final measurements.
- Optional compressed stores, an indexed feedback backend, preflight
  estimates and operator decision reports.
- Opt-in `ConcurrentAdaptiveLoop`, `ConcurrentLearningStore` and
  `LocalConcurrentLearningStore` for concurrent ordinary tasks with one learning
  owner. Durable task admissions preserve producing revisions across publication
  and restart; serving retains the baseline during native application/verification.
  The local backend fences a single process owner and publishes qualified native
  results without holding model execution under its state lock.
- A bounded, stateless `python -m librsi.comparison` JSON boundary for hosts
  that own storage and experiment execution. It recomputes canonical comparative
  selection from exact records and returns advisory evidence without activation.

- A facade-first `LibRSI` composition for local, embedded, managed, and external action
  loops over the same canonical runtime.
- Typed validation, competing-hypothesis investigation, intervention, comparative
  evaluation, improvement, application/verification/rollback, and governed self-change
  workflows.
- Replaceable knowledge/runtime persistence, capability routing, provider-neutral
  reasoning, stable external outcome projections, CLI, HTTP, MCP, and consumer
  conformance surfaces.
- Deterministic non-software and complete system dogfoods proving domain neutrality and
  embedded/managed/external semantic equivalence.

### Changed

- Autonomous admission checks budget feasibility before taking evidence.
  Search accounts for secondary regressions. Withdrawal and restart no
  longer restore a known failing fallback or a stale dependent revision.
- New recursive comparisons use the search family's development history,
  registered strategies and target exclusions. Parallel checkpointed search
  retains completed peer scores when another worker fails.
- Static discovery paths price setup, prerequisites, independent checks
  and the closing audit together. Each action retains its own approval.
  Reports and dispatch recheck evidence after a pause.
- Catalog sharing resolves ancestry and permissions in batches. Related
  aliases cannot count twice as independent groups. Projection and
  journal updates retain numeric meters while reducing repeated work.
- New investigations aggregate unordered evidence in a single batch.
  Measurement timing is metadata. Tied scores carry no directional weight.
- New application checks bind verification to its action and receipt. Known
  adapter failures after application trigger rollback. Legacy result and
  action formats remain readable. See the [migration notes](docs/migration-0.2.md).
- Explicit verification cases must be disjoint from shadow cases. Omitting
  them requests repeat measurements. Related cases can share a group key.
- The recommended entry surface is `LibRSI`; the deterministic policy kernel remains
  available under `librsi.expert` and through the retained top-level compatibility
  exports.
- Public extras contain only published third-party dependencies. The exact utils-backed
  Codex and conformance packages remain internal CI inputs and are absent from release
  dependency metadata.
- Python 3.12–3.14 is required. The [computational stack](docs/dependencies.md)
  includes JAZ, DSPy, GEPA, numerical and symbolic libraries. HTTP and MCP
  package exports and `--help` entrypoints still load their stacks lazily.
- libRSI-owned source and distribution artifacts now carry the MIT License; separately
  owned unpublished utils artifacts remain excluded from the public distribution.

### Compatibility

- `AdaptiveLoop` and `LearningStore` retain their serialized contracts. The local
  concurrent store requires a dedicated schema-2 profile and does not implicitly
  migrate existing schema-1 profiles.
- The `0.2.0` public export fixture and deterministic identity fixtures remain passing.
- Deprecated scalar hypothesis/experiment wrappers remain available for the `0.2.x`
  migration window; new integrations should use canonical typed records and the facade.

## 0.2.0

- Initial deterministic policy, record, hypothesis, experiment, selection, review, and
  selector-governance library.
