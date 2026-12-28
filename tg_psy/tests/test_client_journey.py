"""Exercise the private Telegram journey without contacting real accounts."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from aiogram.types import Message

from bot import config, db, ics, payment, profile, scheduler, telemost
from bot.handlers import admin, client

NOW = datetime(2029, 1, 1, 10)
DAY = "2029-01-02"


@pytest.fixture
def path(tmp_path, monkeypatch):
    path = str(tmp_path / "appointments.db")
    for module in (config, admin, client):
        monkeypatch.setattr(module, "DB_PATH", path)
    monkeypatch.setattr(config, "now_local", lambda: NOW)
    monkeypatch.setattr(config, "PAYMENT_DETAILS", "Test transfer")
    monkeypatch.setattr(client, "ADMIN_IDS", [41])
    db.init_db(path)
    db.add_availability(path, DAY, "10:00", "17:00")
    for uid in (1, 2):
        db.upsert_user(path, uid, "Client")
        db.set_user_consent(path, uid, config.CONSENT_VERSION)
    return path


def action(data, uid=1):
    user = SimpleNamespace(id=uid, full_name="<b>name</b>' OR 1=1 --", username=None)
    message = Mock(spec=Message, from_user=user, edit_text=AsyncMock(), answer=AsyncMock(),
                   photo=[SimpleNamespace(file_id="test", file_unique_id="first")])
    return SimpleNamespace(message=message, from_user=user, data=data, answer=AsyncMock())


def test_simultaneous_holds_and_replay(path):
    def hold(uid):
        return db.create_booking(path, uid, DAY, "10:00", require_window=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(hold, range(1, 9)))
    assert sum(bool(x) for x in results) == 1
    bid = next(x for x in results if x)
    assert not db.mark_payment_verified(path, bid, "prepay", 0)
    assert db.mark_payment_submitted(path, bid, "prepay", "one", "image")
    assert db.mark_payment_rejected(path, bid, "prepay", 1)
    assert db.mark_payment_submitted(path, bid, "prepay", "two", "image")
    assert not db.mark_payment_verified(path, bid, "prepay", 1)
    moved = db.reschedule_booking(path, bid, "telegram", str(db.get_booking(path, bid)["tg_id"]),
                                  DAY, "11:00", require_window=True)
    assert db.mark_payment_verified(path, moved, "prepay", 2)
    assert not db.mark_payment_submitted(path, moved, "final", "two", "image")
    assert db.mark_payment_submitted(path, moved, "final", "three", "image")
    assert db.mark_payment_verified(path, moved, "final", 3)
    assert db.payment_proof_exists(path, "two")
    uid = db.get_booking(path, moved)["tg_id"]
    assert not db.create_booking(path, uid, DAY, "12:00", require_window=True)
    db.delete_telegram_user(path, uid)
    assert not db.payment_proof_exists(path, "two")
    assert not db.payment_proof_exists(path, "three")


@pytest.mark.parametrize("fmt,amount", [("regular", 750), ("diag", 500), ("extended", 1000)])
def test_private_booking_and_recovery(path, fmt, amount, monkeypatch):
    bot = AsyncMock()
    bot.send_message.return_value.message_id = 7
    bot.send_photo.return_value.message_id = 8
    cb = action(f"confirm|{DAY}|10:00|{fmt}")
    asyncio.run(client.confirm_booking(cb, bot))
    assert f"50% · {amount} ₽" in cb.message.edit_text.await_args.args[0]
    assert "10:15:00" in cb.message.edit_text.await_args.args[0]
    booking, = db.get_user_bookings(path, 1)
    bid = booking["id"]
    assert booking["payment_prepay_amount"] == amount
    assert not db.queue_booking_notice(path, bid, "unconfirmed")
    asyncio.run(client.booking_meeting_link(action(f"calendar|{bid}"), bot))
    bot.send_document.assert_not_awaited()
    asyncio.run(client.payment_photo(cb.message, bot))
    assert "&lt;b&gt;" in bot.send_photo.await_args.kwargs["caption"]
    review = action(f"pay_ok|{bid}|prepay|1", uid=41)
    review.message = None
    bot.send_document.side_effect = OSError()
    bot.send_message.side_effect = OSError()
    asyncio.run(admin.confirm_payment(review, bot))
    assert "вы записаны" in db.due_channel_messages(path, "telegram")[0]["text"]
    bot.send_document.reset_mock(side_effect=True)
    asyncio.run(client.payment_photo(cb.message, bot))
    assert "после встречи" in cb.message.answer.await_args.args[0]
    assert db.payment_booking(path, bid)["payment_state"] == "awaiting_final"
    asyncio.run(client.booking_meeting_link(action(f"calendar|{bid}", 2), bot))
    bot.send_document.assert_not_awaited()
    asyncio.run(client.booking_meeting_link(action(f"calendar|{bid}"), bot))
    bot.send_document.assert_awaited_once()
    db.save_meeting(path, bid, "test", "https://telemost.yandex.ru/j/test")
    early = action(f"link|{bid}")
    asyncio.run(client.booking_meeting_link(early, bot))
    early.message.answer.assert_not_awaited()
    monkeypatch.setattr(config, "now_local", lambda: NOW + timedelta(hours=23, minutes=45))
    for uid in (2, 1):
        link = action(f"link|{bid}", uid)
        asyncio.run(client.booking_meeting_link(link, bot))
        assert link.message.answer.await_count == int(uid == 1)
    monkeypatch.setattr(config, "now_local", lambda: NOW + timedelta(hours=26))
    asyncio.run(scheduler._scan(bot, None, None))
    asyncio.run(scheduler._scan(bot, None, None))
    queued = db.due_channel_messages(path, "telegram")
    assert sum("Остаток к оплате" in row["text"] for row in queued) == 1
    asyncio.run(client.payment_photo(cb.message, bot))
    assert db.payment_booking(path, bid)["payment_state"] == "awaiting_final"
    cb.message.photo[-1].file_unique_id = "second"
    asyncio.run(client.payment_photo(cb.message, bot))
    assert db.payment_booking(path, bid)["payment_state"] == "final_submitted"
    db.delete_telegram_user(path, 1)
    assert not db.due_channel_messages(path, "telegram")


def test_reminder_cancellation_and_move(path):
    bid = db.create_booking(path, 1, DAY, "10:00", payment_state="awaiting_final")
    assert db.queue_booking_notice(path, bid, "old")
    new = db.reschedule_booking(path, bid, "telegram", "1", DAY, "11:00", require_window=True)
    assert not db.due_channel_messages(path, "telegram")
    assert db.queue_booking_notice(path, new, "new")
    assert db.cancel_booking(path, new)
    assert not db.due_channel_messages(path, "telegram")


def test_callback_validation(path):
    bot = AsyncMock()
    for value in ("9" * 63, "1 OR 1=1", "1|2", "²"):
        asyncio.run(client.confirm_cancel_my_booking(action(f"cancel_yes|{value}"), bot))
        asyncio.run(admin.confirm_payment(action(f"pay_ok|{value}|prepay|1"), bot))
    for value in ("10:00|extended|diag", "10:00|zero", "x'--|diag"):
        asyncio.run(client.confirm_booking(action(f"confirm|{DAY}|{value}"), bot))
    assert not db.get_user_bookings(path, 1)
    assert db.get_user(path, 2)


def test_calendar_utf8_injection():
    data = ics.build_ics(uid="test\rATTENDEE:bad", date=DAY, time="10:00",
                         description="Я" * 150 + "\r\nEND:VEVENT")
    assert all(len(line) <= 75 for line in data.split(b"\r\n"))
    assert data.count(b"\r\nEND:VEVENT") == 1 and b"\rATTENDEE:" not in data
    assert b"DTSTAMP:" in data and b"CLASS:PRIVATE" in data
    assert data.count(b"BEGIN:VALARM") == 2 and b"TRIGGER:-PT15M" in data
    assert "Я" * 150 in data.decode().replace("\r\n ", "")


@pytest.mark.parametrize("url", [
    "https://telemost.yandex.ru.evil.invalid/j/1", "https://name@telemost.yandex.ru/j/1",
    "http://telemost.yandex.ru/j/1", "https://telemost.yandex.ru/j/1\n", "https://[",
])
def test_untrusted_link(url):
    assert not telemost.valid_url(url)


def test_profile_is_scoped_and_idempotent(path):
    db.set_meta(path, "profile:77:portrait-1", "done")
    bot = AsyncMock(id=77)
    bot.get_me.return_value.username = "different_bot"
    asyncio.run(profile.publish(bot))
    bot.set_my_name.assert_not_awaited()
    bot.get_me.return_value.username = profile.USERNAME
    bot.set_my_profile_photo.side_effect = TimeoutError()
    with pytest.raises(TimeoutError):
        asyncio.run(profile.publish(bot))
    bot.set_my_profile_photo.reset_mock(side_effect=True)
    asyncio.run(profile.publish(bot))
    asyncio.run(profile.publish(bot))
    bot.set_my_profile_photo.assert_awaited_once()
    assert bot.set_my_profile_photo.await_args.kwargs["photo"].photo.path.read_bytes().startswith(b"\xff\xd8")
    assert {call.kwargs["language_code"] for call in bot.set_my_name.await_args_list} == {"", "en", "ru"}

    for name, short, description in (profile.RU, profile.EN):
        assert len(name) <= 64 and len(short) <= 120 and len(description) <= 512
    assert "психолог" in profile.RU[1] and "психолог" in profile.RU[2]
    assert "psychologist" in profile.EN[1] and "psychologist" in profile.EN[2]
