"""Host-only bridge from shared observations to locally measured development advice.

An exchange never supplies a callable. Only the host can price a trial, provide
the evaluator, approve a result and register the resulting recommendation.
"""

from __future__ import annotations

import math
import os
import random
import secrets
import sqlite3
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from typing import Any, Literal

from ..discovery._journal import Journal
from ..discovery.contracts import MethodAdvice
from ..discovery.lineage import aliases, exclusions, identifiers, partitions, research_marks
from ..identity import FrozenMap, canonical_json, digest
from ..resources import BudgetExceeded, Cancelled, Ledger
from ..sessions.host import Host
from ..sessions.inputs import Case, Cohort
from ._progress import MeasurementProgress, observe_window
from ._progress import MeasurementStatus as MeasurementStatus
from .contracts import (
    BASES,
    Evidence,
    Record,
    Release,
    Row,
    Workload,
    bounded_mean,
    cohort_root,
    fingerprint,
    integer,
    number,
    one_of,
    symbol,
    text,
    timestamp,
)
from .contributions import requirements
from .registry import ExchangeError, Source
from .scoring import Assessment, Profile, assess


@dataclass(frozen=True, slots=True)
class Observation(Record):
    """One local group. Declare measured operating cost, latency and any hard failure."""

    value: float
    cost_usd: float
    latency_ms: float
    breach: bool

    def __post_init__(self) -> None:
        number(self.value)
        number(self.cost_usd, 0)
        number(self.latency_ms, 0)
        if type(self.breach) is not bool:
            raise ValueError("declare constraint violations explicitly")


type Measure = Callable[[Mapping[str, Any], Case], Observation]
type TrialCheckpoint = Callable[[Literal["reserve", "measure"]], None]


@dataclass(frozen=True, slots=True)
class Selection:
    """Ranked local choices, coverage and the next cursor if the scan was capped."""

    items: tuple[Assessment, ...]
    scanned: int
    before: int | None

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, index: int) -> Assessment:
        return self.items[index]


def shortlist(
    source: Source,
    profile: Profile,
    *,
    limit: int = 20,
    scan_limit: int = 240,
    before: int | None = None,
    now: int | None = None,
) -> Selection:
    """Scan a bounded family slice. Only the family, page size and cursor leave the host."""
    integer(limit, 1, 240)
    integer(scan_limit, 1, 2400)
    ordered = []
    scanned = 0
    while scanned < scan_limit:
        size = min(12, scan_limit - scanned)
        page = source.evidence(profile.workload.family, limit=size, before=before)
        if len(page.items) > size or (
            before is not None and page.before is not None and before <= page.before
        ):
            raise ValueError("inconsistent evidence page")
        scanned += len(page.items)
        for item in page.items:
            if (
                item.publisher not in profile.publishers
                or item.package.stage != profile.stage
                or item.package.method not in profile.methods
                or item.package.terms not in profile.terms
            ):
                continue
            ordered.append(assess(item, profile, now=now))
        before = page.before
        if before is None:
            break
    ordered.sort(
        key=lambda v: (
            {"trial": 0, "hold": 1, "incompatible": 2}[v.decision],
            -(v.conservative_net or 0),
            v.root,
        )
    )
    return Selection(tuple(ordered[:limit]), scanned, before)


def _validate(
    host: Host, profile: Profile, method: str, owner: str
) -> tuple[Mapping[str, Any], Mapping[str, Any]]:
    spec = host.discovery
    goal = host.goal
    target = profile.workload
    if (
        not spec
        or spec.profile != owner
        or spec.policy_root
        or spec.advice
        or spec.parallelism != 1
        or spec.propose
        or host.prepare
        or not goal
        or len(goal.objectives) != 1
        or any(c.scope != "aggregate" for c in goal.criteria if c.role == "objective")
        or host.policy.least_cost
        or host.policy.economic
    ):
        raise PermissionError("use a registered single-objective host with ordinary static routes")
    local = Workload.from_metric(
        goal.primary,
        family=spec.family,
        baseline=target.baseline,
        dependencies=spec.dependencies,
        features=spec.features,
    )
    if canonical_json(local.to_dict()) != canonical_json(target.to_dict()):
        raise PermissionError("profile differs from the registered task")
    if method == target.baseline or method not in profile.methods:
        raise PermissionError("choose a distinct, allowed method")
    matches = []
    for name in (target.baseline, method):
        selected = [
            c for c, r in zip(host.candidates, host.routes, strict=True) if r.method == name
        ]
        action = spec.actions.get(name)
        if (
            len(selected) != 1
            or not action
            or action.stage != profile.stage
            or action.diagnostic
            or action.source
            or action.requires
            or action.info
            or action.review_risks
            or name in spec.probes
            or name in spec.inquiries
        ):
            raise PermissionError("register one independent peer route for each method")
        matches.append(selected[0])
    if _contrary(host, profile, method):
        raise PermissionError("local evidence contradicts this method")
    return matches[0], matches[1]


