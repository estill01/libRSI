# Test a shared method on the recipient's own workload

A recipient can compare a shared method with leaving its system alone and with its best independently measured local option. The agent can then spend a bounded evaluation budget, check protected groups and withdraw advice when the effect changes. Every executable route, evaluator and permission comes from the host.

Run the [standalone example](../examples/recipient_study.py) in an environment with libRSI installed.

```sh
python -I examples/recipient_study.py
```

The example runs three routing rules on generated tickets. A recipient measured **+47.51 percentage points** for `code` against `default` in 2,048 fresh pairs. Accounting for uncertainty in the local `keyword` rule and all planned costs left a lower projected advantage of $65.48 over 4,096 uses. After the intake field changed meaning, a separate 2,048-case window measured **−42.77 points** against `default`. The same bound host then chose `default` first. The example uses the larger exploratory design from the [held-out comparison](recipient-benchmark.md). The original 384-pair studies had insufficient evidence to qualify any transfer.

## What the host grants

| Operation | Host input | Result |
| --- | --- | --- |
| `compare` | A fixed slate of releases, pinned knowledge, assumptions, alternatives and a timestamp | An offline scenario calculation |
| `Agent.screen` | Current source, registered host, profile, study ID, slate and policy | A durable decision with every option, including holds |
| `Agent.trial` | Trial grant, candidate, fresh panel, observation callback and ledger | `eligible` or `hold` with measured effects |
| `Agent.bind` | Separate advice grant and a callback returning current local facts and assumptions | A short lease on ordering an already funded discovery route |
| `Agent.monitor` | Separate monitoring grant, new window ID, fresh panel, callback and ledger | `retain` or `withdraw` |
| `Agent.revoke` | Screened study ID and owner reason | Durable local stop for new measurements and live advice |
| `Agent.history` | Current agent profile | Original decisions by study ID, including abstentions |
| `Agent.audit` | Study ID | Private decision, reservations, grants, effects and revocation history |

The package supplies data. The host controls credentials, budgets, the allow-list, local observations, deployment and any application rollback. A `Grant` is an instruction constructed in trusted host code. Keep its constructor behind the host's own authorization checks. A serialized decision, model response or registry record carries no permission. Nothing in this workflow automatically publishes a measurement.

## Integrate with an existing Exchange host

Use a durable [Exchange](exchange.md) registration with a single objective, ordinary independently callable routes and a catalog in the same journal and profile as the agent. Register the baseline, proposed method and local alternatives. Include all allowed challenger methods in the scoring profile. Keep the original host for each operation and pass only the leased host to discovery.

In this excerpt `knowledge` is a reviewed [portable graph](exchange-portable.md), `pinned_root` is its independently approved digest, and `facts_now()` reads host observations. The example file contains the complete registry, host, panel, ledger and observation setup.

```python
from librsi.exchange.recipient import Agent, Alternative, Candidate, Grant, Policy, Protection

agent = Agent(path, profile=owner)
policy = Policy(
    destination=approved_destination,
    expires_at=end,
    max_cost_usd=60,
    max_screens=4,
    max_monitors=2,
    monitor_cost_usd=5,
    protections=(Protection(stratum="urgent", min_groups=64, floor=0),),
)

def current():
    return Candidate(
        knowledge=knowledge, expected_root=pinned_root, registered=True,
        facts=facts_now(), success_probability=0.75, access_usd=7, setup_usd=12,
    )

alternative = Alternative(
    method="keyword", workload=profile.workload, evidence=local_study,
    strata=(("urgent", urgent_subset),), setup_usd=2,
)
study = "routing-v1"
decision = agent.screen(
    source, host, profile, study_id=study, policy=policy,
    candidates=[current()], alternatives=[alternative],
)
```

Set `registered=True` for a registry publication. The agent checks the published graph against the exact current release on screening, trial, lease renewal and monitoring. A missing, changed or withdrawn publication fails closed. Use the default `registered=False` only for an independently supplied local graph with its own trusted pin. The pure `compare` helper lacks a live source and holds registry-required candidates. It also lacks host, catalog and prior exposure checks.

Only `decision.action == "trial"` can lead to a shared comparison. A `local` or `unchanged` result ends the transfer path. For a slate with multiple candidates, resolve the winner by both `decision.selected` and `decision.chosen.candidate`. The host issues separate grants after applying its policy to each action.

