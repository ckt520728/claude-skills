#!/bin/sh
# 掃描相依套件的已知弱點(只傳送套件名稱與版本)
cd "$(dirname "$0")/.." && exec docker compose --profile tools run --rm -T test pip-audit
