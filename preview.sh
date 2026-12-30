#!/usr/bin/env bash
set -eu
# Keep this disposable demo isolated from external databases and merchant accounts.
export DEBUG=False DEMO_STORE=True LIVE_PAYMENTS=False SERVE_MEDIA=True
export SUPPORT_PHONE="" SUPPORT_EMAIL="" DATABASE_URL="" MEDIA_ROOT="$PWD/media"
export KHALTI_SECRET_KEY="" ESEWA_SECRET_KEY="" STRIPE_SECRET_KEY="" STRIPE_WEBHOOK_SECRET=""
python manage.py migrate --noinput
python manage.py load_demo_catalog
exec python -m gunicorn config.wsgi --workers 1 --threads 3 --bind "0.0.0.0:$PORT"
