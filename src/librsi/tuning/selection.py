"""Choose one of the host's prepared comparisons using only measured activity."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..discovery.understand import ApplicationMap
from .activity import Activity, Opportunity, _Application
from .profiling import ProfileReport
from .study import Recommendation, Trial


@dataclass(frozen=True, slots=True)
class Investigation:
    """A local plan. Running it never authorizes a second candidate or a deployment."""

    lead: Opportunity
    alternatives: tuple[Opportunity, ...]
    trial: Trial

    def run(self) -> Recommendation:
        return self.trial.run()


def select(
    activity: Activity | ProfileReport,
    trials: Sequence[Trial],
    *,
    application: _Application | None = None,
    focus: str = "auto",
    minimum_calls: int = 3,
    maximum_calls: int | None = None,
    minimum_time_coverage: float | None = None,
) -> Investigation | None:
    """Choose the leading measured, registered and affordable comparison.

    Return no suggestion if the window dropped observations. A measured share
    is a priority signal, not a prediction of improvement. Each trial has its
    own independent metric and safety conditions. For a profile, require a
    matching project and at least half of observed self time mapped by default.
    Profile auto mode ranks by self time.
    """
    eligible, leads, _ = _candidates(
        activity,
        trials,
        application=application,
        focus=focus,
        minimum_calls=minimum_calls,
        maximum_calls=maximum_calls,
        minimum_time_coverage=minimum_time_coverage,
    )
    if not leads or leads[0].dropped:
        return None
    best = eligible[leads[0].component]
    return Investigation(leads[0], leads[1:], best)


def _candidates(
    activity: Activity | ProfileReport,
    trials: Sequence[Trial],
    *,
    application: _Application | None,
    focus: str,
    minimum_calls: int,
    maximum_calls: int | None,
    minimum_time_coverage: float | None,
) -> tuple[dict[str, Trial], tuple[Opportunity, ...], dict[str, str]]:
    """Apply the same availability and coverage checks to both selection modes."""
    if maximum_calls is not None and (type(maximum_calls) is not int or maximum_calls < 0):
        raise ValueError("expected a nonnegative maximum callback count")
    profiled = isinstance(activity, ProfileReport)
    if not profiled and minimum_time_coverage is not None:
        raise ValueError("time coverage requires a workload profile")
    eligible = {}
    skipped = {}
    seen = set()
    root = application.root if application else None
    for trial in trials:
        item = trial.plan
        name = item["component"]
        if name in seen:
            raise ValueError("register only one trial per operation")
        seen.add(name)
        if profiled and item["project_root"] is None:
            raise ValueError("prepare profile trials with their inspected project")
        if item["project_root"] is not None and root != item["project_root"]:
            raise ValueError("supply the same inspected application for source-bound trials")
        if not trial.available:
            skipped[name] = "unavailable"
        elif maximum_calls is not None and item["maximum_calls"] > maximum_calls:
            skipped[name] = "call-limit"
        else:
            eligible[name] = trial
    if isinstance(activity, ProfileReport):
        if not isinstance(application, ApplicationMap):
            raise ValueError("supply the same inspected application as the profile")
        leads = activity.rank(
            application=application,
            focus=focus,
            minimum_calls=minimum_calls,
            minimum_time_coverage=0.5 if minimum_time_coverage is None else minimum_time_coverage,
            components=tuple(eligible),
        )
    else:
        leads = activity.rank(
            application=application,
            focus=focus,
            minimum_calls=minimum_calls,
            components=tuple(eligible),
        )
    if isinstance(activity, ProfileReport) and not activity._covers(
        0.5 if minimum_time_coverage is None else minimum_time_coverage
    ):
        skipped.update(dict.fromkeys(eligible, "insufficient-coverage"))
    return eligible, leads, skipped
