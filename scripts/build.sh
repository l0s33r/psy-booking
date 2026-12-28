#!/usr/bin/env bash
# Stage only tracked runtime files. Never copy a working directory wholesale.
set -euo pipefail
cd "$(dirname "$0")/.."
dest=${1:-dist}
mkdir "$dest"
git ls-files -z -- site app/bootstrap.php tg_psy/bot tg_psy/deploy tg_psy/requirements.txt tg_psy/requirements-ocr.txt |
  tar --null -T - -cf - | tar xf - -C "$dest"
mkdir -p "$dest/app/data"
# A restrictive operator umask must not make web assets unreadable.
chmod -R a+rX "$dest/site"
test -s "$dest/site/index.html"
test -s "$dest/site/js/booking.js"
test -s "$dest/tg_psy/bot/main.py"
