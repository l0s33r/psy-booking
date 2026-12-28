"""Semi-automated prepayment: 50% upfront, screenshot proof, admin approval.

The "Мой налог" (NLK) API is not available, so receipts are issued manually
by the administrator after full payment: the bot sends a ready-made package
(text) and the admin marks the receipt as issued in the bot.

No real payment provider is involved here: this module only stores the
proof hash, runs optional OCR on the screenshot, and tracks payment states
on the booking row (payment_state).
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from typing import Any
from urllib.parse import urlsplit

import aiohttp

from bot import config, db

FORMAT_PRICES: dict[str, int] = {"diag": 1000, "regular": 1500, "extended": 2000}


def prepay_amount(fmt: str | None) -> int:
    """50% prepayment for a format code (unknown/None counts as "regular")."""
    return FORMAT_PRICES.get(fmt or "", FORMAT_PRICES["regular"]) // 2


def _details_text() -> str:
    details = (config.PAYMENT_DETAILS or "").strip()
    if not details:
        return "напишите Юлии в Telegram @psycho_julia для получения реквизитов"
    recipient = config.PAYMENT_RECIPIENT_NAME.strip()
    return f"{details}\nПолучатель: {recipient}" if recipient else details


def payment_instructions(fmt: str | None) -> str:
    """Text with the prepayment amount and where to send the screenshot."""
    return (
        f"💳 Предоплата 50%: {prepay_amount(fmt)} ₽\n"
        "Время в резерве 15 минут. Пришлите скриншот до истечения срока. Во время проверки бронь сохранится.\n"
        f"Реквизиты: {_details_text()}\n"
        "Пришлите скриншот оплаты сюда, мы проверим и подтвердим запись."
    )


def final_instructions(fmt: str | None) -> str:
    """Text for the remaining balance after the prepayment is verified."""
    total = FORMAT_PRICES.get(fmt or "", FORMAT_PRICES["regular"])
    prepay = total // 2
    return (
        f"💳 Предоплата подтверждена. Остаток к оплате: {total - prepay} ₽ "
        f"(полная стоимость {total} ₽, предоплата {prepay} ₽).\n"
        f"Реквизиты: {_details_text()}\n"
        "Пришлите скриншот оплаты остатка сюда."
    )


MAX_PROOF_BYTES = 10 * 1024 * 1024
MEDIA_DOMAINS = (
    "vk.com", "vk.ru", "vk.me", "vk-cdn.net", "vkuserphoto.ru", "vkuserphoto.com",
    "userapi.com", "vkuser.net", "vkuser.ru", "vkuseraudio.net", "vk-cdn.ru",
    "max.ru", "mycdn.me", "okcdn.ru", "ok.ru", "oneme.ru", "mail.ru",
)


async def download_proof(session, url: str) -> bytes:
    """Only retrieve bounded media from a messenger CDN. Never follow redirects."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (parts.scheme != "https" or parts.port not in (None, 443) or parts.username is not None
            or not re.fullmatch(r"[a-z0-9.-]+", host)
            or not any(host == d or host.endswith("." + d) for d in MEDIA_DOMAINS)):
        return b""
    async with session.get(url, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=15),
                           auto_decompress=False) as response:
        if response.status != 200 or (response.content_length or 0) > MAX_PROOF_BYTES:
            return b""
        data = bytearray()
        async for chunk in response.content.iter_chunked(65536):
            if len(data) + len(chunk) > MAX_PROOF_BYTES:
                return b""
            data.extend(chunk)
        if data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")) or (
            data.startswith(b"RIFF") and data[8:12] == b"WEBP"
        ):
            return bytes(data)
    return b""


_OCR_SCRIPT = """
import sys

import cv2

try:
    cv2.setNumThreads(1)
except Exception:
    pass
img = cv2.imread(sys.argv[1])
if img is None:
    raise SystemExit(2)
h, w = img.shape[:2]
scale = min(1.0, 1600 / max(h, w))
if scale < 1.0:
    img = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))))
from rapidocr_onnxruntime import RapidOCR

result, _elapsed = RapidOCR()(img)
if result:
    print("\\n".join(str(item[1]) for item in result))
"""


