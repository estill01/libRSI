# Python and computational dependencies

## Migrating a checkout

Use CPython 3.12, 3.13 or 3.14. JAZ requires Python 3.12 or newer and GEPA
0.1.4 requires an interpreter earlier than 3.15. For a Python 3.11 consumer,
create a separate environment and run its recorded compatibility fixtures before
moving traffic. Keep the old environment and a snapshot of the profile for
rollback. Installing into the new environment alone does not modify profiles.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install .
python -m pip check
```

The base installation now includes numerical, symbolic and language-model
libraries. This increases download and disk costs. Backend imports stay lazy
when importing `librsi` and displaying CLI help. A backend can also pull in
transitive dependencies such as MCP and the OpenAI SDK through LiteLLM.
Use the named service or provider extras to request their supported versions
explicitly. Installing these libraries supplies no model credentials or
authority to spend money or apply changes.

## Computational choices

| Work | Implementation and compatibility decision |
| --- | --- |
| Exploratory programs and reasoning | The distribution is `jaz-lang` (import `jaz`). DSPy and GEPA are first-class program and optimizer choices. Keep reasoning requests and provider response validation at the libRSI boundary. |
| Numerical methods | Use NumPy and SciPy for array computations, inference and optimization. Version 2 of the paired Student interval uses SciPy. Version 1 retains its original numerical inversion for exact historical replay. Independent intervals retain the declared multiplier and arithmetic. |
| Search and modeling | Optuna supplies adaptive samplers. scikit-learn supports fitting and prediction. Use the search interface for custom strategies and the common evaluation contract for comparing them. |
| Symbolic procedures | SymPy supplies algebra and Z3 supplies constraint checks. Keep variable declarations, domain restrictions, verification results and target identities in the host contract. |
| Graph operations | The standard library orders dependencies. NetworkX is installed and supplies an independent reference in tests. Production scheduling does not import it. |

A host can supply a reasoning backend, search strategy, procedure, development
fitter or symbolic rewrite. The [computation review](computation-review.md)
maps each dependency to the public interface, shows how to provide a solver
and describes the independent checks that stay fixed. Record the implementation
and environment whenever either can change a result. Give changed strategies
new versioned names when resuming from a checkpoint. A successful import or
optimizer proposal does not qualify an improvement.

## Reproducibility

`pyproject.toml` specifies compatible ranges for normal installs. The repository
pins the release builders and records exact public package versions, platform
markers and artifact hashes in `uv.lock`. The lock accounts for NetworkX 3.7's
exclusion of Python 3.14.1. Use the following from a fresh environment for the
same public runtime as CI.

```bash
python -m pip install uv==0.13.9
uv export --locked --no-emit-project > .venv/runtime.txt
python -m pip install --require-hashes -r .venv/runtime.txt
python -m pip install .
python -m pip check
python -I tools/check_install.py
```

The last command requires a wheel installed into this environment. It checks
the import location, reports elapsed import time, rejects eager backend imports
and exercises the imports of all ten computational libraries. It also checks an
offline recommendation, the unchanged active baseline and persisted history. Keep timing
measurements separate from pass/fail thresholds because hosts vary.

For a reviewed upgrade, update the affected ranges in the project and release
audit together, run `uv lock --upgrade-package PACKAGE`, inspect the dependency
and hash changes, then run the [test and release checks](testing.md). CI checks
lock freshness, verifies artifact hashes, checks installed requirements and
runs against the locked versions. The ranges describe intended compatibility.
Future releases inside a range still need qualification.
