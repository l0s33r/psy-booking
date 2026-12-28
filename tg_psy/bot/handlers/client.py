"""Client-facing handlers."""

import asyncio
import hashlib
import html
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot import channel_flow, config, db, ics, keyboards, payment, privacy, telemost
from bot.config import ADMIN_IDS, BOT_RETENTION_DAYS, CONSENT_VERSION, DAYS_AHEAD, DB_PATH, TELEGRAM_BOT_URL
from bot.handlers import safe_send, safe_send_many, user_link
from bot.slots import format_date_label, get_free_slots, is_slot_free, upcoming_dates

router = Router(name="client")
# Keep booking, payment and personal data in a private chat.
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")

WELCOME_TEXT = (
    "Добро пожаловать! Здесь можно записаться на онлайн-консультацию к психологу Юлии Турбасовой.\n\n"
    "Выберите дату, время и формат консультации. В расписании указано московское время.\n\n"
    "После бронирования у вас будет 15 минут, чтобы внести предоплату 50% и прислать скриншот перевода. Остаток оплачивается после консультации.\n\n"
    "Документы на русском и английском — /documents. Поделиться открыткой — /share."
)


def welcome_keyboard() -> InlineKeyboardMarkup:
    """Inline keyboard with useful links shown under the welcome message."""
    builder = InlineKeyboardBuilder()
    builder.button(text="🌐 Сайт", url="https://juliaturbasova.ru")
    builder.button(text="👤 Личный профиль", url="https://t.me/psycho_julia")
    builder.button(text="Документы · RU / EN", callback_data="library")
    builder.adjust(2, 1)
    return builder.as_markup()

CONSENT_TEXT = (
    "🔐 <b>Согласие на обработку персональных данных</b>\n\n"
    "Скриншот оплаты передаётся администратору в Telegram для проверки. Для защиты от повторов сохраняется хеш идентификатора фото. "
    "В VK и MAX сумма также распознаётся автоматически, а хеш помогает выявить повторы.\n\n"
    "Не включайте в скриншот лишние банковские данные.\n\n"
    "Для записи обрабатываем Telegram ID и имя профиля, дату и время встречи, "
    "историю записей, язык, ссылку на видеовстречу, версию и время согласия.\n\n"
    "Зачем: чтобы забронировать время, подтвердить запись, провести "
    "консультацию и подтвердить факт согласия по закону.\n\n"
    "Срок: до 30 дней после даты консультации, затем данные обезличиваются. "
    "Уведомления в Telegram Оператора также пытаемся удалить или обезличить "
    "после этого срока.\n\n"
    f'Документы: <a href="https://juliaturbasova.ru/docs/privacy.html">Политика</a> · '
    f'<a href="https://juliaturbasova.ru/docs/consent.html">Согласие</a>\n\n'
    "Нажимая «Согласен(на)», вы подтверждаете, что вам исполнилось 18 лет, "
    "и даёте согласие на обработку данных на указанных условиях."
)

CONSENT_DECLINED_TEXT = (
    "Без согласия на обработку персональных данных запись через бота "
    "невозможна — это техническое ограничение.\n\n"
    "Вы можете связаться напрямую удобным способом:\n"
    "• Telegram: https://t.me/psycho_julia\n"
    "• ВКонтакте: https://vk.com/write1105786199\n"
    "• E-mail: juliaturbasova@yandex.ru\n\n"
    "Документы: https://juliaturbasova.ru/docs/privacy.html и "
    "https://juliaturbasova.ru/docs/consent.html"
)

HELP_TEXT = (
    "ℹ️ Помощь\n\n"
    "«Записаться» — выбрать дату и свободное время.\n"
    "/bookings — статус оплаты, календарь, ссылка, перенос или отмена.\n"
    "«Приватность» — политика обработки данных и ваши права.\n"
    "«Удалить данные» — удалить свои данные и профиль из бота.\n\n"
    "/documents — все документы и образование (RU / EN).\n"
    "/share — отправить близкому открытку.\n"
    "Если вы уже оплатили, а подтверждения нет, не платите повторно. Напишите Юлии @psycho_julia."
)

PRIVACY_TEXT = (
    "🔐 <b>Данные и ваши права</b>\n\n"
    "Бот хранит Telegram ID, имя профиля, выбранное время и версию согласия. "
    "Эти данные нужны для записи и связи. Через 30 дней после консультации "
    "они обезличиваются; профиль удаляется, если у вас нет будущих записей.\n\n"
    "Уведомления о записи, отправленные администратору в Telegram, мы пытаемся "
    "удалить или заменить нейтральным текстом после срока хранения. Telegram "
    "может не разрешить удаление старых сообщений — в этом случае сообщение "
    "может остаться в чате.\n\n"
    f'Подробности: <a href="https://juliaturbasova.ru/docs/privacy.html">Политика</a> · '
    f'<a href="https://juliaturbasova.ru/docs/consent.html">Согласие</a>\n'
    "Удалить данные: /delete_me. Вопросы: juliaturbasova@yandex.ru"
)


def _is_valid_date(value: str) -> bool:
    return value in upcoming_dates(DAYS_AHEAD)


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


def _has_consent(tg_id: int) -> bool:
    return db.has_consent(DB_PATH, tg_id, CONSENT_VERSION)


