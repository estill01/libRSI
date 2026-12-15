"""Exercise one installed Observatory and private loopback registry per scenario."""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import Browser, Page, expect, sync_playwright

from ...observatory.browser import click, shot, snapshot
from ..browser import resize, visit


@contextmanager
def serve(cli: Path, home: Path, mode: str):
    # Expose only the adjacent factory to the installed command. Both servers
    # bind ephemeral loopback ports, with no inherited keys or user profile.
    args = [
        str(cli),
        "observe",
        "--port",
        "0",
        "--no-models",
        "--workspace",
        str(home / "history"),
        "--network-factory",
        "measurement_host:fixture",
    ]
    env = {
        "HOME": str(home),
        "PATH": str(cli.parent) + os.pathsep + os.defpath,
        "PYTHONPATH": str(Path(__file__).resolve().parent),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "LC_ALL": "C.UTF-8",
        "OPENBLAS_NUM_THREADS": "1",
        "LIBRSI_MEASUREMENT_CHECK": mode,
    }
    with subprocess.Popen(args, cwd=home, env=env, stdout=subprocess.PIPE, text=True) as worker:
        try:
            assert worker.stdout
            banner = worker.stdout.readline()
            match = re.search(r"http://127\.0\.0\.1:\d+/", banner)
            assert match, banner
            yield match[0]
        finally:
            if worker.poll() is None:
                (home / "fixture" / "release").touch()
                worker.send_signal(signal.SIGINT)
            try:
                assert worker.wait(timeout=15) == 0
            except subprocess.TimeoutExpired:
                worker.kill()
                raise


def capture(page: Page, folder: Path, name: str) -> None:
    expect(page.locator("#toast")).to_be_hidden(timeout=7000)
    for width in (1360, 360):
        resize(page, width)
        assert not any(
            value in page.content()
            for value in ("private-input", "private-withdrawal-note", "recipient.db", "origin-0")
        )
        shot(page, folder, f"{name}-{width}")
    resize(page, 1360)


def counts(page: Page, status: dict) -> None:
    card = (
        page.locator("section")
        .filter(has=page.get_by_role("heading", name="Measurement calls", exact=True))
        .last
    )
    expect(card.locator(".tag").first).to_have_text(status["stage"].capitalize(), timeout=10000)
    fields = dict(
        zip(
            card.locator("dt").all_text_contents(),
            card.locator("dd").all_text_contents(),
            strict=True,
        )
    )
    assert fields["Prepaid"] == "512 calls · $2.56"
    for label, key in (
        ("Entered", "entered"),
        ("Valid returns", "returned"),
        ("Failed or invalid", "failed"),
        ("In flight", "outstanding"),
        ("Suppressed", "suppressed"),
    ):
        assert fields[label] == str(status[key])
    assert (
        fields["Study withdrawn at last check"]
        == {None: "Unknown", False: "No", True: "Yes"}[status["withdrawn"]]
    )
    assert (
        int(fields["Unsettled"])
        == 512 - status["returned"] - status["failed"] - status["suppressed"]
    )


