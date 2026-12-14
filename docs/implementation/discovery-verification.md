# Discovery qualification

The [register](program.json) and [offline dashboard](program.html) link all
90 discovery items to 90 executed acceptance cases and 67 additional
regression cases. Shared controls are counted once. The combined register
has 362 items across 51 blocks and 27 integration waves. The prior 272 records
and 34 block definitions retain their original hashes. E2E-009 remains
inconclusive about recursive benefit.

**The comparison found no general advantage over direct adaptive search.**
The learned revision failed development qualification on the digit streams.
The host kept direct search and incurred additional research cost. The trials
qualify the software for the tested workflows only. No customer outcomes were
observed and this work grants no deployment or publication authority.

## Tested revision

The [qualification record](discovery/qualification.json) preserves commands,
versions, statuses, artifact digests, test counts and individual task hashes.
The [inventory](discovery/inputs.sha256) was captured before the full run.
It identifies 1,087 inputs based on commit
`2eaa70cfc76a8a990da292e39afd43ce7098b62c`.
Its SHA-256 is `8a6a875035d10caa6d843878be575da0084b736933d5fcf0221c652493fc2c65`.
The mutable register, generated views and resulting measurement files are
excluded to avoid circular hashes.

| Gate | Evidence |
| --- | --- |
| Full regression | Python 3.12.14 · 2,034 passed · 0 skipped · [raw JUnit](discovery/full.xml.gz) |
| Branch-inclusive gate | 93.78% against 90% · 34,034 of 35,637 statements and 12,943 of 14,454 branch exits in 298 modules · [raw coverage](discovery/coverage.json.gz) |
| Historical replay | [Prior inventory](discovery-history.sha256) and two original reports reproduce the 32 EXT mappings and 268 distinct passing tests. Four example host and plan bindings and serialized application actions retain their original identities. |
| Domain boundaries | [Reviewed files](discovery-domain.sha256) preserve the 179 earlier generic modules inside a 216-module inventory. The audit checked adapter imports and the original physical-process results. |
| Consumer exercise | [Installed outcomes](discovery/installed.json) from libRSI 0.3.0 on Python 3.12.14 in an isolated environment |
| Fast regressions | Python 3.12.14, 3.13.5 and 3.14.10 each passed the same 1,661 cases. The fast selection excluded 373 slow cases. |
| Static checks | [Ruff and mypy](discovery/static.log.gz) checked the release code, examples, benchmark code and additional audit modules. The same run checked register generation and historical inputs. |
| Dependency checks | [Offline lock and metadata audit](discovery/dependencies.log.gz) and [the isolated environment](discovery/consumer.log.gz) |
| Study review | [Separate analysis](discovery/study-audit.log.gz) reproduced both archived reports and checked the prior wheel. |
| Packaging | [Initial builds](discovery/build.log.gz), [canonical rebuilds](discovery/canonical.log.gz), [installed commands](discovery/installed.log.gz) and [examples](discovery/journeys.log.gz) |

All release gates above used the same pre-run inventory. The [study
commands](discovery/discovery-canonical.log.gz) and [original replay](discovery/discovery-canonical-verification.log.gz)
belong to the earlier measured version. The original field-adapter
coverage report was diagnostic. The release gate included the full package.

The [full test log](discovery/full.log.gz) records 24 deprecation warnings.
All came from the legacy hypothesis and experiment compatibility tests.
The suite exercised 137 distinct acceptance and regression selectors.
Parameterized checks account for the additional cases.

An earlier single-test run of DSC-052 passed its lifecycle assertions and
exited unsuccessfully because it covered only 34.37% of the entire package.
The full run above determines release coverage. Its 90% gate is unchanged.

## Distribution identity

Both distributions were built twice. The [first comparison](discovery/reproducible.log.gz)
exited 1 because rebuilding a wheel from normalized source changed the file
permissions of five members from 0600 to 0644. All 308 member payloads
matched. The canonical process normalizes ownership, permissions, ordering
and timestamps on the source archive before building each wheel. Both
canonical source archives contain identical bytes, including 783 files.
The two resulting wheels are byte-identical. Use these SHA-256 hashes.

| File | SHA-256 |
| --- | --- |
| Candidate wheel | `86ff423abc80a8d632dbf800ec7e430d574e4631cb7545bd9258907c8185ba07` |
| Candidate source distribution | `e81be2ddd2f7b2803b11a2d6a2f885aeab5658d5d0acd241de1309b8b87b1a9f` |
| Historical comparator wheel | `7f6b8738886fdd7fdd4640c3708d2e82456b5c9d4b7370766f723ef0f1da7bd9` |

The historical comparator and the candidate use the same version number.
Verify the digest before using either. The [canonical command log](discovery/canonical.log.gz)
records the exact normalization and audit steps. On this host the default
mask was `0077`. Reproduce the two versions in separate shells.

