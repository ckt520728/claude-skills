#!/bin/sh
# 在全新的測試資料庫上執行全部伺服器測試
cd "$(dirname "$0")/.." && exec docker compose --profile tools run --rm -T test python -m pytest -n 4 -q -p no:cacheprovider "$@"
