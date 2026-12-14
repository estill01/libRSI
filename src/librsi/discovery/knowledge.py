"""Scoped, retractable hypotheses over existing native discovery observations."""

from __future__ import annotations

import json
import math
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
from ._principles import Finding, Principle, Template, infer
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


class Catalog(Journal):
    """Keep development findings shareable and independent validation evidence private."""

    def __init__(
        self,
        path: str | Path = ":memory:",
        *,
        profile: str,
        clock: Callable[[], float] = time.time,
        owners: Sequence[Catalog] = (),
    ) -> None:
        super().__init__(path, profile=profile, clock=clock)
        self._owners = {o.profile: o for o in owners}

    def retain(self, finding: Finding) -> str:
        """Preserve a native historical observation and its existing identity."""
        row = finding.discovery
        if row.context != self.profile:
            raise PermissionError("foreign profile must use a current share")
        with self._db(write=True) as db:
            if not finding.ids.isdisjoint(self._claimed(db)):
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

    def _readable(
        self,
        *,
        historical: bool = False,
        sharing: tuple[str, str] | None = None,
        retiring: str | None = None,
    ) -> dict[str, Finding]:
        """Resolve grants first, then propagate exclusions through explicit ancestry.

        Release the local transaction before reading a trusted issuer. A share
        grants use to its named recipient only. A profile cannot pass imported
        content on to a third party by wrapping it in a new local observation.
        """
        with self._db() as db:
            entries = {k: Finding.from_dict(v) for k, v in self._rows(db, "catalog").items()}
            imports = self._rows(db, "imports")
            withdrawn = set(self._rows(db, "withdrawals"))
            if retiring is not None:
                withdrawn.add(retiring)
            revoked = self._rows(db, "revocations") if sharing else {}
        now = self._now()
        invalid: set[str] = set()
        if not historical:
            invalid.update(
                k
                for k, row in entries.items()
                if k in withdrawn or row.expires_at is not None and now >= row.expires_at
            )
        if sharing:
            key, destination = sharing
            if key not in entries or entries[key].expires_at is None:
                return {}
            expiry = entries[key].expires_at
            assert expiry is not None
            invalid.update(
                k
                for k, row in entries.items()
                if destination not in row.discovery.share_with
                or row.expires_at is None
                or row.expires_at < expiry
                or digest([k, destination]) in revoked
            )

        blocked = set()
        for name, ref in imports.items():
            owner = self._owners.get(ref["source"])
            if not sharing and owner is not None and name not in withdrawn:
                try:
                    shared = owner._shared(name, self.profile)
                except PermissionError:
                    pass
                else:
                    if digest(shared.to_dict()) != ref["finding"]:
                        raise ValueError("imported observation changed")
                    if shared.expires_at is not None and now < shared.expires_at:
                        entries[name] = shared
                        continue
            # Even an unavailable issuer leaves identity fingerprints. Match
            # both its native root and declared aliases across restarts.
            blocked.add(digest(name))
            blocked.update(ref["fingerprints"])

        links: dict[str, list[str]] = defaultdict(list)
        for key, row in entries.items():
            for ref_id in row.parents:
                links[digest(ref_id)].append(key)
        for root in invalid:
            blocked.update((digest(root), digest(entries[root].discovery.run_id)))
        while blocked:
            for child in links.pop(blocked.pop(), ()):
                if child not in invalid:
                    invalid.add(child)
                    blocked.update((digest(child), digest(entries[child].discovery.run_id)))
        return {k: row for k, row in entries.items() if k not in invalid}

    def history(self, *, historical: bool = False) -> tuple[Finding, ...]:
        """Retain local history. Missing or revoked owner access also hides derivatives."""
        return tuple(self._readable(historical=historical).values())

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
        allowed = set(labels(alternatives))
        before = context(features)
        observed: dict[str, Discovery] = {}
        veto: set[str] = set()
        for finding in self.history():
            row = finding.discovery
            method = row.procedure.get("method")
            if (
                method in allowed
                and row.family == family
                and subset(row.features, before)
                and subset(row.dependencies, dependencies)
                and finding.status in ("observed", "failed")
            ):
                if finding.status == "failed" or row.gain is not None and row.gain <= 0:
                    # A still-current contrary finding cannot be erased by
                    # the order of two profile journals. Supersede the old
                    # evidence explicitly after fresh qualification.
                    veto.add(method)
                elif row.promising and (method not in observed or row.context == self.profile):
                    observed[method] = row
        return tuple(
            sorted(
                (k for k in observed if k not in veto),
                key=lambda k: (-(observed[k].gain or 0), observed[k].cost or 0, k),
            )
        )

    def withdraw(self, root: str, *, reason: str, superseded_by: str | None = None) -> None:
        """Record a permanent retraction, optionally citing an independent successor."""
        event = dict(reason=label(reason), superseded_by=superseded_by)
        # Check live issuer permissions outside the write transaction. A
        # descendant losing its only support cannot replace its own ancestor.
        eligible = superseded_by is None or superseded_by in self._readable(retiring=root)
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
        stale = tuple(
            r.root
            for r in self.history()
            if name in r.discovery.dependencies and r.discovery.dependencies[name] != version
        )
        with self._db(write=True) as db:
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

    def _shared(self, root: str, destination: str) -> Finding:
        item = self._readable(sharing=(root, destination)).get(root)
        if item is None:
            raise PermissionError("absent, expired or revoked discovery share")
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
        return item

    def export(self, roots: Sequence[str], *, destination: str) -> str:
        selected = [self._shared(root, label(destination)).to_dict() for root in labels(roots)]
        if not selected:
            raise ValueError("empty manifest")
        return canonical_json(
            dict(schema=_MANIFEST, source=self.profile, destination=destination, records=selected)
        )

    def import_bundle(self, text: str, *, owner: Catalog, expected_digest: str) -> tuple[str, ...]:
        """Verify both an out-of-band commitment and a current grant from the trusted issuer."""
        if digest(text) != expected_digest:
            raise ValueError("archive digest mismatch")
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
                if not item.ids.isdisjoint(prior):
                    raise ValueError("protected observation cannot be imported")
                if item.expires_at is None or self._now() >= item.expires_at:
                    raise PermissionError("expired share")
                self._append(
                    db,
                    "imports",
                    item.root,
                    dict(
                        source=owner.profile,
                        finding=digest(item.to_dict()),
                        fingerprints=sorted(digest(k) for k in item.ids),
                    ),
                )
        self._owners[owner.profile] = owner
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
        """Measure a recipient on a matched panel against direct search and simple reuse."""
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
            if (
                not self._claimed(db).isdisjoint(identities)
                or not identities.isdisjoint(
                    (template.root, template.principle.root, *template.principle.source_ids)
                )
                or not self._sources(db).isdisjoint(digest(k) for k in identities)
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

        def measure(index: int, arm: str, account: Ledger) -> float:
            value, checks = evaluate(
                panel[index], candidate if arm == "candidate" else arm, account
            )
            if any(checks.get(k) is not True for k in template.minimum_tests):
                raise ValueError("missing or failed required checks")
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
        )
        if not self._valid(template, family, conditions, dependencies):
            report.update(
                status="restricted", reason="withdrawn_during_assessment", qualified=False
            )
        with self._db(write=True) as db:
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
