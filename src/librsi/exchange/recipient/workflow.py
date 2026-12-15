"""Local, separately authorized screening, paired trials and advice monitoring."""

from __future__ import annotations

import secrets
import sqlite3
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any

from ...discovery._journal import Journal
from ...discovery.lineage import research_marks
from ...identity import digest, thaw
from ...resources import Ledger
from ...sessions.host import Host
from ...sessions.inputs import Cohort
from .._progress import MeasurementProgress, observe_window
from ..bridge import (
    Measure,
    Recipient,
    _active,
    _comparison,
    _fresh_panel,
    _measure,
    _validate,
)
from ..contracts import (
    BASES,
    Evidence,
    Record,
    Release,
    Row,
    cohort_root,
    fingerprint,
    integer,
    one_of,
    symbol,
    text,
    timestamp,
)
from ..portable import evaluate
from ..registry import ExchangeError, Source
from ..scoring import Profile, assess
from . import _archive, _corrections
from .choices import (
    Alternative,
    Candidate,
    Decision,
    Policy,
    _amount,
    _compare,
    _local_ceiling,
    _slate,
    _slate_root,
)
from .impact import Impact, Pairs, _contrast, summarize
from .schedule import FollowUp, schedule


@dataclass(frozen=True, slots=True, kw_only=True)
class Grant(Record):
    """An instruction from trusted host code. Never accept grants from a package."""

    decision: str
    action: str
    expires_at: int
    panel: str | None = None
    basis: str | None = None

    def __post_init__(self) -> None:
        fingerprint(self.decision)
        one_of(self.action, ("trial", "advise", "monitor"))
        timestamp(self.expires_at)
        if self.action == "advise":
            if self.panel is not None or self.basis is not None:
                raise ValueError("advice cannot authorize observations")
        else:
            fingerprint(self.panel or "")
            one_of(self.basis or "", BASES)


@dataclass(slots=True)
class _Refresh:
    """Record one durable invalidation across nested validation and registry reads."""

    invalidate: Callable[[], None]
    failed: bool = False

    @contextmanager
    def guard(self) -> Iterator[None]:
        try:
            yield
        except BaseException:
            # Unexpected provider errors and cancellation still reach the caller.
            if not self.failed:
                self.failed = True
                self.invalidate()
            raise


@dataclass(frozen=True, slots=True)
class _Pinned:
    source: Source
    decision: Decision
    candidate: Candidate
    now: Callable[[], float]
    refresh: _Refresh

    def get(self, root: str) -> Release:
        with self.refresh.guard():
            try:
                release = self.source.get(root)
                if (
                    isinstance(release, Release)
                    and root == self.candidate.package
                    and release.root == root
                    and release.state == "published"
                    and digest(release.to_dict()) == self.decision.chosen.release
                    and (
                        not self.candidate.registered
                        or _corrections.published(
                            self.source, self.candidate, release, int(self.now())
                        )
                    )
                ):
                    return release
            except (ExchangeError, OSError, TypeError, ValueError, sqlite3.Error):
                pass
            raise PermissionError(
                "the screened release or knowledge publication is no longer current"
            )

    def __getattr__(self, name: str) -> Any:
        return getattr(self.source, name)


def _matches(candidate: Candidate, decision: Decision, release: Release, now: int) -> bool:
    if candidate.root != decision.chosen.candidate:
        return False
    receipt = evaluate(candidate.knowledge, thaw(candidate.facts), release=release, now=now)
    return receipt.verdict == "clear" and receipt.root == decision.chosen.receipt


def _trial_id(decision: Decision) -> str:
    return digest(["exchange.recipient.trial.v1", decision.root])


def _cohorts(releases: Sequence[Release], alternatives: Sequence[Alternative]) -> list[str]:
    """Commit to every disclosed aggregate, including those that did not win."""
    seen: set[str] = set()
    for release in releases:
        seen.add(release.package.evidence.cohort)
        seen.update(r.evidence.cohort for r in release.replications)
    for alternative in alternatives:
        seen.add(alternative.evidence.cohort)
        seen.update(study.cohort for _, study in alternative.strata)
    return sorted(seen)


