"""Review a freshly built offline catalog. No application, provider or server.

python -B -m docs.implementation.operations.review_gallery TOUR --receipt RECEIPT
Add --browser /usr/bin/chromium --output DIR to check interaction with Playwright.
Use a trusted build. Negative checks modify only temporary copies.
"""

from __future__ import annotations

import argparse
import io
import shutil
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from ..observatory.verify_replay import KEYS, canonical, digest, read, verify


def mutations(tour: Path, receipt: Path) -> None:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for key in KEYS:
            for ext in ("txt", "json"):
                shutil.copyfile(tour / f"{key}.{ext}", root / f"{key}.{ext}")
        html = (tour / "observatory.html").read_bytes()
        marker = b'<script id="recordings" type="application/json">'
        body = html.split(marker)[1].split(b"</script>")[0]

        def reject(message, change=None, *, pinned=False):
            data = read(body)
            if change:
                change(data)
            replacement = canonical(data).replace(b"<", rb"\u003c")
            (root / "observatory.html").write_bytes(html.replace(body, replacement))
            try:
                with redirect_stdout(io.StringIO()):
                    verify(root, receipt if pinned else None)
            except ValueError as e:
                assert "Recording mismatch" in str(e), e
                return
            raise AssertionError(f"Accepted {message}")

        def premature(data, field):
            run = data["runs"][0]
            early = read(run["frames"][1])
            early[field] = read(run["frames"][-1])[field]
            run["frames"][1] = canonical(early).decode()

        reject("early outcome", lambda d: premature(d, "outcome"))
        reject("early cost", lambda d: premature(d, "usage"))
        reject("altered limits", lambda d: d["info"]["demos"][0]["limits"].update(model_calls=1))
        reject("extra event", lambda d: d["runs"][1]["events"].append("{}"))
        reject("writable profile", lambda d: d["info"].update(readonly=False))
        reject("missing recording", lambda d: d["runs"].pop())
        reject("duplicate recording", lambda d: d["runs"].append(d["runs"][0]))
        reject("altered model study", lambda d: d.update(workers="{}"))
        reject("altered search evidence", lambda d: d.update(retrieval=d["retrieval"] + " "))
        # Reports can be edited without breaking an event link. The receipt pins their bytes.
        text = root / "adaptive.txt"
        text.write_bytes(text.read_bytes() + b"extra note\n")
        reject("altered pinned report", pinned=True)
    print("Rejected 10 altered copies, including early costs and rewritten study bytes")


def interact(tour: Path, browser_path: Path, output: Path) -> None:
    from playwright.sync_api import expect, sync_playwright

    from ..observatory.browser import click, shot

    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as client:
        browser = client.chromium.launch(executable_path=str(browser_path), headless=True)
        page = browser.new_page(viewport={"width": 1360, "height": 900}, accept_downloads=True)
        page.set_default_timeout(8000)
        unexpected = []
        page.on("pageerror", lambda e: unexpected.append(str(e)))
        page.on(
            "console",
            lambda e: unexpected.append((e.text, e.location)) if e.type == "error" else None,
        )
        # A secure blank document permits Web Crypto without file navigation.
        blank = "http://127.0.0.1/blank"
        page.route(
            blank,
            lambda route: route.fulfill(
                body='<!doctype html><link rel="icon" href="data:,">', content_type="text/html"
            ),
            times=1,
        )
        page.goto(blank)
        page.context.set_offline(True)
        page.on(
            "request",
            lambda r: (
                unexpected.append(r.url) if not r.url.startswith(("blob:", "data:")) else None
            ),
        )
        page.set_content((tour / "observatory.html").read_text(encoding="utf-8"))
        expect(page.locator("#pages>a")).to_have_count(1)
        expect(page.locator("article[data-demo]")).to_have_count(len(KEYS))
        shot(page, output, "recordings")
        click(page, "Quick tour")
        dialog = page.get_by_role("dialog")
        expect(dialog.get_by_role("link", name="Open recording")).to_have_count(3)
        expect(dialog.get_by_role("button", name="Review before running")).to_have_count(0)
        dialog.get_by_role("link", name="Inspect the model study").click()
        expect(page.locator("#workerPanel")).to_have_value("ordinary")
        page.locator("#workerPanel").select_option("shifted")
        expect(page.locator("#workerPanel")).to_have_value("shifted")
        click(page, "Demonstrations", link=True)
        click(page, "How a model wrote a ranking formula", link=True)
        expect(page.locator("#comparison")).to_have_value("1")
        page.locator("#comparison").select_option("3")
        expect(page.locator("#comparison")).to_have_value("3")

        def export(label, expected):
            click(page, label)
            expect(page.locator("#exportHash")).to_have_text(digest(expected))
            with page.expect_download() as event:
                click(page, "JSON snapshot")
            data = event.value.path().read_bytes()
            assert data == expected, label
            page.keyboard.press("Escape")

        for i, key in enumerate(sorted(KEYS)):
            width = 375 if i % 2 else 1360
            click(page, "Demonstrations", link=True)
            raw = (tour / f"{key}.json").read_bytes()
            row = read(raw)
            card = page.locator(f"article[data-demo='{key}']")
            card.get_by_role("button", name="See method").click()
            expect(dialog).to_contain_text("What libRSI can decide")
            expect(dialog.locator("[data-act=launchDemo]")).to_have_count(0)
            page.keyboard.press("Escape")
            card.get_by_role("link", name="Open recording").click()
            expect(page.locator("h1")).to_have_text(row["plan"]["title"])
            page.set_viewport_size({"width": width, "height": 875})
            expect(page.locator("main [data-act=demo], main [data-act=launchDemo]")).to_have_count(
                0
            )
            expect(page.locator("#fault")).to_be_hidden()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), key
            export("Export evidence", raw)
            if key == "adaptive":
                shot(page, output, "recorded-pass")
                click(page, "Review saved steps")
                for n in range(2, 5):
                    click(page, "Next event")
                    expect(page.locator("#scrub")).to_have_value(str(n))
                events = row["events"][:4]
                usage = {}
                for e in events:
                    usage.update(e.get("usage", {}))
                last = events[-1]
                early = dict(
                    row,
                    events=events,
                    seq=4,
                    usage=usage,
                    updated=last["at"],
                    revision=last["revision"],
                    state=last["state"],
                    outcome=None,
                )
                export("Export through step 4", canonical(early) + b"\n")
                shot(page, output, "recorded-early")
            page.set_viewport_size({"width": 1360, "height": 900})
        assert not unexpected, unexpected[:3]
        print(
            "Both studies, twelve full downloads and the selected earlier step matched with networking disabled."
        )
        browser.close()


def main() -> None:
    if not __debug__:
        raise RuntimeError("Keep Python assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tour", type=Path)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    receipt = verify(args.tour, args.receipt)
    assert set(receipt["demos"]) == KEYS
    print(sum(x["events"] for x in receipt["demos"].values()), "prefixes")
    mutations(args.tour, args.receipt)
    if args.browser:
        if args.output is None:
            parser.error("Choose an output directory for screenshots.")
        interact(args.tour, args.browser, args.output)


if __name__ == "__main__":
    main()
