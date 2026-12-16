"""Scoped, retractable hypotheses over existing native discovery observations."""

from __future__ import annotations

import json
import math
import sqlite3
import time
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from ..identity import FrozenMap, canonical_json, digest
from ..representations.procedure import Procedure
from ..resources import Ledger
from ._comparison import compare, preflight
from ._journal import Data, Journal, Row, context, pins
from ._policy import Episode
from ._principles import Finding, Principle, Template, _components, infer
from .issuer import LiveIssuer
from .lineage import research_key, source_fingerprints
from .records import Discovery, label, labels, number, subset

__all__ = ["Catalog", "Finding", "Principle", "Template", "KINDS"]

KINDS = (
    "implementation",
    "algorithm",
    "composition",
    "failure_condition",
    "relationship",
    "optimization",
    "diagnostic",
    "cost_model",
    "principle",
)
_MANIFEST = "discovery.manifest.v1"
# Keep a bounded prefix so scans larger than the cache still benefit.
_SCREEN_ROWS = 2048
_SCREEN_BYTES = 4 * 1024 * 1024


def _manifest(source: str, destination: str, rows: Sequence[Finding]) -> str:
    if not rows:
        raise ValueError("empty manifest")
    return canonical_json(
        dict(
            schema=_MANIFEST,
            source=source,
            destination=destination,
            records=[item.to_dict() for item in rows],
        )
    )


def _eligible(
    entries: dict[str, Finding],
    invalid: set[str],
    blocked: set[str],
    *,
    sharing: bool,
) -> dict[str, Finding]:
    """Propagate the shortest grant through ancestry, including run aliases.

    A revoked or unavailable ancestor gives descendants no rights. A finite
    grant must cover the requested finding's *own* expiry. A shorter-lived
    derivative can therefore qualify even if its parent requested too long.
    Visit the most restrictive sources first. Each edge is traversed once,
    including for cycles and shared aliases.
    """
    links: dict[str, list[str]] = defaultdict(list)
    bounds: list[tuple[float, str]] = []
    for key, row in entries.items():
        limit = (row.expires_at or 0) if sharing else math.inf
        if key in invalid:
            limit = 0
        for parent in row.parents:
            # Resolve both raw host IDs and opaque commitments without
            # changing the issue-time manifest or import receipt.
            mark = research_key(parent)
            links[mark].append(key)
            if blocked and not blocked.isdisjoint(source_fingerprints(mark)):
                limit = 0
        if limit != math.inf:
            bounds.append((limit, key))

    effective: dict[str, float] = {}
    for limit, key in sorted(bounds):
        pending = [key]
        while pending:
            root = pending.pop()
            if root in effective:
                continue
            effective[root] = limit
            if links:
                pending.extend(links.pop(research_key(root), ()))
                pending.extend(links.pop(research_key(entries[root].discovery.run_id), ()))
    return {
        key: row
        for key, row in entries.items()
        if effective.get(key, math.inf) > 0
        and (not sharing or effective[key] >= (row.expires_at or 0))
    }


# An opt-in reserved procedure binding. Native catalog routes cannot establish
# independent approval of these additional owners by themselves.
_PACK_INPUTS = "librsi.pack.inputs.v1"


def _pack_mark(parents: Sequence[str]) -> str:
    return digest([_PACK_INPUTS, sorted(parents)])


def _pack_parameters(parents: Sequence[str]) -> dict[str, str]:
    return {_PACK_INPUTS: _pack_mark(parents)} if parents else {}


def _restricted(item: Finding) -> str | None:
    parameters = item.discovery.procedure.get("parameters")
    if isinstance(parameters, Mapping) and _PACK_INPUTS in parameters:
        return str(parameters[_PACK_INPUTS])
    return None


