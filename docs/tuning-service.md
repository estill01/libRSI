# Follow a request through a Python service

A request handler often constructs a service, calls a method on each row
and spends most of its time in a smaller function. Use the [application
map](understand.md) to find that path before selecting functions for a
[trusted replay](tuning-scout.md).

For example, save this as `billing/app.py`.

~~~python
def largest(values):
    return sorted(values)[-1]


class Service:
    def detail(self, values):
        return largest(values)


def run(requests):
    if not requests:
        return []
    service = Service()
    return [service.detail(row) for row in requests]
~~~

With libRSI installed, run `python -I -m librsi inspect ./billing --human`.
The report suggests comparing a full sort with a single scan. To see how
the entry point reaches the calculation, inspect the JSON or use Python.

~~~python
from librsi.discovery.understand import understand

app = understand("./billing")
for call in app.calls:
    if call["callee"]:
        print(call["caller"], call["kind"], call["callee"])
leaf = next(row for row in app.components if row["id"] == "app:largest")
print(leaf["reachable_from"], leaf["tested_by"])
~~~

The `instance` link connects `app:run` to `app:Service.detail`.
A `direct` link connects that method to `app:largest`. A test or
benchmark that calls `run` can now reach both. The constructor itself
remains unresolved. These are possible paths. No code ran, and the map
cannot say whether the sort dominates the workload, whether a test checks
ties or how an empty row should behave.

## Which calls qualify?

The map follows a plain class defined in the inspected project, including
one accessed through a module-level import or re-export. It recognizes
`Service().detail(row)` or a local name assigned once in the outer
function body before its use. Every reference to that local must be a
recognized method call. A method can appear in a loop or an eager
comprehension. Both the constructor and method must accept the visible
arguments, with at most 32 explicit arguments each and no unpacking.

An optional docstring and one or more early exits can precede construction.
In the example, every request that passes the empty-input check constructs
the same service. Each leading `if` must have no `else` and contain a single
`return` or `raise`. The map checks these guards for ambiguous bindings and
dynamic lookups. It infers no instance links inside them. A guard after
another statement, a condition with `and` or `or`, or a conditional expression
in the caller still prevents instance links.

The scan deliberately leaves many paths unresolved. Examples include
inherited or decorated classes, custom attribute lookup, conditional
construction, reassignment, escaping aliases, nested scopes, generic
callers, generator expressions and dynamic calls. Hidden mutations and
runtime substitutions can still invalidate a link. The scan indexes each
plain class once and uses the map's existing syntax, import, call and
reachability limits.

These links grant no replay permission and yield no extra literal examples.
For a stateful service, choose an already loaded, synchronous, module-level
function you trust to replay, or provide a [controlled operation](tuning-operation.md).
Measure the full request separately before considering a change.
