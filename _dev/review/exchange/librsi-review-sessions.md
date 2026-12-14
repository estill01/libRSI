# B17–33 bounded sessions review

I checked the session and adaptive search paths in the checkout based on `2eaa70c`, including the working changes below. Line numbers refer to the reviewed working tree. All runs used local simulated callbacks and scratch profiles. The review excluded live APIs, published benchmarks, historical study reruns and full-suite verification.

## Findings and corrections

1. **High · Public output could lose a legitimate configuration or meter.** A simulated target named a registered parameter `labels`. Python recommended `{"labels":1}` while the service showed empty baseline, active, recommended and diff objects even though their roots differed. The same recursive filtering affected public named metrics and meters such as `rows`. The public projection now recognizes the specific paths of registered configuration, metric and amount maps. Private adapter evidence, preparation notes, raw rows and read-only checkpoints remain excluded. See `src/librsi/service/sessions.py:18–95,407–490` and `tests/test_exchange_sessions.py:23–66`. Registered values, aliases and other explicitly public host metadata must be safe for their audience. CLI, HTTP and MCP inherit this projection through `src/librsi/cli/main.py:96–108`, `src/librsi/http/app.py:211–229` and `src/librsi/mcp/server.py:173–180`.

2. **High · Economic planning could promise an unusable opening action.** With $101 authorized, the cheap $4 all-in route lacked an expected gain and the priced forecast required $103. The original preview was ready but the run stopped without progress. A related case spread expected gain and probability across different routes. A single affordable opening route must now provide every required forecast. On a valid mixed plan the pinned physical minimum can still be $4, while `resolution.opening` identifies the forecast-qualified route at $11 including $3 of checks. That explanatory field preserves existing valid plan identities. The controller re-evaluates profitability and feasibility as observations arrive. See `src/librsi/sessions/planning.py:185–186,541–562,638–648`, `src/librsi/service/sessions.py:346–351` and `tests/test_exchange_sessions.py:67–96`. The regression asserts identical plan roots with and without the explanation, then checks the selected route and actual spend.

3. **High · Paid preparation or additional authority could proceed with known unavailable independent panels.** Direct qualification depends on fresh confirmation, verification and audit evidence. Reusing a profile with a new session ID could pay for setup before discovering that those claims were already consumed. A claim acquired during a pause could also invalidate an earlier offer. The controller now checks exact claims, including the route's selected whole groups, prefers fresh routes, avoids this wasted paid setup and checks again before accepting continuation. The read check grants no rights. The transaction in `src/librsi/sessions/store.py:429–513` remains authoritative if another worker wins a claim. See `src/librsi/sessions/rounds.py:271–340,396–428,478–563,835–847`, `src/librsi/sessions/execution.py:220–268` and `tests/test_exchange_sessions.py:97–126,146–180,205`.

   **Intentional exception.** Development-only repeats under a new ID are covered by `test_receipt_recovery_never_reopens_independent_evidence` and `test_dsc_049_gates`. These can retain a search receipt when direct checks are unavailable. They now disclose `evidence_warning` in the report and service summary, finish as `inadequate_evidence` and receive no fresh qualification. Explicit exploratory work can retain preparation and search. Replaying the same ID remains idempotent. See `src/librsi/sessions/controller.py:332–333` and `src/librsi/service/sessions.py:338–339`. Static planning remains a metadata-only operation. Claim freshness is checked at execution and continuation.

4. **Medium · Manual pause pricing disagreed with approval.** With $10 left, a scheduled run paused before the first action showed a $3 increment plus $1 audit as unfunded. After restart a $4 approval actually succeeded. The report now uses the same eligibility checks for setup, pending work, available evidence and monitoring-only continuation, accounting for the mandatory hold and other caps. It computes registered offers once per report. It makes no call to a user-supplied proposal generator while displaying prices. Generated-only unseen routes cannot be promised in a read operation. Every approval is still rechecked. See `src/librsi/sessions/controller.py:290–330`, `src/librsi/sessions/rounds.py:469–563` and `tests/test_exchange_sessions.py:127–161,181–204`.

## Throughput

`src/librsi/sessions/execution.py:188–201` caches up to eight immutable cohort fingerprint tuples per worker, keyed by object identity. Eligibility and reservation outcomes are always checked again. The route preflight deduplicates equivalent group selections in one offer batch. The small instrumented example in `/tmp/rev-sessions-OdMGyJfT/observed_costs.py` counted four fingerprint builds over a successful four-stage run and one option build for ten price points. Those are operation counts on a fixture. No production latency or throughput claim follows from this check.

