"""Exercise the real PHP calendar, then simulate network failures and empty days."""
import os
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8765")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(locale="en-GB")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("response", lambda response: errors.append(response.url) if response.status >= 400 else None)
        page.goto(BASE)
        page.evaluate("document.fonts.ready")
        times = page.locator("#times button")
        dates = page.locator("#dates button")
        expect(times.first).to_be_visible()
        assert dates.first.locator("b").inner_text()
        assert "undefined" not in dates.first.get_attribute("aria-label")
        for width in (320, 375, 390, 760, 761, 768, 820, 900, 950, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 850})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
            expect(page.locator("header .button")).to_be_visible()
            times.first.press("Enter")
            expect(page.locator("#review")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        link = page.locator("#telegram")
        first = dates.first.get_attribute("value")
        href = urlsplit(link.get_attribute("href"))
        assert href.netloc == "t.me" and href.path == "/example_test_bot"
        assert parse_qs(href.query)["start"] == [f"book_{first.replace('-', '')}_1000_diag"]
        assert "11:00" not in times.all_text_contents()
        dates.last.click()
        expect(link).to_be_hidden()
        page.locator("[value=extended]").check()
        assert dates.first.get_attribute("value") != first
        times.first.click()
        assert link.get_attribute("href").endswith("_extended")
        page.locator("[value=regular]").check()
        expect(link).to_be_hidden()
        times.first.click()
        assert link.get_attribute("href").endswith("_regular")

        pattern = "**/api/availability.php"
        page.route(pattern, lambda route: route.abort())
        page.locator("#refresh").click()
        expect(page.locator("#status")).to_contain_text("Couldn’t")
        expect(link).to_be_hidden()
        assert link.get_attribute("href") is None
        page.route(pattern, lambda r: r.fulfill(json={
            "days": {}, "extended": {}, "tz": "Europe/Moscow",
            "serverTime": "2030-12-18T12:00:00+03:00"
        }))
        page.evaluate("window.dispatchEvent(new Event('online'))")
        expect(page.locator("#status")).to_contain_text("No times")
        page.unroute(pattern)
        page.locator("#refresh").click()
        expect(times.first).to_be_visible()
        for doc in ("consent", "privacy", "terms", "cookies"):
            page.set_viewport_size({"width": 320, "height": 720})
            assert page.goto(f"{BASE}/docs/{doc}.html").ok
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), doc
        assert not errors, errors
        browser.close()
    print("Browser smoke OK")


if __name__ == "__main__":
    main()
