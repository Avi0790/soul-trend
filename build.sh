#!/usr/bin/env bash
# Render build command: ./build.sh
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate
# Load the sample catalog the first time (skipped if products already exist)
python manage.py shell -c "from store.models import Product; import sys; sys.exit(0 if Product.objects.exists() else 1)" \
  || python manage.py loaddata demo_products
