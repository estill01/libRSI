# Trace a requirement to its observations

Use Python 3.12 or later from the full review checkout. These are read-only
joins over local files. They do not import libRSI or execute the recorded
commands. The three views give counts, a complete trace for one requirement,
and the machine-readable index shared by all traces.

~~~sh
python -IB docs/implementation/audit/execution.py
python -IB docs/implementation/audit/execution.py --id T-08
python -IB docs/implementation/audit/execution.py --all
~~~

Each of the 394 reviewed criteria has **at least one** named passing execution
in the [historical reports](historical-cases.md) or the fourteen
[installed selections](observations.md). Most are observations on earlier code.
A criterion can require several assertions, integration paths and measurements.
A test can also be relevant to several criteria.

Scope | Criteria | Historical | Installed | Both | All citations observed across these records
--- | ---: | ---: | ---: | ---: | ---:
All series | 394 | 374 | 234 | 214 | 201
Original module references | 196 | 196 | 196 | 196 | 80

A column counts criteria with at least one corresponding citation except where
marked **all**. The 20 with only installed results are the transfer tasks. The installed
counts include 365 executions of 349 distinct case names from 306 functions
across nine wheels. On `b28c087`, 187 criteria cite at least one of the 37
[transaction, record, revocation and workflow cases](evidence/installed-b28c087.json),
13 [repeated application cases](evidence/lifecycle-b28c087.json) or 51
[contract and operations cases](module-results.md). All 11
original end-to-end criteria have a citation here. The E2E-009 case checks
accounting for a direct alternative, leaving effectiveness inconclusive.

Sixty-six criteria cite at least one
case from the [consumer](build-consumer.md) or [lifecycle](lifecycle.md)
selection on `2eea04e`.
Two criteria cite the pilot checks on
`61d6206`. Twenty-six criteria cite at least
one case on `eabcdef`, including approval, recovery, accounting and
evidence boundaries. Three criteria cite
checks from `3239f26`, covering the final cost and refusal decision.
Six cite checks on `bab6fae`, including later use of advice, resource
accounting and fixed-pair comparisons. Earlier selections remain attached
to `deea5f9`, `267148e` and `c5d2660`.
In particular, a test showing that the API refuses an unjustified field claim
does not establish the claim. Earlier and current statuses remain separate.

## Inspect a trace

- Read `criterion.acceptance`, `finding`, `gap` and `verdict` together. The
  `previous` field gives the earlier verification or limitation. `work` links
  related engineering and study records with their scope, effects and document
  hashes. An open independent decision can have local test evidence.
- The four lists in `citations` named `candidate`, `prior_installed_only`,
  `historical_only` and `absent` partition the test functions. A candidate
  case wins over an earlier wheel. An earlier wheel wins over archived
  results. The `installed` and `historical` lists preserve overlapping
  results. The [interactive graph](graph.html) includes **All cited checks
  on candidate**, **None on candidate** and **Missing at least one record**
  filters. Open **Show unobserved checks** to find the source for each gap.
- `citations.absent` means the function did not occur in these reports.
  Additional experiments or focused tests may exist elsewhere. In `tests`, use
  `line` and `static_sites` to locate the current checks. Inspect the body and
  its fixtures. Only the recorded cases ran, and branch execution is unknown.
- Follow `historical.run` or `installed.run` into `runs`. Each entry gives
  the command or exact arguments to `pytest.main`, revision or base, evidence
  path and hashes. A base commit plus the run's own manifest identifies
  the inputs more precisely than the commit alone. `junit_sha256` covers
  decompressed XML. `receipt_sha256` covers the entire receipt file before any
  fragment selector. `test_sha256` covers the cited file as recorded for that run.
- When a function ran on several wheels, `installed.run` points to the
  candidate if available, otherwise its most recent installed observation.
  Each `installed.earlier_builds` entry has separate cases and input hashes.
  The commands and precise builds for all these observations appear in
  `runs`. A repeated case counts once for citation coverage and once per
  execution for timing. The same function cannot appear in two selections
  on one build.
- The latest historical report for each function stands alone. The checker
  matches its variants to the pinned XML. It keeps prior outcome counts,
  including failures. `historical_sources` compares direct source references
  with each selected inventory. Matching those files leaves transitive imports
  and unmeasured branches unresolved. An installed record with changed inputs
  is historical evidence for its own wheel only.
- To repeat a measurement, first locate the matching archived inputs and
  environment. Review the original instructions before running any command.
  The separate [installation procedure](build-consumer.md) describes the development
  artifacts. A trace does not authorize a trial or a deployment.
