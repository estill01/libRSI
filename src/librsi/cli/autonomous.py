"""Local executable for owner-registered autonomous investigations."""

from __future__ import annotations

from argparse import Namespace
from typing import Any

from ..service import ImprovementBinding, LibRSIService, ServiceLimits
from ..service.factory import load_service_factory


def offline_binding() -> ImprovementBinding:
    """Tune a bounded correction on three disjoint local cohorts without model calls."""
    from ..autonomous import Budget, MaintenancePolicy, Objective, Target

    return ImprovementBinding(
        name="offline",
        target=Target(
            "correction",
            {"offset": 0},
            {"offset": [-1, 0, 1, 2, 3]},
            implementation=lambda config, case: case + config["offset"],
        ),
        evaluator=lambda prediction, case: {"error": abs(prediction - (case + 2))},
        objective=Objective(minimize="error"),
        development_cases=(1, 2, 3, 4),
        qualification_cases=(5, 6, 7, 8),
        verification_cases=(9, 10, 11, 12),
        budget=Budget(evaluations=20, model_calls=0, max_cost_usd=0),
        search="grid",
        allow_adoption=True,
        maintenance=MaintenancePolicy(qualification_cases=(13, 14, 15, 16), now=1),
    )


def registered(args: Namespace) -> dict[str, Any]:
    service = (
        load_service_factory(args.factory, data_directory=args.data_dir, limits=ServiceLimits())
        if args.factory
        else LibRSIService.local(args.data_dir, improvement_bindings=(offline_binding(),))
    )
    with service:
        return service.autonomous(
            args.operation,
            args.name,
            run_id=args.run_id,
            adopt=args.adopt,
            allow_application=args.adopt,
        )
