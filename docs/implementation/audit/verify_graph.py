"""Optional offline interaction checks using Playwright and a local Chromium binary."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright


def inspect(page: Page, *, mobile: bool) -> dict[str, Any]:
    def ids() -> list[str]:
        return page.locator(".card,.row").evaluate_all("rows => rows.map(row => row.id)")

    def layout() -> None:
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert page.locator(".card,.row").evaluate_all(
            """rows => rows.every(row => {
              const label = row.querySelector('.maintext');
              return row.scrollWidth <= row.clientWidth + 1
                && row.scrollHeight <= row.clientHeight + 1
                && label.getBoundingClientRect().bottom <= row.getBoundingClientRect().bottom;
            })"""
        )

    data = json.loads(page.locator("#payload").inner_text())
    tasks = data["tasks"]
    assert page.evaluate("window.scrollY === 0 && location.hash === ''")
    assert set(ids()) == set(tasks)
    assert page.locator("svg path").count() == sum(len(t["needs"]) for t in tasks.values())
    layout()
    page.locator("#H-01").click()
    assert "revocation" in page.locator("#detail").inner_text()
    if mobile:
        assert page.locator("#detail").evaluate("e => e === document.activeElement")
        page.locator(".back").click()
        assert page.locator("#H-01").evaluate("e => e === document.activeElement")
    else:
        assert page.locator(".back").is_hidden()
        box = page.locator("#viewport").bounding_box()
        assert box
        x, y = box["x"] + 140, box["y"] + 260
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x - 100, y)
        page.mouse.up()
        assert page.locator("#viewport").evaluate("e => e.scrollLeft") > 0
    page.locator("#near").click()
    assert "A-01" in ids() and "X-01" in ids() and len(ids()) < len(tasks)
    page.locator("#openWork").click()
    assert set(ids()) == {k for batch in data["pending"] for k in batch}
    assert page.locator(".wave").count() == len(data["pending"])
    page.locator("#frontier").click()
    assert set(ids()) == set(data["ready"])
    assert not set(data["awaiting"]).intersection(ids())
    assert not any(tasks[key]["state"] == "external" for key in ids())
    page.locator("#modules").click()
    assert len(ids()) == 196 and page.locator("#series").is_hidden()
    layout()
    page.locator("#originals").click()
    assert len(ids()) == 394
    page.locator("#series").select_option("Transfer")
    assert len(ids()) == 20
    page.locator("#status").select_option("external")
    assert set(ids()) == {"T-13", "T-14", "T-15"}
    page.locator("#T-13").press("Enter")
    assert page.locator("#detail .id").get_attribute("href") == "#T-13"
    page.locator("#reset").click()
    page.locator("#query").fill("E2E-009")
    assert ids() == ["E2E-009"]
    detail = page.locator("#detail")
    assert "Historical test records" in detail.inner_text()
    assert detail.locator(".links a").count()
    checks = detail.locator(".sites").first
    checks.locator("summary").click()
    expected = data["sites"][data["items"]["E2E-009"]["tests"][0]]
    assert checks.locator(".ranges a").first.is_visible()
    assert [
        a.split("#")[-1]
        for a in checks.locator(".ranges a").evaluate_all("links => links.map(link => link.href)")
    ] == [f"L{s}" if s == e else f"L{s}-L{e}" for s, e in expected["ranges"]]
    assert all(
        href.startswith("https://github.com/estill01/libRSI/blob/")
        for href in detail.locator(".links a").evaluate_all("links => links.map(link=>link.href)")
    )
    page.locator("#query").fill("invalid criterion with no matches")
    assert not ids() and "No matches" in page.locator("#content").inner_text()
    page.locator("#reset").click()
    page.locator("#archive").select_option("installed")
    installed = data["installed"]
    assert set(ids()) == {
        k for k, v in data["items"].items() if set(v["tests"]) & installed["tests"].keys()
    }
    receipts = set()
    for key in (
        "T-08",
        "T-13",
        "EVA-011",
        "ECO-001",
        "ECO-008",
        "E2E-001",
        "API-006",
        "RSI-012",
        "SYM-010",
        "DST-003",
    ):
        page.locator(f"#{key}").press("Enter")
        installed_rows = detail.locator(".installed")
        expected_results = sum(
            len(set(r["tests"]).intersection(data["items"][key]["tests"]))
            for r in installed["reports"]
        )
        assert installed_rows.count() == expected_results > 0
        for observed in installed_rows.all():
            observed.locator("summary").click()
            href = observed.locator("a").get_attribute("href")
            assert href
            (run,) = [r for r in installed["reports"] if href.endswith(r["receipt"])]
            assert run["revision"][:7] in observed.inner_text()
            assert any(node in observed.inner_text() for node in run["cases"])
            receipts.add(run["receipt"])
        layout()
    assert len(receipts) == len(installed["reports"])
    for revision in {r["revision"] for r in installed["reports"]}:
        page.locator("#archive").select_option(
            "candidate" if revision == installed["candidate"] else revision
        )
        names = {
            ref for r in installed["reports"] if r["revision"] == revision for ref in r["tests"]
        }
        assert set(ids()) == {k for k, v in data["items"].items() if set(v["tests"]) & names}
        if revision.startswith("b28c087"):
            assert {f"E2E-{n:03d}" for n in range(1, 12)} <= set(ids())
            assert {
                "API-006",
                "RSI-012",
                "T-08",
                "AUD-009",
                "SYM-010",
                "DST-003",
                "DEP-004",
            } <= set(ids())
        if revision.startswith("2eea04e"):
            assert {f"E2E-{n:03d}" for n in range(1, 12)} <= set(ids())
            assert {"E2E-009", "ECO-008", "T-13", "T-15", "DSC-016", "AUD-009"} <= set(ids())
        if revision.startswith("61d6206"):
            assert {"ECO-008", "AUD-009"} <= set(ids())
        if revision.startswith("eabcdef"):
            assert {"ECO-001", "E2E-009", "LIF-008", "REP-006", "SRC-009"} <= set(ids())
        if revision.startswith("3239f26"):
            assert {"DSC-016", "EVA-011", "EVA-012"} <= set(ids())
        if revision.startswith("bab6fae"):
            assert {"DSC-011", "DSC-016", "DSC-084", "EVA-011", "E2E-009", "SRC-010"} <= set(ids())
        if revision.startswith("deea5f9"):
            assert {"EVA-011", "T-13", "DSC-011"} <= set(ids()) and "T-14" not in ids()
        layout()
    archive = data["historical"]["items"]
    current = {
        ref
        for run in installed["reports"]
        if run["revision"] == installed["candidate"]
        for ref in run["tests"]
    }
    prior = set(installed["tests"]) - current
    old = data["historical"]["tests"].keys() - current - prior
    for selector in (
        "none",
        "all",
        "some",
        "same",
        "all-seen",
        "full-current",
        "no-current",
        "unseen",
    ):
        page.locator("#archive").select_option(selector)

        def includes(key: str, selector: str = selector) -> bool:
            refs = set(data["items"][key]["tests"])
            count = len(refs)
            past = archive[key]["recorded"]
            return {
                "all-seen": bool(count) and refs <= (current | prior | old),
                "unseen": bool(refs - current - prior - old),
                "no-current": bool(count) and not refs & current,
                "full-current": bool(count) and refs <= current,
                "all": bool(count) and past == count,
                "none": past == 0,
                "some": 0 < past < count,
                "same": bool(count) and archive[key]["both_same"] == count,
            }[selector]

        assert set(ids()) == {k for k in archive if includes(k)}
    missing_id = max(ids(), key=lambda k: data["records"][k]["absent"])
    page.locator(f"#{missing_id}").press("Enter")
    for field, n in data["records"][missing_id].items():
        assert detail.locator(f'[data-group="{field}"]').inner_text() == str(n)
    detail.locator(".missing summary").click()
    nodes = detail.locator(".missing a")
    missing = set(data["items"][missing_id]["tests"]) - current - prior - old
    assert nodes.count() == len(missing) > 0 and nodes.first.is_visible()
    assert set(nodes.all_text_contents()) == {ref.split("::")[1] for ref in missing}
    layout()
    page.locator("#modules").click()
    page.locator("#archive").select_option("unseen")
    assert len(ids()) == 116
    page.locator("#archive").select_option("full-current")
    assert len(ids()) == 14
    page.locator("#archive").select_option("no-current")
    assert len(ids()) == 21
    page.locator("#work").click()
    page.locator("#list").click()
    assert len(ids()) == len(tasks)
    layout()
    return dict(
        criteria=len(data["items"]),
        tasks=len(tasks),
        ready=data["ready"],
        awaiting=data["awaiting"],
    )


def main() -> None:
    if not __debug__:
        raise SystemExit("Checks require assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", type=Path, required=True)
    parser.add_argument("--graph", type=Path, default=Path(__file__).with_name("graph.html"))
    options = parser.parse_args()
    raw = options.graph.read_bytes()
    errors: list[str] = []
    records = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=options.chromium, headless=True)
        for width, height in ((1410, 890), (390, 844)):
            mobile = width < 700
            page = browser.new_page(viewport={"width": width, "height": height}, is_mobile=mobile)
            page.set_default_timeout(4000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda req: errors.append(req.url))
            page.context.set_offline(True)
            page.set_content(raw.decode("utf-8"))
            records[str(width)] = inspect(page, mobile=mobile)
            page.close()
        assert not errors, errors
        assert records["1410"] == records["390"]
        print(
            json.dumps(
                dict(
                    graph=hashlib.sha256(raw).hexdigest(), chromium=browser.version, widths=records
                )
            )
        )
        browser.close()


if __name__ == "__main__":
    main()