def ocr_extract(image_bytes: bytes) -> str | None:
    """Best-effort OCR of a payment screenshot; ``None`` when unavailable.

    Run decoding and OCR in a bounded child process. The administrator can
    still verify the original if recognition times out or is unavailable.
    """
    if not image_bytes or len(image_bytes) > MAX_PROOF_BYTES:
        return None
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".img", delete=False) as tmp:
            tmp.write(image_bytes)
            tmp_path = tmp.name
        env = dict(
            {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "LD_LIBRARY_PATH") if key in os.environ},
            OPENCV_IO_MAX_IMAGE_PIXELS="16000000",
            OPENCV_IO_MAX_IMAGE_WIDTH="8192",
            OPENCV_IO_MAX_IMAGE_HEIGHT="8192",
            OMP_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            MKL_NUM_THREADS="1",
        )
        proc = subprocess.run(
            [sys.executable, "-c", _OCR_SCRIPT, tmp_path],
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )
        text = (proc.stdout or "").strip()
        return text or None
    except Exception:  # noqa: BLE001 - OCR is optional (timeout, crash, missing deps)
        return None
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def amount_found(text: str | None, expected: int) -> bool | None:
    """True/False when OCR text is present, ``None`` when there is no text."""
    if not text:
        return None
    variants = {
        str(expected),
        f"{expected},00",
        f"{expected}.00",
        f"{expected} ₽",
        f"{expected} руб",
        f"{expected} руб.",
    }
    # Word-ish boundaries so "1500" does not match inside "11500".
    for variant in variants:
        if re.search(r"(?<!\d)" + re.escape(variant) + r"(?!\d)", text):
            return True
    return False


def submit_payment_proof(
    path: str,
    channel: str,
    user_id: str,
    image_bytes: bytes,
    file_id: str | None = None,
) -> dict[str, Any]:
    """Register a payment screenshot for the client's nearest unpaid booking.

    Returns ``status`` in {ok, no_booking, duplicate} plus booking/stage/
    amount/OCR details for the admin review message.
    """
    proof_hash = hashlib.sha256(image_bytes or b"").hexdigest()
    if db.payment_proof_exists(path, proof_hash):
        return {
            "status": "duplicate",
            "booking_id": None,
            "stage": None,
            "amount": None,
            "ocr_found": None,
            "ocr_text_len": 0,
        }

    booking = db.latest_awaiting_payment(path, channel, user_id)
    if booking is None:
        return {
            "status": "no_booking",
            "booking_id": None,
            "stage": None,
            "amount": None,
            "ocr_found": None,
            "ocr_text_len": 0,
        }

    stage = "prepay" if booking.get("payment_state") == "awaiting_prepay" else "final"
    fmt = booking.get("format")
    if stage == "prepay":
        amount = booking.get("payment_prepay_amount") or prepay_amount(fmt)
    else:
        total = FORMAT_PRICES.get(fmt or "", FORMAT_PRICES["regular"])
        amount = total - (booking.get("payment_prepay_amount") or prepay_amount(fmt))

    if not db.mark_payment_submitted(path, int(booking["id"]), stage, proof_hash, file_id):
        return {"status": "no_booking"}
    text = ocr_extract(image_bytes)
    found = amount_found(text, int(amount))

    return {
        "status": "ok",
        "booking_id": int(booking["id"]),
        "stage": stage,
        "revision": booking["proof_revision"] + 1,
        "amount": int(amount),
        "ocr_found": found,
        "ocr_text_len": len(text or ""),
    }


async def forward_proof(channel, result, image_bytes):
    """Forward proof in memory. Reopen submission if no admin received it."""
    from aiogram import Bot
    from aiogram.types import BufferedInputFile
    from bot.keyboards import payment_review_keyboard

    booking_id, stage = result["booking_id"], result["stage"]
    if config.ADMIN_IDS and config.BOT_TOKEN:
        async with Bot(config.BOT_TOKEN).context() as bot:
            delivered = False
            for admin in config.ADMIN_IDS:
                try:
                    sent = await bot.send_photo(
                        admin, BufferedInputFile(image_bytes, filename="payment.jpg"),
                        caption=f"{channel.upper()} · Запись №{booking_id} · {result['amount']} ₽ · "
                                + ("Предоплата" if stage == "prepay" else "Остаток"),
                        reply_markup=payment_review_keyboard(booking_id, stage, result["revision"]),
                    )
                    delivered = True
                    if getattr(sent, "message_id", None):
                        db.record_telegram_message(
                            config.DB_PATH, booking_id, admin, sent.message_id, "proof_" + stage
                        )
                except Exception:
                    continue
            if delivered:
                return "Скриншот передан администратору. Дождитесь проверки."
    booking = db.payment_booking(config.DB_PATH, booking_id)
    if booking and booking["payment_state"] == stage + "_submitted":
        db.mark_payment_rejected(config.DB_PATH, booking["id"], stage, result["revision"])
    return "Не удалось доставить скриншот. Попробуйте ещё раз или напишите администратору."
