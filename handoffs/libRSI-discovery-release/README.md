# Discovery candidate • consumer kit

Open [the decision report](report.html) offline. It contains the support timeline and the seven-domain comparison. Each CSV export uses the panel, comparator and horizon you select. The report is read-only.

## Which files to use

This is a local qualification of the existing 0.3.0 version. No package was published, no change was deployed and no live trial ran. Always use a clean environment. The wheel in this directory and the historical comparator have the same package name and version. Their hashes differ.

| File | Purpose |
| --- | --- |
| `librsi-0.3.0-py3-none-any.whl` | Candidate to install, SHA-256 `86ff423abc80a8d632dbf800ec7e430d574e4631cb7545bd9258907c8185ba07` |
| `librsi-0.3.0.tar.gz` | Candidate source distribution, SHA-256 `e81be2ddd2f7b2803b11a2d6a2f885aeab5658d5d0acd241de1309b8b87b1a9f` |
| `runtime.txt` | Locked runtime and service dependencies with hashes, exported from `uv.lock` |
| `installed-versions.txt` | Versions in the environment used for consumer qualification |
| `installed.json` | Plan, refusal, completion, pause, approval, invoice and client results |
| `install-check.json` | Installed file inventory and backend checks |
| `session-outcomes.json` | Reproduced legacy examples |
| `report/installed-*.json` | Four runs of the examples from the candidate source distribution |
| `inputs.sha256` | Inventory of the 1,087 tested files in the full implementation tree |
| `evidence/comparator/` | Historical wheel for checking the frozen study only. Do not install it as the candidate. |
| `evidence/*.log.gz` | Portable reconstruction, prior-wheel reproduction and isolated guide examples |

The implementation tree in the archive has the full test suite, original handoff, register, tracker, raw results and historical validation. The public source distribution intentionally omits test modules and internal implementation records. Follow references to `tests/` in the full tree.

## Check the kit and inspect the results

Run these commands in the **unpacked implementation archive**, next to `libRSI/` and `release-kit/`. The reference consumer uses CPython 3.12.14 on Linux. The project and support examples require working Linux seccomp and `libseccomp.so.2`. Use a fresh disposable environment. Dependency installation can use a local package cache or a package index.

```bash
sha256sum --check --quiet SHA256SUMS
kit="$PWD/release-kit"
src="$PWD/libRSI"
scratch="$(mktemp -d)"
python3.12 -m venv "$scratch/env"
py="$scratch/env/bin/python"
"$py" -Im pip install --require-hashes -r "$kit/runtime.txt"
"$py" -Im pip install --no-deps "$kit/librsi-0.3.0-py3-none-any.whl"
"$py" -Im pip check
"$py" -IB "$kit/verify.py" "$src" --outcomes
```

The verifier checks the candidate distributions against the source, reconciles the task and test records and regenerates the decision report in a temporary directory. The optional `--outcomes` flag recalculates the stored comparisons using SciPy without training a model, evaluating a candidate or exposing a new panel. The historical wheel is checked by content hash. The original work used the host inventories in the study records.

Run `"$py" -IB "$kit/evidence_checks.py" "$src"` to try the five consistency checks on a disposable copy. They cover a changed requirement, a changed historical conclusion, an unmeasured test, a missing study and an incomplete test receipt. The original tree stays untouched.

To exercise the installed public API and service clients, keep the variables above and run the following in the same shell. The local tools do not require a remote provider or credentials.

```bash
export LITELLM_LOCAL_MODEL_COST_MAP=True
export DSPY_CACHEDIR="$scratch/dspy"
mkdir "$scratch/source"
tar -xzf "$kit/librsi-0.3.0.tar.gz" --strip-components=1 -C "$scratch/source"
(
    cd "$scratch/source" || exit 1
    set -e
    "$py" -I tools/check_install.py
    "$py" -I tools/qualify_sessions.py --output "$scratch/legacy.json"
    "$py" -I tools/qualify_discovery.py --clients --output "$scratch/installed.json"
)
```

For individual scenarios, run just the example you need. The support command uses a disposable local activation and rollback. Omit `--activation` to stay with recommendations. The checks use simulated costs and separate evidence cohorts. The selector example only supports the documented Python subset. Other systems need registered host bindings.

```bash
"$py" -I "$scratch/source/examples/discovery_support.py" --activation --output "$scratch/support.json"
"$py" -I "$scratch/source/examples/discovery_math.py" --directory "$scratch/math" > "$scratch/math.json"
"$py" -I "$scratch/source/examples/discovery_project.py" "$scratch/project" --seed 91723 > "$scratch/project.json"
"$py" -I "$scratch/source/examples/discovery_learning.py" > "$scratch/learning.json"
```

Compare decisions, charges, protected metrics and recovery. Timings and local publication identifiers may vary. The installed checks used the service extra, including the locked HTTP client. The release guide's development extra also includes the service and test dependencies.

## Reproduce the distributions

Run `bash "$kit/rebuild.sh" "$src" "$scratch/rebuilt"` in an environment with the `build` frontend and `packaging`. The reference toolchain used Python 3.12.14, build 1.6.1 and packaging 26.4. The isolated backend uses setuptools 84.2.1 and wheel 0.48.0. GNU tar and gzip are required. Build isolation can fetch the pinned dependencies.

The script stages only the verified inventory, audits the initial distributions and normalizes the timestamps, ownership, file permissions and member order of the source archive. The release wheel is built from that archive. The original builds had identical payloads but varying archive times. Building directly from the private checkout also preserved mode 0600 on five wheel members. The normalized build sets public data to mode 0644 and uses `SOURCE_DATE_EPOCH=1797144790`. Only the normalized artifacts are candidates. Rebuilding with this script reproduced both distribution hashes.

The prior comparison uses commit `8d0c0ab87867e1f2ef6771af6d8874c66f26814d` and a different build epoch. When reproducing it from Git, follow `docs/discovery-studies.md` under `umask 077`, including the source extraction. The included historical artifact has SHA-256 `7f6b8738886fdd7fdd4640c3708d2e82456b5c9d4b7370766f723ef0f1da7bd9`.

## Optional offline interface checks

The two read-only browser checks use Playwright in a separate development environment with Chromium. They accept `--chromium /path/to/chromium` and do not open a service or use a signed-in browser.

```bash
python "$kit/report_check.py" "$kit/report.html"
python "$kit/tracker_check.py" "$src/docs/implementation/program.html" "$src/docs/implementation/program.json"
```

For the full measured revision and the distinction between local behavior, comparative effects and real-world outcomes, see `docs/implementation/discovery-verification.md` in the implementation tree.
