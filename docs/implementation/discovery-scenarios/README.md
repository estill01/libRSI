# Controlled workflow observations

These files record execution of the local [public examples](../../discovery-workflow.md)
on Linux with CPython 3.12. They demonstrate decisions, charges, verification
and recovery in known environments. They are excluded from the seven-domain
[comparative study](../../discovery-studies.md). There was no enrollment of
users, external spending or production deployment.

| Retained observation | What to check |
| --- | --- |
| [Support](support.json) | The action that first raised 80% to 88% cost 18 simulated dollars cumulatively. The final 90% result passed the audit at 67. The reviewed continuation costs another 5 including a new audit. The decline and local activation are separate copies of the checkpoint. |
| [Changed cause and exhausted control](paired.json) | A change to reasoning becomes the first independent gain when the bottleneck moves. With no gain, the investigation spends 14 simulated dollars on diagnosis and exports no change. |
| [Project](project.json) | With seed 91723 the selector kept behavior on the supplied tests while mean comparison count fell from 81.6 to 23. No custom binding was needed for this supported idiom. Consumer replay and restoration are accounted for separately. |
| [Mathematics](math.json) | Both fixed experts won ten cases. The policy matched all 20 reference answers, including a fallback. Mean work fell from 97.8 to 73.05 units including dispatch. The diagnostic best assignment costs 71.9. The 1.15 gap concerns these two alternatives only. |
| [Repeated research](learning.json) | Six development runs, four matched runs, fallback and research effort cost 1,829 modeled credits. The fixture includes a useful transfer, a reversal, retirement and fresh qualification. |

## Reproduction

Start in the checkout with a development installation. Use a fresh directory
so that no prior authorization or claim is reused.

```bash
scratch="$(mktemp -d)"
python -m pytest -q tests/test_dsc_scenarios.py::test_dsc_077_support --basetemp="$scratch/panels"
python -I examples/discovery_project.py "$scratch/project" --seed 91723 > "$scratch/project.json"
python -I examples/discovery_math.py --directory "$scratch/math" > "$scratch/math.json"
python -I examples/discovery_learning.py > "$scratch/learning.json"
```

The support test writes both JSON records under its temporary panel directory.
The other three outputs are shown with consistent JSON formatting. The
examples were captured during integration. Times, opaque environment identities,
receipts, and artifact hashes can change between runs. Compare the measured
gates, choices and accounting. Use the integrated JUnit record for the results
on the pinned candidate and the separate isolated consumer checks for package
qualification. The input manifest binds all five examples. Preserve the
support fixture's independent accounts when constructing a different workload.
