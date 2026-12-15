# Find a measurement boundary in a mixed project

Start with the local directory you are authorized to inspect. A workspace
report puts Python functions and selected Node, Cargo and Go declarations
in one place. It never imports application modules, calls a package manager,
runs a script or contacts a service.

```bash
librsi inspect ./shop --workspace --human
```

Omit `--human` for JSON. Use `--manifests-only` in place of `--workspace`
to skip the Python source scan. Review `limits` before selecting a target. A script
named `test` might only print a message. A benchmark declaration says nothing
about its inputs or whether it has ever run.

## Connect existing measurements

Suppose `shop/web/package.json` declares a script called `test:unit` and
`shop/catalog/Cargo.toml` declares a bench named `lookup`. Use the returned
IDs verbatim as the keys for aggregate counters from a trusted local run.
The numbers below illustrate one observation window.

```python
from librsi.tuning import Activity, workspace

report = workspace("./shop", exclude=("archive", "fixtures/*"))
for item in report.targets:
    print(item["id"], item["kind"], item["path"])
for limit in report.limits:
    print(limit)

activity = Activity()
activity.record_total("node:web:script:test:unit", calls=8, elapsed_ns=750_000_000)
activity.record_total("cargo:catalog:bench:lookup", calls=8, elapsed_ns=250_000_000)

for lead in report.rank(activity, focus="time"):
    print(lead.component, f"{lead.share:.0%}", lead.observed["calls"])
    for hint in lead.leads:
        print(hint["path"], hint["reason"])
```

In this example the Node task accounts for 75% of recorded time. Measure setup
separately from test execution on the same cases before deciding what to change.
The share does not predict a saving. An empty activity window produces no
recommendation. The default minimum is three calls per operation.

* Keep units and observation windows comparable. Avoid summing overlapping
  timings from nested operations when interpreting elapsed time.
* `record_total` accepts optional `work` and `failures` counters. Check its
  boolean result and `activity.snapshot()["dropped"]` for missing observations.
  Aggregate counters cannot establish tail latency. Use individual
  `activity.record(...)` samples for `focus="tail"`.
* `report.rank` returns only recognized IDs. Other recorded operations still
  contribute to the denominator. Use `activity.rank(application=report)` to
  include additional host-defined operations as well.
* Keep a report and its measurements together. Start a fresh window on a
  revision change. A counter name alone cannot identify which code ran.

## What the report recognizes

`report.projects` describes non-Python manifests. `report.targets` gives their
measurement keys. The directory is relative to the selected root, with `.` for
the root itself. Identical names in different subprojects stay separate.

| Input | Example ID | Interpretation |
| --- | --- | --- |
| Node `package.json` | `node:web:script:test:unit` | Recognizes scoped package names, local `main` and `bin` declarations, and scripts starting with `test`, `tests`, `bench`, `benchmark`, `benchmarks`, `start`, `dev`, `serve`, `check`, `lint` or `build` as a complete colon-separated segment. It omits command bodies and lifecycle hooks. |
| Cargo `Cargo.toml` | `cargo:catalog:bench:lookup` | Recognizes a named package, `[lib]`, and explicitly named `[[bin]]`, `[[test]]` and `[[bench]]` targets. A virtual workspace contributes no runnable target. Implicit Rust targets and features are unresolved. |
| Go `go.mod` | `go:orders:module`, `go:orders:entry:cmd/api`, `go:orders:test:handlers` | A simple unquoted module directive supplies the final name. `main.go` and `*_test.go` supply directory hints for the nearest module. The scanner never opens Go source or infers particular benchmark functions. |
| Python `*.py` and `pyproject.toml` | `index:top` | `report.application` holds the optional static Python map, including functions, tests, benchmarks and measurement leads. Python IDs keep their existing form. Set `python=False` on `workspace` for a manifest-only scan. |

A named Node or Cargo package without recognized targets supplies an aggregate
package ID. Use it only if your measurements correspond to that boundary.
The scanner visits local subdirectories directly. It never follows paths
from workspace membership, dependencies, imports or declared entry points.

To investigate a registered operation, give [prepare_operation](tuning-operation.md)
the same report, an explicit implementation version and a host callback.
The supplied JavaScript example validates both the decoded data and the
amount of work saved.

## Scope, identity and privacy

The scanner uses descriptor-relative access on supported systems. It rejects
symlinked roots, skips linked files, hidden directories, common dependency
and build trees, sensitive names and caller exclusions. It screens allowed
file contents for common credential patterns before parsing. This is a
conservative filter. Exclude confidential paths explicitly, especially where
sensitive content might occur in ordinary-looking files. Review project names,
relative paths and target names before sharing a report.

One traversal admits up to 16,384 directory entries through 24 directory
levels. Directory segments use a limited ASCII character set and the relative
directory path can contain up to 144 characters. The scanner allows 128
foreign manifests, 256 KiB each, 4 MiB in total and up to 1,024 target IDs.
Python has a separate allowance of 4,096 files, 512 KiB each and 16 MiB total.
If the Python analysis exceeds its budget, the report can still contain
foreign targets. Select a smaller root or use relative exclusion globs to
narrow a partial scan.

`report.root` binds the mixed report. Each accepted manifest contributes a
SHA-256 revision, so a script body change can alter the root without exposing
the command. This does not fingerprint foreign source code or prove which
revision produced an observation. `report.application.root`, when available,
identifies only the Python projection of this inventory. It excludes locks and
data files and can differ from `understand(path).root`. For APIs that require
the standalone Python map, obtain that map with the same path and exclusions
the API will use. Do not interchange these identities.
