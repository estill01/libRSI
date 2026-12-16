# Choose how to read a receipt

Can an application do less work and still read every total to the cent?
Run the offline investigation with `librsi demo routing`. Add `--json`
for machine-readable output, or run `librsi observe` and select **Demonstrations →
Choose how to read a receipt**.

No account, model download or external inference is needed. The demo runs
the [libRSI router](discovery-routing.md), ledger, evaluators and monitor.
Two deterministic functions simulate model responses and fixed effort
invoices. Every receipt and price is synthetic.

## Follow the investigation

1. **Check a fallback.** On eight scans, the ordinary reader misses four
   totals printed as `T0TAL`. The careful reader recognizes the zero and
   gets all eight right. The evaluator holds the original transaction amounts
   separately from the text given to each reader.
2. **Learn when to spend more.** Try all three methods on each of eight
   new receipts. The local parser returns the first amount. The ordinary
   reader looks for `TOTAL` first. The careful reader also repairs the
   transcription error. The learner can see the line count and whether
   `TOTAL` appears. It picks the parser for one line and the ordinary
   reader for longer receipts.
3. **Compare on fresh receipts.** Before testing, record the five policies,
   the input set, the requirement that every total match and the monitoring
   thresholds. The table shows all eight qualifying transactions for each
   policy. The chart includes only methods that met the accuracy requirement.

| Method | Correct | Work units per receipt |
| --- | ---: | ---: |
| Careful reader on every receipt | 8/8 | 17 |
| Best fixed reader from training | 8/8 | 10 |
| Ordinary reader if `TOTAL` appears, otherwise parser | 8/8 | 9.25 |
| Parser alone | 4/8 | 3 |
| Learned line-count rule | 8/8 | 7.5 |

4. **Change the layout.** On a new batch the printer puts the subtotal,
   tax and total on the same line. The learned rule sends every receipt to
   the parser. Accuracy drops to 50% and the parser's share rises by 50
   percentage points. Either a wrong answer or a shift above 25 percentage
   points suspends this rule.
5. **Check recovery.** Reopen the local SQLite monitor, confirm it selected
   the previously checked careful reader, then run eight fresh compact
   receipts. All eight totals match. The learned rule stays suspended.
   The journal lives in the run's temporary workspace. The event stream
   retains aggregate measurements and evidence identifiers. No application
   configuration changes.

## Read the costs

A fixed dispatch costs one unit. A rule costs two. Each answer gets a
one-unit format check before the separate accuracy evaluation. The parser
costs one unit, the ordinary reader eight and the careful reader fifteen.
The ledger charges these fixed invoices on actual attempts. The exercise
uses the following amounts.

| Stage | Work units |
| --- | ---: |
| Check both readers on scans | 216 |
| Collect 24 paired training observations | 240 |
| Fit the rule at one unit per observation | 24 |
| Test five methods on the same eight fresh receipts | 374 |
| Monitor the changed layout and verify recovery | 168 |
| **Total** | **1,022** |

The closest passing alternative costs 1.75 units more per receipt.
At an unchanged mix, saving 1.75 per use would repay the first 854 units
after 488 uses and turn positive on use 489, before monitoring. The layout
changes before that forecast can be established. **The run demonstrates
no realized net savings.**

There are 96 measured dispatches. The 66 simulated reader calls and 2,352
simulated tokens have separate counters. Actual external model calls,
tokens and dollar charges are zero. Work units do not estimate wall time.
The fitting event includes measured elapsed seconds separately.

## Inspect or adapt

The [scenario](../src/librsi/observatory/_routing_demo.py) records the
requested and reported fixture identities, revisions and effort. A mismatched
identity, exhausted budget or interruption stops the comparison. The
[focused tests](https://github.com/estill01/libRSI/blob/main/tests/test_observe_routing.py) check the invoices,
reconstruct the expected amounts independently and compare the retained
evidence with the reopened monitor.

The initial result is a complete count on a small, fixed set of generated
examples. It cannot establish accuracy on unseen layouts or live models.
A stronger hand-written parser could win. To investigate that possibility,
register it as an alternative before collecting new outcomes, reserve fresh
examples for qualification and include its checks and dispatch cost. A
natural next feature is the number of amounts on the receipt, which is
available before choosing a reader.
