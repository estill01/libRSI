# A reader with three review slots

**Keep the simpler rules.** On generated batches, one learned split beat
chronological delivery in both windows but lost to a finite condition
check in the first and joint presentation of complementary offers in the
second. Where the primary choice changes with the window, identifying
that winner in hindsight is no strategy for a new reader.

The [protocol](protocol.md), generator, chooser and metric definitions
were committed in `307934c00ae951146616c5d61c25d8e58af9f881` before
scoring. The first audit stopped on an incorrect fixture assertion.
Eight batches had forced negatives in each window. Two additional batches
in the first window had no useful item because every synthetic pilot
failed. The auditor now checks each mandatory negative independently.
No case, choice, price, score or gate was changed. The original
[trace](trace-v1.json) was used for [these results](results-v1.json).

## Matched results

Each window contains 384 permitted leads in 48 new families. P and R
are precision among delivered alerts and recall across all useful items
at a limit of three per family. Net is in synthetic quarter units,
including attention, scans, finite checks and any development costs.
Silence has no precision denominator. None of the numbers is revenue.

| Rule | First P | First R | First net | Shift P | Shift R | Shift net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Silence | — | 0 | 0 | — | 0 | 0 |
| Chronological | .208 | .330 | −512 | .472 | .405 | 32 |
| Declared topic | .198 | .209 | −352 | .063 | .036 | −768 |
| Shared words | .194 | .308 | −672 | .285 | .244 | −864 |
| Capability coverage | .431 | .681 | 352 | .313 | .268 | −576 |
| Present the pair first | .424 | .670 | 608 | .556 | .476 | **1,216** |
| Check capacity | .549 | .868 | **672** | .639 | .548 | 672 |
| Learned | .306 | .484 | −180 | .569 | .488 | 524 |

Of 96 development items, 25 had been shown. Independent review supplied
51 additional labels. Twenty remained unknown. The learner deferred
items declaring none of the needed capabilities. Its cost was 84 ticks
in each independent comparison. It abstained on 48 new combinations
after the shift. In the first window it missed 15 useful analogues and
delivered both halves of five useful pairs. In the second, the pair
rule delivered 40 useful pairs and the learned rule delivered 12.
This explains how more relevant individual alerts can yield less value.

The chronological queue missed 61 and 100 useful items. A partial review
covered 317 and 326 items. Relative to chronological, the learned
advantages were 332 and 492 ticks. Relative to the strongest observed
simple rule in each window, they were **−852** and **−692** ticks. The
paired lower estimates were −1,204 and −980. Allowing unseen labels
to vary on the same batches gave differences in [−1,012, −340] and
[−820, −244]. Protected recall in the first window fell from .900
to .525. Doubling the interruption price made even the original
capacity rule lose 480 ticks in that window. Silence remained available.

A satisfied capacity check is conditional on the supplied input.
Of 180 clear results per window, 91 and 54 still failed the separate
synthetic compatibility test. Forty-eight checks in each window lacked a
reading. A negative investigation can be valuable even when a method is
unusable. These tests do not measure real compatibility or assess an
external computational service.

## Repeat and inspect

From this directory, use the base installation for selection. The
standard-library reader reconstructs the alternatives, checks the learned
split against all admissible one-feature questions, recomputes utility,
bounds and paired comparisons, and checks the saved decision.

```sh
python -IB study.py /tmp/private-choices.json --timings /tmp/private-times.json
cmp /tmp/private-choices.json trace-v1.json
python -ISB audit.py trace-v1.json --compare results-v1.json
```

One local CPython 3.12 run took 87 ms to fit. Across 96 batches,
median and 95th percentile milliseconds were 0.67 and 1.18 for arrival
order, 0.60 and 1.18 for the pair rule, 2.20 and 4.23 for the finite
screen, and 1.66 and 2.71 for the learned proposal. These times include
the authorized scan and rule but exclude common fixture setup,
outcome review and any transport. The inputs were 107,220 and 107,124
canonical JSON bytes. Machine timings are descriptive only.
The [controlled reader checks](../../../../../tests/test_intelligence_attention_study.py)
also try altered assignments, training support, rules and screens.

The workload reuses templates. Claims about new applications, language
retrieval, actual savings or participant behavior require an independent
population and permissions. Plan those separately in the
[operator worksheet](../qualification/operators.md).