- For the historical wheel, set `umask 077` **before** extracting the Git
  archive and leave it in effect for the build. Follow the
  [prior wheel recipe](../discovery-studies.md) with uv 0.13.9 and
  `SOURCE_DATE_EPOCH=1794458522`.
- For the canonical candidate, use `umask 022` and
  `SOURCE_DATE_EPOCH=1797144790` throughout archive normalization,
  extraction and wheel generation. The normalization step uses sorted
  POSIX tar entries, numeric owner and group 0, and `gzip -n -9` with no
  original file name or timestamp.

## Isolated use

A fresh environment used the [hashed runtime export](discovery/runtime.txt)
with service clients and the candidate wheel. The [installation
check](discovery/install-check.json) verified 302 package members. The
[installed dependency list](discovery/installed-versions.txt) identifies
the exact environment. The original [session
receipts](discovery/session-outcomes.json) reproduced byte for byte.

The installed CLI matched the Python preview. A stale approval caused no
profile write. The simulated routing job paused after $83, reopened and
reached $96 on one $13 increment. Repeating the grant preserved the
invoice. Read-only service, HTTP and MCP views agreed, and HTTP rejected
mutation by a reader. A separate candidate increased p95 from
204 to 289 ms and failed the guardrail.

The independent project sample used seed 4223219. The recommended
change reduced comparisons from 80.2 to 23.
A consumer verified 20 cases on a disposable copy and restored the source
digest. The Linux worker requires libseccomp. This result describes finite
behavior checks and comparison counts. It makes no production latency claim.

## Measured revision and later corrections

The [frozen run](../benchmarks/discovery/frozen.json) used 318 source
inputs with digest `bdfe598f793be9ebf72ca7b3732024ed5ffb6136c9eb7adb64d5537927a4f1a8`.
The [comparison](discovery-study-source/comparison.json) identifies
30 subsequent changes. Its tested source digest is
`c1505bdaba39747363090cf2fa12810312edaceea57b24d394ae4537dfad1000`.
Each earlier changed file is preserved byte for byte with `.txt` appended
under `discovery-study-source/`. The release audit checks both revisions
and the regression cases named for each correction.

The corrections cover research ancestry, evaluation independence, evidence
refresh, route permissions, revocation during billing, deadline quotes,
currency and preference comparisons, uncertainty and field consent. The
corrected research policy still reproduces the fitted identities from the
stored training histories. The original learner and masked control each
retained 1,152 direct decisions. This checks the recorded decisions only.

The [independent audit](discovery-qualification-review.md) reconstructed both
scorecards without invoking the optimizer. It checked the earlier comparator
wheel and the measured software versions. A separate [candidate
comparison](discovery-regression-comparison.json) on exposed inputs recorded
9,987 receipts. No alert threshold was reached. Four timing-dependent
quality scores declined and aggregate billed time rose from 30.282 to
34.458 seconds. One run per version on shared hardware cannot isolate the
cause of that difference.

The [controlled examples](discovery-scenarios/README.md) demonstrate the
local support, project, mathematics and transfer workflows. They are separate
from the independent comparisons. The [consumer check](discovery/workflow-audit.log.gz)
compared the [support](discovery/installed-support.json),
[project](discovery/installed-project.json),
[mathematics](discovery/installed-math.json) and
[learning](discovery/installed-learning.json) outcomes. All decisions,
protected metrics and charges agreed. Elapsed times and local publication
identities were checked separately.

The [registered analysis](../discovery-studies.md) reports all 9,987 receipts
and 18 primary contrasts separately. Four met the benefit threshold, six
met their registered equivalence margins and eight had insufficient evidence.
Software normalization and scheduling outperformed their designated
comparators in both panels. Adaptive search chose the same cache. In
scheduling the incumbent already outperformed the comparator and every
proposed change failed qualification. The classifier effect changed sign.
No recursive comparison supported a break-even horizon.

The registered effects apply to the frozen revision. The local language-model task
used fresh inference, with no hosted requests. Other studies ran offline.
Replaying recorded results cannot estimate the effect of the corrections
on a fresh population. A new comparison needs an independently registered
panel. A live trial also needs explicit authority, consent, protected
outcomes, monitoring and rollback.

## Verify the record

Run these commands from the tested checkout with the locked dependencies.

```bash
python docs/implementation/discovery_evidence.py history
python docs/implementation/discovery_evidence.py check
python docs/implementation/render.py --check
python -m benchmarks.discovery --check
python docs/implementation/verify_discovery_outcomes.py
python docs/implementation/verify_discovery_outcomes.py --public-regression
```

The [testing guide](../testing.md) and [release gate](../release-gate.md)
describe a clean qualification. Preserve the existing release receipts.
Use a fresh output directory and the [reconciliation procedure](README.md)
for later revisions.