async def _require_consent_message(
    message: Message,
    resume: str = "booking",
) -> bool:
    if message.from_user is not None and _has_consent(message.from_user.id):
        return True
    await message.answer(
        CONSENT_TEXT,
        reply_markup=keyboards.consent_keyboard(resume),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )
    return False


async def _require_consent_callback(
    callback: CallbackQuery,
    resume: str = "booking",
) -> bool:
    if callback.from_user is not None and _has_consent(callback.from_user.id):
        return True
    await _edit_message(
        callback,
        CONSENT_TEXT,
        keyboards.consent_keyboard(resume),
        parse_mode="HTML",
    )
    await callback.answer()
    return False


def _dates_with_free_slots(fmt=None) -> list[tuple[str, str]]:
    dates: list[tuple[str, str]] = []
    for iso_date in upcoming_dates(DAYS_AHEAD):
        if get_free_slots(DB_PATH, iso_date, fmt=fmt):
            dates.append((iso_date, format_date_label(iso_date)))
    return dates


def _clear_pending_reschedule(tg_id: int) -> None:
    db.clear_pending(DB_PATH, "telegram", str(tg_id))


def _when(booking):
    return datetime.fromisoformat(f"{booking['date']}T{booking['time']}")


def _booking_status(booking):
    if booking["status"] != "active":
        return "Отменена"
    state = booking.get("payment_state")
    amount = booking.get("payment_prepay_amount") or payment.prepay_amount(booking.get("format"))
    if state == "awaiting_prepay":
        deadline = booking.get("hold_until")
        until = datetime.fromtimestamp(deadline).strftime("%H:%M:%S") if deadline else "истечения брони"
        return (
            f"⏳ Временная бронь до {until} МСК\n"
            f"Предоплата 50% · {amount} ₽\n{payment._details_text()}\n\n"
            "До конца брони отправьте сюда скриншот как фото. Оставьте видимыми сумму, получателя и дату. "
            "Скройте баланс и лишние данные. На время проверки бронь сохранится.\n"
            "После подтверждения вы получите файл для календаря. Если перевод уже сделан, не платите повторно."
        )
    if state == "prepay_submitted":
        return "Скриншот на проверке. Время за вами, повторно платить не нужно."
    if state == "final_submitted":
        return "Проверяем доплату. Спасибо!"
    if ics.session_end(booking) <= config.now_local():
        if state == "awaiting_final":
            return payment.final_instructions(booking.get("format"))
        return "Встреча завершена"
    return ("✅ Запись подтверждена. " +
            (f"Остаток {amount} ₽ после встречи. " if state == "awaiting_final" else "") +
            "Ссылка на Телемост придёт сюда за 15 минут до начала.")


def _bookings_view(tg_id: int) -> tuple[str, InlineKeyboardMarkup]:
    db.expire_holds(DB_PATH)
    bookings = db.get_user_bookings(DB_PATH, tg_id)
    if not bookings:
        return "Пока нет записей. Выберите время через /book.", keyboards.client_bookings_keyboard([])
    # Keep current appointments above history and within Telegram's message limit.
    bookings.sort(key=lambda b: not _blocks_booking(b))
    lines = ["📋 Мои записи · Москва"]
    for booking in bookings[:10]:
        lines.append(f"{format_date_label(booking['date'])} · {booking['time']}\n{_booking_status(booking)}")
    return "\n\n".join(lines), keyboards.client_bookings_keyboard(bookings[:10])


def _blocks_booking(booking):
    return (booking["status"] == "active" and
            (booking.get("payment_state") in db.UNPAID or _when(booking) >= config.now_local()))


def _preview(date, time, fmt):
    when = f"{format_date_label(date)} · {time} МСК"
    if not fmt:
        return (f"{when}\nВыберите формат консультации.",
                keyboards.format_keyboard(date, time, extended=is_slot_free(DB_PATH, date, time, "extended")))
    cost = payment.FORMAT_PRICES[fmt]
    details = "" if config.PAYMENT_DETAILS else "\n\nДо бронирования запросите реквизиты у Юлии @psycho_julia."
    return (
        f"Проверьте детали встречи\n\n📅 {when}\n{channel_flow.FORMAT_LABELS[fmt]}\n"
        f"Стоимость {cost} ₽ · предоплата 50% — {cost // 2} ₽\n\n"
        "После нажатия кнопки у вас будет 15 минут на перевод и отправку скриншота. "
        "Подтвердим запись после проверки. Остаток — после встречи." + details,
        keyboards.confirm_keyboard(date, time, fmt),
    )


def _parse_start_payload(text: str | None) -> tuple[str, str, str | None] | None:
    """Parse the website deep link payload (shared with the channel flow)."""
    return channel_flow.parse_start_payload(text)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    if message.from_user is not None and _has_consent(message.from_user.id):
        _clear_pending_reschedule(message.from_user.id)

    card = re.fullmatch(r"/start(?:@\w+)?\s+card_(en_)?([a-z]+)", message.text or "")
    if card and card[2] in CARDS:
        await _deliver_card(message, card[2], english=bool(card[1]))
        return

    preset = _parse_start_payload(message.text)
    if preset and message.from_user is not None:
        date, time, fmt = preset
        if not _has_consent(message.from_user.id):
            await message.answer(WELCOME_TEXT, reply_markup=welcome_keyboard())
            await _require_consent_message(message, resume=f"deep|{date}|{time}|{fmt or ''}")
            return
        if _is_valid_date(date) and is_slot_free(DB_PATH, date, time, fmt):
            text, markup = _preview(date, time, fmt)
            await message.answer(text, reply_markup=markup)
            return
        await message.answer(
            f"😔 Время {format_date_label(date)}, {time} уже занято. "
            "Выберите другое время.",
            reply_markup=keyboards.main_menu_keyboard(),
        )
        return

    await message.answer(WELCOME_TEXT, reply_markup=keyboards.main_menu_keyboard())
    await _require_consent_message(message, resume="booking")


