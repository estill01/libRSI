"""Exercise an offline copy of the discovery dashboard with Chromium and Playwright."""

import argparse
import hashlib
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("register", type=Path)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    args = parser.parse_args()
    data = json.loads(args.register.read_bytes())
    tasks = data["tasks"]
    blocks = data["blocks"]
    assert len(tasks) == 362 and len(blocks) == 51
    edges = {(s, k) for k, b in blocks.items() for s in b["depends_on"]}
    assert len(edges) == 127
    levels = {}
    while set(blocks) - levels.keys():
        ready = {
            k
            for k, b in blocks.items()
            if k not in levels and set(b["depends_on"]) <= levels.keys()
        }
        assert ready, "cyclic dependency"
        for k in ready:
            levels[k] = max((levels[d] for d in blocks[k]["depends_on"]), default=0) + 1
    assert max(levels.values()) == 27
    print("HTML", hashlib.sha256(args.html.read_bytes()).hexdigest())
    print("Register", hashlib.sha256(args.register.read_bytes()).hexdigest())
    print(
        len(blocks),
        "blocks,",
        len(edges),
        "edges,",
        max(levels.values()),
        "waves,",
        len(tasks),
        "tasks",
    )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.chromium, headless=True)
        print("Headless Chromium", browser.version)

        def check_viewport(w, h):
            context = browser.new_context(
                viewport={"width": w, "height": h},
                offline=True,
                accept_downloads=True,
                reduced_motion="reduce",
            )
            page = context.new_page()
            page.set_default_timeout(5000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "request",
                lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None,
            )
            page.set_content(args.html.read_text(encoding="utf-8"))
            assert not errors, errors
            assert json.loads(page.locator("#register").text_content()) == data
            assert page.locator(".task").count() == 362
            assert page.locator("[data-node]").count() == 51
            paths = page.locator("#edges .edge").evaluate_all(
                "(els)=>els.map(e=>[e.dataset.source,e.dataset.target])"
            )
            assert {tuple(item) for item in paths} == edges and len(paths) == 127
            assert page.evaluate(
                "()=>{const ids=Array.from(document.querySelectorAll('[id]'),x=>x.id);return ids.length===new Set(ids).size}"
            )

            def fit():
                width = page.evaluate("document.documentElement.scrollWidth")
                assert width <= w + 1, ("overflow", w, width)

            def count(n):
                expect(page.locator("#count")).to_have_text(f"{n} of 362 tasks")
                assert page.locator(".task:not([hidden])").count() == n

            def export():
                with page.expect_download() as evt:
                    page.locator("#export").click()
                return json.loads(evt.value.path().read_bytes())

            fit()
            count(362)
            if w == 1440:
                assert export() == data
                for key, b in blocks.items():
                    page.locator("#picker").select_option(key)
                    expect(page.locator("#selected-title")).to_have_text(b["name"])
                    assert set(page.locator("#parents button").all_text_contents()) == set(
                        b["depends_on"]
                    )
                    assert set(page.locator("#children button").all_text_contents()) == {
                        k for k, v in blocks.items() if key in v["depends_on"]
                    }
                    assert page.locator("#active-lines .edge").count() == sum(
                        key in edge for edge in edges
                    )
            page.locator("#picker").select_option("B50")
            page.locator("#show-block").click()
            count(4)
            expect(page.locator("#index-title")).to_be_focused()
            page.locator('.scope[data-scope="discovery"]').click()
            count(90)
            page.locator("#priority").select_option("P1")
            count(28)
            dumped = export()
            assert {t["id"] for t in dumped["tasks"]} == {
                t["id"] for t in tasks if t["id"].startswith("DSC-") and t["priority"] == "P1"
            }
            assert (
                dumped["selection"]["scope"] == "discovery"
                and dumped["selection"]["priority"] == "P1"
            )
            page.locator("#priority").select_option("P0")
            count(62)
            page.locator("#query").fill("xx-no-matching-task-xx")
            count(0)
            expect(page.locator("#export")).to_be_disabled()
            expect(page.locator("#print")).to_be_disabled()
            page.locator("#clear-empty").click()
            count(362)
            expect(page.locator("#query")).to_be_focused()
            page.locator("#query").fill("DSC-077")
            assert page.locator("#DSC-077").is_visible()
            page.locator("#expand").click()
            expect(page.locator("#DSC-077")).to_have_js_property("open", True)
            fit()
            page.locator("#expand").click()
            expect(page.locator("#DSC-077")).to_have_js_property("open", False)
            page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
            expect(page.locator("#DSC-077")).to_have_js_property("open", True)
            page.evaluate("window.dispatchEvent(new Event('afterprint'))")
            expect(page.locator("#DSC-077")).to_have_js_property("open", False)
            page.locator("#query").fill("xx-empty-xx")
            page.evaluate("location.hash='DSC-090'")
            expect(page.locator("#DSC-090")).to_have_js_property("open", True)
            expect(page.locator("#DSC-090 summary")).to_be_focused()
            count(362)
            expect(page.locator("#picker")).to_have_value("B50")
            page.keyboard.press("/")
            expect(page.locator("#query")).to_be_focused()
            fit()
            assert not errors, errors
            print(
                w,
                h,
                "export, filtering, deep links, keyboard, print state, layout, offline checks passed",
            )
            context.close()

        for w, h in [(1440, 900), (768, 1024), (390, 844), (320, 700)]:
            check_viewport(w, h)
        browser.close()


if __name__ == "__main__":
    main()
