#!/bin/sh
# 還原到「空的」環境:sh scripts/restore.sh <備份資料夾名稱>
set -e
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
n=${1:?請指定 backups/ 裡的資料夾名稱}
[ -f "backups/$n/db.dump" ] || { echo "找不到 backups/$n。"; exit 1; }
docker compose --profile tools run --rm -T -u root owner sh -c "
  export PGPASSWORD=\$DB_PASSWORD; set -e
  cd /backups/$n && sha256sum -c SHA256SUMS
  t=\$(psql -h db -U lab_owner -d lab -Atc \"select count(*) from information_schema.tables where table_schema='public'\")
  if [ \"\$t\" != 0 ] || [ -n \"\$(ls -A /data 2>/dev/null)\" ]; then echo '目的地已有資料,為避免覆蓋,已停止。'; exit 1; fi
  pg_restore -h db -U lab_owner -d lab --exit-on-error db.dump
  tar -C /data -xzf files.tgz"
docker compose up -d web
echo "還原完成。請執行 docker compose exec web python manage.py verify_data 確認。"
