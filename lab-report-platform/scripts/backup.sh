#!/bin/sh
# 備份資料庫與報告檔案到 backups/<時間>/。備份含完整個資,請存放在加密磁碟。
set -e
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
umask 077
n=${1:-$(date +%Y%m%d-%H%M%S)}
[ -e "backups/$n" ] && { echo "backups/$n 已存在。"; exit 1; }
mkdir -p "backups/$n"
# 先備份資料庫再備份檔案:檔案只增不改,資料庫提到的檔案一定都在
docker compose --profile tools run --rm -T -u root owner sh -c "
  export PGPASSWORD=\$DB_PASSWORD; set -e
  pg_dump -h db -U lab_owner -Fc lab > /backups/$n/db.dump
  install -d -o app /data/reports && tar -C /data -czf /backups/$n/files.tgz reports
  cd /backups/$n && sha256sum db.dump files.tgz > SHA256SUMS"
echo "備份完成:backups/$n"
echo "請另外妥善保管 .env 的 FIELD_KEY;遺失時所有人必須重設手機驗證器。"
