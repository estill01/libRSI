# Browser workflow observations

These local observations supplement [the initial run](first-run.md). They
describe controlled workloads. A clean-install exercise and later interface
changes require their own checks.

## Browser and terminal

Chromium opened the loopback interface from an existing development environment.
The batch factory and classifier were both listed. A question without a
sufficient contract stopped for clarification. Selecting the classifier's
suggested goal produced a review with 18 local scores, two alternatives and
the 98% guardrail. Only the start action dispatched the comparison.
The classification index qualified on three held-out pairs. It has no
population accuracy guarantee.

The batch application used 15 of 15 scores and measured 19 vs. 13.67 ms
on three held-out pairs of synthetic jobs. A subsequent preview asked for
fresh held-out cases. The host kept its original configuration. The first
plot clipped the axis beside the bars and hid long labels. The revised
version names both strategies and distinguishes development from qualification.

## Watching an independent writer

An independent Python process opened a compressed SQLiteRuntimeStore.
Chromium selected its entry under **Investigations** while one action awaited a
result. The producer committed the result and completed. The open view
refreshed, showing 4 of 15 tokens and no pending actions. Only GET requests
were issued. Private action and result text did not appear. In replay, event 2
withheld the completion. The [HTTP check](../../../tests/test_observe_service.py)
also rejects a stale generation during export. A changed external journal
requires a fresh snapshot, even if the selected prefix appears unchanged.

## From a finding to its evidence

Searching **Findings** for `indexing` led to a rejection for one lookup.
The index used 61.09 additional probes per batch against the best local
alternative. The event retained all 64 losses. **View at this point** showed
8 of 12 events. Its JSON export held exactly eight events, the 272 evaluations
already incurred, and no terminal outcome. Reloading restored that position.
Exiting playback exposed the later decision for 32 lookups. Earlier rejection
and later qualification apply to different circumstances.

## Optional model connections

For a repeatable local protocol check run from the checkout with the server
extra installed, using a fresh private workspace.

```sh
PYTHONPATH=docs/implementation/observatory librsi observe --workspace ./fixture-history --provider-factory fixture_models:register
```

1. In **Connections**, add **Local fixture**. Request **Check models**.
   The three identifiers are synthetic. Choose `alpha`, high effort and
   save the manual policy. Reload. **New investigation** can now offer
   a separate suggestion after the classifier comparison.
2. Check the suggestion option, preview and explicitly start. Chromium
   showed 18 scores, 20 compute units, one attempt, 42 reported tokens,
   revision `alpha-1` and a reported $0. The model response itself was
   absent from the browser. Only a fixed unverified follow-up was shown.
3. Edit the policy. Add `beta` with a token rate of 3 per million and a
   quality estimate of 0.9. Select automatic mode, maximum quality and
   a $0.04 cap. Reloading retained the selection without inference.
   A new classifier preview identified two eligible choices. The second
   run requested `beta`. Its reported cost was unknown. The ledger and
   receipt showed an **estimated** $0.000126 for 42 reported tokens.
4. At 380 × 812, pin reflection to the first model. Disable the source
   and retry the preview. It asked for corrected settings or removal of
   the suggestion. Re-enable, remove and check the policy is off. No
   credential was supplied. Only the classifier comparison, settings
   and protocol were exercised. The quality estimates are fixture inputs.

## Two applications and the live network adapter

Chromium ran **Network → Run network demo** while a separate local
installation was disconnected. The application view made no request to that
installation. The demo started its own loopback service. Event 18 showed
+24.84 points on the first application's check and +24.10 on the second.
After playing to completion the second application also showed −91.58 points,
the permission change and the withdrawal. **Exchange activity** listed five
events. Selecting the trial and returning to event 18 removed the later
information from both the plot and the application summaries.

For a local exercise of the registered adapter, the following checkout-only
factory uses [test fixtures](../../../tests/test_observe_network.py), a fresh
loopback registry for each process, generated inputs and disposable keys.
It requires the development test dependencies. No deployment or provider is
involved.

```sh
PYTHONPATH=.:docs/implementation/observatory librsi observe --workspace ./reader-history --network-factory fixture_network:reader
```

The reader opened **Network**, reloaded and made zero writes. **Connect**
exposed a family page, the source study and forecast. **Start local
verification** charged the host's prepaid $2.56 valuation and completed 512
scores. The gain was +0.2392 in fraction of optimal value. No publication or
adoption resulted. After **Refresh** the grant showed complete and no second
start control. **Disconnect** cleared the private snapshot.

Repeat with `fixture_network:writer` and a different workspace. At 382 × 800
the contributor saw the approved draft. **Keep private** sent no request.
**Authorize and submit** sent a scoped approval and showed the pending
receipt. Reloading left it pending, with no second submission control. The
only three writes from that browser were connect, publish and disconnect.
These two fixtures exercise different permissions. Use the self-contained
demo to follow a single publication between applications.

## Catalog checks

A clean development workspace with `--no-models` exposed eight demos to
Chromium at 1360 × 892. For each item, **Details** showed the terminal
command, prerequisites and ceilings. The browser started the job and
compared its outcome title with the full API record, checked the JSON
report for equality, looked up the same decision and revision in text,
checked every declared ceiling and checked for the catalog's last-run link.
The earlier terminal pass used a separate workspace and different IDs.

| Demo | Events | Evaluations | Terminal decision |
| --- | ---: | ---: | --- |
| archive | 17 | 11 | qualified |
| discovery | 32 | 18 | qualified |
| context | 12 | 272 | qualified |
| economics | 9 | 9 | hold |
| network | 28 | 3,104 | withdrawn |
| recursion | 12 | 122 | hold |
| recovery | 18 | 26 | withdrawn |
| routing | 24 | 96 | withdrawn |