def exercise(browser: Browser, cli: Path, home: Path, folder: Path, mode: str) -> None:
    fixture = home / "fixture"
    with (
        serve(cli, home, mode) as url,
        browser.new_context(
            viewport={"width": 1360, "height": 840}, reduced_motion="reduce"
        ) as context,
    ):
        requests = []
        errors = []
        context.on("request", lambda req: requests.append((req.url, req.method, req.post_data)))
        page, local = context.new_page(), context.new_page()
        for tab in (page, local):
            tab.on("pageerror", lambda error: errors.append(str(error)))

        before = snapshot(home)
        visit(page, url, "network")
        expect(page.get_by_role("button", name="Connect", exact=True)).to_be_visible()
        assert snapshot(home) == before and not (fixture / "connections").exists()
        click(page, "Connect")
        expect(page.locator("main")).to_contain_text("Shared findings")
        expect(page.locator("main")).not_to_contain_text("Measurement calls")
        connected = snapshot(home)
        click(page, "Review disclosure")
        expect(page.locator("dialog")).to_contain_text("Authorize and submit")
        expect(page.locator("dialog")).not_to_contain_text("Start local verification")
        click(page, "Keep private")
        page.locator('[data-act="reviewFinding"]').click()
        expect(page.locator("dialog")).to_contain_text("Prepayment on admission")
        expect(page.locator("dialog")).not_to_contain_text("Authorize and submit")
        assert snapshot(home) == connected
        assert [json.loads(body) for _, method, body in requests if method != "GET"] == [
            {"action": "connect"}
        ]
        click(page, "Start local verification")
        page.wait_for_url(re.compile(r"#run/live-[a-f0-9]+$"))
        run = page.url.split("#run/")[1]
        path = url + "api/runs/" + run
        deadline = time.monotonic() + 10
        while not (fixture / "entered").exists():
            assert time.monotonic() < deadline
            time.sleep(0.02)
        before = snapshot(home)
        visit(local, url, "network")
        network = url + "api/network"
        pending = local.request.get(network).json()["verification"]["measurement"]
        assert pending["entered"] == pending["outstanding"] == 1
        assert pending["withdrawn"] is None and pending["suppressed"] == 0
        counts(local, pending)
        if mode == "withdraw":
            capture(local, folder, "outstanding")
        assert snapshot(home) == before
        if mode == "cancel":
            click(page, "Cancel")
            expect(page.locator("main")).to_contain_text("Cancelling")
        (fixture / "release").touch()
        final = "settled" if mode == "settle" else "stopped"
        expect(local.get_by_text(final.capitalize(), exact=True).first).to_be_visible(timeout=10000)
        measured = local.request.get(network).json()["verification"]["measurement"]
        assert measured["stage"] == final and measured["withdrawn"] is (mode == "withdraw")
        assert measured["returned"] == measured["entered"] == (512 if mode == "settle" else 1)
        assert measured["suppressed"] == (0 if mode == "settle" else 511)
        counts(local, measured)
        counts(page, measured)
        capture(local, folder, mode + "-network")
        capture(page, folder, mode + "-investigation")
        record = page.request.get(path).json()
        assert record["mode"] == "live"
        assert record["usage"] == dict(evaluations=512, prepaid_usd=2.56)
        if mode == "settle":
            assert record["outcome"]["evidence"]["measurement"] == measured
            assert record["outcome"]["approved"] == "No advice grant"
            expect(page.locator("main")).to_contain_text("Complete pairs")
        else:
            assert record["outcome"] is None
            assert record["state"] == ("cancelled" if mode == "cancel" else "failed")
            expect(page.locator("main")).to_contain_text(
                "No study withdrawal was recorded"
                if mode == "cancel"
                else "Study withdrawal stopped further measurements"
            )
        click(page, "Measurements")
        expect(page.locator("#traceDetail")).to_contain_text("Measurement checkpoints")
        click(page, "Costs & models")
        counts(page, measured)
        first = next(
            e
            for e in record["events"]
            if e.get("source") == "Recipient.trial · MeasurementProgress"
        )
        before = snapshot(home)
        visit(page, url, f"run/{run}?at={first['seq']}")
        counts(page, first["evidence"]["measurement"])
        visit(page, url, "run/" + run + "?at=1")
        expect(page.locator("main")).not_to_contain_text("Measurement calls")
        assert snapshot(home) == before
        # Refresh deliberately drops ephemeral counters. Do not display the
        # old panel or invent zeros when only a durable reservation remains.
        click(local, "Refresh")
        expect(local.locator("main")).not_to_contain_text("Measurement calls")
        expect(local.locator("main")).to_contain_text("snapshot has no callback counts")
        assert local.request.get(network).json()["verification"]["measurement"] is None
        before = snapshot(home)
        click(local, "Disconnect")
        expect(local.locator("main")).not_to_contain_text("Shared findings")
        assert local.request.get(network).json()["verification"] is None
        assert snapshot(home) == before
        assert all(u.startswith(url) for u, _, _ in requests)
        posts = [(u, json.loads(body)) for u, method, body in requests if method != "GET"]
        assert [u for u, _ in posts] == [
            network,
            url + "api/runs",
            *([path + "/control"] if mode == "cancel" else []),
            network,
            network,
        ]
        assert posts[1][1]["network"] == {
            "action": "verify",
            "root": next(e["evidence"]["package"] for e in record["events"] if e["kind"] == "plan"),
        }
        assert posts[-2][1] == {"action": "refresh"}
        assert posts[-1][1] == {"action": "disconnect"}
        assert not errors, errors
    audit = json.loads((fixture / "audit.json").read_text(encoding="ascii"))
    assert audit == dict(
        calls=measured["entered"],
        prepaid=512,
        charged=2.56,
        revoked=mode == "withdraw",
        approved=False,
        result=mode == "settle",
        shared=False,
        submitted=False,
        verified=True,
    )
    print(mode, audit)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--browser")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, headless=True)
        try:
            for mode in ("withdraw", "cancel", "settle"):
                with TemporaryDirectory() as directory:
                    exercise(browser, args.cli.absolute(), Path(directory), args.output, mode)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
