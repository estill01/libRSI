# Run libRSI Observatory

Use the dashboard to watch a real comparison, review what was learned at
each step or start a bounded investigation. It runs on your machine. The
demos use generated cases and make no external model calls. The two-application
example sends real HTTP requests to a temporary registry on loopback.

## Start from the repository

In a checkout with [uv](https://docs.astral.sh/uv/) use one command.

```sh
uv run --isolated --locked --no-dev --extra server librsi observe
```

Alternatively, activate a Python 3.12–3.14 virtual environment. From the
checkout install the optional server support once. After installation the
second command works from another directory.

```sh
python -m pip install '.[server]'
librsi observe --open
```

The first installation needs the project dependencies or a populated cache.
The dashboard bundles its scripts, styling and an example recording. It uses
the existing `server` extra. No JavaScript build, account, external database
or background worker is needed. These commands use local source, with no
assumption of a published release on a package index.

Use the printed URL. The default port is 7331 on `127.0.0.1`. If occupied,
the launcher selects a free port. Pass `--port 0` to request a free port.
**Overview** starts with your applications. Choose **Connect application**
for setup commands. **New investigation** is available when the host has
registered targets. To inspect existing native history, use
`librsi observe --watch /path/to/profile --read-only`. To inspect another
supervisor's application jobs, use
`librsi observe --workspace /path/to/history --read-only`.
[How these sources differ](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/workspace.md).

Choose **Demonstrations** to explore examples and their saved recordings.
Stop the server with Ctrl+C. It cancels queued work and waits for an active
callback to reach a safe boundary.

## Inspect an application

Pick the starting point that matches the authority you have.

| Situation | Start here | What you can conclude |
| --- | --- | --- |
| Source directory, no registered evaluator | `librsi observe --read-only --map-project ./shop` | Static analysis suggests what to measure. It cannot establish which operation is costly. |
| An application already saves learning passes | `librsi observe --read-only --watch ./profile` | Follow an actual strategy from training evidence to review, adoption, rollback or an early stop. |
| A separate supervisor runs experiments | `librsi observe --read-only --workspace ./history` | Inspect the last committed state. Confirm worker liveness with the owner. |
| A registered host can evaluate a change | Follow [application goals](observatory-goals.md) or [instrument a workflow](tuning-scout.md) | The host defines authority, cost limits, correctness and which cases are held back. |

The [application map](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/applications/map.md) reads
a bounded snapshot once at startup. It imports no project code. Use a
reviewed `--map-labels` file to name components and a separate `--labels`
file for watched journals. Omit both for private defaults. Restart to
read a changed map. A lead grants no permission to run an experiment.

For a local application to follow from a checkout, use new output paths.

```sh
python examples/adaptive_strategy.py --data-dir ./profile --compress --labels ./labels.json
librsi observe --read-only --watch ./profile --labels ./labels.json
```

Select **Integer offset search** in **Watched activity**. The host computes
offsets from its errors. Two proposals reach training, one reaches review
and the application confirms its new strategy after restart. In **Decision
path**, compare the training means with the check on shadow cases. In
**Costs & models**, find the recorded adapter calls. This run uses a local
rule. See [the native reader](observatory-native.md) for interpretation
and [Check a download](#check-a-download) to recheck the saved decision.

An application can also publish its own [opportunity choices](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/applications/observer.md),
[later performance](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/applications/followup.md),
[paired comparisons](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/applications/panels.md) and
[recursion costs](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/recursion/application.md). Use
these adapters when the host owns the evidence. Each guide explains what
to retain to verify a conclusion. The [integration inventory on GitHub](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/current.md)
links the source guides omitted from install archives.

## Give a seven-minute tour

Open **Demonstrations → Quick tour**. Return to the catalog between steps.
Opening a recording or a method uses no model calls. If the example has no
saved run, review the local experiment before starting it. Read-only viewers
can read the method and open available recordings.

1. **Check a measurement, one minute.** Inspect a compression level on ten
   generated files, then compare the winner with level 1 on eight other
   files. See the decoding checks and the recorded active setting.
2. **Follow a revised proposal, two minutes.** Open **Batch database writes
   without missing deadlines**. Inspect the first two proposals and the
   reasons they failed. Follow the measured feedback into a timer setting.
   Count actual SQLite commits separately from simulated wait times.
3. **Review a model call, two minutes.** In the staffing study, examine the
   two rules proposed by a real model and its token receipt. Compare them
   with the direct estimate. Check the minimum required improvement after
   uncertainty. A lower mean loss alone can be insufficient.
4. **Test the search strategy, two minutes.** Open **Can search improve
   itself?** Inspect the earlier attempts, the learned policy and the direct
   alternatives. Check the total cost and which method remained in use.

For the transfer walkthrough, choose **Share a discovery between two
applications**. Follow the recipient's trial gain, choose **View at this
point**, then move through the change in order mix and withdrawal. Inspect
**Exchange activity** for what was shared.

For deeper examples see the [catalog](../examples/README.md),
[learning and recovery](observatory-learning.md), [model selection](observatory-routing.md)
and [network guide](observatory-network.md).

## Use a terminal

A workspace has one supervising process. Stop its owner before launching a
new terminal investigation there, or use a different `--workspace`. Read-only
reports can open while the owner is running.

```sh
librsi demo --list
librsi demo --list --json
librsi demo
librsi demo context --request-id first-index-study
librsi observe
```

The bare demo command runs the archive study. Each launch has its own
temporary work directory and durable record. With the same workspace,
command and request ID a retry returns the original run. A new ID creates a
fresh isolated study. Use `librsi demo --report RUN_ID` for a text report or
append `--json` for the event snapshot. Replace `RUN_ID` with the printed ID.
Select **Review before running** to see local limits. Evaluation units are defined by each
demo, so counts alone cannot compare the cost of different workloads.

## Pick a workspace and an authority

- Use **New investigation** with a registered application. To practice with
  a sample, select **Demonstrations → Try an example goal**. The classifier includes
  a baseline, two alternative procedures and independent messages. Preview
  asks for clarification when the host cannot protect the requested outcome.
  If the plan fits, **Start investigation** authorizes the bounded comparison.
  Read the [integration guide](observatory-goals.md) to register your own scorer.
- To inspect existing work use `librsi observe --read-only --watch ./profile`.
  The [native journal reader](observatory-native.md) recognizes supported
  learning, runtime, session and investigation stores. Without `--watch` the launcher
  looks in the ordinary `.librsi` data directory, if present. Select
  **Investigations** to open a journal. A native record has no control buttons.
- **Models** is optional. Review [credential sources, costs and disclosure](observatory-models.md)
  before adding a model. Pass `--no-models` to disable that integration for the
  entire process. The [routing study](observatory-routing.md) remains available.
- **Network** opens the operator's configured Exchange adapter. Participating
  in a registry [requires a startup registration](observatory-network.md)
  and an explicit connection. The local transfer example is in **Demonstrations**.
  It never uses registry credentials from this adapter.

The default workspace is `$XDG_DATA_HOME/librsi/observatory` when
`XDG_DATA_HOME` is absolute, otherwise `~/.local/share/librsi/observatory`.
Use `--workspace DIR` on either command to choose a different directory.
Keep it private, on local storage, outside the source being evaluated.
Use a fresh directory for a clean presentation. Leave your application's
history intact. A new profile does not turn old cases into fresh evidence.

The writer keeps separate `demo/` and `live/` journals. It admits up to 16
jobs including the one running. Requests execute one at a time. Each run
uses a new scratch directory that is removed at the end. A warning indicates
a cleanup failure. Permanent history is retained until the owner archives or
removes it. Back up the whole workspace with all writers stopped. Preserve
case registrations, host profiles and pending receipts together. To retire
an isolated presentation, stop its server, keep any desired exports and
remove only that dedicated workspace.

## Read a result

1. Open **Investigations** or search **Findings**. Select a finding to see its
   supporting event. Some early findings are provisional. Read the conclusion
   and check whether later evidence narrowed or overturned the claim.
2. **Performance** shows measured outcomes. In the archive example the curve
   shows development measurements. The top row reports a separate comparison
   on fresh files. **Resources** plots cumulative charges. **Size saved**
   compares compression levels on the same development files. Ordinary
   samples sharing a unit remain separate observations. Applications can
   [publish matched comparisons](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/applications/panels.md)
   with explicit controls, panel definitions and protected criteria.
3. **Inspect evidence** separates the observed candidate, independent result,
   approval and active setting. A qualified alternative can stay unused.
   A hold or a counterexample can save an unnecessary rollout.
4. **Review saved steps** opens the first step, paused. Use the slider,
   speed selector and arrow buttons to advance. **Export through step…**
   limits the text and JSON evidence to that step. For direct links with
   `?at=N`, the online reader requests only that prefix and its event
   count. **Show latest step** returns to the current record. When you
   open a saved application copy, **Last saved step** returns to its
   export point. These controls start no work.
5. **Review a new run** opens the current method and its resource ceilings.
   Only **Start new demonstration** or **Recalculate from saved data** starts
   work. A new run has its own ID. If a receipt was lost, a retry in this
   tab uses the same submission ID to avoid charging twice.

**Pause** and **Cancel** act at cooperative boundaries. An operation already
under way can finish and be charged. **Resume** continues a paused run in
the same process. A fast comparison may finish between screen updates. A
lost connection marks the last observation stale. Resume becomes available
again after a successful read. You can still request cancellation. Verify
the subsequent journal state before assuming a stop. A delayed control
reply cannot undo a newer observation on the same history. On the next writable startup, unfinished work left by
a previous owner is marked interrupted. Treat the last confirmed total as a
lower bound. Check provider receipts and host state before starting another
study. A cancelled or interrupted investigation is never restarted by replay.

## Keep an investigation offline

In an application investigation choose **Export evidence → Interactive
copy**. For an earlier decision, review the saved steps and choose
**Export through step… → Interactive copy**. Open the downloaded HTML
in a browser. It contains that step and its predecessors. You can trace
the decision, open the measurements, inspect resource use and save JSON
for any included step. Other histories, the example catalog, connections
and live controls remain with the service. No local server is required.

Treat the file as application data. It includes the observations and
approved captions visible to the operator. Only open interactive files
from trusted sources. For independent verification prefer the original
JSON and keep its fingerprint separately.

## Check a download

Choose **Export evidence → JSON snapshot** or export the step you are reviewing.
Save the SHA-256 shown in **Check this file** separately. That panel gives
the exact command for your file. From the download directory you can also
compare the report with the application's history.

```sh
librsi verify-export study.json --sha256 "$FILE_SHA256"
librsi verify-export study.json --workspace /path/to/history
librsi verify-export pass.json --watch /path/to/profile --labels approved.json
```

Use the same captions as the original view. Omit `--labels` for an unlabeled
profile. Combine `--sha256` with either source check. The command reads UTF-8
JSON up to 64 MiB. It never opens a writer or dispatches work. Look for
`matched_sha256` and `matched_source`. Without a source or a trusted file
fingerprint, a consistent chain can still carry a rewritten result. Native
projections require at least one of those anchors. A newer native revision
may prevent a comparison. Preserve the original download and its fingerprint.

To make an interactive copy from a checked JSON snapshot, add
`--viewer review.html` to either command that uses the original application
source. Use a new output filename. The receipt includes a separate SHA-256
for the HTML. A large history may require a shorter prefix or JSON alone.

Read [what the receipt establishes](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/downloads.md)
before interpreting its result. For an actual replication rerun the relevant
experiment or apply the host's verifier to retained observations.

## Use an agent over loopback

For a demonstration of the local protocol, start `librsi observe`. From
a second terminal in the checkout, run this
[standard-library client](../examples/observatory_agent.py). Substitute
the port printed by the launcher.

```sh
python examples/observatory_agent.py --port 7331 --submission inbox-1
```

The example approves one synthetic classification task with a ceiling of
18 evaluations, zero inference and zero dollars. It checks the preview,
submits the exact plan, polls for a terminal record and exports the report
at that revision. Retry the same command for the same result. A polling
timeout leaves the job under supervision. Inspect it before choosing a new ID.

For ordinary applications, choose the [agent interface](https://github.com/estill01/libRSI/blob/main/docs/implementation/operations/interfaces.md)
that matches the host. Registered targets and costs come from that host.
The [service protocol](service-protocol.md) covers separate external
controllers and transports.

The local service is for a trusted single-user machine. Keep the listener
on loopback. Each write needs a JSON object up to 32 KiB, the
`Content-Type: application/json` header and the current `X-Observatory`
value from `GET /api/status` (`action_key`). This per-process value guards
browser actions. Anyone able to contact the local service directly can
read the key and operate registered controls. Keep it out of logs. For
passive viewing only, start with `--read-only`. It accepts no writes and
loads no provider, application or registry factory.

| Request | What the caller receives or authorizes |
| --- | --- |
| `GET /api/status` | Workspace label, read-only flag, enabled features, demo catalog with prerequisites and ceilings, and the example recording ID. |
| `GET /api/runs?mode=live&limit=20` | Recent summaries. For older entries choose `live` or `demo` and pass the last row's `cursor` as `before`. The page limit is 200. |
| `GET /api/application-map` | Local structural snapshot when explicitly enabled. Send no query or body. This endpoint cannot select a path. |
| `GET /api/native` | Scoped journal inventory, unavailable entries and scan limits. |
| `GET /api/runs/ID` | A `librsi.observatory/v1` snapshot with events, sequence, mode, plan, usage and current outcome if any. Add `through=N` to inspect a prefix starting at event 1. Add `include_count=true` to get the total `event_count` at that revision without revealing later outcomes. |
| `GET /api/runs/ID/report?style=json` | The same snapshot. Use `style=text` for a readable summary. Pass both `through` and `revision` from the snapshot to pin either export. |
| `GET /api/runs/ID/report?style=html&through=N&revision=R` | Download one interactive application investigation at the specified step and revision. Both parameters are required. The response fingerprint covers HTML bytes. |
| `GET /api/goals` | Registered targets, examples and allowed ceilings. |
| `POST /api/goals/preview` | Send `target`, `goal`, `max_units` and `reflect: false`. A ready response includes the plan and its `root`. An incomplete request returns focused questions. No scorer or provider is called. |
| `POST /api/runs` | Supply `submission` and exactly one of `demo` (catalog key), `goal` (the original preview inputs plus `root`) or `network` (the reviewed verification request). Returns the run `id`. |
| `POST /api/runs/ID/control` | Send `{"action":"pause"}`, `resume` or `cancel` in the same form. Inspect the resulting state before continuing. |
| `GET /api/connections` and `GET /api/network` | Local settings and most recent known network status, when enabled. Discovery and publication use separate explicit actions. |

Use a stable submission ID of 1–120 letters, digits, dots, underscores or
hyphens. Retain the exact authorized request for retries. A different request
using the same ID within the same mode conflicts. An HTTP 409 can also mean
a stale plan, stale record or full queue. Read the current state before
deciding whether the previous approval still applies. A 403 can mean lost
authority or a restarted server. Never retry with broader permissions.

If the browser loses the launch response, inspect **Investigations** for an
application job or **Demonstrations → Demonstration history** for an example.
A retry with the same request in that tab reuses its pending submission ID.
Tab storage holds a request digest and a random ID until receipt. When
storage is disabled, this protection lasts only until the tab reloads.
Other tabs and new browser sessions can create new IDs. Agents should
persist their own IDs before issuing requests.

The same projections and operations are available from
[`Service`](../src/librsi/observatory/service.py) in process. A custom host
can use [`Observatory`](../src/librsi/observatory/supervisor.py) with a
[`Investigation`, `Context` and `Outcome`](../src/librsi/observatory/contracts.py).
Bind the complete host approval and scorer version with `binding=`. Use the
application's own authorization, budget reservations and deadlines **before**
dispatch. Call `ctx.checkpoint()` before callbacks and `ctx.emit(...)` with
safe public aggregates and cumulative meters as work progresses. The local
journal detects inconsistent use and records failures. It cannot sandbox a
trusted Python function, infer an undisclosed cost or retract an external
effect. Keep ordinary application consumption independent of dashboard
startup.
