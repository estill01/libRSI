# Reuse protocol 1.1, exact reinvestment

The first invocation at `57d4d05` failed on job
`dispatch/0/downstream/ordinary/0` before returning any complete stream.
A diagnostic replay showed the default optimizer correctly stopped for
stagnation after 23 of the 41 authorized trials. The [original
protocol](recursion-protocol.md) requires equal realized units. Calling
a limit an expenditure would violate that comparison.

Before rerunning, apply the following fixed rule to **all** downstream
arms. When a search stops for stagnation and units remain, start a fresh
search using the prior segment's returned development history, preserving
the best score as its baseline and excluding all previously tested
configurations. Draw restart seeds from the task name, `restart` and the
one-based restart index. Carry only the last selector state forward in
the memory arm. Select the overall best development configuration across
segments before verification. Each segment must make progress. Fail the
comparison on any other early exit. Retain segment lengths.

Source selection retains its native stopping policy. Ten downstream
evaluations per source problem are a ceiling. Pay the actual ledger
invoice, independently count source evaluations, and redistribute only
the units spent. No change to the reported contrasts, controls, seeds
at first entry, rosters, exposures, endpoint, resource prices or decision
rule. The failed invocation is excluded as a harness fault, with no
reported effect estimates. Repeat every stream from scratch.
