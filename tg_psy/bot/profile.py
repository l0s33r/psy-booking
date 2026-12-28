"""Publish the practice profile once per revision, independently of polling."""
import asyncio
import logging
from pathlib import Path

from aiogram.types import BotCommand, FSInputFile, InputProfilePhotoStatic

from bot import config, db

logger = logging.getLogger(__name__)
USERNAME = "juliaturbasovabot"
REVISION = "daisy-2"
RU = (
    "Юлия Турбасова · Психолог онлайн",
    "Запись на онлайн-консультацию к психологу Юлии Турбасовой. Расписание, стоимость и напоминания.",
    "Здесь можно записаться на психологическую консультацию к Юлии Турбасовой.\n\n"
    "Юлия помогает справляться с тревогой, выгоранием и трудностями в отношениях. "
    "Консультации проходят онлайн в Яндекс Телемосте.\n\n"
    "Выберите формат и время по Москве. Для подтверждения записи нужна предоплата 50%. "
    "Бот пришлёт файл для календаря и ссылку на консультацию.",
)
EN = (
    "Julia Turbasova · Online psychologist",
    "Book an online consultation with psychologist Julia Turbasova. Check availability, fees and appointment reminders.",
    "Book an online consultation with psychologist Julia Turbasova.\n\n"
    "Julia works with anxiety, burnout and relationship difficulties. Sessions take place on Yandex Telemost.\n\n"
    "Choose a session type and a time. A 50% deposit is required to confirm your booking. "
    "The bot will send a calendar file and a video link. The booking chat is in Russian. Times are shown in Moscow time.",
)
MENU = [
    ("book", "Выбрать время"),
    ("bookings", "Мои записи и оплата"),
    ("documents", "Документы · RU / EN"),
    ("share", "Поделиться открыткой"),
    ("help", "Помощь и контакты"),
    ("privacy", "Конфиденциальность"),
    ("delete_me", "Удалить мои данные"),
    ("start", "Главное меню"),
]


async def publish(bot):
    key = f"profile:{bot.id}:{REVISION}"
    if db.get_meta(config.DB_PATH, key) == "done":
        return
    account = await bot.get_me(request_timeout=10)
    if (account.username or "").lower() != USERNAME:
        logger.info("Skipping profile update for a different bot")
        return
    for code, (name, short, description) in [("", RU), ("ru", RU), ("en", EN)]:
        options = {"language_code": code, "request_timeout": 10}
        await bot.set_my_name(name=name, **options)
        await bot.set_my_short_description(short_description=short, **options)
        await bot.set_my_description(description=description, **options)
    await bot.set_my_commands(
        commands=[BotCommand(command=command, description=text) for command, text in MENU],
        request_timeout=10,
    )
    await bot.set_my_profile_photo(
        photo=InputProfilePhotoStatic(photo=FSInputFile(Path(__file__).with_name("avatar.jpg"))),
        request_timeout=20,
    )
    db.set_meta(config.DB_PATH, key, "done")
    logger.info("Telegram profile updated (%s)", REVISION)


async def sync(bot):
    for delay in (0, 90, 600):
        await asyncio.sleep(delay)
        try:
            await publish(bot)
            return
        except Exception as exc:
            logger.warning("Telegram profile update failed (%s)", type(exc).__name__)
