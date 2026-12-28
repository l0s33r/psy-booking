#!/bin/sh
# For hosting WITHOUT systemd. cron:  * * * * * /path/tg_psy/deploy/watchdog.sh
# Starts the bot if it is not running; restarts it if it is alive but its background loop stopped (heartbeat > 180 s old).
APP="$(cd "$(dirname "$0")/.." && pwd)"; cd "$APP" || exit 1
PY="${PYTHON:-$APP/.venv/bin/python}"; DB="${DB_PATH:-$APP/bookings.db}"; LOG="$APP/watchdog.log"
exec 9>"$APP/.deploy.lock" || exit 1
flock -n 9 || exit 0
start() { nohup "$PY" -m bot.main >>"$APP/bot.stdout" 2>&1 9>&- & echo "$(date -Is) $1" >>"$LOG"; }
lock="$(dirname "$DB")/bot.lock"
if flock -n "$lock" true 2>/dev/null; then start "bot was not running: started"; exit 0; fi
age=$("$PY" - "$DB" <<'PYEOF'
import sqlite3, sys, time
try:
    r = sqlite3.connect(sys.argv[1], timeout=5).execute("SELECT value FROM meta WHERE key='hb_work'").fetchone()
    print(int(time.time()) - int(r[0]) if r else 9999)
except Exception:
    print(9999)
PYEOF
)
if [ "$age" -gt 180 ]; then
  pid=$(cat "$lock") || exit 1
  case "$pid" in ''|0*|*[!0-9]*) exit 1 ;; esac
  [ "/proc/$pid/cwd" -ef "$APP" ] || exit 1
  kill -TERM "$pid" || exit 1
  if ! flock -w 20 "$lock" true; then
    [ "$(cat "$lock")" = "$pid" ] && [ "/proc/$pid/cwd" -ef "$APP" ] || exit 1
    kill -KILL "$pid" || exit 1
    flock -w 5 "$lock" true || exit 1
  fi
  start "heartbeat ${age}s old: restarted"
fi
