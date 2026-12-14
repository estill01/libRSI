"""Optional offline browser qualification. Run separately from pytest with Playwright."""

from __future__ import annotations

import argparse
import hashlib
import json
import socket
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from playwright.sync_api import expect, sync_playwright

_SERVER = """
import sys, uvicorn
from librsi.exchange.api import create_app
from librsi.exchange.registry import Registry
uvicorn.run(create_app(Registry(sys.argv[1])),fd=int(sys.argv[2]),access_log=False,ws='none')
"""


@contextmanager
def server(python: Path, store: Path):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(10)
        port = listener.getsockname()[1]
        fd = listener.fileno()
        with subprocess.Popen(
            [str(python), "-I", "-c", _SERVER, str(store), str(fd)],
            pass_fds=(fd,),
        ) as process:
            try:
                yield f"http://127.0.0.1:{port}"
            finally:
                process.terminate()
                process.wait(timeout=10)


def control(python: Path, *argv: Any) -> Any:
    command = [str(python), "-I", "-m", "librsi.exchange", *map(str, argv)]
    return json.loads(subprocess.check_output(command))


def issue(
    python: Path,
    store: Path,
    actor: str,
    role: str = "contributor",
    organization: str | None = None,
) -> str:
    path = store.with_suffix("." + actor)
    control(
        python,
        "grant",
        store,
        actor,
        "--organization",
        organization or actor,
        "--role",
        role,
        "--output",
        path,
    )
    return path.read_text().strip()


def sign_in(page: Any, key: str) -> None:
    page.locator("#connect").click()
    expect(page.locator("#signin")).to_be_visible()
    page.locator('input[name="token"]').fill(key)
    page.locator("#signin button[type=submit]").click()
    expect(page.locator("#modal")).to_be_hidden()


