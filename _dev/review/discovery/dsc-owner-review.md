# Independent owner review of public discovery

I ran the integrated package with CPython 3.12.14 on Linux. The original probes, generated projects, disposable profiles, full reports, invoices and logs are in `/tmp/dsc-owner-review.WRkyaaYZ`. Two independent drivers import the public APIs and one published fixture. They run entirely offline. Values in dollars below are simulated counters. No external provider or deployment was used.

## Results before correcting the scope message

| Scenario | Session outcome |
|---|---|
| DSC-077, DSC-048, DSC-049 | With seed 19391 the first two text variations gained zero. The first qualified change was build-index-test at round 8 and $18. Accuracy rose from 80% to 88%. Combining interventions raised this to 90% on both independent verification and audit. All 100 audit cases had preserved behavior, mean cost stayed at $0.01 and p95 latency stayed at 23 ms. Premium gained 20 points on development but failed its protections. The active version stayed unchanged. |
| DSC-048, DSC-050 | Changing the underlying failure to reasoning switched the first successful method to build-context-test. The exhausted control ended with low_value after seven probes for $14 and exported no change. |
| DSC-046 | The primary run withheld a numeric ceiling. It exposed conditional forecast bands, backtests and a $5 refinement with a 2,500-use break-even. The same 0.002 expected gain at $1 per unit produced net −$3 at 1,000 uses and +$1 at 3,000 uses. Sparse history produced no asymptote. |
| DSC-047 | A nine-point exact integer domain for (x−2)²+7 established 7 with witness 2. The loose lower bound 5 reported a gap of 2. A lower bound of 8, the wrong witness, an arithmetic change and a timeout all failed qualification. |
| DSC-049, DSC-081 | In a separate small model a 99.5% development candidate failed verification. The 89% qualified incumbent survived. A failed audit, an unavailable baseline and a low-power sample all produced no-change exports. A 2-dollar grant was refused before any profile was created. Tampered bundle configurations were rejected. |
| DSC-050, DSC-051 | A scope review paused at $18. Declining expansion allowed only the reserved $1 audit and retained the 88% version. Approval continued under the same $140 cap and reached $67 total. Ordinary resume could not bypass scope review, a stale plan failed, a mutate-only caller was denied, and duplicate decisions after process restarts preserved spend. |
| DSC-050, DSC-051, DSC-081 | The normal run paused at 20 rounds and $67. A $4 approval missed the $5 minimum. A $74 approval exceeded the remaining $73. Both left $67 spent. A $5 approval ran exactly one more round including audit and paused at $72. Two overlapping processes using one approval charged once. One process received a target-lock conflict and a later retry succeeded with the same invoice. Refusing continuation persisted across restart and blocked revival. |
| DSC-051, DSC-081 | A timed-out operation left an unresolved invoice. Reopening in another process and settling the same $1 charge twice recorded $1 once. Conflicting settlement was rejected. |
| DSC-052 | Wrong target and artifact roots failed before charging. Explicit local activation plus fresh monitoring cost $3, reaching $70. A later protected regression restored the prior version for $72 total. Reopening reproduced the rolled-back report and the consumer received a no-change export. |
| DSC-053 | Nine public knowledge kinds plus a timeout survived a process restart with the same identities. The timeout remained invalid. A repeated nine-item import yielded nine items. Protected provenance and private label fields were rejected. |

The baseline run and replay were byte-equivalent as parsed JSON after restart, including receipts. The separate invoice reconciled $40 search, $13 confirmation, $13 verification and $1 audit. Its root is `f9dae15a274f4de3cecfd1498e6a6e58ceef09c2e78afb83960592f0377e2114`. The outcome root is `65808085ac4e2b1915b28b3734bc7f8adc75f805fe1cbddbec5147f3f8af95ca`. The original report is `index-start.json`. The control logs are `initial.log`, `scope.log`, `funding.log`, `duplicate*.log`, `local.log`, `pair.log` and `ctl.log`.

### Finding

The original `scope-start.json` said the selected architecture change required approval for $4 plus a protected $1 audit, then called that same change unfunded. The profile had $122 remaining, and approval succeeded. This was a reporting defect. No dispatch occurred before owner consent. See the follow-up verification below for the correction.