def _contrary(host: Host, profile: Profile, method: str) -> bool:
    spec = host.discovery
    assert spec is not None and spec.catalog is not None
    return bool(
        spec.catalog.vetoed(
            family=spec.family,
            features=spec.features,
            dependencies=spec.dependencies,
            alternatives=(method,),
            comparison=requirements(profile.workload, stage=profile.stage),
        )
    )


def _validate_panel(host: Host, panel: Cohort) -> None:
    groups = host.cohorts
    # A transformation cannot make earlier cases, or their original payloads,
    # eligible for another comparison. The private manifest carries ancestors
    # and exposures across any number of split refreshes.
    prior, families = exclusions(
        set(groups._prior.get("marks", ())), set(groups._prior.get("families", ()))
    )
    prior.update("payload:" + mark for mark in groups.provenance.get("originals", ()))
    assert groups.as_of is not None
    if any(
        case.time > groups.as_of
        or case.outcome_time is not None
        and case.outcome_time > groups.as_of
        or aliases(case) & families
        or case._marks() & prior
        or case.synthetic
        for case in panel.cases
    ):
        raise ValueError("use independent groups observable by the development cutoff")


def _active(host: Host, now: float, end: int) -> bool:
    period = host.schedule
    expiry = period.expires_at if period else host.expires_at
    return (
        now < end
        and (expiry is None or now < expiry)
        and (period is None or period.start_at is None or now >= period.start_at)
    )


def _comparison(
    host: Host, profile: Profile, method: str, configs: tuple[Mapping[str, Any], Mapping[str, Any]]
) -> str:
    # A changed title, publisher, cohort or budget cannot erase a failed local test.
    return digest(
        [
            "exchange.local-comparison.v1",
            host.target_root,
            host.evaluator_id,
            profile.workload.to_dict(),
            profile.stage,
            method,
            configs,
        ]
    )


def _fresh_panel(host: Host, profile: Profile, release: Release, panel: Cohort) -> set[str]:
    # A disclosed cohort can also resurface as one named subset of a larger
    # trial. Compare group commitments independent of label and row order.
    strata: dict[str, list[str]] = {}
    for case in panel.cases:
        strata.setdefault(case.stratum, []).append(case.group)
    cohorts = {cohort_root(panel.groups)}
    if len(strata) > 1:
        cohorts.update(cohort_root(groups) for groups in strata.values())
    if (
        len(panel.cases) != len(set(panel.groups))
        or len(panel.cases) < profile.min_groups
        or not identifiers(panel).isdisjoint(partitions(host.cohorts))
        or not cohorts.isdisjoint(
            {
                release.package.evidence.cohort,
                *(item.evidence.cohort for item in release.replications),
            }
        )
    ):
        raise ValueError("provide new independent groups outside all registered panels")
    _validate_panel(host, panel)
    return cohorts


