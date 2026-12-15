# Inspect an application before choosing an experiment

Start with a local directory you have permission to inspect. With the
[server extra](../../../observatory.md) installed, run the following
from outside that directory.

```sh
librsi observe --read-only --map-project ./shop --workspace ./observations
```

`--map-project` authorizes one bounded inspection at startup and local
display of the resulting structure and measurement leads. The host
uses [workspace](../../../tuning-workspace.md) and its Python analyzer.
It imports no application module, runs no script, collects no new
activity and contacts no service for the map. Browser requests only
read the snapshot. Restart the host to inspect a changed project.

| Evidence | How it got there | What it establishes |
| --- | --- | --- |
| Component or lead | Static Python analysis or selected Node, Cargo and Go declarations | A possible measurement boundary or a question worth testing. Links to tests do not establish execution or coverage. |
| Measured activity | An existing window of host counters explicitly passed to `ProjectMap` | Relative demand in that window. Even a large share does not predict a saving. |
| Registered live target | Independently authorized by the host | An adapter can propose a governed experiment. The map confers no permission to invoke it. |

`--project` separately registers the specific Python selector comparison.
`--factory` imports a trusted host integration. Neither is required for a map.
Read-only mode rejects both. To investigate a measured lead, use its
private ID in [an approved host workflow](README.md), prepare a bounded
trial and review the [resulting live evidence](observer.md).

## Choose what the operator sees

Default labels such as **Python function 2** give no source names.
Ordinals identify the same component across the component, lead and
activity lists in one snapshot. Multiple leads can refer to a single
component. Do not use ordinals as persistent IDs across inspections.

For more descriptive captions, find the actual IDs **locally**.

```sh
librsi inspect ./shop --workspace --human
```

The private report can contain names and paths. Omit `--human` for JSON.
Read `map.application.components[].id` for Python and `map.targets[].id`
for other declarations. For example, a shop containing the function
`search` in `purchases.py` and a Node benchmark in `web/package.json`
might have the following reviewed `captions.json`.

```json
{
  "purchases:search": "Match order records",
  "node:web:script:bench": "Batch benchmark"
}
```

```sh
librsi observe --read-only --workspace ./observations \
  --map-project ./shop --map-labels ./captions.json
```

Use only captions suitable for display to every authorized viewer. They
may reveal private meaning. Keep the file separate from project data.
The operator must explicitly supply it. A regular unlinked file up to
1 MiB can contain up to 4,096 distinct mapped IDs. Each caption is
nonblank printable text of up to 96 characters without slash, backslash
or angle brackets. Unknown IDs, invalid captions and duplicate JSON keys
fail startup. The separate `--labels` option covers watched journal records.

## Include an existing activity window

A Python host can supply approved aggregate measurements when creating
the service. The following example assumes `window` is an existing
`librsi.tuning.Activity` with counters keyed by private map IDs and that
`owner` is the current `Observatory` supervisor.

```python
from librsi.observatory.application_map import ProjectMap
from librsi.observatory.service import Service

def for_operator(owner, window):
    snapshot = ProjectMap(
        "./shop",
        labels={"purchases:search": "Match order records"},
        activity=window,
        exclude=("fixtures", "archive"),
    )
    return Service(owner, application_map=snapshot)
```

Use a completed, comparable window from the inspected revision. The
host is responsible for that association. Only the host can supply
measurements. No browser upload or automatic profiling is available.
The CLI map has `measured=null`. A supplied window can have no eligible
rows, which is distinct from the absence of a window.

The existing `Workspace.rank` requires at least **three outer calls**
for each displayed operation. `calls` excludes recursive entries and
`recorded_calls` includes them. Automatic ranking uses each operation's
largest supported fraction of elapsed time, work or failures. The
failures signal requires at least two failures on that operation. Divide
its `elapsed_ns`, `work` or `failed` by the corresponding `signal_total`
to check `share`. The denominator includes recorded activity below the
threshold and unmapped operations. A 60% time share and a 60% work share
can coexist. Shares across different signals cannot be added. Nested
measurements can also overlap.

`dropped` counts calls omitted by the activity collector, for example
when a counter or operation limit is reached. A positive count signals
incomplete evidence. Collect a representative window before acting on
it. Displaying these aggregate counts and totals can disclose information
even about undisplayed work. Review the entire window before authorizing
publication.

## Boundaries and verification

* The scanner requires descriptor-relative filesystem access. It refuses
  linked roots and skips linked files. It considers up to 16,384 directory
  entries through 24 levels, 4,096 Python files within 16 MiB, and 128
  foreign manifests within 4 MiB. Choose a narrow root. Exclude sensitive
  files explicitly when using the Python interface. Filtering is imperfect.
* The map reports Python functions and methods plus declared foreign
  operations as components. Entries, tests and benchmarks include both
  Python findings and corresponding foreign declarations. `manifests`
  counts recognized foreign projects. Native scanners can already have
  omitted material. Inspect `limits` even when `truncated` is false.
  The display caps each list at 32 entries and sets `truncated` when a
  list exceeds that cap. A measured row can refer to a component outside
  the displayed component list.
* Check `GET /api/status` for `features.application_map`. The distinct
  `application.targets` count covers live registrations. Without an
  approved map, `GET /api/application-map` is unavailable. When enabled,
  the endpoint takes no arguments and returns `librsi.application-map/v1`.
  It withholds source, paths, script bodies, test values, host IDs and
  private inventory digests. The endpoint does not grant execution.
* Remove `root` from the response and compare it to
  `librsi.observatory.contracts.digest` of the remaining object using a
  parser that preserves integer precision. This checks consistency of
  the published snapshot. It cannot authenticate measurements or identify
  the original project revision.

Run the [focused checks](../../../../tests/test_observe_application_map.py)
using a server-enabled development installation.

```sh
python -IB -m pytest -q -p no:cacheprovider tests/test_observe_application_map.py
```

## How to read the map

Use **Application map** on the workspace rail. The link appears only
when the owner has selected a project. **Measurement leads** suggests a
test and what to count. **Observed demand** is the host-supplied window,
when available. **Components** lets you look up the same number and
inspect links in the other direction. An empty inspection, a host without
counters and a supplied window with too few calls have distinct explanations.
Review **Limits and provenance** before downloading the aggregate.

The [browser check](../browser.py) with `--only mapping` exercises both
the CLI and an [embedded host](../workspace_host.py). It checks that
opening the map and reloading it after a project edit reads the original
snapshot. A module that would write a marker on import is left untouched.
The counter fixture includes nine dropped calls, two recursive entries and
a pair of operations with the same 60% share in different units.
