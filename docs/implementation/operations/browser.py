"""Focused browser checks against a disposable, installed libRSI.

Run python -B -m docs.implementation.operations.browser --cli /.../bin/librsi
--browser /usr/bin/chromium --output /tmp/observatory-review from the checkout.
Only the outer driver needs Playwright. The server and consumer use the selected
interpreter, a dedicated directory and no configured providers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import Page, Route, expect, sync_playwright

from ..observatory.browser import click, serve, shot, snapshot

ROOT = Path(__file__).resolve().parents[3]


def visit(page: Page, url: str, route: str = "overview") -> None:
    page.goto(url + "#" + route)
    expect(page.locator("main .loading")).to_have_count(0)
    expect(page.locator("#fault")).to_be_hidden()


@contextmanager
def consumer(cli: Path, home: Path, task: str | None = None):
    python = cli.with_name("python")
    folder = home / "app"
    env = {
        "HOME": str(home),
        "PATH": str(cli.parent) + os.pathsep + os.defpath,
        "LC_ALL": "C.UTF-8",
        "OPENBLAS_NUM_THREADS": "1",
    }
    with subprocess.Popen(
        [
            str(python),
            "-IB",
            str(Path(__file__).with_name("workspace_host.py")),
            task or str(folder),
        ],
        cwd=home,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:

        def next_state(command=""):
            assert proc.stdin and proc.stdout
            if command:
                print(command, file=proc.stdin, flush=True)
            return json.loads(proc.stdout.readline())

        try:
            yield next_state
            if task:
                import signal

                proc.send_signal(signal.SIGINT)
            assert proc.wait(timeout=10) == 0
        finally:
            if proc.stdin and task == "controls":
                proc.stdin.close()
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=15)


def learning_profile(cli: Path, home: Path, labels: Path | None = None) -> Path:
    profile = home / "adaptive"
    subprocess.run(
        [
            str(cli.with_name("python")),
            "-IB",
            str(ROOT / "examples/adaptive_strategy.py"),
            "--data-dir",
            str(profile),
            *(["--labels", str(labels)] if labels else []),
        ],
        cwd=home,
        env={"HOME": str(home), "LC_ALL": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1"},
        check=True,
        timeout=90,
        stdout=subprocess.DEVNULL,
    )
    return profile


def resize(page: Page, width: int) -> None:
    page.set_viewport_size({"width": width, "height": 840})


def workspace(page: Page, binary: Path, home: Path, folder: Path) -> None:
    writes: list[str] = []
    requests: list[str] = []

    def capture(req):
        requests.append(req.url)
        if req.method != "GET":
            writes.append(req.url)

    page.on("request", capture)

    with serve(binary, home, "--workspace", str(home / "empty")) as url:
        before = snapshot(home)
        page.route("**/api/status", lambda r: r.abort(), times=1)
        page.goto(url)
        expect(page.locator("main")).to_contain_text("Cannot load this view")
        click(page, "Try again")
        expect(page.locator("main")).to_contain_text("Connect your first application")
        shot(page, folder, "empty")
        resize(page, 360)
        shot(page, folder, "empty-mobile")
        click(page, "View connection options")
        expect(page.locator("dialog")).to_contain_text("--factory")
        page.keyboard.press("Escape")
        expect(page.get_by_role("button", name="View connection options")).to_be_focused()
        click(page, "Open navigation")
        click(page, "Investigations", link=True)
        expect(page.locator("#results")).to_contain_text("No application investigations yet")
        shot(page, folder, "empty-history-mobile")
        assert snapshot(home) == before
        resize(page, 1360)

    with (
        consumer(binary, home) as next_state,
        serve(binary, home, "--workspace", str(home / "app"), "--read-only") as url,
    ):
        recorded = next_state()["demo"]
        for route in ["overview", "runs", "findings", "network"]:
            visit(page, url, route)
            expect(page.locator("main")).not_to_contain_text("Shrink log archives")
            expect(page.locator("main a[href*='demo-']")).to_have_count(0)
        assert not any("mode=demo" in u or "/runs/example-" in u for u in requests)
        assert all("mode=live" in u for u in requests if "/api/runs?" in u)
        visit(page, url, "demo-history")
        demo_link = page.locator(f"main a[href='#run/{recorded}']")
        expect(demo_link).to_be_visible()
        demo_link.click()
        expect(page.locator("h1")).to_have_text("Shrink log archives")
        expect(page.locator("main [data-act=demo]")).to_have_count(0)
        visit(page, url)
        expect(page.locator("main")).to_contain_text("Connect your first application")
        state = next_state("attach")
        active = page.locator(f"main a[href='#run/{state['id']}']")
        failed = page.locator(f"main a[href='#run/{state['failure']}']")
        expect(active).to_contain_text("Measuring item totals", timeout=12000)
        expect(active.locator(".itemTitle")).to_have_text("Count items")
        expect(failed).to_be_visible()
        expect(page.locator("main")).not_to_contain_text("Private callback details")
        expect(page.locator("main")).not_to_contain_text("Shrink log archives")
        expect(page.locator("main .opRow")).to_have_count(5)
        shot(page, folder, "mixed")
        resize(page, 375)
        shot(page, folder, "mixed-mobile")
        active.focus()
        assert next_state("finish")["calls"] == 1
        expect(active).to_contain_text("Keep the current counter", timeout=12000)
        expect(active.locator(".itemTitle")).to_have_text("Count items")
        expect(active).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.locator("main")).to_contain_text("Keep the current counter")
        shot(page, folder, "consumer-mobile")
        resize(page, 1360)
        visit(page, url, "runs")
        expect(page.locator("main")).not_to_contain_text("Shrink log archives")
        expect(page.locator("#results a")).to_have_count(5)
        visit(page, url, "findings")
        expect(page.locator("main")).to_contain_text("Keep the current counter")
        expect(page.locator("main")).not_to_contain_text("Shrink log archives")

        # Each submission was independently reconciled with the private host
        # by the consumer. Inspect the app's records ahead of the paging case.
        for i, (run_id, receipt) in enumerate(state["trials"]):
            resize(page, (1360, 360, 850)[i])
            visit(page, url, "run/" + run_id)
            hero = page.locator(".traceHero")
            evidence = page.locator("#traceDetail")
            expect(hero).to_contain_text("No deployment")
            expect(evidence).to_contain_text("How the target was chosen")
            expect(evidence.locator(".trialEntry")).to_have_count(len(receipt["candidates"]))
            expect(evidence).not_to_contain_text("uploads")
            assert receipt["result"] is None if i == 2 else receipt["application_calls"] == 54
            if i == 2:
                expect(evidence.locator(".trialEntry.selected")).to_have_count(0)
                expect(evidence.locator(".trialEntry .tag").first).to_have_text("No grant")
                expect(hero).to_contain_text("No main trial")
                expect(hero).to_contain_text("Unreported")
            else:
                expect(evidence.locator(".trialEntry.selected")).to_contain_text(
                    f"Operation {receipt['selected']}"
                )
                expect(hero).to_contain_text(("Autonomous", "Explicit target")[i])
                expect(hero).to_contain_text(("+3,818", "-732")[i])
                expect(evidence).to_contain_text("307 uses")
            shot(page, folder, f"opportunity-{i}")
            click(page, "Measurements")
            expect(evidence).to_contain_text(receipt["decision_root"])
            if i == 2:
                expect(evidence).to_contain_text("No main comparison")
                expect(evidence.locator(".trialPair")).to_have_count(0)
            else:
                expect(evidence.locator(".trialPair")).to_have_count(3)
                expect(evidence).to_contain_text(("600 uses", "250 uses")[i])
                expect(evidence).to_contain_text("3982")
                if i:
                    expect(evidence).to_contain_text("Net return too low")
            shot(page, folder, f"opportunity-gates-{i}")
            data, text = exports(page)
            assert data["outcome"]["evidence"]["decision"] == receipt
            assert receipt["decision_root"] in text
            if i == 0:
                visit(page, url, "run/" + run_id + "?at=3")
                expect(hero).to_contain_text("Usage unconfirmed")
                expect(page.locator("main")).not_to_contain_text("3,818")
                prefix, before_result = exports(page, "Export through step 3")
                assert not prefix.get("outcome")
                assert receipt["result"]["result_root"] not in before_result

        resize(page, 1360)
        ids = next_state("history")["ids"]
        assert len(ids) == 103 and recorded not in ids
        visit(page, url, "runs")
        expect(page.locator("#results a")).to_have_count(100)
        click(page, "Load earlier records")
        expect(page.locator("#results a")).to_have_count(103)
        assert (
            page.locator("#results a").evaluate_all("anchors=>anchors.map(a=>a.hash.slice(5))")
            == ids
        )
        expect(page.get_by_role("button", name="Load earlier records")).to_have_count(0)
        visit(page, url, "demo-history")
        expect(page.locator("#results a")).to_have_count(1)

    profile = learning_profile(binary, home)
    before = snapshot(profile)
    with serve(
        binary, home, "--workspace", str(home / "empty"), "--read-only", "--watch", str(profile)
    ) as url:
        visit(page, url)
        row = page.locator("main a.opRow").first
        expect(row).to_contain_text("Change verified at pass end", timeout=12000)
        expect(row).to_contain_text("18 adapter calls")
        link = row.get_attribute("href")
        assert link and link.startswith("#run/native-")
        shot(page, folder, "watched")
        click(page, "All journals", link=True)
        expect(page.locator("#results")).to_contain_text("Runtime histories")
        visit(page, url, "findings?source=watched")
        expect(page.locator("#results")).to_contain_text("Change verified at pass end")
        page.locator("#search").fill("definitely no match")
        expect(page.locator("#results")).to_contain_text("No matching journals")
        page.locator("#search").fill("AdaptiveLoop")
        expect(page.locator(f"#results a[href='{link}']").first).to_be_visible()
        visit(page, url, link[1:])
        expect(page.locator("main")).to_contain_text("Change verified at pass end")
        expect(page.locator("main [data-act=cancel]")).to_have_count(0)
    assert before == snapshot(profile)
    assert not writes, writes
    assert all(u.startswith(("http://127.0.0.1:", "data:")) for u in requests)
    print(
        f"Verified workspace, history isolation and read-only navigation with {len(requests)} local requests, zero writes"
    )
    page.remove_listener("request", capture)
    # Provide the secure context needed by Web Crypto. Intercept just the
    # empty document, then load the unmodified archive and its inline CSP
    # with networking turned off. No dependency on file: URL support.
    blank = "http://127.0.0.1/empty-document"
    page.route(
        blank, lambda r: r.fulfill(body="<!doctype html>", content_type="text/html"), times=1
    )
    page.goto(blank)
    assert page.evaluate("isSecureContext && !!crypto.subtle")
    page.context.set_offline(True)
    requests.clear()
    page.on("request", capture)
    page.set_content((home / "offline.html").read_text(encoding="utf-8"))
    expect(page.locator("#pages>a")).to_have_count(1)
    click(page, "How a model wrote a ranking formula", link=True)
    expect(page.locator("#comparison")).to_have_value("1")
    page.evaluate("(id) => location.hash = 'run/' + id", recorded)
    expect(page.locator("h1")).to_have_text("Shrink log archives")
    expect(page.locator("main [data-act=demo]")).to_have_count(0)
    assert all(u.startswith(("file:", "data:")) for u in requests)
    page.remove_listener("request", capture)
    page.context.set_offline(False)
    print("Offline recording and study opened without HTTP")


def lessons(page: Page, binary: Path, home: Path, folder: Path) -> None:
    """Fresh runs must have their own approvals and opaque job IDs."""
    resize(page, 1360)
    source = home / "source"
    source.mkdir()
    (source / "sample.py").write_text("raise RuntimeError('must never execute')\n")
    observed = []

    def capture(req):
        observed.append((req.method, req.url, req.post_data))

    page.on("request", capture)
    with serve(binary, home, "--workspace", str(home / "lessons"), "--project", str(source)) as url:
        visit(page, url)
        click(page, "New investigation")
        expect(page.locator("#target option")).to_have_count(1)
        expect(page.locator("#target")).to_have_value("project")
        page.keyboard.press("Escape")
        visit(page, url, "demos")
        expect(page.locator("article[data-demo]")).to_have_count(12)
        expect(page.locator("article[data-demo=matching]")).to_contain_text(
            "Recover unmatched catalog entries"
        )
        shot(page, folder, "catalog")
        click(page, "Quick tour")
        tour = page.get_by_role("dialog")
        expect(tour.get_by_role("listitem")).to_have_count(4)
        expect(tour).to_contain_text("See a proposal change")
        tour.get_by_role("button", name="Review before running").first.click()
        expect(tour).to_contain_text("Batch database writes")
        expect(tour.get_by_role("button", name="Start new demonstration")).to_be_visible()
        page.keyboard.press("Escape")
        assert all(request[0] == "GET" for request in observed)
        for tile in page.locator("article[data-demo]").all():
            tile.locator("[data-act=detail]").click()
            dialog = page.locator("dialog")
            for title in (
                "Set by the host",
                "What libRSI can decide",
                "What to inspect",
                "Scope",
                "Maximum authorized",
                "No model calls",
            ):
                expect(dialog).to_contain_text(title)
            expect(dialog.locator("[data-act=launchDemo]")).to_be_visible()
            page.keyboard.press("Escape")
        click(page, "Try an example goal")
        expect(page.locator("#target option")).to_have_count(1)
        expect(page.locator("#target option").first).to_contain_text("Message classification")
        page.keyboard.press("Escape")
        clicked = page.locator("a[href='#run/example-archive']").first
        clicked.click()
        expect(page.locator("main")).to_contain_text("18 files of 8,000")
        expect(page.locator(".point")).to_have_count(9)
        expect(page.locator("main")).not_to_contain_text("Generated access logs")
        shot(page, folder, "compression")
        click(page, "Review saved steps")
        expect(page.locator("#scrub")).to_have_value("1")
        expect(page.locator(".point")).to_have_count(0)
        expect(page.locator("main")).not_to_contain_text("33.3%")
        click(page, "Next event")
        expect(page.locator("#scrub")).to_have_value("2")
        observed_steps = len(observed)
        visit(page, url, "run/example-archive?at=6")
        expect(page.locator("#scrub")).to_have_value("6")
        expect(page.locator(".point")).to_have_count(2)
        assert [
            u.split("?")[-1]
            for _, u, _ in observed[observed_steps:]
            if "/api/runs/example-archive" in u
        ] == ["through=6&include_count=true"]
        click(page, "Export through step 6")
        href = page.get_by_role("link", name="JSON snapshot").get_attribute("href")
        assert href and "through=6&revision=" in href
        snapshot_at = page.request.get(url.rstrip("/") + href).json()
        assert len(snapshot_at["events"]) == 6 and not snapshot_at["outcome"]
        page.keyboard.press("Escape")
        resize(page, 375)
        shot(page, folder, "saved-steps-mobile")
        click(page, "Show latest step")
        expect(page.locator(".point")).to_have_count(9)
        click(page, "Review a new run")
        expect(page.locator("dialog")).to_contain_text("18 files of 8,000")
        assert all(method == "GET" and u.startswith(url) for method, u, _ in observed)
        shot(page, folder, "consent-mobile")
        ids = set()
        for i in range(2):
            if i:
                click(page, "Review a new run")
            with page.expect_response(
                lambda r: r.url == url + "api/runs" and r.request.method == "POST", timeout=7000
            ) as sent:
                click(page, "Start new demonstration")
            receipt = sent.value
            assert receipt.ok, receipt.text()
            page.wait_for_url(url + "#run/" + receipt.json()["id"], timeout=5000)
            expect(page.locator("h1")).to_have_text("Shrink log archives")
            expect(page.locator(".decision")).to_contain_text("Qualified", timeout=25000)
            current = page.url.split("#run/")[-1]
            assert current.startswith("demo-") and current not in ids
            ids.add(current)
            assert (
                page.request.get(url + "api/runs/" + current).json()["usage"]["compute_units"]
                == 106
            )
        assert len(ids) == 2
        posts = [json.loads(body) for method, _, body in observed if method == "POST"]
        assert len(posts) == 2 and all(p["demo"] == "archive" for p in posts)
        assert len({p["submission"] for p in posts}) == 2
        visit(page, url)
        expect(page.locator("main")).not_to_contain_text("Shrink log archives")
        visit(page, url, "demo-history")
        expect(page.locator("#results a")).to_have_count(2)
    page.remove_listener("request", capture)
    print(
        "Verified 12 guided methods, separate targets, step URL, pinned JSON and two explicit launches"
    )


def retrieval(page: Page, binary: Path, home: Path, folder: Path) -> None:
    resize(page, 1360)
    requests = []

    def capture(req):
        requests.append((req.method, req.url))

    with serve(binary, home, "--workspace", str(home / "studies"), "--read-only") as url:
        page.on("request", capture)
        visit(page, url, "demos")
        click(page, "How a model wrote a ranking formula", link=True)
        expect(page.locator("#comparison")).to_have_value("1")
        expect(page.locator(".stageRead")).to_have_count(3)
        expect(page.locator(".stageRead").nth(1)).to_contain_text("Original instructions retained")
        expect(page.locator("main")).to_contain_text("95,222 input")
        expect(page.locator("main")).to_contain_text("Provider bill")
        expect(page.locator(".studyLead pre")).to_have_text("idf*tf/(tf+0.3+0.9*length)")
        assert page.locator(".studyRank progress").evaluate_all("els=>els.map(e=>e.value)") == [
            9,
            162,
            151,
            158,
        ]
        shot(page, folder, "retrieval")
        for i, expected in enumerate(((214, 82, 4), (51, 219, 30), (19, 254, 27), (53, 217, 30))):
            page.locator("#comparison").select_option(str(i))
            assert list(map(int, page.locator("#paired .splitScore b").all_inner_texts())) == list(
                expected
            )
        resize(page, 360)
        page.reload()
        expect(page.locator("#comparison")).to_have_value("3")
        shot(page, folder, "retrieval-mobile")
        assert all(m == "GET" and u.startswith(url) for m, u in requests)
        assert not any("connections" in u or "network" in u and "/api/" in u for _, u in requests)
        page.route(
            "**/assets/retrieval.json",
            lambda route: route.fulfill(
                status=200, body='{"partial":true}', content_type="application/json"
            ),
            times=1,
        )
        page.reload()
        expect(page.locator("#fault")).to_contain_text("could not be verified")
        expect(page.locator(".studyRank")).to_have_count(0)
        page.remove_listener("request", capture)
    print("Verified all archived retrieval comparisons, mobile reload and failure on altered bytes")


def journal(page: Page, url: str, kind: str) -> dict:
    """Use a single public aggregate, without a private host import in the viewer."""
    response = page.request.get(url + "api/native")
    assert response.ok, response.text()
    items = response.json()["journals"]
    [key] = [row["id"] for row in items if row["kind"] == kind]
    return page.request.get(url + "api/runs/" + key).json()


def exports(page: Page, label="Export evidence") -> tuple[dict, str]:
    click(page, label)
    expect(page.locator("dialog")).to_contain_text("Export report")
    data = []
    for name in ["JSON snapshot", "Text report"]:
        link = page.get_by_role("link", name=name).evaluate("a=>a.href")
        assert link and "revision=" in link and "through=" in link
        result = page.request.get(link)
        assert result.ok
        if name == "JSON snapshot":
            expect(page.locator("#exportHash")).to_have_text(
                hashlib.sha256(result.body()).hexdigest()
            )
        data.append(result.text())
    page.keyboard.press("Escape")
    return json.loads(data[0]), data[1]


def named_learning(page: Page, url: str, folder: Path, view: dict) -> None:
    """Follow the same journal while its index label acquires a checked result."""
    title = "Integer offset search"
    endpoint = url + "api/runs/" + view["id"]
    watched = page.locator(f"main a[href='#run/{view['id']}']")
    pending: list[Route] = []
    for width in (1360, 360):
        resize(page, width)
        for route in ("overview", "runs?source=watched"):
            page.route(endpoint, lambda read: pending.append(read), times=1)
            with page.expect_request(endpoint):
                visit(page, url, route)
            expect(watched).to_be_visible()
            # Hold one real checked read until the user has focused the index entry.
            expect(watched.get_by_text(title, exact=True)).to_be_visible()
            expect(watched).not_to_contain_text(view["outcome"]["title"])
            watched.focus()
            expect(watched).to_be_focused()
            assert len(pending) == 1
            pending.pop().continue_()
            expect(watched).to_contain_text(view["outcome"]["title"], timeout=12000)
            expect(watched).to_contain_text("18 adapter calls")
            expect(watched.get_by_text(title, exact=True)).to_be_visible()
            expect(watched).to_be_focused()
            shot(page, folder, f"named-{route.split('?')[0]}-{width}")
            page.keyboard.press("Enter")
            expect(page.locator("h1")).to_have_text(title)
            expect(page.locator(".traceHero")).to_contain_text("4.5 → 1.5")
    resize(page, 1360)


def learning(page: Page, binary: Path, home: Path, folder: Path) -> None:
    resize(page, 1360)
    viewer = home / "lesson-reader"
    viewer.mkdir()
    labels = home / "approved.json"
    profile = learning_profile(binary, viewer, labels)
    before = snapshot(profile)
    watched = ["--workspace", str(home / "viewer"), "--read-only", "--watch", str(profile)]
    with serve(binary, home, *watched) as url:
        record = journal(page, url, "learning")
    with serve(binary, home, *watched, "--labels", str(labels)) as url:
        view = journal(page, url, "learning")
        assert view["revision"] != record["revision"]
        named_learning(page, url, folder, view)
        route = "run/" + view["id"]
        visit(page, url, route)
        expect(page.locator(".traceHero")).to_contain_text("4.5 → 1.5")
        expect(page.locator(".traceHero")).to_contain_text("Verification repeated 2 shadow cases")
        expect(page.locator("#traceDetail")).to_contain_text(
            "Measurement receipts identify the stage"
        )
        expect(page.locator(".traceHero")).to_contain_text("Absolute error (distance units)")
        expect(page.locator("h1")).to_contain_text("Integer offset search")
        for text in [
            "Reduce the distance",
            "A local rule subtracts",
            "No model is called",
            "Try both offsets (+3 and +4)",
            "Try only the largest offset (+4)",
        ]:
            expect(page.locator("#traceDetail")).to_contain_text(text)
        expect(page.locator(".rankLine")).to_have_count(2)
        expect(page.locator(".rankLine").first).to_contain_text("Nominee")
        expect(page.locator(".rankLine").last).to_contain_text("Rank 2")
        expect(page.locator("#traceDetail")).to_contain_text("Independent review")
        expect(page.locator("#traceDetail")).to_contain_text("Host approval")
        expect(page.locator("main [data-act=cancel],main [data-act=pause]")).to_have_count(0)
        shot(page, folder, "adaptive-host")
        screen = next(e for e in view["events"] if e["evidence"].get("stage") == "selection")
        payload, report = exports(page)
        assert payload == view and screen["evidence"]["handoff_root"] in report
        assert "Screen  basis sole-leader" in report and "Absolute error (distance units)" in report
        measurements = page.get_by_role("button", name="Measurements", exact=True)
        measurements.focus()
        page.keyboard.press("Enter")
        expect(measurements).to_be_focused()
        expect(measurements).to_have_attribute("aria-pressed", "true")
        panel = page.locator(".checkRow").last
        expect(panel).to_contain_text("Minimum 0.5")
        panel.focus()
        page.keyboard.press("Space")
        expect(page.locator("dialog")).to_contain_text("2 wins")
        expect(page.locator("dialog")).to_contain_text("Student standard error")
        page.keyboard.press("Escape")
        expect(panel).to_be_focused()
        resize(page, 360)
        shot(page, folder, "adaptive-pairs-mobile")
        click(page, "Decision path")
        page.locator(".rankLine").first.scroll_into_view_if_needed()
        shot(page, folder, "adaptive-selection-mobile")
        stop = screen["seq"] - 1
        visit(page, url, route + "?at=" + str(stop))
        expect(page.locator("#scrub")).to_have_value(str(stop))
        expect(page.locator(".rankLine")).to_have_count(0)
        expect(page.locator("main")).not_to_contain_text("Verified at pass end")
        shortened, early = exports(page, f"Export through step {stop}")
        assert shortened["seq"] == stop and not shortened.get("outcome")
        for root in ("screen_root", "handoff_root"):
            assert screen["evidence"][root] not in early + json.dumps(shortened)
        click(page, "Show latest step")
        expect(page.locator(".rankLine")).to_have_count(2)
        resize(page, 1360)
        click(page, "Child history", link=True)
        expect(page.locator("h1")).not_to_contain_text("AdaptiveLoop")
        expect(page.locator("main")).to_contain_text("Observed workspace")
    assert before == snapshot(profile)
    print(
        "Verified the watched learning pass, annotated ranking, paired outcomes, keyboard, child, revision and prefix"
    )


def profiles(home: Path, name: str) -> Path:
    python = Path(os.environ.get("LIBRSI_REVIEW_PYTHON", ROOT / ".venv/bin/python"))
    destination = home / name
    subprocess.run(
        [
            str(python.absolute()),
            "-Bm",
            "docs.implementation.operations.browser_profiles",
            name,
            str(destination),
        ],
        cwd=ROOT,
        env={
            "HOME": str(home),
            "LC_ALL": "C.UTF-8",
            "OPENBLAS_NUM_THREADS": "1",
            "PATH": os.defpath,
        },
        check=True,
        timeout=180,
    )
    return destination


def reasoning(page: Page, binary: Path, home: Path, folder: Path) -> None:
    fixture = profiles(home, "reasoning")
    before = snapshot(fixture)
    resize(page, 1360)
    with serve(binary, home, "--read-only", "--watch", str(fixture / "debits")) as url:
        visit(page, url)
        page.locator(".opRow").filter(has_text="Evaluation only").first.click(timeout=12000)
        expect(page.locator("#traceDetail")).to_contain_text("Independent review")
        expect(page.locator("#traceDetail")).to_contain_text("accepted")
        expect(page.locator("#traceDetail")).not_to_contain_text("Recorded ·")
        expect(page.locator(".traceHero")).to_contain_text("Verification was not requested")
        expect(page.locator(".traceHero")).not_to_contain_text("in both panels")
        expect(page.locator(".traceHero")).not_to_contain_text("Verification repeated")
        click(page, "Costs & models")
        panel = page.locator("main .modelEvidence")
        for label in [
            "2 receipts",
            "164",
            "19 tokens",
            "17 tokens",
            "128 tokens",
            "estimated",
            "measured",
            "Fallback 1",
            "Reflection informed",
            "2 with recorded training scores",
        ]:
            expect(panel).to_contain_text(label)
        expect(panel.locator(".receipt")).to_have_count(3)
        shot(page, folder, "routing-debits")
        payload, text = exports(page)
        sends = [event for event in payload["events"] if event["kind"] == "routing"]
        assert len(sends) == 2 and payload["usage"]["tokens"] == 164
        assert text.count("Token debit  ") == 3 and not payload["outcome"]["approved"]
        assert "Verification was not requested" in text and "Matched in both panels" not in text
        assert all(e["evidence"]["request_root"] in text for e in sends)
        resize(page, 360)
        page.locator("[data-act=modelReceipt]").last.click()
        expect(page.locator("dialog")).to_contain_text("SHA-256")
        expect(page.locator("dialog")).to_contain_text("Attempt 2")
        shot(page, folder, "provider-mobile")
        page.keyboard.press("Escape")
        visit(page, url, "run/" + payload["id"] + "?at=" + str(sends[0]["seq"]))
        expect(page.locator("#scrub")).to_have_value(str(sends[0]["seq"]))
        click(page, "Costs & models")
        expect(panel.locator(".receipt")).to_have_count(1)
        expect(panel).to_contain_text("19 tokens")
        expect(panel).not_to_contain_text("Reflection informed")
        expect(panel).not_to_contain_text("128 tokens")
        click(page, "Decision path")
        click(page, "Previous pass", link=True)
        expect(page.locator(".traceHero")).to_contain_text("Failed")
    resize(page, 1360)
    with serve(binary, home, "--read-only", "--watch", str(fixture / "unknown")) as url:
        visit(page, url, "run/" + journal(page, url, "learning")["id"])
        expect(page.locator(".traceHero")).to_contain_text("A provider charge is uncertain")
        expect(page.locator(".traceHero")).to_contain_text(
            "No verification measurements are recorded"
        )
        expect(page.locator(".traceHero")).not_to_contain_text("Verification repeated")
        click(page, "Costs & models")
        for label in [
            "Cost retained",
            "Tokens retained",
            "(unknown)",
            "Unconfirmed",
            "Check charges",
        ]:
            expect(panel).to_contain_text(label)
        expect(panel).not_to_contain_text("(measured)")
        shot(page, folder, "provider-unknown")
    for name in ["optional", "withheld"]:
        with serve(binary, home, "--workspace", str(fixture / name / "runs"), "--read-only") as url:
            visit(page, url, "demo-history")
            page.locator("#results a").first.click()
            expect(panel).to_contain_text("1 receipt")
            expect(panel.locator(".receipt")).to_have_count(1)
            expect(panel).to_contain_text("42 tokens")
            if name == "optional":
                expect(panel).to_contain_text("Optional commentary after measurement")
                expect(panel).to_contain_text("Add fresh cases")
            else:
                expect(panel).to_contain_text("Output withheld")
                expect(panel).not_to_contain_text("Add fresh cases")
            details, text = exports(page)
            assert text.count("Token debit  42") == 1 and details["usage"]["tokens"] == 42
            pending = next(
                e["seq"]
                for e in details["events"]
                if e.get("evidence", {}).get("schema") == "librsi.model-request/v1"
            )
            visit(page, url, "run/" + details["id"] + "?at=" + str(pending))
            expect(page.locator("main")).to_contain_text("Model use unconfirmed")
            expect(page.locator("main")).not_to_contain_text("Add fresh cases")
    assert before == snapshot(fixture)
    with serve(binary, home, "--workspace", str(home / "providers")) as url:
        seen = []

        def record(req):
            seen.append((req.url, req.method, req.post_data))

        page.on("request", record)
        visit(page, url, "connections")
        expect(page.locator("main")).to_contain_text("Use Ollama locally")
        click(page, "Add Ollama")
        expect(page.locator("main")).to_contain_text("Check models")
        expect(page.locator("main")).to_contain_text("1 registered")
        resize(page, 360)
        shot(page, folder, "local-provider-mobile")
        assert all(u.startswith(url) for u, _, _ in seen)
        [write] = [json.loads(body) for _, method, body in seen if method == "POST"]
        assert write["action"] == "add" and write["provider"] == "ollama"
        page.remove_listener("request", record)
    print(
        "Verified reflection, fallback, attribution, uncertain and withheld outcomes, local provider setup with no model traffic"
    )


def controllers(page: Page, binary: Path, home: Path, folder: Path) -> None:
    source = profiles(home, "controllers")
    before = snapshot(source)
    resize(page, 1360)
    for index, kind, charge in [
        ("0", "Acquisition", 30),
        ("1", "Invention", 27),
        ("2", "Probe", 16),
    ]:
        with serve(binary, home, "--read-only", "--watch", str(source / index)) as url:
            view = journal(page, url, "session")
            route = "run/" + view["id"]
            visit(page, url, route)
            expect(page.locator(".traceHero")).to_contain_text("2 diagnostic")
            expect(page.locator(".traceHero")).to_contain_text(f"${charge}.00")
            choice = page.locator(".traceLine").first
            expect(choice).to_contain_text(kind)
            detail = page.locator("#traceDetail")
            if index == "2":
                expect(page.locator(".traceHero")).to_contain_text("None recorded")
                expect(detail).to_contain_text("No recommendation")
                expect(detail).to_contain_text("no further spend")
            else:
                expect(choice).to_contain_text("+0.14")
                expect(page.locator(".traceLine").nth(1)).to_contain_text("+0.09")
                expect(detail).to_contain_text("Target supported")
                expect(detail).to_contain_text("Matched development probes")
                expect(detail).to_contain_text("Saved active")
                expect(detail).to_contain_text("Baseline")
                expect(detail).to_contain_text("Too little comparable evidence")
            if index == "0":
                expect(choice).to_contain_text("$15.00 quoted")
                shot(page, folder, "discovery")
                click(page, "Costs & models")
                expect(detail).to_contain_text("Dollars 29")
                expect(detail).to_contain_text("Dollars 30")
                row = page.locator(".traceItem").filter(has_text="Acquire information")
                expect(row).to_contain_text("Dollars 3")
                row.click()
                expect(page.locator("dialog")).to_contain_text("Charge for this action")
                page.keyboard.press("Escape")
                downloaded, text = exports(page)
                assert view == downloaded and "quoted dollars 15" in text
                assert "At first target hit  dollars 29" in text and "audit supported yes" in text
                click(page, "Measurements")
                expect(detail).to_contain_text("0.94")
                resize(page, 360)
                shot(page, folder, "discovery-mobile")
                visit(page, url, route + "?at=" + str(view["seq"] - 1))
                expect(page.locator("#scrub")).to_have_value(str(view["seq"] - 1))
                expect(detail).not_to_contain_text("Choice at round")
                expect(page.locator("main")).not_to_contain_text("0.94")
                expect(page.locator("main")).not_to_contain_text("Target supported")
                expect(page.locator(".traceItem")).to_have_count(view["seq"] - 1)
                resize(page, 1360)
    with serve(binary, home, "--read-only", "--watch", str(source / "pending")) as url:
        view = journal(page, url, "session")
        visit(page, url, "run/" + view["id"])
        expect(page.locator(".traceHero")).to_contain_text("Cancelled")
        expect(page.locator(".traceHero")).to_contain_text("still unsettled")
        click(page, "Costs & models")
        expect(page.locator("#traceDetail")).to_contain_text("Awaiting charge")
        expect(page.locator("#traceDetail")).to_contain_text("Still reserved")
        expect(page.locator("#traceDetail")).to_contain_text("Dollars 8")
        _, text = exports(page)
        assert "Still reserved  dollars 8" in text
        shot(page, folder, "dispatched")
    assert before == snapshot(source)
    print(
        "Verified proposal sources, changing controller outputs, price vs spend, direct gates, protected prefix and cancelled reservation"
    )


def demonstration(page: Page, url: str, key: str) -> dict:
    visit(page, url, "demos")
    tile = page.locator(f"article[data-demo={key}]")
    tile.locator("[data-act=detail]").click()
    dialog = page.locator("dialog")
    expect(dialog).to_contain_text("What libRSI can decide")
    with page.expect_response(
        lambda r: r.url == url + "api/runs" and r.request.method == "POST"
    ) as received:
        click(page, "Recalculate from saved data" if key == "reuse" else "Start new demonstration")
    receipt = received.value
    assert receipt.ok, receipt.text()
    handle = receipt.json()["id"]
    assert handle.startswith("demo-")
    page.wait_for_url(url + "#run/" + handle)
    expect(page.locator("main .traceHero")).to_contain_text("Recorded decision", timeout=95000)
    payload, report = exports(page)
    assert payload["id"] == handle and payload["state"] == "completed" and payload["mode"] == "demo"
    assert payload["revision"] in report and payload["usage"]["model_calls"] == 0
    return payload


def intelligence(page: Page, binary: Path, home: Path, folder: Path) -> None:
    resize(page, 1360)
    jobs = home / "learning-examples"
    with serve(binary, home, "--workspace", str(jobs)) as url:
        payload = demonstration(page, url, "adaptive")
        assert payload["usage"]["evaluations"] == 28 and payload["usage"]["sqlite_commits"] == 182
        expect(page.locator(".traceHero")).to_contain_text("10 → 3")
        expect(page.locator(".traceHero")).to_contain_text("0 late rows")
        expect(page.locator(".passTitle")).to_have_count(2)
        expect(page.locator(".passTitle").first).to_contain_text("No useful improvement")
        expect(page.locator(".passTitle").last).to_contain_text("Verified")
        expect(page.locator("main")).to_contain_text("4 training runs missed")
        expect(page.locator("main")).to_contain_text("Try a timer")
        # Four candidates across the passes, but only three reached the screen.
        expect(page.locator(".learnSignals .traceLine")).to_have_count(4)
        retired = page.locator(".learnSignals .traceLine").nth(2)
        expect(retired).to_contain_text("Policy score 0.7")
        expect(retired).to_contain_text("1 neutral")
        expect(retired).to_contain_text("Experiment budget")
        expect(page.locator(".rankLine")).to_have_count(3)
        page.locator(".passTitle").last.evaluate("e=>e.scrollIntoView({block:'start'})")
        shot(page, folder, "sqlite-follow-up")
        first = next(e for e in payload["events"] if e["kind"] == "decision")
        visit(page, url, "run/" + payload["id"] + "?at=" + str(first["seq"]))
        expect(page.locator(".passTitle")).to_have_count(1)
        expect(page.locator(".traceHero")).to_contain_text("No candidate cleared selection")
        expect(page.locator("#traceDetail")).not_to_contain_text("4 training runs missed")
        saved, text = exports(page, f"Export through step {first['seq']}")
        assert not saved.get("outcome") and saved["usage"]["evaluations"] == 8
        assert "Approval root" not in text
        batches = demonstration(page, url, "matching")
        assert batches["usage"] == dict(evaluations=480, model_calls=0, cost_usd=0, scenario_usd=4)
        expect(page.locator(".traceHero")).to_contain_text("2 of 4 batches passed")
        expect(page.locator(".matchingBatch")).to_have_count(4)
        shot(page, folder, "matched")
        click(page, "Measurements")
        panels = page.locator(".matchingBatch")
        for i, expected in enumerate(
            [[4, 10, 6, 4, 10], [4, 6, 10, 4, 10], [4, 4, 4], [4, 10, 6, 4, 4]]
        ):
            bars = panels.nth(i).locator("progress")
            assert bars.evaluate_all("els=>els.map(e=>e.value)") == expected
            assert bars.evaluate_all(
                "els=>els.every(e=>e.max===12 && e.getAttribute('aria-label'))"
            )
        expect(panels.nth(2)).to_contain_text("No closing cases")
        expect(panels.last).to_contain_text("Missed target")
        panels.last.evaluate("e=>e.scrollIntoView({block:'center'})")
        shot(page, folder, "audit-reversal")
        resize(page, 360)
        panels.last.locator("summary").click()
        expect(panels.last).to_contain_text("Matched development probes")
        shot(page, folder, "batch-mobile")
        click(page, "Costs & models")
        expect(page.locator("#traceDetail")).to_contain_text("$3.00 quoted for the index")
        expect(page.locator("#traceDetail")).to_contain_text("$2.00 simulated charge")
        resize(page, 1360)
        one = next(e for e in batches["events"] if e["kind"] == "finding")
        visit(page, url, "run/" + batches["id"] + "?at=" + str(one["seq"]))
        expect(page.locator(".matchingBatch")).to_have_count(1)
        expect(page.locator("#traceDetail")).not_to_contain_text("Missed target")
        visit(page, url)
        expect(page.locator("main")).to_contain_text("Connect your first application")
        assert not page.request.get(url + "api/runs?mode=live").json()["runs"]
    before = snapshot(jobs)
    with serve(binary, home, "--workspace", str(jobs), "--read-only") as url:
        for record in (payload, batches):
            visit(page, url, "run/" + record["id"])
            expect(page.locator(".traceHero")).to_contain_text("Recorded decision")
            assert exports(page)[0] == record
    assert before == snapshot(jobs)
    print(
        "Verified fresh learning and discovery, early hold, changing choices, final reversal, measured bars and read-only restart"
    )


def branches(page: Page, binary: Path, home: Path, folder: Path) -> None:
    root = profiles(home, "branches")
    before = snapshot(root)
    resize(page, 1360)
    with serve(binary, home, "--read-only", "--watch", str(root / "ordinary")) as url:
        view = journal(page, url, "runtime")
        route = "run/" + view["id"]
        visit(page, url, route)
        expect(page.locator(".traceHero")).to_contain_text("1 supported finding")
        expect(page.locator("#traceDetail")).to_contain_text("Proposal score 0.9")
        expect(page.locator("#traceDetail")).to_contain_text("Support at or above")
        expect(page.locator("#traceDetail")).to_contain_text("Reject at or below")
        expect(page.locator("#traceDetail")).to_contain_text("Per unit of evidence weight")
        changes = page.locator(".scoreChanges .traceItem")
        expect(changes).to_have_count(2)
        expect(changes.first).to_contain_text("0.5 → 0.1")
        expect(changes.last).to_contain_text("0.5 → 0.9")
        comparisons = [
            e
            for e in view["events"]
            if e["evidence"].get("branch", {}).get("collection") == "collected"
        ]
        one, two = [e["evidence"]["branch"] for e in comparisons]
        first, second = [e["seq"] for e in comparisons]
        assert one["weights"] == {"counterexample": 2} and two["weights"] == {"support": 2}
        payload, report = exports(page)
        assert payload == view and view["outcome"]["evidence"]["decision"]["result_root"] in report
        assert (
            "counterexample  count 2 · weight 2" in report
            and "support  count 2 · weight 2" in report
        )
        assert all(e["root"] in report for e in one["evidence_items"] + two["evidence_items"])
        click(page, "Measurements")
        shot(page, folder, "branches")
        changes.first.click()
        expect(page.locator("dialog")).to_contain_text("Counterexample × 2 · weight 2")
        page.keyboard.press("Escape")
        visit(page, url, route + "?at=" + str(first - 1))
        expect(page.locator("#scrub")).to_have_value(str(first - 1))
        expect(changes).to_have_count(0)
        click(page, "Next event")
        expect(changes).to_have_count(1)
        prefix, text = exports(page, f"Export through step {first}")
        assert one["batch_root"] in text and two["batch_root"] not in text + json.dumps(prefix)
        assert second > first and not prefix.get("outcome")
    labels = home / "branches-labels.json"
    labels.write_text(
        json.dumps(
            {
                one["hypothesis_root"]: "First proposed explanation",
                one["experiment_root"]: "Reviewed experiment",
            }
        )
    )
    with serve(
        binary, home, "--watch", str(root / "ordinary"), "--labels", str(labels), "--read-only"
    ) as url:
        visit(page, url, route)
        expect(changes.first).to_contain_text("First proposed explanation")
        changes.first.click()
        expect(page.locator("dialog")).to_contain_text("Reviewed experiment")
        page.keyboard.press("Escape")
        visit(page, url, route + "?at=2")
        expect(page.locator("#scrub")).to_have_value("2")
        _, text = exports(page, "Export through step 2")
        assert "First proposed explanation" not in text and "Reviewed experiment" not in text
    resize(page, 360)
    for case in ("reuse", "unbound"):
        with serve(binary, home, "--read-only", "--watch", str(root / case)) as url:
            view = journal(page, url, "runtime")
            visit(page, url, "run/" + view["id"])
            if case == "reuse":
                expect(page.locator(".traceHero")).to_contain_text("3 reused")
                expect(page.locator(".tracePrior")).to_contain_text("Support × 3")
                expect(page.locator(".tracePrior")).to_contain_text("More references")
                shot(page, folder, "prior-mobile")
                _, report = exports(page)
                assert "Prior hypothesis  ordinal 1" in report and "support  count 3" in report
            else:
                expect(page.locator("#traceDetail")).to_contain_text("No saved list of hypotheses")
                expect(page.locator(".tracePrior")).to_have_count(0)
                expect(page.locator(".traceHero")).to_contain_text("Unknown")
    assert before == snapshot(root)
    print(
        "Verified hypothesis scoring and selection, bounded prior evidence, concealed labels and unavailable history"
    )


def trials(page: Page, binary: Path, home: Path, folder: Path) -> None:
    path = profiles(home, "trials")
    before = snapshot(path)
    for name in ("pages", "prior", "unknown"):
        with serve(binary, home, "--workspace", str(path / name), "--read-only") as url:
            runs = page.request.get(url + "api/runs?mode=live").json()["runs"]
            assert len(runs) == 1
            route = "run/" + runs[0]["id"]
            visit(page, url, route)
            expect(page.locator("main")).not_to_contain_text("private-")
            hero = page.locator(".traceHero")
            content = page.locator("#traceDetail")
            if name == "pages":
                expect(hero).to_contain_text("Operation 28")
                expect(content.locator(".trialEntry.selected")).to_contain_text("Operation 28")
                expect(content).to_contain_text("28 operations")
                resize(page, 360)
                options = page.get_by_label("Operation range")
                options.focus()
                page.keyboard.press("Home")
                expect(options).to_have_value("0")
                expect(options).to_be_focused()
                expect(content.locator(".trialEntry")).to_have_count(8)
                shot(page, folder, "ranking-mobile")
                click(page, "Measurements")
                expect(content).to_contain_text("40 comparisons")
                ranges = page.get_by_label("Comparison range")
                ranges.select_option("4")
                expect(content).to_contain_text("Panel 20 · Control 1")
                expect(content.locator(".trialPair")).to_have_count(9)
                shot(page, folder, "comparison-mobile")
                data, report = exports(page)
                assert data["outcome"]["evidence"]["page_counts"] == dict(
                    comparisons=40, candidates=28
                )
                assert "Panel 20 against control 1" in report and "private-" not in report
                visit(page, url, route + "?at=3")
                expect(content).to_contain_text("Showing 4 of 28")
                expect(content.locator(".trialEntry.selected")).to_contain_text("Operation 28")
                expect(content).not_to_contain_text("40 comparisons")
                resize(page, 1360)
            else:
                expect(hero).to_contain_text(
                    "Usage unconfirmed" if name == "unknown" else "No main trial"
                )
                click(page, "Costs & models")
                if name == "unknown":
                    expect(content).to_contain_text("Unconfirmed")
                    expect(
                        content.locator("dt", has_text="Application callbacks").locator("..")
                    ).to_contain_text("1")
                else:
                    expect(content).to_contain_text("Earlier pilot outside the supervised trial")
                shot(page, folder, "trial-" + name)
    assert snapshot(path) == before
    print(
        "Checked 28 operations, 40 comparisons, incomplete pages, earlier pilot and unknown invoice"
    )


def followup(page: Page, binary: Path, home: Path, folder: Path) -> None:
    active = home / "orders"
    observed = json.loads(
        subprocess.check_output(
            [
                str(binary.with_name("python")),
                "-IB",
                str(ROOT / "examples/observatory_followup.py"),
                "--workspace",
                str(active),
            ],
            cwd=home,
            env={"HOME": str(home), "LC_ALL": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1"},
            timeout=90,
        )
    )
    before = snapshot(active)
    writes = []
    page.on("request", lambda req: writes.append(req.url) if req.method != "GET" else None)
    with serve(binary, home, "--workspace", str(active), "--read-only") as url:
        for index, expected in enumerate(observed):
            resize(page, 360 if index else 1360)
            path = "run/" + expected["run"]
            visit(page, url, path)
            hero = page.locator(".traceHero")
            detail = page.locator("#traceDetail")
            expect(hero).to_contain_text("Realized impact is unknown")
            expect(hero).to_contain_text(("+610", "-1,438")[index])
            expect(detail).to_contain_text("+1,788")
            expect(detail).to_contain_text("+1,438")
            expect(detail).to_contain_text("512 forecast uses")
            expect(detail).to_contain_text("500 assumed uses")
            expect(detail).to_contain_text("Recomputed")
            source = page.get_by_role("link", name="Original recommendation")
            link = source.get_attribute("href")
            assert link and link.startswith("#run/" + expected["source"] + "?revision=")
            shot(page, folder, "followup-" + expected["reason"])
            click(page, "Measurements")
            expect(detail.locator(".trialPair")).to_have_count(index + 2)
            expect(detail).to_contain_text("1,188" if index else "1,140")
            if index:
                expect(detail).to_contain_text("Insufficient gain")
                expect(detail).to_contain_text("Added setting")
            shot(page, folder, "followup-checks-" + expected["reason"])
            data, report = exports(page)
            d = data["outcome"]["evidence"]["decision"]
            assert d["root"] == expected["root"] and not data["usage"]
            assert d["account"]["worst"] == expected["worst"] and link.endswith(
                d["source_revision"]
            )
            assert (
                d["account_root"] in report and report.count("Net after host charges") == index + 2
            )
            assert "realized impact unknown" in report and "deployment authorized no" in report
            assert "No resource totals recorded" in report
            visit(page, url, path + "?at=3")
            expect(detail).to_contain_text("Only the source")
            data, text = exports(page, "Export through step 3")
            assert (
                not data.get("outcome")
                and d["source_revision"] in text
                and d["account_root"] not in text
            )
            source.click()
            expect(page.locator("h1")).to_have_text("Application opportunity")
            data, _ = exports(page)
            assert data["revision"] == d["source_revision"] and data["id"] == expected["source"]
            page.goto(url + "#run/" + expected["source"] + "?revision=" + "a" * 64)
            expect(page.locator("main")).to_contain_text("Cannot load this view")
            expect(page.locator("main .traceHero")).to_have_count(0)
    assert before == snapshot(active)
    resize(page, 1360)
    path_cases = profiles(home, "later")
    before = snapshot(path_cases)
    seen = set()
    for case in ("many", "price", "stale", "pending"):
        with serve(binary, home, "--workspace", str(path_cases / case), "--read-only") as url:
            for entry in page.request.get(url + "api/runs?mode=live").json()["runs"]:
                if entry["plan"]["key"] != "application-followup":
                    continue
                visit(page, url, "run/" + entry["id"])
                data, text = exports(page)
                assert "private-" not in text
                if data["state"] == "failed":
                    expect(page.locator("main")).to_contain_text("No overall judgment")
                    assert text.count("Later comparison ") < 40 and not data["outcome"]
                    seen.add("withheld")
                    continue
                summary = data["outcome"]["evidence"]["decision"]
                reason = summary["reason"]
                seen.add((case, reason))
                expect(hero).to_contain_text(reason.capitalize())
                if case == "many":
                    click(page, "Measurements")
                    expect(detail).to_contain_text("40 comparisons")
                    assert text.count("Later comparison ") == 40
                    page.get_by_label("Comparison range").select_option("4")
                    expect(detail).to_contain_text("Panel 20")
                if case == "pending" or reason == "unpriced":
                    expect(hero).to_contain_text("Unconfirmed")
                    assert "No final host account" in text
                if case == "stale":
                    expect(detail).to_contain_text("original conditions changed")
                    assert summary["account"]["accepted"] and data["outcome"]["decision"] == "hold"
    assert seen == {
        "withheld",
        ("many", "supported"),
        ("price", "supported"),
        ("price", "hold"),
        ("price", "unpriced"),
        ("stale", "stale"),
        ("pending", "pending"),
        ("pending", "cancelled"),
    }
    assert not writes and snapshot(path_cases) == before
    print(
        "Checked two price histories, pinned source, hold, stale input, partial work, 40 comparisons and withdrawal"
    )


def accounts(page: Page, binary: Path, home: Path, folder: Path) -> None:
    location = profiles(home, "accounts")
    before = snapshot(location)
    for name, scope, detail in [
        ("large", "invocation", "9,007,199,254,740,993"),
        ("old", "legacy-account", "Historical balance excluded"),
        ("lost", "interrupted", "Call count and cost are unknown"),
        ("ambiguous", "unattributed", "No separate debit could be assigned"),
    ]:
        with serve(binary, home, "--read-only", "--watch", str(location / name)) as url:
            rows = page.request.get(url + "api/native").json()["journals"]
            candidates = [
                page.request.get(url + "api/runs/" + row["id"]).json()
                for row in rows
                if row["kind"] == "learning"
            ]
            [run] = [
                r
                for r in candidates
                if any(e["evidence"].get("reasoning_usage_scope") == scope for e in r["events"])
            ]
            resize(page, 360 if name in ("large", "lost") else 1300)
            visit(page, url, "run/" + run["id"])
            if name != "large":
                expect(page.locator(".traceHero")).to_contain_text(
                    "A reasoning charge is uncertain"
                )
            click(page, "Costs & models")
            expect(page.locator("#traceDetail")).to_contain_text(detail)
            data, text = exports(page)
            assert data["usage"] == run["usage"]
            assert "reasoning usage scope " + scope in text
            if name == "large":
                expect(page.locator(".budget")).not_to_contain_text("740,992")
                assert (
                    data["usage"]["compute_units"] == 2**53 + 1 and data["usage"]["memory_mb"] == 7
                )
                assert "compute_units  9007199254740993" in text
                click(page, "All resources")
                expect(page.locator("dialog")).to_contain_text(detail)
                page.keyboard.press("Escape")
            else:
                assert not data["usage"] and "Missing amounts are unknown" in text
            shot(page, folder, "account-" + name)
    assert snapshot(location) == before
    print(
        "Checked exact large integers, memory peak, shared historical balances, interruption and unknown charges"
    )


def mapping(page: Page, binary: Path, home: Path, folder: Path) -> None:
    project = home / "inventory"
    project.mkdir()
    captions = home / "captions.json"
    captions.write_text(
        json.dumps(
            {
                "orders:match": "Match order records",
                "orders:first": "Choose the earliest match",
                "orders:run": "Order lookup",
                "node:.:script:bench": "Batch benchmark",
            }
        )
    )
    code = project / "orders.py"
    code.write_text("""from pathlib import Path
