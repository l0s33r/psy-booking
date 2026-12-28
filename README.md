# Julia Turbasova · Online counselling

An English booking site and shared appointment calendar for Julia Turbasova’s private practice. Adults can compare three session types, see live availability in Moscow time and take their selection into Telegram. VK and MAX use the same calendar through their own conversations.

![Desktop welcome page](docs/screenshots/home-desktop.jpg)

[Mobile welcome page](docs/screenshots/home-mobile.jpg) · [Desktop booking](docs/screenshots/booking-desktop.jpg) · [Mobile booking](docs/screenshots/booking-mobile.jpg)

## How a booking works

1. Choose an initial consultation (60 minutes, 1,000 ₽), regular session (60 minutes, 1,500 ₽) or extended session (80 minutes, 2,000 ₽). The site only lists times that fit the entire session.
2. Continue to Telegram and tap Start. The bot checks consent, shows the details and rechecks the time on confirmation. Selecting a time in the browser does not hold it.
3. Send a screenshot of the 50% deposit within 15 minutes. The reservation stays active during manual review. Approval triggers a confirmation and, in Telegram, a calendar attachment. Pay the balance after the meeting.
4. Use **My bookings** to reschedule or cancel. The scheduler sends reminders and creates Yandex Telemost links before appointments when configured.

## Local setup

Use Linux, Python 3.12 with venv and time zone data, PHP 8.2 CLI with PDO SQLite, Git, Bash and GNU tar. Node 24 checks JavaScript syntax. The site runs without a Node server or a frontend build step. On Debian, install the matching PHP CLI and SQLite extension packages. Run these commands from the checkout root.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r tg_psy/requirements-dev.txt
python -m playwright install --with-deps chromium
python tests/fixture.py .
```

If Chromium is already installed, set `export CHROMIUM=/usr/bin/chromium` and omit the Playwright browser installation. The fixture starts on `http://127.0.0.1:8765`. Set `PORT` to use another port. Stop with Ctrl+C. The fixture uses disposable SQLite data and test messenger links. It never starts a live bot. To try the full flow locally, use the release check below.

## Build and verify

```sh
bash scripts/lint.sh
(cd tg_psy && python -m pytest -q)
bash scripts/build.sh dist
bash scripts/check.sh dist
```

Choose a fresh output directory for each build. The build packages tracked runtime paths from the working tree, so stage new files first. Only `dist/site/` belongs in the document root. The two private siblings are `dist/app/` and `dist/tg_psy/`. Keep secrets, the virtual environment and runtime data outside the artifact.

The release check compares seven slot fixtures across PHP and Python, starts the packaged PHP service, checks HTTP responses and browser behaviour, then passes a real browser selection through the packaged Telegram handlers. It uses SQLite and simulates messenger transport for consent, deposit review, calendar delivery, rescheduling and cancellation. No production credentials are needed. A 503 on the strict health check is expected with no running bot.

## CI and deployment

GitHub Actions checks pull requests targeting `main` and pushes to `main`. The three jobs cover bot tests, lint and the packaged booking flow. Dependabot checks pip and Actions weekly. Open a pull request from a feature branch for hosted CI. **Merging into main makes the revision eligible for automatic server deployment.** Server cron pulls the repository independently of Actions.

Use the [deployment guide](docs/DEPLOY.md) for private configuration, initial setup, cron, verification and rollback. See [architecture](docs/ARCHITECTURE.md) for concurrency and data handling and the [bot guide](tg_psy/README.md) for operations.

## Licensing

The [MIT licence](LICENSE) covers the code. Practice copy, photographs and branding remain the property of their rights holders. The self-hosted Latin variable fonts are DM Sans and Fraunces from Fontsource, with their OFL licences in [site/fonts](site/fonts).
