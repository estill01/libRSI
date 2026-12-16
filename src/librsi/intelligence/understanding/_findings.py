"""Bind separately measured development comparisons to computational assessments."""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from math import floor

from ...discovery.knowledge import Catalog, Finding, _pack_parameters
from ...discovery.lineage import research_key
from ...discovery.records import labels
from ...exchange.contracts import STAGES, Workload, fingerprint, integer, number, one_of, symbol
from ...exchange.contributions import requirements
from ...exchange.portable import Claim, Input, Knowledge
from ...identity import canonical_json, digest
from ._review import Understanding


def _comparison(workload: Workload, stage: str, run_id: str) -> str:
    # Include all units, bounds and direction, even if a host reuses a metric pin.
    return digest(["librsi.development-comparison.v1", workload.to_dict(), stage, run_id])


def capture(
    catalog: Catalog,
    report: Understanding,
    *,
    workload: Workload,
    stage: str,
    run_id: str,
    method: str,
    operations: Sequence[str],
    gain: float | None,
    uncertainty: float | None,
    cost: float,
    comparison_root: str,
    failure: str | None = None,
    lineage: Sequence[str] = (),
    parents: Sequence[str] = (),
    source: str = "development",
    share_with: Sequence[str] = (),
    expires_at: int | None = None,
    disclose: bool = False,
    contribute: bool = False,
) -> Finding:
    """Retain a host-measured result in the native catalog. No implicit export.

    Reported gain and uncertainty are in favorable workload units. Cost is
    the research charge in USD. The host owns the measurements and rights.
    """
    one_of(stage, STAGES)
    symbol(run_id)
    symbol(method)
    if not isinstance(report, Understanding) or report.dependencies != workload.dependencies:
        raise ValueError("require a local review with the comparison's exact dependencies")
    if not isinstance(operations, (tuple, list)) or not 1 <= len(operations) <= 64:
        raise ValueError("supply a bounded sequence of operation identifiers")
    procedure = tuple(symbol(k) for k in operations)
    if failure is None:
        if gain is None or uncertainty is None:
            raise ValueError("measured outcomes need gain and uncertainty")
        number(gain, -workload.span, workload.span)
        number(uncertainty, 0, workload.span)
    else:
        symbol(failure)
        if gain is not None or uncertainty is not None:
            raise ValueError("failed trials cannot estimate an effect")
    recipients = labels(share_with)
    if recipients and (disclose is not True or contribute is not True):
        raise PermissionError("require separate disclosure and contribution permission")
    pins = requirements(workload, stage=stage)
    ancestors = {
        fingerprint(comparison_root),
        report.root,
        _comparison(workload, stage, run_id),
        digest(["librsi.development-evidence.v1", report.root, comparison_root]),
        *(research_key(name) for name in labels(lineage)),
    }
    if report.previous:
        ancestors.add(report.previous)
    if report.projection:
        ancestors.add(report.projection.source)
    return catalog.capture(
        kind="optimization",
        family=workload.family,
        run_id=run_id,
        method=method,
        operations=procedure,
        parameters=_pack_parameters(tuple(fingerprint(p) for p in labels(parents))),
        gain=gain,
        uncertainty=uncertainty,
        cost=number(cost, 0),
        features={**workload.features, **pins},
        dependencies=workload.dependencies,
        lineage=tuple(sorted(ancestors)),
        requirements=pins,
        status="observed" if failure is None else "failed",
        failure=failure,
        source=source,
        share_with=recipients,
        expires_at=expires_at,
    )


def measurement_screen(
    catalog: Catalog,
    root: str,
    *,
    workload: Workload,
    stage: str,
    scale: int,
    destination: str | None = None,
) -> Knowledge:
    """Turn one live measurement into a standalone threshold test for replication.

    Recheck the current grant before sharing. The host supplies the current
    applicability judgment and threshold. No individual observations are copied.
    """
    fingerprint(root)
    integer(scale, 1)
    one_of(stage, STAGES)
    if destination is not None:
        (item,) = catalog.shared((root,), destination=destination)
    else:
        found = next((entry for entry in catalog.history() if entry.root == root), None)
        if found is None:
            raise PermissionError("require a current finding")
        item = found
    row = item.discovery
    pins = requirements(workload, stage=stage)
    if (
        item.status != "observed"
        or row.gain is None
        or row.uncertainty is None
        or row.failure is not None
        or row.cost is None
        or _comparison(workload, stage, row.run_id) not in item.lineage
        or row.requirements != pins
        or row.family != workload.family
        or row.dependencies != workload.dependencies
        or canonical_json(row.features) != canonical_json({**workload.features, **pins})
        or abs(row.gain) > workload.span
        or row.uncertainty > workload.span
    ):
        raise ValueError("require the exact measured comparison")
    # Use nominal decimal quantities. Round down even for negative findings.
    ticks = floor((Fraction(str(row.gain)) - Fraction(str(row.uncertainty))) * scale)
    pin = digest(item.to_dict())
    return Knowledge(
        schema=1,
        package=None,
        version=1,
        inputs={
            "applicable": Input(
                type="bool",
                unit="bool",
                definition=(
                    f"Owner confirms current grant for {pin} and compatible workload {digest(workload.to_dict())}"
                ),
            ),
            "minimum": Input(
                type="int",
                unit="tick",
                definition=(
                    f"Required favorable mean gain in {workload.unit} for {workload.metric}, "
                    f"with {scale} ticks per unit"
                ),
            ),
        },
        nodes={"above": ("gt", ticks, "minimum")},
        claims=(
            Claim(
                id="scope",
                kind="assumption",
                node="applicable",
                statement="The host checked rights, context, comparator and metric.",
            ),
            Claim(
                id="gain",
                kind="requirement",
                node="above",
                statement=(
                    f"Source gain {row.gain} less uncertainty {row.uncertainty} rounded down "
                    f"exceeds the threshold. Research cost {row.cost} USD is separate. "
                    "Recipient benefit needs a new comparison."
                ),
            ),
        ),
    )
