"""Admin (psychologist) handlers."""

import asyncio
import html
import logging
import re
from datetime import datetime
from urllib.parse import urlparse

from aiogram import Bot, F, Router
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from bot import channels, db, ics, keyboards, payment, privacy, telemost
from bot.config import ADMIN_IDS, BOT_RETENTION_DAYS, DAYS_AHEAD, DB_PATH, WORK_END, WORK_START
from bot.handlers import (
    booking_channel,
    client_label,
    notify_client,
    safe_send_many,
    web_contact,
)
from bot.slots import format_date_label, upcoming_dates

router = Router(name="admin")

_HOURS_PATTERN = re.compile(r"^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$")


class IsAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        return event.from_user is not None and event.from_user.id in ADMIN_IDS


router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


class AdminStates(StatesGroup):
    waiting_hours = State()


def _dates() -> list[tuple[str, str]]:
    return [
        (iso_date, format_date_label(iso_date))
        for iso_date in upcoming_dates(DAYS_AHEAD)
    ]


def _is_valid_date(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


async def _edit_message(
    callback: CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    parse_mode: str | None = None,
) -> None:
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            text,
            reply_markup=reply_markup,
            parse_mode=parse_mode,
        )


def _windows_text(date: str) -> str:
    windows = db.get_availability(DB_PATH, date)
    if not windows:
        return "No working hours yet."
    lines = ["Working hours:"]
    lines.extend(f"• {start}–{end}" for start, end in windows)
    return "\n".join(lines)


def _schedule_text(date: str) -> str:
    bookings = db.get_bookings_for_date(DB_PATH, date)
    lines = [
        f"📆 <b>{format_date_label(date)}</b> ({date})",
        "",
        _windows_text(date),
        "",
        "<b>Bookings:</b>",
    ]
    if bookings:
        for booking in bookings:
            channel = booking_channel(booking)
            if booking.get("pii_purged_at"):
                suffix = " — data erased"
            elif channel == "web":
                suffix = " — website"
            elif channel == "telegram" and booking.get("tg_id") is not None:
                suffix = f" (Telegram ID {booking['tg_id']})"
            else:
                suffix = (
                    f" ({channels.label(channel)} ID "
                    f"{booking.get('channel_user_id') or '—'})"
                )
            lines.append(
                f"• {booking['time']} — {client_label(booking)}{suffix}"
            )
        lines.extend(
            [
                "",
                "💬 Tap a client’s name to open their profile and contact them "
                "directly. Clients on VK/MAX will receive cancellation messages from the bot; for "
                "website clients (🌐) use the contact details provided.",
            ]
        )
    else:
        lines.append("• none")

    return "\n".join(lines)


async def _show_hours_prompt(callback: CallbackQuery, date: str) -> None:
    await _edit_message(
        callback,
        f"📅 {format_date_label(date)}\n\nChoose how to add working hours:",
        keyboards.hours_keyboard(date),
    )


async def _show_schedule(callback: CallbackQuery, date: str) -> None:
    bookings = db.get_bookings_for_date(DB_PATH, date)
    await _edit_message(
        callback,
        _schedule_text(date),
        keyboards.schedule_keyboard(date, bookings),
        parse_mode="HTML",
    )


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "⚙️ Admin menu:",
        reply_markup=keyboards.admin_menu_keyboard(),
    )


@router.callback_query(F.data == "admin|menu")
async def admin_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _edit_message(
        callback,
        "⚙️ Admin menu:",
        keyboards.admin_menu_keyboard(),
    )
    await callback.answer()


ERASE_USAGE = (
    "🗑 <b>Data deletion</b>\n\n"
    "Command: <code>/erase &lt;booking code | booking ID | tg_id&gt;</code>\n\n"
    "Examples:\n"
    "• <code>/erase A7K9Q2</code> — booking by code;\n"
    "• <code>/erase id:42</code> — booking by id;\n"
    "• <code>/erase tg:123456789</code> — all data for Telegram client.\n\n"
    "If an unprefixed value matches both a booking and a client, the bot will "
    "ask for clarification before deleting anything. This cannot be undone: personal fields "
    "will be erased, active bookings cancelled, and notifications processed."
)