DOCUMENTS = {
    "terms": ("Условия записи", "Booking terms"),
    "privacy": ("Политика обработки данных", "Privacy policy"),
    "consent": ("Согласие на обработку данных", "Consent to data processing"),
    "cookies": ("Cookie и аналитика", "Cookies and analytics"),
}


def document_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for slug, (ru, en) in DOCUMENTS.items():
        for lang, label in (("ru", ru), ("en", en)):
            builder.button(text=label, url=f"https://juliaturbasova.ru/docs/{slug}.html?lang={lang}")
    builder.button(text="Образование", url="https://juliaturbasova.ru/?lang=ru#education")
    builder.button(text="Education", url="https://juliaturbasova.ru/en/#education")
    builder.adjust(2)
    return builder.as_markup()


@router.message(Command("documents"))
@router.message(F.text == "📄 Документы")
async def documents(message: Message) -> None:
    await message.answer(
        "Документы Юлии Турбасовой · Documents\n"
        "Откройте нужный документ, чтобы прочитать его или сохранить в PDF.\n"
        "Open any document to read, print or save it as a PDF.",
        reply_markup=document_menu(),
    )


@router.callback_query(F.data == "library")
async def open_documents(callback: CallbackQuery) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await documents(callback.message)


CARDS = {"here": "Я рядом", "kind": "Можно быть к себе добрее", "rest": "Время выдохнуть"}
CARD_DIR = Path(__file__).resolve().parents[1] / "cards"
if not CARD_DIR.is_dir():
    CARD_DIR = Path(__file__).resolve().parents[3] / "site" / "cards"


@router.message(Command("share"))
@router.message(F.text == "🌼 Открытки")
async def share_card(message: Message) -> None:
    builder = InlineKeyboardBuilder()
    for key, title in CARDS.items():
        builder.button(text=title, callback_data=f"card|{key}")
    builder.button(text="Открытки с практиками", url="https://juliaturbasova.ru/#share")
    builder.adjust(1)
    await message.answer(
        "Выберите открытку. Бот пришлёт её отдельной картинкой без подписи. "
        "Сохраните её или нажмите «Переслать» и выберите близкого человека.",
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data.startswith("card|"))
async def send_card(callback: CallbackQuery) -> None:
    key = callback.data.partition("|")[2]
    if key not in CARDS or not isinstance(callback.message, Message):
        await callback.answer("Выберите открытку заново через /share", show_alert=True)
        return
    await callback.answer()
    await _deliver_card(callback.message, key)


async def _deliver_card(message: Message, key: str, *, english: bool = False) -> None:
    name = ("en-" if english else "") + key
    try:
        await message.answer_photo(FSInputFile(CARD_DIR / f"{name}.jpg"))
    except Exception as exc:
        logging.getLogger(__name__).warning("Card delivery failed (%s)", type(exc).__name__)
        notice = "Download the card here" if english else "Картинка не отправилась. Сохранить её можно здесь"
        await message.answer(f"{notice}\nhttps://juliaturbasova.ru/cards/{name}.html")


