# Learn where a transfer holds

A technique that beats an unchanged system can still lose to a readily available local alternative. The optional `librsi.exchange.conditions` module asks a narrower question. Does one prespecified context feature distinguish a branch that reliably clears the local alternatives on independent project families?

The result is a [portable membership check](exchange-portable.md). It narrows where a host may wish to investigate an idea. It grants no right to run a trial, publish anything or change a deployed application.

## Reproduce a controlled experiment

Run `python examples/learn_transfer_conditions.py`. The [example](../examples/learn_transfer_conditions.py) executes three ways to check membership against a sorted, immutable list of 64 distinct IDs.

- The unchanged method checks positions in order.
- A feasible local alternative uses binary search.
- The proposed transfer builds a membership index for the batch. Its work includes 64 insertions, two verification queries and a membership test for each lookup.

One abstract probe counts one position checked, index insertion or index membership test. The example checks the answers agree. It measures work in these units only. A separate set of 16 generated panels provides the original release evidence. The learning experiment fixes the allowed batch sizes at 1 and 32, with 128 generated training panels and 128 reserved validation panels. Each panel gets one vote regardless of its batch size.

| Held-out batch | Panels | Mean net probes avoided | Simultaneous interval | Portable result |
| --- | ---: | ---: | ---: | --- |
| 32 lookups | 64 | 93.9375 | [36, 128] | `clear` |
| 1 lookup | 64 | −61.09375 | [−119, −4] | `violated` |
| 16 lookups | 0 | Unknown | Outside the declared domain | `inapplicable` |

Each comparison charges construction and verification once against the better of linear and binary search on the same panel. For the observed equal mix and no additional charge to read batch size, selective use avoided an average of 46.96875 probes per panel relative to always choosing the best local method and 30.546875 relative to always building the index. The corresponding conditional lower bounds were 18 and 2 probes per panel. The source release alone compares only against the linear incumbent. Generated panels from one generator illustrate the calculation. They cannot establish transfer across independent organizations or predict latency on another machine.

## Prespecify the study

Use the immutable `Plan` and persist its `root` before collecting outcomes. Keep the plan and private observations locally. Its fields fix the following decisions.

| Field | Purpose |
| --- | --- |
| `package` | Exact v1 release fingerprint, including publisher and destination |
| `base_root` | Existing graph pin when refining a graph. Required when importing a [recipient decision](exchange-recipient.md) |
| `valuation` | Integer `portable.Input` defining a common valuation unit, population and horizon |
| `features` | One to three `Feature` records with names, typed `Input` contracts and finite domains |
| `training`, `validation` | Disjoint rosters of opaque family fingerprints. Each roster allows up to 4,096 independent families |
| `bound`, `minimum` | A justified absolute bound on signed incremental benefit and the smallest acceptable benefit, in the declared units |
| `screen_cost` | Additional cost of applying the selective rule per family, including families that fall back to local operation. Defaults to zero |
| `min_families` | Complete independent families required per joint context in each phase, default 12 |
| `max_unmapped` | Maximum families whose context cannot be established in each phase, default zero |
| `max_shift_ppm` | Maximum change in context frequencies between phases in parts per million, default 200,000 |
| `alpha` | Combined error budget from 10⁻⁹ to 0.05, default 0.05 |

Declare a Boolean feature with `values=(False, True)`. Declare an integer feature with distinct values and a `cut` separating the two branches `x < cut` and `x >= cut`. Only the exact enumerated values qualify. The product of the domain sizes may contain at most eight joint contexts. For continuous measurements, define meaningful bins and their boundaries **before** collecting data. Treat changing the bins, costs, candidate set or outcome definition as a new study requiring fresh validation.

Each `Outcome` binds `plan=plan.root`, an assigned family ID and nonempty `lineage` of ancestor or cohort fingerprints. Use independently issued identifiers. Include shared data sources, development ancestry and overlapping studies in the lineage. The check refuses duplicate families, missing roster entries and reused lineage within or across the two phases. The host must establish genuine independence. New identifiers cannot turn related projects into independent replications.

Supply `facts` as observed [portable facts](exchange-portable.md), available by `started_at`. Record the common-horizon outcome at `measured_at`. Missing, disputed, forecast, expired, incompatible or out-of-domain facts send the family to the unmapped bucket. These families remain in the overall and unmapped summaries. Even when the policy tolerates a few unmapped families, a negative, unmeasured, failed or breached comparison in that bucket blocks qualification.

