# Booking worker

Run one Python process for the practice. It serves Telegram through aiogram, optionally handles VK and MAX, schedules reminders and meetings, and maintains SQLite. Follow the [server guide](../docs/DEPLOY.md) to configure the service. For local tests see the [root README](../README.md).

## Client actions

- Open the website link or send `/start`. Choose **Book a session** and accept the consent request to continue.
- Send a payment screenshot as a photo in the same conversation. Wait for review before sending another.
- Open **My bookings** for meeting links, cancellations and rescheduling.
- Use `/help`, `/privacy` or `/delete_me` in Telegram. Confirming deletion cancels active appointments.

## Administrator actions

Send `/admin` from a Telegram account listed in `ADMIN_ID`. Choose **Working hours**, pick a date and publish the whole day or a range such as `10:00-13:00`. Add another range for an afternoon shift. Check **Schedule** before closing a day, which cancels active appointments. Review payment screenshots against the bank record and mark receipts as issued only after creating them.

Use `/meeting` for meeting status and recovery commands. Check Yandex Telemost before resolving an uncertain creation result. Use `/erase` alone to see accepted identifier formats. Deletion is irreversible. Verify the client and scope before executing it.

## Development

From this directory with the development environment activated, run `python -m pytest -q`. The tests use temporary databases. For a real worker, set up private configuration first and run `python -m bot.main` here. Never run a second poller against the production token.
