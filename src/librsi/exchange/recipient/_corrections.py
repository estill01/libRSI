"""Recognize changes to previously approved reports during a separate recipient screen."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ...identity import digest
from ...resources import BudgetExceeded
from ..contracts import Release, Row
from ..portable import Publication
from ..registry import ExchangeError, Identity, Source
from .choices import Candidate, Decision


@dataclass(frozen=True, slots=True)
class Approval:
    """One approval and the last replay failure followed by a successful bind."""

    root: str
    release: str
    expires_at: int
    after: str | None


def latest(approvals: dict[str, Row], renewals: dict[str, Row]) -> dict[str, Approval]:
    """Use journal insertion order, including when the clock has not advanced."""
    after = {item["trial"]: key for key, item in renewals.items()}
    return {
        a["trial"]: Approval(key, a["release"], a["expires_at"], after.get(a["trial"]))
        for key, a in approvals.items()
    }


def published(source: Source, candidate: Candidate, release: Release, now: int) -> bool:
    lookup = getattr(source, "knowledge", None)
    if lookup is None:
        return False
    publication = lookup(candidate.package, expected_root=candidate.expected_root)
    return bool(
        isinstance(publication, Publication)
        and publication.matches(release, candidate.expected_root)
        and publication.submitted_at <= now
    )


@dataclass(frozen=True, slots=True)
class Snapshot:
    """A confirmed retirement or one publication and any checked portable pin."""

    release: str | None
    published_pin: str | None = None
    rejected_pin: str | None = None
    registered_candidate: str | None = None
    status: int | None = None

    def change(self, prior: Decision, requires_publication: bool | None) -> str | None:
        if self.release is None:
            return "release_retired"
        choice = prior.chosen
        if self.release != choice.release:
            return "release_changed"
        # Older decisions committed to the registration mode only through
        # the candidate root. A different candidate cannot prove that mode.
        if requires_publication is None:
            requires_publication = (
                self.registered_candidate is not None
                and choice.candidate == self.registered_candidate
            )
        if requires_publication and (
            self.published_pin is not None
            and self.published_pin != choice.knowledge
            or self.rejected_pin is not None
            and self.rejected_pin == choice.knowledge
        ):
            return "publication_changed"
        return None

    def replay(self, original: Decision, approval: Approval, attempted: Decision) -> Row:
        """Keep a correction receipt without replacing the screen it contradicted."""
        proof = dict(
            decision=original.root,
            request=original.request,
            approval=approval.root,
            after=approval.after,
            release=self.release,
            published_pin=self.published_pin,
            rejected_pin=self.rejected_pin,
            status=self.status,
        )
        # The same observation can be replayed later with a different clock.
        # Only another successful lease or a new observation needs a new stop.
        key = digest(["exchange.screen-replay.v1", proof])
        return dict(id=key, attempt=attempted.root, **proof)


def _authority(source: Source, destination: str) -> Identity | None:
    try:
        who = source.identity()
        if (
            isinstance(who, Identity)
            and not who.registry.sample
            and who.registry.destination == destination
        ):
            return who
    except BudgetExceeded:
        raise
    except Exception:
        # A provider without stable identity can still supply an ordinary
        # screen. Its responses cannot invalidate another study's leases.
        pass
    return None


def _same_parent(source: Source, item: Release) -> bool:
    try:
        current = source.get(item.root)
        return isinstance(current, Release) and digest(current.to_dict()) == digest(item.to_dict())
    except BudgetExceeded:
        raise
    except Exception:
        return False


def fetch(
    source: Source,
    candidates: Sequence[Candidate],
    destination: str,
    clock: Callable[[], float],
) -> tuple[list[Release], set[str], dict[str, Snapshot]]:
    """Read only the proposed slate. Never reveal which earlier studies were approved."""
    releases = []
    publications: set[str] = set()
    updates: dict[str, Snapshot] = {}
    who = _authority(source, destination) if candidates else None
    for candidate in candidates:
        key = candidate.package
        try:
            item = source.get(key)
        except ExchangeError as error:
            if who and error.status == 410:
                updates[key] = Snapshot(None, status=410)
            continue
        except (OSError, TypeError, ValueError, sqlite3.Error):
            continue
        if not isinstance(item, Release) or item.root != key:
            continue
        releases.append(item)
        now = int(clock())
        verified = (
            who is not None
            and item.package.destination == destination
            and item.state in ("published", "superseded")
            and item.submitted_at <= now < item.package.expires_at
            and all(r.submitted_at <= now for r in item.replications)
        )
        accepted = rejected = status = None
        if candidate.registered:
            try:
                if published(source, candidate, item, now):
                    publications.add(key)
                    accepted = candidate.expected_root
            except ExchangeError as error:
                # Distinguish a disappeared or superseded graph from an
                # inaccessible package or a transient, inconsistent read.
                if verified and error.status in (404, 409) and _same_parent(source, item):
                    rejected = candidate.expected_root
                    status = error.status
            except (OSError, TypeError, ValueError, sqlite3.Error):
                pass
        if verified:
            updates[key] = Snapshot(
                digest(item.to_dict()),
                accepted,
                rejected,
                candidate.root if candidate.registered else None,
                status,
            )
    if who and _authority(source, destination) != who:
        updates.clear()
    return releases, publications, updates
