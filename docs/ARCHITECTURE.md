# Architecture

This document describes the website, bot, shared database, retained invariants,
and reasons behind the design decisions.

## Components

| Component | Technologies | Location | Role |
| --- | --- | --- | --- |
| Landing page | HTML, CSS, vanilla JS | `site/` | Public page, calendar, bot buttons |
| PHP API | PHP 8, PDO SQLite | `site/api/`, `app/bootstrap.php` | Slot availability, bot links, MAX webhook, health check |
| Bots | Python 3.11+, aiogram 3, VK/MAX API | `tg_psy/` | Booking in Telegram/VK/MAX, admin panel, notifications, Telemost meetings |
| Database | SQLite (WAL) | `tg_psy/bookings.db` | Single source of truth |

The website and bot do not communicate over the network: both processes access the
same database file. This deliberately favors simplicity — no separate backend
service, queues, or API deployment.

## Static pages, language and referrals

The template and language resources in `scripts/` compile into two landing pages and six articles. Each has independent server-readable HTML. The language switch exchanges translated text nodes in place and keeps the selected appointment.

Three public topics each have a Russian and an English page with their own Open Graph image. The standalone pages load no analytics. Browser sharing sends an image where supported. Telegram sends the chosen photo via a fixed set of callbacks or start payloads. There is no referral table, contact upload or per-person tracking code. Yandex Metrica loads after opt-in only. The events `card_open` and `card_booking_click` cover legacy gift links and their booking handoffs to Telegram. A click does not establish a confirmed consultation.

## Public channel notes

The supervised `channel_feed` task reads only the fixed public Telegram preview with a 12-second timeout, a 2 MiB response limit and redirects disabled. The parser depends on Telegram’s public HTML structure. It selects the three newest eligible post IDs, ignores forwarded posts and spoilers marked in the preview, and extracts plain text, timestamp, ID and public photo, voice and video sources. Text links and formatting stay on Telegram.

The worker accepts only HTTPS file URLs on known Telegram CDN hosts, checks file signatures and caches up to ten attachments per post (5 MiB per image, 24 MiB per recording, 80 MiB total). Files are renamed atomically before publication and unused files are removed after snapshot replacement. The browser receives local file identifiers. The PHP endpoint checks snapshot membership and serves single byte ranges for native playback without buffering the entire file. Private bot updates never enter this feed.

A successful refresh replaces the SQLite `meta.public_channel_v1` snapshot. Failed or empty previews leave the previous snapshot in place. The read-only PHP endpoint stops serving snapshots after 24 hours, so edits or deletions can take up to a day to propagate during outages. The homepage requests this endpoint once near the section and renders text with DOM text nodes. If the server cannot reach either CDN, the browser can load public files directly from the same two Telegram domains. The API and client validate file URLs independently. No third-party scripts are loaded for the feed.

## Visitor opens the calendar

1. `js/booking.js` requests `GET /api/availability.php`.
2. `api/_boot.php` finds `app/bootstrap.php` (through `APP_DIR` or standard paths)
   and loads it.
3. `availability.php` reads working windows for the next `days_ahead` days and active
   bookings, splits windows into `slot_minutes` slots, and excludes past times
   according to `min_lead_minutes`.
4. The response includes the revision, server time, time zone, daily starts and a
   separate list of starts that fit an 80-minute session. It contains no client details.
5. The browser rejects malformed responses and older revisions. If a refresh removes
   the selection, the site explains the conflict and hides the booking link.
6. The visible page polls every 20 seconds while the first screen or calendar is
   in or near the viewport. Errors increase the delay to at most 60 seconds.
   After 45 seconds without a successful response, selection is disabled until
   a refresh succeeds. Returning to the tab also triggers a refresh.

## Client books an appointment

Website booking is intentionally disabled: `POST /api/book.php` returns `410 booking_moved`.
The visitor selects a slot in the public calendar and confirms the booking in their bot:

1. The calendar combines the Telegram URL from `GET /api/links.php` with the date,
   time and session type. The start parameter contains no client identity.
2. Within the bot, the client follows a shared flow: date → time → consent → confirmation.
   Telegram uses aiogram handlers, while VK and MAX use the shared `channel_flow` engine.