A successful prior trial or retained monitor can supply `Alternative.evidence` on a later slate. Supply the original `Impact.observed` aggregate and any required local strata. A duplicate proposal for the same comparison still receives `already_tested`. An unfinished comparison, a pending monitor, an adverse result, revocation or a catalog veto blocks local reuse.

Each stratum represents a disjoint subset of one study. The reported counts must fit the whole study and the omitted groups must be capable of producing the remaining gain. If the strata cover all complete pairs, their weighted means must reproduce the overall gain, operating cost delta and latency delta. Keep the original precision.

For a known trial or monitor cohort, changing the aggregate or a recorded stratum's label, membership, counts or gain gives `conflicting_evidence`. The private `Impact.strata` records include a digest of each protected stratum's attempted groups. If a historical record lacks those digests, the agent holds a proposal to reuse its stratum results with `unverified_stratum`. The host still attests to membership, independent sampling and evidence beyond the recorded measurements.

```python
def grant(action, batch=None):
    return Grant(
        decision=decision.root, action=action, expires_at=end,
        panel=batch.root if batch is not None else None,
        basis="recorded" if batch is not None else None,
    )

if decision.action == "trial":
    effect = agent.trial(
        source, host, profile, study_id=study, candidate=current(),
        grant=grant("trial", panel), panel=panel, measure=observe, ledger=ledger,
    )
    if effect.status == "eligible":
        leased = agent.bind(
            source, host, profile, study_id=study,
            grant=grant("advise"), current=current, lease_seconds=30,
        )
        # The host supplies a fresh follow-up panel when it is time to recheck.
        update = agent.monitor(
            source, host, profile, study_id=study, window_id="next",
            candidate=current(), grant=grant("monitor", follow_up),
            panel=follow_up, measure=observe, ledger=ledger,
        )
audit = agent.audit(study)
```

Use `recorded` only on observed cases. A scoring profile must explicitly accept any other basis. The host supplies the true case lineage and prespecifies the strata before seeing outcomes.

### Changes observed during screening

A later screen can disable an older advice lease in the same owner profile. The agent checks the registry identity before and after reading the proposed packages. Both reads must identify the same non-sample registry, membership and approved destination. This check relies on the host's trusted source and transport. Each screen with candidates can make two identity calls. A missing or superseded graph can require a second read of its parent package. This traffic depends on the submitted slate and registry replies. No previous approvals, local facts or group digests are sent.

* A confirmed package retirement (410), supersession or changed release snapshot invalidates advice based on that earlier package. This includes new evidence, even when the package ID is unchanged.
* A confirmed graph replacement or missing pin affects only advice requiring that publication. The agent rechecks the parent snapshot after a graph 404 or 409. An independently pinned local graph remains usable while its parent release is current. New screens record `requires_publication` for the chosen trial. For older screens the candidate digest must match exactly to establish that registration was required.
* A package 404, timeout, unverifiable identity or inconsistent parent cannot establish a correction. A later screen checks only its own named candidates. Other leases still need their own renewal or explicit revocation.
* A new screen and its invalidations commit together. The check covers approvals already issued before the reads and still current at commit. The private audit records a reason and the new decision digest. Historical results remain available. No study is permanently revoked by this check.

Replaying the original request with a changed result still raises `ValueError` and leaves the original decision intact. If the registry confirms a correction to the selected package or its required publication, the agent first records an invalidation for that study alone. A different request under the same study ID or a revoked study has no such authority.

Inspect `agent.audit(study_id)["invalidations"]` after a rejected replay. The `replay` entry links the original request, decision and approval to the first conflicting decision digest, the observed release or publication pin and any relevant registry status. The agent records identical corrections once across restarts. A successful fresh bind can issue new advice if all checks pass. The same correction can then stop that new lease. Previously disabled leases stay disabled.

## How selection works

The unchanged baseline has zero incremental value. A feasible local alternative needs a matching workload, independent host-attested aggregate evidence, fresh observations, adequate support and any required stratum results. Its conservative value is the number of uses times a per-use margin, less setup. Previously spent study costs are sunk. The examples count those costs separately when comparing policies.

Each shared option must first pass Exchange v1, the current destination, the graph pin and all applicable claims. A graph can reject a proposal. A clear computation still leaves the source assumptions, transfer probability and recipient effect to check. The agent also enforces host registration, prior local comparisons and catalog vetoes.

For a shared method, let `L` be the worst lower gain bound across the publisher and replications, `D` the largest reported operating cost increase per use, and `p` the host's estimated chance of a successful transfer. Let `F` be the best feasible fallback value excluding the tested method. The scenario calculation is

