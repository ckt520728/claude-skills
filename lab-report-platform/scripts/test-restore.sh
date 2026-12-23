#!/bin/sh
# D4:把一個環境備份,還原到全新的空環境,逐表比對筆數與內容。
# 用法:sh scripts/test-restore.sh [來源專案名稱,預設 labe2e]。備份保留在 backups/test-*。
cd "$(dirname "$0")/.." || exit 1
export MSYS_NO_PATHCONV=1
src=${1:-labe2e}; n="test-$(date +%Y%m%d-%H%M%S)"; dst=labrestore
docker compose -p $dst down -v >/dev/null 2>&1
before=$(docker compose -p $src exec -T web python manage.py verify_data) || exit 1
COMPOSE_PROJECT_NAME=$src sh scripts/backup.sh "$n" || { echo "FAIL D4 備份失敗"; exit 1; }
export COMPOSE_PROJECT_NAME=$dst WEB_PORT=8101
sh scripts/restore.sh "$n" || { echo "FAIL D4 還原失敗"; exit 1; }
after=$(docker compose exec -T web python manage.py verify_data) || exit 1
echo "$after"
code=0
if [ "$before" = "$after" ]; then echo "PASS D4 還原後每張表的筆數、內容與檔案都一致"; else echo "FAIL D4 內容不同"; echo "$before"; code=1; fi
if sh scripts/restore.sh "$n" 2>/dev/null | grep -q "已有資料"; then echo "PASS D4 目的地有資料時拒絕還原"; else echo "FAIL D4 覆蓋保護"; code=1; fi
if docker compose exec -T web python - <<'P'
import os, django
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"; django.setup()
from django.db import connection, DatabaseError
for sql in ("UPDATE core_auditlog SET action='x'", "DELETE FROM core_auditlog"):
    try:
        connection.cursor().execute(sql)
    except DatabaseError as e:
        assert "permission denied" in str(e), e
    else:
        raise SystemExit(1)
P
then echo "PASS D4 還原後存取紀錄仍不可修改"; else echo "FAIL D4 存取紀錄保護"; code=1; fi
docker compose down -v >/dev/null 2>&1
exit $code
