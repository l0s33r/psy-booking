"""Exercise canonical pages, private referral links, document navigation and CSP."""
import json
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8765")
ORIGIN = "https://juliaturbasova.ru"


def get(path):
    with urlopen(BASE + path, timeout=8) as result:
        return result.read().decode("utf-8")


def indexing():
    urls = [node.text for node in ET.fromstring(get("/sitemap.xml")).iterfind(".//{*}loc")]
    assert len(set(urls)) == len(urls) == 24
    sitemap = ET.fromstring(get("/sitemap.xml"))
    for entry in sitemap:
        url = entry.find("{*}loc").text
        if "/docs/" in url:
            continue
        pairs = {link.get("hreflang"): link.get("href") for link in entry.findall("{*}link")}
        assert set(pairs) == {"ru", "en", "x-default"}, url
        assert pairs["ru"] == pairs["x-default"] and set(pairs.values()) <= set(urls)
        assert (pairs["en"] if "/en/" in url else pairs["ru"]) == url
    assert f"Sitemap: {ORIGIN}/sitemap.xml" in get("/robots.txt")
    for url in urls:
        assert url.startswith(ORIGIN + "/")
        path = urlsplit(url).path
        html = get(path)
        assert f'rel="canonical" href="{url}"' in html, url
        assert html.count("<h1") == 1 and 'name="description"' in html
        if path.startswith("/docs/"):
            assert 'data-l="en"' in html and 'data-l="ru"' in html
            continue
        lang = "en" if path.startswith("/en/") else "ru"
        assert f'<html lang="{lang}">' in html
        for locale in ("en", "ru", "x-default"):
            assert re.search(f'hreflang="{locale}" href="([^"]+)"', html)[1] in urls
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)[1])
        assert graph["@context"] == "https://schema.org"
        assert graph["@graph"][0]["@type"] == "Person"
        if path.endswith(".html") and not any(path.endswith("/" + topic + ".html") for topic in ("anxiety", "relationships", "burnout")):
            crumbs = next(item for item in graph["@graph"] if item["@type"] == "BreadcrumbList")
            assert crumbs["itemListElement"][-1]["item"] == url
            assert '<a class="more" href="' + ("/en/" if lang == "en" else "/") + '#education">' in html
        if path.endswith("/guides.html"):
            collection = next(item for item in graph["@graph"] if item["@type"] == "CollectionPage")
            assert len(collection["mainEntity"]["itemListElement"]) == 7
        if any(path.endswith("/" + slug + ".html") for slug in
               ("choose-psychologist", "online-session", "session-fees", "booking-privacy")):
            assert 'datetime="2027-01-01"' in html
            assert not any(item["@type"] == "Article" for item in graph["@graph"])
            assert 'name="author"' not in html
            assert '<script defer' not in html
        if path.endswith("/first-visit.html"):
            assert "1000" in html and "Telegram" in html
            assert not any(item["@type"] == "Article" for item in graph["@graph"])


