# Historical test evidence

[Read the reconciliation code](historical_cases.py) or run it from a source checkout
with Python 3.12 or later. The default output is a summary. The second command
adds the tables for each test, criterion, run and exception.

```sh
python -IB docs/implementation/audit/historical_cases.py
python -IB docs/implementation/audit/historical_cases.py --details
```

Both commands read the [current reviews](reviews/) and retained records locally.
They need no Git history, project imports, test collection or network access.
They do not run any archived tests or establish present behavior.

## Which runs count

The 19 JUnit reports dated 2026-12-13 UTC record **10,240 executions** with
10,238 passes, two failures, zero errors and zero skips. This total counts each
observation, including repeated tests across Python versions and focused reruns.

| Set | Reports | Commands, revisions and input hashes |
| --- | ---: | --- |
| Earlier session checks | 2 | [Commands and base](../session-recheck.md#reproduce), [receipts](../session-integrated.json), [screen](../session-screen.sha256) and [integrated](../session-integrated.sha256) inputs |
| Discovery | 4 | [Commands and revision](../discovery/qualification.json), [inventory](../discovery/inputs.sha256) |
| Exchange | 13 | [Commands and base](../exchange/qualification.json), [compatibility](../exchange/evidence/compatibility.sha256), [integrated](../exchange/evidence/integrated.sha256), [preparation](../exchange/evidence/preparation.sha256) and [final](../exchange/evidence/inputs.sha256) inventories |

The checker pins the receipts and validates the compressed and uncompressed
JUnit bytes, the input manifest for each run and each recorded log where supplied.
It checks case identities, outcome counts and reported failures against the
receipts. A base commit alone does not identify local changes. Use the run's
manifest hash to distinguish those inputs. The second session report has no
separately attested Python version.

The [integrated Exchange report](../exchange/evidence/full.xml.gz) had 2,216
passes and two failures. The adoption case expected budget exhaustion and got
inadequate evidence. The calibration case expected qualification and got no
eligible proposal. The [paid setup](../exchange/evidence/fix.xml.gz) and
[screening](../exchange/evidence/screen-3.12.xml.gz) corrections have separate
focused results. [Both cases passed against the installed wheel](../exchange/evidence/wheel.xml.gz).
[The original review](../exchange/README.md#release-evidence-and-limits) records
that there was no second full run. Neither correction changes the earlier result.

## Reading the tables

`inspect(items)` accepts the criterion dictionary from `plan.compile_plan()["items"]`.
All paths are repository relative. A fragment after a JSON path denotes a JSON
Pointer. The returned tables share run identifiers.

- `runs` includes report timestamps, commands, receipt paths, interpreter details
  where recorded, JUnit paths and input hashes.
- `tests` uses the exact file and pytest class/function name. The one reviewed
  [imported case](../../../tests/dsc_learning_scenario.py) is linked to its
  [collector](../../../tests/test_dsc_scenarios.py) only for the recorded wrapper
  digest. The selected run is the latest JUnit start time containing that selector,
  with ties broken by the last lexicographic run identifier. This rule ignores
  outcome and file similarity. An absent selector has no observed outcome.
- `history` on each test counts every outcome per run. The selected report supplies
  the parameter IDs and case count. A mixed result remains mixed. For example,
  the support-agent check has three cases in Discovery fast and four in Exchange
  full. Counts never combine variants from different reports. Even a complete
  historical set cannot predict the cases collected today.
- `exceptions` gives the chronology for each exact node with a failure, error or
  skip anywhere in the archives, including nodes outside the current reviews.
- `items` counts references within each criterion. `test_same` compares the whole
  referenced test file. `source_same` requires equal SHA-256 hashes for **every**
  distinct path in that criterion's `source` list against the selected run's
  inventory. This includes documents, benchmarks and helpers when listed.
  `both_same` requires both comparisons on the same reference. These are byte
  comparisons, independent of the outcome. A known difference takes precedence
  over an unknown input. Both lists remain visible under `sources`. Missing files,
  unlisted inputs and empty source sets cannot establish equality.
- `summary` separates distinct test names, repeated criterion references and
  criteria for which every reference meets a condition. Empty criteria cannot
  satisfy an all-reference count.

A direct byte match leaves transitive imports, fixtures, environment, interpreter
and configuration unverified unless explicitly compared. Historical results
alone cannot qualify a new release, prove an entire acceptance condition or
establish that a current test passed or failed.