All decisions and counts agreed across the two runs. Archive CPU time
varied. Each browser result reported zero provider calls and zero actual
provider spend. No `work-*` directories remained. The two passes do not
provide independent field evidence.

## Prefix accuracy and offline replay

A browser fixture supplied the actual event-16 archive prefix as the sole
history row. The finding appeared before a terminal decision and linked back
to event 16. Its gain chart listed compute units and evaluations, the two
increasing resources recorded on comparable development samples. The
[workspace check](../../../tests/test_observe_workspace.py) also covers a
cleanup warning at completion without exposing it in the preceding prefix.

The [standalone replay builder](replay.py) gets every prefix from a
temporary supervisor, retaining the serialized numbers used for event digests.
It accepts no personal history, provider configuration or registry URL.
The browser used loopback to load the HTML once and then disabled networking.
Opening **Export** while playing at 8× held the selected frame. The downloaded
snapshot had four events, four recomputed matching SHA-256 revisions and no
outcome. Findings search, the network trace and eight catalog links worked
with zero subsequent HTTP requests. Direct file URLs are blocked by the
test browser's managed policy, so the load check used the local HTTP path.

### Revocation and charge checks

While editing a registered fixture, deleting a pinned entry or replacing its
model required explicit reassignment of the reflection role. The preview
named the pinned account, model and effort. A later invocation of `unknown`
at a synthetic rate of 10 per million tokens and a $1 limit retained
$0.02751 for an unconfirmed charge. The receipt reported unknown tokens
and cost. In a separate fixture with a 2.5-second catalog delay, **Turn off**
completed before the list returned. The stale list lost the revision check
with HTTP 409. The policy remained off after refresh.

[Focused checks](../../../tests/test_observe_goals_models.py) also exercise
revocation at both return checkpoints, a prefix with outstanding usage and
a reported overrun. The final record kept the requested identity, 6 output
tokens and the reported $0.25 charge even though the grant was zero.
[Routing scope](../../../tests/test_observe_connections_routing.py) covers a
shorter final request that would otherwise admit a second model.

## Installed client and Python project

A clean install from source at `c9aa53d` in a Python 3.12.14 virtual
environment used `python -m pip install '.[server]'`. The installed
launcher started from an unrelated working directory with a fresh home,
no credentials and no checkout on the module path. Chromium 156.0.8078.79
opened the recording, refreshed without producing a run, started an archive
comparison, paused, resumed, then cancelled a new one. Reopening the same
workspace recovered both the completed and cancelled records.

A second launch used `--factory user_app:register --project application`.
The working directory contained only a copy of the example adapter, the
generated selector and its literal tests. The host put its factory on the
import path with `PYTHONPATH=.`. The browser launched the project comparison
and batch comparison. An independent read with `Discovery.report` found
80.8 versus 23 comparisons per call on five verification cases and 81.6
versus 23 on five other audit cases. The second project submission consumed
zero evaluations. Both application files retained their hashes. The display
now labels the two panels separately and explains the evidence hold.

The [agent example](../../../examples/observatory_agent.py) used an installed
Python interpreter outside the checkout. Two requests with the same submission
ID returned the same report. With the launcher at `c6830e4`, this was
byte-identical to `librsi demo --report`. The single stored comparison had
32 events and 18 scores. Its three held-out pairs averaged eight rule lookups
for a scan and one for the index, with matching answers and no model calls.

## Reproduce the browser check

Use an installed `librsi` with the `server` extra. The review machine had
Playwright 1.62.0 and Chromium 156.0.8078.79. These are optional testing
tools. The browser check uses a temporary home, a new loopback port and
synthetic demos with no API keys. Use a new output directory. On the local
Linux review host the command was equivalent to the following.

```sh
python -IB docs/implementation/observatory/browser.py \
  --bin /path/to/venv/bin/librsi --browser /usr/bin/chromium ./screens
```

The check aborts the first status request, verifies loading and failure,
then recovers and checks for zero writes. It opens an empty history and
reviews a vague goal and a 17-score allowance before accepting the preview
at 18. No experiment runs during those steps. It starts, pauses and resumes
a real archive comparison. A dropped poll shows a stale view until contact
returns. Cancelling a second comparison leaves its record visible.

A separate check forwards a launch request to the real server and drops its
response. An early build launched twice on retry after reload. Repeating that
sequence now recovers one original ID. A deliberate new launch after receipt
creates a distinct study. A network demo then runs all 3,104 evaluations.
At event 18 of 28 the structured download exactly matched the authoritative
prefix, including the initial transfer and excluding the subsequent loss.
The browser stepped back and forward and resumed at 4×. The launcher restarted
on the same port in read-only mode. The completed and cancelled records were
visible and the workspace hashes stayed unchanged.

### Screens captured from Chromium

| View | What to inspect |
| --- | --- |
| [Overview at 1360 × 960](../../assets/observatory.png) | Recorded example, measured reduction, extra encoding time and active level. |
| [Overview at 375 × 812](screens/mobile.png) | Navigation menu, primary actions, four metrics and the nine-point curve. |
| [Goal review](screens/goal.png) | Accuracy protection, permitted work, units and score ceiling. |
| [Network replay](screens/replay.png) | Three exchanges observed, initial trial gain and 2,080 evaluations so far. |
| [Completed network study](screens/network.png) | Five exchanges, counterexample in the new workload and withdrawal. |

These are local checks of selected interactions and viewport sizes. They
do not certify accessibility or compatibility with every browser. Costs
marked illustrative in the screenshots are simulated. The samples do not
establish field transfer.
