#!/usr/bin/env bash
# Stage only tracked runtime files. Never copy a working directory wholesale.
set -euo pipefail
cd "$(dirname "$0")/.."
dest=${1:-dist}
mkdir "$dest"
git ls-files -z -- site app/bootstrap.php tg_psy/bot tg_psy/deploy tg_psy/requirements.txt \
  ':(exclude)site/images/meadow-*' |
  tar --null -T - -cf - | tar xf - -C "$dest"
mkdir -p "$dest/app/data"
# A restrictive operator umask must not make web assets unreadable.
chmod -R a+rX "$dest/site"
for path in index.html en/index.html sitemap.xml images/garden.webp images/garden-sm.webp \
            images/name-ru.svg images/name-en.svg css/style.css js/app.js js/documents.js \
            docs/terms.html docs/privacy.html docs/consent.html docs/cookies.html; do
  test -s "$dest/site/$path"
done
test -s "$dest/site/js/booking.js"
test -s "$dest/tg_psy/bot/main.py"