## Check feasibility before collecting outcomes

For a single feature with two possible values and complete mappings, check whether the planned sample could ever support a rule. By default `capacity` assumes every qualifying project gains the full bound and every excluded project would lose the full bound if it transferred. It uses the same simultaneous intervals, strict thresholds, screening costs and allowed change in population mix as the actual study.

```python
from librsi.exchange.conditions import capacity

best = capacity(plan)  # no outcome or holdout access
print(best.possible, best.training.minimum_inside, best.training.minimum_outside)
```

If `possible` is false, even those ideal results could not pass. For example, with a bound of 100, zero screening cost, zero minimum and the default confidence level, twelve families on each side meet the count floor but cannot overcome the interval width. Thirteen per side in each phase can qualify under perfect separation. Smaller effects, uncertain sampling and nonzero costs usually require more.

Pass the counts at the higher declared value as `training_upper=` and `validation_upper=` when the design fixes the allocation. Both orientations use these same counts. With unknown counts, the check searches for any feasible integer allocation on both rosters with one common orientation. Optional `gain=` and `loss=` are nonnegative magnitudes for a less optimistic scenario. The result only applies to that scenario. `possible_sides` identifies feasible directions. It cannot select a direction, estimate statistical power or establish expected value.

Use this check during design, before committing resources. Do not change bounds or exclude participants to make observed results pass. Keep the validation outcomes sealed through selection.

## Compare the same outcome horizon

For each independent family, measure the transferred method and every feasible local alternative against the same unchanged incumbent. A positive benefit always favors the measured method. Use integer units such as elapsed milliseconds or fixed-point metric increments. Include all prospective costs once, including measurement, configuration and operating changes. Reserve the separate `screen_cost` field for the incremental overhead of deciding whether to transfer.

```text
best local = max(0, all feasible local net outcomes)
increment  = observed transfer benefit − transfer cost − best local
```

This comparator gives the local methods the benefit of the best realized feasible choice per family. Retain negative increments. Keep missing results explicit. If a feasible `Local` has no measured net, the transfer benefit is missing, or measurement failed, the increment is unknown. Preserve costs, failures and breaches on every attempt. A completely measured breach remains visible and vetoes the branch.

Training and validation reject proven violations of the declared increment bound, including on held families. When a benefit is reported, `Outcome.increment_ceiling` subtracts the transfer cost and the best known feasible local net, including zero. A missing control can only lower the actual increment. A ceiling below `-bound` therefore invalidates the study even with a missing control or a failure. A ceiling above `bound` proves a violation only when all feasible controls are known. An incomplete comparison still contributes no measured increment.

Use `from_decision` with an existing recipient slate to recover its pre-decision facts, candidate identity and feasible local methods. Preserve the exact candidate graph with `base_root=candidate.expected_root`. The host supplies independent, common-horizon measurements. Projected option values and conditional forecasts are excluded. In the following call, `panel_id` identifies the final paired comparison.

```python
from librsi.exchange.conditions import from_decision

outcome = from_decision(
    plan, decision, candidate,
    family=family_id, lineage=(panel_id,), measured_at=finished_at,
    benefit=measured_benefit, cost=measured_cost,
    local_net=measured_local_nets, failures=failures, breaches=breaches,
)
```

The decision root joins the lineage. A missing feasible local method in `local_net` stays unmeasured. Include methods that cleared the hard requirements but had an inconclusive gain or net projection. An uncertain forecast must not remove a strong measured comparator. Rescreen legacy decisions that excluded a local alternative solely as an already tested method. An unknown or ineligible method in that map is rejected. Use an authorized independent measurement design that includes failed, held and counterfactual cases. Selecting only successful adoption records would bias the estimate.

## Freeze, validate and compile

```python
from librsi.exchange.conditions import fit

trained = fit(plan, training_rows)
if trained.selected is not None:
    report = trained.validate(validation_rows)
    if report.qualified:
        graph = report.compile(base=original_graph)
```

