"""Exercise just the offline operational graph, using a locally installed browser."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

HERE = Path(__file__).resolve().parent
URL = "http://127.0.0.1/docs/implementation/operations/graph.html"


def check(page: Page, output: Path | None, width: int) -> None:
    def shot(label: str) -> None:
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator("#scroller").evaluate("e=>e.scrollWidth <= e.clientWidth")
        if output:
            page.screenshot(path=output / f"{label}-{width}.png")

    page.set_viewport_size({"width": width, "height": 860})
    page.goto(URL)
    page.reload()
    plan = json.loads(page.locator("#plan").text_content() or "")
    tasks = plan["tasks"]
    assert len(tasks) == sum(map(len, plan["waves"]))
    mobile = width <= 875
    board = page.locator("#map")
    detail = page.locator("#details")
    expect(board.locator("#task-C2")).to_have_attribute("aria-pressed", "true")
    expect(board.locator("path")).to_have_count(
        len(tasks["C2"]["needs"]) + sum("C2" in t["needs"] for t in tasks.values())
    )
    shot("links")
    board.locator("#task-C1").focus()
    page.keyboard.press("Enter")
    expect(detail).to_contain_text(tasks["C1"]["verify"])
    assert page.url.endswith("#C1")
    evidence = detail.locator(":scope > .sources li a").first
    ref = tasks["C1"]["evidence"][0]
    link = plan["root"] + ref.split("::")[0]
    if plan["root"].startswith("https:") and plan["sites"][ref]:
        link += "#L" + str(plan["sites"][ref])
    assert evidence.get_attribute("href") == link
    if mobile:
        expect(page.locator("#mobile")).to_be_visible()
        page.keyboard.press("Escape")
        expect(board.locator("#task-C1")).to_be_focused()
    page.locator("[data-mode=chain]").click()
    expect(board.locator("#task-A1")).to_have_count(1)
    expect(board.locator("#task-J1")).to_have_count(1)
    expect(board.locator("#task-I3")).to_have_count(0)
    page.locator("[data-mode=waves]").click()
    assert set(board.locator(".node").evaluate_all("ns=>ns.map(n=>n.dataset.task)")) == set(tasks)
    page.locator("#lane").select_option("I")
    expect(board.locator(".node")).to_have_count(sum(k.startswith("I") for k in tasks))
    page.locator("#state").select_option("external")
    expect(board.locator(".node")).to_have_count(
        sum(k.startswith("I") and t["state"] == "external" for k, t in tasks.items())
    )
    page.locator("#query").fill("no such case 123456")
    expect(board).to_contain_text("No matching tasks")
    expect(detail).to_contain_text("No task selected")
    page.locator("[data-reset]").click()
    page.locator("[data-state=ready]").click()
    assert set(board.locator(".node").evaluate_all("ns=>ns.map(n=>n.dataset.task)")) == {
        k for k, t in tasks.items() if t["ready"]
    }
    page.locator("#clear").click()
    page.locator("#query").fill("test_verified_receipts_match_all_phases")
    expect(board.locator("#task-C2")).to_have_count(1)
    page.locator("#query").fill("k02")
    page.locator("#query").press("Enter")
    expect(detail.locator("[data-cap=K02]")).to_have_attribute("open", "")
    expect(detail.locator("[data-cap=K02]")).to_contain_text("AdaptiveLoop.run_task")
    expect(detail.locator("[data-cap=K02] .sources a").first).to_have_attribute(
        "href", plan["inventory"]["K02"]["sources"][0][1]
    )
    card = detail.locator("[data-cap=K02] .operating")
    guide = plan["current"]["K02"]
    expect(card.locator("a")).to_have_attribute("href", plan["root"] + guide["guide"])
    expect(card).to_contain_text(guide["boundary"])
    expect(card).to_contain_text(guide["inspect"])
    expect(page.locator("#inventory")).to_have_attribute(
        "href", plan["root"] + "docs/implementation/operations/current.md"
    )
    detail.locator("[data-cap=K02] summary").scroll_into_view_if_needed()
    shot("inventory")
    if mobile:
        page.locator("#back").click()
    page.goto(URL + "#J1")
    expect(detail).to_contain_text(tasks["J1"]["acceptance"])
    if mobile:
        page.locator("#trace").click()
    selector = board.locator("[data-group=up]")
    selector.focus()
    page.keyboard.press("ArrowDown")
    expect(selector).to_have_value("1")
    expect(selector).to_be_focused()
    expect(board.locator("#task-" + tasks["J1"]["needs"][5])).to_have_count(1)
    expect(board.locator("#task-" + tasks["J1"]["needs"][0])).to_have_count(0)
    shot("joined")
    page.goto(URL + "#K34")
    expect(detail.locator("[data-cap=K34]")).to_have_attribute("open", "")
    assert page.url.endswith("#K34")
    if mobile:
        assert page.locator("#mobile").evaluate("e=> e.scrollWidth<=e.clientWidth")
        page.locator("#back").click()
    print(f"{width}px verified {len(tasks)} tasks, {len(plan['waves'])} waves. Root {plan['root']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", type=Path, default=HERE / "graph.html")
    parser.add_argument("--browser", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, headless=True)
        for width in (1400, 360):
            page = browser.new_page()
            page.set_default_timeout(3000)
            errors: list[str] = []
            page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
            page.route(
                "**/*",
                lambda route, errors=errors: (
                    route.fulfill(path=args.graph, content_type="text/html")
                    if route.request.url == URL
                    else errors.append(route.request.url) or route.abort()
                ),
            )
            page.context.set_offline(True)
            check(page, args.output, width)
            page.close()
            assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
