# Psy Booking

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

### Keeping a human in control

The [payment module](tg_psy/bot/payment.py) uses RapidOCR to check the amount on a screenshot. The administrator sees the original image and manually confirms the prepayment. Clients can complete a booking even if recognition is unavailable.

The [scheduler](tg_psy/bot/scheduler.py) sends a reminder one day before the appointment and creates a Yandex Telemost meeting 15 minutes before the consultation. In the event of a timeout, it is unknown whether the service successfully created the meeting. To prevent duplicates, the scheduler notifies the psychologist and leaves the decision to retry the meeting creation to them.

## Mobile interface

The next available time is visible immediately on the homepage. On the mobile calendar, the time options appear below the selected date.

<p align="center">
  <img src="docs/screenshots/home-mobile.jpg" width="36%" alt="Mobile homepage showing the next available consultation">
  &nbsp;&nbsp;
  <img src="docs/screenshots/booking-mobile.jpg" width="36%" alt="Selecting a time on mobile and opening Telegram">
</p>

## Validating correctness

The most important contract between the website and bots is a consistent answer to the question "Which hours are available?" PHP and Python calculate times independently. In CI, both implementations receive the [same inputs](tests/fixtures/slots_cases.json) and a [test](tests/check_slots_contract.py) compares their results.

- **[Python tests](tg_psy/tests)** cover migrations, booking conflicts, payments, cancellations, and notification delivery, among other things.
- **[7 slot-calculation scenarios](tests/slots_contract.php)** cover overlapping time intervals, non-standard consultation durations, and constraints for the current day.
- **[HTTP checks](tests/php_smoke.py)** send requests to the site using a test database. In that database, 10:00 is available and 11:00 is booked, just as shown in the screenshots above.

[CI workflow](.github/workflows/ci.yml) · [Database schema and data flows](docs/ARCHITECTURE.md) · [Deployment](docs/DEPLOY.md) · [Changelog](CHANGELOG.md)

---

The code is released under the [MIT license](LICENSE). Website text, photographs, and branding materials belong to the copyright holder and are not covered by the code license.
