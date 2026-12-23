#!/bin/sh
set -e
python manage.py collectstatic --noinput >/dev/null
# 每個程序用多執行緒:瀏覽器預先開啟的閒置連線不會佔住整個網站
exec gunicorn config.wsgi -b 0.0.0.0:8000 -w 3 -k gthread --threads 8 --timeout 290 --access-logfile - --error-logfile -
