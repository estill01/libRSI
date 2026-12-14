# Delegating a search space, cases and measurements

A trusted host registers the available changes, evidence and measurement providers. A session can choose among those registrations. Keep credentials, raw labels and calibration reports in the host's private storage. Treat a change in executable behavior as a new registration version.

## A runnable example with exact answers

This small population consists of integers with an independently checkable odd/even label. The base classifier can only predict a constant. The host allows libRSI to try a new bit mask. Each stage measures all eight members of its designated finite block, so the example uses `census=True`. A recommendation changes no live state.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from librsi.search import Integer
from librsi.sessions import Case, Criterion, Extension, Goal, Host, Metric, Request, Scope, Sessions
from librsi.sessions.curation import CaseSource

scope = Scope(
    {"bias": [0]},
    extensions=(Extension("bits", Integer(0, 1), 0, "mask-v1", lambda b: (1 << b) - 1),),
    protected=("labels",),
)
cases = CaseSource(
    "integer-blocks", "v1",
    tuple(Case(f"value-{i}", i, time=i) for i in range(32)),
    permitted=True,
).curate(development=8, confirmations=(8,), verifications=(8,), audits=(8,), seed=42)
metric = Metric(
    "accuracy", "fraction", "maximize", "correct parity / inputs",
    "eight integers per block", "mask-eval-v1", "remainder-v1", aggregation="rate",
)

def evaluate(config, cohort):
    return [
        {"accuracy": ((c.payload & config["bits"]) + config["bias"]) == c.payload % 2}
        for c in cohort.cases
    ]

host = Host(
    "parity", {"bias": 0}, scope, cases, evaluate,
    {"accuracy": metric}, {"dollars": 4},
    {stage: {"dollars": 1} for stage in ("search", "confirmation", "verification", "audit")},
    goal=Goal((Criterion(metric),)), census=True,
)
with TemporaryDirectory() as directory:
    with Sessions(Path(directory), host) as session:
        result = session.start("parity-1", Request())
    assert result["recommended"] == {"bias": 0, "bits": 1}
    assert result["active"] == {"bias": 0, "bits": 0}
    assert result["audit"]["qualified"]
    with Sessions(Path(directory), host) as session:
        assert session.start("parity-1", Request())["spent"] == result["spent"]
```

### Scope and substitutions

`Scope` records the original and expanded search spaces, defaults, protected names, binding origins and versions. An absent extension resolves to its default even for the baseline. Choose a default that preserves the system's original behavior. The saved candidate holds the parameter value. The host receives `scope.execute(candidate)`, a JSON value produced by the registered adapter.

Use `scope.proposals(limit, strategy=..., development=..., ledger=..., seed=...)` in a paid preparation callback when a provider should propose new dimensions. A provider can return a native `Proposal` with a matching registered dimension. Its search context contains development observations and exclusions. Call `scope.freeze(...)` before returning candidates to the session. The native grid can enumerate the authorized domain without an external provider.

For structural edits, `Extension.component(name, original, alternatives)` checks each candidate with `Procedure.substitute`. It preserves the signature, conditions and allowed transformations. The selected value resolves to a procedure document. Reconstruct it with `Procedure.from_dict` and run it with the shared ledger. Supply a registered `environment` for additional host implementations. Replacing existing fields, extending protected names, declaring effects or requesting an unbound implementation fails. Python callbacks run with the host's own permissions. The host must enforce purity and isolate untrusted code.

## Curating independent cohorts

Use stable case and entity IDs from an authorized, versioned snapshot. Include all source ancestor IDs for derived inputs, even when their words or identifiers have changed. An absent entity means the case itself is the independent unit. Multiple observations on one person must share the same entity. Label availability time belongs in `outcome_time`. Keep held-out answers with the independent evaluator.

* `CaseSource.curate` requests **independent group counts** for development and each confirmation, verification, audit and monitoring batch. It orders entities by time and uses a seeded tie break. Repeated observations stay together. A group spanning a later partition produces a request for later groups. Set `as_of` to the development cutoff when outcomes are delayed. The default is the latest development input time.
* Pass an expected stratum mixture to `expected` to record total variation and underrepresented strata. A missing required stratum or too few groups produces a specific data request. Exact repeated rows count once. Reused IDs, payloads and shared ancestors across independent groups are rejected. The host must supply honest lineage and timestamps.
* A registered `transform` receives an immutable payload only after the original partitions pass validation. Supply its `transform_id` and a bounded ledger. Each call consumes one compute unit. A transformation cannot reuse another group's input. `generate_stress(name, generator, count=..., seed=..., ledger=...)` also charges one unit per generated case. Its generator receives the seed and index and must provide source ancestry. Put those cases in `stress=(... ,)` for separate diagnostics. They cannot qualify an outcome.
* For a new investigation, privately persist `exposure_manifest(cohorts)` from `librsi.sessions.curation`. Supply the recovered documents in `previous=(manifest,)` when curating a successor. This conservatively excludes every previously reserved entity and inputs linked by ancestry or original or transformed payload. New manifests carry those exclusions through later generations, including checks on stress cases and scorer references. For older snapshots with no inherited exclusions, pass all the earlier manifests. A session restart uses the original frozen cohorts and source version.
* Evaluators return one mapping per case, in order. `Cohort.rows` binds the registered case ID, cluster and stratum. A supplied `_id`, `_cluster` or `_group` must agree. Raw case payloads stay out of the public cohort descriptor.

## Choosing the study

Use `bind_study` to delegate the design for an existing host with a registered goal and confirmation cohorts. The host declares what is observable and the permissions actually granted. The library selects the measurement method, pins the primary metric and reference, sizes the study and checks all registered evidence batches before spending. The following continues the parity example.

```python
from dataclasses import replace
from librsi.sessions.studies import bind_study

