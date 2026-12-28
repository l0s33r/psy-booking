"""Consent, deletion and sharing rules in the client interfaces."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from aiogram.types import Message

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


def test_card_delivery_has_no_booking_or_caption(path):
    msg = message()
    asyncio.run(client.share_card(msg))
    rows = msg.answer.await_args.kwargs["reply_markup"].inline_keyboard
    for row, key in zip(rows[:3], ("here", "kind", "rest"), strict=True):
        data = row[0].callback_data
        assert data == f"card|{key}"
        photo = AsyncMock()
        cb = SimpleNamespace(data=data, answer=AsyncMock(), message=Mock(spec=Message, answer_photo=photo))
        asyncio.run(client.send_card(cb))
        photo.assert_awaited_once()
        file, = photo.await_args.args
        assert file.path.name == key + ".jpg" and file.path.read_bytes().startswith(b"\xff\xd8")
        assert "caption" not in photo.await_args.kwargs
    cb.data = "card|../avatar"
    asyncio.run(client.send_card(cb))
    photo.assert_awaited_once()
    assert db.get_user(path, 64291) is None


@pytest.mark.parametrize("text", ["/starter book_20301231_1155", "/start book_20301231_2400",
                                   "/start book_20301231_1160", "/start book_20301231_1000_diag|123"])
def test_invalid_start_parameters_are_rejected(text):
    assert channel_flow.parse_start_payload(text) is None


@pytest.mark.parametrize("key", ["here", "kind", "rest", "en_here", "en_kind", "en_rest"])
def test_card_start_sends_only_the_selected_photo(path, key):
    msg = message()
    msg.text = "/start card_" + key
    msg.answer_photo = AsyncMock()
    asyncio.run(client.cmd_start(msg, AsyncMock()))
    msg.answer.assert_not_awaited()
    photo, = msg.answer_photo.await_args.args
    assert photo.path.name == key.replace("_", "-") + ".jpg" and photo.path.exists()
    assert db.get_user(path, msg.from_user.id) is None
