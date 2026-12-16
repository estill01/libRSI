"""One read-only application snapshot using the same assets as the running viewer.

Render only public snapshots that came from a checked journal at a fixed revision.
A document contains no host configuration, sibling histories or later frames.
"""

from __future__ import annotations

import base64
import hashlib
import re
from importlib.resources import files

from .contracts import Document, canonical, require
from .journal import _Account, _checkpoint
from .native import _prefix

# In addition to the existing JSON limits, bound the expanded viewer, which
# repeats public headers but carries only one copy of each observation.
_MAX_DATA = 16 * 1024**2


def _asset(name: str) -> str:
    return files("librsi.observatory").joinpath("static", name).read_text(encoding="utf-8")


def _hash(body: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(body.encode()).digest()).decode() + "'"


def _render(payload: Document) -> str:
    """Embed data separately from the pinned code. No external assets or requests."""
    data = canonical(payload).decode().replace("<", r"\u003c")
    require(len(data.encode()) <= 2 * _MAX_DATA, "Select fewer steps or download JSON.")
    html = _asset("index.html")
    css = _asset("app.css")
    html = html.replace('<link rel="stylesheet" href="/assets/app.css">', f"<style>{css}</style>")
    js = r'<script defer src="/assets/([a-z]+\.js)"></script>'
    sources = [_asset(name) for name in re.findall(js, html)]
    if not sources or any("</script" in s.lower() for s in sources):
        raise ValueError("Inspect the packaged script inventory")
    policy = (
        "default-src 'none'; base-uri 'none'; form-action 'none'; img-src data:; "
        f"style-src {_hash(css)}; script-src {' '.join(map(_hash, sources))}"
    )
    html = html.replace(
        '<meta charset="utf-8">',
        f'<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{policy}">',
    )
    body = f'<script id="recordings" type="application/json">{data}</script>'
    body += "".join(f"<script>{src}</script>" for src in sources)
    return re.sub(js, "", html).replace("</body>", body + "</body>")


def _native_header(run: Document, position: int) -> Document:
    """Recover an earlier step with the native reader's existing redaction rules."""
    from .service import _projection

    plan = run["plan"]
    record = dict(
        id=run["id"],
        revision=run["revision"],
        title=plan["title"],
        kind=plan["key"].removeprefix("native-"),
        limits=plan["limits"],
        steps=run["seq"],
        events=run["events"],
    )
    prefix = _projection(_prefix(record, position))
    prefix.pop("events")
    return prefix


def _capture(run: Document) -> Document:
    """Encode each event once, preserving integers, floats and every prefix hash."""
    live = run["mode"] in ("live", "demo")
    require(live or run["mode"] == "native", "Unsupported history")
    events = run["events"]
    require(len(events) == run["seq"] > 0, "Incomplete timeline")
    final = {k: v for k, v in run.items() if k != "events"}
    account = _Account()
    head = {k: run[k] for k in ("schema", "id", "mode", "started", "plan")}
    remaining = _MAX_DATA
    frames: list[str] = []
    entries: list[str] = []
    for position, item in enumerate(events, 1):
        if live:
            account.observe(item)
            header = _checkpoint(head, item, account)
        elif position == len(events):
            header = final
        else:
            header = _native_header(run, position)
        frame = canonical(header)
        event = canonical(item)
        remaining -= len(frame) + len(event)
        require(remaining >= 0, "Select fewer steps or download JSON.")
        entries.append(event.decode())
        frames.append(frame.decode())
    require(frames[-1] == canonical(final).decode(), "Different final checkpoint")
    return dict(id=run["id"], events=entries, frames=frames)


def _application(run: Document) -> bytes:
    """Accept only a server-side read or a file already matched against its source."""
    require(run["mode"] in ("live", "native"), "Select an application investigation.")
    info = dict(
        workspace="Saved investigation",
        readonly=True,
        features=dict(goals=False, native=False, connections=False, network=False),
        demos=[],
        guidance={},
        recording=None,
    )
    snapshot = _capture(run)
    return _render(dict(info=info, runs=[snapshot], application=run["id"])).encode()
