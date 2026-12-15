"""Focused interactive check of an installed launcher in a disposable local profile.

Needs Playwright and Chromium in the review environment only. Run without -O.
Only the generated demo data below may be used for the screenshots.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import signal
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import Page, Route, expect, sync_playwright


@contextmanager
def serve(binary: Path, home: Path, *options: str, port: int = 0) -> Iterator[str]:
    """Use the installed entry point without project modules or account credentials."""
    with subprocess.Popen(
        [str(binary), "observe", "--port", str(port), *options],
        cwd=home,
        env={
            "HOME": str(home),
            "PATH": str(binary.parent) + os.pathsep + os.defpath,
            "LC_ALL": "C.UTF-8",
            "OPENBLAS_NUM_THREADS": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            assert process.stdout
            banner = process.stdout.readline()
            match = re.search(r"http://127\.0\.0\.1:\d+/", banner)
            if not match:
                raise RuntimeError(f"Launcher failed before startup: {banner!r}")
            yield match[0]
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
            try:
                code = process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                raise
            assert code == 0, code


def snapshot(home: Path) -> dict[str, str]:
    return {
        str(p.relative_to(home)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in home.rglob("*")
        if p.is_file()
    }


def click(page: Page, name: str, *, link: bool = False) -> None:
    page.get_by_role("link" if link else "button", name=name, exact=True).first.click()


def shot(page: Page, folder: Path, name: str) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), name
    page.mouse.move(0, 0)
    page.screenshot(path=folder / (name + ".png"), animations="disabled")


def first_visit(page: Page, url: str, folder: Path, home: Path) -> None:
    before = snapshot(home)
    writes = []
    page.on("request", lambda req: writes.append(req.method) if req.method != "GET" else None)

    def drop_status(route: Route) -> None:
        assert page.locator(".loading").is_visible()
        route.abort()

    page.route("**/api/status", drop_status, times=1)
    page.goto(url)
    expect(page.locator("main")).to_contain_text("Cannot load this view")
    click(page, "Try again")
    expect(page.locator(".point")).to_have_count(9)
    expect(page.locator("main")).to_contain_text("Recorded demo")
    shot(page, folder, "observatory")
    page.set_viewport_size({"width": 375, "height": 812})
    page.reload()
    expect(page.locator(".point")).to_have_count(9)
    shot(page, folder, "mobile")
    click(page, "Open navigation")
    click(page, "Investigations", link=True)
    expect(page.locator("#results")).to_contain_text("No investigations yet")
    assert snapshot(home) == before and not writes

    click(page, "New investigation")
    page.fill("#objective", "Make my app better.")
    click(page, "Preview plan")
    expect(page.locator("#modalError")).to_contain_text("rule lookups")
    click(page, "Use suggested goal")
    page.fill("#limit", "17")
    click(page, "Preview plan")
    expect(page.locator("#modalError")).to_contain_text("18 local scores")
    page.fill("#limit", "18")
    click(page, "Preview plan")
    expect(page.locator("dialog")).to_contain_text("18 scores")
    assert page.locator("dialog").evaluate("d => d.scrollWidth <= d.clientWidth")
    page.set_viewport_size({"width": 1360, "height": 960})
    shot(page, folder, "goal")
    click(page, "Close")
    assert len(writes) == 3 and not page.request.get(url + "api/runs").json()["runs"]
    assert snapshot(home) == before
    print("Read-only startup, recovery and zero-dispatch goal review passed", flush=True)


def control(page: Page, url: str) -> None:
    click(page, "Overview", link=True)
    click(page, "Run demo")
    page.wait_for_url("**/#run/demo-*")
    run_url = page.url
    endpoint = url + "api/runs/" + run_url.rsplit("/", 1)[1]
    click(page, "Pause")
    expect(page.locator("main")).to_contain_text("Paused")
    paused = page.request.get(endpoint).json()
    assert paused["state"] == "paused"
    page.route(endpoint, lambda route: route.abort())
    expect(page.locator("#fault")).to_contain_text("stale")
    page.unroute(endpoint)
    expect(page.locator("#fault")).to_be_hidden()
    click(page, "Resume")
    expect(page.locator("main")).to_contain_text("Inspect evidence", timeout=30000)
    record = page.request.get(endpoint).json()
    assert record["state"] == "completed" and record["seq"] > paused["seq"]
    assert record["outcome"]["evidence"]["decoded"] == 106
    click(page, "Inspect evidence")
    expect(page.locator("dialog")).to_contain_text("106 of 106")
    click(page, "Close")
    click(page, "Run again")
    page.wait_for_function("id => location.href !== id", arg=run_url)
    click(page, "Cancel")
    expect(page.locator("main")).to_contain_text("Investigation cancelled")
    assert (
        page.request.get(url + "api/runs/" + page.url.rsplit("/", 1)[1]).json()["state"]
        == "cancelled"
    )
    print("Pause, stale display, recovery, completion and cancellation passed", flush=True)


def retry(page: Page, url: str) -> None:
    """Forward a real request but drop its response, then reload before retrying."""
    click(page, "Demo catalog", link=True)
    card = page.locator(".tile").filter(has=page.locator('[data-act="demo"][data-v="economics"]'))
    start = card.get_by_role("button", name="Run demo")
    start.wait_for()
    endpoint = url + "api/runs"
    before = len(page.request.get(endpoint).json()["runs"])
    ids = []

    def lose(route: Route) -> None:
        response = route.fetch()
        assert response.status == 200
        ids.append(response.json()["id"])
        route.abort()

    page.route(endpoint, lose, times=1)
    start.click()
    expect(page.locator("#fault")).to_contain_text("No receipt")
    pending = page.evaluate("JSON.stringify(sessionStorage)")
    assert "librsi.pending" in pending and "economics" not in pending
    page.reload()
    start.click()
    page.wait_for_url("**/#run/demo-*")
    assert (
        page.url.endswith(ids[0]) and len(page.request.get(endpoint).json()["runs"]) == before + 1
    )
    assert "librsi.pending" not in page.evaluate("JSON.stringify(sessionStorage)")
    print("Recovered original receipt after dropped response and reload", flush=True)


def transfer(page: Page, url: str, folder: Path) -> str:
    click(page, "Network", link=True)
    click(page, "Run network demo")
    page.wait_for_url("**/#run/demo-*")
    expect(page.locator("main")).to_contain_text("Inspect evidence", timeout=60000)
    page.reload()
    endpoint = "api/runs/" + page.url.rsplit("/", 1)[1]
    run = page.request.get(url + endpoint).json()
    assert run["state"] == "completed" and run["usage"]["evaluations"] == 3104
    expect(page.locator(".flow")).to_contain_text("withdrew the lesson")
    expect(page.locator(".flow")).to_contain_text("B drift -91.58 pp")
    shot(page, folder, "network")
    click(page, "Exchange activity (5)")
    expect(page.locator("dialog")).to_contain_text("The original orders")
    click(page, "Close")
    click(page, "B trial +24.1 pp")
    click(page, "View at this point")
    page.wait_for_url("**?at=18")
    expect(page.locator(".flow")).not_to_contain_text("withdrew")
    expect(page.locator(".flow")).not_to_contain_text("B drift")
    click(page, "Previous event")
    expect(page.locator("#scrub")).to_have_value("17")
    click(page, "Next event")
    expect(page.locator("#scrub")).to_have_value("18")
    page.select_option("#speed", "4")
    expect(page.locator("#speed")).to_have_value("4")
    expect(page.locator(".decision")).to_contain_text("Recorded activity")
    shot(page, folder, "replay")
    click(page, "Export")
    with page.expect_download() as download:
        click(page, "JSON snapshot", link=True)
    data = json.loads(download.value.path().read_bytes())
    assert data == page.request.get(url + endpoint + "?through=18").json()
    assert data["events"] == run["events"][:18] and data["outcome"] is None
    click(page, "Close")
    click(page, "Play recording")
    expect(page.locator("#scrub")).not_to_have_value("18")
    click(page, "Pause playback")
    print("Two instances, partial export and replay steps passed", flush=True)
    return run["id"]


def check(binary: Path, browser: str | None, folder: Path) -> None:
    folder.mkdir(mode=0o700)
    with TemporaryDirectory() as tmp, sync_playwright() as client:
        home = Path(tmp)
        chromium = client.chromium.launch(executable_path=browser)
        print("Chromium", chromium.version, flush=True)
        page = chromium.new_page(
            viewport={"width": 1360, "height": 960}, locale="en-US", reduced_motion="reduce"
        )
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(12000)
        with serve(binary, home) as url:
            first_visit(page, url, folder, home)
            control(page, url)
            retry(page, url)
            run_id = transfer(page, url, folder)
        # Read the original evidence in a new process without a writer.
        before = snapshot(home)
        port = int(url.rstrip("/").rsplit(":", 1)[1])
        with serve(binary, home, "--read-only", port=port) as next_url:
            assert url == next_url
            page.goto(next_url + "#run/" + run_id)
            page.locator(".flow").wait_for()
            assert not page.locator('[data-act="new"],[data-act="demo"]').count()
            click(page, "Investigations", link=True)
            expect(page.locator("#results")).to_contain_text("Cancelled")
            expect(page.locator("#results")).to_contain_text("Completed")
            assert page.request.get(url + "api/status").json()["action_key"] is None
        assert snapshot(home) == before
        assert not list(home.rglob("work-*"))
        assert not errors, errors
        chromium.close()
        print("Read-only restart, unchanged files and cleanup passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", type=Path, required=True, help="Installed librsi entry point")
    parser.add_argument("--browser", help="Chromium executable (default: Playwright installation)")
    parser.add_argument("output", type=Path, help="New directory for screenshots")
    opts = parser.parse_args()
    check(opts.bin.absolute(), opts.browser, opts.output)