def labeled(config, cohort):
    return [{**row, "_source": metric.reference} for row in evaluate(config, cohort)]

checked = bind_study(
    replace(host, evaluate=labeled),
    outcome="known-label", effect=0.5, sd=0.1, permissions=("replay",),
)
with TemporaryDirectory() as directory, Sessions(Path(directory), checked) as session:
    preview = session.plan(Request())
    assert preview["ready"] and preview["study"]["method"] == "paired-replay"
    assert session.start("checked-parity", Request())["audit"]["qualified"]
```

For a standalone calculation, pass `plan_study(cohorts.confirmations[0], outcome=..., effect=..., sd=..., reference=...)` from `librsi.sessions.studies` as `Host.study`. The plan names the sampling unit, required independent groups, attainable power, intended effect, optional precision and strata, and an allocation over comparisons and planned looks. Inspect the session preview for inadequate evidence or missing authority.

| Outcome | Authorized measurement | Fields required on each protected observation |
| --- | --- | --- |
| `known-label` | Paired replay with permission `replay` | `_source` matching the reference revision |
| `new-response` | Fresh blind judgment with permission `judge` | `_source` matching the reference revision and `_candidate` equal to `digest(executed_config)` for the evaluated configuration |
| `satisfaction` | Matched randomized study with permission `randomized` | The two fields for a new response plus `_protocol` and the measured `_response_rate` for the arm |

For a new response or a satisfaction study, hash the configuration delivered to the evaluator after `Scope.execute` resolves extensions. For satisfaction, predeclare `protocol` and `minimum_response`. The host must handle lawful allocation, a survey for each arm, matching, response-bias checks and truthful collection. Each group ID denotes an independent matched pair. Existing ratings of an old reply cannot establish customer reaction to a new reply. The session validates these links at each protected gate. Standalone callers can use `study.observe(config, cohort, rows)` on the original cohort.

The survey requirement follows every selected satisfaction metric, including a secondary objective or hard constraint. The built-in design recognizes `satisfaction` and `csat` in registered names and aliases, including names such as `support.csat` and `customer-satisfaction`. Register an explicit alias when a local key has a different meaning in ordinary language. In a mixed goal, `bind_study(..., outcome="satisfaction")` pins `_source` to the survey reference even if another objective has priority. A single survey binding requires the selected satisfaction metrics to share that reference. Their keys appear under `survey_metrics` in the study preview.

Report one consistent response rate per arm. For each survey metric, the fraction of rows with an actual response must support the reported rate. At least the declared minimum fraction of independent groups must have a response and every required stratum must have respondents. Missing ratings cannot count toward coverage, even under a scoring rule that treats nulls as zero. A standalone randomized `plan_study` treats every measurement field as a survey outcome. These checks cannot authenticate reported data or detect undisclosed sampling bias.

The reported `attainable_power` models a two-sided paired Student test on independent differences with the supplied standard deviation. Precision is the desired confidence interval half-width. For manual designs, supply comparisons and looks that cover the session's tightest error allocation. With `L` registered assessments and `K` criteria, `bind_study` plans against `goal.alpha / (6 × K × L × (L + 1))`. Its schedule includes confirmation, verification, audit and monitoring. Submitting an incompatible reference, a changed schedule or an outcome that uses a historical label for satisfaction produces a planning question.

For sampled bounded means and rates, `bind_study` also reports `bounded_gain_groups`. It plans for the paired gain to clear zero under the session's bounded interval, allowing a one-sided sampling deviation at the desired power. The larger of the two group requirements applies. Repeated observations reduce effective sample size to the square of total observations divided by the sum of squared entity counts. A subgroup objective uses its own observations. The calculation addresses the primary gain only. It cannot guarantee the requested target, every constraint or the final decision. A sampled primary p95 needs a separately justified quantile study. A declared finite census uses exact observations for its decisions.

## Paying for a development scorer

`ScorerPreparation` in `librsi.sessions.studies` connects evaluator fitting to the bounded preparation step. The host supplies an `EvaluatorPlan`, an incumbent `Proxy`, three independent sets of `ReferenceCase` observations on the unit scale, the target cohorts, implementation version, signal extractor and direct scorer. Reference inputs, families and target ancestry must be independent. Set `nuisance_signals=("length",)` when output length is a potential shortcut. Register separately measured constraints and secondary objectives through `protected`.

```python
from dataclasses import replace
from librsi.sessions.studies import ScorerPreparation

