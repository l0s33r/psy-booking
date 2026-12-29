# Deployment

Instructions for standard Linux hosting with PHP and Python (either VPS or shared
hosting with SSH). Example path: `/var/www/psychologist_site`; substitute your own directory.

## 1. Requirements

- PHP 8.2+ with `pdo_sqlite`, `mbstring`, `json`;
- Python 3.11+, `python3-venv`, `pip`;
- SQLite 3;
- Apache with `mod_headers`, `mod_expires` (or nginx);
- HTTPS certificate (Let's Encrypt);
- outbound access to `api.telegram.org` for the bot.

## 2. Directory layout

```
/var/www/psychologist_site/
├── site/          ← DocumentRoot, accessible from the browser
├── app/           ← outside the web root: bootstrap.php, .env, data/
└── tg_psy/        ← outside the web root: bot, .venv, bookings.db
```

Critical: `app/` and `tg_psy/` **must not** be accessible over HTTP. If the hosting
provider allows only one directory, alternatives are to place the private directories
alongside `public_html` (as above) or deny access to them at the web server level.

`site/api/_boot.php` searches for `bootstrap.php` in `APP_DIR`, then in `../../app`,
`../../../app`, and `../../../../app` relative to `site/api/`. For a non-standard layout,
set the `APP_DIR` environment variable in the web server configuration.

## 3. Installation

```bash
sudo mkdir -p /var/www/psychologist_site
sudo chown -R "$USER":www-data /var/www/psychologist_site
git clone https://github.com/l0s33r/psy-booking.git /var/www/psychologist_site
cd /var/www/psychologist_site
```

### Configuration

```bash
cp app/.env.example app/.env
cp tg_psy/.env.example tg_psy/.env
chmod 600 app/.env tg_psy/.env
```

Fill in:

- `ADMIN_ID` — psychologist's Telegram ID (in both files; multiple comma-separated IDs allowed);
- `BOT_TOKEN` — token from @BotFather (`tg_psy/.env`);
- `DB_PATH` — the same absolute path in both files: `/var/www/psychologist_site/tg_psy/bookings.db`;
- `IP_HASH_SECRET` — `openssl rand -hex 32`.

### Bot

Set these values in the private `tg_psy/.env` on the host. Keep all credentials and transfer details outside the web root and Git.

- `PAYMENT_DETAILS` contains the transfer instructions shown to clients. Use only recipient details intended for clients. `PAYMENT_RECIPIENT_NAME` optionally identifies the recipient. If instructions are missing, the bot directs clients to Julia before they reserve.
- `TELEMOST_OAUTH_TOKEN` enables automatic meetings. Without it the scheduler alerts the administrator to arrange a link manually. Keep `MEETING_LEAD_MINUTES=15` for the published policy. The minimum booking lead is 30 minutes even when an older environment specifies a smaller value.
- Use aiogram 3.34 or later within version 3. On startup the worker verifies the bot username against `juliaturbasovabot` before setting its Russian and English display names, descriptions, default commands and [daisy avatar](../tg_psy/bot/avatar.jpg). Its username and public links stay unchanged. Look for `Telegram profile updated (daisy-2)` in the private worker log. Failures are retried twice independently of polling. A successful revision runs once per database and bot. Bump `REVISION` in `bot/profile.py` when intentionally publishing another profile.
- Check the recipient, amounts and deadlines from a private chat. Send a screenshot as a photo. Verify each credit against the bank statement, including the transaction date and amount, before pressing the payment approval button. Never approve from a screenshot alone. A rejected proof can be replaced while the original hold remains valid. Handle late transfers directly with the client before requesting any other payment.

```bash
cd /var/www/psychologist_site/tg_psy
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt   # includes RapidOCR for payment screenshot verification
.venv/bin/python -m bot.main   # first run creates bookings.db and the schema
```

Check that the database was created and the bot responds to `/start`. Stop the process
(`Ctrl+C`) before configuring the service.

### Permissions

```bash
sudo chown -R www-data:www-data /var/www/psychologist_site/tg_psy/{.venv,bookings.db*}
sudo chgrp www-data /var/www/psychologist_site/tg_psy{,/.env}
sudo chmod 640 /var/www/psychologist_site/tg_psy/.env
sudo chmod 2770 /var/www/psychologist_site/tg_psy
sudo chmod 640 /var/www/psychologist_site/tg_psy/bookings.db
```

The web server user (`www-data`/`apache`/`nginx`) must be able to write to the
database directory — SQLite creates `-wal` and `-shm` files alongside the database.
Write access to `app/data/` is also required for logs:

```bash
sudo chown -R www-data:www-data /var/www/psychologist_site/app/data
sudo chown www-data:www-data /var/www/psychologist_site/app/.env
```

## 4. Web server

### Apache

```apache
<VirtualHost *:443>
    ServerName juliaturbasova.ru
    ServerAlias www.juliaturbasova.ru
    DocumentRoot /var/www/psychologist_site/site

    <Directory /var/www/psychologist_site/site>
        AllowOverride All
        Require all granted
    </Directory>

    # Also deny private directories at the virtual host level as a precaution
    <DirectoryMatch "/var/www/psychologist_site/(app|tg_psy)">
        Require all denied
    </DirectoryMatch>

    SSLEngine on
    SSLCertificateFile      /etc/letsencrypt/live/juliaturbasova.ru/fullchain.pem
    SSLCertificateKeyFile   /etc/letsencrypt/live/juliaturbasova.ru/privkey.pem

    ErrorLog  ${APACHE_LOG_DIR}/psychologist_error.log
    CustomLog ${APACHE_LOG_DIR}/psychologist_access.log combined
</VirtualHost>
```

`site/.htaccess` already configures security headers, static asset caching, disabling
directory indexing, and denial of access to `.env`, `*.db`, `*.log`, `*.py`, `*.sh`.

### nginx + php-fpm

```nginx
server {
    listen 443 ssl http2;
    server_name juliaturbasova.ru www.juliaturbasova.ru;
    root /var/www/psychologist_site/site;
    index index.html;

    ssl_certificate     /etc/letsencrypt/live/juliaturbasova.ru/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/juliaturbasova.ru/privkey.pem;

    # Same rules as in .htaccess
    location ~ /\. { deny all; }
    location ~* \.(sqlite|db|env|log|sql|py|sh|md|bak)$ { deny all; }

    location ~ \.php$ {
        include snippets/fastcgi-php.conf;
        fastcgi_pass unix:/run/php/php8.2-fpm.sock;
        add_header Cache-Control "no-store" always;
    }

    location / {
        try_files $uri $uri/ =404;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "no-referrer" always;
        add_header X-Frame-Options "DENY" always;
        add_header Content-Security-Policy "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'none'; script-src 'self' https://mc.yandex.ru https://mc.yandex.com; style-src 'self' 'unsafe-inline'; media-src 'self' https://*.cdn-telegram.org/file/ https://*.telesco.pe/file/; img-src 'self' https://*.cdn-telegram.org/file/ https://*.telesco.pe/file/ data: https://mc.yandex.ru https://mc.yandex.com; connect-src 'self' https://mc.yandex.ru https://mc.yandex.com; frame-src https://mc.yandex.ru https://mc.yandex.com" always;
    }

    location ~* \.(webp|jpg|jpeg|png|svg|css|js)$ {
        expires 7d;
        add_header Cache-Control "public";
    }
}
```

## 5. Automatic bot startup

### systemd (recommended)

The unit uses `www-data` and the installation path above. Adjust `User`,
`WorkingDirectory` and `ExecStart` if your installation differs.

```bash
cd /var/www/psychologist_site
```

```bash
sudo cp tg_psy/deploy/julia-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now julia-bot
sudo systemctl status julia-bot
journalctl -u julia-bot -f
```

`WorkingDirectory` is mandatory: `python-dotenv` searches for `.env` in the current directory.

### cron + watchdog (without systemd)

```bash
chmod +x /var/www/psychologist_site/tg_psy/deploy/watchdog.sh
```

```cron
* * * * * /var/www/psychologist_site/tg_psy/deploy/watchdog.sh
```

The script starts the bot if it is not running and restarts it if the heartbeat
(`meta.hb_work`) is more than 180 seconds old. Logs: `tg_psy/bot.stdout`, `tg_psy/watchdog.log`.

## 6. Post-installation verification

```bash
curl -s https://juliaturbasova.ru/api/health.php | python3 -m json.tool
curl -s "https://juliaturbasova.ru/api/health.php?strict=1" -o /dev/null -w '%{http_code}\n'
curl -s https://juliaturbasova.ru/api/availability.php | head -c 300
```

Expected: `db: true`, `bot.ok: true`, `outbox.pending: 0`, and status code `200` in strict mode.

Uptime monitoring can use `?strict=1`: it returns `503` if the bot has not refreshed its
heartbeat for more than 120 seconds or Telegram has been unavailable for over five minutes.

### Search and sharing after release

1. Fetch `/robots.txt`, `/sitemap.xml`, both homepages and a guide in each language over HTTPS. Verify a 200 response on the canonical host. Preserve the `/en/` directory and avoid rewriting missing pages to the homepage.
2. Submit `https://juliaturbasova.ru/sitemap.xml` in the verified properties in Google Search Console and Yandex Webmaster. Use URL inspection to check the chosen canonical and the rendered Russian and English pages. Review indexing errors and queries after crawling.
3. To measure opted-in referrals, configure JavaScript event goals named `card_open` and `card_booking_click` in the practice's Metrica counter. Do not include appointment or profile data in custom events.
4. Check link cards and the `/documents` and `/share` bot commands from a private chat. Confirm the host sends the CSP and framing headers. If the host has an additional caching layer, invalidate HTML and the two Open Graph images.

## 7. Backups

A live SQLite database in WAL mode cannot be copied with standard `cp`. Use
an online backup:

```bash
sqlite3 /var/www/psychologist_site/tg_psy/bookings.db \
  ".backup '/var/backups/psy/bookings-$(date +%F).db'"
```

Example cron job (daily at 03:00, 14-day retention):

```cron
0 3 * * * sqlite3 /var/www/psychologist_site/tg_psy/bookings.db ".backup '/var/backups/psy/bookings-$(date +\%F).db'" && find /var/backups/psy -name 'bookings-*.db' -mtime +14 -delete
```

Also copy `app/.env` and `tg_psy/.env` to a protected location.

### Automatic backup and log rotation (`tg_psy/deploy/backup_db.py`)

`backup_db.py` makes a daily online database backup through the SQLite backup API in
`<account root>/psy-backups/bookings-YYYY-MM-DD.db`, checks integrity
(`PRAGMA integrity_check`), removes backups older than 14 days, and rotates
`tg_psy/bot.stdout` (copy-truncate — watchdog keeps the file open) and
`tg_psy/cron.log` once greater than 20 MB, retaining `.1/.2/.3` copies.
The script prints a short summary and exits with code 1 on failure.

```cron
30 3 * * * cd ~/www/tg_psy && .venv/bin/python deploy/backup_db.py >> ~/psy-backups/backup.log 2>&1
```

## 8. Updating

### Existing reg.ru installation

The server runs `tg_psy/deploy/pull_deploy.sh` from cron. The default source
is GitHub `main`. The server can pick up a push before GitHub Actions finishes.
Use one deploy job and one watchdog, both under the hosting account. This mode
owns the worker lifecycle and must run separately from systemd. It requires
Bash, Git, GNU tar, curl, Linux flock and a working `tg_psy/.venv`.

```cron
*/5 * * * * cd ~/www/tg_psy && bash deploy/pull_deploy.sh >> cron.log 2>&1
* * * * * cd ~/www/tg_psy && sh deploy/watchdog.sh
```

Use the existing jobs if already configured. For another installation, set
`LIVE_SITE`, `LIVE_APP`, `LIVE_TG` and `HEALTH_URL` to its paths and endpoint.
Both processes must use `$LIVE_TG/bookings.db`. Leave `REPO_DIR` unset for a fresh
clone. If set, it must point to a clean checkout already updated by the operator.

The script stages the runtime files, verifies a backup of an existing database,
installs dependencies, overlays the three directories and restarts the worker.
Private configuration, logs and the database stay in place. A successful health
check records the revision in `tg_psy/.deploy_rev`. Inspect `cron.log` and
`bot.stdout` after a failure. Files may already have changed. Revert the faulty
commit on `main` and verify the next deployment. Review schema compatibility
before restoring any database backup to avoid losing newer bookings.

### Standalone VPS with systemd

```bash
cd /var/www/psychologist_site
git pull --ff-only
sudo -u www-data tg_psy/.venv/bin/pip install -r tg_psy/requirements.txt
sudo systemctl restart julia-bot
```

The schema migrates automatically when the bot starts (only column and index additions).
After updating, check `/api/health.php`. If consent wording changes, increment
`CONSENT_VERSION` in `app/bootstrap.php`, `tg_psy/bot/config.py`, and documents in
`site/docs/`.

Rollback: `git checkout <previous-tag-or-commit>` and restart again.

## 9. Troubleshooting

| Symptom | Cause and resolution |
| --- | --- |
| API returns `{"error":"misconfigured"}` | `bootstrap.php` was not found: check directory layout or set `APP_DIR` |
| `availability_error PDOException` in `app/data/app.log` | Missing permissions for the directory containing `bookings.db` or incorrect `DB_PATH` |
| `503 unavailable` during booking | Database locked/unavailable; check logs and permissions |
| `nohup: ... Permission denied` in `bot.stdout` | Another user created `.venv`; recreate it under the intended user |
| Bot silent, `bot.ok=false` | Process not started or crashed: check `systemctl status` / `watchdog.log` |
| `TelegramConflictError` / 409 | Two instances are running: stop the extra instance, `bot.lock` allows only one |
| Website bookings exist, notifications missing | `outbox.pending > 0`: check bot connectivity to Telegram and `last_error` |
| Website has no slots | No working windows in `/admin`, or `min_lead_minutes` excludes today's remaining hours |

Logs: `journalctl -u julia-bot`, `tg_psy/bot.stdout`, `tg_psy/watchdog.log`,
`app/data/app.log` (no personal data).

## 10. Security checklist

- [ ] `app/.env` and `tg_psy/.env` have `600` permissions and are outside the web root;
- [ ] `bookings.db`, `*.db-wal`, `*.db-shm` are inaccessible over HTTP;
- [ ] HTTPS and redirection from HTTP are enabled;
- [ ] `IP_HASH_SECRET` has been replaced with a random value;
- [ ] `ADMIN_ID` contains only real psychologist IDs;
- [ ] database backups are configured and restoration is verified;
- [ ] `?strict=1` is included in monitoring;
- [ ] after a bot token change, `BOT_TOKEN` is updated and the bot restarted.