```text
margin     = L * value_per_unit - D
setup      = setup_usd + max_monitors * monitor_cost_usd
upfront    = trial_cost + access_usd
net        = p * (uses * margin - setup) + (1 - p) * F - upfront
increment  = net - best_of_local_and_unchanged
```

The agent considers a trial only when this scenario increment exceeds the configured hurdle. The estimate compares downside values for ranking. It cannot establish a gain over the local method. The per-study cost cap covers upfront costs plus the larger of setup and fallback setup. Access represents unavoidable preparation overhead. The ledger prepays evaluation calls and the specified trial or monitor cost. The host meters other overhead and supplies a shared parent ledger for aggregate limits across studies. The scenario does not spend or reserve external resources.

The policy counts every candidate and local alternative against `max_screens`, including rejected options. A profile, target, stage, workload family and metric share one policy until expiry. The simultaneous two-sided Hoeffding bounds divide the error budget across the screen limit and, within a screen, the included reports plus all planned local looks and strata. For independent equally weighted pairs, metric span `s`, `n` complete groups and `m` planned comparisons, the radius is `s * sqrt(2 * log(2*m/alpha) / n)` plus reported systematic uncertainty. Clip each endpoint to the attainable effect range. These bounds cover assigned paired effects under those assumptions. They do not calibrate future demand, monetary valuations, operational costs, `p`, selection outside the declared horizon or transfer to a changed population.

## What qualifies after measurement

Each fresh paired test measures the shared method against the incumbent. To compare it with independently tested alternatives, use the **lower** bound on the transfer and the **upper** bound on each local option. Subtracting two lower bounds would reward uncertainty in a local estimate. With the same baseline, population, measurement contract, horizon and valuation across studies, compute

```text
local_upper     = max(0, max_i(uses * (upper_i * value_per_unit - extra_cost_i) - setup_i))
conditional_net = uses * (worst_lower_gain * value_per_unit - worst_extra_cost) - setup - upfront
increment_lower = conditional_net - local_upper
```

The incumbent contributes zero. The local ceiling includes every otherwise admissible, potentially worthwhile option, including ones whose lower bound alone misses the gain or net threshold. Such an option can prevent a claim of superiority even if its lower bound cannot justify using it as a fallback. An option that fails a hard requirement such as a protected-group floor cannot serve as a comparator. Include the strongest available local methods on the original slate. This comparison cannot account for omitted methods or unmeasured local search.

The transfer uses the lowest gain bound and highest operating cost across the source reports, trial and current window. The success probability drops out once the trial is measured. The trial and every monitor require `increment_lower > min_increment_usd` in addition to the ordinary gates. The reason `increment` records a missed hurdle. `Impact.comparator` names the method setting `local_upper_usd`. The signed `increment_lower_usd` is the remaining projected margin under those assumptions. A negative lower bound means the trial failed to demonstrate sufficient advantage. It need not mean that the transfer actually lost.

Because the bounds hold simultaneously, this calculation can use independent studies against the same incumbent without assuming independence across methods. The resulting margin still depends on stable populations and the stated cost assumptions. A direct head-to-head comparison on a common fresh panel can give a different, more precise measurement. The [routing study](recipient-benchmark.md) performs that separate check on frozen policy choices.

## Measurement and failure handling

