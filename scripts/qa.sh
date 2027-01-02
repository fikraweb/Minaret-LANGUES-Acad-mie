#!/usr/bin/env bash
# Offline gate after dependency installation in a disposable Linux checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
export DEV=1
unset DATABASE_URL CF_ACADEMY PGDATABASE PGHOST PGSERVICE PGUSER PGPASSWORD PGPORT \
  RESEND_API_KEY WA_TOKEN SECRET_KEY ADMIN_PASSWORD ADMIN_EMAIL ADMIN_USERNAME HOSTS \
  FEEDBACK_TURNSTILE_SITE_KEY FEEDBACK_TURNSTILE_SECRET_KEY BUILD_STATIC \
  MINARET_SCROLL_QUICK MINARET_SCROLL_MOTION CHROMIUM_EXECUTABLE
export MINARET_CHROMIUM="$(command -v chromium)"
test -x "$MINARET_CHROMIUM"
for binary in initdb pg_ctl python npm node; do command -v "$binary" >/dev/null; done
npm run build
npm run cf:check
npm run test:phone
node scripts/test-feedback-worker.cjs
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py collectstatic --noinput --verbosity 0
# Install dependencies first. Every group has an independent test database.
browser_group() {
  for module in "$@"; do
    python manage.py test "browser.$module" --noinput || return 1
  done
}
python manage.py test school --noinput
python scripts/qa_postgres.py
# Run separate processes so Django never reuses the serialized fixtures.
browser_group check phone directory roster &
first=$!
browser_group reel_scroll removal dossier cohort &
second=$!
failed=0
wait "$first" || failed=1
wait "$second" || failed=1
exit "$failed"