Use `report.compile()` for a first graph without a base pin. A pinned study requires the original graph and preserves its inputs, calculations, assumptions, exclusions and requirements. The compiler appends exact domain checks and one additional requirement. It rejects name or type conflicts, older versions and graphs exceeding portable limits. Supply `version=` explicitly if intervening submissions consumed the next number. New graphs go through the same independent review and recipient pinning process as any other revision.

The selection procedure checks both directions of each prespecified split. Each joint context needs enough complete families. Every accepted cell must have a lower bound strictly above the minimum after screening cost. Any failed, breached or incomplete result inside the proposed branch blocks it. Its pooled lower bound must also exceed the opposite branch's upper bound.

Each split compares selective transfer with two simpler policies. `vs_local` credits the accepted branch's increments relative to always choosing the strongest feasible local option. `vs_blanket` credits the increments avoided by falling back to local options outside the accepted branch, including unmapped contexts. Both charge screening on **every** family. Each lower bound must be positive at the empirical mix in both phases. A branch that does especially well when blanket transfer already benefits everyone cannot by itself justify the extra restriction.

Among passing splits, training maximizes the smaller of the worst cell's clearance above the minimum and the pooled contrast. Ties follow feature name and then the lower branch first. If none qualifies, leave the holdout unused.

Validation checks only the selected direction. It repeats the support and safety checks and bounds the empirical total variation of joint context frequencies, including the unmapped bucket. If validation fails, the procedure abstains. It never searches the holdout for another rule. Keep holdout data isolated and commit to one validation attempt. The local module can check roster identity and declared overlap. It cannot prevent an operator inspecting or reusing data elsewhere.

### Support and uncertainty

For `p` features and `c` joint contexts the calculation reserves `K = 2 × (2p + c + 2)` looks across both phases. These cover the two arms per feature, all cells and the overall and unmapped summaries. For a group of `n` independent families and increments bounded by ±B, the two-sided Hoeffding radius is `B × sqrt(2 × log(2K / alpha) / n)`. Unknown increments take −B for the lower endpoint and +B for the upper endpoint. Bounds round outward in integer units and clip to the declared range. The empty group retains the whole range. Policy comparisons use the simultaneous group bounds weighted by the observed family counts. Their intervals condition on this mix. They do not account for sampling uncertainty in future context frequencies.

The intervals require a valid predetermined bound, independent sampling and representative families conditional on context. They describe group means. They do not guarantee an individual result. A frequency check cannot detect all changes in hidden variables, measurement quality or selection. Continue independent local verification and reassess as context changes.

Keep `report.to_dict()` and `report.root` for the local audit. The report includes signed totals on known comparisons, support, costs, adverse counts, missingness, both phases and evidence digests. Repeating the calculation with the same records in any order reproduces the root. The compiled graph carries the contracts, allowed values and selected test. It adds no family identifiers, outcome rows or private aggregate statistics. Review all labels and domain values for disclosure before publication.

## Check a received condition

A receiving host can recognize the exact program allowed by an approved plan. An authorized reviewer with the private observations can also reproduce the selection. Keep those checks separate.

```python
from librsi.exchange.conditions import inspect_condition, replay_study

# On the receiving host, use a plan and base obtained through a trusted channel.
branch = inspect_condition(plan, received_graph, base=original_graph)

# Only in the review environment, with permission for both complete rosters.
verified = replay_study(plan, training_rows, validation_rows, expected_root=report_root)
if not verified.qualified or verified.compile(base=original_graph).root != received_graph.root:
    raise ValueError("Hold this condition")
```

`inspect_condition` reconstructs the program and compares the entire graph, including the package, version, input definitions, original claims, allowed values and cut. Pin a nonconsecutive version explicitly in both calls if one was approved. The returned `Branch(feature, upper)` describes a test. For a Boolean, the upper side selects true. For an integer, the upper side includes the cut. A different study or the opposite selection can produce a valid program. Structural agreement alone cannot say which side won.

`replay_study` requires the original plan, an independently pinned report digest and all authorized observations. It repeats selection on development families and evaluates that choice on the reserved families, including adverse cases. A reproducible hold remains a hold. Different costs, missing rows, shared ancestors or a mismatched digest prevent a successful replay. Even successful replay depends on honest observations and a justified sampling design. Opaque family commitments can reveal membership when the identifiers are guessable. Keep rosters and receipts within their approved audience.
