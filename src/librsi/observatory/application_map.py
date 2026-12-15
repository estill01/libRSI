"""A single opt-in workspace snapshot. No source handles or authority survive."""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Mapping, Sequence
from pathlib import Path

from ..identity import FrozenMap
from ..tuning import Activity, Workspace, workspace
from ..tuning.workspace import _directory, _pairs
from .contracts import Document, digest, label, require

_ROWS = 32
_CAPTION_BYTES = 1024 * 1024
_SOURCE = {"python": "Python", "node": "Node", "cargo": "Cargo", "go": "Go"}


def _captions(path: Path) -> dict[str, str]:
    """Read one bounded, operator-selected JSON object, never an application default."""
    path = path.absolute()
    require(".." not in path.parts and path.name, "Use a direct caption file")
    with _directory(path.parent) as directory:
        before = os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        require(
            stat.S_ISREG(before.st_mode)
            and before.st_nlink == 1
            and before.st_size <= _CAPTION_BYTES,
            "Use a small regular caption file",
        )
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(path.name, flags, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            require(
                os.path.samestat(before, info)
                and info.st_nlink == 1
                and info.st_size == before.st_size
                and info.st_mtime_ns == before.st_mtime_ns,
                "Caption file changed before opening",
            )
            content = stream.read(_CAPTION_BYTES + 1)
            end = os.fstat(fd)
            require(
                len(content) == info.st_size == end.st_size
                and end.st_nlink == 1
                and info.st_mtime_ns == end.st_mtime_ns,
                "Caption file changed while reading",
            )
    entries = json.loads(content, object_pairs_hook=_pairs)
    if type(entries) is not dict:
        raise ValueError("Use an object mapping component IDs to reviewed labels")
    return entries


def _components(inventory: Workspace, labels: Mapping[str, str]) -> dict[str, Document]:
    app = inventory.application
    entries = set(app.entry_points if app else ())
    projects = {item["id"]: item["kind"] for item in inventory.projects}
    components = {}
    for ordinal, item in enumerate((app.components if app else ()) + inventory.targets, 1):
        key = item["id"]
        source = projects[item["project"]] if "project" in item else "python"
        kind = item["kind"]
        caption = labels.get(key, f"{_SOURCE[source]} {kind} {ordinal}")
        require(
            label(caption, maximum=96, required=True).isprintable()
            and not any(c in caption for c in "/\\<>"),
            "Use reviewed display labels without paths or markup",
        )
        python = source == "python"
        components[key] = dict(
            ordinal=ordinal,
            label=caption,
            source=source,
            kind=kind,
            entry=key in entries if python else kind == "entry",
            tests=len(item["tested_by"]) if python else None,
            benchmarks=len(item["benchmarked_by"]) if python else None,
            loops=item.get("loops"),
            callees=len(item["calls"]) if python else None,
        )
    require(not labels.keys() - components.keys(), "Caption outside this map")
    return components


def _identity(component: Document) -> Document:
    return {key: component[key] for key in ("ordinal", "label", "source")}


def _measured(
    inventory: Workspace, components: dict[str, Document], activity: Activity
) -> Document:
    """Keep Activity's denominators, minimum evidence and outer invocation semantics."""
    require(isinstance(activity, Activity), "Supply aggregate Activity")
    ranked = inventory.rank(activity, minimum_calls=3)
    dropped = ranked[0].dropped if ranked else activity.snapshot()["dropped"]
    return dict(
        minimum_calls=3,
        ranked=len(ranked),
        dropped=dropped,
        rows=[
            dict(
                **_identity(components[lead.component]),
                focus=lead.focus,
                share=lead.share,
                signal_total=lead.signal_total,
                calls=lead.outer_calls,
                recorded_calls=lead.observed["calls"],
                elapsed_ns=lead.observed["elapsed_ns"],
                work=lead.observed["work"],
                failed=lead.observed["failed"],
            )
            for lead in ranked[:_ROWS]
        ],
    )


class ProjectMap:
    """Publish a read-only startup snapshot of explicitly authorized local evidence.

    Passing a path authorizes a bounded read. Supplying labels or an existing
    Activity also authorizes local disclosure of the selected captions or ranked
    aggregates. Use a completed window from the corresponding project revision.
    No browser request can change these inputs or repeat the inspection.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        labels: Mapping[str, str] | None = None,
        activity: Activity | None = None,
        exclude: Sequence[str] = (),
    ) -> None:
        if labels is not None:
            require(isinstance(labels, Mapping) and len(labels) <= 4096, "Invalid caption map")
        inventory = workspace(path, exclude=exclude)
        app = inventory.application
        components = _components(inventory, {} if labels is None else dict(labels))
        hints = inventory.opportunities
        leads = []
        for hint in hints[:_ROWS]:
            evidence = hint.get("evidence", {})
            # Only library-authored reasons, units and counts. Native questions
            # can include private symbols or filenames and never enter this view.
            leads.append(
                dict(
                    **_identity(components[hint["component"]]),
                    kind=hint["kind"],
                    reason=hint["reason"],
                    unit=hint["unit"],
                    sites=hint.get("sites"),
                    entries=evidence.get("entries"),
                    tests=evidence.get("tests"),
                    benchmarks=evidence.get("benchmarks"),
                )
            )
        measured = _measured(inventory, components, activity) if activity is not None else None
        counts = dict(
            components=len(components),
            entries=sum(item["entry"] for item in components.values()),
            tests=(len(app.tests) if app else 0)
            + sum(t["kind"] == "test" for t in inventory.targets),
            benchmarks=(len(app.benchmarks) if app else 0)
            + sum(t["kind"] == "benchmark" for t in inventory.targets),
            manifests=len(inventory.projects),
            leads=len(hints),
        )
        body = dict(
            schema="librsi.application-map/v1",
            scope="startup",
            execution_authorized=False,
            counts=counts,
            components=list(components.values())[:_ROWS],
            leads=leads,
            measured=measured,
            limits=list(inventory.limits),
            truncated=max(len(components), len(hints), measured["ranked"] if measured else 0)
            > _ROWS,
        )
        self._view = FrozenMap({**body, "root": digest(body)})

    def view(self) -> Document:
        """Return a fresh copy of the public projection, with no filesystem access."""
        return self._view.to_dict()
