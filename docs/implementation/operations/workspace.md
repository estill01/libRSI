# Open a working Observatory

For an application that already uses libRSI, point the reader at the existing
evidence. Install the server extra in the environment used for viewing.
All commands below use the local host.

| Application already has | Command | What can happen |
| --- | --- | --- |
| AdaptiveLoop profile, Sessions store, investigation or runtime | `librsi observe --watch /path/to/profile --read-only` | Index native handles and inspect checked, filtered snapshots. |
| Programmatic Observatory supervisor | `librsi observe --workspace /path/to/history --read-only` | Follow committed jobs while the application retains its lease. |
| Authorized source directory | `librsi observe --project /path/to/source` | Inspect supported opportunities. Review the proposed target, scorer and cost before any trial. |
| Reviewed target registration | `librsi observe --factory my_app.targets:register` | Import the trusted host module at startup and offer its registered targets. |

**Overview** polls scoped application history. Its latest 100 application rows
cover completed work, outstanding callbacks and jobs requiring attention.
In a read-only monitor the status is the last saved observation. A process
can stop before it records an interruption. Only the owning host knows if it
can resume. A failed refresh marks the view stale.

When a directory is watched, a separate list checks up to four high-level
summaries. If there are no higher-level records it checks individual runtime
journals. An index entry means a record is discoverable. Opening it checks
its evidence. A single learning pass can generate multiple runtime histories.
Use **All journals** to inspect further records. Never sum the resource bills
of a parent and its children. Unavailable evidence stays unavailable.

**Investigations** and **Findings** have Application and Watched views when
applicable. Search covers loaded history. Load earlier records to search
back further. A changed leading page is merged by ID and cursor. If the
entire window has been replaced, load earlier pages again. Independent
requests do not guarantee a simultaneous snapshot across applications.

**Demonstrations** owns the learning catalog, example goal and demonstration
history. A recording, newly run demonstration and ordinary job have distinct
identities. Even in a workspace containing only examples, Overview prompts
for an application. Historical direct links and standalone exports still
open their saved runs. The machine history endpoint also supports legacy
unfiltered reads. Pass `mode=live` or `mode=demo` explicitly, and use an
exclusive `before` cursor only within that history.

## Recheck the boundary

Run [the browser check](browser.py) with Playwright in the driver environment
and the installed server in a separate virtual environment. It creates a
temporary [consumer](workspace_host.py) including an actual blocked callback
and three opportunity decisions. No model or registry is configured.

```sh
python -B -m docs.implementation.operations.browser \
  --cli .venv/bin/librsi --browser /usr/bin/chromium \
  --output /tmp/librsi-review
```

On the change based on `bb9bc97`, Chromium at 1360, 375 and 360 px read an
empty, demo-only, mixed and watched workspace. A forced initial disconnect
recovered. The selected live callback completed once as the reader refreshed
and keyboard focus followed it. All 103 application IDs reappeared in order
across the 100-row boundary. One demo stayed in its history. The checked
AdaptiveLoop pass showed 18 adapter calls and the profile remained byte
identical. All 71 requests for this local sequence were reads. Request counts
vary with polling. The generated archive opened and navigated without HTTP
using its unmodified HTML in an isolated Chromium document. Direct file URL
navigation was unavailable in this test environment.

See [learning](learning.md), [ordinary investigations](applications/observer.md),
[recursive selection](recursion/observer.md), [Sessions](sessions.md) and
[repeated read costs](performance/polling.md).
