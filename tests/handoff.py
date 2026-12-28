"""Check a browser-selected appointment through the bot, with transport mocked."""
import asyncio
import json
import os
import sys
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, urlsplit

from aiogram.types import Message
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(sys.argv[1]) / "tg_psy"))
os.environ["ADMIN_ID"] = "321"
from bot import config, db
from bot.handlers import admin, client

BASE = os.environ["BASE_URL"]


def choose():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(locale="ru-RU", reduced_motion="reduce", viewport={"width": 390, "height": 844})
        page.goto(BASE)
        page.locator("#cookieDecline").click()
        page.locator("#nextSlot").click()
        page.locator("#sessionType").select_option("diag")
        assert page.locator("option[value=extended]").is_disabled()
        page.locator("#botTg").wait_for()
        url = page.locator("#botTg").get_attribute("href")
        assert urlsplit(url).path == "/example_test_bot"
        browser.close()
        return parse_qs(urlsplit(url).query)["start"][0]


def first_action(method):
    return method.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data


async def book(payload):
    user = SimpleNamespace(id=123, full_name="A & B", username=None)
    message = Mock(spec=Message, from_user=user, text="/start " + payload,
                   answer=AsyncMock(), edit_text=AsyncMock(), photo=[SimpleNamespace(file_id="proof")])
    bot = AsyncMock()
    bot.send_message.return_value.message_id = 42
    bot.send_photo.return_value.message_id = 43
    await client.cmd_start(message, AsyncMock())
    callback = SimpleNamespace(data=first_action(message.answer), from_user=user,
                               message=message, answer=AsyncMock())
    assert callback.data.startswith("consent|yes|deep|")
    assert db.get_user(config.DB_PATH, user.id) is None
    assert not db.get_user_bookings(config.DB_PATH, user.id)
    await client.consent_choice(callback)
    callback.data = first_action(message.edit_text)
    assert callback.data.startswith("confirm|")
    await client.confirm_booking(callback, bot)
    booking, = db.get_user_bookings(config.DB_PATH, user.id)
    assert booking["payment_state"] == "awaiting_prepay"
    assert booking["time"] == "10:00" and booking["format"] == "diag"
    with urllib.request.urlopen(BASE + "/api/availability.php", timeout=5) as response:
        day = json.load(response)["days"][booking["date"]]
        assert not any(slot["free"] for slot in day)

    await client.payment_photo(message, bot)
    assert "A &amp; B" in bot.send_photo.await_args.kwargs["caption"]
    callback.data = first_action(bot.send_photo)
    assert not await admin.IsAdmin()(callback)
    callback.from_user = SimpleNamespace(id=321)
    assert await admin.IsAdmin()(callback)
    callback.message = None
    await admin.confirm_payment(callback, bot)
    assert db.payment_booking(config.DB_PATH, booking["id"])["payment_state"] == "awaiting_final"
    assert any(row["message_id"] == 43 for row in db.notifications_due(config.DB_PATH, "2000-01-01", 1))
    bot.send_document.assert_awaited_once()
    assert b"BEGIN:VEVENT" in bot.send_document.await_args.args[1].data
    assert "вы записаны" in bot.send_document.await_args.kwargs["caption"]

    callback.from_user = user
    callback.message = message
    callback.data = f"reschedule|{booking['id']}"
    await client.start_reschedule(callback)
    new_date = first_action(message.edit_text).split("|")[1]
    assert new_date != booking["date"]
    callback.data = f"confirm_reschedule|{new_date}|12:00"
    await client.confirm_reschedule(callback, bot)
    moved = db.payment_booking(config.DB_PATH, booking["id"])
    assert moved["date"] == new_date and moved["payment_state"] == "awaiting_final"
    assert bot.send_document.await_count == 2
    assert b"T120000" in bot.send_document.await_args.args[1].data
    assert "перенёс запись" in bot.send_message.await_args.args[1]
    callback.data = f"cancel_yes|{moved['id']}"
    await client.confirm_cancel_my_booking(callback, bot)
    assert db.get_booking(config.DB_PATH, moved["id"])["status"] == "cancelled"
    with urllib.request.urlopen(BASE + "/api/availability.php", timeout=5) as response:
        days = json.load(response)["days"]
        assert days[booking["date"]][0]["free"] and all(s["free"] for s in days[new_date])


if __name__ == "__main__":
    asyncio.run(book(choose()))
    print("Browser to Telegram, reservation, deposit review, calendar, rescheduling and cancellation OK")
