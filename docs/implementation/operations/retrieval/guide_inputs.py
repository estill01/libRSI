"""Freeze an application workload without computing any search results."""

from __future__ import annotations

import hashlib
import io
import json
import posixpath
import re
import subprocess
import tarfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
REVISION = "7638323805c6745c4d285b11ef3a14f3474fcf68"
PIN = Path(__file__).with_name("guide-inputs.json")
PANELS = ("One or two terms", "Three or more terms")
# Fixed extraction rules for this revision, not a general Markdown parser.
FENCES = re.compile(r"(?ms)^ {0,3}(?:~{3,}|`{3,})[^\n]*\n.*?^ *(?:~{3,}|`{3,})[ \t]*$")
LINKS = re.compile(r"(!?)\[([^\[\]\n]*)\]\(([^()\n]*)\)")
DEST = re.compile(r"([^ ()#]+\.md)(?:#[^() ]*)?")
type Cases = dict[str, str]


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def documents() -> dict[str, str]:
    raw = subprocess.check_output(
        ["git", "archive", REVISION, "README.md", ":(glob)docs/*.md"], cwd=ROOT
    )
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        result = {}
        for entry in archive:
            if entry.isfile() and re.fullmatch(r"README\.md|docs/[^/]+\.md", entry.name):
                stream = archive.extractfile(entry)
                if stream is None or entry.name in result:
                    raise ValueError("Missing or duplicated documentation")
                result[entry.name] = stream.read().decode()
        return result


def inputs(source: dict[str, str]) -> tuple[dict[str, str], dict[str, Cases], dict[str, object]]:
    """One unit per distinct unambiguous token sequence, across all referring pages."""
    targets: dict[str, set[str]] = defaultdict(set)
    text = {}
    links = 0
    for name, markdown in sorted(source.items()):
        clean = FENCES.sub("", "\n" + markdown).strip()
        for image, anchor, href in LINKS.findall(clean):
            match = DEST.fullmatch(href)
            if image or not match or len(anchor) > 100:
                continue
            path = posixpath.normpath(posixpath.join(posixpath.dirname(name), match[1]))
            terms = re.findall("[a-z0-9]+", re.sub("([a-z])([A-Z])", r"\1 \2", anchor).lower())
            if (
                path in source
                and path != name
                and terms
                and any(re.search("[a-z]", word) for word in terms)
            ):
                links += 1
                targets[" ".join(terms)].add(path)
        # Exclude visible anchors *and* destinations in all parsed inline links.
        text[name] = LINKS.sub(" ", clean)
    panels: dict[str, Cases] = {panel: {} for panel in PANELS}
    for query, paths in sorted(targets.items()):
        if len(paths) == 1:
            panels[PANELS[int(len(query.split()) > 2)]][query] = next(iter(paths))
    descriptor = dict(
        source=REVISION,
        guides=len(text),
        eligible_links=links,
        unique_queries=len(targets),
        ambiguous=sum(len(s) > 1 for s in targets.values()),
        original_sha256=digest(source),
        searchable_sha256=digest(text),
        panels=[
            dict(
                name=name,
                queries=len(rows),
                destinations=len(set(rows.values())),
                sha256=digest(rows),
            )
            for name, rows in panels.items()
        ],
    )
    return text, panels, descriptor


def frozen() -> tuple[dict[str, str], dict[str, Cases]]:
    text, panels, descriptor = inputs(documents())
    if descriptor != json.loads(PIN.read_bytes()):
        raise ValueError("Documentation snapshot or panel definitions changed")
    return text, panels


if __name__ == "__main__":
    print(json.dumps(inputs(documents())[2], indent=2, sort_keys=True))
