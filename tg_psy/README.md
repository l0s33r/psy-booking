# Telegram bot for booking psychologist appointments

A bot for booking client consultations with one psychologist. The psychologist acts
as administrator: they configure working hours, view the schedule, and close days when needed.

Stack: Python 3.11+, aiogram 3.34+ within version 3, sqlite3 (no ORM), python-dotenv, pytest.

## Features

**For clients**

- Use `/book` to pick a time and format in Moscow time.
- Transfer the 50% deposit and send a screenshot as a photo within 15 minutes.
- Use `/bookings` to review current and recent appointments, import the calendar event, join Telemost, move or cancel a booking.
- Pay the balance after the meeting and send a separate screenshot.
- Use `/documents`, `/privacy` and `/delete_me` to manage documents and personal data.

**For the psychologist (`/admin`)**

- add working hours for a date (whole day or a custom interval);
- view the schedule: working windows and client bookings;
- cancel a specific booking and notify the client;
- close a day: delete all windows, cancel all active bookings,
  and notify each client.

## 1. Create the bot in @BotFather

1. Open Telegram and find the official **@BotFather** bot.
2. Send the `/newbot` command.
3. Choose the bot's name (visible to users).
4. Choose the bot's username; it must end in `bot`
   (e.g. `my_psy_booking_bot`).
5. Save the token in a private environment file on the server.

## 2. Find your Telegram ID

Use your own Telegram account export or a trusted local Bot API client to read the numeric sender ID of your private message to the bot. Only trusted practice administrators should receive access to client information and payment screenshots.

## 3. Configure the worker

