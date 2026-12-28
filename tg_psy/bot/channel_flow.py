"""Channel-neutral booking conversation for the VK and MAX bots.

Telegram keeps its own aiogram handlers; VK and MAX share this engine so the
schedule rules, consent gate and reservation logic are identical everywhere.

``handle()`` is pure with respect to the transport: it returns a list of
``(text, buttons)`` messages and never talks to a platform API.
"""

from __future__ import annotations

from typing import Any

from bot import config, db, payment
from bot.channels import label as channel_label
from bot.slots import format_date_label, get_free_slots, upcoming_dates

Button = dict[str, Any]
Reply = tuple[str, list[list[Button]] | None]

MENU_BUTTONS: list[list[Button]] = [
    [{"label": "📅 Book a session", "payload": "book"}],
    [{"label": "📋 My bookings", "payload": "my"}],
    [{"label": "🔐 Data and rights", "payload": "privacy"}],
]

HELP_TEXT = (
    "ℹ️ Help\n\n"
    "• “Book a session” — choose a date and time.\n"
    "• “My bookings” — view or cancel bookings.\n"
    "• “Data and rights” — how we handle your data.\n\n"
    "Your Yandex Telemost link will arrive here 15 minutes "
    "before your session."
)

PRIVACY_TEXT = (
    "🔐 <b>Your data and rights</b>\n\n"
    "We store your ID on this platform, profile name, selected session "
    "time and consent version. We use these details to book your session, "
    "contact you and send the meeting link.\n\n"
    "Retention — 30 days after your session, then the data is "
    "anonymised. We send your Telemost link 15 minutes before the session.\n\n"
    "Details: https://juliaturbasova.ru/docs/privacy.html and "
    "https://juliaturbasova.ru/docs/consent.html\n\n"
    "Delete your data: “Delete my data” below."
)

CONSENT_TEXT = (
    "🔐 <b>Consent to personal data processing</b>\n\n"
    "We send payment screenshots to the administrator via Telegram for review. "
    "In VK and MAX we may also read the amount automatically, and use a hash to detect duplicates.\n\n"
    "We need your consent to book.\n\n"
    "<b>Data we process:</b> ID and profile name on this platform, your selected "
    "session date and time, consent version, booking history.\n\n"
    "<b>Purpose:</b> to make and confirm your booking, provide "
    "the session, send the video link and document "
    "your consent as required by law.\n\n"
    "<b>Retention:</b> up to 30 days after your session, then the data is "
    "anonymised.\n\n"
    "Documents: https://juliaturbasova.ru/docs/privacy.html · "
    "https://juliaturbasova.ru/docs/consent.html\n\n"
    "By tapping “I agree”, you confirm that you are at least 18 years old, "
    "and consent to data processing on these terms."
)

DECLINE_TEXT = (
    "Without consent, booking through the bot is "
    "unavailable.\n\n"
    "You can contact Julia directly:\n"
    "• Telegram: https://t.me/psycho_julia\n"
    "• E-mail: juliaturbasova@yandex.ru"
)

CONSENT_BUTTONS: list[list[Button]] = [
    [{"label": "✅ I agree", "payload": "consent|yes", "color": "positive"}],
    [{"label": "❌ I decline", "payload": "consent|no", "color": "negative"}],
]

_BOOKING_ACTIONS = {"book", "my", "confirm", "date", "time"}

FORMAT_LABELS = {
    "diag": "Initial consultation (60 minutes)",
    "regular": "Regular session (60 minutes)",
    "extended": "Extended session (80 minutes)",
}
FORMAT_CODES = frozenset(FORMAT_LABELS)


def parse_start_payload(text: str | None) -> tuple[str, str, str | None] | None:
    """Parse a website deep-link payload ``book_YYYYMMDD_HHMM[_<format>]``."""
    raw = (text or "").strip()
    if not raw.startswith("/start"):
        return None
    parts = raw.split(maxsplit=1)
    if len(parts) != 2 or parts[0] != "/start":
        return None
    payload = parts[1].strip()
    if not payload.startswith("book_"):
        return None
    stamp = payload[5:]
    if len(stamp) < 13 or stamp[8] != "_":
        return None
    date = f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}"
    time = f"{stamp[9:11]}:{stamp[11:13]}"
    if not _valid_date(date) or not _valid_time(time):
        return None
    fmt = None
    suffix = stamp[13:]
    if suffix.startswith("_") and suffix[1:] in FORMAT_CODES:
        fmt = suffix[1:]
    return date, time, fmt