3. After consent, the bot starts a SQLite transaction using `BEGIN IMMEDIATE`.
   It checks pending payments, the working window, and overlap with active appointments.
   The scheduling step is 60 minutes; duration depends on the consultation format.
4. The bot saves the booking. A unique index additionally prevents duplicate start times.
   The administrator is notified in a separate step.
5. A 50% prepayment is required. Once verified by the administrator, the client receives
   confirmation. When rescheduling, the old booking points to the new one via `replaced_by`,
   so payment verification buttons continue to work.
6. The scheduler skips bookings that are awaiting prepayment or its verification.
   Fifteen minutes before an appointment it creates a Telemost conference and sends the link.
   The client pays the remainder after the appointment. The slot is held for 15 minutes
   until a screenshot is received.

## Booking limits

Each messenger account can have one upcoming appointment. An outstanding balance also blocks a new reservation. The public booking window starts at least 30 minutes ahead so there is time for payment and meeting setup.
The account may create or move a booking a combined total of three times within
a rolling hour. Cancellation does not restore an attempt. Rescheduling retains the
original expiry time. The expiry is stored in SQLite in Unix seconds. The bot checks
it on startup and every two seconds. Canceling the booking and queueing a notification
are atomic.

A screenshot received before expiry retains the booking until it has been reviewed.
If the administrator rejects it after expiry, the slot is released. Waiting for the
final payment after an appointment is not subject to this timer. Legacy records with
no expiry must be reviewed manually, because Telegram previously could forward a
screenshot to the administrator without updating the database status.

Each submission increments a revision. Review buttons include that revision, the booking ID and the payment stage. Only a submitted proof matching all three can change state. Pre-migration buttons apply to revision zero only. The transaction rejects duplicate proof hashes and retains the deposit hash through settlement. Telegram hashes the stable photo identifier. A different image of the same transfer can still pass this check, so the administrator verifies the transaction with the bank.

## Bot delivers a notification

The scheduler claims and queues appointment reminders in one transaction. Each queued reminder points to its booking. Delivery skips cancelled or replaced rows and suppresses balance requests once proof has arrived. In Telegram the client can retrieve an ICS file through an owner-checked callback after deposit approval. The file uses Moscow time, private visibility and alarms at 24 hours and 15 minutes. A calendar import is a snapshot. After a move the client removes the previous event and imports the new file.

The worker updates the practice profile in a separate startup task. A bot ID and revision marker in SQLite prevent repeat writes after a successful update.

Every three seconds, `background_loop` in `bot/main.py` takes ready `outbox_due` rows
and sends an HTML message to the psychologist. On an error, `outbox_fail` increments
`attempts` and postpones the retry by `min(10 · 2^attempts, 900)` seconds.
Success is recorded in `sent_at`. The queue survives a bot restart.

The same loop:

- updates `meta.hb_work` (process heartbeat) and checks Telegram every 45 seconds,
  recording `meta.hb_telegram`;
- periodically applies retention rules to site and bot client personal data
  (`WEB_RETENTION_DAYS` / `BOT_RETENTION_DAYS`, `privacy.py` module).

## Psychologist manages the schedule

`/admin` is available only to IDs in `ADMIN_ID` (the `IsAdmin` filter on message and callback).

- **Working hours** — inserts rows in `availability`; multiple windows per day are supported.
- **Schedule** — windows + active bookings; a Telegram client's name links to their profile,
  VK/MAX clients are shown with display name and channel, and legacy web bookings show
  contact details and booking code.
- **Cancel** — `status = 'cancelled'`, the slot is released, and the client is notified
  via their channel.
- **Close the day** — removes windows and cancels every active booking, notifying
  each client via their own channel.

## Database schema