class Catalog(Journal):
    """Keep development findings shareable and independent validation evidence private."""

    def __init__(
        self,
        path: str | Path = ":memory:",
        *,
        profile: str,
        clock: Callable[[], float] = time.time,
        owners: Sequence[Catalog | LiveIssuer] = (),
    ) -> None:
        super().__init__(path, profile=profile, clock=clock)
        self._owners = {self._authority(o): o for o in owners}
        self._screen_cache: dict[str, Finding] = {}

    @staticmethod
    def _authority(owner: Catalog | LiveIssuer) -> tuple[str, str | None]:
        if isinstance(owner, LiveIssuer):
            return owner.profile, owner.grant.root
        if not isinstance(owner, Catalog):
            raise TypeError("supply a catalog or authenticated live issuer")
        return owner.profile, None

    def close(self) -> None:
        with self._lock:
            self._screen_cache.clear()
            super().close()

    def _findings(self, db: sqlite3.Connection | None, *, screening: bool) -> dict[str, Finding]:
        """Reuse private decodings only after the journal has rechecked their exact bytes.

        Event roots bind the profile, sequence, key, body and predecessor. Public
        history and exports get independent objects. Eligibility, clock checks and
        permissions from other owners are recomputed on every read.
        """
        keep: dict[str, Finding] = {}
        remaining = _SCREEN_BYTES

        def decode(key: str, body: str, root: str) -> Finding:
            nonlocal remaining
            finding = self._screen_cache.get(root) if screening else None
            if finding is None:
                finding = Finding.from_dict(json.loads(body))
                if finding.root != key or finding.discovery.context != self.profile:
                    raise ValueError("catalog entry does not match its identity or profile")
            if screening and len(keep) < _SCREEN_ROWS and remaining > 0:
                remaining -= len(body.encode())
                if remaining >= 0:
                    keep[root] = finding
            return finding

        entries = self._read_stream(db, "catalog", decode)
        if screening:
            self._screen_cache = keep
        return entries

    def retain(self, finding: Finding) -> str:
        """Preserve a native historical observation and its existing identity."""
        row = finding.discovery
        if row.context != self.profile:
            raise PermissionError("foreign profile must use a current share")
        with self._db(write=True) as db:
            if not self._claimed(db).isdisjoint(map(research_key, finding.ids)):
                raise ValueError("protected problem cannot enter shared knowledge")
            self._append(db, "catalog", finding.root, finding.to_dict())
        return finding.root

    def capture(
        self,
        *,
        kind: str,
        family: str,
        run_id: str,
        method: str,
        operations: Sequence[str],
        gain: float | None,
        cost: float,
        features: Data,
        parameters: Data | None = None,
        dependencies: Mapping[str, str] | None = None,
        lineage: Sequence[str] = (),
        uncertainty: float | None = None,
        status: str = "observed",
        failure: str | None = None,
        source: str = "development",
        share_with: Sequence[str] = (),
        expires_at: float | None = None,
        requirements: Data | None = None,
    ) -> Finding:
        if kind not in KINDS or source != "development":
            raise ValueError("unknown kind or nondevelopment evidence")
        if not operations or isinstance(operations, str):
            raise ValueError("provide an ordered sequence of operations")
        if share_with and (expires_at is None or number(expires_at) <= self._now()):
            raise ValueError("sharing requires a current finite retention limit")
        procedure = FrozenMap(
            dict(
                method=label(method),
                operations=[label(op) for op in operations],
                parameters=context(parameters or {}),
            )
        )
        finding = Finding(
            Discovery(
                context=self.profile,
                run_id=run_id,
                family=family,
                kind=kind,
                procedure=procedure,
                features=context(features),
                dependencies=pins(dependencies or {}),
                requirements=context(requirements or {}),
                cost=number(cost, positive=True),
                gain=gain,
                uncertainty=uncertainty,
                failure=failure,
                share_with=labels(share_with),
            ),
            status,
            labels(lineage),
            expires_at,
        )
        self.retain(finding)
        return finding

    def observe(self, episode: Episode, *, dependencies: Mapping[str, str]) -> Finding:
        """Consume the same idempotent projection used for policy learning."""
        status = {
            "observed": "observed",
            "failed": "failed",
            "invalid": "invalid",
        }.get(episode.status, "unresolved")
        return self.capture(
            kind="diagnostic" if episode.stage in ("diagnosis", "experiment") else "optimization",
            family=episode.family,
            run_id=episode.key,
            method=episode.choice,
            operations=(episode.stage, episode.choice),
            gain=episode.reward,
            uncertainty=episode.uncertainty,
            cost=episode.cost,
            features=episode.features,
            dependencies=dependencies,
            lineage=tuple(episode.ids | {episode.root}),
            status=status,
            failure=episode.failure,
        )

    def _snapshot(
        self,
        *,
        historical: bool = False,
        sharing: str | None = None,
        retiring: str | None = None,
        screening: bool = False,
        unavailable: set[str] | None = None,
        pack_inputs: Mapping[str, str] | None = None,
    ) -> tuple[dict[str, Finding], dict[str, Finding]]:
        """Return the source graph and eligible subset from the same snapshot.

        Release the local transaction before reading a trusted issuer. A share
        grants use to its named recipient only. A profile cannot pass imported
        content on to a third party by wrapping it in a new local observation.
        """
        with self._db() as db:
            entries = self._findings(db, screening=screening)
            imports = self._rows(db, "imports")
            withdrawn = set(self._rows(db, "withdrawals"))
            if retiring is not None:
                withdrawn.add(retiring)
            revoked = self._rows(db, "revocations") if sharing else {}
        # Check each authority once per operation, outside our own transaction.
        # Separate grants remain independent even when the issuer is the same.
        # A plain catalog cannot stand in for an imported authenticated scope.
        requested: dict[tuple[str, str | None], list[str]] = defaultdict(list)
        authorized: dict[str, Finding] = {}
        if sharing is None:
            for key, ref in imports.items():
                if key not in withdrawn:
                    requested[(ref["source"], ref.get("grant"))].append(key)
            for authority, keys in requested.items():
                owner = self._owners.get(authority)
                if owner is None:
                    if unavailable is not None:
                        unavailable.update(keys)
                    continue
                if isinstance(owner, LiveIssuer) and self._now() >= owner.grant.expires_at:
                    continue
                try:
                    current = owner.admitted(keys, destination=self.profile)
                except PermissionError:
                    if not isinstance(owner, LiveIssuer):
                        raise
                    if unavailable is not None:
                        unavailable.update(keys)
                    continue
                authorized.update((row.root, row) for row in current)

        now = self._now()
        invalid: set[str] = set()
        if not historical:
            invalid.update(
                k
                for k, row in entries.items()
                if k in withdrawn or row.expires_at is not None and now >= row.expires_at
            )
        if sharing is not None:
            invalid.update(
                k
                for k, row in entries.items()
                if sharing not in row.discovery.share_with
                or row.expires_at is None
                or digest([k, sharing]) in revoked
            )

        blocked = set()
        for name, ref in imports.items():
            shared = authorized.get(name)
            if shared is not None and now < ref.get("grant_expires_at", math.inf):
                if digest(shared.to_dict()) != ref["finding"]:
                    # An authenticated issuer can replace its catalog, but
                    # changed provenance never replaces a pinned recipient copy.
                    if "grant" not in ref:
                        raise ValueError("imported observation changed")
                elif shared.expires_at is not None and now < shared.expires_at:
                    entries[name] = shared
                    continue
            # Even an unavailable issuer leaves identity fingerprints. Match
            # both its native root and declared aliases across restarts.
            blocked.add(digest(name))
            blocked.update(ref["fingerprints"])

        if blocked:
            # A local wrapper can preserve an imported run alias even if it
            # omits an explicit parent. Do not revoke an issuer's own live
            # source just because its ID occurs in a withdrawn derivative.
            invalid.update(
                key
                for key, row in entries.items()
                if row.discovery.context == self.profile
                and not blocked.isdisjoint(source_fingerprints(research_key(row.discovery.run_id)))
            )
        # A pack-controlled finding cannot escape through a generic lookup,
        # onward manifest, publication, import or its native descendants.
        if not historical:
            allowed = pack_inputs or {}
            invalid.update(
                k
                for k, row in entries.items()
                if (mark := _restricted(row)) is not None and allowed.get(k) != mark
            )
        return entries, _eligible(entries, invalid, blocked, sharing=sharing is not None)

    def history(self, *, historical: bool = False) -> tuple[Finding, ...]:
        """Retain local history. Missing or revoked owner access also hides derivatives."""
        _, readable = self._snapshot(historical=historical)
        return tuple(readable.values())

    def principles(self, *, dependencies: Mapping[str, str]) -> tuple[Principle, ...]:
        return infer([r for r in self.history() if subset(r.discovery.dependencies, dependencies)])

    def suggest(
        self,
        *,
        family: str,
        features: Data,
        dependencies: Mapping[str, str],
        alternatives: Sequence[str],
    ) -> tuple[str, ...]:
        """Offer scoped methods for fresh testing only. Negative local results veto reuse."""
        return self.screen(
            family=family, features=features, dependencies=dependencies, alternatives=alternatives
        )[0]

    def vetoed(
        self,
        *,
        family: str,
        features: Data,
        dependencies: Mapping[str, str],
        alternatives: Sequence[str],
        comparison: Mapping[str, str] | None = None,
    ) -> frozenset[str]:
        """Return methods with current contrary evidence in this recipient's scope."""
        return self.screen(
            family=family,
            features=features,
            dependencies=dependencies,
            alternatives=alternatives,
            comparison=comparison,
        )[1]

    def screen(
        self,
        *,
        family: str,
        features: Data,
        dependencies: Mapping[str, str],
        alternatives: Sequence[str],
        comparison: Mapping[str, str] | None = None,
    ) -> tuple[tuple[str, ...], frozenset[str]]:
        """Rank recommendations and identify contradictions in one permission snapshot.

        A contribution's comparison pins narrow its scope. They may veto advice
        for that exact comparison, never promote a method by themselves.
        """
        allowed = set(labels(alternatives))
        before = context(features)
        extended = None
        if comparison:
            if comparison.keys() & before.keys():
                raise ValueError("comparison pins cannot replace task features")
            extended = {**before, **context(comparison)}
        observed: dict[str, Discovery] = {}
        veto: set[str] = set()
        _, eligible = self._snapshot(screening=True)
        for finding in eligible.values():
            row = finding.discovery
            method = row.procedure.get("method")
            if (
                method not in allowed
                or row.family != family
                or not subset(row.dependencies, dependencies)
                or finding.status not in ("observed", "failed")
            ):
                continue
            if finding.status == "failed" or row.gain is not None and row.gain <= 0:
                # Exchange profiles match JSON 1 and 1.0, keeping bool distinct.
                # Preserve the original stricter matching for ordinary suggestions.
                if extended is not None:
                    matches = all(
                        key in extended
                        and isinstance(value, bool) == isinstance(extended[key], bool)
                        and value == extended[key]
                        for key, value in row.features.items()
                    )
                else:
                    matches = subset(row.features, before)
                if matches:
                    veto.add(method)
            elif (
                row.promising
                and (method not in observed or row.context == self.profile)
                and subset(row.features, before)
            ):
                observed[method] = row
        choices = sorted(
            (k for k in observed if k not in veto),
            key=lambda k: (-(observed[k].gain or 0), observed[k].cost or 0, k),
        )
        return tuple(choices), frozenset(veto)

    def withdraw(self, root: str, *, reason: str, superseded_by: str | None = None) -> None:
        """Record a permanent retraction, optionally citing an independent successor."""
        event = dict(reason=label(reason), superseded_by=superseded_by)
        # Check live issuer permissions outside the write transaction. A
        # descendant losing its only support cannot replace its own ancestor.
        eligible = True
        if superseded_by is not None:
            _, readable = self._snapshot(retiring=root)
            eligible = superseded_by in readable
        with self._db(write=True) as db:
            withdrawn = self._rows(db, "withdrawals")
            if withdrawn.get(root) == event:
                return
            known = set(self._rows(db, "catalog")) | set(self._rows(db, "imports"))
            if root not in known or not eligible or superseded_by in withdrawn:
                raise ValueError("unknown, circular or withdrawn discovery replacement")
            self._append(db, "withdrawals", root, event)

    def change_dependency(self, name: str, version: str) -> tuple[str, ...]:
        """Retire incompatible claims permanently, even if an old version later returns."""
        label(name)
        label(version)
        entries, readable = self._snapshot()
        considered = dict(readable)
        considered.update(
            (k, row)
            for k, row in entries.items()
            if row.discovery.context == self.profile and _restricted(row) is not None
        )
        stale = tuple(
            r.root
            for r in considered.values()
            if name in r.discovery.dependencies and r.discovery.dependencies[name] != version
        )
        with self._db(write=True) as db:
            withdrawn = self._rows(db, "withdrawals")
            stale = tuple(k for k in stale if k not in withdrawn)
            for key in stale:
                self._append(
                    db,
                    "withdrawals",
                    key,
                    dict(
                        reason="dependency_changed", name=name, version=version, superseded_by=None
                    ),
                )
        return stale

    def revoke(self, root: str, *, destination: str) -> None:
        with self._db(write=True) as db:
            if root not in self._rows(db, "catalog"):
                raise PermissionError("only a discovery owner can revoke access")
            self._append(
                db,
                "revocations",
                digest([root, destination]),
                dict(root=root, destination=label(destination)),
            )

    @staticmethod
    def _curated(item: Finding) -> None:
        # Historical opaque procedures and arbitrary free text require explicit curation.
        row = item.discovery
        procedure = row.procedure
        if (
            row.description
            or row.limitations
            or row.evidence
            or row.parent is not None
            or row.kind not in KINDS
            or set(procedure) != {"method", "operations", "parameters"}
        ):
            raise PermissionError("only curated public findings can be shared")
        context(row.features)
        context(procedure["parameters"])
        label(procedure["method"])
        for op in procedure["operations"]:
            label(op)

    def _shared(
        self,
        roots: Sequence[str],
        destination: str,
        *,
        strict: bool,
        require_independent: bool = False,
        pack_inputs: Mapping[str, str] | None = None,
    ) -> dict[str, Finding]:
        entries, readable = self._snapshot(sharing=destination, pack_inputs=pack_inputs)
        selected: dict[str, Finding] = {}
        for root in roots:
            try:
                item = readable.get(root)
                if item is None:
                    raise PermissionError("absent, expired or revoked discovery share")
                self._curated(item)
            except PermissionError:
                if strict:
                    raise
            else:
                selected[root] = item
        if require_independent and len(selected) > 1:
            # An unselected intermediate may connect two otherwise disjoint
            # findings, even when its own requested grant was too long.
            groups = _components(entries.values(), include_family=False)
            if len({groups[key] for key in selected}) != len(selected):
                raise ValueError("require independent discovery findings")
        return selected

    def admitted(self, roots: Sequence[str], *, destination: str) -> tuple[Finding, ...]:
        """Return the currently curated and authorized subset in one snapshot."""
        return tuple(self._shared(labels(roots), label(destination), strict=False).values())

    def shared(
        self, roots: Sequence[str], *, destination: str, require_independent: bool = False
    ) -> tuple[Finding, ...]:
        """Require a current, curated grant for every root in one issuer snapshot.

        Return findings in canonical root order. Reject duplicates and mixed
        authorized and unauthorized batches. A later use needs a fresh check.
        With require_independent, selected roots must be in separate connected
        components of the issuer's declared lineage. A shared family is allowed.
        """
        return tuple(
            self._shared(
                labels(roots),
                label(destination),
                strict=True,
                require_independent=require_independent,
            ).values()
        )

    def export(self, roots: Sequence[str], *, destination: str) -> str:
        return _manifest(self.profile, destination, self.shared(roots, destination=destination))

    def import_bundle(
        self, text: str, *, owner: Catalog | LiveIssuer, expected_digest: str
    ) -> tuple[str, ...]:
        """Verify both an out-of-band commitment and a current grant from the trusted issuer."""
        if digest(text) != expected_digest:
            raise ValueError("archive digest mismatch")
        authority = self._authority(owner)
        scope: Row = {}
        if isinstance(owner, LiveIssuer):
            if owner.grant.destination != self.profile or self._now() >= owner.grant.expires_at:
                raise PermissionError("incorrect destination or expired grant")
            scope = dict(grant=owner.grant.root, grant_expires_at=owner.grant.expires_at)
        body = json.loads(text)
        if (
            body["destination"] != self.profile
            or body["source"] != owner.profile
            or self.profile == owner.profile
        ):
            raise PermissionError("incorrect source or destination profile")
        items = tuple(Finding.from_dict(item) for item in body["records"])
        roots = tuple(r.root for r in items)
        if text != owner.export(roots, destination=self.profile):
            raise ValueError("manifest no longer matches the issuer")
        with self._db(write=True) as db:
            prior = self._claimed(db)
            for item in items:
                if not prior.isdisjoint(map(research_key, item.ids)):
                    raise ValueError("protected observation cannot be imported")
                if item.expires_at is None or self._now() >= min(
                    item.expires_at, scope.get("grant_expires_at", math.inf)
                ):
                    raise PermissionError("expired share")
                self._append(
                    db,
                    "imports",
                    item.root,
                    dict(
                        source=owner.profile,
                        finding=digest(item.to_dict()),
                        fingerprints=sorted(digest(k) for k in item.ids),
                        **scope,
                    ),
                )
        self._owners[authority] = owner
        return roots

    def _valid(
        self, template: Template, family: str, features: Data, dependencies: Mapping[str, str]
    ) -> bool:
        hypothesis = template.principle
        return hypothesis.applies(family, features, dependencies) and hypothesis in self.principles(
            dependencies=dependencies
        )

    def replicate(
        self,
        template: Template,
        candidate: Procedure,
        *,
        family: str,
        features: Data,
        dependencies: Mapping[str, str],
        evaluation_id: str,
        cases: Sequence[str],
        evaluate: Callable[[str, str | Procedure, Ledger], tuple[float, Mapping[str, bool]]],
        ledger: Ledger,
        quotes: Mapping[str, float],
        adaptation: float,
        ancestors: Sequence[str] = (),
        price: float = 0,
        horizon: int = 1,
        minimum_gain: float = 0,
        alpha: float = 0.05,
    ) -> Row:
        """Measure a recipient on a matched panel against direct search and simple reuse.

        The panel reserves all quoted arms. Loss of source access or a host
        permission refusal stops further dispatch and invalidates the comparison.
        A completed report distinguishes the charged slots from actual callbacks.
        """
        label(evaluation_id)
        conditions = context(features)
        if not self._valid(template, family, conditions, dependencies):
            return dict(status="declined", reason="incompatible_or_withdrawn", cost=0)
        if family in template.principle.families:
            raise ValueError("replication needs an independent recipient family")
        template.verify(candidate, family)
        if set(quotes) != {"direct", "reuse", "candidate"}:
            raise ValueError("compare against both direct optimization and simple reuse")
        panel = labels(cases)
        identities = set(panel) | set(labels(ancestors))
        request = digest(
            [
                template.root,
                candidate.root,
                family,
                conditions,
                dependencies,
                panel,
                sorted(identities),
                quotes,
                adaptation,
                price,
                horizon,
                minimum_gain,
                alpha,
            ]
        )
        costs = tuple(FrozenMap(quotes) for _ in panel)
        with self._db(write=True) as db:
            exposures = self._rows(db, "recipient_panels")
            if evaluation_id in exposures:
                if request != exposures[evaluation_id]["request"]:
                    raise ValueError("conflicting recipient panel")
                result = self._rows(db, "transfers").get(evaluation_id)
                if result is None:
                    raise ValueError("unresolved recipient assessment")
                return result
            if len(set(map(research_key, panel))) != len(panel):
                raise ValueError("recipient cases need independent identities")
            ancestry = (template.root, template.principle.root, *template.principle.source_ids)
            if self._overlaps(db, identities) or not set(map(research_key, identities)).isdisjoint(
                map(research_key, ancestry)
            ):
                raise ValueError("recipient panel overlaps prior evidence or descendants")
            preflight(
                ledger,
                costs,
                adaptation,
                alpha=alpha,
                horizon=horizon,
                price=price,
                margin=minimum_gain,
            )
            attempt = len(exposures) + 1
            self._append(
                db,
                "recipient_panels",
                evaluation_id,
                dict(
                    ids=sorted(identities),
                    request=request,
                    template=template.root,
                    candidate=candidate.root,
                    family=family,
                    dependencies=pins(dependencies),
                    features=conditions,
                    maximum=math.fsum([adaptation, *(v for q in costs for v in q.values())]),
                ),
            )

        sources = frozenset(template.principle.sources)
        restriction: str | None = None
        callbacks = 0

        def require_sources() -> None:
            nonlocal restriction
            if restriction is None:
                # Check current local and issuer permissions, including ancestry.
                # No journal transaction spans a host call.
                unavailable: set[str] = set()
                try:
                    _, readable = self._snapshot(screening=True, unavailable=unavailable)
                except Exception:
                    restriction = "source_unavailable"
                    raise
                if not sources.isdisjoint(unavailable):
                    restriction = "source_unavailable"
                elif not sources.issubset(readable):
                    restriction = "withdrawn_during_assessment"
            if restriction is not None:
                # compare accounts for every quoted slot, including missing scores.
                raise PermissionError("transfer authorization ended")

        def measure(index: int, arm: str, account: Ledger) -> float:
            nonlocal callbacks, restriction
            require_sources()
            account.check()
            callbacks += 1
            try:
                value, checks = evaluate(
                    panel[index], candidate if arm == "candidate" else arm, account
                )
                if any(checks.get(k) is not True for k in template.minimum_tests):
                    raise ValueError("missing or failed required checks")
            except PermissionError:
                restriction = "permission_refused"
                raise
            require_sources()
            return value

        report = compare(
            "transfer:" + evaluation_id,
            ledger,
            costs,
            measure,
            setup=adaptation,
            prior_cost=0,
            alpha=alpha / (attempt * (attempt + 1)),
            price=price,
            horizon=horizon,
            margin=minimum_gain,
        )
        harm = any(v["net"] < 0 for v in report["effects"].values())
        report.update(
            status="supported" if report["qualified"] else "rejected" if harm else "provisional",
            family=family,
            template=template.root,
            candidate=candidate.root,
            dependencies=pins(dependencies),
            features=conditions,
            request=request,
            attempt=attempt,
            callbacks=callbacks,
            charged_evaluations=sum(len(quote) for quote in costs),
        )
        if restriction is None and not self._valid(template, family, conditions, dependencies):
            restriction = "withdrawn_during_assessment"
        if restriction is not None:
            report.update(
                status="restricted", reason=restriction, valid=False, qualified=False, effects={}
            )
        with self._db(write=True) as db:
            ledger.check()
            self._append(db, "transfers", evaluation_id, report)
        return FrozenMap(report).to_dict()

    def reconcile_transfer(self, evaluation_id: str, *, cost: float) -> None:
        """Account for an interrupted offline test without accepting a result."""
        with self._db(write=True) as db:
            intent = self._rows(db, "recipient_panels")[evaluation_id]
            if number(cost, positive=True) > intent["maximum"]:
                raise ValueError("offline bill exceeds the authorized maximum")
            self._append(
                db,
                "transfers",
                evaluation_id,
                dict(
                    **{k: v for k, v in intent.items() if k not in ("ids", "maximum")},
                    status="provisional",
                    valid=False,
                    qualified=False,
                    cost=cost,
                    interrupted=True,
                ),
            )

    def assessments(self) -> dict[str, Row]:
        """Private history in reservation order, including interrupted test maxima."""
        with self._db() as db:
            panels = self._rows(db, "recipient_panels")
            outcomes = self._rows(db, "transfers")
        return {
            key: outcomes.get(
                key,
                dict(
                    **{k: v for k, v in panel.items() if k != "ids"},
                    status="provisional",
                    qualified=False,
                    cost=None,
                    outstanding=True,
                ),
            )
            for key, panel in panels.items()
        }

    def disposition(
        self,
        template: Template,
        candidate: Procedure,
        *,
        family: str,
        features: Data,
        dependencies: Mapping[str, str],
    ) -> str:
        """Return the current exact operating scope of the frozen claim."""
        if not self._valid(template, family, features, dependencies):
            return "restricted"
        reports = self.assessments()
        for report in reversed(reports.values()):
            if report["template"] == template.root and report["family"] == family:
                if (
                    report["candidate"] != candidate.root
                    or report["features"] != features
                    or report["dependencies"] != dependencies
                ):
                    return "restricted"
                return str(report["status"])
        return "provisional"
