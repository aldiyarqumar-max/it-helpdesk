#!/usr/bin/env bash
# Render.com құрастыру скрипті
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate
python manage.py seed_demo
