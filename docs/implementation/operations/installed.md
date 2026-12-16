# Check an installed application

[Operational graph](graph.html#J2) · [Installed consumer](installed.py) · [Base receipt](checks/base.json) · [Service receipt](checks/service.json) · [Local qualification](qualification.md)

Start with the [current viewer and receipt](recordings/navigation.md).
The earlier [comparison viewer](recordings/delivery.md) introduced separate
gains against the reference and the active comparator. Both keep the original
application observations.

Both installs of the [ab52039 source](https://github.com/estill01/libRSI/tree/ab52039e24010276354477a32cd3f89dd1a5fc97)
produced the same five decisions below. The examples use generated data,
real application calls and local rules. They have no provider, account or
deployment authority. The units and forecasts belong to the examples.

| Host action | Evidence | Decision |
| --- | --- | --- |
| Admit an [external investigator](interfaces.md) | The managed worker stopped for authority. The external agent answered four actions. Two UTF-8 round trips per candidate measured 90 original bytes, 81 compact and 130 indented. | Support compact and reject indented. Match the outcome and action identities through the CLI, service and observer. |
| Resume [a saved learning pass](learning.md) | 18 recorded adapter calls. Error fell from 4.5 to 1.5. Verification repeated both shadow cases. The restarted owner used offsets 3 and 4 on a new task with zero error. | The selected rule was active at the end of the pass. The two remeasured cases provide one panel of evidence. |
| [Choose a target](applications/README.md) automatically | Select exports. Both digest checksums and read counts matter. Reads fell from 73 to 6. The simpler alternative needs 19. At 600 uses the forecast against it is +3,818 work units. | Recommend for review. No deployment. |
| Request uploads explicitly | The same reduction passed six qualification and eight verification pairs. At 250 uses the forecast against the simpler option is −732 units. | Hold. When neither target is permitted, select neither and run no trial. |
| Reopen an [application comparison](applications/panels.md) | 72 encoding round trips. Four of twelve qualification batches changed after decoding. The host rechecked the saved evidence on restart. | Keep compact JSON despite the smaller output. |

For the two checksum trials the example charges at most 54 calls at
73 units each plus 40 setup units. Six reads improve on 19 by 13. The
net estimate is therefore `13 × uses − 3,982`. It first turns positive at
307 uses. The prices are conservative host estimates. They do not measure
production CPU time or savings.

## Reproduce just these checks

Use a trusted wheel and source distribution from the same revision.
Start in a checkout containing [the driver](installed.py) and the
four examples it names. Put the two files in `DIST`. Create fresh
environments outside the source tree. Python 3.12 and uv are used here.

```sh
set -eu
DIST=/absolute/path/to/release
WHEEL="$DIST/librsi-0.3.0-py3-none-any.whl"
RUN="$(mktemp -d)"
for profile in base service
do
    uv venv --python 3.12 "$RUN/$profile"
    PY="$RUN/$profile/bin/python"
    if [ "$profile" = base ]; then
        uv pip install --python "$PY" "$DIST/librsi-0.3.0.tar.gz"
    else
        uv pip install --python "$PY" "${WHEEL}[service]"
    fi
    uv pip check --python "$PY"
    "$PY" -IB docs/implementation/operations/installed.py \
        --wheel "$WHEEL" --output "$RUN/$profile-check"
done
```

The driver checks the installed package and its MIT metadata, compares
each installed source and asset with the wheel and copies only the
consumer scripts into each new workspace. It launches the consumers
in isolated interpreters. Inspect `result.json`, `adaptive.html` and
`application.html` in each output directory. Each HTML file came from
a CLI comparison against the original journal and matched the viewer
API byte for byte. The source directories retained their exact contents.
The receipts include the driver, four example digests and matching JSON
and HTML hashes. Timestamps, paths, journal revisions and file hashes may
change on another run. Check against the receipt from the same run.

## What was exercised

The test host used Linux x86-64, CPython 3.12.14 and uv 0.13.9.
The [distribution audit](../../../tests/block26_release_audit.py) checked
both the raw and the [normalized](../../../tools/reproducible_sdist.py)
archives with `--license MIT`. We built using `uv build` in a clean Git
archive of the source above with `SOURCE_DATE_EPOCH` set to its commit
time. These are local builds of version 0.3.0. Use the hashes to distinguish
them from earlier builds with the same version.

| Material | SHA-256 |
| --- | --- |
| Wheel | `b417c8ef204baf3d3da2e156b45fb8c61b49b171ce8f05631cb666d5e7419f94` |
| Normalized source archive | `a459f0eb4bdc9e2c68cde9797d6915ea1280ed37e093aa6558532b91ab6313f7` |
| All 479 installed library files, both installations | `25dfe8f6ca2c50733eec03b5f45557e282f7244c0706cb025b2547a7fc6ccf9d` |
| Source and selected inputs, 485 files using [implementation()](local_review.py) | `d7f0d619eb6dba89c21501d5ee08bb3feb430c982894f17bc217e48453a69c73` |

Dependency checks accepted 100 packages for the source install and 102
for the service wheel. Neither install required a configured model. The
base installation could produce and verify interactive copies. Starting
the server without FastAPI returned installation guidance. MCP and uvicorn
were present transitively even in this base environment. The base check
makes no claim about an environment with those modules removed.

A standalone copy of the [transport check](../../../tests/test_audit_runtime.py)
ran just `test_installed_offline_example_crosses_cli_http_and_mcp`
against the installed service wheel using pytest 9.2.0 from a separate
directory. One local binding returned the same decision through all
three clients. The proposed offset 2 qualified, adoption was denied and
the active value stayed 0. HTTP and MCP ran in process.

The [browser driver](browser.py) started and stopped the installed CLI
on loopback. Separate `--only workspace`, `learning`, `lessons`,
`downloads` and `portable` checks exercised empty state and recovery,
the real pass, distinct application and demo histories, all twelve methods,
four original downloads and four offline exports. The workspace check
observed 121 requests with zero writes. The phone and desktop checks used
headless Chromium at widths including 360 and 1,360 pixels. The separate
[recording gallery](recordings/README.md) retained 243 verified prefixes
and two archived model studies.

This is local consumption evidence. No release was published. These runs
cannot certify a new operating environment, infer general recursive
advantage or establish knowledge transfer to an independent host.
