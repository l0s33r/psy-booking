# Julia Turbasova · Consultation booking

**Consultation booking system for a private practice** · [los33r](https://github.com/l0s33r)

[Website](https://juliaturbasova.ru) · [Telegram bot](https://t.me/juliaturbasovabot) · [Architecture](docs/ARCHITECTURE.md) · [Tests](tg_psy/tests) · [CI](https://github.com/l0s33r/psy-booking/actions/workflows/ci.yml)

I developed a responsive website and bots for Telegram, VK, and MAX. The psychologist sets available working hours in Telegram; the client switches from the website to Telegram with their chosen time. In VK and MAX, clients can book directly in a bot conversation. All four interfaces share a single schedule.

![Homepage displaying the next available appointment and a booking link](docs/screenshots/home-desktop.jpg)

## Preventing double bookings

What happens when two people select 10:00 in different bots? Both clients' calendars may show that time as available. On confirmation, the bot rechecks availability and a **unique SQLite index** permits only one active booking per date and time. Once a booking is canceled, that slot can be booked again.

![Desktop calendar. The client selected 10:00 and 11:00 is already booked](docs/screenshots/booking-desktop.jpg)

## System overview

| Layer | Technologies | Responsibility |
| --- | --- | --- |
| [Website](site/js/booking.js) | HTML, CSS, JavaScript | Calendar, time selection, RU / EN language switch |
| [HTTP API](site/api) | PHP, PDO | Availability, bot links, diagnostics, MAX event ingestion |
| [Bots](tg_psy/bot) | Python, aiogram 3, VK Long Poll, MAX webhook | Conversations, bookings, payment, and schedule management |
| [Storage](tg_psy/bot/db.py) | SQLite, WAL | Working intervals, bookings, payment statuses, and notification queue |

The website and bots run on the same server. PHP reads the schedule from the shared database, while Python manages bookings. This enables deployment on ordinary web hosting without a separate database server. The trade-off is that both processes need access to a single local SQLite file.

## Engineering decisions

### Handling slow network connections in the calendar

API requests may complete out of order. In [booking.js](site/js/booking.js) I check both the request sequence number and the schedule revision `rev`. A late response cannot restore an already booked slot to the calendar. If availability has not been refreshed recently, the interface disables time selection.

### Sharing one flow between different bots

VK receives events through Long Poll. For MAX, the [PHP handler](site/api/max_webhook.php) verifies the secret and stores the event in a private directory for Python to retrieve. Both channels pass events to the [shared conversation module](tg_psy/bot/channel_flow.py). Time selection and booking confirmation rules can therefore be changed in one place.

### From reservation to consultation

[View session options and booking steps](docs/screenshots/pricing-desktop.jpg)

A client can hold one upcoming appointment per messenger account. The bot allows three reservations or moves in a rolling hour, including cancelled attempts. It checks the full 60 or 80 minutes against the schedule in a single SQLite write transaction.

| Session | Duration | Full price | Deposit |
| --- | ---: | ---: | ---: |
| Initial consultation | 60 min | ₽1,000 | ₽500 |
| Regular session | 60 min | ₽1,500 | ₽750 |
| Extended session | 80 min | ₽2,000 | ₽1,000 |

The client has 15 minutes to transfer 50% and send a screenshot. The slot stays reserved during review. **The administrator must verify the incoming transfer in the bank** before approving the exact submission in Telegram. The [payment module](tg_psy/bot/payment.py) uses optional amount recognition for VK and MAX. The bank transfer and tax receipt are manual.

In Telegram, use `/book` to choose a time and `/bookings` to check the status, retrieve the private calendar file, reschedule or cancel. The [scheduler](tg_psy/bot/scheduler.py) queues a reminder about a day ahead and creates a Telemost meeting 15 minutes before the appointment. An ambiguous API timeout goes to the psychologist for review to avoid duplicate meetings. After the consultation, the client transfers the balance and sends a second screenshot.

See the [server configuration](docs/DEPLOY.md#bot) for transfer instructions, Telemost access and the one-time Telegram [daisy avatar](tg_psy/bot/avatar.jpg) and menu update.

## Mobile interface

The next available time is visible immediately on the homepage. On the mobile calendar, the time options appear below the selected date.

<p align="center">
  <img src="docs/screenshots/home-mobile.jpg" width="36%" alt="Mobile homepage showing the next available consultation">
  &nbsp;&nbsp;
  <img src="docs/screenshots/booking-mobile.jpg" width="36%" alt="Selecting a time on mobile and opening Telegram">
</p>

## Local development

Use a Linux shell, Git, GNU tar, Python 3.12, PHP 8.2 with PDO SQLite, and Node.js 24 for static page generation and syntax checks. The site runs directly from HTML, CSS and JavaScript. Run these commands from the repository root.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r tg_psy/requirements-dev.txt
python -m playwright install --with-deps chromium
python tests/fixture.py .
```

Open [the English site](http://127.0.0.1:8765/en/) or [the Russian site](http://127.0.0.1:8765/?lang=ru). The fixture creates an isolated temporary schedule and uses test links. Stop it with Ctrl+C before running the checks, or set `PORT` to use a different port. If Chromium is already installed, export `CHROMIUM` with its executable path instead of installing a browser.

## Edit the bilingual site

Edit [the landing page template](scripts/home.html), [English copy](scripts/en.json) and [short guides](scripts/guides.json). Run `node scripts/pages.mjs` from the repository root and include the generated HTML and sitemap in the same change. The generator uses only Node's standard library. The server serves the checked-in output directly. Lint fails if it differs from the source. Dynamic calendar messages live in `site/js/i18n.js`.

The [Russian](https://juliaturbasova.ru/) and [English](https://juliaturbasova.ru/en/) homepages link to separate guides on anxiety, relationships and burnout. Each pair has canonical and reciprocal language links. The reading hub and first-session information pages provide crawlable paths to the existing articles, education, and booking information without adding new clinical claims. See [search visibility and privacy-safe reporting](docs/DISCOVERY.md). The four bilingual legal documents retain their original URLs under `site/docs/`. The Telegram command `/documents` opens the document library and education links. The Telegram booking conversation is in Russian.

### Sharing a card

Visitors can [choose a card](https://juliaturbasova.ru/#share) or use `/share` in Telegram. The bot sends a standalone photo to forward. Compatible browsers share the JPEG directly. A download and a public [card page with a short exercise](https://juliaturbasova.ru/cards/rest.html) are also available. Older gift links still work. Links carry no sender or booking identifiers.

After editing `scripts/cards.json`, run `node scripts/pages.mjs` and `python scripts/render_cards.py` with Playwright Chromium installed. Commit the generated HTML and JPEG files together. The release builder includes the images in the bot package.

![A shared support card](docs/screenshots/site-desktop.jpg)

## Telegram reading section

The homepage links to Julia’s channel at `#channel`. The existing bot process needs outbound HTTPS access to `https://t.me/s/berezhny_dialog`. It reads the public preview on startup and every 30 minutes. No channel administrator rights or additional credentials are required.

Check `GET /api/channel.php` after startup. A populated feed contains up to three recent posts, including posts without captions. An empty list means no fresh snapshot is available. Check the worker logs for `Public channel refresh failed` and verify that the public preview still contains readable posts. The subscription link works independently.

Allow HTTPS to the numbered Telegram CDN hosts under `cdn-telegram.org`, `telegram-cdn.org` and `telesco.pe`. For equivalent Telegram file URLs the worker tries the numbered `cdn-telegram.org` host first, then the matching `telesco.pe` host. The worker writes media to `channel-media/` next to the private database. PHP needs read access. Allow 160 MiB of disk space for the previous and incoming snapshots combined. The site can only play files exposed in the public preview and supported by the visitor’s browser. If a download fails, check for `Attachment unavailable` in the logs. If both CDN requests fail due to network errors, the browser retries the public media directly. Keep the server’s image and media CSP in sync with `site/.htaccess` and send `Referrer-Policy: no-referrer`. The original post remains linked.

## Build and verify a release

```bash
bash scripts/lint.sh
(cd tg_psy && python -m pytest -q)
bash scripts/build.sh dist
bash scripts/check.sh dist
```

For the same cross-browser check as CI, install the other two engines with `python -m playwright install --with-deps firefox webkit` and run `BROWSERS=chromium,firefox,webkit bash scripts/check.sh dist`. The full Telegram handoff runs in Chromium. All three engines cover public documents, sharing, consent controls and language changes.

Choose a new output directory for each build. The builder copies the current contents of tracked runtime files into `site/`, `app/` and `tg_psy/`. Add new source files to Git before building. The checks run the PHP API and Chromium against the packaged application and a fresh database. They follow a selection through consent, booking, payment approval, calendar invitation, rescheduling, reminder delivery, meeting creation and cancellation. Telegram and Telemost transports are mocked.

## Production and updates

Follow the [server guide](docs/DEPLOY.md) to configure private environment files, a shared database, the bot virtual environment and HTTPS. Serve only `site/`. Run `python -m pip install -r tg_psy/requirements.txt` in the production virtual environment. The website needs no Node.js process.

GitHub Actions runs lint, bot tests and release checks on pull requests and pushes to `main`. Dependabot checks Python packages and GitHub Actions weekly. The hosting server pulls `main` independently of CI, so complete the checks before pushing. The [deployment script](tg_psy/deploy/pull_deploy.sh) backs up SQLite, installs the release, restarts the worker and verifies its heartbeat. Check `/api/health.php?strict=1` after each release.

## Validating correctness

The most important contract between the website and bots is a consistent answer to the question "Which hours are available?" PHP and Python calculate times independently. In CI, both implementations receive the [same inputs](tests/fixtures/slots_cases.json) and a [test](tests/check_slots_contract.py) compares their results.

- **[Python tests](tg_psy/tests)** cover migrations, booking conflicts, payments, cancellations, and notification delivery, among other things.
- **[7 slot-calculation scenarios](tests/slots_contract.php)** cover overlapping time intervals, non-standard consultation durations, and constraints for the current day.
- **[HTTP checks](tests/php_smoke.py)** send requests to the site using a test database. In that database, 10:00 is available and 11:00 is booked, just as shown in the screenshots above.

[CI workflow](.github/workflows/ci.yml) · [Database schema and data flows](docs/ARCHITECTURE.md) · [Deployment](docs/DEPLOY.md) · [Changelog](CHANGELOG.md)

---

The code is released under the [MIT license](LICENSE). Website text, photographs, and branding materials belong to the copyright holder and are not covered by the code license.

[Manrope](site/fonts/manrope-LICENSE.txt) and [Shantell Sans](site/fonts/shantell-LICENSE.txt) are served locally under the SIL Open Font License.