Copy `.env.example` to `.env` outside the web root with permissions set to 600. Configure `BOT_TOKEN`, `ADMIN_ID`, `PAYMENT_DETAILS`, the optional `PAYMENT_RECIPIENT_NAME`, and `TELEMOST_OAUTH_TOKEN`. Follow the [deployment guide](../docs/DEPLOY.md#bot) for profile publishing, transfer review and meeting setup.

Other settings are in `bot/config.py`:

- `DB_PATH = "bookings.db"` — database file;
- `SLOT_MINUTES = 60` — slot duration;
- `DAYS_AHEAD = 14` — number of days shown ahead;
- `WORK_START = "10:00"`, `WORK_END = "19:00"` — hours for the "Whole day" button (`Весь день`).

## 4. Install dependencies

A virtual environment is recommended:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows, activate the environment with:

```bash
.venv\Scripts\activate
```

## 5. Run the bot

From the project root:

```bash
python -m bot.main
```

On the first run, the bot automatically creates the `bookings.db` file and tables.
The token and administrator ID are required; otherwise the bot exits with an explanatory error.

## 6. How the psychologist uses /admin

Send the bot the `/admin` command to open the inline menu.

### ➕ Working hours

1. Choose "➕ Рабочие часы" (Working hours).
2. Select a date.
3. Press "🕘 Весь день" (Whole day, the interval from `WORK_START`–`WORK_END`)
   or "✍️ Указать часы" (Specify hours) and enter an interval in `HH:MM-HH:MM`
   format, e.g. `10:00-14:00`.
4. After adding it, press "➕ Добавить ещё" (Add more) to specify another
   interval on the same day, or "✅ Готово" (Done).

Clients see only available slots within the added windows. Booked slots
are hidden automatically.

### 📆 Schedule

1. Choose "📆 Расписание" (Schedule) and a date.
2. The bot displays working windows and active bookings with client names.
3. The client's name links to their Telegram profile. Press the name to open
   the profile and message the client directly. New booking and cancellation
   notifications also display the linked name and `@username`.
4. Each booking has a cancellation button beneath it. Upon cancellation,
   the client receives a Telegram notification.

### 🚫 Close a day

1. Choose "🚫 Закрыть день" (Close the day) and a date.
2. Confirm the action.
3. The bot removes all working windows on that date, cancels all active
   bookings, notifies each client, and shows the number of canceled bookings.

## 7. Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Tests use temporary database files (`tmp_path`) and cover:

- schema creation and user operations;
- adding and clearing working windows;
- preventing double bookings for one slot;
- booking cancellation and slot release;
- booking sorting and filtering;
- generating available slots with working windows and booked slots;
- VK/MAX booking engine, channel adapters, deep links;
- Telemost meeting scheduler and Telemost API client;
- privacy operations (retention, erasure), schema migrations.

## Project structure

```text
bot/
├── __init__.py
├── config.py
├── db.py
├── slots.py
├── keyboards.py
├── web.py          # website integration (shared database, outbox, retention)
├── channel_flow.py # shared booking engine for VK and MAX
├── channels.py     # outbound messages to Telegram/VK/MAX
├── vk_bot.py       # VK Long Poll
├── max_bot.py      # MAX: webhook update spool + POST /messages
├── profile.py      # One-time practice profile and command menu update
├── scheduler.py    # Telemost meetings 15 minutes before consultation
├── telemost.py     # Yandex Telemost API client
├── privacy.py      # personal data retention and erasure
├── main.py
└── handlers/
    ├── __init__.py
    ├── client.py
    └── admin.py
tests/
├── test_db.py
├── test_slots.py
├── test_web.py
├── test_admin_view.py
├── test_channel_flow.py
├── test_channels.py
├── test_scheduler.py
├── test_telemost.py
├── test_privacy.py
├── test_migrations.py
├── test_main.py
└── test_deep_link.py
deploy/
├── julia-bot.service
├── watchdog.sh
└── check_telemost.py
.env.example
requirements.txt
README.md
```

## Notes

- All dates are stored in `YYYY-MM-DD` format and times in `HH:MM`.
- Naive local server time is used.
- The database is a standard SQLite file; a backup can be made alongside it.
- The bot is designed for one psychologist: only `ADMIN_ID` can access the
  administrator features.

## Multiple channels: VK, MAX, and Telemost

One `bot.main` process serves three booking channels using a shared database:

- **Telegram** — aiogram handlers (`handlers/`), long polling.
- **VK** — community Long Poll API (`vk_bot.py`); the task does not start without `VK_GROUP_TOKEN`.
- **MAX** — webhook: `site/api/max_webhook.php` validates the secret and places updates in a
  private spool directory for the bot to read (`max_bot.py`); does not start without `MAX_BOT_TOKEN`.
- VK and MAX use the shared `channel_flow.py` conversation engine: schedule, consent,
  and booking rules match Telegram.
- **Telemost:** `scheduler.py` creates a video meeting `MEETING_LEAD_MINUTES` minutes
  (15 by default) before consultation and sends the link to the client's channel;
  no meetings are created without `TELEMOST_OAUTH_TOKEN`. Check access using `deploy/check_telemost.py`.

## Synchronization with the website (public landing page)

Both the bot and the site use **one database**, `bookings.db`.

- The psychologist sets working windows in `/admin`. They appear immediately on the website
  (slots based on `SLOT_MINUTES`).
- Website booking is disabled (`book.php` returns 410): the site displays the calendar
  and bot buttons; the booking is confirmed in a bot, which blocks the slot on the site
  and in other bots. Double booking is prevented by the database's unique index
  `idx_bookings_active_slot`.
- The bot notifies the psychologist of bookings from every channel. If a channel is
  unavailable, the notification is queued for retry.
- The bot cannot message legacy website clients (`source = 'web'` records); upon cancellation
  or closing the day, the psychologist is shown contact details for manual follow-up.
- Personal data for website clients is erased `WEB_RETENTION_DAYS` (30) days after the consultation.
- The `meta` table stores the revision (`rev`, updated by triggers on schedule/booking changes)
  and the bot heartbeat; both are published by the site at `/api/health.php`.
- Fixed: the bot no longer offers times that have already passed today.
- Service deployment: `deploy/julia-bot.service` (systemd) or `deploy/watchdog.sh` (cron).
- Tests: `pytest` (including channels, Telemost scheduler, and privacy).