This is a focused integration review. It does not establish external effectiveness, population-wide accuracy, live billing, production safety, or exhaustive fault injection for every external boundary. The support goal measures simulated routing accuracy and behavior. It does not measure customer satisfaction.

## Reproduction commands

Run in a new scratch directory to preserve the first set of receipts. Each Python invocation below starts a new process. Only closed checkpoints are copied, creating mutually exclusive test branches.

```bash
work=$(mktemp -d /tmp/dsc-owner-recheck.XXXXXXXX)
cd "$work"
cp /tmp/dsc-owner-review.WRkyaaYZ/exercise.py /tmp/dsc-owner-review.WRkyaaYZ/controls.py .
export HOME="$work" TMPDIR="$work" PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
export PYTHONPATH=/workspace/libRSI:/workspace/libRSI/src
export PATH=/workspace/libRSI/.venv/bin:$PATH
python -B -u exercise.py start index index
python -B -u exercise.py reopen index index
python -B -u exercise.py start reason reason
python -B -u exercise.py start exhausted exhausted
python -B -u exercise.py start scope scope
cp -R scope approved
cp -R scope refused
for pass in 1 2
do
  python -B -u exercise.py reject refused scope
  python -B -u exercise.py approve approved scope
done
for branch in approved5 tiny large denied local duplicate
do
  cp -R index "$branch"
done
python -B -u exercise.py decline denied index
python -B -u exercise.py closed denied index
python -B -u exercise.py resume5 approved5 index
python -B -u exercise.py resume5 approved5 index
! python -B -u exercise.py resume4 tiny index
python -B -u exercise.py status tiny index
! python -B -u exercise.py resume74 large index
python -B -u exercise.py status large index
python -B -u exercise.py resume5 duplicate index > duplicate-a.log 2>&1 &
first=$!
python -B -u exercise.py resume5 duplicate index > duplicate-b.log 2>&1 &
second=$!
wait "$first" || cat duplicate-a.log
wait "$second" || cat duplicate-b.log
python -B -u exercise.py status duplicate index
python -B -u exercise.py resume5 duplicate index
python -B -u exercise.py activate local index
python -B -u exercise.py status local index
python -B -u exercise.py monitor local index
python -B -u exercise.py status local index
python -B -u controls.py create
python -B -u controls.py open
```

The exercise driver SHA-256 is `0bf3852a3882e7a8f70f3351375d1feeb294ea458e5f8decd4477a8a1ed04875`. The independent control driver SHA-256 is `c579d50c8dfefdc56a6bd833a57d4f59c08da226c925ef884aab094de1df5d58`.

## Follow-up verification of scope funding

After the original read-only review, the parent assigned a narrow source correction. The changed report uses the pending decision's chosen alternative, candidate digest, exact cost and preserved closing reserve. Only the selected option can have a funded scope review, and it still requires explicit consent. The status and approval gates remain independent of the presentation.

I reopened the original, pre-fix scope profile in a fresh process, without executing the pending action. Compare `scope-start.json` to `scope-status.json` in the scratch directory. The report now says “combine is funded at 5 dollars including the final reserve. It requires explicit owner consent before execution.” It preserves `authorized=false`, `requires_approval=true` and the exact scope plan digest. All receipts, the $18 settled amount and the outcome root remained unchanged.

The following commands use the same environment as above. The original profile directory is required to compare the pre-fix and corrected reports.

```bash
cd /tmp/dsc-owner-review.WRkyaaYZ
python -B -u exercise.py status scope scope
cd /workspace/libRSI
python -B -m pytest -q -p no:cacheprovider \
  tests/test_dsc_controller.py::test_dsc_051_interrupt \
  tests/test_dsc_interfaces.py::test_dsc_067_report \
  tests/test_dsc_interfaces.py::test_discovery_review_scope_transports \
  tests/test_dsc_interfaces.py::test_discovery_scope_funding_is_offer_specific_and_expires
```

Five tests passed, including approval and rejection across Python, CLI, HTTP and MCP, two candidates sharing a method name, exact funding including the closing audit and expired authority. Ruff and mypy passed for the three changed files, `src/librsi/discovery/insights.py`, `src/librsi/discovery/reporting.py` and `tests/test_dsc_interfaces.py`.
