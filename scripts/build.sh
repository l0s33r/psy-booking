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
for path in index.html en/index.html guides.html en/guides.html first-visit.html en/first-visit.html choose-psychologist.html en/choose-psychologist.html \
            online-session.html en/online-session.html session-fees.html en/session-fees.html \
            booking-privacy.html en/booking-privacy.html sitemap.xml images/julia-1.webp images/julia-1-420.webp \
            images/name-ru.svg images/name-en.svg css/style.css js/app.js js/documents.js \
            docs/terms.html docs/privacy.html docs/consent.html docs/cookies.html; do
  test -s "$dest/site/$path"
done
test -s "$dest/site/js/booking.js"
test -s "$dest/tg_psy/bot/main.py"
test -s "$dest/tg_psy/bot/avatar.jpg"
mkdir -p "$dest/tg_psy/bot/cards"
for key in here kind rest; do
  for prefix in '' en-; do
    test -s "$dest/site/cards/$prefix$key.html"
    test -s "$dest/site/cards/$prefix$key.jpg"
    cp "$dest/site/cards/$prefix$key.jpg" "$dest/tg_psy/bot/cards/"
  done
done
