"""iCalendar (.ics) generation for confirmed bookings.

Times carry an explicit Europe/Moscow TZID (with a VTIMEZONE block), so
Android/iPhone calendar imports place the event at the correct absolute
moment regardless of the device's own time zone.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

FORMAT_DURATIONS = {"diag": 60, "regular": 60, "extended": 80}
DEFAULT_DURATION_MINUTES = 60

_SUMMARY = "Консультация с психологом (онлайн)"
_DESCRIPTION = "Ссылка на видеовстречу придёт в чат бота за 15 минут до начала."
_TZID = "Europe/Moscow"


def _escape(text: str) -> str:
    return (
        text.replace("\r\n", "\n").replace("\r", "\n").replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _fold(line: str) -> str:
    """RFC 5545 folds at 75 octets, never inside a UTF-8 codepoint."""
    parts = []
    current = ""
    for char in line:
        if len((current + char).encode()) > 75:
            parts.append(current)
            current = " "
        current += char
    return "\r\n".join([*parts, current])


def session_end(booking):
    start = datetime.fromisoformat(f"{booking['date']}T{booking['time']}")
    return start + timedelta(minutes=FORMAT_DURATIONS.get(booking.get("format"), DEFAULT_DURATION_MINUTES))


def build_ics(
    *,
    uid: str,
    date: str,
    time: str,
    duration_minutes: int = DEFAULT_DURATION_MINUTES,
    summary: str = _SUMMARY,
    description: str = _DESCRIPTION,
) -> bytes:
    start = datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M")
    end = start + timedelta(minutes=int(duration_minutes))
    stamp = lambda dt: dt.strftime("%Y%m%dT%H%M%S")  # noqa: E731
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//psy-booking//EN",
        "BEGIN:VTIMEZONE",
        f"TZID:{_TZID}",
        "BEGIN:STANDARD",
        "DTSTART:19700101T000000",
        "TZOFFSETFROM:+0300",
        "TZOFFSETTO:+0300",
        "TZNAME:MSK",
        "END:STANDARD",
        "END:VTIMEZONE",
        "BEGIN:VEVENT",
        f"UID:{_escape(uid)}",
        datetime.now(timezone.utc).strftime("DTSTAMP:%Y%m%dT%H%M%SZ"),
        "CLASS:PRIVATE",
        f"DTSTART;TZID={_TZID}:{stamp(start)}",
        f"DTEND;TZID={_TZID}:{stamp(end)}",
        f"SUMMARY:{_escape(summary)}",
        f"DESCRIPTION:{_escape(description)}",
        "LOCATION:Онлайн (видеозвонок)",
        "BEGIN:VALARM",
        "TRIGGER:-PT24H",
        "ACTION:DISPLAY",
        "DESCRIPTION:Завтра консультация с психологом",
        "END:VALARM",
        "BEGIN:VALARM",
        "TRIGGER:-PT15M",
        "ACTION:DISPLAY",
        "DESCRIPTION:Через 15 минут встреча. Проверьте чат бота.",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return ("\r\n".join(map(_fold, lines)) + "\r\n").encode("utf-8")


def build_for_booking(booking: dict[str, Any]) -> bytes:
    duration = FORMAT_DURATIONS.get(str(booking.get("format") or ""), DEFAULT_DURATION_MINUTES)
    uid = f"{booking.get('ref') or booking.get('id')}@psy-booking"
    return build_ics(
        uid=uid,
        date=str(booking["date"]),
        time=str(booking["time"]),
        duration_minutes=duration,
    )


def ics_filename(booking: dict[str, Any]) -> str:
    """Human-readable calendar file name, e.g. ``Консультация_2026-12-16_1200.ics``."""
    return f"Консультация_{booking['date']}_{str(booking['time']).replace(':', '')}.ics"


async def send_booking_ics(bot: Any, user_id: int, booking: dict[str, Any], caption: str | None = None) -> bool:
    """Send the .ics file (one message, optionally with a caption)."""
    try:
        from aiogram.types import BufferedInputFile

        payload = build_for_booking(booking)
        await bot.send_document(
            user_id,
            BufferedInputFile(payload, filename=ics_filename(booking)),
            caption=caption,
            parse_mode="HTML" if caption else None,
        )
        return True
    except Exception:  # noqa: BLE001 - calendar file is best-effort
        return False
