"""Generated catalog and governed host registration for the matching lesson."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from ..discovery import Action, Development, DiscoverySpec, Inquiry, Proposal, Snapshot
from ..discovery.diagnosis import Probe
from ..identity import digest
from ..resources import Ledger
from ..sessions import (
    Batch,
    Case,
    Cohort,
    Cohorts,
    Criterion,
    Goal,
    Host,
    Metric,
    Policy,
    Route,
    Scope,
)
from .contracts import Document, require

CASES = 12
TARGET = 0.30
QUOTE = 3
CAP = 2 * CASES * 6  # Two probes, trial, confirmation, verification and audit.
PROBES = {"aliases": "preview", "normalize": "formatting"}
_METRIC = Metric(
    "correct",
    "fraction",
    "maximize",
    "exact prices / requested prices",
    "generated invoice lines",
    "cents-v1",
    "clean invoice",
    aggregation="rate",
)


def _alternatives(view: Development) -> list[Proposal]:
    """Only matched, feasible development improvements unlock the next comparison."""
    effects = view.diagnosis.get("probes", {})
    if not set(PROBES.values()) <= effects.keys() or view.diagnosis.get("confounded"):
        return []
    return [
        Proposal({"rule": method}, Route(method))
        for method, probe in PROBES.items()
        if effects[probe]["feasible"] and effects[probe]["gain"] > 0
    ]


class Catalog:
    """The lookup receives a printed code. Only the checker knows the invoice total."""

    def __init__(self, mix: str, checkpoint: Callable[[], None]):
        self.checkpoint = checkpoint
        self.evaluations = 0
        self._prices: dict[str, int] = {}
        self._aliases: dict[str, str] = {}
        self._preview: dict[str, str] = {}
        self._invoice: dict[str, int] = {}
        self.audit: dict[str, dict[str, int | None]] = {}

        def panel(name: str, offset: int) -> Cohort:
            # Shift changes only the reserved audit. Distinct codes and prices
            # bind every line in the four panels even when formatting is lost.
            n_alias, n_format = {
                "aliases": (6, 2),
                "format": (2, 6),
                "unreadable": (0, 0),
                "shift": (0, 8) if name == "audit" else (6, 2),
            }[mix]
            lines = []
            for i in range(CASES):
                number = offset * CASES + i + 1
                canonical = f"ITEM-{number:03}"
                alias = f"SUP{(101 + number * 47) % 997:03}"
                cents = 100 + (number * 73) % 1409
                key = f"line-{number}"
                self._prices[canonical] = self._invoice[key] = cents
                self._aliases[alias] = canonical
                if name == "development":
                    self._preview[alias] = canonical
                if i < 4:
                    printed = canonical
                elif i < 4 + n_alias:
                    printed = alias
                elif i < 4 + n_alias + n_format:
                    printed = f"item {number:03}"
                else:
                    printed = f"???{number:03}"
                lines.append(Case(key, printed))
            return Cohort(name, tuple(lines))

        self.cohorts = Cohorts(
            panel("development", 0),
            (panel("confirmation", 1),),
            (panel("verification", 2),),
            (panel("audit", 3),),
        )
        # The source maps supplier codes to ordinary catalog identifiers.
        # There are no prices, case identities, labels or scores in it.
        self.index = digest(self._aliases)

    def evaluate(
        self,
        config: Mapping[str, Any],
        panel: Cohort,
        *,
        ledger: Ledger,
        information: Mapping[str, Any] | None = None,
    ) -> Batch:
        rule = config["rule"]
        if rule in PROBES.values() and panel.name != "development":
            raise PermissionError("The preview is development-only")
        if rule == "aliases":
            if not information or information["reference"] != digest(self._aliases):
                raise PermissionError("A current matching catalog reference is required")
        elif information is not None:
            raise PermissionError("Reference supplied to an unauthorized method")
        rows = []
        returned = {}
        for case in panel.cases:
            self.checkpoint()
            ledger.charge(evaluations=1)
            self.evaluations += 1
            code = case.payload
            if rule == "preview":
                code = self._preview.get(code, code)
            elif rule == "aliases":
                code = self._aliases.get(code, code)
            elif rule in ("formatting", "normalize"):
                code = code.upper().replace(" ", "-")
            price = self._prices.get(code)
            rows.append({"correct": int(price == self._invoice[case.case_id])})
            returned[case.case_id] = price
        if panel.name == "audit":
            self.audit[rule] = returned
        self.checkpoint()
        return Batch(rows, actual={})

    @property
    def index_size(self) -> int:
        return len(self._aliases)

    def check_audit(self, method: str) -> Document | None:
        """Recount actual returned cents from the original slips, outside the session scorer."""
        if not self.audit:
            return None
        require(set(self.audit) == {"exact", method}, "Closing arms changed")
        keys = {case.case_id for case in self.cohorts.audits[0].cases}

        def matches(rule: str) -> int:
            returned = self.audit[rule]
            require(returned.keys() == keys, "Missing or unexpected closing orders")
            return sum(returned[key] == self._invoice[key] for key in keys)

        baseline, correct = matches("exact"), matches(method)
        return dict(
            baseline=baseline,
            correct=correct,
            cases=len(keys),
            supported=correct - baseline >= TARGET * len(keys),
        )

    def registration(self) -> Host:
        snapshot = Snapshot("catalog", {"supplier-index": self.index}, {"dollars": 2})
        grant = Inquiry(
            "supplier",
            snapshot.version,
            "dataset",
            respondent="catalog",
            maximum={"dollars": QUOTE},
            permitted=True,
            operational=True,
            expires_at=3600,
            retention=600,
            fields={"document": "supplier-index"},
            allow=("document",),
            handler=snapshot,
        )
        probes = {
            "preview": Probe("preview", ("catalog",), "information"),
            "formatting": Probe("formatting", ("parser",)),
        }
        spec = DiscoverySpec(
            "catalog-v1",
            "operator",
            probes=probes,
            sources={grant.source: snapshot.version},
            inquiries={"aliases": grant},
            propose=_alternatives,
            actions={
                **{k: Action("probe", stage="diagnosis", diagnostic=True) for k in probes},
                "aliases": Action(
                    "acquisition",
                    stage="experiment",
                    requires=tuple(probes),
                    source=grant.source,
                    impact="preview",
                ),
                "normalize": Action(
                    "implementation",
                    requires=tuple(probes),
                    impact="formatting",
                    level="implementation",
                ),
            },
        )
        return Host(
            "catalog",
            {"rule": "exact"},
            Scope({"rule": ["exact", *probes, *PROBES]}),
            self.cohorts,
            self.evaluate,
            {"correct": _METRIC},
            {"evaluations": CAP, "dollars": QUOTE},
            {
                stage: {"evaluations": 2 * CASES, "dollars": 0}
                for stage in ("search", "confirmation", "verification", "audit")
            },
            goal=Goal((Criterion(_METRIC, kind="absolute", target=TARGET),)),
            policy=Policy(on_target="stop"),
            census=True,
            max_rounds=3,
            candidates=tuple({"rule": name} for name in probes),
            routes=tuple(Route(name) for name in probes),
            discovery=spec,
        )
