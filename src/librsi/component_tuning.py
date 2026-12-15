"""Compete host-bound component revisions using the native profile and its evidence gates."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from functools import partial
from types import MappingProxyType
from typing import Any
from uuid import uuid4

from .autonomous import RSI, Budget, MaintenancePolicy, Objective, Result, Target
from .experimental import BayesianDesign, Probe
from .identity import FrozenMap, digest, freeze
from .recursion import COMPONENTS
from .representations import Environment, Procedure
from .resources import BudgetExceeded, Ledger
from .search import SearchSession, Space, search

__all__ = [
    "ComponentBinding",
    "Task",
    "experiment_policy",
    "inventory",
    "program_policy",
    "search_policy",
]

# These are the choices an implementation may propose. The host always owns
# executable registration, scoring, spending, review and publication.
_CHOICES = {
    "reasoning": "A reasoning program that returns a proposal",
    "investigator": "A plan for exploring a bounded question",
    "semantic-program": "A versioned procedure with a fixed input and output contract",
    "search-strategy": "A method for choosing the next development probe",
    "search-selector": "The native portfolio settings exposed by RSI.search_selector",
    "experiment-design": "An informative test from a host-supplied menu",
    "evaluator": "A development estimate measured against a separate reference",
    "retrieval": "The ranking of results from an authorized corpus",
    "allocation": "An allocation within an immutable parent allowance",
    "reflection": "A critique of a development trace",
    "recursive-controller": "A proposed search schedule inside a fixed depth and work limit",
    "objective-interpretation": "A proposed interpretation of an incoming goal",
    "problem-classification": "A proposed workload category",
    "hypothesis-generation": "A set of candidate explanations",
    "failure-diagnosis": "A proposed cause of a measured failure",
    "candidate-construction": "A proposal in a host-defined configuration space",
    "evidence-interpretation": "A prediction from a development observation",
    "generalization": "A prediction on a new workload",
    "algorithm-discovery": "A proposed algorithm within a registered grammar",
}


def inventory() -> Mapping[str, str]:
    """Describe the delegated choice for each native component role."""
    return MappingProxyType({role: _CHOICES[role] for role in sorted(COMPONENTS)})


type Revision = Callable[[FrozenMap, Ledger], Any]


@dataclass(frozen=True, slots=True)
class _Policy:
    """Bind the native settings even when two registrations use the same alias."""

    root: str
    invoke: Revision
    program: Procedure | None = None

    def __call__(self, payload: FrozenMap, ledger: Ledger) -> Any:
        return self.invoke(payload, ledger)


def _owner(callback: Callable[..., Any]) -> object:
    while isinstance(callback, partial):
        callback = callback.func
    return getattr(callback, "__self__", callback)


def _label(value: str) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise ValueError("supply a nonempty versioned identifier")
    return value


@dataclass(frozen=True, slots=True)
class Task:
    """Only payload reaches the component. The host measures against reference."""

    payload: Mapping[str, Any]
    reference: Any
    family: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.payload, Mapping):
            raise TypeError("a downstream task needs a JSON input object")
        object.__setattr__(self, "payload", FrozenMap(self.payload))
        object.__setattr__(self, "reference", freeze(self.reference))
        if self.family is not None:
            _label(self.family)

    def _case(self) -> FrozenMap:
        # EvidenceLedger identifies this payload independently of the answer.
        return FrozenMap(
            {
                "payload": self.payload,
                "reference": self.reference,
                "family": self.family or digest(self.payload),
            }
        )


def search_policy(
    strategy: str,
    space: Space,
    feedback: Callable[[FrozenMap, FrozenMap], float],
    *,
    trials: int,
    seed: int = 0,
) -> Revision:
    """Maximize development feedback and return a point for independent measurement."""
    if type(trials) is not int or trials < 1 or type(seed) is not int:
        raise ValueError("supply a positive probe count and an integer seed")
    if not isinstance(space, Space) or not callable(feedback):
        raise TypeError("supply a search space and development feedback")
    SearchSession(
        space,
        strategy=_label(strategy),
        max_trials=trials,
        evaluation_meter="compute_units",
        ledger=Ledger(Budget(evaluations=0, compute_units=trials)),
    )

    def run(payload: FrozenMap, ledger: Ledger) -> FrozenMap:
        result = search(
            space,
            lambda point: (feedback(point, payload),),
            ledger=ledger,
            strategy=strategy,
            max_trials=trials,
            evaluation_meter="compute_units",
            seed=seed,
        )
        if result.best is None or len(result.trials) != trials:
            raise ValueError("the strategy could not complete the matched probe count")
        return result.best.config

    return _Policy(digest(["search", strategy, space.root, trials, seed]), run)


def experiment_policy(
    prior: Mapping[str, float],
    probes: Sequence[Probe],
    observe: Callable[[Probe, FrozenMap], bool],
) -> Revision:
    """Choose and run one informative experiment, returning the updated beliefs."""
    beliefs, menu = FrozenMap(prior), tuple(probes)
    if not callable(observe):
        raise TypeError("supply a host observation function")
    BayesianDesign(beliefs, menu)

    def run(payload: FrozenMap, ledger: Ledger) -> FrozenMap:
        design = BayesianDesign(beliefs, menu)
        available = ledger.remaining_compute_units
        if available is None:
            raise ValueError("the design requires a finite compute allowance")
        choice = design.choose(available)
        if choice is None:
            raise BudgetExceeded("no informative probe fits the downstream allowance")
        ledger.charge(compute_units=choice.cost)
        observation = design.observe(choice.name, observe(choice, payload))
        return FrozenMap({"probe": choice.name, "posterior": observation.posterior})

    options = [(p.name, p.family, p.fidelity, p.cost, p.predictions) for p in menu]
    return _Policy(digest(["experiment-design", beliefs, options]), run)


def program_policy(program: Procedure, *, environment: Environment | None = None) -> Revision:
    """Execute a registered procedure with its native contracts and child account."""
    if not isinstance(program, Procedure) or (
        environment is not None and not isinstance(environment, Environment)
    ):
        raise TypeError("supply a versioned procedure and optional environment")

    def run(payload: FrozenMap, ledger: Ledger) -> FrozenMap:
        return program.run(payload, ledger=ledger, environment=environment)

    return _Policy(program.root, run, program)


def _check_program(prior: Procedure, revision: Revision) -> None:
    """Only a permitted parameter change or compatible substitution can compete."""
    if not isinstance(revision, _Policy) or revision.program is None:
        raise ValueError("a procedure menu requires registered procedure revisions")
    candidate = revision.program
    if "tune" in prior.transformations and candidate.parent == prior.root:
        params = {k: candidate.config[k] for k in prior.parameters if k in candidate.config}
        if prior.revise(**params) == candidate:
            return
    prior.substitute(candidate)


def _cases(tasks: Sequence[Task]) -> tuple[FrozenMap, ...]:
    if not isinstance(tasks, Sequence) or isinstance(tasks, (str, bytes)):
        raise TypeError("supply a sequence of downstream tasks")
    if any(type(task) is not Task for task in tasks):
        raise TypeError("each downstream case must be a Task")
    return tuple(task._case() for task in tasks)


@dataclass(frozen=True, slots=True, kw_only=True)
class ComponentBinding:
    """One operator-owned revision menu. Only its selected key is tunable.

    Change version when the workload or executable semantics change. The
    separate host scorer receives only the prediction and the reference.
    """

    role: str
    version: str
    initial: str
    revisions: Mapping[str, Revision]
    objective: Objective
    measure: Callable[[Any, Any], Any]
    scorer_id: str
    allowance: Budget
    allow_adoption: bool = False

    def __post_init__(self) -> None:
        if _label(self.role) not in COMPONENTS:
            raise ValueError("role is outside the delegated component inventory")
        if self.role == "search-selector":
            raise ValueError("use RSI.search_selector for the native selector contract")
        _label(self.version)
        _label(self.scorer_id)
        if type(self.allow_adoption) is not bool:
            raise TypeError("explicit host permission must be a boolean")
        if type(self.objective) is not Objective or not callable(self.measure):
            raise TypeError("supply a protected Objective and a host measurement function")
        if not isinstance(self.revisions, Mapping):
            raise TypeError("register a mapping of versioned revision names to implementations")
        revisions = dict(self.revisions)
        if _label(self.initial) not in revisions or len(revisions) < 2:
            raise ValueError("register the prior revision and one or more alternatives")
        first = revisions[self.initial]
        identities: set[tuple[Any, ...]] = set()
        for name, method in revisions.items():
            _label(name)
            if not callable(method):
                raise TypeError("each revision needs an implementation")
            if _owner(method) is _owner(self.measure):
                raise ValueError("a component cannot supply its own measurement")
            # Two aliases for one implementation cannot fill both finalist
            # slots. Object identity is only a local check for host callbacks.
            identity = (
                ("native", method.root)
                if isinstance(method, _Policy)
                else ("host", id(_owner(method)), id(getattr(method, "__func__", method)))
            )
            if identity in identities:
                raise ValueError("each component revision requires a distinct implementation")
            identities.add(identity)
            if name != self.initial and isinstance(first, _Policy) and first.program is not None:
                _check_program(first.program, method)
        object.__setattr__(self, "revisions", MappingProxyType(revisions))
        if (
            type(self.allowance) is not Budget
            or self.allowance.evaluations != 0
            or self.allowance.compute_units is None
            or self.allowance.model_calls is None
            or self.allowance.tokens is None
            or self.allowance.max_cost_usd is None
        ):
            raise ValueError("reserve evaluations for the profile and cap work per downstream task")

    def target(self, profile: RSI) -> Target:
        """Bind the frozen menu to the same profile revision used for serving."""
        version = digest(
            [
                "librsi.component.v1",
                self.version,
                self.scorer_id,
                self.objective.root,
                asdict(self.allowance),
                {
                    k: method.root
                    for k, method in self.revisions.items()
                    if isinstance(method, _Policy)
                },
            ]
        )
        return profile.component(
            self.role,
            {"revision": self.initial},
            {"revision": sorted(self.revisions)},
            version=version,
            implementation=self._run,
        )

    def _run(self, config: FrozenMap, case: FrozenMap, *, ledger: Ledger) -> Any:
        # A new invocation has its own ceiling and still pays every ancestor.
        local = ledger.child(f"{self.role}-{uuid4().hex}", self.allowance)
        local.check()
        proposal = self.revisions[config["revision"]](case["payload"], local)
        local.check()
        return freeze(proposal)

    def _score(self, output: Any, case: FrozenMap) -> Any:
        return self.measure(output, case["reference"])

    def execute(self, profile: RSI, payload: Mapping[str, Any], *, ledger: Ledger) -> Any:
        """Read the current serving revision for one ordinary, unlabeled input."""
        if not isinstance(payload, Mapping) or not isinstance(ledger, Ledger):
            raise TypeError("serve a JSON input under a caller-supplied ledger")
        return profile.execute(self.target(profile), FrozenMap({"payload": payload}), ledger=ledger)

    def _authority(self, authorized: bool) -> None:
        if type(authorized) is not bool or (authorized and not self.allow_adoption):
            raise PermissionError("changing the serving revision requires explicit host authority")

    def _fund(self, budget: Budget, samples: int) -> None:
        # The profile charges one unit for the sample itself. Peak memory
        # is shared across sequential calls. The parent deadline always applies.
        for key, cost in self.allowance.limits().items():
            cap = budget.limits().get(key)
            if cap is None:
                continue
            per_sample = Fraction(str(cost)) + int(key == "compute_units")
            if per_sample * (1 if key == "memory_mb" else samples) > Fraction(str(cap)):
                raise BudgetExceeded(f"insufficient {key} for equal downstream allowances")

    def compete(
        self,
        profile: RSI,
        *,
        run_id: str,
        development: Sequence[Task],
        qualification: Sequence[Task],
        verification: Sequence[Task] = (),
        budget: Budget,
        authorized: bool = False,
    ) -> Result:
        """Compare every revision on development before opening independent panels."""
        self._authority(authorized)
        if authorized and (len(self.revisions) < 3 or not verification):
            raise ValueError("publication requires two challengers and separate verification")
        if not authorized and verification:
            raise ValueError("reserve verification cases for an authorized publication")
        options: dict[str, Any] = dict(
            target=self.target(profile),
            objective=self.objective,
            evaluator=self._score,
            scorer_id=self.scorer_id,
            group_key="family",
            development_cases=_cases(development),
            qualification_cases=_cases(qualification),
            verification_cases=_cases(verification),
            adoption="automatic_if_qualified" if authorized else "recommend",
            search="exhaustive",
            transfer=False,
        )
        plan = profile.plan(**options, budget=budget, run_id=run_id)
        challengers = len(self.revisions) - 1
        if not plan["ready"] or plan["search_evaluations"] < challengers:
            raise BudgetExceeded("fund the complete revision menu and its independent checks")
        # A larger caller cap does not require funding nonexistent revisions.
        evaluations = plan["reserved_evaluations"] + challengers
        if budget.evaluations > evaluations:
            budget = replace(budget, evaluations=evaluations)
            plan = profile.plan(**options, budget=budget, run_id=run_id)
        self._fund(budget, plan["planned_samples"])
        return profile.improve(**options, budget=budget, run_id=run_id)

    def monitor(
        self,
        profile: RSI,
        *,
        tasks: Sequence[Task],
        now: int,
        budget: Budget,
        authorized: bool = False,
    ) -> dict[str, Any]:
        """Recheck the serving revision and its fallback on fresh paired tasks."""
        self._authority(authorized)
        if budget.evaluations < 2:
            raise BudgetExceeded("fund the tracked revision and its fallback")
        self._fund(budget, 2 * len(tasks))
        return profile.maintain(
            target=self.target(profile),
            objective=self.objective,
            evaluator=self._score,
            policy=MaintenancePolicy(
                qualification_cases=_cases(tasks),
                now=now,
                authorized=authorized,
                scorer_id=self.scorer_id,
                group_key="family",
                budget=budget,
            ),
        )
