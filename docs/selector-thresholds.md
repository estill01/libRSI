# When a selector clears a gain threshold

`optimize_selector` compares the proposed search policy with the incumbent.
The mean improvement on development tasks must **exceed** the requested
`RecursionPolicy.minimum_gain`. A tie keeps the incumbent and leaves the
held-out tasks unopened. After a development win, the lower bound of the
paired held-out effect must also exceed that threshold.

For example, a task starts at 0.25. Both policies make two evaluations
at 0.10 each. Their best scores are 0.50 and 0.62. After charges, their
utilities are 0.05 and 0.17. This is exactly 0.12 of improvement, so a
0.12 minimum stops the study. Computing the difference from binary
floating-point values could mistakenly approve it.

## Pricing and evidence

Set `SelectorProblem.cost_weight` in score units per evaluation. An
autonomous profile uses `RecursionPolicy.cost_weight` when constructing
its problems. Passing a policy to `optimize_selector` does not override
prices on existing tasks. Any positive task price, including on a child,
or a positive minimum selects decimal settlement for the whole study.
Prices still apply individually to each task's actual evaluation count.

Settlement uses the supplied score endpoints before subtraction, then
keeps charges, means and paired differences as fractions. The Student
interval still estimates uncertainty numerically. Reports include
`ratios` or `utility_ratios` when a displayed number loses precision.
An evaluator that already rounded a score cannot recover it here.

A lifted search receives the child's gross gain and charges its full
evaluation count, including child calls, once at the lifted task's rate.
If a settled child gain cannot be carried as a single score, the study
raises `ValueError` and retains charges for completed calls. Rescale
the metric and all prices and thresholds together, for example to integer
minor units, before a fresh study.

Studies with zero prices and zero minimum keep their original native
score differences for replay. Earlier paid or thresholded records can
differ near a boundary. Keep those records and check both gates before
relying on an earlier recommendation. Qualification here proposes a
revision for the investigation. It does not activate a persistent policy.

[Focused regressions](https://github.com/estill01/libRSI/blob/main/tests/test_selector_thresholds.py) ·
[Contextual qualification and reuse costs](contextual-recursion.md)