def browser_checks(engine):
    with sync_playwright() as pw:
        browser = getattr(pw, engine).launch(executable_path=os.getenv("CHROMIUM") if engine == "chromium" else None)
        page = browser.new_page(viewport={"width": 360, "height": 760}, locale="ru-RU", reduced_motion="reduce")
        page.set_default_timeout(4500)
        errors, analytics = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if "Content Security Policy" in m.text else None)
        page.route("https://mc.yandex.ru/**", lambda route: (analytics.append(route.request.url), route.abort()))
        # PHP's development server does not apply Apache headers.
        csp = re.search(r'Content-Security-Policy "([^"]+)"', (Path(os.getenv("PUBLIC_ROOT", "site")) / ".htaccess").read_text())[1]

        def restrict(route):
            response = route.fetch()
            route.fulfill(response=response, headers={**response.headers, "Content-Security-Policy": csp})

        page.route(BASE + "/**", lambda route: restrict(route) if route.request.resource_type == "document" else route.continue_())
        page.goto(BASE + "/en/?gift=rest#share")
        expect(page.locator("#greeting")).to_have_text("Time for a pause")
        page.locator("#cookieDecline").click()
        page.locator("[data-gift=kind]").click()
        page.locator("[data-lang=ru]").click()
        expect(page.locator("#greeting")).to_have_text("Можно быть к себе добрее")
        page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
        page.locator("#copy").click()
        expect(page.locator("#copyLink")).to_have_value(ORIGIN + "/cards/kind.html")
        page.evaluate("""() => {
            window.open = url => window.sharedURL = url;
            Object.defineProperty(navigator, 'share', {configurable:true, value:undefined});
        }""")
        page.locator("#send").click()
        shared = page.evaluate("window.sharedURL")
        assert shared == "https://t.me/juliaturbasovabot?start=card_kind"
        page.evaluate("""() => {
            Object.defineProperty(navigator, 'canShare', {value: ({files}) => !!files.length});
            Object.defineProperty(navigator, 'share', {value: async ({files}) => {
                const button = document.querySelector('#send');
                const file = files?.[0];
                button.dataset.shared = file?.name || 'missing';
                button.dataset.type = file?.type || '';
                button.dataset.bytes = String(file?.size || 0);
            }});
        }""")
        page.locator("#send").click()
        # Playwright's string predicate uses dynamic evaluation on some browser
        # versions. Keep the production CSP active and observe the mock via DOM.
        send = page.locator("#send")
        expect(send).to_have_attribute("data-shared", "kind.jpg")
        expect(send).to_have_attribute("data-type", "image/jpeg")
        assert int(send.get_attribute("data-bytes")) > 10000
        assert page.locator("#saveCard").get_attribute("href").endswith("/cards/kind.jpg")
        page.locator(".nav-toggle").click()
        page.locator(".nav .btn").click()
        expect(page.locator("#booking")).to_be_in_viewport()
        page.locator("#nextSlot").click()
        page.locator("#sessionType").select_option("diag")
        current = page.locator("#botTg").get_attribute("href")
        page.locator("[data-lang=en]").click()
        assert page.locator("#botTg").get_attribute("href") == current
        expect(page.locator("#sessionType")).to_have_value("diag")
        for prefix in ("", "en/"):
            page.goto(BASE + f"/{prefix}guides.html")
            expect(page.locator(".reading-card")).to_have_count(7)
            expect(page.locator(".guide-author")).to_be_visible()
            page.locator(".reading-card").first.click()
            expect(page.locator("article h1")).to_be_visible()
            page.go_back()
            expect(page.locator(".reading-card")).to_have_count(7)
            page.locator(".related a[href$='first-visit.html']").click()
            expect(page.locator(".visit-facts")).to_be_visible()
            expect(page.locator(".guide-author a[href$='#education']")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.locator("main .btn").click()
            expect(page.locator("#booking")).to_be_in_viewport()
        for key in ("here", "kind", "rest", "en-here", "en-kind", "en-rest"):
            page.goto(BASE + f"/cards/{key}.html")
            assert page.locator('meta[property="og:image"]').get_attribute("content") == ORIGIN + f"/cards/{key}.jpg"
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            expect(page.locator("article h1")).to_be_visible()
            expect(page.locator("section p")).to_be_visible()
        for slug in ("privacy", "terms", "consent", "cookies"):
            page.goto(BASE + f"/docs/{slug}.html?lang=en")
            expect(page.locator("html")).to_have_attribute("lang", "en")
            expect(page.locator("#print")).to_be_visible()
            expect(page.locator("div[data-l=en]")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), slug
            page.locator("[data-lang=ru]").click()
            expect(page.locator("div[data-l=ru]")).to_be_visible()
            if slug != "cookies":
                page.locator("summary").click()
                expect(page.locator(".contents a").first).to_be_visible()
                page.locator(".contents a").first.click()
                expect(page.locator("div[data-l=ru] h2").first).to_be_in_viewport()
        page.route("https://cdn4.cdn-telegram.org/file/test.jpg", lambda route: route.abort())
        sample = Path(os.getenv("PUBLIC_ROOT", "site")) / "images/julia-1-420.webp"
        page.route("https://cdn4.telesco.pe/file/test.jpg",
                   lambda route: route.fulfill(path=sample, content_type="image/webp"))
        page.goto(BASE + "/?lang=ru#channel")
        cards = page.locator("#posts button")
        expect(cards).to_have_count(3)
        expect(cards.first).to_contain_text("марта")
        thumb = cards.first.locator("img")
        thumb.scroll_into_view_if_needed()
        expect(thumb).to_have_attribute("src", "https://cdn4.telesco.pe/file/test.jpg")
        assert thumb.evaluate("img => img.decode().then(() => img.naturalWidth > 0)")
        cards.first.focus()
        page.keyboard.press("Enter")
        reader = page.locator("#reader")
        expect(reader).to_be_visible()
        expect(reader.locator(".hint")).to_contain_text("только в Telegram")
        expect(reader.locator("img")).to_have_count(2)
        expect(reader.locator("img").first).to_be_visible()
        expect(reader.locator("p")).to_contain_text("<script>")
        expect(reader.locator("a")).to_have_attribute("href", "https://t.me/berezhny_dialog/12")
        page.keyboard.press("Escape")
        expect(cards.first).to_be_focused()
        page.locator("[data-lang=en]").click()
        expect(cards.first).to_contain_text("Open post")
        expect(cards.nth(1)).to_contain_text("Voice message")
        cards.nth(1).click()
        expect(reader.locator("audio[controls]")).to_have_attribute("preload", "none")
        reader.locator("button").click()
        expect(reader.locator("audio")).to_have_count(0)
        cards.last.click()
        expect(reader.locator("video.round[controls]")).to_have_attribute("preload", "none")
        reader.locator("button").click()
        expect(reader).not_to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.route(BASE + "/api/channel.php", lambda route: route.fulfill(status=503, body=""))
        with page.expect_response(BASE + "/api/channel.php"):
            page.goto(BASE + "/en/?lang=en#channel")
        expect(page.locator("#posts")).to_be_hidden()
        expect(page.locator("#channel .feed-head a")).to_be_visible()
        assert not errors, errors
        assert not analytics, analytics
        browser.close()


if __name__ == "__main__":
    indexing()
    for engine in os.getenv("BROWSERS", "chromium").split(","):
        browser_checks(engine)
        print(engine, "OK")
    print("Public pages, CSP, cards, languages and documents OK")