```sql
users(tg_id PK, name, created_at)

availability(id PK, date, start, end)            -- working windows, HH:MM

bookings(id PK, tg_id, date, time, status,       -- 'active' | 'cancelled'
         created_at,
         source, channel, channel_user_id,       -- booking channel: telegram|vk|max|web
         client_name, client_surname, phone, social, lang,
         ref, idem_key, consent_version, consent_at, pii_purged_at,
         meeting_* (Telemost state/creation/link), link_* (link delivery))

channel_users(channel, user_id PK, name)         -- VK/MAX clients
telegram_messages(id PK, booking_id, chat_id, message_id, kind)
outbound_messages(id PK, channel, user_id, booking_id, notice, text, sent_at, ...)
admin_events(id PK, booking_id, ...)             -- events for the psychologist outside Telegram

outbox(id PK, booking_id, chat_id, created_at, attempts,
       next_attempt_at, sent_at, last_error, UNIQUE(booking_id, chat_id))

rate_limit(bucket, window, hits, PK(bucket, window))

meta(key PK, value)                              -- rev, slot_minutes, days_ahead,
                                                 -- min_lead_minutes, hb_work, hb_telegram
```

Indexes and triggers:

- `idx_bookings_active_slot (date, time) WHERE status = 'active'` — primary invariant;
- `idx_bookings_ref`, `idx_bookings_idem` — unique booking code and idempotency key;
- `rev_*` triggers increment `meta.rev` when `availability` and `bookings` change.

### Migrations

`db._migrate()` is idempotent and additive: it adds missing columns
(`ALTER TABLE ... ADD COLUMN`, including channel and `meeting_*`/`link_*`) and new tables.
Existing data is not deleted, allowing bots to be upgraded safely on a live database.

## Concurrency

- Both writers use SQLite in WAL mode and `busy_timeout` (10 seconds in the bot, 8 seconds in PHP).
- The bot confirms a booking in a transaction that rechecks the slot; the unique index
  remains the last line of defense against races between channels.
- Reading availability does not block writes.

## Fault tolerance

| Failure | Behavior |
| --- | --- |
| Client channel unavailable | Booking is retained; notification and link wait in the retry queue |
| Bot crashed | Website calendar remains visible, but booking confirmation is unavailable; `health.php` shows `bot.ok = false` |
| Database unavailable | API returns `503`; calendar disables slot selection and displays an error |
| Two bot instances | The second exits: `bot.lock` is held with `flock` |
| Stale API response | Discarded by `rev` and request sequence number |

## Uploads and private chats

The Telegram routers accept only private chats. A new Telegram profile is written after consent. All three channels can carry a pending website selection in a consent button. Clearing a pending selection deletes its metadata key, including on profile erasure.

VK and MAX accept HTTPS media from the hosts listed in `bot/payment.py`. Redirects are disabled. A bounded reader checks the 10 MiB limit and image signature before processing. RapidOCR runs in a separate process with a timeout and pixel limits. Telegram uses native photo forwarding. On review, administrator copies are queued for deletion. Telegram delivery and deletion remain subject to platform restrictions.

## Responsibility boundaries

- The website **does not** cancel bookings: cancellations occur only in the bot,
  ensuring the psychologist knows about schedule changes.
- The website **does not** store unnecessary data: no analytics cookies without consent
  and no raw IP addresses.
- Legacy web bookings (`source = 'web'`) are not messaged by the bot: they have no
  client-confirmed channel, so the psychologist is shown contact details for manual follow-up.
- Legal texts and the consent version (`CONSENT_VERSION`) are synchronized in
  `app/bootstrap.php`, `tg_psy/bot/config.py`, and documents in `site/docs/`. If consent
  wording changes, the version must be incremented in both code locations and in the documents.

## Tests

`pytest` in `tg_psy/` covers the data layer and web integrations:

| File | What it tests |
| --- | --- |
| `test_db.py` | schema, migrations, users, windows, bookings, cancellations |
| `test_slots.py` | generating and filtering slots, past times |
| `test_web.py` | availability, atomic booking, idempotency, rate limit, `outbox`, retention |
| `test_admin_view.py` | admin schedule view |
| `test_channels.py` / `test_channel_flow.py` | VK/MAX booking engine and channel adapters |
| `test_scheduler.py` / `test_telemost.py` | meeting scheduler and Telemost client |
| `test_privacy.py` | personal data retention and erasure |
| `test_migrations.py` / `test_main.py` / `test_deep_link.py` | schema migrations, entry point, deep links |

The release checks compare PHP and Python against common slot fixtures and run
HTTP and Chromium tests on an isolated schedule. The handoff test uses the real
Telegram handlers and SQLite transactions with a simulated messaging transport.
See the [verification commands](../README.md#build-and-verify-a-release).