def reschedule_key(channel: str, user_id: str) -> str:
    return f"channel_pending_reschedule:{(channel or '').lower()}:{user_id}"


def pending_format(path, channel, user_id):
    pending = db.get_meta(path, reschedule_key(channel, user_id))
    if pending and pending.isdigit():
        booking = db.get_booking_full(path, int(pending))
        if booking and booking["status"] == "active":
            return booking["format"]
    return None


def _clear_pending_reschedule(path: str, channel: str, user_id: str) -> None:
    db.set_meta(path, reschedule_key(channel, user_id), "")


def _has_date_buttons(rows: list[list[Button]] | None) -> bool:
    return any(
        str(button.get("payload", "")).startswith("date|")
        for row in (rows or [])
        for button in row
    )


def _pending_key(channel: str, user_id: str) -> str:
    return f"channel_pending:{(channel or '').lower()}:{user_id}"


def handle(
    path: str,
    channel: str,
    user_id: str,
    name: str | None,
    action: str,
) -> list[Reply]:
    """Run one step of the conversation and return the replies to send."""
    action = (action or "").strip()
    lower = action.lower()
    db.upsert_channel_user(path, channel, user_id, name)

    preset = parse_start_payload(action)
    if preset:
        _clear_pending_reschedule(path, channel, user_id)
        preset_date, preset_time, preset_fmt = preset
        if not db.has_channel_consent(path, channel, user_id, config.CONSENT_VERSION):
            db.set_meta(
                path,
                _pending_key(channel, user_id),
                f"{preset_date}|{preset_time}|{preset_fmt or ''}",
            )
            return [(CONSENT_TEXT, CONSENT_BUTTONS)]
        return [_confirm_reply(path, preset_date, preset_time, fmt=preset_fmt)]

    if lower in {"start", "/start", "menu", "/menu", "help", "/help"}:
        _clear_pending_reschedule(path, channel, user_id)
        if lower in {"help", "/help"}:
            return [(HELP_TEXT, MENU_BUTTONS)]
        return [(_welcome(name), MENU_BUTTONS)]

    if lower in {"privacy", "/privacy"}:
        return [(PRIVACY_TEXT, [[{"label": "🗑 Delete my data", "payload": "delete_me"}],
                                [{"label": "🏠 Menu", "payload": "menu"}]])]

    if lower in {"delete_me", "/delete_me"}:
        return [(
            "Delete your data from the bot?\n\n"
            "Active bookings will be cancelled, your profile will be deleted. This action "
            "cannot be undone.",
            [[{"label": "🗑 Yes, delete", "payload": "delete_yes", "color": "negative"}],
             [{"label": "Cancel", "payload": "menu"}]],
        )]

    if lower == "delete_yes":
        booking_ids = db.delete_channel_user_data(path, channel, user_id)
        note = (
            f"Bookings cancelled: {len(booking_ids)}. " if booking_ids else ""
        )
        return [(
            "✅ Your data has been deleted. " + note +
            "Your bot profile has been deleted. To book again — start with “Book a session”.",
            MENU_BUTTONS,
        )]

    if lower.startswith("consent|"):
        verdict = lower.split("|", 1)[1]
        if verdict == "yes":
            db.set_channel_consent(path, channel, user_id, config.CONSENT_VERSION)
            pending = db.get_meta(path, _pending_key(channel, user_id))
            if pending and "|" in pending:
                db.set_meta(path, _pending_key(channel, user_id), "")
                pending_parts = pending.split("|")
                pending_fmt = pending_parts[2] if len(pending_parts) > 2 and pending_parts[2] in FORMAT_CODES else None
                return [_confirm_reply(path, pending_parts[0], pending_parts[1], fmt=pending_fmt)]
            dates = _dates_buttons(path)
            if not _has_date_buttons(dates):
                return [("✅ Thank you, consent recorded.\n\n😔 No free slots yet. Please check back later.", MENU_BUTTONS)]
            return [("✅ Thank you, consent recorded.\n\nChoose a session date:", dates)]
        return [(DECLINE_TEXT, MENU_BUTTONS)]

    # ---- everything below needs a current consent -------------------------
    if _action_kind(lower) in {"book", "my", "date", "time", "fmt", "confirm", "reschedule", "confirm_reschedule", "waitlist"}:
        if not db.has_channel_consent(path, channel, user_id, config.CONSENT_VERSION):
            return [(CONSENT_TEXT, CONSENT_BUTTONS)]

    if lower == "book":
        _clear_pending_reschedule(path, channel, user_id)
        dates = _dates_buttons(path)
        if not _has_date_buttons(dates):
            return [("😔 No free slots yet. Please check back later.", MENU_BUTTONS)]
        return [("📅 Choose a session date:", dates)]

    if lower.startswith("date|"):
        date = lower.split("|", 1)[1]
        return [_times_reply(path, date, pending_format(path, channel, user_id))]

    if lower.startswith("time|"):
        parts = lower.split("|")
        if len(parts) != 3:
            return [("Invalid input. Please start again: /start", MENU_BUTTONS)]
        pending_id = db.get_meta(path, reschedule_key(channel, user_id))
        if pending_id and str(pending_id).isdigit():
            return [_reschedule_confirm_reply(path, channel, user_id, int(pending_id), parts[1], parts[2])]
        return [_format_reply(path, parts[1], parts[2])]

    if lower.startswith("fmt|"):
        parts = lower.split("|")
        if len(parts) != 4 or parts[3] not in FORMAT_CODES:
            return [("Invalid input. Please start again: /start", MENU_BUTTONS)]
        return [_confirm_reply(path, parts[1], parts[2], fmt=parts[3])]

    if lower.startswith("confirm_reschedule|"):
        parts = lower.split("|")
        if len(parts) != 3:
            return [("Invalid input. Please start again: /start", MENU_BUTTONS)]
        return [_do_reschedule(path, channel, user_id, parts[1], parts[2])]

    if lower.startswith("confirm|"):
        parts = lower.split("|")
        if len(parts) not in (3, 4):
            return [("Invalid input. Please start again: /start", MENU_BUTTONS)]
        fmt = parts[3] if len(parts) == 4 and parts[3] in FORMAT_CODES else None
        return [_reserve(path, channel, user_id, name, parts[1], parts[2], fmt=fmt)]

    if lower.startswith("waitlist|"):
        parts = lower.split("|")
        if len(parts) != 3:
            return [("Invalid input. Please start again: /start", MENU_BUTTONS)]
        return [_join_waitlist(path, channel, user_id, name, parts[1], parts[2])]

    if lower == "my":
        return [_my_bookings(path, channel, user_id)]

    if lower.startswith("reschedule|"):
        parts = lower.split("|")
        if len(parts) != 2 or not parts[1].isdigit():
            return [("Invalid input.", MENU_BUTTONS)]
        return [_start_reschedule(path, channel, user_id, int(parts[1]))]

    if lower.startswith("link|"):
        parts = lower.split("|")
        if len(parts) != 2 or not parts[1].isdigit():
            return [("Invalid input. Please start again: /start", MENU_BUTTONS)]
        booking = db.get_booking_full(path, int(parts[1]))
        if (
            not booking
            or booking.get("channel") != channel
            or str(booking.get("channel_user_id")) != str(user_id)
            or booking["status"] != "active"
            or not booking.get("meeting_url")
        ):
            return [("Meeting link unavailable.", MENU_BUTTONS)]
        return [(f"🔗 Meeting link: {booking['meeting_url']}", MENU_BUTTONS)]

    if lower.startswith("cancel|"):
        parts = lower.split("|")
        if len(parts) != 2 or not parts[1].isdigit():
            return [("Invalid input.", MENU_BUTTONS)]
        return [_cancel_confirm(path, channel, user_id, int(parts[1]))]

    if lower.startswith("cancel_yes|"):
        parts = lower.split("|")
        if len(parts) != 2 or not parts[1].isdigit():
            return [("Invalid input.", MENU_BUTTONS)]
        return [_cancel(path, channel, user_id, int(parts[1]))]

    return [("Unknown command. Use the buttons below.", MENU_BUTTONS)]


