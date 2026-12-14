# libRSI — Architectural target and implementation specification

**Status** — Proposed development specification  
**Scope** — General-purpose recursive self-improvement  
**Priority** — Immediate implementation, including self-improving search  
**Repository** — [estill01/libRSI](https://github.com/estill01/libRSI)

This specification accounts for the current GitHub `main` revision [`993129b`](https://github.com/estill01/libRSI/tree/993129b2a8d4509939cfa59d1d2c75cb25275ce8) and the five additional commits on [`dependencies/librsi` at `cf8dbc3`](https://github.com/estill01/libRSI/tree/cf8dbc39ed5357da5a6d63a6efbf27300df05a38).

The development branch already introduces several capabilities relevant to this specification, including component ablation, longitudinal effectiveness monitoring, multi-objective adaptive learning, statistically paired comparisons and improved workflow replay.

---

# 1. Product definition

**libRSI should be a general-purpose computational system for autonomously discovering, developing, experimentally establishing, adopting, maintaining and recursively improving methods of accomplishing objectives.**

A user or consuming application should be able to provide some combination of:

- An objective.
- An existing system, process or implementation.
- Available information and observations.
- Available computational and operational capabilities.
- Applicable constraints and permissions.
- Computational, financial and temporal budgets.
- Existing evaluation criteria, where available.

libRSI should independently determine how to pursue the objective, investigate opportunities for improvement, develop alternative solutions, establish their effectiveness and maintain the most successful solutions over time.

It should apply these same capabilities recursively to its own implementation and improvement procedures.

## 1.1 Principal capabilities

libRSI should autonomously:

1. Interpret objectives and determine what constitutes success.
2. Develop and improve evaluation criteria.
3. Discover opportunities for improvement.
4. Develop causal explanations for observed deficiencies.
5. Select appropriate investigation and optimization methods.
6. Develop entirely new algorithms and computational procedures.
7. Design informative experiments.
8. Execute and evaluate competing approaches.
9. Optimize the allocation of computational resources.
10. Adopt qualifying improvements within delegated authority.
11. Monitor, update, combine, suspend and retire existing capabilities.
12. Generalize and transfer discoveries across problems.
13. Improve its own methods of accomplishing all preceding activities.

## 1.2 Fundamental architectural principle

**Every computational procedure that contributes to improvement should itself be representable as a potential improvement target.**

This includes algorithms, prompts, programs, policies, heuristics, experimental procedures, search strategies, representations, models and combinations of these elements.

Changes to the mechanisms responsible for authorizing and validating self-modification require independently enforced controls.

---

# 2. Foundational architecture

I would organize libRSI around the following architecture.

```text
                     OBJECTIVES
                         │
                         ▼
               Objective interpretation
               Evaluation development
                         │
                         ▼
             Knowledge and observations
                         │
                         ▼
             Investigation and reasoning
                    JAZ / DSPy
                         │
                         ▼
               Search strategy selection
                         │
       ┌─────────┬───────┼────────┬──────────┐
       ▼         ▼       ▼        ▼          ▼
      JAZ      GEPA   Bayesian Evolutionary Symbolic
    Discovery          search     search     search
       │         │       │        │          │
       └─────────┴───────┼────────┴──────────┘
                         ▼
              Candidate construction
                         │
                         ▼
                Experimental design
                         │
                         ▼
              Execution and evaluation
                         │
                         ▼
               Selection and adoption
                         │
                         ▼
             Monitoring and maintenance
                         │
                         ▼
               Accumulated knowledge
                         │
             ┌───────────┴───────────┐
             ▼                       ▼
     Improve external target   Improve libRSI
             │                       │
             └───────────┬───────────┘
                         │
                         └──── Repeat
```

All stages should participate in shared systems for:

- Persistent knowledge.
- Versioning and identity.
- Evidence and provenance.
- Resource accounting.
- Dependency tracking.
- Experimentation.
- Authorization.
- Recovery and rollback.
- Recursive improvement.

---

# 3. Three simultaneous levels of optimization

All three levels are immediate implementation requirements.

| Level | Subject of optimization | Example |
|---|---|---|
| **L0 — Target improvement** | The original system or process | Improve a search ranking algorithm |
| **L1 — Improvement strategy** | The methods used to improve the target | Discover a better way to generate ranking algorithms |
| **L2 — Recursive improvement** | The mechanisms that develop and select improvement strategies | Improve the system that discovers algorithm-generation methods |

The architecture should support additional levels through recursive application of the same machinery.

There should be no hardcoded conceptual limit on recursion depth. Actual execution should remain bounded by evidence requirements, authorization, resource availability and expected marginal benefit.

## 3.1 Recursive optimization objective

Suppose a target \(X\) is improved using a strategy \(S\), operating under budget \(B\).

\[
X' = S(X,B)
\]

We evaluate the resulting improvement using a utility function \(U\).

\[
\Delta U = U(X')-U(X)
\]

We can then optimize the strategy itself across a distribution of problems.

\[
S^* \in \arg\max_S
\mathbb E_{X\sim\mathcal D}
\left[
U(S(X,B))-U(X)-\lambda C(S,X)
\right]
\]

Where \(C\) represents the cost of conducting the improvement, expressed in compatible utility units.

The same formulation can recursively apply to the mechanism that discovers \(S^*\).

The implementation should also support multiple objectives, hard constraints, Pareto frontiers and explicit tradeoffs where a single utility function is inadequate.

---

# 4. Foundational computational dependencies

Dependency freedom should be removed as an architectural objective.

libRSI should aggressively exploit mature computational libraries wherever doing so increases capability, reliability, development efficiency or performance.

## 4.1 Standard computational environment

| Library | Intended responsibility | Priority |
|---|---|---|
| [JAZ](https://github.com/jaz-lang/jaz) | Autonomous exploratory computation and algorithm discovery | P0 |
| [DSPy](https://github.com/stanfordnlp/dspy) | Programmable and optimizable semantic reasoning | P0 |
| [GEPA](https://github.com/gepa-ai/gepa) | Reflective evolutionary optimization | P0 |
| NumPy | Numerical computation | P0 |
| SciPy | Statistical analysis and numerical optimization | P0 |
| Optuna | Adaptive parameter and configuration optimization | P0 |
| SymPy | Symbolic computation and algebraic manipulation | P0 |
| Z3 | Constraint satisfaction, logical verification and counterexamples | P0 |
| NetworkX | Graph analysis and algorithmic relationships | P0 |
| BoTorch / GPyTorch | Advanced Bayesian optimization and experiment selection | P1 |
| pymoo | Multi-objective evolutionary optimization | P1 |
| PySR | Symbolic regression and mathematical discovery | P1 |
| scikit-learn | Predictive modeling, clustering and meta-learning | P1 |
| OR-Tools | Combinatorial optimization and scheduling | P1 |
| PyMC | Probabilistic modeling and Bayesian inference | P1 |
| Ray | Distributed experimental computation where justified | P2 |

JAZ, DSPy and GEPA should be standard, first-party computational capabilities.

Other libraries should be introduced according to demonstrated functional requirements and compatibility, with particular consideration for overlapping functionality and installation costs.

## 4.2 Immediate repository changes

The existing repository explicitly enforces zero runtime dependencies through its [release specification](https://github.com/estill01/libRSI/blob/993129b/docs/release-gate.md) and [release audit](https://github.com/estill01/libRSI/blob/993129b/tests/block26_release_audit.py).

These constraints need to be revised.

| Task | Implementation |
|---|---|
| DEP-001 | Remove the zero-dependency requirement from architectural and release documentation |
| DEP-002 | Replace the corresponding release audit with dependency compatibility and reproducibility checks |
| DEP-003 | Establish JAZ, DSPy and GEPA as standard dependencies |
| DEP-004 | Establish compatible Python requirements and CI coverage |
| DEP-005 | Introduce reproducible dependency resolution and tested version ranges |
| DEP-006 | Audit existing custom computational implementations against mature alternatives |
| DEP-007 | Validate clean installation, import performance, compatibility and execution |
| DEP-008 | Preserve replaceable interfaces for all major computational dependencies |

JAZ currently requires Python 3.12 or later, while libRSI currently supports Python 3.11. I would propose advancing the minimum supported version to Python 3.12, with explicit migration documentation.

---

# 5. Principal implementation workstreams

## Workstream 1 — Generalized computational representations

**Priority — P0**

The system needs a common representation of whatever is being improved, including its own computational procedures.

A target should be capable of representing:

- A numerical parameter.
- A configuration.
- A function.
- A mathematical expression.
- An algorithm.
- A prompt.
- A DSPy module.
- A JAZ procedure.
- A workflow.
- A decision policy.
- A search strategy.
- An experimental procedure.
- An evaluator.
- A composite system.
- A complete improvement mechanism.

### Implementation tasks

| ID | Task |
|---|---|
| REP-001 | Generalize existing target snapshots and component representations to describe executable computational artifacts |
| REP-002 | Introduce typed input, output and capability declarations |
| REP-003 | Represent preconditions, postconditions, invariants and resource requirements |
| REP-004 | Support hierarchical decomposition and composition of computational procedures |
| REP-005 | Represent parameter spaces and permissible structural transformations |
| REP-006 | Support versioned implementations with stable identities |
| REP-007 | Represent semantic and operational dependencies between components |
| REP-008 | Support substitution of compatible implementations |
| REP-009 | Represent execution environments, dependencies and reproducibility requirements |
| REP-010 | Enable any eligible computational representation to become a recursive improvement target |

**Existing foundation** — Target snapshots, intervention specifications, component mappings, semantic records, program policies and candidate identities.

**Acceptance criterion** — libRSI can represent, execute, modify, compare and adopt heterogeneous computational procedures through a common workflow.

---

## Workstream 2 — Native JAZ integration

**Priority — P0**

JAZ should provide libRSI's primary environment for exploratory computational reasoning.

An investigator should be capable of inspecting information, writing computational procedures, executing experiments, observing results, revising its approach and returning reusable discoveries.

### Implementation tasks

| ID | Task |
|---|---|
| JAZ-001 | Integrate JAZ with the existing reasoning and runtime interfaces |
| JAZ-002 | Implement a persistent, isolated exploratory execution environment |
| JAZ-003 | Expose authorized libRSI knowledge, experiment and artifact operations |
| JAZ-004 | Support iterative hypothesis generation and computational investigation |
| JAZ-005 | Enable autonomous construction of analytical procedures |
| JAZ-006 | Enable autonomous algorithm and heuristic discovery |
| JAZ-007 | Enable construction of candidate DSPy modules and optimization strategies |
| JAZ-008 | Capture execution provenance, intermediate artifacts, results and resource consumption |
| JAZ-009 | Convert successful discoveries into reusable, versioned procedures |
| JAZ-010 | Enable JAZ to investigate and improve eligible libRSI components |
| JAZ-011 | Implement execution limits, cancellation, recovery and capability isolation |
| JAZ-012 | Implement independent validation of generated procedures before adoption |

### Intended capability

Given a poorly performing algorithm, libRSI should be able to independently investigate its behavior, construct diagnostic analyses, identify likely deficiencies, develop alternative algorithms and establish experiments to discriminate among them.

The JAZ investigator should be free to discover approaches that were never explicitly enumerated in the original search space.

---

## Workstream 3 — Native DSPy and GEPA integration

**Priority — P0**

DSPy should become a foundational representation and execution mechanism for libRSI's language-model-driven procedures.

### Implementation tasks

| ID | Task |
|---|---|
| DSP-001 | Implement native DSPy module representations and execution |
| DSP-002 | Integrate DSPy with existing model providers and reasoning budgets |
| DSP-003 | Represent DSPy programs as versioned improvement targets |
| DSP-004 | Support optimization of instructions, demonstrations, signatures and module composition |
| DSP-005 | Integrate GEPA as a native candidate-generation and optimization strategy |
| DSP-006 | Translate libRSI experimental observations into structured optimizer feedback |
| DSP-007 | Preserve complete optimization provenance and candidate lineage |
| DSP-008 | Separate development feedback from independent qualification evidence |
| DSP-009 | Implement JAZ-generated DSPy program construction |
| DSP-010 | Support conversion of successful exploratory procedures into optimized DSPy programs |
| DSP-011 | Enable optimization of libRSI's own reasoning procedures |
| DSP-012 | Compare optimized programs against deterministic and alternative implementations |

### Internal procedures to optimize

I would explicitly represent the following libRSI functions as independently improvable reasoning programs wherever appropriate.

- Objective interpretation.
- Problem classification.
- Hypothesis generation.
- Failure diagnosis.
- Candidate construction.
- Experimental design.
- Evidence interpretation.
- Search strategy selection.
- Resource allocation.
- Reflection.
- Knowledge generalization.
- Algorithm discovery.

Each procedure should retain a stable interface while permitting competing implementations.

---

## Workstream 4 — Generalized search and optimization engine

**Priority — P0**

This is one of the most important architectural changes.

The current repository defines a useful [`CandidateProposer` interface](https://github.com/estill01/libRSI/blob/993129b/src/librsi/comparison/search.py). However, the existing [adaptive reasoning implementation](https://github.com/estill01/libRSI/blob/993129b/src/librsi/facade/learning_reasoning.py) primarily expects a reasoning backend to return competing complete configurations.

I would generalize this into a persistent, interactive search system.

### Supported optimization methods

| Method | Initial implementation |
|---|---|
| Exhaustive search | Native |
| Random search | Native / Optuna |
| Grid search | Standard numerical libraries |
| Local search | Native / SciPy |
| Bayesian optimization | Optuna / BoTorch |
| Evolutionary optimization | GEPA / pymoo |
| Genetic programming | Established genetic programming implementations |
| Symbolic regression | PySR |
| Constraint-based search | Z3 / OR-Tools |
| Mathematical optimization | SciPy |
| Language-model-guided search | DSPy |
| Autonomous procedural discovery | JAZ |
| Hybrid search | libRSI composition machinery |

### Implementation tasks

| ID | Task |
|---|---|
| SRC-001 | Define a common, stateful search strategy interface |
| SRC-002 | Integrate the existing candidate proposal interface with the adaptive learning workflow |
| SRC-003 | Support iterative proposal, observation and search-state updates |
| SRC-004 | Support continuous, discrete, categorical, conditional and structural search spaces |
| SRC-005 | Support discovery of previously unspecified search dimensions |
| SRC-006 | Implement standard optimization method integrations |
| SRC-007 | Support parallel and sequential search strategies |
| SRC-008 | Support search checkpoints, continuation and cancellation |
| SRC-009 | Implement candidate deduplication and equivalence detection |
| SRC-010 | Implement multi-objective optimization and Pareto frontier maintenance |
| SRC-011 | Support explicit abstention when no justified candidate exists |
| SRC-012 | Support composition of heterogeneous search strategies |

**Acceptance criterion** — Multiple independent search methods can operate against the same target, exchange permitted intermediate results, receive experimental feedback and compete under common evaluation contracts.

---

# 6. Self-improving search

## Workstream 5 — Autonomous algorithm selection and search adaptation

**Priority — P0, foundational**

This workstream should proceed concurrently with the implementation of the individual optimization methods.

The system should learn how to conduct optimization effectively.

```text
                  Unfamiliar problem
                          │
                          ▼
                  Characterize problem
                          │
                          ▼
                Retrieve prior experience
                          │
                          ▼
                 Select search portfolio
                          │
          ┌───────────────┼───────────────┐
          ▼               ▼               ▼
      Strategy A      Strategy B      Strategy C
          │               │               │
          └───────────────┼───────────────┘
                          ▼
                 Measure effectiveness
                          │
                          ▼
                 Reallocate resources
                          │
                          ▼
              Modify or combine strategies
                          │
                          ▼
               Develop new search methods
                          │
                          ▼
                Update accumulated knowledge
```

### Implementation tasks

| ID | Task |
|---|---|
| MAS-001 | Develop a representation of problem characteristics and search conditions |
| MAS-002 | Maintain historical performance distributions for every strategy |
| MAS-003 | Implement autonomous selection of applicable search methods |
| MAS-004 | Implement adaptive allocation of budget among competing search methods |
| MAS-005 | Implement contextual multi-armed bandit methods for strategy selection |
| MAS-006 | Estimate expected improvement, uncertainty and information gain |
| MAS-007 | Detect stagnation and diminishing returns |
| MAS-008 | Promote diversity where search strategies converge prematurely |
| MAS-009 | Develop adaptive sequences of optimization methods |
| MAS-010 | Support autonomous composition of hybrid optimization algorithms |
| MAS-011 | Enable search strategies themselves to become improvement targets |
| MAS-012 | Develop transferable algorithm-selection policies |
| MAS-013 | Maintain uncertainty about strategy effectiveness in unfamiliar conditions |
| MAS-014 | Support autonomous invention of previously unavailable search methods |
| MAS-015 | Compare adaptive, learned and fixed search policies under equivalent budgets |

### Example of autonomous strategy composition

libRSI might discover the following sequence for an unfamiliar technical problem.

1. Use JAZ to investigate the system and identify relevant variables.
2. Use symbolic analysis to derive constraints and simplify the search space.
3. Use Bayesian optimization to identify promising parameter regions.
4. Use evolutionary search to explore structural alternatives.
5. Use local numerical optimization to refine the strongest alternatives.
6. Use formal constraints to eliminate invalid candidates.
7. Use independent experiments to determine whether any surviving candidate deserves adoption.

That entire strategy becomes a versioned, reusable and independently improvable computational artifact.

### Required acceptance demonstration

Give libRSI several unfamiliar optimization problems without specifying which algorithms to use.

It should independently:

- Select initial methods.
- Allocate exploratory budgets.
- Measure progress.
- Reallocate resources.
- Construct new combinations.
- Improve at least one search procedure.
- Evaluate its revised selection strategy on previously unseen problems.

The resulting system should report whether adaptive search produced measurable improvements over strong fixed strategies.

---

# 7. Autonomous evaluation development

## Workstream 6 — Objectives, metrics and evaluation improvement

**Priority — P0**

The current [goal intake mechanism](https://github.com/estill01/libRSI/blob/993129b/docs/goal-intake.md) supplies a useful starting point. It permits interpretation of user objectives and selection among registered measurements.

I would extend this into autonomous evaluation development.

### Implementation tasks

| ID | Task |
|---|---|
| EVA-001 | Represent objectives independently of available measurements |
| EVA-002 | Infer intermediate objectives and success criteria |
| EVA-003 | Develop candidate metrics and evaluation procedures |
| EVA-004 | Identify measurable proxies for difficult objectives |
| EVA-005 | Evaluate whether proposed proxies predict desired outcomes |
| EVA-006 | Generate counterexamples and investigate metric exploitation |
| EVA-007 | Compare independent evaluators against externally established references |
| EVA-008 | Measure evaluator calibration, reliability and disagreement |
| EVA-009 | Support autonomous improvement and replacement of evaluators |
| EVA-010 | Maintain separate development, validation and final qualification evidence |
| EVA-011 | Support objective decomposition and multi-objective tradeoffs |
| EVA-012 | Preserve user objectives and protected criteria during recursive optimization |
| EVA-013 | Detect changes to evaluation criteria that would artificially improve reported performance |
| EVA-014 | Establish independent qualification procedures for new evaluation methods |

### Fundamental requirement

A system should be able to discover that its existing evaluation method is inadequate.

It should investigate alternatives, develop better measurements and establish whether those measurements better represent the original objective.

The system must preserve the distinction between improving a measurement and changing the definition of success.

---

# 8. Experimental intelligence

## Workstream 7 — Autonomous experimental design and statistical inference

**Priority — P0**

A capable recursive improvement system must exercise judgment about which experiments are worth conducting.

### Implementation tasks

| ID | Task |
|---|---|
| EXP-001 | Integrate existing matched-comparison development into standard workflows |
| EXP-002 | Implement statistical power and sample-size estimation |
| EXP-003 | Support sequential experimentation and valid early stopping |
| EXP-004 | Support Bayesian experimental design |
| EXP-005 | Implement expected-information-gain calculations where applicable |
| EXP-006 | Support multi-fidelity experimentation |
| EXP-007 | Develop autonomous selection of discriminating experiments |
| EXP-008 | Expand component ablation and interaction analysis |
| EXP-009 | Implement causal hypothesis and intervention representations |
| EXP-010 | Support controlled counterfactual investigations |
| EXP-011 | Track experimental dependencies, repeated measurements and correlated observations |
| EXP-012 | Implement general evidence-family isolation and exposure tracking |
| EXP-013 | Account for multiple comparisons and adaptive candidate selection |
| EXP-014 | Detect biased or unrepresentative experimental samples |
| EXP-015 | Test robustness across environments and operating conditions |
| EXP-016 | Support replication of consequential findings through independent execution |

### Important existing issue

In a focused synthetic experiment against the current installed upstream revision, I observed the following behavior.

| Independent reviews | Comparative selection |
|---|---|
| None | Inconclusive |
| Accepted | Selected |
| Rejected | Inconclusive |
| Accepted and rejected | Selected |

The existing [comparative selection policy](https://github.com/estill01/libRSI/blob/993129b/src/librsi/comparison/policy.py#L265-L275) requires an accepting review when configured accordingly.

The newer longitudinal policy applies stricter agreement requirements.

I would reconcile these behaviors through a shared, explicit review policy governing disagreement, required reviewer roles, vetoes, further investigation and unresolved objections.

This observation concerns a comparative recommendation. The experiment did not demonstrate unauthorized application.

---

# 9. Persistent intellectual and computational knowledge

## Workstream 8 — Knowledge accumulation, generalization and transfer

**Priority — P0**

A significant portion of libRSI's long-term value should derive from the computational knowledge it accumulates through ordinary operation.

The existing `KnowledgeStore`, semantic records, relationships, beliefs, evidence and currentness machinery provide a foundation.

### Knowledge to retain

| Knowledge type | Examples |
|---|---|
| Empirical knowledge | Measured performance under specific conditions |
| Causal knowledge | Evidence that a particular intervention produced an effect |
| Procedural knowledge | Successful investigation or optimization procedures |
| Algorithmic knowledge | Discovered algorithms and reusable implementations |
| Strategic knowledge | Conditions favoring particular improvement approaches |
| Negative knowledge | Failed attempts, disproven hypotheses and counterexamples |
| Evaluative knowledge | Effective measurements and known evaluator limitations |
| Operational knowledge | Costs, execution requirements and compatibility |
| Meta-knowledge | Evidence about how to improve improvement procedures |

### Implementation tasks

| ID | Task |
|---|---|
| KNW-001 | Extend existing knowledge records to cover strategies, algorithms, procedures and optimization histories |
| KNW-002 | Represent applicability conditions and limitations of discoveries |
| KNW-003 | Introduce semantic and structural retrieval of prior investigations |
| KNW-004 | Support abstraction and generalization across successful experiments |
| KNW-005 | Support transfer of learned procedures between problem families |
| KNW-006 | Detect negative transfer and inappropriate reuse |
| KNW-007 | Track dependencies between conclusions, evidence and implementations |
| KNW-008 | Invalidate or requalify knowledge following material changes |
| KNW-009 | Identify recurring failure patterns across investigations |
| KNW-010 | Support autonomous consolidation and simplification of accumulated knowledge |
| KNW-011 | Retain competing hypotheses and unresolved uncertainty |
| KNW-012 | Support reusable, versioned libraries of discovered computational procedures |
| KNW-013 | Implement permission-aware knowledge sharing across authorized contexts |
| KNW-014 | Support export, import, inspection and replication of transferable discoveries |

### Desired behavior

A discovery made during one investigation should improve the efficiency or effectiveness of subsequent investigations wherever applicable.

Successful transfer should itself be experimentally measured.

---

# 10. Autonomous lifecycle management

## Workstream 9 — Development, adoption, modification and retirement

**Priority — P0**

Every learned algorithm, rule, procedure, strategy, evaluator or policy should participate in a managed lifecycle.

```text
                  Discovered
                      │
                      ▼
                   Proposed
                      │
                      ▼
                 Experimented
                      │
                      ▼
                  Qualified
                      │
                      ▼
                   Activated
                      │
                      ▼
                   Monitored
                      │
     ┌────────┬───────┼────────┬──────────┐
     ▼        ▼       ▼        ▼          ▼
  Retain    Revise  Combine  Suspend    Retire
              │        │        │
              └────────┴────────┘
                       │
                       └── Requalify
```

### Implementation tasks

| ID | Task |
|---|---|
| LIF-001 | Generalize the existing activation and rollback machinery across computational artifact types |
| LIF-002 | Integrate the newer longitudinal effectiveness policy with authorized application operations |
| LIF-003 | Implement continuous effectiveness assessment |
| LIF-004 | Detect performance drift and changing operating conditions |
| LIF-005 | Develop replacement candidates for deteriorating capabilities |
| LIF-006 | Detect redundant, obsolete or counterproductive components |
| LIF-007 | Autonomously investigate opportunities for component consolidation |
| LIF-008 | Support automatic activation within explicitly delegated authority |
| LIF-009 | Support automatic suspension and rollback following protected failures |
| LIF-010 | Support evidence-based retirement and reactivation |
| LIF-011 | Identify interactions between independently adopted improvements |
| LIF-012 | Requalify dependent components following material changes |
| LIF-013 | Maintain complete histories of adoption, modification and retirement |
| LIF-014 | Evaluate simplification as an independent improvement objective |

A mature implementation should be capable of determining that deleting an algorithm, rule, dependency or reasoning step constitutes an improvement.

---

# 11. Economic and computational intelligence

## Workstream 10 — Resource allocation and value of improvement

**Priority — P0**

The system should optimize its investment in improvement itself.

It should estimate whether the expected future benefits of an investigation justify its cost.

### Implementation tasks

| ID | Task |
|---|---|
| ECO-001 | Extend existing runtime budgets to support hierarchical resource accounting |
| ECO-002 | Track model calls, tokens, execution time, monetary cost, memory and computational resources |
| ECO-003 | Attribute nested JAZ, DSPy and optimizer execution costs to their parent investigations |
| ECO-004 | Prevent duplicated accounting of shared computations |
| ECO-005 | Develop estimates of the expected value of proposed investigations |
| ECO-006 | Estimate remaining improvement potential and marginal returns |
| ECO-007 | Estimate future utilization of improved procedures |
| ECO-008 | Implement adaptive resource allocation across targets and strategies |
| ECO-009 | Identify opportunities to replace expensive procedures with cheaper equivalents |
| ECO-010 | Support checkpointing and continuation of valuable incomplete investigations |
| ECO-011 | Terminate unproductive investigations under explicit policies |
| ECO-012 | Optimize the economic value of recursive improvement itself |

### Particularly important implementation change

The existing adaptive reasoning implementation records an individual backend interaction as one call.

A single JAZ or GEPA invocation could contain dozens or hundreds of internal operations.

Every participating computational method needs to support hierarchical resource accounting.

If an investigation has a budget of 100 model calls, invoking a nested optimizer should consume that same budget according to actual usage.

---

# 12. Recursive self-improvement of libRSI

## Workstream 11 — Native recursive optimization

**Priority — P0, foundational**

libRSI should use its own improvement machinery to develop and optimize its constituent capabilities.

### Improvement targets

| Component | Candidate improvements |
|---|---|
| Reasoning backend | Instructions, model selection, reasoning procedures |
| JAZ investigator | Tool selection, exploration strategy, program construction |
| DSPy program | Module structure, instructions, demonstrations |
| Search strategy | Algorithms, parameters, composition |
| Search selector | Problem characterization and allocation policies |
| Experiment designer | Experiment selection, stopping criteria |
| Evaluator | Measurement quality, calibration and robustness |
| Knowledge retrieval | Relevance, generalization, computational efficiency |
| Resource allocator | Expected value and cost prediction |
| Reflection procedure | Identification of failure causes |
| Recursive controller | Decisions about when and how to pursue further improvement |

### Implementation tasks

| ID | Task |
|---|---|
| RSI-001 | Inventory and expose eligible libRSI components as improvement targets |
| RSI-002 | Establish native versioned representations of internal reasoning programs |
| RSI-003 | Implement recursive improvement requests using the existing self-change workflow |
| RSI-004 | Support nested improvement experiments under shared budgets |
| RSI-005 | Evaluate improvements according to downstream target outcomes |
| RSI-006 | Compare revised improvement strategies against previous implementations |
| RSI-007 | Support independent historical, forward and held-out qualification |
| RSI-008 | Preserve rollback capability across recursive changes |
| RSI-009 | Detect recursive cycles, self-confirmation and unproductive escalation |
| RSI-010 | Determine the appropriate depth of recursive investigation dynamically |
| RSI-011 | Enable autonomous development of new internal algorithms |
| RSI-012 | Maintain independently enforced authorization and evaluation boundaries |
| RSI-013 | Measure cumulative improvement across successive generations |
| RSI-014 | Establish cross-domain recursive improvement benchmarks |

### A critical evaluation principle

Suppose libRSI improves its hypothesis-generation procedure.

The effectiveness of that improvement should ultimately be measured through the outcomes of investigations conducted using the revised procedure.

An improvement in the apparent sophistication of generated hypotheses is insufficient evidence.

The relevant question is whether those hypotheses produce better discoveries, more successful investigations, lower costs or other measurable improvements in downstream performance.

---

# 13. Symbolic computation and formal verification

## Workstream 12 — Mathematical reasoning and executable guarantees

**Priority — P1, with foundational integration during P0**

A substantial range of computational problems can be investigated using exact mathematical reasoning.

libRSI should exploit these opportunities systematically.

### Implementation tasks

| ID | Task |
|---|---|
| SYM-001 | Integrate SymPy expressions as computational targets and intermediate representations |
| SYM-002 | Support symbolic simplification, substitution and equivalence checking |
| SYM-003 | Integrate Z3 for constraint satisfaction and counterexample discovery |
| SYM-004 | Support symbolic search-space reduction |
| SYM-005 | Represent transformation invariants and verification conditions |
| SYM-006 | Implement algebraic discovery and symbolic regression |
| SYM-007 | Support mathematically verified substitutions under explicit assumptions |
| SYM-008 | Implement hybrid symbolic and numerical optimization |
| SYM-009 | Retain verification certificates and their dependencies |
| SYM-010 | Introduce formal proof-assistant interoperability where appropriate |

### Intended behavior

When investigating an algorithm, libRSI should be capable of discovering an algebraically equivalent implementation that requires fewer operations, verifying its equivalence under stated assumptions and experimentally confirming its performance improvement.

Formal verification and empirical evaluation should complement each other.

---

# 14. Distributed execution and persistent operation

## Workstream 13 — Scalable experimentation

**Priority — P1**

libRSI should be capable of conducting investigations across available computational environments.

### Implementation tasks

| ID | Task |
|---|---|
| DST-001 | Generalize existing execution providers into distributed worker contracts |
| DST-002 | Implement durable experiment queues and resource-aware scheduling |
| DST-003 | Support parallel candidate evaluation and independent investigations |
| DST-004 | Implement worker capability discovery |
| DST-005 | Support local, remote and heterogeneous computational resources |
| DST-006 | Preserve exact execution identities and experimental environments |
| DST-007 | Implement worker failure detection, retries and recovery |
| DST-008 | Support coordinated cancellation and hierarchical budgets |
| DST-009 | Implement distributed persistence with concurrency and transaction guarantees |
| DST-010 | Prevent duplicate execution effects and conflicting adoption |
| DST-011 | Support ongoing operation while improvement investigations execute |
| DST-012 | Evaluate distributed execution frameworks against native provider implementations |

The existing concurrent adaptive learning implementation provides a starting point for simultaneous operation and improvement.

---

# 15. Developer experience and public interfaces

## Workstream 14 — Make the system easy to use

**Priority — P0**

A highly capable system should expose straightforward interfaces for ordinary use while retaining detailed control for sophisticated applications.

## 15.1 Proposed high-level API

The following is an illustrative target API.

```python
from librsi import RSI, Objective, Budget

rsi = RSI.open("./improvement-history")

result = rsi.improve(
    target=my_algorithm,
    objective=Objective(
        maximize="accuracy",
        minimize=["latency", "cost"],
        constraints=[
            "accuracy >= 0.95",
            "memory_mb <= 512",
        ],
    ),
    evaluator=evaluate_algorithm,
    development_cases=development_cases,
    qualification_cases=qualification_cases,
    budget=Budget(
        seconds=3600,
        model_calls=500,
        max_cost_usd=50,
    ),
    search="adaptive",
    recursive=True,
    adoption="automatic_if_qualified",
)
```

A registered target adapter would supply the execution, measurement, isolation and authorized application capabilities required by this example.

The user should be able to inspect the result through simple operations.

```python
result.best_candidate
result.improvements
result.experiments
result.discoveries
result.search_strategies
result.resource_usage
result.rejected_candidates
result.verification
result.remaining_uncertainties
```

## 15.2 Persistent improvement

```python
rsi.maintain(
    target=my_algorithm,
    objective=objective,
    evaluator=evaluator,
    policy=maintenance_policy,
)
```

This should support continuing observation, autonomous investigation and authorized maintenance over time.

## 15.3 Recursive improvement

```python
result = rsi.improve(
    target=rsi.search_selector,
    objective="Improve downstream outcomes per unit of computation",
    evaluator=downstream_benchmark,
    budget=budget,
    recursive=True,
)
```

The important architectural property is that ordinary targets and internal improvement strategies participate in the same general mechanism.

### Implementation tasks

| ID | Task |
|---|---|
| API-001 | Provide a consolidated high-level Python interface |
| API-002 | Support ordinary callable and configuration adapters |
| API-003 | Provide native JAZ and DSPy program adapters |
| API-004 | Provide automatic objective preparation and strategy selection |
| API-005 | Provide inspectable experiment, discovery and decision histories |
| API-006 | Expose equivalent CLI, HTTP and MCP operations |
| API-007 | Support dry-run planning and cost estimates |
| API-008 | Support persistent improvement profiles |
| API-009 | Provide extension interfaces and conformance tests |
| API-010 | Deliver executable examples and integration guides for independent domains |

---

# 16. Benchmarking and independent qualification

## Workstream 15 — Establish whether libRSI actually improves itself

**Priority — P0**

This must develop concurrently with the implementation.

The existing [recursive search benchmark](https://github.com/estill01/libRSI/blob/993129b/docs/recursive-search-benchmark.md) provides an informative baseline.

| Existing benchmark result | Measurement |
|---|---:|
| Original retrieval MRR@5 × 100 | 6.3 |
| Ordinary LLM-generated improvement | 62.3 |
| Meta-level result | 62.3 |
| Meta-meta-level result | 61.5 |
| Third recursive level result | 61.9 |
| Adopted learned meta-policies | 0 |
| Total model turns | 123 |
| Total reported tokens | 1,352,863 |

The benchmark demonstrates that ordinary improvement can be substantial and that libRSI can reject unsupported recursive improvements.

The next implementation should establish whether more capable discovery, optimization and algorithm-selection mechanisms produce sustained recursive gains.

## 16.1 Required benchmark families

| Benchmark | Capability under evaluation |
|---|---|
| Numerical optimization | Search efficiency and convergence |
| Black-box optimization | Adaptive experimentation |
| Symbolic regression | Mathematical discovery |
| Algorithm discovery | Development of new executable procedures |
| Information retrieval | Optimization of operational algorithms |
| Software performance | Runtime and resource optimization |
| DSPy program optimization | Semantic program improvement |
| Agent optimization | Tool use, problem-solving and execution strategy |
| Combinatorial optimization | Constraint-sensitive search |
| Changing objective functions | Drift detection and maintenance |
| Cross-domain transfer | Reuse of accumulated knowledge |
| Evaluator development | Measurement quality and resistance to exploitation |
| Recursive search optimization | Improvement of optimization methods |
| Recursive algorithm selection | Improvement of method-selection policies |

## 16.2 Required comparison groups

Every applicable benchmark should compare several approaches.

1. Original baseline.
2. Strong established algorithm.
3. Fixed search strategy.
4. JAZ-guided improvement.
5. DSPy/GEPA improvement.
6. Traditional numerical or evolutionary optimization.
7. Adaptive multi-strategy search.
8. Recursively improved adaptive search.
9. Recursively improved search with accumulated cross-problem knowledge.

Comparisons should account for equivalent resource budgets and include the cost of discovering improved methods.

## 16.3 Principal performance measurements

- Improvement magnitude.
- Improvement per unit of computation.
- Time to first useful improvement.
- Probability of discovering an improvement.
- Performance against strong baselines.
- Cost of unsuccessful investigations.
- Quality of uncertainty estimates.
- False adoption rate.
- False rejection rate.
- Regression frequency.
- Transfer effectiveness.
- Knowledge reuse.
- Performance following environmental changes.
- Cumulative improvements across recursive generations.
- Net economic value of improvement.

## 16.4 Required implementation tasks

| ID | Task |
|---|---|
| BEN-001 | Establish a versioned multi-domain benchmark suite |
| BEN-002 | Define strong fixed and adaptive reference implementations |
| BEN-003 | Implement controlled computational budgets |
| BEN-004 | Implement development, validation and qualification isolation |
| BEN-005 | Support repeated stochastic trials and uncertainty estimates |
| BEN-006 | Implement benchmark ablations for each computational capability |
| BEN-007 | Measure recursive gains against equivalent-budget direct optimization |
| BEN-008 | Measure transfer to previously unseen problem families |
| BEN-009 | Include deliberately misleading metrics and counterexamples |
| BEN-010 | Establish regression and release qualification procedures |
| BEN-011 | Retain machine-readable experimental evidence |
| BEN-012 | Provide reproducible public benchmark reports |

---

# 17. Recommended repository organization

I would preserve existing working infrastructure and progressively organize new functionality around the following responsibilities.

```text
libRSI/
│
├── src/librsi/
│   ├── kernel/
│   ├── runtime/
│   ├── governance/
│   ├── representations/
│   ├── knowledge/
│   ├── objectives/
│   ├── reasoning/
│   │   ├── jaz/
│   │   ├── dspy/
│   │   └── providers/
│   ├── search/
│   │   ├── strategies/
│   │   ├── numerical/
│   │   ├── evolutionary/
│   │   ├── symbolic/
│   │   ├── gepa/
│   │   ├── portfolios/
│   │   └── selection/
│   ├── experiments/
│   ├── statistics/
│   ├── evaluation/
│   ├── verification/
│   ├── improvement/
│   ├── recursion/
│   ├── application/
│   ├── lifecycle/
│   ├── resources/
│   ├── distributed/
│   └── facade/
│
├── benchmarks/
├── examples/
├── tests/
├── integrations/
├── docs/
│   ├── architecture/
│   ├── implementation/
│   ├── benchmarks/
│   └── guides/
└── pyproject.toml
```

This is a proposed logical organization. Physical module migrations should preserve public imports, historical record decoding and existing consumer compatibility wherever feasible.

---

# 18. Implementation sequencing

I would organize the work into concurrent blocks with continuous integration.

| Block | Principal work | Depends on |
|---|---|---|
| **B0** | Repository reconciliation, dependency policy, implementation tracker | Existing revisions |
| **B1** | Computational representations and versioned procedures | B0 |
| **B2** | JAZ, DSPy and GEPA integrations | B0, B1 |
| **B3** | General search engine and standard optimizers | B1 |
| **B4** | Experimental design, independent evidence and statistical controls | B0 |
| **B5** | Hierarchical resource accounting | B0 |
| **B6** | Benchmark infrastructure | B0 |
| **B7** | Autonomous search portfolios and resource allocation | B2–B6 |
| **B8** | Persistent knowledge and cross-problem transfer | B1, B4 |
| **B9** | Autonomous evaluator development | B2, B4, B6 |
| **B10** | Algorithm invention and hybrid search | B2, B3, B7 |
| **B11** | Recursive optimization of internal capabilities | B4, B5, B7 |
| **B12** | Automatic adoption, monitoring, suspension and retirement | B4, B8 |
| **B13** | Symbolic discovery and formal verification | B1, B3 |
| **B14** | Distributed experimentation | B3, B5 |
| **B15** | Consolidated interfaces and integration qualification | Continuous |
| **B16** | Independent end-to-end qualification | Continuous |

Self-improving search and recursive improvement should be represented in the architecture, interfaces, benchmarks and implementation tracker from B0 onward. Their execution dependencies determine when end-to-end qualification becomes possible.

---

# 19. Implementation management requirements

I would create a machine-readable implementation tracker and a generated human-readable view covering every task above.

Each work item should contain:

- Unique identifier.
- Feature and architectural objective.
- Existing implementation references.
- Proposed modifications.
- Dependencies.
- Assigned owner.
- Priority.
- Status.
- Acceptance criteria.
- Targeted verification command.
- Experimental evidence where applicable.
- Associated commits.
- Outstanding limitations.

Development should follow several principles.

1. Thoroughly inspect and reuse existing functionality.
2. Integrate mature computational libraries when advantageous.
3. Prefer small, independently verifiable implementation changes.
4. Maintain shared interfaces and explicit ownership boundaries.
5. Perform focused regression testing throughout implementation.
6. Preserve historical experimental evidence and reproducibility.
7. Test both accepted and rejected improvements.
8. Validate installed packages independently of source checkouts.
9. Maintain a clear distinction between functional implementation and demonstrated performance.
10. Keep development focused on increasing actual autonomous improvement capability.

---

# 20. Definition of completion

The initial comprehensive implementation should be accepted when libRSI can demonstrate the following end-to-end workflow.

### 1. Receive an unfamiliar objective

Accept a target, a desired outcome, available capabilities and resource limits.

### 2. Determine how to measure success

Develop or select appropriate evaluation criteria, investigate their limitations and establish an evaluation contract.

### 3. Investigate the problem

Use JAZ, DSPy, existing knowledge and computational analysis to develop competing explanations and potential solutions.

### 4. Select and develop optimization methods

Independently determine appropriate search strategies and develop alternatives where existing methods are inadequate.

### 5. Conduct adaptive experimentation

Execute competing approaches, gather observations, update beliefs and reallocate resources.

### 6. Discover and qualify an improvement

Establish whether a candidate provides a meaningful benefit under independent evaluation.

### 7. Adopt and maintain the improvement

Apply the qualifying change within delegated authority, verify the actual result and monitor continuing effectiveness.

### 8. Improve the search process itself

Identify deficiencies in the preceding investigation and develop improved search procedures.

### 9. Establish recursive benefits

Compare the revised improvement machinery against its predecessor on previously unseen problems under equivalent budgets.

### 10. Transfer accumulated knowledge

Demonstrate that knowledge acquired during earlier investigations can improve subsequent investigations in appropriate circumstances.

### 11. Maintain the system autonomously

Detect degradation, investigate causes, develop replacements, eliminate redundant components and preserve successful improvements.

---

# 21. The ultimate architectural target

I would judge the maturity of libRSI according to its ability to operate at the following levels.

| Level | Capability |
|---|---|
| 1 | Validate supplied improvements |
| 2 | Generate and evaluate improvements |
| 3 | Independently identify improvement opportunities |
| 4 | Discover new computational methods |
| 5 | Develop and improve evaluation procedures |
| 6 | Autonomously select and compose optimization algorithms |
| 7 | Transfer knowledge between unfamiliar problems |
| 8 | Recursively improve its own improvement machinery |
| 9 | Sustain improvements across changing environments |
| 10 | Demonstrate cumulative, transferable and economically beneficial recursive self-improvement |

Levels 1–8 should all receive implementation work in the immediate development program. Levels 9 and 10 require continuing empirical qualification across sufficiently diverse and extended operating conditions.

---

## Final recommendation

**The defining capability of libRSI should be its ability to improve how it improves.**

Every major computational addition should contribute to that objective.

JAZ supplies the ability to autonomously investigate and invent computational methods. DSPy supplies composable reasoning programs. GEPA supplies reflective optimization. Established mathematical and statistical libraries supply powerful computational techniques. libRSI integrates these capabilities into a persistent system capable of determining what deserves improvement, how to improve it, whether the improvement succeeded and how to improve the entire process further.

I would make this specification the architectural target for the next comprehensive development effort, with the existing repository as its implementation foundation.

This is a proposed specification and task inventory. I have not modified the repository or executed the proposed implementation.