# Booking architecture

## Public site

The browser loads semantic HTML, local fonts, CSS, SVG artwork, WebP portraits and one deferred JavaScript file. It requests availability and public messenger links in parallel. A two-minute expiry clears stale choices. Manual refresh, reconnection and returning to an older tab can reload data. There is no recurring browser timer fetching the calendar, third-party analytics or client storage.

| Route | Responsibility |
| --- | --- |
| GET /api/availability.php | Read working windows and active bookings in one SQLite snapshot. Return a revision, server time, time zone, daily starts and extended-session eligibility. |
| GET /api/links.php | Return configured public HTTPS messenger URLs. |
| GET /api/health.php | Report database access, queue depth and heartbeats without personal details. Add `?strict=1` to check the worker, Telegram, scheduler and failed MAX spool entries. |
| POST /api/max_webhook.php | Verify the shared header secret and queue bounded JSON updates outside the document root. |
| /api/book.php | Return 410 for retired browser submissions. Earlier website bookings still have retention and notification support. |

The Telegram link contains `book_YYYYMMDD_HHMM_format`. Supported formats are `diag`, `regular` and `extended`. The link carries no user identity or proof of consent. The handler validates the selection, identifies the sender from Telegram and asks for consent before creating the booking. VK and MAX share the conversation logic in `channel_flow.py`.

## One calendar

A single worker initialises SQLite and publishes its slot interval, horizon and lead time to the meta table. Both runtimes use Moscow wall time. The public grid uses a 60-minute step. Extended sessions occupy 80 minutes. Working windows may overlap, so starts are deduplicated. Adjacent intervals can touch at an endpoint. An appointment cannot cross a working window boundary or overlap another active booking.

The write path in `bot/db.py` starts an immediate transaction, expires overdue holds and checks availability again. A partial unique index protects identical active starts. Interval checks under the write lock also protect overlapping starts. A move cancels and replaces in a single transaction. Failure rolls back the cancellation. Payment review follows the replacement chain.

## Confirmation and delivery

A new hold awaits the deposit. Submitting proof pauses expiry while an administrator reviews it. Rejection can release an expired hold. Approval leaves the balance due until the final payment is verified. Optional OCR helps read screenshots on VK and MAX. A person makes the payment decision. No card processing runs on this server.

The scheduler handles reminders, waiting lists and meeting links. If meeting creation may have succeeded despite a timeout, the operator checks Telemost before retrying to avoid duplicate meetings. Outbound queues and Telegram notification records support retries and cleanup.

## Data boundaries

Only the site directory is public. The bot owns schema migration and booking writes. PHP needs access to the same SQLite file and its journal files. Keep the MAX spool, database, backups and logs private. Bot retention defaults to 30 days. Telegram may prevent removal of older messages. The operator must also manage provider-side copies, payment screenshots, receipts and backups. See the public [privacy policy](../site/docs/privacy.html) and [consent text](../site/docs/consent.html).