## Previous goals and shared learning

- At the inspected baseline, the B17–33 public session interface retrieves a known run by registration and session ID. The seven service operations are plan, start, status, report, pause, resume and cancel. They offer no goal catalog. See `src/librsi/service/sessions.py:18,407–490` and `src/librsi/sessions/controller.py:78,192,247`. The adaptive proposal history in `src/librsi/sessions/rounds.py:106–161` comes from that run. Other registrations and owners should retain their current isolation.
- The separate autonomous surface has profile history in `src/librsi/autonomous/client.py:297–299` and `src/librsi/service/autonomous.py:163–165`. Its opt-in contextual transfer checks compatibility, uses a limited recent history and tests proposals afresh. See `src/librsi/autonomous/adaptation.py:72–96,124–191,213–275` and the held-study limits in `docs/adaptive-search.md`. A new shared repository should preserve abstention when contexts change or evidence is thin.
- **Medium interpretation risk.** In the synthetic disagreeing-audit example, confirmation and verification met the target, then the final audit disagreed. The report correctly retained `target_met=true`, `recommendation_current=true` and `audit_supported=false`. Publication was gated. See `src/librsi/sessions/controller.py:365–379`, `src/librsi/sessions/publication.py:248`, `src/librsi/discovery/application.py:92–96`, `src/librsi/discovery/handoff.py:78–80`. A history listing should distinguish milestone achievement, audit support, supersession, monitoring freshness and actual authorization. No existing milestone semantics changed.
- Highest-value addition for the baseline is a permission-scoped goal catalog with immutable source, target, evaluator, goal and policy identities, reproducibility details, prior and current versions, audited support, costs, and explicit reasons for rejection or abstention. Separately opt into sharing reduced development suggestions with lineage and deduplication. Exclude raw payloads, free-form evidence, checkpoints, approval material, private IDs and held-out observations from suggestion training. Keep duplicate-evidence checks across aliases within each authorized trust domain. Require fresh independent qualification before adoption. This recommendation concerns the baseline B17–33 surface and does not assess parallel repository work.

## Focused reproduction

Run from `/workspace/libRSI`. The first two scripts illustrate outcomes and operation counts. The tests below cover the changes and nearby authorization, restart and transport contracts. HTTP and MCP use local test fixtures.

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD:$PWD/src"
export COVERAGE_FILE=/tmp/rev-sessions-OdMGyJfT/.coverage
.venv/bin/python -B /tmp/rev-sessions-OdMGyJfT/inspect_sessions.py
.venv/bin/python -B /tmp/rev-sessions-OdMGyJfT/observed_costs.py
.venv/bin/python -B -m pytest -q -p no:cacheprovider --no-cov \
  tests/test_exchange_sessions.py \
  tests/test_session_invoices.py::test_receipt_recovery_never_reopens_independent_evidence \
  tests/test_dsc_controller.py::test_dsc_049_gates \
  tests/test_session_schedule.py::test_trigger_waits_for_explicit_review_and_one_increment \
  tests/test_improvement_sessions.py::test_ext_027_interfaces \
  tests/test_improvement_sessions.py::test_paused_report_and_explicit_decline_keep_the_qualified_result \
  tests/test_exploration_sessions.py::test_exploration_manual_pause_before_setup \
  tests/test_exploration_sessions.py::test_exploration_preflight_while_round_in_progress \
  tests/test_exploration_sessions.py::test_exploration_monitoring_stays_separate \
  tests/test_exploration_sessions.py::test_exploration_each_approval_keeps_all_caps \
  tests/test_exploration_sessions.py::test_exploration_resume_and_decline \
  tests/test_exploration_sessions.py::test_exploration_hard_meters_and_evidence \
  tests/test_dsc_interfaces.py::test_discovery_review_scope_transports \
  tests/test_exploration_sessions.py::test_exploration_reports_in_registered_service \
  tests/test_session_routes.py::test_session_economics_include_confirmation_and_verification \
  tests/test_session_routes.py::test_session_least_cost_counts_failed_direct_evidence
files=(src/librsi/service/sessions.py src/librsi/sessions/{rounds,planning,controller,execution,store}.py tests/test_exchange_sessions.py)
.venv/bin/ruff check "${files[@]}"
.venv/bin/ruff format --check "${files[@]}"
.venv/bin/python -B -m mypy --cache-dir=/tmp/rev-sessions-OdMGyJfT/mypy "${files[@]}"
```

24 selected tests passed, including eight new tests. Ruff checks, formatting and mypy passed on all seven changed files. These focused checks do not cover every provider, scheduler interleaving or deployment.