def _reuse_reason(offer: Alternative | Evidence, observed: Row, impact: Row | None) -> str | None:
    """Check assertions about a known trial or monitor against its private record."""
    aggregate = offer.evidence if isinstance(offer, Alternative) else offer
    if aggregate.cohort != observed["cohort"]:
        return None
    if Evidence.from_dict(observed) != aggregate:
        return "conflicting_evidence"
    if not impact or not isinstance(offer, Alternative) or not offer.strata:
        return None
    prior = {row["stratum"]: row for row in impact["strata"]}
    labels = {row["cohort"]: key for key, row in prior.items() if row.get("cohort")}
    for key, subset in offer.strata:
        if labels.get(subset.cohort, key) != key:
            return "conflicting_evidence"
        entry = prior.get(key)
        if entry and (
            entry["groups"] != subset.groups
            or entry["attempted"] != subset.groups + subset.failures
            or entry["gain"] != subset.gain
            or entry.get("cohort", subset.cohort) != subset.cohort
        ):
            return "conflicting_evidence"
    if len(labels) != len(prior):
        return "unverified_stratum"
    return None


@dataclass(frozen=True, slots=True)
class _Study:
    study_id: str
    decision: Decision
    policy: Policy
    pinned: _Pinned
    release: Release
    grant: Grant
    until: int

    @property
    def trial_id(self) -> str:
        return _trial_id(self.decision)


class _StudyRecipient(Recipient):
    """Delegate v1 work only for the exact study admitted by Agent._open."""

    def __init__(self, owner: Agent, study: _Study) -> None:
        if owner.path is None:
            raise PermissionError("recipient studies require a durable profile journal")
        super().__init__(owner.path, profile=owner.profile, clock=owner.clock)
        self._owner = owner
        self._admitted = study

    def _require_approval(
        self, db: sqlite3.Connection | None, trial_id: str, profile: Profile, now: int
    ) -> None:
        super()._require_approval(db, trial_id, profile, now)
        # Monitoring may have started while the registry was refreshing.
        self._owner._eligible(db, self._admitted, profile, now)

    def _require_owner(self, db: sqlite3.Connection | None, trial_id: str) -> None:
        row = self._rows(db, "exchange_trial_grants").get(trial_id)
        study = self._admitted
        if not row or trial_id != study.trial_id:
            raise PermissionError("missing recipient trial grant")
        screen = self._rows(db, "exchange_screens").get(study.study_id)
        if (
            not screen
            or screen["decision"] != study.decision.to_dict()
            or screen["policy"] != study.policy.to_dict()
        ):
            raise PermissionError("recipient screen changed")
        grant = Grant.from_dict(row)
        if (
            grant.action != "trial"
            or grant.decision != study.decision.root
            or (study.grant.action == "trial" and study.grant != grant)
        ):
            raise PermissionError("recipient trial grant changed")


