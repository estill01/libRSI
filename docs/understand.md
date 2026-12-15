# Map an application before measuring it

Use `understand` to find Python entry points, see which tests appear to
exercise them and decide what to measure. It reads local files without
importing the project, running a test, starting a service or contacting a
model. It grants no execution permission.

To see the first ten measurement ideas, use a trusted installation outside
the project. Omit `--human` to get JSON containing `root` and `map` for a
local agent. Each `--exclude` adds a relative glob.

```sh
python -I -m librsi inspect ./example --exclude customer_data --human
```

For example, consider a project directory containing these files.

```python
# selection.py
def highest(values):
    return sorted(values)[-1]
```

```python
# test_selection.py
from selection import highest

def test_highest():
    assert highest([3, 8, 2]) == 8
```

Run this from a trusted host with libRSI installed, outside the inspected
directory.

```python
from librsi.discovery.understand import understand

directory = "./example"
exclude = ("customer_data", "tests/confidential_*")
app = understand(directory, exclude=exclude)
print(app.root, app.entry_points)
for lead in app.opportunities:
    print(lead["path"], lead["line"], lead["reason"], lead["unit"])
print(app.questions, app.limits)
record = app.to_dict()
```

The example links `test_selection:test_highest` to `selection:highest`.
The first opportunity identifies a full sort followed by a single lookup
and suggests measuring comparisons. A single scan is worth investigating.
First check tie behavior and the exception for an empty input. Measure on
representative sizes and input orders, including nearly sorted inputs.
One small test gives little information about those workloads.

## Reading the map

`ApplicationMap` is immutable. Its `root` fingerprints the serialized
`discovery.application-map.v1` record, which includes the underlying
inventory digest (`inspection_root`). The same included files and analyzer
produce the same map in another directory. A change to an included file
can invalidate the root even if the graph looks unchanged. Excluded files
and the execution environment are outside that identity.

* `components` lists functions, async functions and class methods by ID,
  relative path and one-based line. Each row links direct calls and the
  entries, tests and benchmarks that can reach the component.
* `scripts` lists console, GUI and Poetry declarations from
  `pyproject.toml`. An unresolved script has a null target. `entry_points`
  also recognizes common script guards, async launchers and route or
  command decorators. In the absence of declarations it can suggest a
  conventional entry name or a sole public function.
* `calls` lists call sites with loop depth and a zero-based UTF-8 byte
  column. The analyzer follows direct imports, aliases, relative imports,
  re-exports and some same-class calls. An `instance` link marks a
  [method on a locally constructed service](tuning-service.md). The map
  skips common built-ins.
  Computed receivers, dynamic imports, ambiguous bindings and external
  dependencies can leave the callee unresolved. Nested declarations and
  framework dispatch can hide additional work.
* `tests` and `benchmarks` separate direct targets from reachable targets.
  Test rows count assertion statements. Benchmark rows may identify a
  callback passed to a benchmark fixture. A clock can suggest seconds or
  nanoseconds. A null unit means the analyzer could not infer one.
  These links cannot establish which code runs or what the assertions
  verify. Review the indicated test before relying on it.
* `cases` lists locations, positional type names, keyword counts and
  expected types for supported literal assertions. `questions` flags
  uncertain mappings. `limits` records static caveats and truncation.

### How priorities work

Each `opportunities` row gives the component, first source location, signal,
reason, suggested unit, number of sites, evidence counts, score and rank.
The score orders measurement ideas. It has no units of time or savings.

| Base score | Signal |
| --- | --- |
| 6 | An await or possible I/O operation inside a loop |
| 5 | Nested loops, a loop calling another loop, sorting in a loop or selecting one end of a sort |
| 4 | Selecting a sorted prefix or repeating a simple calculation |
| 3 | A reduction over a list built for it or a membership check in a loop |
| 2 | A full sort |

One point is added for each category with a link to the component
(entry, test, benchmark) and for each additional site up to two. Ties use
path, line, signal and component ID. For example, a serial await may be
required by a rate limit or ordering constraint. A repeated expression
may invoke stateful operators. Verify assumptions before changing either.
Profile the original on a workload selected by the host and independently
check quality and costs after any proposed change.

The repeated-call signal counts source sites that could repeat a matching
call on the same path. For example, `len(rows) ** 2 if slow else len(rows)`
evaluates only one length, so those two sites alone contribute no signal.
The same rule applies to opposite arms of an `if` statement. A call in the
condition can repeat in either arm. A branch ending directly in `return` or
`raise` contributes no earlier calls to the following statements. The scan
does not prove path feasibility across separate conditions, loops, exception
handlers or other control flow.

## Opt into local examples

Only a host authorized to read the local test data should request its
values. Use the exact directory, exclusions and root of the reviewed map.

```python
from librsi.discovery.understand import literal_examples

examples = literal_examples(
    directory, "selection:highest", expected_root=app.root, exclude=exclude
)
args, kwargs, expected = examples[0]
```

This separate read rebuilds the map, checks the root and returns a tuple
of `(args_tuple, kwargs_dict, expected_value)` triples. Keep these raw
values local. A known component without eligible cases yields an empty
tuple. A stale root, unknown component or conflicting expectations for
the same recognized input raise `ValueError`. Conflicts suppress the
component's cases from the public map.

The supported form is a direct equality assertion, including reversed
equality or a direct `await` for an async target. The test must be an
undecorated top-level test function without parameters, with assertions
and optional initial imports or docstrings. The target must resolve to
an undecorated top-level function whose signature accepts the supplied
arguments and has at most 512 named positional or keyword parameters.
Fixtures, computed data, unpacking and indirect assertions are
outside this subset. Arguments and results can be null, booleans, bounded
integers, finite floats, strings, lists, tuples and dictionaries with
unique string keys. No expression evaluator runs.

Treat cases as untrusted regression examples. Compare them with the
original in a separately authorized environment. They can be incomplete,
stale or biased. Keep independent evaluation data separate and collect
fresh measurements for any claim of improvement.

## Boundaries

The map reuses the project inventory's file allowlist, content filters,
relative exclusion patterns and descriptor-relative reads. Use a stable
local directory on a platform supporting those reads. Symbolic links,
multiply linked files and special files are excluded. A symlink in the
supplied directory path is rejected. The map omits literal argument and
result values, source text and absolute paths. Relative paths, names,
locations and digests are visible. Filters cannot recognize every secret.
Exclude sensitive directories before inspection and review metadata
before sharing it.

Inventory limits include 4,096 directory entries, depth 32, 512 KiB per
file and 16 MiB total. Relative paths must be printable and fit in 512
UTF-8 bytes. Component identifiers must fit in 384 bytes. The analyzer
allows up to one million Python syntax nodes, 8,192 definitions, 4,096
script declarations, 32,768 recorded call sites and 4,096 distinct cases.
Each case permits 32 arguments and 8,192 syntax nodes. Literals
are bounded to depth 12, 256-bit integers, 4,096 UTF-8 bytes per string,
4,096 elements per sequence and 128 keys per dictionary. Use a smaller
directory or additional exclusions if a budget is exceeded.

Import resolution stops after 16 steps. Reachability stops after 12 hops,
512 definitions per traversal or 65,536 transitive links overall. The map
shows up to 128 opportunities. Static inspection can miss code that runs
only under special environments, generated modules, plugins or native
extensions. A missing link is inconclusive.

## Use the map for an experiment

The [project tuning example](tuning-project.md) binds an already loaded
function to an inventory, preserves literal examples as correctness checks,
ranks measured operations and runs a bounded local comparison. For other
languages and package manifests, see [mixed workspace inspection](tuning-workspace.md).
