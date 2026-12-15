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