def verify(options: argparse.Namespace, directory: Path) -> dict[str, Any]:
    python = options.runtime
    if options.screens:
        options.screens.mkdir(exist_ok=True, parents=True)

    def capture(name: str) -> None:
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if options.screens:
            page.screenshot(
                path=options.screens / (name + ".png"),
                animations="disabled",
                full_page=name != "04-phone",
            )

    store = directory / "registry.db"
    info = control(python, "demo", store)
    contributor = issue(python, store, "test-lab")
    editor = issue(python, store, "review-board", "curator")
    reporter = issue(python, store, "second-lab")
    errors: list[str] = []
    with sync_playwright() as tools, server(python, store) as origin:
        browser = tools.chromium.launch(executable_path=options.chromium, headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1060}, accept_downloads=True)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(5000)
        page.goto(origin)
        expect(page.locator(".entry")).to_have_count(10)
        expect(page.locator(".chart")).to_be_visible()
        expect(page.locator("#example")).to_be_visible()
        capture("01-registry")

        page.keyboard.press("/")
        expect(page.locator("#query")).to_be_focused()
        page.locator("#query").fill("missing query")
        expect(page.locator("#clear")).to_be_visible()
        page.locator("#clear").click()
        expect(page.locator(".entry")).to_have_count(10)
        page.locator("#family").select_option("retrieval")
        expect(page.locator(".entry")).to_have_count(2)
        page.locator('[data-pane="details"]').click()
        expect(page.locator("[data-version]")).to_have_count(2)
        with page.expect_download() as result:
            page.locator('[data-action="download"]').click()
        release = json.loads(result.value.path().read_text())
        assert release["package"]["version"] == 2
        assert release == page.request.get(origin + "/v1/packages/" + release["root"]).json()
        page.locator("[data-version]").last.click()
        expect(page.locator(".detail-header .tag")).to_have_text("Superseded")
        page.locator('[data-pane="fit"]').click()
        page.locator("#fit button[type=submit]").click()
        expect(page.locator("#verdict")).to_contain_text("Hold")
        page.locator("#family").select_option("")
        expect(page.locator(".entry")).to_have_count(10)
        page.locator(".entry").first.click()
        page.locator('[data-action="fit"]').click()
        page.locator("#fit button[type=submit]").click()
        expect(page.locator("#verdict")).to_contain_text("Worth a local trial")
        capture("02-fit")
        page.locator("[name=trial_cost]").fill("999999")
        expect(page.locator("#verdict")).to_be_hidden()
        page.locator("#fit button[type=submit]").click()
        expect(page.locator("#verdict")).to_contain_text("Hold")
        page.locator(".entry", has_text="Priority triage").click()
        expect(page.locator(".caution")).to_be_visible()
        page.locator(".chart summary").click()
        expect(page.locator(".study")).to_have_count(3)
        capture("03-contrary")

        page.set_viewport_size({"width": 390, "height": 844})
        page.locator(".entry").first.click()
        expect(page.locator("#back")).to_be_visible()
        expect(page.locator("#mobile-example")).to_be_visible()
        expect(page.locator(".chart")).to_be_visible()
        capture("04-phone")
        page.locator("#back").click()
        expect(page.locator(".entry").first).to_be_focused()
        page.locator("#guide").click()
        expect(page.locator("#modal")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#modal")).to_be_hidden()
        page.set_viewport_size({"width": 1360, "height": 1080})

        sign_in(page, contributor)
        expect(page.locator("#connect")).to_contain_text("test-lab")
        page.locator("#add").click()
        item = release["package"]
        item.update(title="Curated study", name="curated", version=1)
        item["workload"]["features"]["version"] = 1.0
        page.locator("#document").fill(json.dumps(item))
        page.locator("#submit input[type=checkbox]").check()
        page.locator("#submit button[type=submit]").click()
        expect(page.locator("#headline")).to_have_text("My packages")
        expect(page.locator(".detail-header .tag")).to_have_text("Pending")
        sign_in(page, editor)
        page.locator('[data-view="pending"]').click()
        expect(page.locator(".entry")).to_have_count(1)
        expect(page.locator(".detail-header h2")).to_have_text("Curated study")
        capture("05-review")
        page.locator('[data-action="approve"]').click()
        page.locator("#decision input").fill("Review complete")
        page.locator("#decision button[type=submit]").click()
        expect(page.locator("#clear")).to_be_visible()
        sign_in(page, reporter)
        expect(page.locator("#headline")).to_have_text("Package registry")
        expect(page.locator(".detail-header h2")).to_have_text("Curated study")
        page.locator('[data-action="replicate"]').click()
        data = dict(
            cohort=hashlib.sha256(b"fresh-sample").hexdigest(),
            groups=5000,
            gain=-0.03,
            cost=20,
            extra_cost=0,
            latency_ms=0,
            failures=0,
            breaches=0,
        )
        page.locator("#report [name=basis]").select_option("simulated")
        for name, value in data.items():
            page.locator(f"#report [name={name}]").fill(str(value))
        page.locator("#report [name=measured]").evaluate(
            "(input)=>{input.value=new Date().toISOString().slice(0,19)}"
        )
        for box in page.locator("#report input[type=checkbox]").all():
            box.check()
        page.locator("#report button[type=submit]").click()
        expect(page.locator("#modal")).to_be_hidden()
        expect(page.locator(".caution")).to_be_visible()
        page.locator(".chart summary").click()
        page.locator("[data-retract]").click()
        page.locator("#decision input").fill("Trial invalidated")
        page.locator("#decision button[type=submit]").click()
        expect(page.locator(".caution")).to_contain_text("retracted")
        page.locator("#next").click()
        expect(page.locator(".entry")).to_have_count(1)
        page.locator("#previous").click()
        expect(page.locator(".entry")).to_have_count(10)
        sign_in(page, contributor)
        page.locator("[data-view=mine]").click()
        page.locator("[data-action=withdraw]").click()
        page.locator("#decision input").fill("End of study")
        page.locator("#decision button[type=submit]").click()
        expect(page.locator("#clear")).to_be_visible()
        page.locator("#connect").click()
        page.locator("#disconnect").click()
        expect(page.locator("#connect")).to_contain_text("Connect")
        expect(page.locator(".entry")).to_have_count(10)
        assert page.evaluate("localStorage.length+sessionStorage.length") == 0
        assert not page.context.cookies()
        # The same owner can register separate applications in a private
        # audience. Internal measurements do not satisfy an outside minimum.
        team = directory / "team.db"
        control(python, "init", team, "--name", "Example · synthetic packing lab")
        publisher = issue(python, team, "first", organization="lab")
        reviewer = issue(python, team, "editor", "curator", "lab")
        sibling = issue(python, team, "second", organization="lab")
        with server(python, team) as private:
            page.goto(private)
            expect(page.locator("#locked")).to_be_visible()
            sign_in(page, publisher)
            expect(page.locator("#clear")).to_be_visible()
            page.locator("#add").click()
            page.locator("#format").select_option("form")
            study = dict(
                name="packing",
                title="Pack by density",
                family="packing",
                summary="Try the densest items first.",
                limitations="Synthetic browser fixture.",
                method="density",
                baseline="value",
                metric="quality",
                unit="fraction",
                definition=hashlib.sha256(b"fixture").hexdigest(),
                dependencies='{"solver":"1"}',
                features='{"capacity":24.0}',
                **{**data, "gain": 0.15, "cohort": "1" * 64},
            )
            page.locator("#submit [name=basis]").select_option("generated")
            for name, value in study.items():
                page.locator(f"#submit [name={name}]").fill(str(value))
            page.locator("#submit [name=expiry]").evaluate(
                "(input)=>{input.value=new Date(Date.now()+86400000).toISOString().slice(0,16)}"
            )
            page.locator("#submit [name=measured]").evaluate(
                "(input)=>{input.value=new Date().toISOString().slice(0,19)}"
            )
            page.locator("#submit input[type=checkbox]").check()
            page.locator("#submit button[type=submit]").click()
            expect(page.locator(".detail-header .tag")).to_have_text("Pending")
            sign_in(page, reviewer)
            page.locator('[data-view="pending"]').click()
            page.locator('[data-action="approve"]').click()
            page.locator("#decision input").fill("Scope and terms checked")
            page.locator("#decision button[type=submit]").click()
            expect(page.locator("#clear")).to_be_visible()
            sign_in(page, sibling)
            page.get_by_role("button", name="Report internal trial").click()
            page.locator("#report [name=basis]").select_option("generated")
            for name, value in {**data, "gain": 0.13}.items():
                page.locator(f"#report [name={name}]").fill(str(value))
            page.locator("#report [name=measured]").evaluate(
                "(input)=>{input.value=new Date().toISOString().slice(0,19)}"
            )
            for box in page.locator("#report input[type=checkbox]").all():
                box.check()
            page.locator("#report button[type=submit]").click()
            expect(page.locator("figcaption")).to_contain_text("1 internal · 0 external")
            page.locator(".chart summary").click()
            expect(page.locator(".study").last).to_contain_text("Internal · lab")
            page.locator('[data-action="fit"]').click()
            page.locator("#fit button[type=submit]").click()
            expect(page.locator("#verdict")).to_contain_text("source you did not select")
            page.locator("#fit [name=bases][value=generated]").check()
            page.locator("#fit button[type=submit]").click()
            expect(page.locator("#verdict")).to_contain_text("Worth a local trial")
            page.locator("[name=min_replications]").fill("1")
            page.locator("#fit button[type=submit]").click()
            expect(page.locator("#verdict")).to_contain_text("Too few studies from outside")
            page.reload()
            expect(page.locator("#locked")).to_be_visible()
        assert not errors, errors
        browser.close()
    events = control(python, "events", store, "--limit", 1000)
    assert events[-1]["action"] == "withdraw" and info["sample"]
    assert control(python, "verify-log", store)["head"] == events[-1]["root"]
    return dict(
        engine="Chromium",
        flow="browse, fit, history, download, submit, review, report, retract, withdraw",
        initial=10,
        final=10,
        reports=11,
        synthetic=True,
        private="manual submission, review, internal report, outside minimum, reload",
        errors=errors,
        resolutions=[[1440, 1060], [390, 844], [1360, 1080]],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runtime", required=True, type=Path, help="Python with libRSI[server] installed"
    )
    parser.add_argument("--chromium", default=None, help="Path to a local Chromium executable")
    parser.add_argument("--screens", type=Path)
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(verify(parser.parse_args(), Path(tmp)), sort_keys=True))
