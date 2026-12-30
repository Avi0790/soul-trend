#!/usr/bin/env bash
# Render build command: ./build.sh
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --no-input
# The web start command migrates the persistent database. Never seed a real shop.
python manage.py check --deploy --fail-level ERROR
