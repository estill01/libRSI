"""An opt-in Exchange connection owned by trusted local application code.

Dashboard input never selects an origin, credential source, evaluation panel,
callable, budget, publisher or package contents. Status reads use memory only.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event, Lock
from typing import Any

from ..discovery.knowledge import Catalog
from ..exchange import (
    Assessment,
    Client,
    Contribution,
    Evidence,
    ExchangeError,
    Identity,
    Observation,
    Profile,
    Recipient,
    Release,
    assess,
)
from ..exchange.bridge import Measure, MeasurementProgress, MeasurementStatus
from ..exchange.contracts import BASES, fingerprint, identifier, one_of, symbol, text, timestamp
from ..resources import Ledger
from ..sessions import Case, Cohort, Host
from .contracts import Context, Demo, Document, Outcome

_PAGE = 12
_FRESH = 300


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class Submission:
    """One locally curated draft. The original catalog grants are checked on submission."""

    catalog: Catalog
    contribution: Contribution


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class Verification:
    """One host-authorized v1 comparison with a durable, stable trial identity."""

    root: str
    recipient: Recipient
    host: Host
    trial_id: str
    panel: Cohort
    basis: str
    measure: Measure
    ledger: Ledger
    valid_until: int
    permitted: Callable[[], bool] | None = None

    def __post_init__(self) -> None:
        fingerprint(self.root)
        symbol(self.trial_id)
        one_of(self.basis, BASES)
        timestamp(self.valid_until)
        if self.permitted is not None and not callable(self.permitted):
            raise ValueError("Provide a callable permission check.")
        if not self.recipient.path or not callable(self.measure):
            raise ValueError("Bind a durable recipient journal and a local measurement function.")

    @property
    def evaluations(self) -> int:
        return 2 * len(self.panel.cases)


@dataclass(frozen=True, slots=True)
class _Snapshot:
    identity: Identity
    checked: int
    items: tuple[Release, ...]
    partial: bool
    changes: tuple[Document, ...]
    verification: str
    publication: str
    failed: bool = False
    progress: MeasurementProgress | None = None

    def stale(self, now: int) -> bool:
        return self.failed or not self.checked <= now < self.checked + _FRESH


def _finding(release: Release, profile: Profile | None, now: int, *, stale: bool) -> Document:
    package = release.package
    score = assess(release, profile, now=now) if profile else None
    if score and score.decision == "trial" and stale:
        score = replace(score, decision="hold", reasons=(*score.reasons, "stale_snapshot"))
    study = package.evidence
    return dict(
        root=release.root,
        title=package.title,
        summary=package.summary,
        limitations=package.limitations,
        publisher=release.publisher,
        method=package.method,
        version=package.version,
        terms=package.terms,
        state="expired" if now >= package.expires_at else release.state,
        expires_at=package.expires_at,
        metric=package.workload.metric,
        direction=package.workload.direction,
        definition=package.workload.definition,
        measured_at=study.measured_at,
        reported_cost=study.cost,
        uncertainty=study.uncertainty,
        assessment=dict(
            lower=score.lower,
            upper=score.upper,
            conservative_net=score.conservative_net,
            break_even_uses=score.break_even_uses,
            internal_reports=score.internal_reports,
            external_reports=score.external_reports,
        )
        if score
        else None,
        unit=package.workload.unit,
        baseline=package.workload.baseline,
        gain=study.gain,
        groups=study.groups,
        basis=study.basis,
        breaches=study.breaches,
        failures=study.failures,
        decision=score.decision if score else "unassessed",
        reasons=list(score.reasons) if score else [],
        reports=[
            dict(
                actor=r.actor,
                internal=r.organization == release.organization,
                gain=r.evidence.gain,
                measured_at=r.evidence.measured_at,
                uncertainty=r.evidence.uncertainty,
                groups=r.evidence.groups,
                basis=r.evidence.basis,
                failures=r.evidence.failures,
                breaches=r.evidence.breaches,
                expires_at=r.expires_at,
            )
            for r in release.replications
        ],
        retracted=release.retracted,
    )


def _changes(
    client: Client, old: _Snapshot | None, items: tuple[Release, ...]
) -> tuple[Document, ...]:
    """Compare bounded snapshots. Page eviction alone is never a withdrawal."""
    if not old:
        return ()
    current = {item.root: item for item in items}
    changes = []
    for before in old.items:
        after = current.get(before.root)
        if after is None:
            try:
                after = client.get(before.root)
            except ExchangeError as error:
                if error.status != 410:
                    raise
                state = "expired" if time.time() >= before.package.expires_at else "withdrawn"
            else:
                if after.state != "superseded":
                    continue
                state = after.state
        elif after == before:
            continue
        else:
            state = "report retracted" if after.retracted > before.retracted else "evidence changed"
        changes.append(dict(title=before.package.title, root=before.root, state=state))
    return tuple(changes)


class _ReviewClient(Client):
    """Observe the exact release checked by Recipient.review, without a second fetch."""

    latest: Release | None = None

    def get(self, root: str) -> Release:
        self.latest = super().get(root)
        return self.latest


class _GrantEnded(PermissionError):
    """A local trial lost its dispatch authority during a host operation."""

    def __init__(self, state: str) -> None:
        self.state = state
        super().__init__("The local trial permission ended.")


class _IdentityChanged(PermissionError):
    """The last observation belongs to an identity we can no longer verify."""


def _active(stop: Event) -> None:
    if stop.is_set():
        raise PermissionError("The network connection ended.")


def _draft_receipt(client: Client, root: str) -> str | None:
    """Only query a known or explicitly authorized digest. Never retry a retired body."""
    try:
        return client.get(root).state
    except ExchangeError as error:
        if error.status == 410:
            return "retired"
        if error.status == 404:
            return None
        raise


def _review(
    client: _ReviewClient,
    trial: Verification,
    profile: Profile,
    release: Release,
    permitted: Callable[[], None],
) -> Assessment | str:
    """A completed comparison may have lost its grant or publication."""
    try:
        permitted()
        result = trial.recipient.review(client, trial.host, profile, trial_id=trial.trial_id)
        permitted()
    except _GrantEnded as denied:
        return denied.state
    except ExchangeError as error:
        if error.status != 410:
            raise
        return "expired" if time.time() >= release.package.expires_at else "withdrawn"
    except PermissionError:
        if not client.latest or client.latest.state != "superseded":
            raise
        return "superseded"
    return result


def _report(
    ctx: Context,
    profile: Profile,
    root: str,
    observed: Evidence,
    usage: Document,
    result: Assessment | str,
    counters: Document | None,
) -> Outcome:
    evidence: Document = {"package": root, "study": observed.to_dict(), "measurement": counters}
    measurement = (
        f"Measured a signed gain of {observed.gain:+.4g} {profile.workload.unit}."
        if observed.groups
        else "No complete pair established a gain."
    )
    if isinstance(result, str):
        detail = f"The publication or trial grant was {result} before final review."
        decision = "hold"
        evidence.update(reasons=[result])
    else:
        detail = measurement
        decision = result.decision
        evidence.update(
            reasons=list(result.reasons),
            lower=result.lower,
            upper=result.upper,
            external_reports=result.external_reports,
            internal_reports=result.internal_reports,
        )
    qualifies = decision == "eligible"
    title = "Eligible for separate local review" if qualifies else "Keep the current method"
    limitation = (
        "The host prepaid this comparison. Projected value remains conditional."
        if counters is not None
        else "A previous measurement was reused. No new calls or charges were recorded."
    )
    next_step = (
        "Review the local evidence before granting advice."
        if qualifies
        else "Check the blocking conditions and refresh before requesting further work."
    )
    ctx.emit(
        "finding",
        title,
        detail,
        disposition=decision,
        source="Recipient.review",
        evidence=evidence,
        usage=usage,
        limitation=limitation,
        next_step=next_step,
    )
    return Outcome(
        title=title,
        summary=detail,
        decision=decision,
        limitation=limitation,
        next_step=next_step,
        usage=usage,
        evidence=evidence,
        source="Recipient.review",
        baseline=profile.workload.baseline,
        observed=measurement,
        verified=decision,
        approved="No advice grant",
        active="No deployment",
    )


def _measurement(ctx: Context, status: MeasurementStatus, invoice: Document) -> None:
    """Report actual admissions and returns separately from the prepaid charge."""
    if status.stage == "stopped":
        title = "Measurement stopped"
    elif status.stage == "settled":
        title = "Measurements settled without a confirmed trial"
    else:
        title = "Local comparison prepaid" if not status.entered else "Local comparison in progress"
    ctx.emit(
        "stage",
        title,
        f"{status.prepaid_evaluations} prepaid. {status.returned} returned, "
        f"{status.failed} failed and {status.suppressed} were suppressed. "
        "These counts do not establish eligibility.",
        evidence={"measurement": status.to_dict()},
        usage=invoice,
        source="Recipient.trial · MeasurementProgress",
        disposition=status.stage,
    )


class Network:
    """One explicitly enabled, pinned connection per local Observatory.

    A credential callback is resolved once per user operation. No bearer key
    is retained by this adapter. Incoming data can never authorize execution.
    """

    def __init__(
        self,
        *,
        instance: str,
        origin: str,
        destination: str,
        family: str,
        actor: str | None = None,
        credential: Callable[[], str] | None = None,
        profile: Profile | None = None,
        publication: Submission | None = None,
        verification: Verification | None = None,
    ) -> None:
        self._instance = text(instance, 96)
        self._family = symbol(family)
        if not destination:
            raise ValueError("Pin an Exchange destination.")
        Client(origin, destination=destination)  # Validate the transport without network traffic.
        self._origin, self._destination = origin, destination
        if actor is not None:
            identifier(actor)
        if (actor is None) != (credential is None) or (
            credential is not None and not callable(credential)
        ):
            raise ValueError("Supply a credential callback together with its expected actor.")
        if actor is None and destination.startswith("exchange.private."):
            raise ValueError("Private connections need a registered actor.")
        if profile and profile.workload.family != family:
            raise ValueError("The approved family must match the local profile.")
        if verification and (
            profile is None
            or verification.basis not in profile.bases
            or len(verification.panel.cases) < profile.min_groups
        ):
            raise ValueError("A registered trial requires a compatible profile and panel.")
        if publication:
            package = publication.contribution.package
            if not actor or package.destination != destination or package.workload.family != family:
                raise ValueError("Bind the reviewed draft to its actor, family and destination.")
        self._actor, self._credential = actor, credential
        self._profile, self._trial, self._draft = profile, verification, publication
        self._lock = Lock()
        self._closed = False
        self._stop: Event | None = None
        self._snapshot: _Snapshot | None = None

    def _disconnect(self, *, closing: bool = False) -> None:
        with self._lock:
            if self._stop is not None:
                self._stop.set()
            self._snapshot = None
            self._closed |= closing

    def close(self) -> None:
        """Stop future dispatches. An in-flight request or host callback may finish."""
        self._disconnect(closing=True)

    @contextmanager
    def _operation(
        self, *, connect: bool = False, expected: _Snapshot | None = None
    ) -> Iterator[tuple[Event, _Snapshot | None]]:
        # Suppress overlapping writes without locking across I/O or host code.
        with self._lock:
            previous = self._snapshot
            if expected is not None and previous is not expected:
                raise PermissionError("The reviewed network snapshot changed.")
            if self._closed or self._stop is not None:
                raise PermissionError("The network adapter is busy or closed.")
            if connect != (previous is None):
                raise PermissionError("Connect once before using this registry.")
            stop = self._stop = Event()
        try:
            yield stop, previous
        except Exception as error:
            # Clear inaccessible observations. On transient failure mark the
            # snapshot stale. Keep registry text, callback errors and keys out.
            if isinstance(error, _IdentityChanged) or (
                isinstance(error, ExchangeError) and error.status in (401, 403, 409)
            ):
                self._disconnect()
            else:
                with self._lock:
                    if self._snapshot:
                        status = (
                            error.state
                            if isinstance(error, _GrantEnded)
                            else self._snapshot.verification
                        )
                        self._snapshot = replace(self._snapshot, failed=True, verification=status)
            raise PermissionError(
                "The network operation could not be confirmed. Check local grants and refresh."
            ) from None
        finally:
            with self._lock:
                self._stop = None

    def _client(
        self, stop: Event, draft: Submission | None = None
    ) -> tuple[_ReviewClient, Identity]:
        _active(stop)
        token = None
        if self._credential is not None:
            try:
                token = self._credential()
                if (
                    type(token) is not str
                    or not token
                    or not token.isascii()
                    or not token.isprintable()
                ):
                    raise ValueError("Invalid network credential.")
            except Exception:
                # Removing the host credential ends access to the previous
                # private snapshot just as a registry refusal does.
                raise _IdentityChanged("Missing network credential.") from None

        def guard() -> None:
            _active(stop)
            if draft:
                # The client's nested identity lookup can take time. Recheck
                # current grants again at the actual transport boundary.
                draft.catalog.shared(
                    draft.contribution.roots,
                    destination=self._destination,
                    require_independent=True,
                )
                _active(stop)

        client = _ReviewClient(
            self._origin,
            destination=self._destination,
            token=token,
            before_request=guard,
        )
        identity = client.identity()
        if (
            identity.registry.sample
            or (identity.member.actor if identity.member else None) != self._actor
        ):
            raise _IdentityChanged(
                "The connected instance differs from the configured application."
            )
        return client, identity

    def _commit(self, stop: Event, snapshot: _Snapshot) -> None:
        with self._lock:
            _active(stop)
            self._snapshot = snapshot

    def _refresh(self, stop: Event, old: _Snapshot | None) -> None:
        client, identity = self._client(stop)
        page = client.evidence(self._family, limit=_PAGE)
        items = page.items
        draft = (
            self._draft.contribution.package.root(self._actor)
            if self._draft and self._actor
            else None
        )
        if (
            self._trial
            and page.before is not None
            and self._trial.root != draft
            and all(r.root != self._trial.root for r in items)
        ):
            # The authorized public pin should not become unusable when
            # unrelated findings displace it from the family page.
            try:
                pin = client.get(self._trial.root)
            except ExchangeError as error:
                if error.status not in (404, 410):
                    raise
            else:
                if pin.state == "published" and pin.package.workload.family == self._family:
                    items += (pin,)
        changes = _changes(client, old, items)
        verification = publication = "available"
        if self._trial:
            # Read only on an explicit operation. A retry after process restart
            # must expose a spent reservation, even when no result was recorded.
            trial = self._trial
            assert self._profile is not None
            previous = trial.recipient.history().get(trial.trial_id)
            if previous:
                expected = trial.recipient.trial_request_root(
                    trial.root, trial.host, self._profile, panel=trial.panel, basis=trial.basis
                )
                if previous["request"] != expected:
                    verification = "conflict"
                elif previous["revoked"]:
                    verification = "revoked"
                else:
                    verification = "complete" if previous["result"] else "reserved"
        if draft and identity.member and identity.member.role == "contributor":
            if any(r.root == draft for r in items):
                publication = "published"
            elif old and old.publication != "available":
                publication = _draft_receipt(client, draft) or "retired"
            else:
                # Recover pending submissions without sending a new draft's
                # name, digest or body. Only the existing family is queried.
                mine = client.browse(view="mine", family=self._family, limit=48)
                publication = next((r.state for r in mine.items if r.root == draft), "available")
        if client.identity() != identity:
            raise _IdentityChanged("The registry identity changed during refresh.")
        self._commit(
            stop,
            _Snapshot(
                identity,
                int(time.time()),
                items,
                page.before is not None,
                changes,
                verification,
                publication,
            ),
        )

    def _publication(self, snapshot: _Snapshot | None, now: int) -> Document | None:
        if not self._draft or not self._actor or not snapshot:
            return None
        package = self._draft.contribution.package
        member = snapshot.identity.member
        state = snapshot.publication
        if now >= package.expires_at:
            state = "expired"
        elif not member or member.role != "contributor":
            state = "unauthorized"
        elif snapshot.stale(now):
            state = "stale"
        return dict(
            root=package.root(self._actor),
            state=state,
            title=package.title,
            summary=package.summary,
            terms=package.terms,
            package=package.to_dict(),
        )

    def _verification(self, snapshot: _Snapshot | None, now: int) -> Document | None:
        trial, profile = self._trial, self._profile
        if not trial or not profile or not snapshot:
            return None
        state = snapshot.verification
        if state in ("available", "complete"):
            current = next((r for r in snapshot.items if r.root == trial.root), None)
            if trial.valid_until <= now:
                state = "expired"
            elif snapshot.stale(now):
                state = "stale"
            elif not current or assess(current, profile, now=now).decision != "trial":
                state = "hold"
            elif state == "available" and (
                trial.ledger.remaining_evaluations < trial.evaluations
                or (
                    trial.ledger.remaining_cost_usd is not None
                    and trial.ledger.remaining_cost_usd < profile.trial_cost
                )
            ):
                state = "budget"
        return dict(
            root=trial.root,
            evaluations=trial.evaluations,
            cost_usd=profile.trial_cost,
            valid_until=trial.valid_until,
            state=state,
            measurement=snapshot.progress.cached().to_dict() if snapshot.progress else None,
        )

    def view(self) -> Document:
        """Read an in-memory snapshot. Never fetch, measure, publish or renew authority."""
        with self._lock:
            snapshot, busy = self._snapshot, self._stop is not None
        now = int(time.time())
        member = snapshot.identity.member if snapshot else None
        return dict(
            configured=True,
            instance=self._instance,
            destination=self._destination,
            family=self._family,
            profile=self._profile is not None,
            connected=snapshot is not None,
            busy=busy,
            registry=snapshot.identity.registry.name if snapshot else "",
            actor=self._actor or "",
            role=member.role if member else "",
            updated_at=snapshot.checked if snapshot else None,
            stale=snapshot.stale(now) if snapshot else False,
            partial=snapshot.partial if snapshot else False,
            changes=[dict(item) for item in snapshot.changes] if snapshot else [],
            findings=[
                _finding(r, self._profile, now, stale=snapshot.stale(now)) for r in snapshot.items
            ]
            if snapshot
            else [],
            publication=self._publication(snapshot, now),
            verification=self._verification(snapshot, now),
        )

    def update(self, payload: Mapping[str, Any]) -> Document:
        """Only explicit commands access a registry. Publishing requires a separate grant."""
        action = payload.get("action")
        if action == "disconnect" and len(payload) == 1:
            self._disconnect()
        elif action in ("connect", "refresh") and len(payload) == 1:
            with self._operation(connect=action == "connect") as (stop, old):
                self._refresh(stop, old)
        elif action == "publish" and set(payload) == {"action", "root", "disclose"}:
            if payload["disclose"] is not True:
                raise PermissionError("Explicitly authorize disclosure of this exact package.")
            with self._operation() as (stop, old):
                draft = self._publication(old, int(time.time()))
                if (
                    not old
                    or not self._draft
                    or not draft
                    or draft["root"] != payload["root"]
                    or draft["state"] != "available"
                ):
                    raise PermissionError("No matching publication grant.")
                client, identity = self._client(stop, self._draft)
                if identity != old.identity:
                    raise _IdentityChanged("The publisher changed.")
                # A restart may have lost the receipt, including after a
                # curator retired a draft. Never resend an observed body.
                state = _draft_receipt(client, draft["root"])
                if state is None:
                    receipt = self._draft.contribution.submit(
                        self._draft.catalog, client, disclose=True
                    )
                    if receipt.root != draft["root"]:
                        raise _IdentityChanged("The submitted finding changed.")
                    state = receipt.state
                self._commit(stop, replace(old, publication=state))
        else:
            raise ValueError("Unknown network action or unexpected fields.")
        return self.view()

    def _approved(
        self, payload: Mapping[str, Any], old: _Snapshot | None
    ) -> tuple[Verification, Profile]:
        possible = self._verification(old, int(time.time()))
        if (
            not self._trial
            or not self._profile
            or not possible
            or possible["state"] != "available"
            or dict(payload) != {"action": "verify", "root": self._trial.root}
        ):
            raise PermissionError("A current matching host-authorized trial is required.")
        return self._trial, self._profile

    def plan(self, payload: Mapping[str, Any]) -> Demo:
        """Preview the sole registered trial without touching the registry or the host."""
        with self._lock:
            snapshot = self._snapshot
        if snapshot is None:
            raise PermissionError("Connect to the pinned registry first.")
        trial, profile = self._approved(payload, snapshot)
        request = {"action": "verify", "root": trial.root}
        return Demo(
            key="network-verification",
            title="Verify a shared finding locally",
            summary="Run a single host-approved comparison on a fresh local panel.",
            objective=f"Check {profile.workload.metric} against {profile.workload.baseline}.",
            capability="Network",
            method=f"Exchange Recipient trial for {trial.root} with a fresh registry check.",
            constraints=("No publication", "No deployment", "One prepaid trial"),
            limits={"evaluations": trial.evaluations, "prepaid_usd": profile.trial_cost},
            workload=f"Registered {trial.basis} panel",
            run=lambda ctx: self._run(request, ctx, snapshot),
        )

    def run(self, payload: Mapping[str, Any], ctx: Context) -> Outcome:
        """Recheck authority, measure locally once and review eligibility without approval."""
        return self.plan(payload).run(ctx)

    def _run(self, payload: Mapping[str, Any], ctx: Context, old: _Snapshot) -> Outcome:
        ctx.checkpoint()
        with self._operation(expected=old) as (stop, _):
            trial, profile = self._approved(payload, old)
            release = next(r for r in old.items if r.root == trial.root)
            deadline = min(
                trial.valid_until,
                release.package.expires_at,
                *(r.expires_at for r in release.replications if r.expires_at is not None),
            )

            def locally_permitted() -> None:
                _active(stop)
                if trial.permitted is not None:
                    try:
                        allowed = trial.permitted()
                    except Exception:
                        raise _GrantEnded("revoked") from None
                    if allowed is not True:
                        raise _GrantEnded("revoked")
                if time.time() >= deadline:
                    raise _GrantEnded("expired")
                _active(stop)

            locally_permitted()
            client, identity = self._client(stop)
            if identity != old.identity:
                raise _IdentityChanged("The connected instance changed.")
            ctx.emit(
                "plan",
                "Recheck the published finding",
                "The registry receives a package lookup. The host retains its cases and scores.",
                source="Recipient.trial",
                evidence={"package": trial.root},
            )
            progress = MeasurementProgress()
            reserved = replace(old, verification="reserved", progress=progress)
            stride = (trial.evaluations + 3) // 4
            invoice = {"evaluations": trial.evaluations, "prepaid_usd": profile.trial_cost}

            def checkpoint(phase: str) -> None:
                if phase == "measure":
                    status = progress.cached()
                    if status.entered == 0:
                        self._commit(stop, reserved)
                    if status.entered % stride == 0:
                        _measurement(ctx, status, invoice)
                ctx.checkpoint()
                locally_permitted()
                if phase == "reserve":
                    # A new report can change a comparison without changing
                    # its package digest. Never charge against an older review.
                    if client.get(trial.root) != release or old.stale(int(time.time())):
                        raise PermissionError("The reviewed evidence changed or expired.")
                    locally_permitted()

            def measure(config: Mapping[str, Any], case: Case) -> Observation:
                _active(stop)
                try:
                    return trial.measure(config, case)
                finally:
                    # The last arm has no following dispatch at which the
                    # host's permission could otherwise be checked.
                    locally_permitted()

            try:
                observed = trial.recipient.trial(
                    client,
                    trial.root,
                    trial.host,
                    profile,
                    trial_id=trial.trial_id,
                    basis=trial.basis,
                    panel=trial.panel,
                    measure=measure,
                    ledger=trial.ledger,
                    valid_until=deadline,
                    checkpoint=checkpoint,
                    progress=progress,
                )
            except BaseException:
                # A committed reservation can fail before the first callback or
                # after the loop settled. Never restore a disconnected snapshot.
                status = progress.cached()
                if status.stage in ("stopped", "settled"):
                    with self._lock:
                        if not stop.is_set():
                            self._snapshot = reserved
                    # Keep the original denial even if the observer is unavailable.
                    with suppress(Exception):
                        _measurement(ctx, status, invoice)
                raise
            status = progress.cached()
            replayed = status.stage == "waiting"
            counters = None if replayed else status.to_dict()
            usage = {"evaluations": 0, "prepaid_usd": 0.0} if replayed else invoice
            finished = replace(
                old, verification="complete", progress=None if replayed else progress
            )
            self._commit(stop, finished)
            ctx.emit(
                "experiment",
                "Local evidence recorded",
                f"{observed.groups} complete pairs and {observed.failures} incomplete pairs.",
                evidence={
                    "package": trial.root,
                    "study": observed.to_dict(),
                    "replayed": replayed,
                    "measurement": counters,
                },
                usage=usage,
                source="Recipient.trial",
                sample=dict(
                    metric="Signed gain",
                    label="Local comparison",
                    value=observed.gain,
                    direction="max",
                    phase="qualification",
                    unit=profile.workload.unit,
                )
                if observed.groups
                else None,
            )
            result = _review(client, trial, profile, release, locally_permitted)
            _active(stop)
            if isinstance(result, str):
                # Keep paid study evidence, retire obsolete releases and
                # withhold eligibility until an explicit fresh review.
                removed = (
                    result in ("withdrawn", "superseded")
                    or time.time() >= release.package.expires_at
                )
                snapshot = replace(
                    finished,
                    failed=True,
                    verification=result if result in ("revoked", "expired") else "hold",
                    items=tuple(r for r in old.items if r.root != trial.root)
                    if removed
                    else old.items,
                    changes=(dict(title=release.package.title, root=trial.root, state=result),)
                    if removed
                    else old.changes,
                )
            else:
                latest = client.latest
                if not latest or latest.root != trial.root:
                    raise PermissionError("Missing review receipt.")
                # Include reports added during measurement without fetching
                # a different release after completing the native review.
                items = tuple(latest if r.root == trial.root else r for r in old.items)
                review_state = "complete" if result.decision == "eligible" else "hold"
                snapshot = replace(
                    finished,
                    items=items,
                    changes=_changes(client, old, items) if latest != release else old.changes,
                    verification="revoked" if "revoked" in result.reasons else review_state,
                )
            self._commit(stop, snapshot)
            return _report(ctx, profile, trial.root, observed, usage, result, counters)


def from_environment() -> Network:
    """Trusted startup factory for inspection only. Resolve keys on explicit connect."""
    try:
        origin = os.environ["LIBRSI_EXCHANGE_ORIGIN"]
        destination = os.environ["LIBRSI_EXCHANGE_DESTINATION"]
        family = os.environ["LIBRSI_EXCHANGE_FAMILY"]
    except KeyError:
        raise ValueError(
            "Set LIBRSI_EXCHANGE_ORIGIN, LIBRSI_EXCHANGE_DESTINATION and LIBRSI_EXCHANGE_FAMILY."
        ) from None
    actor = os.environ.get("LIBRSI_EXCHANGE_ACTOR")
    key = os.environ.get("LIBRSI_EXCHANGE_KEY_FILE")
    credential = None
    if key:
        path = Path(key).expanduser().absolute()

        def read_key() -> str:
            with path.open(encoding="ascii") as source:
                return source.read(256).strip()

        credential = read_key
    return Network(
        instance=os.environ.get("LIBRSI_EXCHANGE_INSTANCE", actor or "Public reader"),
        origin=origin,
        destination=destination,
        family=family,
        actor=actor,
        credential=credential,
    )
