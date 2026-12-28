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
