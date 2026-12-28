"""Publish the practice profile once per revision, independently of polling."""
import asyncio
import logging
from pathlib import Path

from aiogram.types import BotCommand, FSInputFile, InputProfilePhotoStatic

from bot import config, db

logger = logging.getLogger(__name__)
USERNAME = "juliaturbasovabot"
REVISION = "portrait-1"
RU = (
    "Юлия Турбасова · Психолог онлайн",
    "Индивидуальные консультации для взрослых. Выберите удобное время для онлайн-встречи со мной.",
    "Здравствуйте, я Юлия 🌼\n\nМожно прийти без готового запроса. Здесь вы сможете выбрать время "
    "консультации, узнать стоимость и задать мне вопрос.\n\n"
    "Для записи нужна предоплата 50%. После подтверждения я пришлю файл для календаря, "
    "а перед встречей — ссылку на Телемост. Время московское.",
)
EN = (
    "Julia Turbasova · Online psychologist",
    "Individual online sessions for adults. Find a time that works for you.",
    "Hello, I’m Julia 🌼\n\nYou can start with whatever is on your mind. "
    "Choose a time and check the fee before booking. A 50% deposit secures your session. "
    "You’ll get a calendar invitation and a Telemost link before we meet. "
    "The booking chat is in Russian. All times are Moscow time.",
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