- Each trial uses the v1 recipient's balanced randomized order, one fresh case per independent group, and two observations per case. Monitoring follows the same measurement contract on fresh groups. The journal fences registered panels, trial and monitor exposures and related research. The lease ends when evidence for any local option contributing to the ceiling expires.
- `Option.evidence` preserves the primary published or local aggregate. The private `audit(study_id)["cohorts"]` list records group digests from **all** screened reports, including local strata, replications and rejected options. Before paying for new work, a trial or monitor checks the whole proposed panel and each named stratum against those digests across this profile. A match blocks the measurement even if the label or row order changed. Standalone trials use the same check and also consult their current release. A later disclosure does not invalidate the earlier trial's completed replay. The host must still exclude partial overlap, inconsistent group identifiers and undisclosed cohorts.
- Older screens without this list still supply any recorded primary digests. A single release can be checked against its pinned snapshot. A historical screen containing a local alternative or another fetched release cannot establish complete cohort provenance. Its history, audit and revocation remain available. **A new screen cannot infer missing historical digests.** Omitting the earlier alternative or publication can leave a previously summarized subset or replication unrecognized. [Check old screens offline](#recover-historical-group-digests-offline) before granting new measurements.
- Missing pairs, hard breaches, weak effects, stale evidence, incompatible costs and protected-stratum failures can block use. The local lower bound must clear the profile threshold and every protected lower bound must meet its own floor. A monitor whose upper bound falls below the trial lower bound also withdraws advice. The conditional projection includes the source, trial and current window, and compares against the prior local alternative.
- Call `agent.revoke(study_id, reason=...)` to withdraw a screen before its trial, during a trial or while monitoring. Each new measurement and pair reduction checks the shared journal independently of the original process. A committed stop blocks the next dispatch and interrupts the study with `PermissionError`. An explicit permission refusal from a measurement also stops the run. A missed or failed measurement for another reason counts against the study.
- An already dispatched function can still finish. For immediate interruption the host needs cooperative cancellation or its own worker controls. No journal lock spans a host call. A local ledger cancellation stops dispatch on that ledger. It does not write an owner revocation or recall a disclosure. The remote registry is checked at refresh boundaries.
- At final refresh, a cancelled ledger, a lost grant or a local veto can still prevent approval. A monitor grant cannot extend an earlier advice approval. A replay cannot recreate a missing grant. The reservation remains charged even if the final refresh withholds advice.
- Reusing a completed request replays the aggregate while its bindings remain current. An interrupted measurement stays charged and its groups stay protected. Pending or interrupted monitoring suppresses advice. Use the local audit for a historical result after expiry or revocation.
- A screen reserves its derived trial identifier for the `Agent`. A standalone `Recipient` can read the resulting history and replay a completed aggregate. It cannot open the screen’s study, approve the result or grant a lease. Bind or monitor through the agent with a fresh grant. Missing trial authority blocks monitoring before it is charged. Standalone trials continue to use `Recipient` directly.
- Historical eligibility labels remain in the audit. A lease or follow-up on an older study requires the current local comparison check. A screen that previously excluded a local alternative solely as `already_tested` cannot support new advice.
- Dispatch checks current local facts, catalog and journal. Registry reads occur outside dispatch on renewal, with a lease of 1–60 seconds. A lost publication can therefore remain undetected until refresh or expiry. A rejected grant cannot read the current context or invalidate another lease.
- Once a renewal passes its study and grant checks, a failure to retrieve or validate the current context, release or graph invalidates earlier agent leases on that study. A later successful bind can grant a new lease. Older handles stay disabled. The journal records one invalidation per failed refresh, with an unknown time if the clock fails. Unexpected provider exceptions and cancellation still reach the caller. If the local journal itself cannot be written, stop dispatch at the host until it can record the withdrawal or the leases have expired. An owner can revoke locally at any time.
- `Impact.observed` reports signed gain in metric units, operating and latency deltas, groups, failures, breaches and evaluation cost. `gain_error` compares the measured mean with the publisher's point estimate. `paired_operating_savings_usd` sums measured cost differences over the window. `paired_value_usd` adds a host-assumed value for the metric gain. Incomplete windows have no aggregate value claim.
- `forecast_net_usd` and `conditional_net_usd` are projections over the host's assumed usage. Neither measures realized income. Keep raw facts, observations and the local journal private. The audit uses commitments and aggregates, which can still identify sensitive patterns. Integrity checks detect inconsistent journal edits but cannot protect against a compromised host.

## Recover historical group digests offline

After upgrading an existing journal, `agent.cohort_gaps()` lists older screens without complete group digests in this owner profile. For each one, supply the exact saved `Profile`, every local `Alternative` with its strata and each successfully fetched `Release` as it stood at screening. Include every rejected release and its then-visible replications. Skip unavailable candidates. Keep these archives private.

```python
def recover(agent, archives):
    for study_id in agent.cohort_gaps():
        if study_id not in archives:
            continue
        profile, alternatives, releases = archives[study_id]
        agent.attach_cohorts(
            study_id, profile, alternatives=alternatives, releases=releases,
        )
    return agent.cohort_gaps()
```

The offline check reconstructs the original request and compares every release snapshot with its recorded digest. A later copy with different reports fails this check even when the package ID is unchanged. Matching inputs append a profile-scoped `cohort_supplement` visible in `agent.audit(study_id)`. Repeating the attachment has no further effect. Trials and monitors consult these exclusions before charging. The original decision, reservations, grants, lease limits and revocations stay intact. This procedure cannot reopen an old mixed screen.

The journal can enforce only the digests it has. If recovery raises an error or any gaps remain, withhold new measurement grants until the host can independently rule out reuse against the original manifests. Even complete digests cannot identify arbitrary partial overlap.
