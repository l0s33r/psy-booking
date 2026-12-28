# Linux server deployment

The existing deployment uses a Linux hosting account with cron, PHP and one Python worker. The host pulls `main`. GitHub Pages is not involved. Keep the deployment branch protected and require CI on pull requests before merging. The cron job does not wait for push CI.

## Layout and prerequisites

Use PHP 8.2 with PDO SQLite, Python 3.12 with venv and tzdata, Git, Bash, GNU tar, curl, flock and HTTPS. Set the web server document root to the contents of `site/`. Preserve `.htaccess` on Apache and allow the supplied directives. For nginx, configure PHP-FPM, disable directory listing and dotfile access, serve `index.html`, disable caching on API routes and enforce HTTPS.

The existing hosting layout puts `app/`, `tg_psy/` and `juliaturbasova.ru/` under a common private parent. Only the domain directory is public. The last directory receives `site/`. For another layout set `APP_DIR` in the PHP service to the absolute private app directory. PHP must be able to read its own configuration and access the database, SQLite journal directory and `app/data/`. Use a single restricted service account or equivalent group permissions. Never serve the database, code checkout, backups, Python environment or logs.

## Initial installation

Build and test a clean release as described in the root README. Copy the three packaged directories into the layout above. Keep the source checkout outside the document root. Starting in the private parent, run the following as the hosting account.

```sh
umask 077
python3.12 -m venv tg_psy/.venv
tg_psy/.venv/bin/python -m pip install -r tg_psy/requirements.txt
```

For optional VK/MAX receipt recognition, also install `tg_psy/requirements-ocr.txt` in this environment. Without it, manually review the forwarded image. Existing installations may retain OCR packages. Testing and browser dependencies belong only in development.

Create private `app/.env` and `tg_psy/.env` using the corresponding example files from the source repository as key references. Never overwrite existing live settings. Use restrictive permissions and supply real values through secure server configuration.

| Scope | Configuration |
| --- | --- |
| Both files | Set identical absolute `DB_PATH` ending in `tg_psy/bookings.db`, `SITE_TZ=Europe/Moscow`, `TELEGRAM_BOT_URL` pointing to the practice bot on t.me, and matching `ADMIN_ID` values. Multiple numeric IDs are comma-separated. |
| Worker only | Configure `BOT_TOKEN`, `PAYMENT_DETAILS` with transfer instructions and `TELEMOST_OAUTH_TOKEN` for automatic video meetings. Set `MIN_LEAD_MINUTES` to allow time for deposit review and meeting preparation, preferably 60 or more. |
| Optional channels | Mirror the public `VK_BOT_URL` and `MAX_BOT_URL` only for active channels. Set `VK_GROUP_TOKEN`, `VK_GROUP_ID` or `MAX_BOT_TOKEN` only in the worker. For MAX webhooks, mirror `MAX_WEBHOOK_URL`, a random `MAX_WEBHOOK_SECRET` and a private absolute `MAX_SPOOL_DIR` writable by PHP and readable by the worker. Use the HTTPS /api/max_webhook.php endpoint. |

Use the same Moscow time zone throughout. Calendar files include Europe/Moscow explicitly. Confirm the practice’s rates, payment instructions, English consent and privacy documents with the operator before rollout. The English legal text is a courtesy translation. Keep the controlling Russian originals available to clients.

```sh
chmod 600 app/.env tg_psy/.env
cd tg_psy
.venv/bin/python deploy/check_config.py
.venv/bin/python -m bot.main
```

The first start creates or migrates the database. Test `/admin` from an authorised account, publish an available window and check the site. Stop the foreground worker before enabling supervision.

## Automatic updates

Keep one cron entry running `bash "$LIVE_TG/deploy/pull_deploy.sh"` at the host’s existing interval. Set absolute `LIVE_TG`, `LIVE_APP`, `LIVE_SITE` and `HEALTH_URL` in the cron environment if overriding the script’s defaults. Use the strict HTTPS health URL ending in `/api/health.php?strict=1`. The default clone targets `main`. If using `REPO_DIR`, a separate updater must keep that clean checkout on the intended branch and revision. The deploy script does not pull an existing checkout.

The script locks the deployment, stages runtime files, checks an online database backup, installs worker dependencies, overlays the release and restarts the local worker. It records `.deploy_rev` only after health checks. The overlay preserves runtime files and may leave obsolete static assets behind. It is not an atomic directory swap. Keep a copy of the last known good release outside the web root.

For the first rollout, install the reviewed deploy and watchdog scripts together before the next cron run if the host still runs an older copy. Point the cron job at the live helper, not a stale standalone copy. Use `bash "$LIVE_TG/deploy/watchdog.sh"` every minute on this cron setup. The optional user systemd unit assumes `~/tg_psy` and replaces cron supervision. Do not combine it with the cron restart logic.

## Verification and recovery

- Check strict health, the public calendar, all active channels and the worker log. Verify consent, a test payment review, calendar delivery, meeting creation and cancellation with controlled accounts before accepting clients.
- Run `tg_psy/.venv/bin/python tg_psy/deploy/backup_db.py` daily from the private parent. The helper keeps daily online SQLite backups for 14 days in the private `psy-backups` directory and checks integrity. Protect that directory and periodically test a restore offline.
- On failure, pause cron and the watchdog. Keep the failed release logs and back up current data. Restore the previous code and compatible dependencies, restart one worker and repeat the checks. Do not restore an old database over newer appointments. Reconcile data offline first if a schema rollback is necessary. Revert the problematic change through a reviewed pull request before resuming deployment.
