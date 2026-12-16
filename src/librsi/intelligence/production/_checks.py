"""Preserve each computational assessment in its original representation."""

from __future__ import annotations

from collections.abc import Mapping

from ...exchange.contracts import Release, Row, nested
from ...exchange.portable import Fact, Knowledge, Publication, scoped
from ...identity import FrozenMap, canonical_json
from ...records import Claim, Hypothesis
from ...resources import Ledger
from ..understanding import Projection, Understanding, review
from ..understanding._review import Document, Observations

type Subject = Claim | Hypothesis


def snapshot(
    report: Understanding,
    observations: Observations,
    release: Release | None,
    publication: Publication | None,
) -> FrozenMap:
    if isinstance(observations, scoped.Mapping):
        data = observations.to_dict()
    elif isinstance(observations, Mapping):
        data = {key: nested(Fact, fact).to_dict() for key, fact in observations.items()}
    else:
        raise ValueError("supply the exact input facts or scoped mapping")
    if publication is not None:
        if release is not None and release != publication.release:
            raise ValueError("conflicting release snapshots")
        release = None  # Embedded once, inside the publication.
    return FrozenMap(
        dict(
            report=report.to_dict(),
            observations=data,
            release=release.to_dict() if release is not None else None,
            publication=publication.to_dict() if publication is not None else None,
        )
    )


def inputs(document: Document, data: Row) -> Observations:
    if isinstance(document, Knowledge):
        return {k: Fact.from_dict(v) for k, v in data.items()}
    return scoped.Mapping.from_dict(data, namespace=document.namespace)


def recompute(
    document: Document,
    subject: Subject | None,
    frames: tuple[FrozenMap, ...],
    ledger: Ledger | None,
) -> tuple[Understanding, ...]:
    """Recompute every conclusion. Use only host inputs and original native verifiers."""
    history: list[Understanding] = []
    for frozen in frames:
        frame = frozen.to_dict()
        saved = frame["report"]
        projection = saved["projection"]
        facts = inputs(document, frame["observations"])
        release = Release.from_dict(frame["release"]) if frame["release"] is not None else None
        publication = None
        if frame["publication"] is not None:
            publication = Publication.from_dict(frame["publication"])
            release = publication.release
        result = review(
            document,
            facts,
            expected_root=saved["document"],
            now=saved["now"],
            subject=subject.ref if subject is not None else None,
            dependencies=saved["dependencies"],
            projection=Projection.from_dict(projection) if projection is not None else None,
            release=release,
            publication=publication,
            ledger=ledger,
            previous=history[-1] if history else None,
        )
        if canonical_json(snapshot(result, facts, release, publication)) != canonical_json(frame):
            raise ValueError("local replay disagrees with the recorded assessment")
        history.append(result)
    return tuple(history)
