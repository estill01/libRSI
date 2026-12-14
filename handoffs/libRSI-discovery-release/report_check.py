"""Headless consumer test for the offline Discovery report."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("html", type=Path)
    p.add_argument("--capture", type=Path)
    p.add_argument("--chromium", default="/usr/bin/chromium")
    args = p.parse_args()
    raw = args.html.read_bytes()
    print("Report", hashlib.sha256(raw).hexdigest())
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=args.chromium, headless=True)
        print("Headless Chromium", browser.version)

        def check_viewport(w, h):
            ctx = browser.new_context(
                accept_downloads=True,
                offline=True,
                viewport={"width": w, "height": h},
                reduced_motion="reduce",
            )
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda ex: (errors.append(str(ex)), print(str(ex))))
            page.on(
                "request",
                lambda r: errors.append(r.url) if r.url.startswith(("http:", "https:")) else None,
            )
            page.set_default_timeout(3800)
            page.set_content(raw.decode("utf-8"))

            def layout():
                actual = page.evaluate("document.documentElement.scrollWidth")
                assert actual <= w + 1, (w, actual)
                assert not errors, errors

            layout()
            data = json.loads(page.locator("#data").text_content())
            assert len(data["files"]) == 7
            if args.capture and w in (1440, 390):
                page.screenshot(path=str(args.capture / f"check-{w}.png"), full_page=True)
            expect(page.locator("#measurement")).to_have_text("Round 8 · Expanded index · $18")
            for step in (7, 8, 9, 20):
                page.locator(f'[data-step="{step}"]').click()
                assert (
                    str(data["line"][step]["price"]).split(".")[0]
                    in page.locator("#measurement").text_content()
                )
                if step == 7:
                    assert "Rejected at 100%" in page.locator("#note").text_content()
                if step == 20:
                    expect(page.locator("#note")).to_contain_text("paused at $67")
            page.locator("#attempt").press("Home")
            expect(page.locator("#measurement")).to_contain_text("Original system")
            page.locator("#attempt").press("ArrowRight")
            expect(page.locator("#measurement")).to_contain_text("Style change")
            for phase in ("qualification", "replication"):
                page.locator("#panel").select_option(phase)
                for mode in ("primary", "adaptive"):
                    page.locator("#mode").select_option(mode)
                    expect(page.locator("#verdict")).to_contain_text(
                        "2 gains" if mode == "primary" else "0 gains"
                    )
                    assert page.locator("tbody tr").count() == 9
                    for horizon in ("1", "32", "512"):
                        page.locator("#horizon").select_option(horizon)
                        expect(page.locator("#uses")).to_have_text(
                            horizon + (" use" if horizon == "1" else " uses")
                        )
                        if (phase, mode) == {
                            1440: ("qualification", "primary"),
                            768: ("qualification", "adaptive"),
                            390: ("replication", "primary"),
                            320: ("replication", "adaptive"),
                        }[w]:
                            print("download", w, phase, mode, horizon)
                            with page.expect_download(timeout=9000) as e:
                                page.locator("#export").click()
                            rows = list(csv.DictReader(io.StringIO(e.value.path().read_text())))
                            assert len(rows) == 9
                            for row, entry in zip(rows, data["panels"][phase], strict=True):
                                assert row["group"] == entry["title"] and row["uses"] == horizon
                                assert row["outcome"] == entry[mode]["effect"]["outcome"]
                                for field, key in (
                                    ("difference", "mean"),
                                    ("lower", "lower"),
                                    ("upper", "upper"),
                                    ("margin", "margin"),
                                ):
                                    assert float(row[field]) == entry[mode]["effect"][key]
                                for field, key in (
                                    ("net_difference", "mean"),
                                    ("net_lower", "lower"),
                                    ("net_upper", "upper"),
                                ):
                                    assert float(row[field]) == entry[mode]["net"][horizon][key]
                        layout()
            page.locator("#scope details:last-child summary").click()
            assert page.locator("#files code").count() == 9
            layout()
            if args.capture and w in (1440, 390):
                page.locator("#study").screenshot(path=str(args.capture / f"study-{w}.png"))
            print(
                w,
                h,
                "timeline, keyboard, 2 panels, 2 comparators, 3 horizons, CSV precision, layout, offline OK",
            )
            ctx.close()

        for w, h in ((1440, 960), (768, 1024), (390, 844), (320, 750)):
            check_viewport(w, h)
        browser.close()


if __name__ == "__main__":
    main()