@router.message(Command("erase"))
async def cmd_erase(message: Message, bot: Bot) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].strip():
        await message.answer(ERASE_USAGE, parse_mode="HTML")
        return

    raw_target = parts[1].strip()
    try:
        target = await asyncio.to_thread(
            privacy.resolve_erase_target, DB_PATH, raw_target
        )
    except privacy.AmbiguousTarget as exc:
        if exc.matches:
            options = ", ".join(f"<code>/erase {m}</code>" for m in exc.matches)
            await message.answer(
                "⚠️ Ambiguous identifier. Nothing deleted. "
                f"Specify: {options}",
                parse_mode="HTML",
            )
        else:
            await message.answer(
                "ℹ️ No match: check the booking code, booking ID or tg_id."
            )
        return
    except Exception:  # noqa: BLE001 - DB errors must not crash the bot
        await message.answer("❌ Database error. Nothing deleted. Try again later.")
        return

    try:
        result = await asyncio.to_thread(
            privacy.erase_target, DB_PATH, target
        )
        db.queue_messages_for_bookings(DB_PATH, result["bookings"], due_at=0)
        await privacy.cleanup_due_messages(
            bot, DB_PATH, BOT_RETENTION_DAYS, max_attempts=3
        )
    except Exception:  # noqa: BLE001
        await message.answer("❌ Database error during deletion. Check logs.")
        return

    kind_label = {
        "ref": "booking by code",
        "id": "booking by id",
        "tg": "Telegram client",
    }.get(result["kind"], "booking")
    await message.answer(
        f"✅ Deleted: {kind_label}. Bookings processed: {len(result['bookings'])}. "
        "Personal fields erased; slot history kept without client data."
    )


@router.callback_query(F.data == "admin|erase")
async def show_erase_help(callback: CallbackQuery) -> None:
    await _edit_message(
        callback,
        ERASE_USAGE,
        keyboards.admin_menu_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "admin|hours")
