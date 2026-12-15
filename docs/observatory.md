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
The dashboard bundles its scripts, styling and example recording. It uses
the existing `server` extra. No JavaScript build, account, external database
or background worker is needed. These commands use local source, with no
assumption of a published release on a package index.

Use the printed URL. The default port is 7331 on `127.0.0.1`. If occupied,
the launcher selects a free port. Pass `--port 0` to request a free port.
The first view is a **recorded demo**. Reading it spends nothing. Select
**Run demo** to make fresh measurements and follow the latest observation.
Stop the server with Ctrl+C. It cancels queued work and waits for an active
callback to reach a safe boundary.

## Give a seven-minute tour

**Quick tour** is available from any page. Open it again to jump directly
to the next demonstration. The minutes below include time for discussion.

1. **Compare settings, two minutes.** Open the archive example. The curve
   compares nine compression levels on ten generated log files. Select a
   point, inspect the evidence and compare the winner against level 1 on
   eight other files. Timing varies by machine. Check **In use**. A smaller
   file and a successful decoding test do not change the host's setting.
2. **Explain a counterexample, one minute.** Run **When does an index help?**
   Under **Activity → Findings**, inspect the unsuccessful one-query case.
   It costs more to build the index than to look up one item. The answer
   changes at 32 queries. An untested batch size remains uncertain.
3. **Follow the evidence, three minutes.** Select **Network → Run network
   demo**. Under **B · Dispatch**, choose the trial gain, then **View at
   this point**. Play forward to the new order mix. Step through the
   counterexample and withdrawal. **Exchange activity** shows what left the
   application. Neither a publication nor a favorable trial deploys a change.
4. **Explain a decision, one minute.** Run **Is the research worth it?**
   Compare the forecast at one use and 100 uses. A fixed alternative already
   matches the proposed method. Export a report that explains the decision
   to stop.

For deeper examples see the [catalog](../examples/README.md),
[learning and recovery](observatory-learning.md), [model selection](observatory-routing.md)
and [network guide](observatory-network.md). **Can search improve itself?**
loads previous searches, tests a proposed change in libRSI's own selection
procedure and exposes the stronger alternatives that defeat it.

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
Read the **Details** for local limits. Evaluation units are defined by each
demo, so counts alone cannot compare the cost of different workloads.
