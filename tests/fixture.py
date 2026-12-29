"""Start an isolated PHP site with synthetic bookings, optionally run the release checks."""
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path(sys.argv[1]).resolve()
sys.dont_write_bytecode = True
sys.path.insert(0, str(BUILD / "tg_psy"))
os.environ.update(PYTHON_DOTENV_DISABLED="1", SITE_TZ="Europe/Moscow", MIN_LEAD_MINUTES="30")
from bot import config, db


def seed(path):
    db.init_db(path)
    for key, value in {"slot_minutes": 60, "days_ahead": 14, "min_lead_minutes": config.MIN_LEAD_MINUTES}.items():
        db.set_meta(path, key, value)
    folder = Path(path).parent / "channel-media"
    folder.mkdir()
    files = {12: ("photo", "a"*64 + ".webp"), 11: ("voice", "b"*64 + ".mp3"), 10: ("round", "c"*64 + ".mp4")}
    shutil.copyfile(BUILD / "site/images/julia-1-420.webp", folder / files[12][1])
    db.set_meta(path, "public_channel_v1", json.dumps({
        "updated": int(time.time()),
        "posts": [{"id": str(i), "date": "2026-03-01T10:00:00+00:00",
                   "incomplete": i == 12,
                   "media": ([{"kind": "photo", "remote": "https://cdn4.telesco.pe/file/test.jpg"},
                              {"kind": "photo", "remote": "https://cdn4.telesco.pe.evil/file/test.jpg"}]
                             if i == 12 else []) + [{"kind": files[i][0], "file": files[i][1]}],
                   "text": "" if i != 12 else "Как понять, что пора отдохнуть?\n\n" + "Время для себя. " * 80 + "<script>"} for i in (12, 11, 10)]
    }))
    for offset in (1, 2, 4, 5, 6, 8):
        day = (config.now_local().date() + timedelta(days=offset)).isoformat()
        db.add_availability(path, day, "10:00", "12:00" if offset == 1 else "15:00")
        if offset == 1:
            assert db.create_channel_booking(
                path, "telegram", "5550100", day, "11:00",
                name="Smoke", consent_version=config.CONSENT_VERSION,
            )


def run(directory):
    path = str(Path(directory) / "schedule.db")
    seed(path)
    # Keep PHP's request logs outside the release and any existing app/data.
    app = Path(directory) / "app"
    (app / "data").mkdir(parents=True)
    shutil.copyfile(BUILD / "app/bootstrap.php", app / "bootstrap.php")
    port = int(os.getenv("PORT", "8765"))
    base = f"http://127.0.0.1:{port}"
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", DB_PATH=path, BASE_URL=base, PUBLIC_ROOT=str(BUILD / "site"), APP_DIR=str(app),
               APP_ENV_FILE=os.devnull, MAX_WEBHOOK_SECRET=secrets.token_hex(32),
               TELEGRAM_BOT_URL="https://t.me/example_test_bot", VK_BOT_URL="",
               MAX_BOT_URL="https://max.ru/example_test_bot")
    with subprocess.Popen(["php", "-S", f"127.0.0.1:{port}", "-t", BUILD / "site"], env=env) as server:
        try:
            for _ in range(50):
                time.sleep(.1)
                if server.poll() is not None:
                    raise RuntimeError("PHP failed to start")
                try:
                    with urllib.request.urlopen(base + "/api/health.php", timeout=2):
                        break
                except OSError:
                    continue
            else:
                raise RuntimeError("Health check timed out")
            if "--check" in sys.argv:
                for script in ("php_smoke.py", "browser_smoke.py", "public_site.py"):
                    subprocess.run([sys.executable, ROOT / "tests/run_check.py", ROOT / "tests" / script], check=True, env=env)
                subprocess.run([sys.executable, ROOT / "tests/run_check.py", ROOT / "tests/handoff.py", BUILD], check=True, env=env)
            else:
                server.wait()
        finally:
            server.terminate()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        run(directory)
