#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
slots=$(mktemp)
trap 'rm -f "$slots"' EXIT
php tests/slots_contract.php tests/fixtures/slots_cases.json > "$slots"
python tests/check_slots_contract.py "$slots"
python tests/fixture.py "${1:-dist}" --check
