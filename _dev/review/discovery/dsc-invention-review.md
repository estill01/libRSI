# Independent B39 and B41 review before corrections

I used a fresh, local directory with the checkout read-only. All five Python blocks in the invention and routing guides executed together in document order, using a separate process per guide. The invention proposal callback is an integration snippet. Defining it alone does not exercise its development view. The focused tests also exercise its composition primitive. I did not run a provider, sealed workload, or full suite.

## Commands

```bash
cd /tmp/dsc-invention.eTM0VI
export ROOT=/workspace/libRSI PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=$ROOT/src:$ROOT PY=$ROOT/.venv/bin/python
export TMPDIR=$PWD HOME=$PWD XDG_CACHE_HOME=$PWD/cache
# Extract each guide's fenced Python blocks into invention.py and routing.py.
"$PY" -B - <<'PY'
from pathlib import Path
from os import environ
import re
for name in ('invention','routing'):
    text=(Path(environ['ROOT'])/'docs'/f'discovery-{name}.md').read_text()
    parts=re.findall(r'```python\n(.*?)\n```',text,re.S)
    Path(name+'.py').write_text('\n'.join(parts)+'\n')
PY
"$PY" -B invention.py
"$PY" -B routing.py
"$PY" -B -m examples.discovery_math --directory math-profile | tee math.json
"$PY" -B -m pytest -p no:cacheprovider --basetemp="$PWD/test-temp" -q "$ROOT/tests/test_dsc_invention.py" "$ROOT/tests/test_dsc_routing.py" "$ROOT/tests/test_dsc_scenarios.py::test_dsc_079_math" | tee tests.log
"$PY" -B graph.py
"$PY" -B promotion.py
```

All commands exited 0 on the reviewed inputs. 12 focused nodes passed in 2.09 seconds. graph.py and promotion.py are independent public-API checks kept in the temporary directory. The unsafe paths described below should raise after the corrections.

## Findings

1. DSC-028. Graph.validate_replacement traced producing stages, losing independent input names and sibling output ports. A graph with actual=raw.z and reference=$.reference rejects the wrong answer x+1 for x=1, reference=10. edit(rewire={'raw.z':'$.reference'}) passes artifact reconstruction and returns the hidden reference 10. A shared multi-output stage has the same issue when the answer is rewired directly to its reference-only output. Track the transitive ports as well as stages of both paths. Preserve genuinely shared inputs.
2. DSC-026 and DSC-031. A current approved architecture with exit=9 correctly excludes moving to parameter within available=1. A changed current v2 exit=0 gets excluded itself, but the adviser still prices moving to parameter at zero. Validate the current grant before pricing other choices. The adviser is pure and this defect alone makes no ledger charge.
3. DSC-040 and DSC-041. Router artifact validation prevents removing a mandatory proof. Direct qualification accepts a cost improvement of one compute unit when the candidate is the same expert with that proof removed. Check policy-wide mandatory checks against the incumbent before comparing observations.
4. DSC-041 and DSC-042. A fully successful policy qualifies. A different policy with a protected subgroup regression is rejected. RouteMonitor.register(replace(good,policy=bad.policy),...) selected the failed policy using the other result's summaries. Bind all qualification inputs and results with a checked content digest in addition to the host's existing authentication obligations.
5. DSC-041 documentation. The guide's accuracy.minority key alone applies the criterion to the entire cohort. In this fixture that passes at 90% despite 0 of 1 in the minority. Require explicit subgroup scope in the example. Preserve arbitrary dotted metric aliases.

## Evidence and limits

The independently constructed ten-case census in promotion.py rejected the minority loss with explicit scope, a coverage decline and a p95 regression even where overall accuracy increased. The successful candidate passed all constraints. RouteMonitor refused the genuinely rejected qualification. No external policy was activated.

DSC-079 completed with 22,695 compute units. The cheaper capped method failed correctness on development. The recommended dispatch threshold was 3. The active configuration stayed direct. All 20 audit requests passed the original integer math.comb check including one fallback. Each fixed solver won 10 cases. Mean units were 97.8 direct, 100.2 reduced and 73.05 routed including dispatch. The diagnostic hindsight minimum was 71.9 and the gap 1.15. This supports a finite-panel work claim only. The example uses session qualification against the direct incumbent. It does not establish power on an unseen population, superiority over arbitrary routers, or a timing or deployment claim. DSC-041 separately checks the three-control API.

## Corrections after the independent review

Following separate approval, I changed only src/librsi/discovery/{_architecture.py,_spaces.py,_routing_evidence.py,routing.py}, tests/test_dsc_{invention,routing}.py and docs/discovery-routing.md. The graph now traces both stage and port reachability. The transition adviser validates the authority's current space before using its prices. Routing qualification preserves the incumbent's mandatory checks. A private digest of the full comparison freezes a qualification across dataclass copies and monitor use. The monitor rejects reports assembled without that digest. Existing serialized report and policy structures retain their identities. The host must still authenticate all submitted evidence. Dotted aliases remain legal for aggregate metrics, with explicit group filtering illustrated in the guide.

All 16 scoped tests passed in 2.43 seconds and again in 4.63 seconds under branch coverage. The targeted four runtime files reached 95% overall. All six Python files passed Ruff lint, format check and mypy. I re-extracted and executed the updated three Python blocks per guide.

```bash
files=( "$ROOT/src/librsi/discovery/_architecture.py" "$ROOT/src/librsi/discovery/_spaces.py" "$ROOT/src/librsi/discovery/_routing_evidence.py" "$ROOT/src/librsi/discovery/routing.py" "$ROOT/tests/test_dsc_invention.py" "$ROOT/tests/test_dsc_routing.py" )
"$ROOT/.venv/bin/ruff" check --no-cache "${files[@]}"
"$ROOT/.venv/bin/ruff" format --check --no-cache "${files[@]}"
"$PY" -B -m mypy --cache-dir "$PWD/mypy" --config-file "$ROOT/pyproject.toml" "${files[@]}"
"$PY" -B -m pytest -p no:cacheprovider --basetemp="$PWD/test-new" -q "$ROOT/tests/test_dsc_invention.py" "$ROOT/tests/test_dsc_routing.py" "$ROOT/tests/test_dsc_scenarios.py::test_dsc_079_math"
export COVERAGE_FILE=$PWD/coverage-data
"$PY" -B -m coverage run --branch --source="$ROOT/src/librsi/discovery" -m pytest -p no:cacheprovider --basetemp="$PWD/test-cov" -q "$ROOT/tests/test_dsc_invention.py" "$ROOT/tests/test_dsc_routing.py" "$ROOT/tests/test_dsc_scenarios.py::test_dsc_079_math"
"$PY" -B -m coverage report -m "${files[@]:0:4}"
```