Path(__file__).with_name("executed").touch()
raise RuntimeError("No imports")
def match(keys, records):
    return [row for key in keys for row in records if row == key]
def first(values):
    return sorted(values)[0]
def run(keys, records):
    return first(match(keys, records))
""")
    (project / "package.json").write_text(
        '{"name":"hidden-name","scripts":{"bench":"node private.js"}}'
    )
    (project / "pyproject.toml").write_text('[project.scripts]\norders="orders:run"')
    (project / "test_orders.py").write_text(
        "from orders import run\ndef test_order(): assert run([34125],[34125])==34125\n"
    )
    before = snapshot(project)
    calls = []
    page.on("request", lambda req: calls.append(req))
    options = ("--workspace", str(home / "store"), "--read-only")
    with serve(binary, home, *options) as url:
        visit(page, url, "map")
        expect(page.locator("main")).to_contain_text("No application map attached")
        expect(page.locator("#pages a[href='#map']")).to_have_count(0)
        assert not any("application-map" in r.url for r in calls)
    with serve(
        binary, home, *options, "--map-project", str(project), "--map-labels", str(captions)
    ) as url:
        visit(page, url)
        expect(page.locator("main")).to_contain_text("Your application map is ready")
        assert not any("application-map" in r.url for r in calls)
        click(page, "Open application map", link=True)
        main = page.locator("main")
        expect(main).to_contain_text("Match order records")
        expect(main).to_contain_text("Full sort for one item")
        expect(main.locator(".mapEntry")).to_have_count(3)
        expect(main).not_to_contain_text("34125")
        expect(main.locator("[data-act=new]")).to_have_count(0)
        shot(page, folder, "application-map")
        target = page.get_by_role("link", name="Export map JSON")
        saved = page.request.get(target.evaluate("el=>el.href")).json()
        assert not saved["execution_authorized"] and saved["measured"] is None
        assert saved["counts"] == dict(
            components=4, entries=1, leads=3, manifests=1, benchmarks=1, tests=1
        )
        assert "private.js" not in json.dumps(saved)
        tab = page.get_by_role("button", name="Observed demand")
        tab.focus()
        page.keyboard.press("Enter")
        expect(tab).to_be_focused()
        expect(main).to_contain_text("No activity window supplied")
        click(page, "Components")
        expect(main.locator(".mapEntry")).to_have_count(4)
        expect(main).to_contain_text("Batch benchmark")
        (project / "new.py").write_text("def later(rows): return sorted(rows)[-1]")
        page.reload()
        expect(main).to_contain_text("Match order records")
        assert page.request.get(url + "api/application-map").json() == saved
        assert len([r for r in calls if "api/application-map" in r.url]) == 2
        resize(page, 360)
        page.get_by_text("Limits and provenance").click()
        shot(page, folder, "application-map-mobile")
        assert not page.request.get(url + "api/runs").json()["runs"]
    with consumer(binary, home, "counters") as source:
        url = source()["url"]
        visit(page, url, "map")
        expect(main.locator(".mapEntry")).to_have_count(4)
        click(page, "Observed demand")
        expect(main.locator(".mapEntry")).to_have_count(2)
        for value in ("60% of elapsed time", "60% of work", "dropped 9 calls", "3 outer calls"):
            expect(main).to_contain_text(value)
        main.locator(".mapEntry summary").last.click()
        expect(main.locator(".mapEntry").last).to_contain_text(
            "All recorded calls5", use_inner_text=False
        )
        shot(page, folder, "application-demand")
        resize(page, 1360)
        shot(page, folder, "application-counters")
    empty = home / "empty"
    empty.mkdir()
    with serve(binary, home, *options, "--map-project", str(empty)) as url:
        visit(page, url, "map")
        expect(main).to_contain_text("No recognized functions")
        click(page, "Measurement leads")
        expect(main).to_contain_text("no supported patterns")
    assert {k: v for k, v in snapshot(project).items() if k != "new.py"} == before
    assert all(r.method == "GET" for r in calls)
    print(
        "Checked static leads, distinct activity denominators, empty and absent maps without invocation"
    )


def decisions(page: Page, binary: Path, home: Path, folder: Path) -> None:
    location = profiles(home, "decisions")
    before = snapshot(location)
    for name, terms, report_marker in [
        (
            "learner",
            [
                "The policy changed the default",
                "Unassisted default",
                "Past attempts",
                "Evidence groups",
            ],
            "support 3",
        ),
        (
            "fallback",
            ["pinned revision was unavailable", "Unassisted default"],
            "revision_unavailable",
        ),
        (
            "abstain",
            ["Too little matching history", "default was retained"],
            "insufficient_overlap",
        ),
        (
            "dispute",
            ["Disputed", "remains open", "Development only", "Dollars 3"],
            "Actual  unknown",
        ),
        (
            "later",
            ["8 of 8 initial failures", "Operational", "Dollars 2", "Complete panel"],
            "distinct fixes 8",
        ),
        (
            "confound",
            ["control produced an unexpected effect", "2 of 8 initial failures"],
            "status confounded",
        ),
        ("paired", ["Paired intervals", "0.109077"], "uncertainty paired"),
        ("quantile", ["comparison of distributions"], "requires_distributional_contrast"),
    ]:
        with serve(binary, home, "--read-only", "--watch", str(location / name)) as url:
            rows = page.request.get(url + "api/native").json()["journals"]
            key = next(x["id"] for x in rows if x["kind"] == "session")
            resize(page, 360 if name in ("later", "dispute", "fallback") else 1360)
            visit(page, url, "run/" + key)
            view = page.locator("#traceDetail")
            for term in terms:
                expect(view).to_contain_text(term)
            data, text = exports(page)
            assert report_marker in text and "private-" not in text
            if name == "later":
                assert "recommended round 1" in text and "audit supported no" in text
                d = data["outcome"]["evidence"]["decision"]
                assert d["recommendation_round"] == 3 and d["inquiry"]["round"] == 3
                expect(page.locator(".traceHero")).to_contain_text("closing audit did not support")
            if name == "dispute":
                assert "status disputed" in text and "pending yes" in text
                expect(page.locator(".traceHero")).to_contain_text("unsettled")
            shot(page, folder, "discovery-" + name)
            if name in ("learner", "later", "dispute"):
                through = str(data["seq"] - 1)
                visit(page, url, "run/" + key + "?at=" + through)
                expect(view).not_to_contain_text(terms[0])
                _, early = exports(page, "Export through step " + through)
                assert (
                    report_marker not in early
                    or name == "dispute"
                    and "Latest information request" not in early
                )
    assert snapshot(location) == before
    print(
        "Verified default changes, unavailable and abstained policies, disputed information, probe contrasts, reversal and saved prefixes"
    )


def workers(page: Page, binary: Path, home: Path, folder: Path) -> None:
    resize(page, 1360)
    requests = []
    original = (Path(__file__).parent / "generation" / "typed-result.json").read_bytes()
    saved = json.loads(original)

    def capture(req):
        requests.append((req.method, req.url))

    with serve(binary, home, "--workspace", str(home / "workers"), "--read-only") as url:
        visit(page, url, "demos")
        page.on("request", capture)
        click(page, "Why two model proposals were held", link=True)
        expect(page.locator("#workerPanel")).to_have_value("ordinary")
        assert page.request.get(url + "assets/workers.json").body() == original
        assert page.locator(".workerTotal meter").evaluate_all("els=>els.map(e=>e.value)") == [
            240,
            240,
            86,
            149,
        ]
        expect(page.locator("main")).to_contain_text("2,701 of 6,782")
        expect(page.locator("main")).to_contain_text("29.646 s of 30 s")
        expect(page.locator("main")).to_contain_text("648 pairs")
        shot(page, folder, "worker-proposals")
        gates = saved["model"]["gate_criteria"] + saved["direct"]["gate_criteria"]
        expect(page.locator(".workerCheck")).to_have_count(len(gates))
        for i, gate in enumerate(gates):
            row = page.locator(".workerCheck").nth(i)
            row.locator("summary").first.press("Enter")
            expect(row).to_contain_text(f"Lower bound {round(gate['effect_lower'], 3):g}")
            assert json.loads(row.locator("pre").text_content()) == gate
            if i == 1:
                expect(row).to_contain_text("1, 2, 4, 8")
                shot(page, folder, "worker-lower-bound")
            row.locator("summary").first.press("Enter")
        policies = [saved["direct"]["external"], saved["model"]["external"], saved["unchanged"]]
        policies += [
            p["external"] for name in ("model", "direct") for p in saved[name]["proposals"]
        ]
        for i, pair in enumerate([(4, 8), (1, 1), (1, 1), (2, 2), (3, 4), (6, 6), (4, 8)]):
            page.locator("#workerPolicy").select_option(str(i))
            for mode in ("ordinary", "shifted"):
                page.locator("#workerPanel").select_option(mode)
                current = policies[i][mode]
                expect(page.locator("#workerBatches")).to_contain_text(
                    f"{current['loss']} points lost"
                )
                if i == 0 and mode == "ordinary":
                    page.locator(".workerTable summary").press("Enter")
                    shot(page, folder, "worker-costs")
                expected = []
                for group, start in enumerate((1, 5)):
                    for n in range(start, start + 5):
                        for limit in (3, 6, 10):
                            signal = group ^ (mode == "shifted")
                            ask = pair[signal]
                            served = min(ask, limit)
                            idle = max(0, served - n)
                            missed = max(0, n - served)
                            expected.append(
                                list(
                                    map(
                                        str,
                                        [
                                            ["Quiet", "Busy"][group],
                                            ["Quiet", "Busy"][signal],
                                            n,
                                            limit,
                                            ask,
                                            served,
                                            missed,
                                            idle,
                                            idle + 2 * missed,
                                        ],
                                    )
                                )
                            )
                observed = page.locator(".workerTable tbody tr").evaluate_all(
                    "els => els.map(el=>[...el.cells].map(td=>td.lastChild.textContent))"
                )
                assert observed == expected
                assert sum(int(row[-1]) for row in observed) == current["loss"]
        resize(page, 360)
        page.reload()
        expect(page.locator("#workerPanel")).to_have_value("shifted")
        expect(page.locator("#workerPolicy")).to_have_value("6")
        expect(page.locator("#workerBatches")).to_contain_text("53 missed × 2 + 43 idle")
        page.locator(".workerTable summary").press("Enter")
        region = page.get_by_role("region", name="Batch calculations", exact=False)
        expect(region.get_by_role("row")).to_have_count(31)
        assert region.evaluate("el=>el.scrollWidth===el.clientWidth")
        shot(page, folder, "worker-batches-mobile")
        page.route(
            "**/assets/workers.json",
            lambda route: route.fulfill(
                status=200,
                body=original.replace(b'"verified"', b'"held"'),
                content_type="application/json",
            ),
            times=1,
        )
        page.reload()
        expect(page.locator("#fault")).to_contain_text("could not be verified")
        expect(page.locator(".workerTotal")).to_have_count(0)
        assert all(m == "GET" and u.startswith(url) for m, u in requests)
        assert all(u.split("/api/")[-1] == "status" for m, u in requests if "/api/" in u)
        page.remove_listener("request", capture)
    print("Verified immutable receipt, seven gates, 420 assignments, mobile and no dispatch")


def targets(page: Page, binary: Path, home: Path, folder: Path) -> None:
    fixture = profiles(home, "targets")
    before = snapshot(fixture)
    writes = []

    def check(request):
        if request.method != "GET":
            writes.append(request.method)

    page.on("request", check)
    examples = {
        "veto": [
            "tied Grid search",
            "24 evaluations within total",
            "Selector versus grid",
            "qualification lower bound Unmeasured",
            "322",
        ],
        "passed": [
            "Selector qualified for this investigation",
            "72 evaluations within total",
            "Prior studies",
            "Baseline at completion",
        ],
        "held": ["Estimated benefit falls short against Grid", "0 evaluations within total"],
        "nested": [
            "Selector depth 2",
            "26 evaluations including deeper work",
            "55 evaluations within total",
            "recommendation only",
        ],
        "pending": [
            "An evaluation is unsettled",
            "1 evaluation within total",
            "Target",
            "Unconfirmed",
        ],
        "weighted": [
            "47 requests across 24 distinct cases",
            "23 wins",
            "1 failed frequency check",
            "-2.06383 per request",
        ],
        "constraint": ["violated a hard rule on 1 metric"],
        "protected": ["Protected objective 2 required a gain", "1 missed threshold"],
        "governed": [
            "The host adopted a verified change",
            "Inspect matching AdaptiveLoop pass",
            "13",
        ],
    }
    for name, expected in examples.items():
        resize(page, 1360)
        with serve(binary, home, "--read-only", "--watch", str(fixture / name)) as url:
            items = page.request.get(url + "api/native").json()["journals"]
            key = next(o["id"] for o in items if o["kind"] == "investigation")
            route = "run/" + key
            view = page.request.get(url + "api/runs/" + key).json()
            visit(page, url, route)
            main = page.locator("main")
            for phrase in expected:
                expect(main).to_contain_text(phrase)
            expect(main).not_to_contain_text("undefined")
            result = view["events"][-1]["evidence"]["decision"]
            downloaded, report = exports(page)
            assert view == downloaded
            assert "account_sensitive" not in report + json.dumps(downloaded)
            if name == "veto":
                assert result["recursion"]["controls"][0]["development_gain"] == 0
                shot(page, folder, "grid-tie")
                click(page, "Measurements")
                page.locator(".traceItem").first.press("Enter")
                expect(page.locator("dialog")).to_contain_text("Expected reward")
                page.keyboard.press("Escape")
            if name == "passed":
                assert result["recursion"]["repayment"]["net"] == 22
                click(page, "Costs & models")
                expect(main).to_contain_text("Estimated net after checks")
                expect(main).to_contain_text("22")
                expect(main).to_contain_text("Actual future value is unknown")
                shot(page, folder, "estimated-reuse")
                stop = next(
                    e["seq"]
                    for e in view["events"]
                    if e["evidence"].get("stage") == "selector-development"
                )
                visit(page, url, route + "?at=" + str(stop))
                expect(main).not_to_contain_text("Selector qualified")
                partial, text = exports(page, f"Export through step {stop}")
                assert not partial.get("outcome")
                assert result["recursion"]["study_root"] not in text + json.dumps(partial)
            if name == "weighted":
                assert "requests 47" in report and "failed metrics 1" in report
                shot(page, folder, "frequency-veto")
                click(page, "Measurements")
            resize(page, 360)
            if name == "weighted":
                main.get_by_text(
                    "Protected objective 2 · Higher is better", exact=True
                ).first.scroll_into_view_if_needed()
            shot(page, folder, "target-" + name + "-mobile")
            if name == "governed":
                assert result["native_root"] in report and result["learning_journal"] in report
                click(page, "Inspect matching AdaptiveLoop pass", link=True)
                expect(main).to_contain_text("Change verified at pass end")
                client, summary = exports(page)
                assert client["id"] == result["learning_journal"]
                assert (
                    client["events"][-1]["evidence"]["decision"]["result_root"]
                    == result["native_root"]
                )
                assert result["native_root"] in summary
                bad = page.url.replace(result["native_root"], "0" * 64)
                page.goto(bad)
                expect(page.locator("#fault")).to_contain_text("does not match")
                expect(page.locator(".traceHero")).to_have_count(0)
                visit(page, url, route + "?at=" + str(view["seq"] - 1))
                expect(main).not_to_contain_text("Inspect matching AdaptiveLoop pass")
    assert snapshot(fixture) == before and not writes
    page.remove_listener("request", check)
    print(
        "Verified 9 watched investigations, protected and recursive decisions, held prefixes and pass identity"
    )


def comparisons(page: Page, binary: Path, home: Path, folder: Path) -> None:
    with serve(binary, home, "--workspace", str(home / "comparisons")) as url:
        main = page.locator("main")
        for key in ["recursion", "reuse", "cartons", "network"]:
            resize(page, 1360)
            payload = demonstration(page, url, key)
            run = "run/" + payload["id"]
            downloaded, text = exports(page)
            assert payload == downloaded
            events = payload["events"]
            expect(main).not_to_contain_text("undefined")
            shot(page, folder, key + "-evidence")
            if key == "reuse":
                assert text.count("Net advantage · ") == 40 and "declined setup calls 504" in text
                assert text.count("Free learning minus stressed ") == 20
                archived = [e for e in events if e.get("evidence", {}).get("aggregate_root")]
                for event in archived:
                    row = event["evidence"]
                    page.locator("#traffic").select_option(row["regime"])
                    for price in ("nominal", "stress"):
                        page.locator("#prices").select_option(price)
                        measures = page.locator(".forestRow")
                        expect(measures).to_have_count(10)
                        for i, name in enumerate(
                            (
                                "original",
                                "reinvest",
                                "expert",
                                "leader",
                                "pair",
                                "cover",
                                "nearest",
                                "neighbors",
                                "neighbors3",
                                "unchanged",
                            )
                        ):
                            entry = row["contrasts"][name][price]
                            shown = measures.nth(i)
                            numbers = shown.locator(".forestScore")
                            assert (
                                abs(float(numbers.locator("b").inner_text()) - entry["mean"])
                                <= 0.00051
                            )
                            endpoints = list(
                                map(float, numbers.locator("small").inner_text().split(" to "))
                            )
                            assert all(
                                abs(x - entry[k]) < 0.00051
                                for x, k in zip(endpoints, ("lower", "upper"), strict=True)
                            )
                            verdict = (
                                "Cleared"
                                if entry["lower"] > 0.25
                                else "Alternative won"
                                if entry["upper"] < 0
                                else "Held"
                            )
                            expect(numbers).to_contain_text(verdict)
                            assert shown.locator("summary svg[aria-hidden=true]").count() >= 1
                page.reload()
                expect(page.locator("#prices")).to_have_value("stress")
                expect(page.locator("#traffic")).to_have_value("shifted")
                page.locator(".forest").evaluate(
                    "el=>window.scrollBy(0,el.getBoundingClientRect().top-172)"
                )
                shot(page, folder, "all-controls")
                resize(page, 360)
                check = page.locator(".sensitivity")
                check.locator("summary").press("Enter")
                expect(check).to_contain_text("-2.446")
                expect(check).to_contain_text("12.082")
                expect(check).to_contain_text("Even free learning")
                check.scroll_into_view_if_needed()
                shot(page, folder, "price-bound")
                entry = page.locator(".forestRow").nth(3)
                entry.locator("summary").press("Enter")
                expect(entry).to_contain_text("4,032 including 0")
                expect(entry).to_contain_text("Charge · higher cost")
                shot(page, folder, "one-cheap-control")
                position = archived[0]["seq"]
                visit(page, url, run + f"?at={position}&traffic=shifted")
                expect(page.locator("#traffic option")).to_have_count(1)
                expect(page.locator("#traffic")).to_have_value("ordinary")
                expect(page.locator(".sensitivity")).to_contain_text("-1.368")
                _, early = exports(page, f"Export through step {position}")
                assert (
                    early.count("Net advantage · ") == 20
                    and archived[1]["evidence"]["aggregate_root"] not in early
                )
            elif key == "network":
                assert payload["usage"]["evaluations"] == 3308
                assert text.count("Cumulative window") >= 4
                assert "revoked yes" in text and "renewal denied yes" in text
                assert "external reports 0" in text and "advice permitted yes" in text
                expect(main).to_contain_text("After the shift")
                expect(main).to_contain_text("-91.58 pp")
                expect(main).to_contain_text("Advised · Value per weight")
                expect(main).to_contain_text("Fallback · Highest value")
                page.locator("button[data-act=exchanges]").click()
                expect(page.locator("dialog")).to_contain_text("A withdrew the lesson")
                page.keyboard.press("Escape")
                resize(page, 360)
                click(page, "Measurements")
                expect(main).to_contain_text("Prepaid measurements")
                shot(page, folder, key + "-charges")
                grant = next(
                    e["seq"] for e in events if e.get("evidence", {}).get("advice_permitted")
                )
                visit(page, url, run + "?at=" + str(grant))
                expect(page.locator(".traceHero")).to_contain_text("Advice only")
                expect(main).not_to_contain_text("-91.58")
                expect(main).not_to_contain_text("Fallback · Highest value")
            elif key == "recursion":
                assert "checks 0 · max checks 48" in text and "first -0.2" in text
                assert text.count("Search study  ") == 4 and payload["usage"]["evaluations"] == 122
                expect(main).to_contain_text("Over a single check")
                expect(main).to_contain_text("Estimated future uses")
                expect(main).to_contain_text("0 of 48")
                resize(page, 360)
                click(page, "Costs & models")
                expect(main).to_contain_text("Count the original history once")
            elif key == "cartons":
                assert text.count("Construction  route") == 4 and "duplicates 8" in text
                assert "selected offset 5" in text and "undo checked yes" in text
                assert "original checks 6" in text
                expect(main).to_contain_text("Restoration checked")
                expect(main).to_contain_text("No search generated it")
                expect(main).to_contain_text("96 units")
                resize(page, 360)
                click(page, "Measurements")
                main.get_by_text("What each stage cost").nth(1).press("Enter")
                expect(main).to_contain_text("Stage charges are included")
            shot(page, folder, key + "-evidence-mobile")
            print("Compared journal, report and mobile evidence for", key)


def observations(page: Page, binary: Path, home: Path, folder: Path) -> None:
    path = profiles(home, "observations")
    before = snapshot(path)
    with serve(binary, home, "--workspace", str(path), "--read-only") as url:
        runs = page.request.get(url + "api/runs?mode=live").json()["runs"]
        visit(page, url, "run/" + runs[0]["id"])
        plot = page.locator(".chart")
        expect(page.locator(".stat").first.locator("b")).to_have_text("1")
        expect(plot.locator(".measure")).to_have_count(4)
        expect(plot).to_contain_text("3.1e-9")
        expect(plot).to_contain_text("Baseline")
        expect(plot).not_to_contain_text("Rejected")
        expect(plot.locator("[data-v=gain]")).to_have_count(0)
        expect(plot.locator("#metric option")).to_have_text(
            [
                "Wait_time · s · lower is better",
                "Wait_time · s · higher is better",
                "Wait_time · ns · lower is better",
            ]
        )
        shot(page, folder, "observations")
        point = plot.locator(".measure").first
        point.focus()
        page.keyboard.press("Enter")
        expect(page.locator("dialog")).to_contain_text("3.1e-9 s")
        page.keyboard.press("Escape")
        expect(point).to_be_focused()
        resize(page, 360)
        choose = plot.locator("#metric")
        choose.focus()
        page.keyboard.press("ArrowDown")
        expect(choose).to_be_focused()
        expect(plot).to_contain_text("-1.234567891234567")
        shot(page, folder, "observations-mobile")
        click(page, "Resources")
        point = plot.locator(".point").nth(2)
        point.focus()
        expect(plot.locator("#tip")).to_contain_text("Panel 3")
        page.keyboard.press("Space")
        expect(page.locator("dialog")).to_contain_text("Panel 3")
        page.keyboard.press("Escape")
        expect(point).to_be_focused()
        choose.select_option("seconds")
        assert "NaN" not in plot.inner_html()
        click(page, "View data")
        expect(page.locator("dialog")).to_contain_text("1e-310")
        page.keyboard.press("Escape")
        _, text = exports(page)
        assert text.count("Observation  Wait_time") == 6 and "3.1e-09 s" in text
        visit(page, url, "run/example-archive")
        click(page, "Size saved")
        expect(plot.locator(".point")).to_have_count(9)
        expect(plot).to_contain_text("same 10 files")
        shot(page, folder, "archive-comparison")
    assert snapshot(path) == before
    print(
        "Verified unrelated panels, shared labels, precision, keyboard navigation and the paired archive"
    )


def panels(page: Page, binary: Path, home: Path, folder: Path) -> None:
    path = home / "telemetry"
    program = home / "app_payloads.py"
    program.write_bytes((ROOT / "examples/observatory_payloads.py").read_bytes())

    def client(*flags):
        return json.loads(
            subprocess.check_output(
                [
                    str(binary.with_name("python")),
                    "-IB",
                    str(program),
                    "--workspace",
                    str(path),
                    *flags,
                ],
                cwd=home,
                env={
                    "HOME": str(home),
                    "PATH": os.defpath,
                    "LC_ALL": "C.UTF-8",
                    "OPENBLAS_NUM_THREADS": "1",
                },
                text=True,
            )
        )

    original = client()
    before = snapshot(path)
    repeated = client("--verify")
    assert original == dict(repeated, verified=False) and repeated["verified"]
    with serve(binary, home, "--workspace", str(path), "--read-only") as url:
        route = "run/" + original["id"]
        resize(page, 1400)
        visit(page, url, route)
        hero = page.locator(".traceHero")
        expect(hero).to_contain_text("Keep compact JSON")
        expect(hero).to_contain_text("+496 bytes")
        result = page.locator(".comparisonPanel")
        expect(result).to_contain_text("4 of 12 cases failed")
        expect(result.locator(".panelGains").first.locator("b")).to_have_text(
            ["+840 bytes", "+496 bytes"]
        )
        expect(result.locator(".panelGains").first.locator("span")).to_have_text(
            ["Indented JSON", "Compact JSON"]
        )
        expect(result).to_contain_text("Veto")
        expect(result).to_contain_text("-33.333 pp")
        expect(result).to_contain_text("66.667%")
        widths = result.locator("progress").evaluate_all(
            "nodes=>nodes.map(n=>n.getBoundingClientRect().width)"
        )
        assert len(widths) == 6 and min(widths) == max(widths) > 80
        shot(page, folder, "telemetry")
        click(page, "Measurements")
        expect(result).to_have_count(2)
        expect(result.first).to_contain_text("Qualified")
        expect(result.first.locator(".panelMetric").first.locator(".tag.green")).to_have_text(
            "Reference target met"
        )
        expect(result.last).to_contain_text("Infeasible")
        shot(page, folder, "telemetry-both")
        resize(page, 360)
        shot(page, folder, "telemetry-narrow")
        click(page, "Inspect panel · 6")
        dialog = page.locator("dialog")
        expect(dialog).to_contain_text("Gain vs reference840")
        expect(dialog).to_contain_text("Gain vs active496")
        expect(dialog).to_contain_text("0.6666666666666666")
        expect(dialog).to_contain_text("verify_comparison")
        shot(page, folder, "telemetry-proof")
        page.keyboard.press("Escape")
        click(page, "Costs & models")
        expect(page.locator(".budget")).to_contain_text("72 / 72")
        expect(page.locator(".budget")).to_contain_text("Model calls")
        page.locator("#metric").select_option("round_trips")
        expect(page.locator(".point")).to_have_count(2)
        data, text = exports(page)
        assert data["revision"] == original["revision"]
        assert data["outcome"] == original["outcome"]
        assert "increment 496" in text and "failed cases 4" in text
        assert "batch-1-" not in json.dumps(data)
        visit(page, url, route + "?at=4")
        expect(hero).to_contain_text("Qualified")
        expect(hero).not_to_contain_text("Recorded decision")
        expect(page.locator("main")).not_to_contain_text("Readings with optional fields")
        early, report = exports(page, "Export through step 4")
        assert early["usage"] == {"round_trips": 36} and early["outcome"] is None
        assert "failed cases 4" not in report
    assert before == snapshot(path)
    print(
        "Reproduced two ordinary panels, distinct comparator gains, veto, accurate bar lengths and scoped reports"
    )


def controls(page: Page, binary: Path, home: Path, folder: Path) -> None:
    """Delay control receipts behind a poll. The viewer must not move backwards."""
    with consumer(binary, home, "controls") as source:
        meta = source()
        url = meta["url"]
        endpoint = url + "api/runs/" + meta["id"]
        visit(page, url, "run/" + meta["id"])
        live = page.locator(".decision")
        expect(live).to_contain_text("Reading item 1")
        held = []

        def delay(route):
            receipt = route.fetch()
            assert receipt.ok
            held.append((route, receipt))

        def dispatch(name):
            click(page, name)
            for _ in range(500):
                if held:
                    return
                page.wait_for_timeout(10)
            raise AssertionError("No control receipt")

        def release():
            route, response = held.pop()
            with page.expect_response(lambda r: r.url == endpoint + "/control"):
                route.fulfill(response=response)
            page.wait_for_timeout(95)

        page.route(endpoint + "/control", delay, times=1)
        dispatch("Pause")
        assert held[0][1].json()["state"] == "pausing"
        assert source("finish") == dict(read=1)
        expect(live).to_contain_text("Paused before another operation")
        # The next GET has already acknowledged the pause. Keep this state
        # visible even when the original control finally returns.
        page.route(endpoint, lambda r: r.abort())
        release()
        assert "Paused before another operation" in live.inner_text(), live.inner_text()
        resume = page.get_by_role("button", name="Resume", exact=True)
        expect(page.locator("#fault")).to_contain_text("stale")
        expect(resume).to_be_disabled()
        expect(page.get_by_role("button", name="Cancel", exact=True)).to_be_enabled()
        shot(page, folder, "control-stale")
        page.unroute(endpoint)
        expect(page.locator("#fault")).to_be_hidden()
        expect(resume).to_be_enabled()
        click(page, "Resume")
        expect(live).to_contain_text("Reading item 2")
        resize(page, 375)
        inspect = page.locator("#activity .listItem").first
        target = inspect.get_attribute("data-v")
        inspect.focus()
        page.keyboard.press("Enter")
        expect(page.locator("dialog")).to_contain_text("Reading item 2")
        # Feed a status with an incompatible prefix through a disposable
        # browser response. Neither the displayed evidence nor the journal
        # should change. The dialog must surface the stale warning too.
        incompatible = page.request.get(endpoint).json()
        incompatible["events"][-1]["revision"] = "a" * 64
        incompatible["revision"] = "a" * 64
        incompatible["events"][-1]["title"] = "Unrelated record"
        page.route(endpoint, lambda r: r.fulfill(json=incompatible))
        expect(page.locator("#connectionWarning")).to_contain_text("stale")
        expect(page.locator("#connectionWarning")).to_be_visible()
        expect(page.locator("#fault")).to_contain_text("differs")
        expect(live).to_contain_text("Reading item 2")
        page.unroute(endpoint)
        expect(page.locator("#connectionWarning")).to_be_hidden()
        assert source("finish") == dict(read=2)
        expect(live).to_contain_text("Reading item 3")
        expect(page.locator("dialog")).to_contain_text("Reading item 2")
        page.keyboard.press("Escape")
        expect(page.locator(f'#activity [data-v="{target}"]')).to_be_focused()
        page.route(endpoint + "/control", delay, times=1)
        dispatch("Cancel")
        assert held[0][1].json()["state"] == "cancelling"
        expect(live).to_contain_text("Waiting for work already dispatched")
        assert source("finish") == dict(read=3)
        expect(live).to_contain_text("Investigation cancelled")
        release()
        assert "Investigation cancelled" in live.inner_text()
        expect(page.locator("[data-act=cancel]")).to_have_count(0)
        shot(page, folder, "control-cancelled")
        current = page.request.get(endpoint).json()
        receipt, _ = exports(page)
        assert (
            current["state"] == "cancelled"
            and current["usage"] == {"evaluations": 3}
            and current == receipt
        )
        assert [e["title"] for e in current["events"] if e["kind"] == "experiment"] == [
            "Read item 1",
            "Read item 2",
            "Read item 3",
        ]
        print(
            "Verified pause, resume, stale recovery, keyboard focus and cancellation with two delayed control responses"
        )


def _applications(binary: Path, home: Path) -> tuple[Path, Path, Path, str, dict]:
    """An ordinary application and a separately instrumented AdaptiveLoop."""
    labels = home / "display.json"
    watched = learning_profile(binary, home, labels)
    workspace = home / "application"
    host = home / "application.py"
    host.write_bytes((ROOT / "examples/observatory_payloads.py").read_bytes())
    env = {"HOME": str(home), "PATH": os.defpath, "LC_ALL": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1"}
    app = json.loads(
        subprocess.check_output(
            [str(binary.with_name("python")), "-IB", str(host), "--workspace", str(workspace)],
            env=env,
            cwd=home,
        )
    )
    return workspace, watched, labels, app["id"], env


def downloads(page: Page, binary: Path, home: Path, folder: Path) -> None:
    """Check actual downloaded bytes through the installed entry point."""
    workspace, watched, labels, app_id, env = _applications(binary, home)
    live = ["--workspace", str(workspace)]
    native = ["--watch", str(watched), "--labels", str(labels)]
    before = snapshot(workspace), snapshot(watched)
    with serve(binary, home, "--read-only", *live, *native) as url:
        history = journal(page, url, "learning")
        for source, key, n, size in (
            (native, history["id"], None, 1360),
            (native, history["id"], 2, 375),
            (live, app_id, None, 1360),
            (live, app_id, 3, 375),
        ):
            resize(page, size)
            visit(page, url, "run/" + key + (f"?at={n}" if n else ""))
            click(page, f"Export through step {n}" if n else "Export evidence")
            expect(page.locator("#exportHash")).to_be_visible()
            dialog = page.get_by_role("dialog")
            dialog.get_by_text("Check this file", exact=True).click()
            prefix = key.split("-")[0]
            sha = page.locator("#exportHash").inner_text()
            assert len(sha) == 64
            with page.expect_download() as downloaded:
                dialog.get_by_role("link", name="JSON snapshot").click()
            download = downloaded.value
            output = home / download.suggested_filename
            download.save_as(output)
            raw = output.read_bytes()
            doc = json.loads(raw)
            assert hashlib.sha256(raw).hexdigest() == sha
            assert doc["id"] == key and doc["seq"] == (n if n else len(doc["events"]))
            assert bool(doc["outcome"]) == (n is None)
            command = ["verify-export", output.name, "--sha256", sha]
            expect(dialog.locator("pre")).to_have_text("librsi " + " ".join(command))
            text = subprocess.check_output([str(binary), *command, *source], env=env, cwd=home)
            receipt = json.loads(text)
            assert (
                receipt["through"] == doc["seq"]
                and receipt["matched_sha256"]
                and receipt["revision"] == doc["revision"]
            )
            assert receipt["matched_source"] == ("workspace" if source == live else "native")
            assert receipt["event_hashes"] == (0 if source == native else doc["seq"])
            assert dialog.evaluate("d=>d.scrollWidth<=d.clientWidth")
            shot(page, folder, f"check-{prefix}-{size}")
            page.keyboard.press("Escape")
    assert before == (snapshot(workspace), snapshot(watched))
    print(
        "Matched four native and supervised downloads to the displayed SHA-256 and the unchanged original journals"
    )


def rounds(page: Page, binary: Path, home: Path, folder: Path) -> None:
    location = profiles(home, "rounds")
    before = snapshot(location)
    for name in ("long", "parallel"):
        with serve(binary, home, "--read-only", "--watch", str(location / name)) as url:
            data = journal(page, url, "session")
            route = "run/" + data["id"]
            details = page.locator(".roundItem")
            for width in (1360, 360):
                resize(page, width)
                visit(page, url, route)
                first = page.locator('.roundItem[data-round="1"]')
                expect(first).to_contain_text("Recommended")
                first.locator("summary").focus()
                page.keyboard.press("Enter")
                if name == "parallel":
                    expect(first).to_contain_text("Baseline arm · 1")
                    expect(first).to_contain_text("Challenger arm · 2")
                    expect(first).to_contain_text("Joined result · 3")
                    expect(first).to_contain_text("Dollars 3")
                    first.get_by_role("button", name="Joined result · 3").click()
                    expect(page.locator("dialog")).to_contain_text(data["events"][2]["title"])
                    page.keyboard.press("Escape")
                else:
                    expect(first).to_contain_text("Closing audit · 27")
                    expect(first).to_contain_text("Dollars 10")
                    second = page.locator('.roundItem[data-round="2"]')
                    second.locator("summary").focus()
                    page.keyboard.press("Enter")
                    for label in (
                        "Unqualified",
                        "Confirmation · Rejected",
                        "0.8 → 0.92",
                        "Dollars 9",
                    ):
                        expect(second).to_contain_text(label)
                    expect(second.get_by_role("button")).to_have_count(2)
                    second.get_by_role("button", name="Confirmation · 5").click()
                    expect(page.locator("dialog")).to_contain_text(data["events"][4]["title"])
                    page.keyboard.press("Escape")
                shot(page, folder, f"rounds-{name}-{width}")
                if name == "long":
                    pager = page.locator("#trace-table-round")
                    pager.focus()
                    page.keyboard.press("ArrowDown")
                    expect(details).to_have_count(1)
                    expect(details).to_contain_text("Round 9")
                    expect(pager).to_be_focused()
                    page.keyboard.press("ArrowUp")
                    expect(details).to_have_count(8)
                doc, text = exports(page)
                assert doc == data
                assert "private-key" not in text and "0.751983" not in json.dumps(doc)
                if name == "long":
                    assert "Saved comparisons  9 of 9 rounds" in text
                    assert "Receipts by step  search 4 · confirmation 5" in text
                else:
                    assert "baseline 1 · challenger 2 · search 3" in text
                visit(page, url, route + "?at=" + str(doc["seq"] - 1))
                expect(details).to_have_count(0)
                earlier, text = exports(page, f"Export through step {doc['seq'] - 1}")
                assert (
                    "round_history" not in json.dumps(earlier) and "Saved comparisons" not in text
                )
    assert snapshot(location) == before


def interrupted(page: Page, binary: Path, home: Path, folder: Path) -> None:
    path = profiles(home, "interrupted")
    before = snapshot(path)
    with serve(binary, home, "--read-only", "--watch", str(path)) as url:
        view = journal(page, url, "learning")
        assert view["usage"] == {"adapter_calls": 16}
        (gate,) = [
            e for e in view["events"] if e["evidence"].get("stage") == "incomplete-comparison"
        ]
        route = "run/" + view["id"]
        for width in (1360, 360):
            resize(page, width)
            visit(page, url, route)
            hero = page.locator(".traceHero")
            notice = page.locator("#traceDetail")
            expect(hero).to_contain_text("2 planned shadow cases, 0")
            expect(hero).not_to_contain_text("Verification repeated 2")
            expect(hero).to_contain_text("1 failure included")
            expect(hero).to_contain_text("earlier strategy was restored")
            for section in ("Decision path", "Measurements", "Costs & models"):
                click(page, section)
                expect(notice).to_contain_text("Saved calls without an assessment")
                button = (
                    notice.locator("button")
                    .filter(has_text="1 successful · 1 failed · 4 planned")
                    .last
                )
                button.click()
                expect(page.locator("dialog")).to_contain_text("No assessment is bound")
                page.keyboard.press("Escape")
            shot(page, folder, f"incomplete-verification-{width}")
            doc, text = exports(page)
            assert doc == view and "private-" not in text and "private-" not in json.dumps(doc)
            assert "Planned panel overlap  2 cases. Matched in both panels  0." in text
            assert "phase verification · successful 1 · failed 1 · expected 4" in text
            assert "measurement binding stage-v1" in text
            assert "adapter failures 1" in text and "repeated cases 2" not in text
            through = gate["seq"] - 1
            visit(page, url, route + "?at=" + str(through))
            early, prefix = exports(page, "Export through step " + str(through))
            assert early["usage"] == {"adapter_calls": 14} and "adapter failures" not in prefix
            expect(hero).not_to_contain_text("1 failure included")
            assert "No pass assessment" not in prefix and "incomplete-comparison" not in json.dumps(
                early
            )
    assert before == snapshot(path)


def economics(page: Page, binary: Path, home: Path, folder: Path) -> None:
    from .recursion.packet_pilot import sample

    program = home / "inspect_pilot.py"
    program.write_bytes((ROOT / "examples/reuse_observer.py").read_bytes())
    low_cost = [
        dict(
            terms=dict(
                panel="Fixed test observations",
                unit="credits",
                valuation="Illustrative scores at one credit per call.",
                scope="one-test",
                price=1,
                assignments={k: [k] for k in ("left", "right", "middle")},
            ),
            outcomes=[
                dict(scope="one-test", stream=s, arm=a, changes={s: v}, evaluations=n, setup=setup)
                for s in ("left", "right", "middle")
                for a, v, n, setup in (
                    ("recursive", 10, 2, 1),
                    ("original", 1, 1, 0),
                    ("reinvest", 4, 2, 0),
                )
            ],
        )
    ]
    margin = 2**53
    roster = {s: [f"{s}-0", f"{s}-1"] for s in ("left", "right", "middle")}
    precision = [
        dict(
            terms=dict(
                panel="Exact accounting test",
                unit="units",
                valuation="An illustrative fractional charge on a large value.",
                scope="precision",
                price=0.125,
                minimum_net=margin,
                assignments=roster,
                direct_controls=["private/control"],
                public_arms={"private/control": "Fixed"},
            ),
            outcomes=[
                dict(
                    scope="precision",
                    stream=s,
                    arm=a,
                    changes=dict.fromkeys(jobs, gain),
                    evaluations=0 if a == "private/control" else 2,
                    other_cost=1.75 if a == "private/control" else 0,
                    job_evaluations=dict.fromkeys(jobs, 0) if a == "private/control" else None,
                )
                for s, jobs in roster.items()
                for a, gain in (
                    ("recursive", margin),
                    ("original", 0),
                    ("reinvest", 0),
                    ("private/control", 1),
                )
            ],
        )
    ]
    for label, panels, expected in (
        ("packets", sample(), "hold"),
        ("fixed", low_cost, "review"),
        ("precision", precision, "hold"),
    ):
        path = home / label
        inp = path.with_suffix(".json")
        inp.write_text(json.dumps(panels))

        def client(*flags, path=path, inp=inp):
            return json.loads(
                subprocess.check_output(
                    [
                        str(binary.with_name("python")),
                        "-IB",
                        str(program),
                        "--workspace",
                        str(path),
                        "--receipts",
                        str(inp),
                        *flags,
                    ],
                    cwd=home,
                    text=True,
                    env={
                        "HOME": str(home),
                        "PATH": os.defpath,
                        "LC_ALL": "C.UTF-8",
                        "OPENBLAS_NUM_THREADS": "1",
                    },
                )
            )

        result = client()
        assert result["decision"] == expected
        before = snapshot(path)
        assert client("--verify") == dict(result, verified=True)
        with serve(binary, home, "--workspace", str(path), "--read-only") as url:
            route = "run/" + result["id"]
            resize(page, 1400)
            visit(page, url, route)
            hero = page.locator(".traceHero")
            decision = page.locator(".comparisonPanel")
            if label == "packets":
                expect(hero).to_contain_text("Keep the current approach")
                expect(decision).to_contain_text("48 protected losses")
                expect(decision.locator(".forestRow")).to_have_count(4)
                raw = decision.locator(".forestRow").last
                expect(raw).to_contain_text("Send raw bytes")
                raw.locator(":scope > summary").focus()
                page.keyboard.press("Enter")
                expect(raw).to_contain_text("Higher charges")
                expect(raw).to_contain_text("0 / 0 / 12")
                shot(page, folder, "pilot-limits")
                click(page, "Measurements")
                expect(decision).to_have_count(2)
                expect(decision.first).to_contain_text("Counter packets")
                expect(decision.last).to_contain_text("Uncorrelated")
                resize(page, 360)
                decision.last.locator(".sensitivity > summary").click()
                expect(decision.last).to_contain_text(
                    "Even free learning misses the target against Send raw bytes"
                )
                shot(page, folder, "pilot-sensitivity")
                click(page, "Inspect pilot · 4")
                proof = page.locator("dialog")
                expect(proof).to_contain_text("verify_reuse")
                expect(proof).to_contain_text("Matched histories12")
                shot(page, folder, "pilot-terms")
                page.keyboard.press("Escape")
                click(page, "Costs & models")
                expect(page.locator(".budget")).to_contain_text("2 / 2")
                expect(page.locator("#traceDetail")).to_contain_text("Of which setup48")
                shot(page, folder, "pilot-bills")
                data, report = exports(page)
                assert data["revision"] == result["revision"] and data["usage"] == dict(
                    assessments=2, evaluations=0, model_calls=0
                )
                assert "violations 48" in report and "pilot bills" in report.lower()
                assert "device-" not in json.dumps(data) and "channel-" not in report
                visit(page, url, route + "?at=3")
                expect(hero).to_contain_text("Counter packets")
                expect(page.locator("main")).not_to_contain_text("Uncorrelated bytes")
                early, text = exports(page, "Export through step 3")
                assert early["usage"]["assessments"] == 1 and early["outcome"] is None
                assert "Uncorrelated bytes" not in text and "violations 48" not in text
                assert data["events"][3]["evidence"]["evidence_root"] not in json.dumps(early)
            elif label == "precision":
                expect(hero).to_contain_text("Keep the current approach")
                expect(decision).to_contain_text("No surcharges were supplied")
                expect(hero).to_contain_text("≈")
                expect(decision).not_to_contain_text("Higher charges")
                section = decision.locator(".sensitivity")
                section.locator("summary").click()
                line = section.locator("dl > div")
                expect(line.nth(0)).to_contain_text(f"Exact ratio {8 * margin + 1}/8")
                expect(line.nth(0)).not_to_contain_text("Still short")
                expect(line.nth(2)).to_contain_text(f"Still short · Exact ratio {8 * margin - 1}/8")
                resize(page, 360)
                shot(page, folder, "pilot-price-precision")
                click(page, "Costs & models")
                first = page.locator("#traceDetail details[open]").first
                first.get_by_text("Exact ratios", exact=True).click()
                expect(first).to_contain_text(f"{8 * margin - 1}/8")
                shot(page, folder, "pilot-bill-precision")
                data, report = exports(page)
                assert (
                    f"Exact ratio {8 * margin + 1}/8" in report
                    and "private/control" not in json.dumps(data)
                )
                assert data["events"][2]["evidence"]["schema"] == "librsi.reuse-comparison/v2"
            else:
                expect(hero).to_contain_text("Review the bounded pilot")
                expect(decision).to_contain_text("Supported for this horizon")
                expect(decision).to_contain_text("checks the mean only")
                expect(decision.locator(".forestRow.win")).to_have_count(3)
                shot(page, folder, "pilot-supported")
                resize(page, 360)
                click(page, "Inspect pilot · 3")
                expect(page.locator("dialog")).to_contain_text("Mean only")
                page.keyboard.press("Escape")
                data, report = exports(page)
                assert data["outcome"]["active"] == "No change" and "supported yes" in report
        assert before == snapshot(path)
    print(
        "Verified retained host pilots, price limits, protected veto, scoped exports and support without deployment"
    )


def chronology(page: Page, binary: Path, home: Path, folder: Path) -> None:
    path = profiles(home, "chronology")
    before = snapshot(path)
    with serve(binary, home, "--read-only", "--watch", str(path)) as url:
        for width in (1380, 360):
            resize(page, width)
            visit(page, url)
            rows = page.locator(".opRow")
            expect(rows).to_have_count(2)
            expect(rows.first).to_contain_text("Pass 2")
            expect(rows.first).to_contain_text("Investigation failed")
            expect(rows.last).to_contain_text("Pass 1")
            expect(rows.last).to_contain_text("No supported revision")
            expect(
                page.locator(".stat").filter(has_text="Needs attention").locator("b")
            ).to_have_text("1")
            shot(page, folder, f"observed-pass-order-{width}")
            rows.first.click()
            expect(page.locator(".traceHero")).to_contain_text("Investigation failed")
            doc, text = exports(page)
            assert doc["events"][-1]["evidence"]["decision"]["sequence"] == 2
            assert doc["outcome"]["decision"] == "failed"
            assert "private-" not in text and "private-" not in json.dumps(doc)
    assert snapshot(path) == before


def portable(page: Page, binary: Path, home: Path, folder: Path) -> None:
    """Review application downloads after the real server has closed."""
    home = home / "copies"
    home.mkdir()
    workspace, watched, labels, app_id, _ = _applications(binary, home)
    before = snapshot(home)
    checks = []
    with serve(
        binary,
        home,
        "--read-only",
        "--workspace",
        str(workspace),
        "--watch",
        str(watched),
        "--labels",
        str(labels),
    ) as url:
        history = journal(page, url, "learning")
        native = history["id"]
        root = history["outcome"]["evidence"]["decision"]["result_root"]
        for key, n, size in (
            (native, None, 1360),
            (native, 2, 360),
            (app_id, None, 360),
            (app_id, 3, 1360),
        ):
            resize(page, size)
            visit(page, url, "run/" + key + (f"?at={n}" if n else ""))
            click(page, f"Export through step {n}" if n else "Export evidence")
            dialog = page.get_by_role("dialog")
            link = dialog.get_by_role("link", name="JSON snapshot").evaluate("a=>a.href")
            raw = page.request.get(link).body()
            digest = hashlib.sha256(raw).hexdigest()
            expect(page.locator("#exportHash")).to_have_text(digest)
            with page.expect_download() as received:
                dialog.get_by_role("link", name="Interactive copy").click()
            file = received.value
            step = json.loads(raw)["seq"]
            assert (n is None or step == n) and file.suggested_filename == f"{key}-{step}.html"
            html = file.path().read_text(encoding="utf-8")
            assert (app_id if key == native else native) not in html
            assert (root in html) == (key == native and n is None)
            checks.append((key, step, size, html, digest, raw))
            page.keyboard.press("Escape")
    assert before == snapshot(home)
    problems = []
    browser = page.context.browser
    assert browser is not None
    for key, step, size, html, digest, raw in checks:
        context = browser.new_context(
            viewport={"width": size, "height": 840}, reduced_motion="reduce", accept_downloads=True
        )
        try:
            view = context.new_page()
            view.set_default_timeout(5000)
            blank = "http://127.0.0.1/blank"
            view.route(
                blank,
                lambda route: route.fulfill(
                    body='<!doctype html><link rel="icon" href="data:,">', content_type="text/html"
                ),
                times=1,
            )
            view.goto(blank)
            context.set_offline(True)
            context.on(
                "request",
                lambda r: (
                    problems.append(r.url) if not r.url.startswith(("data:", "blob:")) else None
                ),
            )
            view.on("pageerror", lambda error: problems.append(str(error)))
            view.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
            view.set_content(html)
            expect(view.locator("main")).to_contain_text(f"Saved through step {step}")
            expect(view.locator("#pages")).not_to_contain_text("Demonstrations")
            expect(
                view.locator('[data-act="cancel"],[data-act="rerun"],a[href^="/"]')
            ).to_have_count(0)
            shot(view, folder, f"portable-{'adaptive' if key == native else 'host'}-{size}")
            click(view, "Export evidence")
            expect(view.locator("#exportHash")).to_have_text(digest)
            with view.expect_download() as exported:
                click(view, "JSON snapshot")
            assert exported.value.path().read_bytes() == raw
            view.keyboard.press("Escape")
            click(view, "Review saved steps")
            expect(view.locator("#scrub")).to_have_attribute("max", str(step))
            expect(view.locator("#scrub")).to_have_value("1")
            if size > 1000:
                for action in ("Investigation plan", "Resource use"):
                    click(view, action)
                    expect(view.get_by_role("dialog")).to_be_visible()
                    view.keyboard.press("Escape")
                click(view, "Last saved step", link=True)
                expect(view.locator("main")).to_contain_text(f"Saved through step {step}")
            assert not problems, problems
        finally:
            context.close()
    print(
        "Checked four interactive copies offline, with network access disabled, saved ranges and exact JSON bytes"
    )


def comparators(page: Page, binary: Path, home: Path, folder: Path) -> None:
    """Keep a reference target distinct from the overall decision."""
    source = profiles(home, "comparators")
    before = snapshot(source)
    with serve(binary, home, "--read-only", "--workspace", str(source / "guide")) as url:
        raw = (source / "guide" / "report.json").read_bytes()
        base = json.loads(raw)
        resize(page, 1360)
        route = "run/" + base["id"]
        visit(page, url, route)
        panel = page.locator(".comparisonPanel")
        expect(panel).to_contain_text("must improve the primary measure over both")
        expect(panel).to_contain_text("No loss allowed against either comparator")
        objective = panel.locator(".panelMetric").first
        expect(objective.locator(".tag")).to_have_text("Reference target met")
        expect(objective.locator(".tag.green")).to_have_count(0)
        expect(objective.locator(".panelGains b")).to_have_text(["+0.302 points", "-0.039 points"])
        expect(objective.locator(".panelGains span")).to_have_text(
            ["Term counts", "BM25 with title bonus"]
        )
        guard = panel.locator(".panelMetric").last
        expect(guard).to_contain_text("Veto")
        expect(guard.locator(".panelGains b")).to_have_text(["+22.93 pp", "-7.643 pp"])
        for width in (1360, 360):
            resize(page, width)
            objective.evaluate('e=>e.scrollIntoView({block:"center"})')
            shot(page, folder, f"guide-controls-{width}")
            assert panel.locator(".panelGains div").evaluate_all(
                "ns=>ns.every(n=>n.clientWidth>=n.scrollWidth)"
            )
        click(page, "Measurements")
        expect(panel).to_have_count(4)
        expect(panel.get_by_text("Reference target met", exact=True)).to_have_count(4)
        expect(panel.get_by_text("Infeasible", exact=True)).to_have_count(4)
        snapshot_data, _ = exports(page)
        assert snapshot_data == base
        visit(page, url, route + "?at=9")
        expect(page.locator("main")).not_to_contain_text("Three or more terms")
        early, report = exports(page, "Export through step 9")
        assert (
            early["usage"] == {"rankings": 772}
            and not early["outcome"]
            and "Three or more terms" not in report
        )
    with serve(binary, home, "--read-only", "--workspace", str(source / "intervals")) as url:
        runs = page.request.get(url + "api/runs?mode=live").json()["runs"]
        visit(page, url, "run/" + runs[0]["id"])
        click(page, "Measurements")
        expect(panel).to_have_count(2)
        expect(panel.first.locator(".panelGains")).to_have_count(0)
        expect(panel.first).to_contain_text("Bounds unavailable")
        expect(panel.last).to_contain_text("Reference target uncertain")
        expect(panel.last.locator(".panelGains").first).to_contain_text("Bounds unavailable")
        expect(panel.last).not_to_contain_text("Target met")
        expect(page.locator("main")).not_to_contain_text("private.")
        shot(page, folder, "guide-unavailable")
    assert before == snapshot(source)
    print(
        "Compared all four guide decisions, early scope, missing bounds and optional incumbent at two widths"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--browser")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--only",
        choices=[
            "workspace",
            "lessons",
            "retrieval",
            "workers",
            "learning",
            "interrupted",
            "chronology",
            "reasoning",
            "accounts",
            "controllers",
            "targets",
            "decisions",
            "rounds",
            "intelligence",
            "comparisons",
            "observations",
            "panels",
            "comparators",
            "economics",
            "downloads",
            "portable",
            "controls",
            "branches",
            "trials",
            "followup",
            "mapping",
        ],
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, headless=True)
        page = browser.new_page(viewport={"width": 1360, "height": 840}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            for check in (
                workspace,
                lessons,
                retrieval,
                workers,
                learning,
                interrupted,
                chronology,
                reasoning,
                accounts,
                controllers,
                targets,
                decisions,
                rounds,
                intelligence,
                comparisons,
                observations,
                panels,
                comparators,
                economics,
                downloads,
                portable,
                controls,
                branches,
                trials,
                followup,
                mapping,
            ):
                if not args.only or check.__name__ == args.only:
                    check(page, args.cli.absolute(), Path(directory), args.output)
            assert not errors, errors
        finally:
            if errors:
                print("Page errors", errors)
            browser.close()


if __name__ == "__main__":
    main()
