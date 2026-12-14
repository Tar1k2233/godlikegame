#!/bin/sh
set -e
# Застосувати зміни схеми бази при кожному запуску.
python manage.py migrate --noinput
exec "$@"
