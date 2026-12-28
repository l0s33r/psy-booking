"""Consent, deletion and sharing rules in the client interfaces."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import pytest

from bot import channel_flow, config, db
from bot.handlers import client


@pytest.fixture
def path(tmp_path, monkeypatch):
    path = str(tmp_path / "consent.db")
    db.init_db(path)
    monkeypatch.setattr(client, "DB_PATH", path)
    return path


def message():
    return SimpleNamespace(from_user=SimpleNamespace(id=64291, full_name="Test person"),
                           text="/start", answer=AsyncMock(), photo=[object()])


def test_open_and_decline_does_not_create_a_profile(path):
    msg = message()
    asyncio.run(client.cmd_start(msg, AsyncMock()))
    markup = msg.answer.await_args.kwargs["reply_markup"]
    callback = SimpleNamespace(from_user=msg.from_user, data=markup.inline_keyboard[1][0].callback_data,
                               message=SimpleNamespace(edit_text=AsyncMock()), answer=AsyncMock())
    asyncio.run(client.consent_choice(callback))
    asyncio.run(client.payment_photo(msg, AsyncMock()))
    assert db.get_user(path, 64291) is None
    assert db.get_meta(path, channel_flow.reschedule_key("telegram", "64291")) is None


@pytest.mark.parametrize("channel", ["vk", "max"])
def test_public_actions_and_decline_leave_no_profile(path, channel):
    for action in ("start", "help", "privacy", "/start book_20300105_1000_diag", "consent|no"):
        channel_flow.handle(path, channel, "42", "Test", action)
    assert db.get_channel_user(path, channel, "42") is None
    assert db.get_meta(path, f"channel_pending:{channel}:42") is None


def test_erasure_clears_pending_identifiers(path):
    db.set_user_consent(path, 64291, config.CONSENT_VERSION)
    keys = ["channel_pending_reschedule:telegram:64291", "channel_pending:telegram:64291"]
    for key in keys:
        db.set_meta(path, key, "3")
    db.delete_telegram_user(path, 64291)
    assert all(db.get_meta(path, key) is None for key in keys)


def test_document_links_cover_both_languages():
    links = {button.url for row in client.document_menu().inline_keyboard for button in row}
    for language in ("ru", "en"):
        for doc in ("privacy", "consent", "terms", "cookies"):
            assert f"https://juliaturbasova.ru/docs/{doc}.html?lang={language}" in links
    assert len(links) == 10


def test_share_links_are_public_and_contain_no_client_identifier(path):
    msg = message()
    asyncio.run(client.share_card(msg))
    rows = msg.answer.await_args.kwargs["reply_markup"].inline_keyboard
    for row, card in zip(rows[:3], ("here", "kind", "rest"), strict=True):
        url = urlsplit(row[0].url)
        assert url.hostname == "t.me"
        assert "64291" not in row[0].url
        assert parse_qs(url.query)["url"] == [f"https://juliaturbasova.ru/?gift={card}#share"]
    assert db.get_user(path, 64291) is None


@pytest.mark.parametrize("text", ["/starter book_20301231_1155", "/start book_20301231_2400",
                                   "/start book_20301231_1160", "/start book_20301231_1000_diag|123"])
def test_invalid_start_parameters_are_rejected(text):
    assert channel_flow.parse_start_payload(text) is None