# ------------------------------------------------------------------ helpers
def _action_kind(action: str) -> str:
    return action.split("|", 1)[0]


def _welcome(name: str | None) -> str:
    who = f", {name}" if name else ""
    return (
        f"👋 Hello{who}! This is Julia Turbasova’s booking assistant.\n\n"
        "Choose a convenient time for an online consultation.\n"
        "Your Yandex Telemost link will arrive here 15 minutes before the session."
    )


def _dates_buttons(path: str, fmt=None) -> list[list[Button]]:
    rows: list[list[Button]] = []
    shown = 0
    for iso_date in upcoming_dates(config.DAYS_AHEAD):
        if not get_free_slots(path, iso_date, fmt=fmt):
            continue
        rows.append([{"label": format_date_label(iso_date), "payload": f"date|{iso_date}"}])
        shown += 1
        if shown >= 8:
            break
    rows.append([{"label": "🏠 Menu", "payload": "menu"}])
    if shown == 0:
        return [[{"label": "🏠 Menu", "payload": "menu"}]]
    return rows


def _times_reply(path: str, date: str, fmt=None) -> Reply:
    if not _valid_date(date):
        return ("Invalid date. Please start again: /start", MENU_BUTTONS)
    times = get_free_slots(path, date, fmt=fmt)
    if not times:
        return (
            "No times available on this date. Choose another day.",
            _dates_buttons(path),
        )
    rows = [
        [{"label": time, "payload": f"time|{date}|{time}"}]
        for time in times
    ]
    rows.append([{"label": "⬅️ Back to dates", "payload": "book"}])
    return (f"🕘 Available times for {format_date_label(date)}:", rows)