def _measure(
    host: Host,
    panel: Cohort,
    configs: tuple[Mapping[str, Any], Mapping[str, Any]],
    measure: Measure,
    profile: Profile,
    ledger: Ledger,
    now: int,
    check_time: Callable[[], None],
    order_seed: str,
    basis: str,
    on_pair: Callable[[Case, float], None] | None = None,
    checkpoint: TrialCheckpoint | None = None,
    progress: MeasurementProgress | None = None,
) -> Evidence:
    assert host.goal is not None
    metric = host.goal.primary
    arms = tuple(FrozenMap(host.scope.execute(config)) for config in configs)
    gains, costs, latency = [], [], []
    breaches = 0
    # Seal a balanced random order before observing any outcome. Alternating
    # deterministically can confound the effect with the order of the panel.
    first = [i % 2 for i in range(len(panel.cases))]
    random.Random(order_seed).shuffle(first)
    for index, case in zip(first, panel.cases, strict=True):
        pair: dict[int, Observation] = {}
        for arm in (index, 1 - index):
            # A host may block here. Revalidate the budget, lifetime and
            # committed local revocations *after* it returns, before dispatch.
            if checkpoint is not None:
                checkpoint("measure")
            ledger.check()
            check_time()
            if progress is not None:
                progress._enter()
            try:
                result = measure(arms[arm], case)
                if not isinstance(result, Observation):
                    raise ValueError("expected an operating observation")
                metric.measure([{metric.key: result.value}])
                pair[arm] = result
            except (Cancelled, BudgetExceeded, PermissionError):
                raise
            except Exception:
                # One broken arm invalidates this pair, never the cost of trying.
                continue
            finally:
                if progress is not None:
                    progress._returned(arm in pair)
        breaches += int(any(reading.breach for reading in pair.values()))
        if len(pair) == 2:
            gains.append(metric.sign * (pair[1].value - pair[0].value))
            costs.append(pair[1].cost_usd - pair[0].cost_usd)
            latency.append(pair[1].latency_ms - pair[0].latency_ms)
            if on_pair is not None:
                ledger.check()
                check_time()
                on_pair(case, gains[-1])
    ledger.check()
    check_time()
    n = len(gains)
    return Evidence(
        cohort=cohort_root(panel.groups),
        basis=basis,
        measured_at=now,
        groups=n,
        gain=bounded_mean(math.fsum(gains), n, profile.workload.span),
        cost=profile.trial_cost,
        extra_cost=math.fsum(costs) / (n or 1),
        latency_ms=math.fsum(latency) / (n or 1),
        failures=len(panel.cases) - n,
        breaches=breaches,
    )


def _current(source: Source, root: str) -> Release:
    release = source.get(fingerprint(root))
    if release.root != root or release.state != "published":
        raise PermissionError("a current published release is required")
    return release


def _local(release: Release, evidence: Evidence) -> Release:
    # If this very trial has subsequently been shared, do not double-count
    # it as external corroboration. Different results for its cohort block use.
    reports = tuple(row for row in release.replications if row.evidence != evidence)
    return replace(release, replications=reports)


