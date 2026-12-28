#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
node scripts/pages.mjs --check
find app site tests -name '*.php' -print0 | xargs -0 -n 1 php -l
for file in site/js/*.js; do node --check "$file"; done
for file in scripts/*.sh tg_psy/deploy/*.sh; do bash -n "$file"; done
python3 -m compileall -q tests tg_psy/{bot,deploy,tests}
python3 -m ruff check --select F821,E9 tests tg_psy/bot tg_psy/deploy tg_psy/tests