def _taken_reply(path: str, date: str, time: str) -> Reply:
    return (
        "😔 That time was just taken. Choose another time — or join the "
        "waiting list, and we will message you if the time becomes available:",
        [[{"label": "🔔 Notify me if available", "payload": f"waitlist|{date}|{time}"}],
         *_dates_buttons(path)],
    )


def _format_reply(path: str, date: str, time: str) -> Reply:
    """Ask for the session format (tariff) after a time was picked."""
    if not _valid_date(date) or not _valid_time(time):
        return ("Invalid input. Please start again: /start", MENU_BUTTONS)
    if time not in get_free_slots(path, date):
        return _taken_reply(path, date, time)
    rows = [
        [{"label": FORMAT_LABELS[code], "payload": f"fmt|{date}|{time}|{code}"}]
        for code in FORMAT_LABELS
        if code in FORMAT_CODES and (code != "extended" or time in get_free_slots(path, date, fmt=code))
    ]
    rows.append([{"label": "⬅️ Choose another time", "payload": f"date|{date}"}])
    return (
        "📋 Choose a session type:\n\n"
        f"📅 Date: {format_date_label(date)}\n"
        f"🕘 Time: {time}",
        rows,
    )


def _confirm_reply(path: str, date: str, time: str, fmt: str | None = None) -> Reply:
    if not _valid_date(date) or not _valid_time(time):
        return ("Invalid input. Please start again: /start", MENU_BUTTONS)
    if time not in get_free_slots(path, date, fmt=fmt):
        return _taken_reply(path, date, time)
    fmt_line = f"📋 Session type: {FORMAT_LABELS[fmt]}\n" if fmt in FORMAT_LABELS else ""
    confirm_payload = f"confirm|{date}|{time}" + (f"|{fmt}" if fmt in FORMAT_LABELS else "")
    return (
        "Review your booking:\n\n"
        f"📅 Date: {format_date_label(date)}\n"
        f"🕘 Time: {time}\n"
        f"{fmt_line}"
        "💬 Format: online, Yandex Telemost video call\n\n"
        "Your meeting link will arrive here 15 minutes before the session. "
        "Deposit — 50%, balance after the session.",
        [[{"label": "✅ Confirm booking", "payload": confirm_payload, "color": "positive"}],
         [{"label": "⬅️ Choose another time", "payload": f"date|{date}"}]],
    )


def _reserve(
    path: str,
    channel: str,
    user_id: str,
    name: str | None,
    date: str,
    time: str,
    fmt: str | None = None,
) -> Reply:
    if not _valid_date(date) or not _valid_time(time):
        return ("Invalid input. Please start again: /start", MENU_BUTTONS)
    if time not in get_free_slots(path, date, fmt=fmt):
        return _taken_reply(path, date, time)
    booking_id = db.create_channel_booking(
        path,
        channel,
        user_id,
        date,
        time,
        name=name,
        consent_version=config.CONSENT_VERSION,
        format=fmt if fmt in FORMAT_LABELS else None,
        require_window=True,
        payment_state="awaiting_prepay",
        payment_prepay_amount=payment.prepay_amount(fmt if fmt in FORMAT_LABELS else None),
    )
    if booking_id is None:
        if db.hold_limit_reached(path, channel, user_id):
            return (db.LIMIT_NOTICE, MENU_BUTTONS)
        if any(b.get("payment_state") in db.UNPAID for b in db.get_channel_bookings(path, channel, user_id) if b["status"] == "active"):
            return ("Complete payment for your previous booking or wait for payment review.", MENU_BUTTONS)
        return _taken_reply(path, date, time)

    db.add_admin_event(
        path,
        "new_booking",
        "🗓 <b>New booking</b>\n\n"
        f"Channel: {channel_label(channel)}\n"
        f"Client: {_safe(name) or user_id}\n"
        f"ID on: {user_id}\n"
        f"Date: {format_date_label(date)} ({date})\n"
        f"Time: {time}\n"
        + (f"Session type: {FORMAT_LABELS[fmt]}\n" if fmt in FORMAT_LABELS else "")
        + f"Deposit: pending ({payment.prepay_amount(fmt if fmt in FORMAT_LABELS else None)} ₽)\n"
        + f"Booking #{booking_id}",
        booking_id=booking_id,
    )

    return (
        "📝 Booking created — pay the deposit to confirm.\n\n"
        f"📅 {format_date_label(date)}, {time}\n"
        + (f"📋 Session type: {FORMAT_LABELS[fmt]}\n" if fmt in FORMAT_LABELS else "")
        + "We will confirm once we verify payment.\n\n"
        + payment.payment_instructions(fmt if fmt in FORMAT_LABELS else None)
        + "\n\nIf your plans change, reschedule or cancel under “My bookings”.",
        [[{"label": "📋 My bookings", "payload": "my"}],
         [{"label": "🏠 Menu", "payload": "menu"}]],
    )


