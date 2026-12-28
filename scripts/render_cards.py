"""Export the standalone card designs as JPEGs. Run after pages.mjs."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

cards = Path(__file__).resolve().parents[1] / "site" / "cards"
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page(viewport={"width": 1200, "height": 900})
    page.route("https://cards.test/**", lambda route: route.fulfill(path=cards.parent / route.request.url.split("/", 3)[3].split("?")[0]))
    for path in sorted(cards.glob("*.html")):
        page.goto("https://cards.test/cards/" + path.name)
        page.add_style_tag(content="main{width:100%;padding:0}main>:not(article){display:none}.letter{margin:0;border-radius:0}")
        page.evaluate("document.fonts.ready")
        page.locator(".letter").screenshot(path=path.with_suffix(".jpg"), quality=92)
    browser.close()
