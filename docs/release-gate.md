# 0.3.0 release gate

Status: MIT selected; technical candidate validation in progress; publication is not
authorized.

## Candidate invariants

- The wheel and source agree on the [computational dependencies](dependencies.md),
  interpreter range and reviewed backend versions. The hash lock covers the complete
  public resolution. Importing the package leaves computational and transport
  backends unloaded.
- public extras contain only published third-party requirements and no Git/path URL;
- exact utils producer artifacts are CI-only inputs, never embedded or required by the
  wheel, sdist, examples, or dependency metadata;
- `librsi.__version__`, project metadata, wheel metadata, sdist directory, provider
  identity, and runtime-manifest component version agree on `0.3.0`;
- `librsi.__all__` has no duplicates or missing attributes and retains the executable
  `0.2.0` compatibility fixture;
- wheel contains every package, `py.typed`, JSON schema/compatibility artifact, and all
  three console entrypoints;
- sdist contains README, changelog, public docs, migration guide, decision packet, and
  executable examples;
- source, wheel, and sdist contain the exact MIT text; project and wheel metadata use
  `License-Expression: MIT` and omit the superseded license classifier;
- both examples and all three entrypoint help paths execute through an isolated wheel
  installation with the checkout excluded from `sys.path`.

## Required evidence

Ruff, formatting, mypy, full branch-covered tests, wheel/sdist audit, installed examples,
independent semantic review, exact-head CI across Python 3.12–3.14, and merge evidence
must all pass. Artifact hashes and the final license posture are recorded only after the
candidate tree and direct-user license choice are frozen.

PyPI publication, GitHub Release creation, release tagging, deployment, and announcement
remain outside this gate and require separate authority.

## Reproduce the offline consumer check

Build from the candidate checkout and audit both distributions before
unpacking. The audit checks every packaged module and schema against the
source, verifies example and documentation bytes, and checks the licensed
study inputs against the reviewed inventory. It rejects duplicate members,
archive links, unexpected payloads and changed historical evidence.

```bash
release="$(mktemp -d)"
export SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
python -m build --outdir "$release/dist"
python -m tests.block26_release_audit "$release/dist" --license MIT
python -m venv "$release/env"
py="$release/env/bin/python"
uv export --locked --extra dev --no-emit-project > "$release/requirements.txt"
"$py" -m pip install --require-hashes -r "$release/requirements.txt"
"$py" -m pip install --no-deps "$release"/dist/*.whl
"$py" -m pip check
mkdir "$release/source"
tar -xzf "$release"/dist/*.tar.gz --strip-components=1 -C "$release/source"
cd "$release/source"
"$py" -I tools/check_install.py
"$py" -I tools/qualify_sessions.py --output "$release/session-outcomes.json"
"$py" -I tools/qualify_discovery.py --clients --output "$release/installed.json"
```

Use Linux with `libseccomp.so.2` available. The development lock above
provides the service clients and `httpx` for in-process HTTP and MCP checks.
For a runtime-only installation omit `--extra dev` and `--clients`. No
network connection is needed after dependency installation. The discovery
check invokes the installed CLI, refuses a stale approval before work,
reopens a paused investigation, checks an idempotent continuation and
reconciles its invoice. A separate case rejects a tempting change that
violates the tail latency constraint. The check also runs `examples/discovery_project.py` in a
clean scratch directory with regression seed `4223219` to measure a
selector rewrite and validate the
consumer's rollback. The observations cover these controlled fixtures only.
This local verification leaves publication and deployment to a separate
decision.

## Exchange follow-up

The source distribution includes the [Exchange guides](exchange.md),
[Linux unit](../deploy/exchange/librsi-exchange.service) and
[executable sharing example](../examples/shared_learning.py).
The wheel ships the API, CLI and the three reviewed static assets. Local
databases, credentials and operator snapshots are outside the distribution.
The installed check verifies an empty private registry and optional imports.

With the server extra, run `"$py" -I examples/shared_learning.py --http` from
the extracted distribution. Inspect `internal_reports`, `external_reports`,
the replay attribution and the hold after the counterexample. Run the
[optional browser check](testing.md#exchange-and-review-follow-up) against
the same wheel. Keep these outputs and artifact hashes distinct from the
archived discovery candidate even when the development version is unchanged.