def bind_scorer(host, directory, plan, incumbent, train, validate, qualify, signals, direct):
    fit = ScorerPreparation(
        directory=directory, plan=plan, incumbent=incumbent,
        development=train, validation=validate, qualification=qualify,
        cohorts=host.cohorts, version="signals-v1", signals=signals, direct=direct,
    )
    return replace(
        host, prepare=fit.prepare, development=fit, evaluate=fit.evaluate,
        exploratory=fit.exploratory,
        costs={**host.costs, "preparation": {"evaluations": 32, "dollars": 2}},
    )
```

Include preparation in the authorized caps. The quote is a fixed price and an upper limit on fitting and screening operations. A failed fit cannot authorize a candidate. A successful fit saves a sealed JSON report in a private directory. Restarting verifies its identities and reconstructs the built-in linear proxy without refitting. Protect that directory with host access controls. Digests detect changes and do not authenticate a writer.

Alternatively, give `bind_study(..., scorer=fit)` the `ScorerPreparation` instance directly and register the preparation quote in `host.costs`. This explicitly selects the scorer's direct evaluator, preparation and development callbacks. It leaves existing preparation or development registrations intact by rejecting a conflicting binding. A preview checks metric availability, the permitted direction, source revision and protected roles before any fit. The proxy's reference ID must agree with its metric's registered reference. Preparation runs under the same session invoice as the search and checks.

Signals and direct evaluators receive the executed configuration and one immutable payload. They may accept `ledger` by keyword. Use a continuous mean metric for continuous predictions. Binary rate contracts require binary observations. A proxy can guide development on one unprotected metric. Each confirmation, verification, audit and monitoring observation comes from the direct provider. A missing direct provider requires exploratory mode, which cannot establish improvement. For a pre-authorized standalone fit, use `fit_scorer(..., ledger=ledger)`. Screen fresh external references with `scorer.check_drift(..., ledger=ledger)` before renewing the calibration. A failing check requires new qualification.

The delegated input tests in the checkout's `tests/test_delegated_inputs.py` exercise authorized discovery, replay, disjoint curation, a proxy-only win rejected on direct evidence, and all three study designs.