class Agent(Journal):
    """Scoped to one owner's durable Catalog. The policy alone authorizes no effect."""

    @property
    def _v1(self) -> Recipient:
        if not self.path:
            raise PermissionError("recipient studies require a durable profile journal")
        return Recipient(self.path, profile=self.profile, clock=self.clock)

    def _blocked(
        self,
        host: Host,
        profile: Profile,
        methods: set[str],
        local: Mapping[str, Alternative | Evidence],
        prior: str | None,
    ) -> tuple[dict[str, str], frozenset[str]]:
        """Separate the one-trial rule from vetoes on using an existing local result."""
        blocked = {}
        comparisons = {}
        for method in methods | local.keys():
            try:
                configs = _validate(host, profile, method, self.profile)
            except PermissionError:
                blocked[method] = "host_or_catalog"
                continue
            comparisons[_comparison(host, profile, method, configs)] = method
        with self._db() as db:
            tested = {
                key: comparisons[row["comparison"]]
                for key, row in self._rows(db, "exchange_trials").items()
                if key != prior and row.get("comparison") in comparisons
            }
            repeats = frozenset(tested.values())
            if repeats.isdisjoint(local):
                return blocked, repeats
            results = self._rows(db, "exchange_results")
            revoked = self._rows(db, "exchange_revocations")
            grants = self._rows(db, "exchange_trial_grants")
            effects = self._rows(db, "exchange_impacts")
            monitors = self._rows(db, "exchange_monitors")
        pending = set()
        retained: dict[str, list[Row]] = {}
        for window, row in monitors.items():
            effect = effects.get(window)
            if effect and effect["status"] == "retain":
                retained.setdefault(row["trial"], []).append(effect)
            else:
                pending.add(row["trial"])
        for key, method in tested.items():
            if method not in local:
                continue
            result = results.get(key)
            if (
                not result
                or key in revoked
                or key in pending
                or (key in grants and effects.get(key, {}).get("status") != "eligible")
                or result["failures"]
                or result["breaches"]
                or result["gain"] <= 0
            ):
                blocked[method] = "prior_veto"
                continue
            reason = _reuse_reason(local[method], result, effects.get(key))
            for window_effect in retained.get(key, ()):
                reason = reason or _reuse_reason(
                    local[method], window_effect["observed"], window_effect
                )
            if reason:
                blocked[method] = reason
        return blocked, repeats

    def _methods(self, host: Host, profile: Profile, decision: Decision) -> None:
        # Older screens excluded even successful local comparators as repeats.
        # Their eligibility at screening time cannot be recovered from that label.
        if any(o.kind == "local" and "already_tested" in o.reasons for o in decision.options):
            raise PermissionError("screen omitted a previously tested local comparison")
        local = {
            o.method: o.evidence
            for o in decision.options
            if o.method and o.evidence and _local_ceiling(profile, o) is not None
        }
        blocked, repeats = self._blocked(
            host, profile, {decision.method}, local, _trial_id(decision)
        )
        if blocked or decision.method in repeats:
            raise PermissionError("a screened comparison is no longer available")

    def screen(
        self,
        source: Source,
        host: Host,
        profile: Profile,
        *,
        study_id: str,
        candidates: Sequence[Candidate],
        policy: Policy,
        alternatives: Sequence[Alternative] = (),
        followup: FollowUp | None = None,
    ) -> Decision:
        """Fetch only named public records. Preserve losses, missing data and abstentions."""
        symbol(study_id)
        self._v1._binding(host)
        candidates, alternatives = tuple(candidates), tuple(alternatives)
        _slate(profile, candidates, policy, alternatives)
        if not _active(host, self._now(), policy.expires_at):
            raise PermissionError("inactive host or screening horizon")
        slots = schedule(host, profile, study_id, candidates, alternatives, policy, followup)
        # Check the limit before fetching any package and serialize it again at commit.
        with self._db() as db:
            screens = self._rows(db, "exchange_screens")
            opened = int(self._now())
            slots.check(screens, opened)
            if study_id in screens:
                # A caller cannot use a changed slate or a retired request
                # to trigger a registry read or cancel another owner's lease.
                original = Decision.from_dict(screens[study_id]["decision"])
                request = _slate_root(
                    digest([self.profile, host.root, study_id]),
                    policy,
                    profile,
                    sorted(alternatives, key=lambda a: a.method),
                    [c.root for c in sorted(candidates, key=lambda c: c.package)],
                )
                if (
                    opened < original.screened_at
                    or request != original.request
                    or _trial_id(original) in self._rows(db, "exchange_revocations")
                ):
                    raise ValueError("conflicting or retired screen")
            issued = self._issued(db) if candidates and screens else {}
        releases, publications, updates = _corrections.fetch(
            source, candidates, policy.destination, self._now
        )
        with self._db() as db:
            old = self._rows(db, "exchange_screens").get(study_id)
        prior = _trial_id(Decision.from_dict(old["decision"])) if old else None
        blocked, repeats = self._blocked(
            host,
            profile,
            {r.package.method for r in releases},
            {a.method: a for a in alternatives},
            prior,
        )
        now = int(self._now())
        if not _active(host, now, policy.expires_at):
            raise PermissionError("inactive host or screening horizon")
        decision = _compare(
            profile,
            releases,
            candidates,
            policy,
            alternatives,
            now,
            blocked,
            digest([self.profile, host.root, study_id]),
            publications,
            repeats,
        )
        cohorts = _cohorts(releases, alternatives)
        with self._db(write=True) as db:
            screens = self._rows(db, "exchange_screens")
            slots.check(screens, now)
            if study_id in screens:
                previous = Decision.from_dict(screens[study_id]["decision"])
                if (
                    now < previous.screened_at
                    or previous.request != decision.request
                    or _trial_id(previous) in self._rows(db, "exchange_revocations")
                ):
                    raise ValueError("conflicting or retired screen")
                if (
                    replace(decision, screened_at=previous.screened_at).root == previous.root
                    and screens[study_id].get("cohorts", cohorts) == cohorts
                ):
                    return previous
                if updates and issued:
                    self._reconcile(
                        db,
                        {study_id: screens[study_id]},
                        issued,
                        updates,
                        policy.destination,
                        decision,
                        replay=True,
                    )
            else:
                if updates and issued:
                    self._reconcile(db, screens, issued, updates, policy.destination, decision)
                registered = next(
                    (c.registered for c in candidates if c.package == decision.selected), None
                )
                self._append(
                    db,
                    "exchange_screens",
                    study_id,
                    dict(
                        scope=slots.scope,
                        **({"followup": slots.reservation} if slots.reservation else {}),
                        host=host.root,
                        profile=digest(profile.to_dict()),
                        policy=policy.to_dict(),
                        decision=decision.to_dict(),
                        cohorts=cohorts,
                        **({"requires_publication": registered} if registered is not None else {}),
                        scenario=dict(
                            uses=profile.uses,
                            value_per_unit=profile.value_per_unit,
                            trial_cost=profile.trial_cost,
                            metric=profile.workload.metric,
                            unit=profile.workload.unit,
                            definition=profile.workload.definition,
                        ),
                    ),
                )
                return decision

        # Leave the transaction normally so that a confirmed invalidation
        # survives rejection of the proposed replacement history.
        raise ValueError("conflicting or retired screen")

    def _issued(self, db: sqlite3.Connection | None) -> dict[str, _corrections.Approval]:
        return _corrections.latest(
            self._rows(db, "exchange_approvals"), self._rows(db, "exchange_replay_renewals")
        )

    def _reconcile(
        self,
        db: sqlite3.Connection | None,
        screens: dict[str, Row],
        issued: dict[str, _corrections.Approval],
        updates: dict[str, _corrections.Snapshot],
        destination: str,
        decision: Decision,
        *,
        replay: bool = False,
    ) -> None:
        """Retire affected leases atomically with the new evidence, without revoking trials."""
        latest = self._issued(db)
        revoked = self._rows(db, "exchange_revocations")
        for row in screens.values():
            package = row["decision"]["selected"]
            if package not in updates or row["policy"]["destination"] != destination:
                continue
            earlier = Decision.from_dict(row["decision"])
            key = _trial_id(earlier)
            approval = issued.get(key)
            if (
                key in revoked
                or not approval
                or latest.get(key) != approval
                or approval.release != earlier.chosen.release
                or not earlier.screened_at <= decision.screened_at < approval.expires_at
            ):
                continue
            reason = updates[package].change(earlier, row.get("requires_publication"))
            if not reason:
                continue
            event: Row = dict(trial=key, at=decision.screened_at, reason=reason)
            if replay:
                event["replay"] = updates[package].replay(earlier, approval, decision)
                receipt = event["replay"]["id"]
                if receipt in self._rows(db, "exchange_invalidations"):
                    continue
            else:
                event["screen"] = decision.root
                receipt = secrets.token_hex(16)
            self._append(db, "exchange_invalidations", receipt, event)

    def _screen(self, study_id: str) -> Row:
        with self._db() as db:
            screen = self._rows(db, "exchange_screens").get(symbol(study_id))
        if not screen:
            raise ValueError("unknown recipient study")
        return screen

    def cohort_gaps(self) -> tuple[str, ...]:
        """List old screens without a complete set of known group commitments."""
        with self._db() as db:
            screens = self._rows(db, "exchange_screens")
            recovered = self._v1._supplements(db, screens)
            return tuple(
                key for key, row in screens.items() if "cohorts" not in row and key not in recovered
            )

    def attach_cohorts(
        self,
        study_id: str,
        profile: Profile,
        *,
        alternatives: Sequence[Alternative] = (),
        releases: Sequence[Release] = (),
    ) -> tuple[str, ...]:
        """Recover exclusions offline using exact archived inputs from an older screen.

        Only group commitments are added to this profile. No decision, permission
        or expiry changes, even if every archived input is still available.
        """
        screen = self._screen(study_id)
        local, archived = _archive.check_archive(
            self.profile, study_id, screen, profile, alternatives, releases
        )
        cohorts = _cohorts(archived, local)
        record = dict(
            scope=_archive.scope(self.profile, study_id, screen, cohorts), cohorts=cohorts
        )
        with self._db(write=True) as db:
            if self._rows(db, "exchange_screens").get(study_id) != screen:
                raise PermissionError("historical screen changed during recovery")
            self._append(db, "exchange_screen_cohorts", study_id, record)
        return tuple(cohorts)

    def _open(
        self,
        source: Source,
        host: Host,
        profile: Profile,
        study_id: str,
        candidate: Candidate | Callable[[], Candidate],
        grant: Grant,
        action: str,
        panel: Cohort | None = None,
    ) -> _Study:
        self._v1._binding(host)
        row = self._screen(study_id)
        decision = Decision.from_dict(row["decision"])
        policy = Policy.from_dict(row["policy"])
        with self._db() as db:
            self._v1._still_open(db, _trial_id(decision))
        if (
            row["host"] != host.root
            or row["profile"] != digest(profile.to_dict())
            or decision.action != "trial"
            or grant.decision != decision.root
            or grant.action != action
            or grant.panel != (panel.root if panel else None)
            or panel
            and grant.basis not in profile.bases
            or (
                action == "advise" and (not callable(candidate) or isinstance(candidate, Candidate))
            )
            or (
                action != "advise"
                and (
                    not isinstance(candidate, Candidate)
                    or candidate.root != decision.chosen.candidate
                )
            )
            or grant.expires_at > policy.expires_at
        ):
            raise PermissionError("the proposed action, panel or binding differs from its grant")
        if not _active(host, self._now(), grant.expires_at):
            raise PermissionError("expired grant or changed transfer conditions")
        # We can recover the selected release's reports from its pinned
        # snapshot. Older mixed slates lack other replications or local strata.
        if "cohorts" not in row and any(
            o.kind == "local" or (o.release is not None and o.package != decision.selected)
            for o in decision.options
        ):
            raise PermissionError("historical screen lacks complete cohort commitments")
        if panel and cohort_root(panel.groups) in {
            o.evidence.cohort for o in decision.options if o.evidence
        }:
            raise ValueError("use a fresh panel outside every screened comparison")

        def invalidate() -> None:
            # A failed refresh invalidates even a live local lease immediately.
            # After a transient outage a fresh successful bind can create a new one.
            try:
                at = int(self._now())
            except Exception:
                # A failed host clock must not keep older leases live.
                at = None
            with self._db(write=True) as db:
                self._append(
                    db,
                    "exchange_invalidations",
                    secrets.token_hex(16),
                    dict(trial=_trial_id(decision), at=at),
                )

        refresh = _Refresh(invalidate)
        with refresh.guard():
            # Read host context only after authenticating the study and grant.
            if not isinstance(candidate, Candidate):
                candidate = candidate()
                if (
                    not isinstance(candidate, Candidate)
                    or candidate.root != decision.chosen.candidate
                ):
                    raise PermissionError("the current candidate differs from its grant")
            self._methods(host, profile, decision)
            if not _active(host, self._now(), grant.expires_at):
                raise PermissionError("expired grant or changed transfer conditions")
            pinned = _Pinned(source, decision, candidate, self._now, refresh)
            release = pinned.get(candidate.package)
            now = int(self._now())
            if (
                now < decision.screened_at
                or not _active(host, now, grant.expires_at)
                or not _matches(candidate, decision, release, now)
                or assess(release, profile, now=now).decision != "trial"
            ):
                raise PermissionError("expired grant or changed transfer conditions")
            reports = [release.package.evidence, *(r.evidence for r in release.replications)]
            reports.extend(
                o.evidence
                for o in decision.options
                if o.evidence and _local_ceiling(profile, o) is not None
            )
            until = min(
                grant.expires_at,
                release.package.expires_at,
                *(e.measured_at + profile.max_age_days * 86400 + 1 for e in reports),
                *(r.expires_at for r in release.replications if r.expires_at),
                *(f["expires_at"] for f in candidate.facts.values() if f.get("expires_at")),
            )
            if now >= until:
                raise PermissionError("screened comparison expired")
            return _Study(study_id, decision, policy, pinned, release, grant, until)

    def trial(
        self,
        source: Source,
        host: Host,
        profile: Profile,
        *,
        study_id: str,
        candidate: Candidate,
        grant: Grant,
        panel: Cohort,
        measure: Measure,
        ledger: Ledger,
        progress: MeasurementProgress | None = None,
    ) -> Impact:
        """Authorize a single fresh v1 trial, without granting any advice."""
        study = self._open(source, host, profile, study_id, candidate, grant, "trial", panel)
        key = study.trial_id
        pairs = Pairs(panel, study.policy)
        cohorts = _fresh_panel(host, profile, study.release, panel)
        with self._db(write=True) as db:
            self._v1._still_open(db, key)
            now = int(self._now())
            if now < study.decision.screened_at or not _active(host, now, study.until):
                raise PermissionError("expired trial grant")
            # Readback cannot supply missing authority or revive an interrupted study.
            if key in self._rows(db, "exchange_impacts"):
                completed, _ = self._eligible(db, study, profile, now)
                return completed
            if key in self._rows(db, "exchange_trials"):
                raise ValueError("incomplete local reduction; inspect the study audit")
            self._v1._require_unseen(db, cohorts)
            self._append(db, "exchange_trial_grants", key, grant.to_dict())
        assert grant.basis is not None
        sample = _StudyRecipient(self, study).trial(
            study.pinned,
            candidate.package,
            host,
            profile,
            trial_id=key,
            basis=grant.basis,
            panel=panel,
            measure=measure,
            ledger=ledger,
            on_pair=pairs.add,
            valid_until=study.until,
            progress=progress,
        )
        return self._finish(study, host, profile, key, sample, pairs, ledger)

    def _finish(
        self,
        study: _Study,
        host: Host,
        profile: Profile,
        key: str,
        sample: Evidence,
        pairs: Pairs,
        ledger: Ledger,
        *,
        monitoring: tuple[Impact, Row] | None = None,
    ) -> Impact:
        if pairs.groups != sample.groups:
            # A v1 replay never re-exposes observations, even on interrupted reduction.
            raise ValueError("incomplete local reduction; inspect the study audit")
        ledger.check()
        reasons = []
        try:
            study.pinned.get(study.release.root)
            self._methods(host, profile, study.decision)
        except PermissionError:
            reasons.append("binding_changed")
        # A refresh can block. Recheck local authority at completion, including
        # the original advice approval whose lifetime limited every monitor arm.
        with self._db(write=True) as db:
            _StudyRecipient(self, study)._require_owner(db, study.trial_id)
            until = study.until
            trial = None
            if monitoring is not None:
                trial, approval = monitoring
                until = min(until, approval["expires_at"])
                if self._v1._latest(db, study.trial_id) != approval:
                    reasons.append("binding_changed")
            revoked = study.trial_id in self._rows(db, "exchange_revocations")
            if revoked:
                reasons.append("revoked")
            now = int(self._now())
            if now < sample.measured_at or not _active(host, now, until):
                reasons.append("inactive")
            impact = summarize(
                profile,
                study.decision,
                study.release,
                pairs,
                sample,
                now,
                trial=trial,
                reasons=reasons,
            )
            ledger.check()
            self._append(db, "exchange_impacts", key, impact.to_dict())
            if impact.reasons and not revoked:
                self._append(
                    db,
                    "exchange_revocations",
                    study.trial_id,
                    dict(reason="recipient " + impact.status + " " + key),
                )
        return impact

    def _eligible(
        self,
        db: sqlite3.Connection | None,
        study: _Study,
        profile: Profile,
        now: int,
    ) -> tuple[Impact, int]:
        trial_id = study.trial_id
        if trial_id in self._rows(db, "exchange_revocations"):
            raise PermissionError("study withdrawn")
        rows = self._rows(db, "exchange_impacts")
        monitors = [
            key
            for key, row in self._rows(db, "exchange_monitors").items()
            if row["trial"] == trial_id
        ]
        trial = None
        for key in [trial_id, *monitors]:
            record = rows.get(key)
            expected = "eligible" if key == trial_id else "retain"
            if not record or record["status"] != expected:
                raise PermissionError(
                    "a satisfactory local result is required for every open study"
                )
            if not 0 <= now - record["observed"]["measured_at"] <= profile.max_age_days * 86400:
                raise PermissionError("local observations have expired")
            impact = Impact.from_dict(record)
            # A historical eligibility label may predate simultaneous comparison
            # with the local upper bound. Recheck before allowing any advice.
            if impact.increment_lower_usd is None:
                net, _, ceiling = _contrast(
                    profile, study.decision, study.policy, impact.observed, impact.lower, trial
                )
                if net - ceiling <= _amount(study.policy.min_increment_usd):
                    raise PermissionError("insufficient improvement over local alternatives")
            if key == trial_id:
                trial = impact
        assert trial is not None
        _StudyRecipient(self, study)._require_owner(db, trial_id)
        return trial, len(monitors)

    def _invalidations(self, db: sqlite3.Connection | None, key: str) -> list[Row]:
        return [
            row for row in self._rows(db, "exchange_invalidations").values() if row["trial"] == key
        ]

    def bind(
        self,
        source: Source,
        host: Host,
        profile: Profile,
        *,
        study_id: str,
        current: Callable[[], Candidate],
        grant: Grant,
        lease_seconds: int = 30,
    ) -> Host:
        """Approve and lease advice for an already funded local route. No deployment."""
        integer(lease_seconds, 1, 60)
        study = self._open(source, host, profile, study_id, current, grant, "advise")
        with study.pinned.refresh.guard():
            key = study.trial_id
            with self._db() as db:
                self._eligible(db, study, profile, int(self._now()))
                failures = self._invalidations(db, key)
                replay = next(
                    (event["replay"]["id"] for event in reversed(failures) if "replay" in event),
                    None,
                )
                if replay and replay in self._rows(db, "exchange_replay_renewals"):
                    replay = None
            v1 = _StudyRecipient(self, study)
            approval = v1.approve(study.pinned, host, profile, trial_id=key, expires_at=study.until)
            bound = v1.bind(
                study.pinned,
                host,
                profile,
                trial_id=key,
                approval_id=approval,
                lease_seconds=lease_seconds,
            )
            spec = bound.discovery
            assert spec is not None and spec.advice is not None
            advice = spec.advice
            if replay and not study.pinned.refresh.failed and advice.permitted():
                # Reusing exactly the same approval after a transient problem
                # must not make its new lease immune to the same problem later.
                # Write once per recovered replay failure, never per renewal.
                with self._db(write=True) as db:
                    if (
                        self._invalidations(db, key) == failures
                        and digest(v1._latest(db, key)) == approval
                    ):
                        self._append(db, "exchange_replay_renewals", replay, dict(trial=key))

        def permitted() -> bool:
            # Only local reads on the dispatch path. Registry state is rechecked on renewal.
            try:
                if not advice.permitted():
                    return False
                candidate = current()
                now = int(self._now())
                if not _matches(candidate, study.decision, study.release, now):
                    return False
                self._methods(host, profile, study.decision)
                with self._db() as db:
                    self._eligible(db, study, profile, now)
                    if self._invalidations(db, key) != failures:
                        return False
                return advice.permitted()
            except Exception:
                return False

        return replace(bound, discovery=replace(spec, advice=replace(advice, permitted=permitted)))

    def monitor(
        self,
        source: Source,
        host: Host,
        profile: Profile,
        *,
        study_id: str,
        window_id: str,
        candidate: Candidate,
        grant: Grant,
        panel: Cohort,
        measure: Measure,
        ledger: Ledger,
        progress: MeasurementProgress | None = None,
    ) -> Impact:
        """Recheck on a fresh paired window. Pending and adverse results suspend advice."""
        if progress is not None:
            progress._claim()
        study = self._open(source, host, profile, study_id, candidate, grant, "monitor", panel)
        key = digest(["exchange.monitor.v1", study.trial_id, symbol(window_id)])
        request = digest([key, grant.to_dict()])
        policy = study.policy
        pairs = Pairs(panel, policy)
        cohorts = _fresh_panel(host, profile, study.release, panel)
        configs = _validate(host, profile, study.decision.method, self.profile)
        ids = research_marks(panel)
        order = secrets.token_hex(16)
        assert grant.basis is not None
        with self._db(write=True) as db:
            self._v1._still_open(db, study.trial_id)
            old = self._rows(db, "exchange_monitors").get(key)
            prior = self._rows(db, "exchange_impacts").get(key) if old else None
            if old and (not prior or old["request"] != request):
                raise ValueError("incomplete or conflicting monitoring window")
            now = int(self._now())
            trial, count = self._eligible(db, study, profile, now)
            approval = self._v1._latest(db, study.trial_id)
            if not approval or approval["release"] != study.decision.chosen.release:
                raise PermissionError("monitoring requires approved advice")

            def check_time() -> None:
                current = self._now()
                if current < now or not _active(
                    host, current, min(study.until, approval["expires_at"])
                ):
                    raise PermissionError("the local authorization has expired")

            check_time()
            if prior is not None:
                return Impact.from_dict(prior)
            if count >= policy.max_monitors:
                raise ValueError("monitor limit exhausted")
            if self._overlaps(db, ids) or self._overlaps_session(db, ids):
                raise ValueError("monitor groups overlap previous research")
            self._v1._require_unseen(db, cohorts)
            ledger.check()
            n = 2 * len(panel.cases)
            if not ledger.charge(
                evaluations=n,
                cost_usd=policy.monitor_cost_usd,
                operation_id=digest(["exchange.monitor.charge.v1", self.profile, request]),
            ):
                raise ValueError("monitoring window already charged")
            self._append(db, "protected", "monitor:" + key, dict(ids=sorted(ids), request=request))
            self._append(
                db,
                "exchange_monitors",
                key,
                dict(
                    trial=study.trial_id,
                    window_id=window_id,
                    grant=grant.to_dict(),
                    request=request,
                    opened=now,
                    order_seed=order,
                    cost=policy.monitor_cost_usd,
                    evaluations=n,
                ),
            )
        recipient = _StudyRecipient(self, study)
        with (
            observe_window(
                progress, n, policy.monitor_cost_usd, lambda: recipient._withdrawn(study.trial_id)
            ),
            recipient._dispatch_guard(study.trial_id, check_time) as permitted,
        ):
            sample = _measure(
                host,
                panel,
                configs,
                measure,
                replace(profile, trial_cost=policy.monitor_cost_usd),
                ledger,
                now,
                permitted,
                order,
                grant.basis,
                pairs.add,
                progress=progress,
            )
        return self._finish(
            study, host, profile, key, sample, pairs, ledger, monitoring=(trial, approval)
        )

    def revoke(self, study_id: str, *, reason: str) -> None:
        """Stop a screened study, future measurements and live advice leases.

        Revocation is durable even if a trial has not been charged yet. It cannot
        interrupt a running host function or undo a completed observation.
        """
        decision = Decision.from_dict(self._screen(study_id)["decision"])
        key = _trial_id(decision)
        with self._db(write=True) as db:
            self._append(db, "exchange_revocations", key, dict(reason=text(reason, 256)))

    def history(self) -> dict[str, Decision]:
        """List original decisions for this profile, including abstentions and losses."""
        with self._db() as db:
            return {
                study_id: Decision.from_dict(screen["decision"])
                for study_id, screen in self._rows(db, "exchange_screens").items()
            }

    def audit(self, study_id: str) -> Row:
        """Local record including all options, incomplete reservations, effects and revocations."""
        screen = self._screen(study_id)
        key = _trial_id(Decision.from_dict(screen["decision"]))
        with self._db() as db:
            effects = self._rows(db, "exchange_impacts")
            supplement = self._rows(db, "exchange_screen_cohorts").get(study_id)
            if supplement is not None:
                _archive.verify_supplement(self.profile, study_id, screen, supplement)
            return {
                **screen,
                **({"cohort_supplement": supplement} if supplement is not None else {}),
                "study_id": study_id,
                "trial_id": key,
                "grant": self._rows(db, "exchange_trial_grants").get(key),
                "trial": self._rows(db, "exchange_trials").get(key),
                "impact": effects.get(key),
                "invalidations": self._invalidations(db, key),
                "approvals": [
                    a for a in self._rows(db, "exchange_approvals").values() if a["trial"] == key
                ],
                "monitors": [
                    {**row, "impact": effects.get(ref)}
                    for ref, row in self._rows(db, "exchange_monitors").items()
                    if row["trial"] == key
                ],
                "revocation": self._rows(db, "exchange_revocations").get(key),
            }