def _my_bookings(path: str, channel: str, user_id: str) -> Reply:
    bookings = [
        booking
        for booking in db.get_channel_bookings(path, channel, user_id, active_only=True)
        if booking["date"] >= config.now_local().date().isoformat()
    ]
    if not bookings:
        return ("📋 You have no active bookings.", MENU_BUTTONS)
    lines = ["📋 Your bookings:", ""]
    rows: list[list[Button]] = []
    for booking in bookings:
        lines.append(f"• {format_date_label(booking['date'])}, {booking['time']} (Moscow time)")
        if booking.get("meeting_url"):
            rows.append([
                {
                    "label": "🔗 Meeting link",
                    "payload": f"link|{booking['id']}",
                }
            ])
        rows.append([
            {
                "label": f"📅 Reschedule {format_date_label(booking['date'])} {booking['time']} (Moscow time)",
                "payload": f"reschedule|{booking['id']}",
            },
            {
                "label": f"❌ Cancel {format_date_label(booking['date'])} {booking['time']} (Moscow time)",
                "payload": f"cancel|{booking['id']}",
                "color": "negative",
            },
        ])
    rows.append([{"label": "🏠 Menu", "payload": "menu"}])
    return ("\n".join(lines), rows)


def _cancel_confirm(path: str, channel: str, user_id: str, booking_id: int) -> Reply:
    booking = db.get_booking_full(path, booking_id)
    if not booking or booking["channel"] != channel or str(booking["channel_user_id"]) != str(user_id):
        return ("Booking not found.", MENU_BUTTONS)
    if booking["status"] != "active":
        return ("This booking was already cancelled.", MENU_BUTTONS)
    return (
        "Cancel booking?\n\n"
        f"📅 {format_date_label(booking['date'])}, {booking['time']} (Moscow time)",
        [[{"label": "✅ Yes, cancel", "payload": f"cancel_yes|{booking_id}", "color": "negative"}],
         [{"label": "⬅️ Keep", "payload": "my"}]],
    )


def _cancel(path: str, channel: str, user_id: str, booking_id: int) -> Reply:
    booking = db.get_booking_full(path, booking_id)
    if not booking or booking["channel"] != channel or str(booking["channel_user_id"]) != str(user_id):
        return ("Booking not found.", MENU_BUTTONS)
    if booking["status"] != "active":
        return ("This booking was already cancelled.", MENU_BUTTONS)
    if not db.cancel_booking(path, booking_id):
        return ("Could not cancel booking. Try again later.", MENU_BUTTONS)

    db.add_admin_event(
        path,
        "client_cancelled",
        "❌ <b>Client cancelled booking</b>\n\n"
        f"Channel: {channel_label(channel)}\n"
        f"Client: {_safe(booking.get('display_name')) or user_id}\n"
        f"ID on: {user_id}\n"
        f"Date: {format_date_label(booking['date'])} ({booking['date']})\n"
        f"Time: {booking['time']} (Moscow time)\n"
        f"Booking #{booking_id}",
        booking_id=booking_id,
    )
    return ("✅ Booking cancelled.", MENU_BUTTONS)


