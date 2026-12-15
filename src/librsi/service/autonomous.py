"""Operator-bound autonomous investigations shared by CLI, HTTP and MCP.

Only a registered name, an operation, a bounded run identifier and a request
for delegated authority cross the client boundary. All executable objects,
case sets, policies and budgets come from trusted process configuration.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from ..errors import RSICapabilityError
from ..identity import digest, freeze
from ..protocol import response_document

if TYPE_CHECKING:
    from ..autonomous import Budget, ContextualPolicy, MaintenancePolicy, Objective, Target
    from ..recursion import RecursionPolicy
    from ..search import Strategy

OPERATIONS = ("plan", "improve", "history", "maintain")


def _identifier(value: str) -> str:
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value):
        raise ValueError("use a bounded identifier starting with a letter or digit")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class ImprovementBinding:
    """Immutable owner declaration. One name has its own persistent profile."""

    name: str
    target: Target
    objective: Objective | str
    evaluator: Callable[..., Any]
    development_cases: Sequence[Any]
    qualification_cases: Sequence[Any]
    budget: Budget
    validation_cases: Sequence[Any] = ()
    verification_cases: Sequence[Any] = ()
    recursive: bool = False
    recursion_policy: RecursionPolicy | None = None
    contextual: ContextualPolicy | None = None
    transfer: bool = True
    search: str = "adaptive"
    strategies: Mapping[str, Strategy] | None = None
    cost_per_sample_usd: float | None = None
    model_calls_per_sample: int | None = None
    seed: int = 0
    scorer_id: str = "1"
    group_key: str | None = None
    allow_adoption: bool = False
    maintenance: MaintenancePolicy | None = None

    def __post_init__(self) -> None:
        from ..autonomous import Budget, ContextualPolicy, MaintenancePolicy, Objective, Target
        from ..recursion import RecursionPolicy

        _identifier(self.name)
        _identifier(self.scorer_id)
        _identifier(self.search)
        if type(self.objective) is str:
            # Free-form interpretation falls back to utility. A registration
            # must never silently discard a direction or protected constraint.
            if not re.fullmatch(
                r"(maximize|minimize|increase|reduce|decrease)[ \t]+[a-z_][a-z0-9_.-]*",
                self.objective,
                re.ASCII | re.IGNORECASE,
            ):
                raise ValueError("bind a direction and one metric or an explicit Objective")
            object.__setattr__(self, "objective", Objective.interpret(self.objective))
        if (
            type(self.target) is not Target
            or type(self.objective) is not Objective
            or type(self.budget) is not Budget
            or not callable(self.evaluator)
            or (
                self.recursion_policy is not None
                and type(self.recursion_policy) is not RecursionPolicy
            )
            or (self.contextual is not None and type(self.contextual) is not ContextualPolicy)
            or (self.maintenance is not None and type(self.maintenance) is not MaintenancePolicy)
        ):
            raise TypeError(
                "bind a target, objective, evaluator, budget and optional maintenance policy"
            )
        if type(self.seed) is not int or any(
            type(flag) is not bool for flag in (self.recursive, self.transfer, self.allow_adoption)
        ):
            raise TypeError("bind an integer seed and explicit boolean permissions")
        if self.group_key is not None:
            _identifier(self.group_key)
        Budget(max_cost_usd=self.cost_per_sample_usd, model_calls=self.model_calls_per_sample)
        if self.strategies is not None:
            if not isinstance(self.strategies, Mapping):
                raise TypeError("bind a mapping of strategy names to proposers")
            methods = dict(self.strategies)
            for name, method in methods.items():
                _identifier(name)
                if not callable(getattr(method, "propose", None)):
                    raise TypeError("a bound search strategy must provide propose")
            if methods and self.contextual is not None:
                raise ValueError("contextual learning requires native strategies")
            object.__setattr__(self, "strategies", MappingProxyType(methods))
        for key in (
            "development_cases",
            "validation_cases",
            "qualification_cases",
            "verification_cases",
        ):
            values = getattr(self, key)
            if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
                raise TypeError("bind a sequence of JSON cases")
            object.__setattr__(self, key, tuple(freeze(item) for item in values))
        if self.maintenance_changes and not self.allow_adoption:
            raise ValueError("maintenance changes require independent binding permission")

    @property
    def maintenance_changes(self) -> bool:
        return self.maintenance is not None and (
            self.maintenance.authorized or self.maintenance.replace_on_drift
        )


class RegisteredImprovements:
    """Dispatch preconfigured investigations without loading any client code."""

    def __init__(self, directory: str | Path, bindings: Sequence[ImprovementBinding]):
        if not bindings or any(type(item) is not ImprovementBinding for item in bindings):
            raise TypeError("configure a nonempty sequence of improvement bindings")
        self._bindings = {item.name: item for item in bindings}
        if len(self._bindings) != len(bindings):
            raise ValueError("binding names must be unique")
        self._directory = Path(directory).expanduser()

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._bindings))

    def request(
        self,
        operation: str,
        name: str,
        *,
        run_id: str | None = None,
        adopt: bool = False,
        allow_application: bool = False,
        limit: int = 100,
    ) -> dict[str, Any]:
        """Run a registered operation after checking both transport and host authority."""
        from ..autonomous import RSI

        if operation not in OPERATIONS:
            raise ValueError("unsupported autonomous operation")
        if _identifier(name) not in self._bindings:
            raise KeyError("unknown improvement binding")
        binding = self._bindings[name]
        if type(adopt) is not bool or type(allow_application) is not bool:
            raise TypeError("application choices must be booleans")
        if type(limit) is not int or limit <= 0:
            raise ValueError("history limit must be a positive integer")
        if operation == "improve":
            if run_id is None:
                raise ValueError("improvement requires a durable run id")
            _identifier(run_id)
        elif run_id is not None:
            raise ValueError("only improvement accepts a run id")
        if operation == "history" and adopt:
            raise ValueError("history cannot change a target")
        if operation == "maintain":
            if binding.maintenance is None:
                raise PermissionError("maintenance is not registered for this binding")
            if adopt != binding.maintenance_changes:
                raise PermissionError(
                    "application request does not match the bound maintenance policy"
                )
        if adopt and (
            not binding.allow_adoption or (operation != "plan" and not allow_application)
        ):
            raise PermissionError("application requires binding and transport permission")

        try:
            profile = RSI.open(self._directory / digest(name))
            if operation == "history":
                items = profile.history(target=binding.target)
                data = {"items": list(items[-limit:]), "total": len(items)}
            elif operation == "maintain":
                assert binding.maintenance is not None
                data = profile.maintain(
                    target=binding.target,
                    objective=binding.objective,
                    evaluator=binding.evaluator,
                    policy=binding.maintenance,
                )
            else:
                kwargs: dict[str, Any] = dict(
                    target=binding.target,
                    objective=binding.objective,
                    evaluator=binding.evaluator,
                    budget=binding.budget,
                    development_cases=binding.development_cases,
                    validation_cases=binding.validation_cases,
                    qualification_cases=binding.qualification_cases,
                    verification_cases=binding.verification_cases,
                    search=binding.search,
                    strategies=binding.strategies,
                    recursive=binding.recursive,
                    contextual=binding.contextual,
                    seed=binding.seed,
                    transfer=binding.transfer,
                    scorer_id=binding.scorer_id,
                    group_key=binding.group_key,
                    adoption="automatic_if_qualified" if adopt else "recommend",
                )
                if binding.recursion_policy is not None:
                    kwargs["recursion_policy"] = binding.recursion_policy
                if (
                    operation == "plan"
                    or binding.cost_per_sample_usd is not None
                    or binding.model_calls_per_sample is not None
                ):
                    data = profile.plan(
                        **kwargs,
                        cost_per_sample_usd=binding.cost_per_sample_usd,
                        model_calls_per_sample=binding.model_calls_per_sample,
                    )
                    if operation == "improve" and not data["ready"]:
                        raise RSICapabilityError("the bound plan exceeds the owner's allowance")
                if operation == "improve":
                    data = profile.improve(**kwargs, run_id=run_id).to_dict()
        except Exception as error:
            # A host exception can quote provider data, secrets or held-out cases.
            raise RSICapabilityError(
                "registered operation failed, inspect the host profile"
            ) from error
        return response_document(f"autonomous.{operation}", run_id=run_id, data=data)