async def show_hours_dates(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _edit_message(
        callback,
        "📅 Choose a date to add working hours:",
        keyboards.admin_dates_keyboard(_dates(), "adate"),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adate|"))
async def choose_hours_date(callback: CallbackQuery) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not _is_valid_date(parts[1]):
        await callback.answer("Invalid date", show_alert=True)
        return

    await _show_hours_prompt(callback, parts[1])
    await callback.answer()


@router.callback_query(F.data.startswith("hours_more|"))
async def add_more_hours(callback: CallbackQuery) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not _is_valid_date(parts[1]):
        await callback.answer("Invalid date", show_alert=True)
        return

    await _show_hours_prompt(callback, parts[1])
    await callback.answer()


@router.callback_query(F.data.startswith("hours_allday|"))
async def add_full_day(callback: CallbackQuery, state: FSMContext) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not _is_valid_date(parts[1]):
        await callback.answer("Invalid date", show_alert=True)
        return

    await state.clear()
    date = parts[1]
    try:
        db.add_availability(DB_PATH, date, WORK_START, WORK_END)
    except ValueError:
        await callback.answer("Could not add hours", show_alert=True)
        return

    await _edit_message(
        callback,
        f"✅ Added: {WORK_START}–{WORK_END}\n\n{_windows_text(date)}",
        keyboards.hours_added_keyboard(date),
    )
    await callback.answer("Working hours added")


@router.callback_query(F.data.startswith("hours_custom|"))
async def ask_custom_hours(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not _is_valid_date(parts[1]):
        await callback.answer("Invalid date", show_alert=True)
        return

    date = parts[1]
    await state.set_state(AdminStates.waiting_hours)
    await state.update_data(date=date)
    await _edit_message(
        callback,
        f"📅 {format_date_label(date)}\n\n"
        "Enter working hours in this format HH:MM-HH:MM\n"
        "Example: 10:00-14:00",
        keyboards.cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminStates.waiting_hours, ~F.text.startswith("/"))
async def process_custom_hours(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    date = data.get("date")
    if not date:
        await state.clear()
        await message.answer("Could not determine date. Please start again: /admin")
        return

    raw_value = (message.text or "").strip()
    normalized = (
        raw_value.replace(" ", "")
        .replace("–", "-")
        .replace("—", "-")
    )
    match = _HOURS_PATTERN.fullmatch(normalized)
    if match is None:
        await message.answer(
            "❌ Invalid format. Enter hours as HH:MM-HH:MM, for example 10:00-14:00."
        )
        return

    start_hour, start_minute, end_hour, end_minute = map(int, match.groups())
    if not (
        0 <= start_hour < 24
        and 0 <= end_hour < 24
        and 0 <= start_minute < 60
        and 0 <= end_minute < 60
    ):
        await message.answer("❌ Invalid time. Use hours 00–23 and minutes 00–59.")
        return

    start = f"{start_hour:02d}:{start_minute:02d}"
    end = f"{end_hour:02d}:{end_minute:02d}"

    try:
        db.add_availability(DB_PATH, date, start, end)
    except ValueError:
        await message.answer("❌ Start must be before end. Try again.")
        return

    await state.clear()
    await message.answer(
        f"✅ Added: {start}–{end}\n\n{_windows_text(date)}",
        reply_markup=keyboards.hours_added_keyboard(date),
    )


@router.callback_query(F.data == "admin|schedule")
async def show_schedule_dates(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    await state.clear()
    await _edit_message(
        callback,
        "📆 Choose a date to view:",
        keyboards.admin_dates_keyboard(_dates(), "sadate"),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sadate|"))
async def show_schedule_for_date(callback: CallbackQuery) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not _is_valid_date(parts[1]):
        await callback.answer("Invalid date", show_alert=True)
        return

    await _show_schedule(callback, parts[1])
    await callback.answer()


@router.callback_query(F.data.startswith("admin_cancel|"))
async def admin_cancel_booking(callback: CallbackQuery) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer("Invalid input", show_alert=True)
        return

    booking_id = int(parts[1])
    booking = db.get_booking(DB_PATH, booking_id)
    if booking is None:
        await callback.answer("Booking not found", show_alert=True)
        return
    if booking["status"] != "active":
        await callback.answer("Booking already cancelled", show_alert=True)
        return

    await _edit_message(
        callback,
        "Cancel booking?\n\n"
        f"📅 Date: {format_date_label(booking['date'])} ({booking['date']})\n"
        f"🕘 Time: {booking['time']}\n"
        f"Client: {client_label(booking)}",
        keyboards.admin_cancel_confirm_keyboard(booking_id, booking["date"]),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_cancel_yes|"))
async def confirm_admin_cancel_booking(callback: CallbackQuery, bot: Bot) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer("Invalid input", show_alert=True)
        return

    booking_id = int(parts[1])
    booking = db.get_booking(DB_PATH, booking_id)
    if booking is None:
        await callback.answer("Booking not found", show_alert=True)
        return
    if booking["status"] != "active":
        await callback.answer("Booking already cancelled", show_alert=True)
        return

    success, meeting_id = db.cancel_booking_with_meeting(DB_PATH, booking_id)
    if not success:
        await callback.answer("Could not cancel booking", show_alert=True)
        return

    # Cancel Telemost meeting immediately if it exists
    if meeting_id:
        from bot import telemost
        async with telemost.session() as session:
            cancelled = await telemost.cancel_conference(session, str(meeting_id))
            if cancelled:
                db.mark_meeting_cancelled(DB_PATH, booking_id)

    date = booking["date"]
    label = format_date_label(date)
    await _show_schedule(callback, date)
    await callback.answer("Booking cancelled")

    if booking_channel(booking) == "web":
        # Website client: the bot cannot message them, so show the admin who to tell.
        await safe_send_many(
            bot,
            ADMIN_IDS,
            f"⚠️ Website booking cancelled ({label}, {booking['time']}). "
            "The bot cannot contact this client — please notify them directly:\n"
            f"{web_contact(booking)}",
            parse_mode="HTML",
            booking_id=booking_id,
            kind="admin_cancelled",
        )
        return

    delivered = await notify_client(
        bot,
        booking,
        "❌ The administrator cancelled your booking.\n\n"
        f"📅 Date: {label}\n"
        f"🕘 Time: {booking['time']} (Moscow time)\n\n"
        "Choose another time under “Book a session”.",
        kind="admin_cancelled",
    )
    if not delivered:
        await safe_send_many(
            bot,
            ADMIN_IDS,
            f"⚠️ Booking #{booking_id} cancelled, but the notification to the client on "
            f"{channels.label(booking_channel(booking))} failed. "
            "Contact the client directly.",
            booking_id=booking_id,
            kind="admin_cancelled",
        )


@router.callback_query(F.data == "admin|close")
async def show_close_dates(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _edit_message(
        callback,
        "🚫 Choose a date to close:",
        keyboards.admin_dates_keyboard(_dates(), "cddate"),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("close|"))
async def confirm_close_day(callback: CallbackQuery) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not _is_valid_date(parts[1]):
        await callback.answer("Invalid date", show_alert=True)
        return

    date = parts[1]
    bookings = db.get_bookings_for_date(DB_PATH, date)
    await _edit_message(
        callback,
        f"🚫 Close day {format_date_label(date)} ({date})?\n\n"
        "All working hours will be removed and all active bookings cancelled.\n"
        f"Active bookings: {len(bookings)}",
        keyboards.close_confirm_keyboard(date),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cddate|"))
async def confirm_close_from_list(callback: CallbackQuery) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not _is_valid_date(parts[1]):
        await callback.answer("Invalid date", show_alert=True)
        return

    date = parts[1]
    bookings = db.get_bookings_for_date(DB_PATH, date)
    await _edit_message(
        callback,
        f"🚫 Close day {format_date_label(date)} ({date})?\n\n"
        "All working hours will be removed and all active bookings cancelled.\n"
        f"Active bookings: {len(bookings)}",
        keyboards.close_confirm_keyboard(date),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("close_yes|"))
async def close_day(callback: CallbackQuery, bot: Bot) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not _is_valid_date(parts[1]):
        await callback.answer("Invalid date", show_alert=True)
        return

    date = parts[1]
    cancelled = db.cancel_bookings_for_date(DB_PATH, date)
    db.clear_availability(DB_PATH, date)

    label = format_date_label(date)
    web_clients = []
    unreachable = []
    for booking in cancelled:
        if booking_channel(booking) == "web":
            web_clients.append(booking)
            continue
        delivered = await notify_client(
            bot,
            booking,
            "❌ Your booking was cancelled: the administrator closed this day.\n\n"
            f"📅 Date: {label}\n"
            f"🕘 Time: {booking['time']}\n\n"
            "Sorry for the inconvenience. You can book another time.",
            kind="day_closed",
        )
        if not delivered:
            unreachable.append(booking)

    text = f"✅ Day {label} ({date}) closed.\nBookings cancelled: {len(cancelled)}."
    if web_clients:
        text += (
            "\n\n⚠️ The bot cannot message website clients — contact them directly:\n"
            + "\n".join(f"• {b['time']} — {web_contact(b)}" for b in web_clients)
        )
    if unreachable:
        text += (
            "\n\n⚠️ Could not notify clients VK/MAX — contact them directly:\n"
            + "\n".join(
                f"• {b['time']} — {client_label(b)}" for b in unreachable
            )
        )
    await _edit_message(
        callback,
        text,
        keyboards.admin_menu_keyboard(),
        parse_mode="HTML",
    )
    await callback.answer("Day closed")


# ------------------------------------------------------------------ meetings
MEETING_STATE_LABELS = {
    None: "⏳ not yet created",
    "": "⏳ not yet created",
    "creating": "⏳ creating",
    "created": "✅ created",
    "failed": "⚠️ error, will retry",
    "failed_final": "❌ error, retry limit reached",
    "ambiguous": "⚠️ uncertain, review needed",
    "auth_error": "❌ authentication error",
    "late": "⌛ skipped (started)",
}

MEETING_USAGE = (
    "🎥 <b>Yandex Telemost meetings</b>\n\n"
    "Links are generated automatically 15 minutes before each session and sent "
    "to the client on their platform.\n\n"
    "<code>/meeting</code> — meeting status for today and tomorrow\n"
    "<code>/meeting retry ID</code> — retry creation\n"
    "<code>/meeting resolve ID https://…</code> — save a manually created link\n"
    "<code>/meeting resend ID</code> — resend a saved link\n\n"
    f"Telemost: {'token set' if telemost.is_configured() else '❌ TELEMOST_OAUTH_TOKEN not set'}\n"
    f"VK: {'enabled' if channels.is_enabled('vk') else 'disabled'}\n"
    f"MAX: {'enabled' if channels.is_enabled('max') else 'disabled'}"
)


def _meeting_lines(booking: dict) -> str:
    state = booking.get("meeting_state")
    label = MEETING_STATE_LABELS.get(state, str(state))
    link = "link sent" if booking.get("link_sent_at") else "link not sent"
    if booking.get("link_error"):
        link += f" (error: {html.escape(booking['link_error'][:60])})"
    attempts = int(booking.get("meeting_attempts") or 0)
    text = (
        f"\n<b>#{booking['id']}</b> · {format_date_label(booking['date'])} "
        f"{booking['time']} · {channels.label(booking_channel(booking))}\n"
        f"{client_label(booking)}\n"
        f"{label}, attempts: {attempts}; {link}"
    )
    if booking.get("meeting_url"):
        text += f"\n{booking['meeting_url']}"
    if booking.get("meeting_error"):
        text += f"\nError: {html.escape(booking['meeting_error'][:100])}"
    return text


def _meetings_report() -> tuple[str, InlineKeyboardMarkup]:
    days = upcoming_dates(2)
    bookings = db.active_bookings_between(DB_PATH, days[0], days[-1])
    lines = ["🎥 <b>Meetings: today and tomorrow</b>", ""]
    builder_rows: list[list[tuple[str, str]]] = []
    for booking in bookings:
        lines.append(_meeting_lines(booking))
        state = booking.get("meeting_state") or ""
        if booking.get("meeting_url") and not booking.get("link_sent_at"):
            builder_rows.append([(f"📤 Send #{booking['id']}", f"mlink|{booking['id']}")])
        elif booking.get("meeting_url"):
            builder_rows.append([(f"🔁 Again #{booking['id']}", f"mlink|{booking['id']}")])
        elif state in {"failed", "failed_final", "auth_error", ""}:
            builder_rows.append([(f"🔁 Retry #{booking['id']}", f"mretry|{booking['id']}")])
    if not bookings:
        lines.append("No active bookings.")
    lines.append("")
    lines.append(
        "Automatic retries disabled for uncertain meetings: check meetings "
        "in Telemost and if needed use <code>/meeting resolve</code>."
    )

    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup as Markup

    rows = [[InlineKeyboardButton(text=text, callback_data=data)] for text, data in builder_rows]
    rows.append([InlineKeyboardButton(text="⬅️ Menu", callback_data="admin|menu")])
    return "\n".join(lines), Markup(inline_keyboard=rows)


@router.message(Command("meeting"))
async def cmd_meeting(message: Message) -> None:
    parts = (message.text or "").split(maxsplit=4)
    if len(parts) == 1:
        text, markup = await asyncio.to_thread(_meetings_report)
        await message.answer(text, parse_mode="HTML", reply_markup=markup)
        return

    action = parts[1].lower()
    if action not in {"retry", "resolve", "resend"}:
        await message.answer(MEETING_USAGE, parse_mode="HTML")
        return

    if len(parts) < 3 or not parts[2].isdigit():
        await message.answer(MEETING_USAGE, parse_mode="HTML")
        return

    booking_id = int(parts[2])
    booking = await asyncio.to_thread(db.get_booking_full, DB_PATH, booking_id)
    if not booking:
        await message.answer("Booking not found.")
        return
    if booking.get("status") != "active":
        await message.answer("Booking is inactive — no meeting needed.")
        return

    if action == "retry":
        ok, text = await asyncio.to_thread(_retry_meeting_sync, booking)
        await message.answer(text, parse_mode="HTML")
        return

    if action == "resolve":
        if len(parts) < 4:
            await message.answer(
                "Provide a link: <code>/meeting resolve ID https://…</code>",
                parse_mode="HTML",
            )
            return
        url = parts[3].strip()
        if not _is_telemost_url(url):
            await message.answer(
                "Link must be https://…telemost.yandex.ru/… "
                "Other services are not supported."
            )
            return
        await asyncio.to_thread(
            db.save_meeting, DB_PATH, booking_id, "manual", url
        )
        db.add_admin_event(
            DB_PATH,
            "meeting_manual",
            f"ℹ️ Saved a manual link for booking #{booking_id}. "
            "The scheduler will send it on its next run.",
            booking_id=booking_id,
        )
        await message.answer(
            "✅ Link saved. The scheduler will send it to the client automatically.",
        )
        return

    if action == "resend":
        if not booking.get("meeting_url"):
            await message.answer(
                "No saved link for this booking. Use /meeting retry or "
                "/meeting resolve."
            )
            return
        await asyncio.to_thread(db.reset_link, DB_PATH, booking_id)
        await message.answer(
            "✅ Link delivery scheduled. The scheduler will retry on its "
            "next run."
        )


def _retry_meeting_sync(booking: dict) -> tuple[bool, str]:
    if booking.get("meeting_url"):
        return False, (
            "This booking already has a link. To resend it, use "
            "/meeting resend."
        )
    if (booking.get("meeting_state") or "") == "ambiguous":
        return False, (
            "⚠️ Previous request returned an uncertain result: a meeting may have been "
            "created. Automatic retry blocked. Check meetings in "
            "Telemost: if there is no meeting — /meeting retry after checking, "
            "if a meeting exists — /meeting resolve ID <link>."
        )
    db.reset_meeting(DB_PATH, int(booking["id"]))
    return True, "✅ Meeting creation scheduled. The scheduler will create it on its next run."


def _is_telemost_url(url: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and bool(parsed.netloc)
        and (parsed.netloc == "telemost.yandex.ru" or parsed.netloc.endswith(".telemost.yandex.ru"))
    )


async def _notify_payment_client(bot: Bot, booking: dict, text: str) -> None:
    channel = booking.get("channel") or "telegram"
    if channel == "telegram" and booking.get("tg_id"):
        try:
            await bot.send_message(int(booking["tg_id"]), text)
        except Exception as exc:  # noqa: BLE001
            logging.getLogger(__name__).warning(
                "payment client notify failed: %s", exc.__class__.__name__
            )
    elif channel in ("vk", "max") and booking.get("channel_user_id"):
        db.queue_channel_message(
            DB_PATH, channel, str(booking["channel_user_id"]), text
        )


def _payment_stage_parts(callback: CallbackQuery) -> tuple[int, str] | None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 3 or not parts[1].isdigit() or parts[2] not in ("prepay", "final"):
        return None
    return int(parts[1]), parts[2]


@router.callback_query(F.data.startswith("pay_ok|"))
async def confirm_payment(callback: CallbackQuery, bot: Bot) -> None:
    parsed = _payment_stage_parts(callback)
    if parsed is None:
        await callback.answer("Invalid input", show_alert=True)
        return
    booking_id, stage = parsed
    booking = db.payment_booking(DB_PATH, booking_id)
    if booking:
        booking_id = booking["id"]
    
    # Allow confirming from both awaiting_prepay (manual admin confirm) and prepay_submitted (after screenshot)
    if stage == "prepay":
        valid_states = ["awaiting_prepay", "prepay_submitted"]
    else:
        valid_states = ["awaiting_final", "final_submitted"]
    
    if booking is None or booking.get("payment_state") not in valid_states:
        await callback.answer("Payment status changed — refresh the message", show_alert=True)
        return

    if not db.mark_payment_verified(DB_PATH, booking_id, stage):
        await callback.answer("Booking status changed. Refresh the message.", show_alert=True)
        return
    await callback.answer("✅ Payment confirmed")
    if callback.message is not None:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:  # noqa: BLE001
            pass

    if stage == "prepay":
        fmt = booking.get("format")
        fmt_labels = {
            "diag": "Initial consultation (60 minutes)",
            "regular": "Regular session (60 minutes)",
            "extended": "Extended session (80 minutes)",
        }
        total = payment.FORMAT_PRICES.get(fmt or "", payment.FORMAT_PRICES["regular"])
        remaining = total - total // 2
        caption = (
            "✅ <b>Payment confirmed — you are booked!</b>\n\n"
            f"📅 {format_date_label(booking['date'])}, {booking['time']} (Moscow time)\n"
            f"📋 Format: {fmt_labels.get(fmt or '', 'Regular session (60 minutes)')}\n\n"
            f"💳 Pay the remaining {remaining} ₽ after the session using the same details as for the deposit.\n"
            "📎 Use the attached file to add this meeting to your calendar, as a reminder."
        )
        # Send ICS for Telegram channel
        sent = False
        if booking.get("channel") == "telegram" and booking.get("tg_id"):
            sent = await ics.send_booking_ics(
                bot, int(booking["tg_id"]), booking, caption=caption
            )
        # For other channels, send text notification
        if not sent:
            await _notify_payment_client(
                bot,
                booking,
                "✅ Payment confirmed — you are booked!\n\n"
                f"📅 {format_date_label(booking['date'])}, {booking['time']} (Moscow time)\n"
                f"📋 Format: {fmt_labels.get(fmt or '', 'Regular session (60 minutes)')}\n\n"
                f"💳 Pay the remaining {remaining} ₽ after the session using the same details as for the deposit:\n"
                f"{payment._details_text()}\n"
                "Send your payment screenshot here.",
            )
        return

    await _notify_payment_client(bot, booking, "✅ Payment confirmed in full. Thank you!")
    fmt = booking.get("format")
    fmt_labels = {
        "diag": "Initial consultation (60 minutes)",
        "regular": "Regular session (60 minutes)",
        "extended": "Extended session (80 minutes)",
    }
    total = payment.FORMAT_PRICES.get(fmt or "", payment.FORMAT_PRICES["regular"])
    package = (
        "🧾 <b>Payment complete — issue a receipt in “My Tax”</b>\n\n"
        f"Client: {client_label(booking)}\n"
        f"Booking #{booking_id}, {format_date_label(booking['date'])} {booking['time']} (Moscow time)\n"
        f"Format: {fmt_labels.get(fmt or '', 'Regular session (60 minutes)')}\n"
        f"Total: {total} ₽"
    )
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                package,
                parse_mode="HTML",
                reply_markup=keyboards.receipt_done_keyboard(booking_id),
            )
        except Exception as exc:  # noqa: BLE001
            logging.getLogger(__name__).warning(
                "payment package to admin failed: %s", exc.__class__.__name__
            )


@router.callback_query(F.data.startswith("pay_no|"))
async def reject_payment(callback: CallbackQuery, bot: Bot) -> None:
    parsed = _payment_stage_parts(callback)
    if parsed is None:
        await callback.answer("Invalid input", show_alert=True)
        return
    booking_id, stage = parsed
    booking = db.payment_booking(DB_PATH, booking_id)
    if booking:
        booking_id = booking["id"]
    
    # Allow rejection from awaiting_* states (Telegram) and submitted states (VK/MAX)
    if stage == "prepay":
        valid_states = ["awaiting_prepay", "prepay_submitted"]
    else:
        valid_states = ["awaiting_final", "final_submitted"]
    
    if booking is None or booking.get("payment_state") not in valid_states:
        await callback.answer("No screenshot submitted yet — nothing to reject", show_alert=True)
        return

    if not db.mark_payment_rejected(DB_PATH, booking_id, stage):
        await callback.answer("Booking status changed. Refresh the message.", show_alert=True)
        return
    await callback.answer("Screenshot rejected")
    if callback.message is not None:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:  # noqa: BLE001
            pass
    current = db.payment_booking(DB_PATH, booking_id)
    if not current or current["status"] != "active":
        return  # Expiry already queued a notification.
    stage_label = "deposit" if stage == "prepay" else "balance payment"
    await _notify_payment_client(
        bot,
        booking,
        f"❌ Screenshot rejected for {stage_label}.\n\n"
        "We could not read the amount or payment details in the image.\n"
        "Please send a clearer payment screenshot.\n\n"
        "Make sure the screenshot shows:\n"
        "• Transfer amount\n"
        "• Recipient details\n"
        "• Transaction date and time\n"
        "• Status “Successful”",
    )


@router.callback_query(F.data.startswith("receipt_done|"))
async def receipt_issued(callback: CallbackQuery, bot: Bot) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer("Invalid input", show_alert=True)
        return
    booking_id = int(parts[1])
    booking = db.payment_booking(DB_PATH, booking_id)
    if booking:
        booking_id = booking["id"]
    if booking is None or booking.get("receipt_issued_at"):
        await callback.answer("Receipt already marked as issued", show_alert=True)
        return

    db.mark_receipt_issued(DB_PATH, booking_id)
    await callback.answer("Receipt marked as issued")
    if callback.message is not None:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:  # noqa: BLE001
            pass
    await _notify_payment_client(
        bot, booking, "Thank you! Receipt created — we will send it shortly."
    )


@router.callback_query(F.data == "admin|meetings")
async def show_meetings(callback: CallbackQuery) -> None:
    text, markup = await asyncio.to_thread(_meetings_report)
    await _edit_message(callback, text, markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("mretry|"))
async def retry_meeting_callback(callback: CallbackQuery) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer("Invalid input", show_alert=True)
        return
    booking = await asyncio.to_thread(db.get_booking_full, DB_PATH, int(parts[1]))
    if not booking:
        await callback.answer("Booking not found", show_alert=True)
        return
    _ok, text = await asyncio.to_thread(_retry_meeting_sync, booking)
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.answer(text, parse_mode="HTML")


@router.callback_query(F.data.startswith("mlink|"))
async def resend_link_callback(callback: CallbackQuery) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer("Invalid input", show_alert=True)
        return
    booking = await asyncio.to_thread(db.get_booking_full, DB_PATH, int(parts[1]))
    if not booking or not booking.get("meeting_url"):
        await callback.answer("No link", show_alert=True)
        return
    await asyncio.to_thread(db.reset_link, DB_PATH, int(parts[1]))
    await callback.answer("Delivery scheduled")
    if isinstance(callback.message, Message):
        await callback.message.answer(
            "✅ The scheduler will send the link on its next run."
        )