def _start_reschedule(path: str, channel: str, user_id: str, booking_id: int) -> Reply:
    booking = db.get_booking_full(path, booking_id)
    if not booking or booking["channel"] != channel or str(booking["channel_user_id"]) != str(user_id):
        return ("Booking not found.", MENU_BUTTONS)
    if booking["status"] != "active":
        return ("This booking was already cancelled.", MENU_BUTTONS)
    db.set_meta(path, reschedule_key(channel, user_id), str(booking_id))
    return (
        "📅 Choose a new date "
        f"{format_date_label(booking['date'])}, {booking['time']} (Moscow time):",
        _dates_buttons(path, booking["format"]),
    )


def _reschedule_confirm_reply(
    path: str, channel: str, user_id: str, booking_id: int, date: str, time: str
) -> Reply:
    booking = db.get_booking_full(path, booking_id)
    if not booking or booking["channel"] != channel or str(booking["channel_user_id"]) != str(user_id):
        return ("Booking not found. Please start again: /start", MENU_BUTTONS)
    if not _valid_date(date) or not _valid_time(time):
        return ("Invalid input. Please start again: /start", MENU_BUTTONS)
    if time not in get_free_slots(path, date, fmt=booking.get("format")):
        return _taken_reply(path, date, time)
    return (
        "Reschedule booking?\n\n"
        f"Previous time: {format_date_label(booking['date'])}, {booking['time']} (Moscow time)\n"
        f"New time: {format_date_label(date)}, {time} (Moscow time)",
        [[{"label": "✅ Yes, reschedule", "payload": f"confirm_reschedule|{date}|{time}", "color": "positive"}],
         [{"label": "⬅️ Back to my bookings", "payload": "my"}]],
    )


def _do_reschedule(path: str, channel: str, user_id: str, date: str, time: str) -> Reply:
    pending = db.get_meta(path, reschedule_key(channel, user_id))
    if not pending or not str(pending).isdigit():
        return ("Your selection expired. Open “My bookings” and start again.", MENU_BUTTONS)
    booking_id = int(pending)
    old = db.get_booking_full(path, booking_id)
    new_id = db.reschedule_booking(path, booking_id, channel, user_id, date, time, require_window=True)
    db.set_meta(path, reschedule_key(channel, user_id), "")
    if new_id is None or old is None:
        if db.hold_limit_reached(path, channel, user_id):
            return (db.LIMIT_NOTICE, MENU_BUTTONS)
        return _taken_reply(path, date, time)
    db.add_admin_event(
        path,
        "reschedule",
        "📅 <b>Client rescheduled booking</b>\n\n"
        f"Channel: {channel_label(channel)}\n"
        f"Client: {_safe(old.get('display_name')) or user_id}\n"
        f"ID on: {user_id}\n"
        f"Previous time: {format_date_label(old['date'])} ({old['date']}), {old['time']}\n"
        f"New time: {format_date_label(date)} ({date}), {time}\n"
        f"New booking #{new_id} (previous booking #{booking_id} cancelled)",
        booking_id=new_id,
    )
    fmt_line = f"📋 Session type: {FORMAT_LABELS[old['format']]}\n" if old.get("format") in FORMAT_LABELS else ""
    return (
        "✅ Booking rescheduled!\n\n"
        f"📅 {format_date_label(date)}, {time}\n"
        f"{fmt_line}"
        "Your video link will arrive here 15 minutes before the session.",
        [[{"label": "📋 My bookings", "payload": "my"}],
         [{"label": "🏠 Menu", "payload": "menu"}]],
    )


def _join_waitlist(path: str, channel: str, user_id: str, name: str | None, date: str, time: str) -> Reply:
    if not _valid_date(date) or not _valid_time(time):
        return ("Invalid input. Please start again: /start", MENU_BUTTONS)
    added = db.add_waitlist(path, channel, user_id, name, date, time)
    if added:
        text = (
            "🔔 You are on the waiting list for "
            f"{format_date_label(date)}, {time}. "
            "We will message you if this time opens up."
        )
    else:
        text = "You are already on the waiting list for this time — we will message you if it opens up."
    return (text, MENU_BUTTONS)


def _safe(value: Any) -> str:
    """Escape user-controlled text for Telegram HTML messages."""
    import html

    return html.escape(str(value)) if value else ""


def _valid_date(value: str) -> bool:
    from datetime import datetime as _dt

    try:
        _dt.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError):
        return False
    return True


def _valid_time(value: str) -> bool:
    from datetime import datetime as _dt

    try:
        _dt.strptime(value, "%H:%M")
    except (TypeError, ValueError):
        return False
    return True
