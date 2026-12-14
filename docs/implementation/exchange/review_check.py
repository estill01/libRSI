"""Optional isolated report acceptance using Playwright and local Chromium."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent


def exercise(page: Any, path: Path, pending: bool, screens: Path | None) -> None:
    def capture(name: str) -> None:
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), name
        if screens:
            width = page.viewport_size["width"]
            page.screenshot(path=str(screens / f"{name}-{width}.png"), animations="disabled")

    def activate(route: str, selector: str) -> None:
        page.locator(f'nav a[href="#{route}"]').click()
        page.wait_for_selector(selector)
        capture(route)

    def download() -> Any:
        with page.expect_download() as result:
            page.locator("#download").click()
        return json.loads(result.value.path().read_bytes())

    page.set_default_timeout(6000)
    page.set_content(path.read_text(encoding="utf-8"))
    assert page.inner_text("h1") == "Implementation review"
    assert page.locator("#draft").is_visible() == pending
    if not pending:
        assert page.locator(".metrics strong").all_text_contents()[2] == "2,226"
    capture("overview")
    page.locator("[data-grade=R]").click()
    page.wait_for_selector("#matched")
    assert page.locator("#matched details").count() == 90
    page.locator("#reset").click()
    assert page.locator("#matched details").count() == 362
    page.fill("#search", "e2e-009")
    assert page.locator("#matched details[open]").count() == 1
    assert "inconclusive" in page.inner_text("#matched").lower()
    assert [v["id"] for v in download()["requirements"]] == ["E2E-009"]
    page.fill("#search", "")
    page.select_option("#block", "B34")
    assert page.locator("#matched details").count() >= 4
    assert "Investigation contracts" in page.inner_text("#blockDetail")
    page.locator("#reset").click()
    page.select_option("#status", "inconclusive")
    assert "E2E-009" in page.inner_text("#matched")
    page.locator("#reset").click()
    capture("register")
    page.get_by_text("12 new tasks", exact=True).click()
    page.locator("[data-item=EX-7]").click()
    assert page.locator("#task-EX-7[open]").count() == 1
    assert "host.json" in page.inner_text("#task-EX-7")
    assert len(download()["items"]) == 12
    page.get_by_text("310 modules", exact=True).click()
    page.wait_for_selector("#area")
    assert page.locator("#matched details").count() == 310
    page.select_option("#area", "exchange")
    assert page.locator("#matched details").count() == 12
    if not pending:
        assert "%" in page.inner_text("#areaDetail")
    page.locator("#reset").click()
    page.select_option("#scope", "cycle")
    assert page.locator("#matched details").count() == 22
    assert download()["current"]["modules"] == 310
    page.locator("#views button").last.click()
    page.wait_for_selector("a[href='#evidence/task/E2E-009']")
    assert "librsi-exchange.pyz" in page.inner_text("#trace")
    if not pending:
        assert "2,216 passes and two failures" in page.inner_text("#trace")
        assert "93.37%" in page.inner_text("#trace")
    page.locator("a[href='#evidence/task/E2E-009']").click()
    page.wait_for_selector("#matched details[open]")
    assert "E2E-009" in page.inner_text("#matched summary")
    activate("findings", "#findings")
    assert page.locator("#findings details").count() == 16
    page.locator(".switch button").nth(1).click()
    assert page.locator("#findings details").count() == 1
    assert "fallback" in page.inner_text("#findings")
    activate("runtime", "#timingTable table")
    assert page.locator("#timingTable tbody tr").count() == 24
    page.select_option("#timings", "slower")
    assert page.locator("#timingTable tbody tr").count() == 3
    assert len(download()["samples"]) == 3
    page.select_option("#timings", "primary")
    page.locator("#ranges").click()
    page.locator(".switch button").last.click()
    assert "elapsed" in page.inner_text("#timingTable")
    assert page.locator("#timingTable tbody td small").count() == 10
    activate("exchange", "#amount")
    for n in range(5):
        page.locator(".switch button").nth(n).click()
        page.wait_for_function("document.querySelector('#screen').naturalWidth > 0")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert page.locator("#studyRows tr").count() == 4
    assert page.locator("#publicProof h3").count() == 4
    assert "−91.71 points" in page.inner_text("#publicProof")
    assert page.locator("#reserveRows tr").count() == 3
    assert page.inner_text("#reserveRows").count("95.55%") == 2
    assert "72.45%" in page.inner_text("#reserveRows")
    assert "−$88.69" in page.inner_text("#studyRows")
    page.select_option("#horizon", "128")
    page.select_option("#spread", "eight_exchange_only")
    assert "+$5.86" in page.inner_text("#studyRows")
    page.select_option("#spread", "eight_both_share")
    assert "$5.86" not in page.inner_text("#studyRows")
    assert "−$4.97" in page.inner_text("#studyRows")
    page.get_by_text("Uncertainty and interpretation", exact=True).click()
    assert "−30.49 to −14.23" in page.inner_text("#studyBounds")
    assert "Positive scenario" in page.inner_text("#amount")
    page.fill("#uses", "1")
    assert "no surplus" in page.inner_text("#amount")
    page.fill("#uses", "100")
    page.select_option("#population", "one_large_item")
    assert "adverse" in page.inner_text("#amount")
    page.fill("#uses", "-3")
    assert "Enter a whole" in page.inner_text("#amount")
    activate("priorities", "#download")
    assert len(download()) == 7
    page.set_viewport_size({"width": 390, "height": 844})
    activate("overview", ".chart")
    activate("runtime", "#timingTable")
    page.locator("#ranges").click()
    capture("narrow-ranges")
    activate("evidence", "#matched")
    page.fill("#search", "DSC-024")
    assert "economics.py" in page.inner_text("#matched")
    page.locator("#matched summary").evaluate("el=>el.scrollIntoView()")
    capture("reference")
    activate("exchange", "#caption")
    page.get_by_text("Phone", exact=True).click()
    assert page.locator(".screen.phone").count() == 1
    page.set_viewport_size({"width": 320, "height": 650})
    capture("small")
    activate("findings", "#findings")
    activate("priorities", "#download")


def check(path: Path, chromium: str, pending: bool, screens: Path | None) -> None:
    from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

    errors: list[str] = []
    outgoing: list[str] = []
    if screens:
        screens.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium, headless=True)
        page = browser.new_page(
            viewport=dict(width=1440, height=1060), offline=True, accept_downloads=True
        )
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
        page.on("request", lambda r: outgoing.append(r.url.split(":")[0]))
        exercise(page, path, pending, screens)
        browser.close()
    assert not errors and not outgoing, (errors, outgoing)
    print(
        json.dumps(
            dict(
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                engine="Chromium",
                sections=6,
                widths=[1440, 390, 320],
                downloads=5,
                errors=errors,
                requests=outgoing,
                pending=pending,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=HERE / "review.html")
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--pending", action="store_true")
    parser.add_argument("--screens", type=Path)
    options = parser.parse_args()
    check(options.path, options.chromium, options.pending, options.screens)