class Recipient(Journal):
    """Local append-only decisions in a discovery journal. No automatic adoption.

    Use the same path and profile as local Catalog and ResearchMemory when
    installed together, so trial cases cannot later be credited as training.
    """

    def _binding(self, host: Host) -> None:
        spec = host.discovery
        if not spec or not spec.catalog or spec.profile != self.profile or not self.path:
            raise PermissionError("bind the durable catalog for this discovery profile")
        for library in (spec.catalog, spec.memory):
            if library and (not library.path or library.path.resolve() != self.path.resolve()):
                raise PermissionError("share a profile journal for training and assessment")

    def _withdrawn(self, trial_id: str) -> bool | None:
        """An observation for progress only. The dispatch guard remains authoritative."""
        with self._db() as db:
            if trial_id not in self._rows(db, "exchange_trials"):
                return None
            return trial_id in self._rows(db, "exchange_revocations")

    def _still_open(self, db: sqlite3.Connection | None, trial_id: str) -> None:
        if trial_id in self._rows(db, "exchange_revocations"):
            raise PermissionError("study withdrawn")

    def _supplements(
        self, db: sqlite3.Connection | None, screens: dict[str, Row]
    ) -> dict[str, list[str]]:
        from .recipient._archive import verify_supplement

        additions = self._rows(db, "exchange_screen_cohorts")
        if not additions.keys() <= screens.keys():
            raise ValueError("missing screen for cohort supplement")
        return {
            key: verify_supplement(self.profile, key, screens[key], record)
            for key, record in additions.items()
        }

    def _require_unseen(self, db: sqlite3.Connection | None, cohorts: set[str]) -> None:
        """Check all screens at reservation time, without disallowing later replay."""
        screens = self._rows(db, "exchange_screens")
        recovered = self._supplements(db, screens)
        for study_id, screen in screens.items():
            recorded = screen.get("cohorts", recovered.get(study_id))
            if recorded is None:
                # Older journals retained only primary aggregate reports.
                recorded = [
                    option["evidence"]["cohort"]
                    for option in screen["decision"]["options"]
                    if option.get("evidence")
                ]
            if not cohorts.isdisjoint(recorded):
                raise ValueError("use a fresh panel outside every screened comparison")

    def _require_owner(self, db: sqlite3.Connection | None, trial_id: str) -> None:
        """An Agent's v1 measurements cannot give a standalone Recipient authority."""
        if trial_id in self._rows(db, "exchange_trial_grants"):
            raise PermissionError("use Agent for a screened recipient study")
        # A screen owns its derived ID even before it receives a trial grant.
        # Use the existing derivation for old journals as well as new ones.
        if len(trial_id) == 64:
            from .recipient.choices import Decision
            from .recipient.workflow import _trial_id

            for screen in self._rows(db, "exchange_screens").values():
                if _trial_id(Decision.from_dict(screen["decision"])) == trial_id:
                    raise PermissionError("use Agent for a screened recipient study")

    def _require_approval(
        self, db: sqlite3.Connection | None, trial_id: str, profile: Profile, now: int
    ) -> None:
        """Recheck local authority in the transaction that would grant advice."""
        self._require_owner(db, trial_id)
        self._still_open(db, trial_id)

    @contextmanager
    def _dispatch_guard(
        self, trial_id: str, check_time: Callable[[], None]
    ) -> Iterator[Callable[[], None]]:
        """Watch committed local revocations without holding a lock over host code.

        The same reader stays in autocommit between checks. SQLite's data_version
        changes on commits by *other* connections, including this object's writes
        through _db. A changed version requires another verified snapshot.
        """
        if self.path is None:
            raise PermissionError("study needs a durable journal")
        path = self.path.resolve(strict=True)
        identity = path.stat()
        uri = path.as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=15)) as reader:
            seen: int | None = None

            def guard() -> None:
                nonlocal seen
                check_time()
                if not os.path.samestat(path.stat(), identity):
                    raise PermissionError("study journal replaced")
                version = reader.execute("PRAGMA data_version").fetchone()[0]
                if seen != version:
                    with reader:
                        reader.execute("BEGIN")
                        self._still_open(reader, trial_id)
                        self._require_owner(reader, trial_id)
                        if trial_id not in self._rows(reader, "exchange_trials"):
                            raise PermissionError("missing study reservation")
                    seen = version

            yield guard

    @staticmethod
    def trial_request_root(
        root: str, host: Host, profile: Profile, *, panel: Cohort, basis: str
    ) -> str:
        """Bind a durable trial receipt to its exact comparison, including the panel.

        This is the same stable v1 identity used for retries. Matching it cannot
        authorize work, establish eligibility or revive a withdrawn study.
        """
        return digest(["exchange.trial.v1", root, host.root, profile.to_dict(), panel.root, basis])

    def trial(
        self,
        source: Source,
        root: str,
        host: Host,
        profile: Profile,
        *,
        trial_id: str,
        basis: str,
        panel: Cohort,
        measure: Measure,
        ledger: Ledger,
        on_pair: Callable[[Case, float], None] | None = None,
        valid_until: int | None = None,
        checkpoint: TrialCheckpoint | None = None,
        progress: MeasurementProgress | None = None,
    ) -> Evidence:
        """Prepay a bounded local test with one fresh case per independent group.

        A retry with the same ID and inputs replays the aggregate without new
        calls. An interrupted trial remains spent and cannot become evidence.
        A local on_pair reducer sees each new complete pair's signed gain once,
        never on replay. A host can further limit the dispatch lifetime.
        A checkpoint can pause or raise outside the write lock before a
        reservation ("reserve") and before each prepaid arm ("measure").
        Permissions are rechecked locally after returning from a pause.
        An optional progress handle tracks this invocation's prepaid callbacks.
        """
        if progress is not None:
            progress._claim()
        symbol(trial_id)
        fingerprint(root)
        self._binding(host)
        if one_of(basis, BASES) not in profile.bases:
            raise PermissionError("the local study basis is outside the approved profile")
        request = self.trial_request_root(root, host, profile, panel=panel, basis=basis)
        with self._db() as db:
            old = self._rows(db, "exchange_trials").get(trial_id)
            if old:
                if old["request"] != request:
                    raise ValueError("conflicting trial ID")
                return self._result(db, trial_id)
            self._require_owner(db, trial_id)
        release = _current(source, root)
        end = release.package.expires_at
        if valid_until is not None:
            end = min(end, timestamp(valid_until))
        verdict = assess(release, profile, now=int(self._now()))
        if verdict.decision != "trial":
            raise PermissionError("trial declined for " + ", ".join(verdict.reasons))
        method = release.package.method
        configs = _validate(host, profile, method, self.profile)
        cohorts = _fresh_panel(host, profile, release, panel)
        ids = research_marks(panel)
        comparison = _comparison(host, profile, method, configs)
        if checkpoint is not None:
            checkpoint("reserve")
        with self._db(write=True) as db:
            existing = self._rows(db, "exchange_trials")
            if trial_id in existing:
                if existing[trial_id]["request"] != request:
                    raise ValueError("conflicting trial ID")
                return self._result(db, trial_id)
            self._still_open(db, trial_id)
            self._require_owner(db, trial_id)
            if any(
                row.get("comparison") == comparison
                or (row["host"] == host.root and row["root"] == root)
                for row in existing.values()
            ):
                raise ValueError("one prespecified trial per local comparison")
            if self._overlaps(db, ids) or self._overlaps_session(db, ids):
                raise ValueError("trial groups overlap previous research")
            self._require_unseen(db, cohorts)
            now = int(self._now())

            def check_time() -> None:
                current = self._now()
                if current < now or not _active(host, current, end):
                    raise PermissionError("the registration or release is outside its lifetime")

            check_time()
            order_seed = secrets.token_hex(16)
            row = dict(
                order_seed=order_seed,
                basis=basis,
                comparison=comparison,
                request=request,
                root=root,
                host=host.root,
                profile=digest(profile.to_dict()),
                method=method,
                opened=now,
                cost=profile.trial_cost,
                evaluations=2 * len(panel.cases),
            )
            ledger.check()
            billed = ledger.charge(
                evaluations=2 * len(panel.cases),
                cost_usd=profile.trial_cost,
                operation_id=digest(["exchange.charge.v1", self.profile, trial_id, request]),
            )
            if not billed:
                raise ValueError("this trial was already charged")
            self._append(
                db, "protected", "exchange:" + trial_id, dict(ids=sorted(ids), request=request)
            )
            self._append(db, "exchange_trials", trial_id, row)

        with (
            observe_window(
                progress,
                2 * len(panel.cases),
                profile.trial_cost,
                lambda: self._withdrawn(trial_id),
            ),
            self._dispatch_guard(trial_id, check_time) as permitted,
        ):
            result = _measure(
                host,
                panel,
                configs,
                measure,
                profile,
                ledger,
                now,
                permitted,
                order_seed,
                basis,
                on_pair,
                checkpoint,
                progress,
            )
        result.check(profile.workload)
        with self._db(write=True) as db:
            self._still_open(db, trial_id)
            self._require_owner(db, trial_id)
            ledger.check()
            check_time()
            self._append(db, "exchange_results", trial_id, result.to_dict())
        return result

    def _result(self, db: sqlite3.Connection | None, trial_id: str) -> Evidence:
        result = self._rows(db, "exchange_results").get(trial_id)
        if not result:
            raise ValueError("trial unfinished or closed without evidence")
        return Evidence.from_dict(result)

    def history(self) -> dict[str, Row]:
        with self._db() as db:
            trials = self._rows(db, "exchange_trials")
            results = self._rows(db, "exchange_results")
            approvals = {a["trial"]: a for a in self._rows(db, "exchange_approvals").values()}
            revoked = self._rows(db, "exchange_revocations")
        return {
            key: {
                **row,
                "result": results.get(key),
                "approval": approvals.get(key),
                "revoked": key in revoked,
            }
            for key, row in trials.items()
        }

    def _study(
        self, db: sqlite3.Connection | None, trial_id: str, host: Host, profile: Profile
    ) -> tuple[Row, Evidence]:
        row = self._rows(db, "exchange_trials").get(trial_id)
        if not row or row["host"] != host.root or row["profile"] != digest(profile.to_dict()):
            raise PermissionError("the task or local trial settings changed")
        return row, self._result(db, trial_id)

    def review(self, source: Source, host: Host, profile: Profile, *, trial_id: str) -> Assessment:
        """Recompute eligibility locally without changing a permission."""
        self._binding(host)
        with self._db() as db:
            row, local = self._study(db, trial_id, host, profile)
        release = _current(source, row["root"])
        contrary = _contrary(host, profile, row["method"])
        # The registry call runs outside the journal lock. A revocation committed
        # during that call must still veto the returned recommendation.
        with self._db() as db:
            if self._study(db, trial_id, host, profile) != (row, local):
                raise PermissionError("the trial changed during review")
            revoked = trial_id in self._rows(db, "exchange_revocations")
        now = self._now()
        result = assess(_local(release, local), profile, local=local, now=int(now))
        reasons = list(result.reasons)
        if revoked:
            reasons.append("revoked")
        if contrary:
            reasons.append("local_conflict")
        if not _active(host, now, release.package.expires_at):
            reasons.append("registration_inactive")
        if reasons and result.decision != "incompatible":
            return replace(result, decision="hold", reasons=tuple(reasons))
        return result

    def approve(
        self,
        source: Source,
        host: Host,
        profile: Profile,
        *,
        trial_id: str,
        expires_at: int,
    ) -> str:
        """Explicitly pin a single supported method and the evidence seen by this owner."""
        self._binding(host)
        with self._db() as db:
            self._require_owner(db, trial_id)
            row, local = self._study(db, trial_id, host, profile)
        _validate(host, profile, row["method"], self.profile)
        release = _current(source, row["root"])
        # A response can arrive after a local veto. Consult issuers outside the
        # write transaction, then verify journal state before granting anything.
        if _contrary(host, profile, row["method"]):
            raise PermissionError("local evidence contradicts this method")
        approval = dict(
            trial=trial_id,
            request=row["request"],
            outcome=digest(local.to_dict()),
            release=digest(release.to_dict()),
            expires_at=expires_at,
        )
        with self._db(write=True) as db:
            if self._study(db, trial_id, host, profile) != (row, local):
                raise PermissionError("the trial changed during approval")
            now = int(self._now())
            self._require_approval(db, trial_id, profile, now)
            result = assess(_local(release, local), profile, local=local, now=now)
            if result.decision != "eligible":
                raise PermissionError("approval refused for " + ", ".join(result.reasons))
            if not _active(host, now, release.package.expires_at):
                raise PermissionError("the registration expired")
            if not now < timestamp(expires_at) <= release.package.expires_at:
                raise ValueError("approval exceeds the current release lifetime")
            latest = self._latest(db, trial_id)
            if latest == approval:
                return digest(approval)
            if digest(approval) in self._rows(db, "exchange_approvals"):
                raise ValueError("an earlier approval cannot replace a later one")
            self._append(db, "exchange_approvals", digest(approval), approval)
        return digest(approval)

    def _latest(self, db: sqlite3.Connection | None, trial_id: str) -> Row | None:
        return next(
            (
                a
                for a in reversed(self._rows(db, "exchange_approvals").values())
                if a["trial"] == trial_id
            ),
            None,
        )

    def revoke(self, trial_id: str, *, reason: str) -> None:
        """Stop further callback dispatch and advice. In-flight host code must return."""
        with self._db(write=True) as db:
            if trial_id not in self._rows(db, "exchange_trials"):
                raise ValueError("unknown trial")
            self._append(db, "exchange_revocations", trial_id, dict(reason=text(reason, 256)))

    def bind(
        self,
        source: Source,
        host: Host,
        profile: Profile,
        *,
        trial_id: str,
        lease_seconds: int = 30,
        approval_id: str | None = None,
    ) -> Host:
        """Refresh an existing approval outside the session transaction.

        The short lease only authorizes reordering today’s funded development
        menu. On expiry, remote failure or changed reports retain the pinned
        host for replay while reverting to the ordinary local ordering.
        """
        self._binding(host)
        integer(lease_seconds, 1, 60)
        with self._db() as db:
            self._require_owner(db, trial_id)
            row, local = self._study(db, trial_id, host, profile)
            approval = (
                self._rows(db, "exchange_approvals").get(approval_id)
                if approval_id
                else self._latest(db, trial_id)
            )
        if (
            not approval
            or approval["request"] != row["request"]
            or approval["outcome"] != digest(local.to_dict())
        ):
            raise PermissionError("no approval for this measured result")
        start = int(self._now())
        until = min(approval["expires_at"], start + lease_seconds)
        try:
            release = _current(source, row["root"])
            if (
                until <= start
                or digest(release.to_dict()) != approval["release"]
                or assess(_local(release, local), profile, local=local, now=until - 1).decision
                != "eligible"
            ):
                until = start
        except (ExchangeError, PermissionError, ValueError, OSError):
            until = start

        def allowed() -> bool:
            current = self._now()
            if current < start or not _active(host, current, until):
                return False
            try:
                if _contrary(host, profile, row["method"]):
                    return False
                with self._db() as db:
                    self._require_owner(db, trial_id)
                    self._still_open(db, trial_id)
                    if self._latest(db, trial_id) != approval:
                        return False
                current = self._now()
                return current >= start and _active(host, current, until)
            except (PermissionError, ValueError, sqlite3.Error):
                return False

        advice = MethodAdvice(
            root=digest(approval),
            package=row["root"],
            host=host.root,
            metric=profile.workload.definition,
            stage=profile.stage,
            baseline=profile.workload.baseline,
            method=row["method"],
            permitted=allowed,
        )
        assert host.discovery is not None
        return replace(host, discovery=replace(host.discovery, advice=advice))
