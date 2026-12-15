# Installation and timing results for 22ee979

[Build](build.md) · [Focused cases](observations.md) · [Offline checker](installed_candidate.py)

For the exact checker and scripts used here, use the full checkout at `d3fb39a`.
[Follow-up results](storage-results.md) use a different build and keep these observations intact.
These records use the same [wheel and source archive](evidence/build-22ee979.json).
To recheck the retained measurements without installing dependencies into another
environment, use `python -IB docs/implementation/audit/installed_candidate.py` with
the development dependencies.

## What ran

* [Installed applications and version lists](evidence/examples-22ee979.json) cover
  Linux x86-64 with CPython 3.12.14, 3.13.5 and 3.14.10 on a single host. Each base
  installation passed dependency resolution checks, verified all 365 runtime members
  against the wheel and exercised all ten backend integrations. The [five additional
  installs](evidence/ranges-22ee979.json) exercised the minimum direct dependencies
  and the alternate resolutions in [the matrix](ranges/README.md).
* The [new 16-case project](evidence/discovery-runtime-22ee979.json) used seed
  `445082e2e6a1242b`. With the same ten evaluation units the guided and hand-written
  paths both reduced average integer comparisons from 55 to 17 on the four-case
  comparison. Neither changed the active configuration. The host wrote two callbacks
  and 45 lines for the manual version. The guided version needed zero host callbacks
  but took 1.61 s through audit versus 0.15 s. The adapter isolates the target.
  This observation excludes the developer's time and does not estimate learning curves.
  Both missing information and unsupported projects produced questions. A stale
  approval, tampering and a measured regression were rejected. An independent
  consumer completed, verified and undid a local change. The service exercised planning,
  read and resume over CLI, HTTP and MCP with an additional 13 units after pausing at 83.
* The two [offline session adapters](../../../tools/qualify_sessions.py) checked seven
  scenarios including a missing survey definition, a slow tail and an overfit rule.
  Accuracy completed at 96 units. Cancellation kept its bill at 83. The stopping and
  reuse examples reproduced the frozen choice and exact charges on reopening. In the
  transfer example, different semantics made one condition inapplicable and the monitor
  withdrew a previously eligible recommendation.
* One installed transport check and eight provider checks covered the public interfaces
  with local, fixed implementations. The examples file retains their normalized JUnit
  case names and durations. They are separate from the 32 cases with per-phase records.
  No external model provider or paid API was exercised.
* [Exchange](evidence/exchange-runtime-22ee979.json) retained ten synthetic releases
  across four readers with successful restore in all three Python environments. The local
  browser exercised submission, review, withdrawal and related operations at two widths.
  Unit-file verification checked syntax. No unit was installed. These are local loopback
  exercises on synthetic data, with one Chromium build.

## Application outcomes

The examples measured elapsed nanoseconds per operation. Here are the observed changes
in microseconds, rounded from the eight paired group differences and their 95% Student
intervals. A positive value means time saved. The same data were used across Python
versions. Do not pool these as independent replications.

Workload | CPython 3.12 | CPython 3.13 | CPython 3.14
--- | ---: | ---: | ---:
Inventory | 556.9 [533.3, 580.5] | 591.1 [557.8, 624.4] | 469.4 [460.8, 478.0]
Digit search | 100.8 [95.2, 106.4] | 102.2 [96.2, 108.3] | 111.0 [89.9, 132.0]

The inventory study spent 120 calls comparing a scan and an index on generated stores
with SQLite as an oracle. Digit search spent 132 comparing scalar and vectorized lookup
on disjoint public images with an independent scalar witness. Each suggested replacement
won all eight groups. Both left the incumbent active. Net projections used **assumed**
future uses of 50,000 and 200,000 respectively and the conversion rates in the examples.
These are elapsed-time observations on one machine. No long-term customer result or
actual financial return was measured.

## Where the time went

The [four-block comparison](evidence/exchange-times-22ee979.json) against
`f8d87c0a8387f072e0ca6f6a54f4683862c65274` on one logical CPU checked outputs before
comparing times. Each median uses six warm samples, with fresh profiles and alternating
build order. This table includes all five primary operations and all slower medians
among the other 19. Times are milliseconds. Short-term filesystem and garbage collection
effects can dominate individual measurements.

Operation | CPU before → after | Wall before → after
--- | ---: | ---:
Catalog recipient | 320.51 → 12.91 | 320.73 → 12.91
Start Discovery | 3262.39 → 1609.44 | 3620.41 → 1925.11
Start improvement | 887.89 → 852.73 | 1549.16 → 2045.84
Read library | 61.82 → 29.52 | 61.83 → 29.53
Start session | 2176.85 → 1097.52 | 2551.24 → 1387.04
Retry Discovery | 36.80 → 40.34 | 36.80 → 40.35
Replay improvement | 6.06 → 6.29 | 6.06 → 6.29
Capture library | 201.21 → 204.99 | 320.36 → 325.79

The larger wall time for an improvement coincides with 640 extra committed attempts.
A request now has a durable charge before every callback in addition to the measurement
commit. Retaining this protection is a requirement for any storage change. Retrying a
completed Discovery session also performed an unnecessary deep copy. Timing these paths
separately is important when sizing local budgets.

## Repeating the observations

Use the [build](build.md) and [isolated environment](observations.md) instructions,
beginning with a fresh `$candidate` directory. Follow [the earlier installation method](installation-notes.md)
with the exact candidate artifact pair, source export and seed above. For the base environments
select each Python version in the table, omit `--extra dev` and install the wheel with
`--no-deps` after syncing the base lock. Extract the normalized source distribution in a
new directory, enter it, and point `P` to the corresponding installed Python.

~~~sh
"$P" -IB tools/check_install.py
"$P" -IB examples/stockroom/run.py
"$P" -IB examples/digit_search/lookup.py
"$P" -IB tools/qualify_sessions.py
~~~

The session utility used 3.12 in the recorded run. The development consumer also ran
`examples/adaptive_stopping.py` and `examples/strategy_reuse.py` with separate temporary
`--directory` arguments, repeating the latter in its original directory. It copied only
`tests/test_audit_runtime.py` as `transport.py` and `tests/test_audit_provider.py` under
`tests/` from the source export to run the following selectors.

~~~sh
"$P" -IB -m pytest -q transport.py::test_installed_offline_example_crosses_cli_http_and_mcp
"$P" -IB -m pytest -q tests/test_audit_provider.py
~~~

For service, transfer and timing checks, run [the installed service verifier](verify_exchange_runtime.py),
[the transfer verifier](../transfer/verify_installed.py) and [the comparison](compare_exchange.py)
from the repository using their documented arguments. Use an idle CPU and retain all
results including losses. Check the artifact hashes first. Repeated timings will differ.
