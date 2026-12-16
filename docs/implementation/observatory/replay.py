"""Render a standalone, read-only tour from fresh public demo runs.

Run with an installed libRSI server extra. Only the built-in demo catalog
runs. No source checkout, retained personal profile or provider is read.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

from librsi.observatory import Observatory
from librsi.observatory.catalog import demos
from librsi.observatory.contracts import Document, canonical
from librsi.observatory.lessons import guidance
from librsi.observatory.reports import report


def _frame(owner: Observatory, run: Document) -> Document:
    headers = []
    for position in range(1, run["seq"] + 1):
        view = owner.read(run["id"], through=position)
        assert view.pop("events") == run["events"][:position]
        headers.append(canonical(view).decode())
    return dict(
        id=run["id"],
        frames=headers,
        events=[canonical(e).decode() for e in run["events"]],
    )


def _asset(name: str) -> str:
    return files("librsi.observatory").joinpath("static", name).read_text(encoding="utf-8")


def _hash(body: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(body.encode()).digest()).decode() + "'"


def render(records: list[Document]) -> str:
    """Include only local assets and the serialized demo snapshots."""
    keys = {json.loads(record["frames"][0])["plan"]["key"] for record in records}
    info = dict(
        workspace="Offline replay",
        readonly=True,
        recording=records[0]["id"],
        demos=[entry.describe() for entry in demos() if entry.key in keys],
        guidance=guidance(),
        features=dict(goals=False, native=False, connections=False, network=False),
    )
    data = (
        canonical(
            dict(
                info=info,
                runs=records,
                retrieval=_asset("retrieval.json"),
                workers=_asset("workers.json"),
            )
        )
        .decode()
        .replace("<", r"\u003c")
    )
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


def build(destination: Path) -> None:
    if not __debug__:
        raise RuntimeError("Use Python without optimization to keep the build assertions enabled.")
    destination.mkdir(mode=0o700)
    records = []
    with TemporaryDirectory() as scratch, Observatory(Path(scratch)) as owner:
        for demo in demos():
            rid = owner.submit(demo, mode="demo", submission=demo.key)
            run = owner.wait(rid)
            assert run["state"] == "completed", (demo.key, run["state"])
            assert run["usage"]["model_calls"] == run["usage"]["cost_usd"] == 0
            assert not list(Path(scratch).glob("*/work-*"))
            assert demo.describe()["limits"] == run["plan"]["limits"]
            assert all(run["usage"].get(k, 0) <= ceiling for k, ceiling in demo.limits.items())
            assert owner.submit(demo, mode="demo", submission=demo.key) == rid
            print(demo.key, run["seq"], run["outcome"]["decision"], flush=True)
            records.append(_frame(owner, run))
            (destination / (demo.key + ".json")).write_bytes(canonical(run) + b"\n")
            (destination / (demo.key + ".txt")).write_text(report(run), encoding="utf-8")
    (destination / "observatory.html").write_text(render(records), encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("new_directory", type=Path)
    build(cli.parse_args().new_directory)