@router.message(Command("help"))
async def cmd_help(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(HELP_TEXT, reply_markup=keyboards.main_menu_keyboard())


@router.message(Command("privacy"))
async def cmd_privacy(message: Message) -> None:
    await message.answer(
        PRIVACY_TEXT,
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


@router.message(Command("delete_me"))
async def cmd_delete_me(message: Message) -> None:
    if message.from_user is None:
        return
    user = db.get_user(DB_PATH, message.from_user.id)
    if user is None:
        await message.answer("ℹ️ В боте нет сохранённых данных, связанных с вашим профилем.")
        return
    bookings = db.get_user_bookings(DB_PATH, message.from_user.id)
    active = [b for b in bookings if b["status"] == "active"]
    warning = (
        f"\n\n⚠️ Активных записей: {len(active)}. Они будут отменены."
        if active
        else ""
    )
    await message.answer(
        "🗑 <b>Удаление данных</b>\n\n"
        "Будут удалены имя профиля, Telegram ID, контакты и связанные записи; "
        "история слотов сохранится без ваших персональных данных. "
        "Уведомления администратору будут удалены или заменены нейтральным текстом, "
        "если это позволяет Telegram."
        f"{warning}\n\nПродолжить?",
        reply_markup=keyboards.delete_me_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "delete_me|cancel")
async def cancel_delete_me(callback: CallbackQuery) -> None:
    await _edit_message(
        callback,
        "Удаление отменено. Ваши данные остались без изменений.",
        InlineKeyboardMarkup(inline_keyboard=[]),
    )
    await callback.answer()


@router.callback_query(F.data == "delete_me|confirm")
async def confirm_delete_me(callback: CallbackQuery, bot: Bot) -> None:
    if callback.from_user is None:
        return
    tg_id = callback.from_user.id
    try:
        booking_ids = await asyncio.to_thread(
            db.delete_telegram_user, DB_PATH, tg_id
        )
        db.queue_messages_for_bookings(DB_PATH, booking_ids, due_at=0)
        await privacy.cleanup_due_messages(
            bot, DB_PATH, BOT_RETENTION_DAYS, max_attempts=3
        )
    except Exception as exc:  # noqa: BLE001
        await callback.answer("Не удалось удалить данные. Попробуйте позже.", show_alert=True)
        return

    await _edit_message(
        callback,
        "✅ Данные удалены. Профиль и персональные данные записей стёрты. "
        "Активные записи отменены. Если захотите записаться снова, потребуется "
        "новое согласие.",
        InlineKeyboardMarkup(inline_keyboard=[]),
    )
    await callback.answer("Данные удалены")
    await safe_send_many(
        bot,
        ADMIN_IDS,
        "🗑 Пользователь удалил свои данные через /delete_me. "
        f"Обработано записей: {len(booking_ids)}.",
    )


@router.callback_query(F.data.startswith("consent|"))
async def consent_choice(callback: CallbackQuery) -> None:
    # maxsplit=2: resume itself contains "|" (e.g. deep|2026-12-21|10:00|diag).
    parts = callback.data.split("|", 2) if callback.data else []
    if len(parts) != 3 or parts[1] not in {"yes", "no"}:
        await callback.answer("Некорректные данные", show_alert=True)
        return

    answer, resume = parts[1], parts[2]
    user = callback.from_user

    if answer == "no":
        await _edit_message(
            callback,
            CONSENT_DECLINED_TEXT,
            InlineKeyboardMarkup(inline_keyboard=[]),
        )
        await callback.answer("Согласие не дано")
        return

    if not resume.endswith("|" + CONSENT_VERSION):
        await callback.answer("Условия обновились. Пожалуйста, ознакомьтесь с ними.")
        await _edit_message(callback, CONSENT_TEXT, keyboards.consent_keyboard(), parse_mode="HTML")
        return
    resume = resume.rsplit("|", 1)[0]
    db.upsert_user(DB_PATH, user.id, user.full_name)
    db.set_user_consent(DB_PATH, user.id, CONSENT_VERSION)
    await callback.answer("Согласие сохранено")

    if resume.startswith("deep|"):
        parts = resume.split("|")
        fmt = parts[3] if len(parts) == 4 and parts[3] in channel_flow.FORMAT_LABELS else None
        if len(parts) in (3, 4) and _is_valid_date(parts[1]) and is_slot_free(DB_PATH, parts[1], parts[2], fmt):
            await _edit_message(callback, *_preview(parts[1], parts[2], fmt))
            return
        await _edit_message(
            callback,
            "✅ Согласие сохранено. Выбранное время уже занято — выберите другое.",
            keyboards.dates_keyboard(_dates_with_free_slots()),
        )
        return

    if existing := _existing(user.id):
        await _edit_message(callback, *existing)
        return
    if resume not in ("booking", ""):
        await _edit_message(
            callback,
            "✅ Согласие сохранено. Теперь вы можете выбрать время в разделе «Записаться».",
            InlineKeyboardMarkup(inline_keyboard=[]),
        )
        return

    dates = _dates_with_free_slots()
    if not dates:
        await _edit_message(
            callback,
            "✅ Согласие сохранено.\n\n"
            "😔 Свободных слотов пока нет. Попробуйте зайти позже.",
            InlineKeyboardMarkup(inline_keyboard=[]),
        )
        return

    await _edit_message(
        callback,
        "✅ Согласие сохранено.\n\n📅 Выберите дату консультации:",
        keyboards.dates_keyboard(dates),
    )


@router.message(Command("admin"))
async def admin_access_denied(message: Message) -> None:
    """Reach this handler only when the user is not the configured admin."""
    await message.answer("⛔ У вас нет доступа к админ-панели.")


def _existing(tg_id):
    db.expire_holds(DB_PATH)
    if any(_blocks_booking(b) for b in db.get_user_bookings(DB_PATH, tg_id)):
        return _bookings_view(tg_id)
    return None


@router.message(Command("book"))
@router.message(F.text == "Записаться")
async def start_booking(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not await _require_consent_message(message):
        return
    if message.from_user is not None:
        _clear_pending_reschedule(message.from_user.id)
    
    if message.from_user and (existing := _existing(message.from_user.id)):
        await message.answer(existing[0], reply_markup=existing[1])
        return

    dates = _dates_with_free_slots()
    if not dates:
        await message.answer(
            "😔 Свободных слотов пока нет. Попробуйте зайти позже.",
            reply_markup=keyboards.main_menu_keyboard(),
        )
        return

    await message.answer(
        "📅 Выберите дату консультации:",
        reply_markup=keyboards.dates_keyboard(dates),
    )


@router.message(Command("bookings"))
@router.message(F.text == "Мои записи")
async def show_my_bookings(message: Message) -> None:
    if message.from_user is None:
        return
    text, reply_markup = _bookings_view(message.from_user.id)
    await message.answer(text, reply_markup=reply_markup)


@router.message(F.text == "ℹ️ Помощь")
async def show_help(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(HELP_TEXT, reply_markup=keyboards.main_menu_keyboard())


@router.message(F.text == "🔐 Приватность")
async def show_privacy(message: Message) -> None:
    await message.answer(
        PRIVACY_TEXT,
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_markup=keyboards.main_menu_keyboard(),
    )


@router.message(F.text == "🗑 Удалить данные")
async def show_delete_me(message: Message) -> None:
    if message.from_user is None:
        return
    user = db.get_user(DB_PATH, message.from_user.id)
    if user is None:
        await message.answer("ℹ️ В боте нет сохранённых данных, связанных с вашим профилем.")
        return
    bookings = db.get_user_bookings(DB_PATH, message.from_user.id)
    active = [b for b in bookings if b["status"] == "active"]
    warning = (
        f"\n\n⚠️ Активных записей: {len(active)}. Они будут отменены."
        if active
        else ""
    )
    await message.answer(
        "🗑 <b>Удаление данных</b>\n\n"
        "Будут удалены имя профиля, Telegram ID, контакты и связанные записи; "
        "история слотов сохранится без ваших персональных данных. "
        "Уведомления администратору будут удалены или заменены нейтральным текстом, "
        "если это позволяет Telegram."
        f"{warning}\n\nПродолжить?",
        reply_markup=keyboards.delete_me_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("date|"))
async def choose_date(callback: CallbackQuery) -> None:
    if not await _require_consent_callback(callback):
        return
    
    if not db.get_meta(DB_PATH, channel_flow.reschedule_key("telegram", str(callback.from_user.id))):
        if existing := _existing(callback.from_user.id):
            await callback.answer("У вас уже есть запись")
            await _edit_message(callback, *existing)
            return

    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not _is_valid_date(parts[1]):
        await callback.answer("Некорректная дата", show_alert=True)
        return

    date = parts[1]
    times = get_free_slots(DB_PATH, date, fmt=channel_flow.pending_format(DB_PATH, "telegram", str(callback.from_user.id)))
    if not times:
        await callback.answer("На эту дату свободных слотов нет", show_alert=True)
        return

    await _edit_message(
        callback,
        f"🕘 Свободное время на {format_date_label(date)}:\n"
        "Время указано по Москве.",
        keyboards.times_keyboard(date, times),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("back|times|"))
async def back_to_times(callback: CallbackQuery) -> None:
    if not await _require_consent_callback(callback):
        return
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 3 or not _is_valid_date(parts[2]):
        await callback.answer("Некорректная дата", show_alert=True)
        return

    date = parts[2]
    times = get_free_slots(DB_PATH, date, fmt=channel_flow.pending_format(DB_PATH, "telegram", str(callback.from_user.id)))
    if not times:
        await callback.answer("Свободных слотов нет", show_alert=True)
        return

    await _edit_message(
        callback,
        f"🕘 Свободное время на {format_date_label(date)}:\n"
        "Время указано по Москве.",
        keyboards.times_keyboard(date, times),
    )
    await callback.answer()


@router.callback_query(F.data == "back|dates")
async def back_to_dates(callback: CallbackQuery) -> None:
    if not await _require_consent_callback(callback):
        return
    dates = _dates_with_free_slots(channel_flow.pending_format(DB_PATH, "telegram", str(callback.from_user.id)))
    text = (
        "📅 Выберите дату консультации:"
        if dates
        else "😔 Свободных слотов пока нет. Попробуйте зайти позже."
    )
    await _edit_message(callback, text, keyboards.dates_keyboard(dates))
    await callback.answer()


@router.callback_query(F.data.startswith("time|"))
async def choose_time(callback: CallbackQuery) -> None:
    if not await _require_consent_callback(callback):
        return
    
    if not db.get_meta(DB_PATH, channel_flow.reschedule_key("telegram", str(callback.from_user.id))):
        if existing := _existing(callback.from_user.id):
            await callback.answer("У вас уже есть запись")
            await _edit_message(callback, *existing)
            return

    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 3 or not _is_valid_date(parts[1]):
        await callback.answer("Некорректные данные", show_alert=True)
        return

    _, date, time = parts
    if not is_slot_free(DB_PATH, date, time):
        await callback.answer("Этот слот уже занят", show_alert=True)
        return

    pending_reschedule = db.get_meta(
        DB_PATH, channel_flow.reschedule_key("telegram", str(callback.from_user.id))
    )
    if pending_reschedule and str(pending_reschedule).isdigit():
        old = db.get_booking_full(DB_PATH, int(pending_reschedule))
        if not old or old["status"] != "active" or old["tg_id"] != callback.from_user.id:
            _clear_pending_reschedule(callback.from_user.id)
            await callback.answer("Откройте актуальную запись в /bookings", show_alert=True)
            return
        if not is_slot_free(DB_PATH, date, time, old["format"]):
            await callback.answer("Для этой консультации недостаточно времени", show_alert=True)
            return
        old_line = f"Было: {format_date_label(old['date'])}, {old['time']}\n" if old else ""
        await _edit_message(
            callback,
            "Перенести запись?\n\n"
            f"{old_line}"
            f"Станет: {format_date_label(date)}, {time} МСК\n\n"
            "Если до встречи меньше суток, согласуйте условия с Юлией @psycho_julia.",
            keyboards.reschedule_confirm_keyboard(date, time, old["id"]),
        )
        await callback.answer()
        return

    await _edit_message(
        callback,
        "📋 Выберите формат консультации:\n\n"
        f"📅 Дата: {format_date_label(date)}\n"
        f"🕘 Время: {time} МСК",
        keyboards.format_keyboard(date, time, extended=is_slot_free(DB_PATH, date, time, "extended")),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("fmt|"))
async def choose_format(callback: CallbackQuery) -> None:
    if not await _require_consent_callback(callback):
        return
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 4 or not _is_valid_date(parts[1]) or parts[3] not in channel_flow.FORMAT_LABELS:
        await callback.answer("Некорректные данные", show_alert=True)
        return

    _, date, time, fmt = parts
    if not is_slot_free(DB_PATH, date, time, fmt):
        await callback.answer("Этот слот уже занят", show_alert=True)
        return

    await _edit_message(callback, *_preview(date, time, fmt))
    await callback.answer()


@router.callback_query(F.data.startswith("confirm|"))
async def confirm_booking(callback: CallbackQuery, bot: Bot) -> None:
    if not await _require_consent_callback(callback):
        return
    parts = callback.data.split("|") if callback.data else []
    if (len(parts) not in (3, 4) or not _is_valid_date(parts[1])
            or (len(parts) == 4 and parts[3] not in channel_flow.FORMAT_CODES)):
        await callback.answer("Некорректные данные", show_alert=True)
        return

    _, date, time = parts[:3]
    fmt = parts[3] if len(parts) == 4 and parts[3] in channel_flow.FORMAT_LABELS else None
    user = callback.from_user

    if not fmt:
        if is_slot_free(DB_PATH, date, time):
            await _edit_message(callback, *_preview(date, time, None))
        await callback.answer("Выберите формат или другое время")
        return

    if existing := _existing(user.id):
        await callback.answer("Сначала завершите текущую запись", show_alert=True)
        await _edit_message(callback, *existing)
        return

    db.upsert_user(DB_PATH, user.id, user.full_name)
    booking_id = db.create_booking(
        DB_PATH,
        user.id,
        date,
        time,
        format=fmt,
        require_window=True,
        payment_state="awaiting_prepay",
        payment_prepay_amount=payment.prepay_amount(fmt),
    )
    if booking_id is None:
        if db.hold_limit_reached(DB_PATH, "telegram", user.id):
            await callback.answer(db.LIMIT_NOTICE, show_alert=True)
            return
        if existing := _existing(user.id):
            await callback.answer("У вас уже есть запись")
            await _edit_message(callback, *existing)
        else:
            await callback.answer("Время уже недоступно", show_alert=True)
            await _edit_message(callback, "Выберите другую дату.", keyboards.dates_keyboard(_dates_with_free_slots()))
        return

    label = format_date_label(date)
    booking = db.get_booking_full(DB_PATH, booking_id)
    await callback.answer("Время в резерве на 15 минут")
    await _edit_message(
        callback,
        f"📅 {label} · {time} МСК\n{channel_flow.FORMAT_LABELS[fmt]}\n\n"
        + _booking_status(booking) + "\n\nВернуться к записи — /bookings.",
        keyboards.client_bookings_keyboard([booking]),
    )

    await safe_send_many(
        bot,
        ADMIN_IDS,
        "⏳ <b>Бронь на 15 минут</b>\n\n"
        f"Клиент: {user_link(user.id, user.full_name)}\n"
        f"Username: {'@' + html.escape(user.username) if user.username else 'не указан'}\n"
        f"Telegram ID: {user.id}\n"
        f"Дата: {label} ({date})\n"
        f"Время: {time}\n"
        + (f"Формат сессии: {channel_flow.FORMAT_LABELS[fmt]}\n" if fmt else "")
        + f"Предоплата: ожидается ({payment.prepay_amount(fmt)} ₽)\n"
        + f"Запись №{booking_id}",
        parse_mode="HTML",
        booking_id=booking_id,
        kind="new_booking",
    )


@router.callback_query(F.data.startswith("reschedule|"))
async def start_reschedule(callback: CallbackQuery) -> None:
    if not await _require_consent_callback(callback):
        return
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not re.fullmatch(r"[0-9]{1,18}", parts[1]):
        await callback.answer("Некорректные данные", show_alert=True)
        return
    booking_id = int(parts[1])
    booking = db.get_booking(DB_PATH, booking_id)
    if booking is None or booking["tg_id"] != callback.from_user.id:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    if booking["status"] != "active":
        await callback.answer("Запись уже отменена", show_alert=True)
        return
    if _when(booking) <= config.now_local():
        await callback.answer("Это время уже прошло", show_alert=True)
        return
    db.set_meta(
        DB_PATH,
        channel_flow.reschedule_key("telegram", str(callback.from_user.id)),
        str(booking_id),
    )
    await _edit_message(
        callback,
        f"📅 Выберите новую дату для записи {format_date_label(booking['date'])}, {booking['time']} (по Москве):",
        keyboards.dates_keyboard(_dates_with_free_slots(booking["format"])),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_reschedule|"))
async def confirm_reschedule(callback: CallbackQuery, bot: Bot) -> None:
    if not await _require_consent_callback(callback):
        return
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 4 or not _is_valid_date(parts[1]):
        await callback.answer("Некорректные данные", show_alert=True)
        return
    _, date, time, target = parts
    user = callback.from_user
    pending = db.get_meta(
        DB_PATH, channel_flow.reschedule_key("telegram", str(user.id))
    )
    if not pending or target != pending or not re.fullmatch(r"[0-9]{1,18}", target):
        await callback.answer("Сеанс выбора истёк, начните заново", show_alert=True)
        return
    old_id = int(pending)
    old = db.get_booking(DB_PATH, old_id)
    new_id = db.reschedule_booking(DB_PATH, old_id, "telegram", str(user.id), date, time, require_window=True)
    _clear_pending_reschedule(user.id)
    if new_id is None or old is None:
        if db.hold_limit_reached(DB_PATH, "telegram", user.id):
            await callback.answer(db.LIMIT_NOTICE, show_alert=True)
            return
        await callback.answer("Время недоступно. Проверьте текущую запись.", show_alert=True)
        await _edit_message(callback, *_bookings_view(user.id))
        return

    label = format_date_label(date)
    updated = db.get_booking_full(DB_PATH, new_id)
    await _edit_message(
        callback,
        f"Новое время · {label}, {time} МСК\n\n" + _booking_status(updated),
        keyboards.client_bookings_keyboard([updated]),
    )
    await callback.answer("Время изменено")
    if updated["payment_state"] in {"awaiting_final", "final_submitted", "paid"}:
        await ics.send_booking_ics(bot, user.id, updated, caption="Удалите старое событие из календаря и добавьте новое.")

    await safe_send_many(
        bot,
        ADMIN_IDS,
        "📅 <b>Клиент перенёс запись</b>\n\n"
        f"Клиент: {user_link(user.id, user.full_name)}\n"
        f"Telegram ID: {user.id}\n"
        f"Было: {format_date_label(old['date'])} ({old['date']}), {old['time']}\n"
        f"Станет: {label} ({date}), {time}\n"
        f"Новая запись №{new_id} (старая №{old_id} отменена)",
        parse_mode="HTML",
        booking_id=new_id,
        kind="reschedule",
    )


@router.callback_query(F.data.startswith("cancel|"))
async def cancel_my_booking(callback: CallbackQuery) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not re.fullmatch(r"[0-9]{1,18}", parts[1]):
        await callback.answer("Некорректные данные", show_alert=True)
        return

    booking_id = int(parts[1])
    booking = db.get_booking(DB_PATH, booking_id)
    if booking is None:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    if booking["tg_id"] != callback.from_user.id:
        await callback.answer("Нет доступа к этой записи", show_alert=True)
        return
    if booking["status"] != "active":
        await callback.answer("Запись уже отменена", show_alert=True)
        return

    await _edit_message(
        callback,
        "Отменить запись? Если до встречи меньше суток, условия обсудите с Юлией @psycho_julia.\n\n"
        f"📅 Дата: {format_date_label(booking['date'])}\n"
        f"🕘 Время: {booking['time']} (по Москве)",
        keyboards.cancel_confirm_keyboard(booking_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("calendar|"))
@router.callback_query(F.data.startswith("link|"))
async def booking_meeting_link(callback: CallbackQuery, bot: Bot) -> None:
    match = re.fullmatch(r"(calendar|link)\|([0-9]{1,18})", callback.data or "")
    if not match:
        await callback.answer("Некорректные данные", show_alert=True)
        return
    if not await _require_consent_callback(callback):
        return
    booking = db.get_booking_full(DB_PATH, int(match[2]))
    now = config.now_local()
    if (
        not booking or booking["channel"] != "telegram" or booking["tg_id"] != callback.from_user.id
        or booking["status"] != "active" or booking["payment_state"] not in {"awaiting_final", "paid", "final_submitted"}
        or ics.session_end(booking) <= now
    ):
        await callback.answer("Встреча недоступна", show_alert=True)
        return
    if match[1] == "calendar":
        sent = await ics.send_booking_ics(bot, callback.from_user.id, booking, caption="Сохраните встречу в календаре")
        await callback.answer("Файл отправлен" if sent else "Не удалось отправить файл. Попробуйте ещё раз.", show_alert=not sent)
        return
    if (_when(booking) - now > timedelta(minutes=config.MEETING_LEAD_MINUTES)
            or not telemost.valid_url(booking.get("meeting_url"))):
        await callback.answer("Ссылка пока недоступна", show_alert=True)
        return
    url = str(booking["meeting_url"])
    markup = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🔗 Открыть встречу", url=url)]]
    )
    if callback.message is not None:
        await callback.message.answer(f"🔗 Ссылка на встречу: {url}", reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data == "my_bookings")
async def show_my_bookings_callback(callback: CallbackQuery) -> None:
    if callback.from_user is None:
        return
    text, reply_markup = _bookings_view(callback.from_user.id)
    await _edit_message(callback, text, reply_markup)
    await callback.answer()


@router.callback_query(F.data.startswith("cancel_yes|"))
async def confirm_cancel_my_booking(callback: CallbackQuery, bot: Bot) -> None:
    parts = callback.data.split("|") if callback.data else []
    if len(parts) != 2 or not re.fullmatch(r"[0-9]{1,18}", parts[1]):
        await callback.answer("Некорректные данные", show_alert=True)
        return

    booking_id = int(parts[1])
    booking = db.get_booking(DB_PATH, booking_id)
    if booking is None:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    if booking["tg_id"] != callback.from_user.id:
        await callback.answer("Нет доступа к этой записи", show_alert=True)
        return
    if booking["status"] != "active":
        await callback.answer("Запись уже отменена", show_alert=True)
        return

    if _when(booking) <= config.now_local():
        await callback.answer("Нельзя отменить прошедшую запись", show_alert=True)
        return

    success, _ = db.cancel_booking_with_meeting(DB_PATH, booking_id)
    if not success:
        await callback.answer("Не удалось отменить запись", show_alert=True)
        return

    # The durable scheduler handles Telemost cleanup, including retries.
    text, reply_markup = _bookings_view(callback.from_user.id)
    note = "Запись отменена."
    if booking.get("payment_state") != "awaiting_prepay":
        note += " Удалите событие из календаря. По вопросам перевода напишите Юлии @psycho_julia."
    await _edit_message(callback, note + "\n\n" + text, reply_markup)
    await callback.answer("Запись отменена")

    label = format_date_label(booking["date"])
    await safe_send_many(
        bot,
        ADMIN_IDS,
        "❌ <b>Клиент отменил запись</b>\n\n"
        f"Клиент: {user_link(callback.from_user.id, callback.from_user.full_name)}\n"
        f"Username: "
        f"{'@' + html.escape(callback.from_user.username) if callback.from_user.username else 'не указан'}\n"
        f"Telegram ID: {callback.from_user.id}\n"
        f"Дата: {label} ({booking['date']})\n"
        f"Время: {booking['time']} (по Москве)\n"
        f"Запись №{booking_id}",
        parse_mode="HTML",
        booking_id=booking_id,
        kind="client_cancelled",
    )


@router.callback_query(F.data == "menu|main")
async def back_to_menu(callback: CallbackQuery) -> None:
    if callback.from_user is not None:
        _clear_pending_reschedule(callback.from_user.id)
    await _edit_message(
        callback,
        "Главное меню открыто. Используйте кнопки ниже.",
        InlineKeyboardMarkup(inline_keyboard=[]),
    )
    await callback.answer()


@router.message(F.document)
async def payment_file(message: Message) -> None:
    await message.answer(
        "Бот принимает скриншоты как фото. Откройте изображение в галерее и отправьте его сюда без режима «Файл». "
        "Скройте баланс и лишние данные. Статус записи — /bookings."
    )


@router.message(F.photo)
async def payment_photo(message: Message, bot: Bot) -> None:
    """Payment screenshot: forward to admin for manual review."""
    if message.from_user is None or not message.photo:
        return
    user = message.from_user
    if not await _require_consent_message(message):
        await message.answer("После согласия пришлите скриншот ещё раз. Повторный перевод не нужен.")
        return
    db.expire_holds(DB_PATH)
    booking = db.latest_awaiting_payment(DB_PATH, "telegram", str(user.id))
    if not booking:
        await message.answer("Нет записи, ожидающей скриншота. Проверьте /bookings. Если уже оплатили, "
                             "не платите повторно и напишите Юлии @psycho_julia.")
        return
    stage = "prepay" if booking["payment_state"] == "awaiting_prepay" else "final"
    if stage == "final" and config.now_local() < ics.session_end(booking):
        await message.answer("Предоплата уже подтверждена. Остаток оплатите после встречи. Детали — /bookings.")
        return
    photo = message.photo[-1]
    digest = hashlib.sha256(("telegram:" + photo.file_unique_id).encode()).hexdigest()
    revision = booking["proof_revision"] + 1
    if not db.mark_payment_submitted(DB_PATH, booking["id"], stage, digest, photo.file_id):
        await message.answer("Статус изменился или это фото уже отправляли. Проверьте /bookings. "
                             "Если уже оплатили, не платите повторно и напишите Юлии @psycho_julia.")
        return
    stage_label = "Предоплата" if booking.get("payment_state") == "awaiting_prepay" else "Остаток оплаты"
    caption = (
        "💳 <b>Скриншот оплаты</b>\n\n"
        f"Клиент: {html.escape(message.from_user.full_name)}\n"
        f"Запись #{booking['id']}, {format_date_label(booking['date'])} {booking['time']} (по Москве)\n"
        f"Этап: {stage_label}\n"
        f"Ожидаемая сумма: {booking.get('payment_prepay_amount') or payment.prepay_amount(booking.get('format'))} ₽\n"
        "Перед подтверждением сверьте поступление в банке, сумму и дату."
    )
    delivered = False
    for admin_id in ADMIN_IDS:
        try:
            sent = await bot.send_photo(
                admin_id,
                message.photo[-1].file_id,
                caption=caption,
                parse_mode="HTML",
                protect_content=True,
                reply_markup=keyboards.payment_review_keyboard(
                    booking["id"], stage, revision
                ),
            )
            delivered = True
            db.record_telegram_message(DB_PATH, booking["id"], admin_id, sent.message_id, "proof_" + stage)
        except Exception as exc:  # noqa: BLE001
            logging.getLogger(__name__).warning(
                "payment photo to admin failed: %s", exc.__class__.__name__
            )
    if not delivered:
        current = db.payment_booking(DB_PATH, booking["id"])
        if current and current["payment_state"] == stage + "_submitted":
            db.mark_payment_rejected(DB_PATH, current["id"], stage, revision)
        await message.answer("Не удалось доставить скриншот. Не платите повторно. Пришлите фото ещё раз или напишите Юлии @psycho_julia.")
        return
    await message.answer("Скриншот на проверке. Сообщим о результате здесь. Статус — /bookings.")


# Registered last: free-form text that matched nothing above gets the menu
# instead of silence. Admin-router texts are handled before this router.
@router.message(F.text)
async def catch_all_text(message: Message) -> None:
    await message.answer(
        "Не поняла команду. Используйте кнопки ниже.",
        reply_markup=keyboards.main_menu_keyboard(),
    )