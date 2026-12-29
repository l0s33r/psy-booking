"""Public preview parsing without any network connections."""

import pytest

from bot.channel_feed import parse_preview


def message(number, content="Мысли <b>о жизни</b><br/>Заметки &amp; вопросы"):
    return f'''<div class="tgme_widget_message js-widget_message" data-post="berezhny_dialog/{number}">
        <div><div class="tgme_widget_message_text js-message_text">{content}</div></div>
        <a><time datetime="2026-03-01T10:00:00+00:00">10:00</time></a></div>'''


def test_preview_is_plain_text_recent_and_unique():
    posts = parse_preview("".join(message(i) for i in [3, 10, 9, 10, 4]))
    assert [p["id"] for p in posts] == ["10", "9", "4"]
    assert posts[0]["text"] == "Мысли о жизни\nЗаметки & вопросы"
    assert posts[0]["date"] == "2026-03-01T10:00:00+00:00"


@pytest.mark.parametrize("html", [
    "", message(1, ""), message(1, "x" * 8193), message("../bad"),
    message(2).replace("berezhny_dialog", "other"),
    message(3).replace("2026-03", "invalid"),
    message(4).replace("<b>", '<b class="tg-spoiler">'),
    message(5).replace("<b>", '<b class="tgme_widget_message_forwarded_from">'),
    message(6)[:-6],
])
def test_unusable_preview_cannot_replace_cache(html):
    with pytest.raises(ValueError):
        parse_preview(html)


def test_album_voice_round_and_short_posts():
    url = "https://cdn4.cdn-telegram.org/file/"
    album = "".join(f"""<a class="tgme_widget_message_photo_wrap" style="background-image:url('{url}{i}')"></a>"""
                    for i in (1, 2))
    voice = f'<audio src="{url}3"></audio>'
    video = f'<div class="tgme_widget_message_roundvideo_wrap"><video src="{url}4"></video></div>'
    posts = parse_preview(message(1, album) + message(2, voice) + message(3, video + "Привет!"))
    assert posts[0]["sources"] == [("round", url+"4")]
    assert posts[1]["sources"] == [("voice", url+"3")]
    assert posts[2]["sources"] == [("photo", url+"1"), ("photo", url+"2")]
    assert posts[1]["text"] == ""


@pytest.mark.parametrize("url", ["http://127.0.0.1", "https://cdn4.telesco.pe.evil/file/1",
                                 "https://cdn4.telesco.pe@localhost/file/1", "file:///etc/passwd"])
def test_only_known_media_hosts(url):
    assert parse_preview(message(1, f'<audio src="{url}"></audio>OK'))[0]["sources"] == []


def test_media_cache(tmp_path):
    import asyncio
    from bot.channel_feed import cache_media, download

    class Response:
        status = 200
        content_length = None

        def get(self, url, allow_redirects):
            assert not allow_redirects
            self.content = self
            self.url = url
            return self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def iter_chunked(self, size):
            yield b"OggSvoice" if self.url.endswith("1") else b"<html>"

    with pytest.raises(ValueError):
        asyncio.run(download(Response(), tmp_path, "voice", "url1", 3))
    assert not list(tmp_path.iterdir())
    post = {"id": "1", "sources": [("voice", "url1"), ("voice", "url2")]}
    keep = asyncio.run(cache_media(Response(), tmp_path, [post]))
    assert post["incomplete"] and "sources" not in post
    assert keep == {post["media"][0]["file"]} == {p.name for p in tmp_path.iterdir()}
    assert (tmp_path / keep.pop()).read_bytes() == b"OggSvoice"


@pytest.mark.parametrize("blocked", ["cdn-telegram.org", "telesco.pe"])
def test_real_preview_photo_with_one_unavailable_cdn(tmp_path, blocked):
    import asyncio
    import aiohttp
    from bot.channel_feed import cache_media

    requested = []

    class Session:
        status = 200
        content_length = None

        def get(self, url, allow_redirects):
            assert not allow_redirects
            requested.append(url)
            if blocked in url:
                raise aiohttp.ClientConnectionError()
            self.content = self
            return self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def iter_chunked(self, size):
            yield b"\xff\xd8\xff\xe0"

    path = "/file/example_1-x.jpg?size=1&key=test"
    html = message(69, f"""<a class="tgme_widget_message_photo_wrap"
        style="background-image:url('https://cdn4.telesco.pe{path}')">
        <div class="tgme_widget_message_photo"></div></a>""")
    posts = parse_preview(html)
    asyncio.run(cache_media(Session(), tmp_path, posts))
    assert posts[0]["media"][0]["file"].endswith(".jpg")
    assert "incomplete" not in posts[0]
    assert requested == ["https://cdn4.cdn-telegram.org" + path] + (
        ["https://cdn4.telesco.pe" + path] if blocked == "cdn-telegram.org" else [])


def test_server_outage_preserves_public_attachment(tmp_path):
    import asyncio
    from bot.channel_feed import cache_media

    class Offline:
        def get(self, url, allow_redirects):
            raise asyncio.TimeoutError()

    source = "https://cdn4.telesco.pe/file/sample.jpg"
    posts = parse_preview(message(69, f"""<a class="tgme_widget_message_photo_wrap"
        style="background-image:url('{source}')"></a>"""))
    asyncio.run(cache_media(Offline(), tmp_path, posts))
    assert posts[0]["media"] == [{"kind": "photo", "remote": source}]
