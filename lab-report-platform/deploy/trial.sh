#!/bin/sh
# 部署「只含虛構資料」的試用版到 Google Cloud。可重複執行。不是正式環境。
# 前置:專案、資料庫 lab-trial-db、檔案空間、四個金鑰與 lab-web、lab-migrate 服務帳號已建立。
set -e
cd "$(dirname "$0")/.."
P=${PROJECT:?請先設定 PROJECT=<您的 Google Cloud 專案代號>}; R=asia-east1; DB=$P:$R:lab-trial-db
g() { gcloud "$@" --project "$P" --quiet; }
g meta list-files-for-upload . | grep -qE '(^|/)\.env$' && { echo "上傳清單含 .env,已停止。"; exit 1; }
N=$(g projects describe "$P" --format='value(projectNumber)'); HOST=lab-report-trial-$N.$R.run.app
export MSYS2_ARG_CONV_EXCL="volume=;name=files;DB_HOST=;-c,"  # Git Bash 不要改寫主機路徑
if [ -z "$IMAGE" ]; then  # 已有映像檔時可用 IMAGE=... 跳過建置
  IMAGE=$R-docker.pkg.dev/$P/lab/app:$(date +%Y%m%d-%H%M%S)
  g builds submit . --config deploy/cloudbuild.yaml --substitutions "_IMAGE=$IMAGE" --region "$R" --suppress-logs
fi
g sql databases list --instance lab-trial-db --format='value(name)' | grep -qx lab || g sql databases create lab --instance lab-trial-db
g sql users list --instance lab-trial-db --format='value(name)' | grep -qx lab_owner || \
  g sql users create lab_owner --instance lab-trial-db --password "$(g secrets versions access latest --secret DB_OWNER_PASSWORD)"
ENV="DB_HOST=/cloudsql/$DB,DB_NAME=lab,TRIAL_MODE=1,DEMO_MODE=0,NETWORK_MODE=internal,HTTPS=1,TRUSTED_PROXY=1,ALLOWED_HOSTS=$HOST"
VOL="name=files,type=cloud-storage,bucket=$P-files,mount-options=uid=1000;gid=1000;file-mode=600;dir-mode=700"
KEYS="SECRET_KEY=SECRET_KEY:latest,FIELD_KEY=FIELD_KEY:latest"
g run jobs deploy lab-migrate --image "$IMAGE" --region "$R" --service-account "lab-migrate@$P.iam.gserviceaccount.com" \
  --set-cloudsql-instances "$DB" --set-env-vars "$ENV,DB_USER=lab_owner" \
  --set-secrets "$KEYS,DB_PASSWORD=DB_OWNER_PASSWORD:latest,APP_DB_PASSWORD=DB_APP_PASSWORD:latest" \
  --add-volume "$VOL" --add-volume-mount volume=files,mount-path=/data --memory 1Gi --max-retries 0 \
  --command sh --args "-c,python manage.py migrate --noinput && python manage.py setup_db_roles && python manage.py seed_demo"
g run jobs execute lab-migrate --region "$R" --wait
# 小型資料庫約只接受 25 個連線:最多 2 台 x 8 個執行緒
g run deploy lab-report-trial --image "$IMAGE" --region "$R" --service-account "lab-web@$P.iam.gserviceaccount.com" \
  --set-cloudsql-instances "$DB" --set-env-vars "$ENV,DB_USER=lab_app" --set-secrets "$KEYS,DB_PASSWORD=DB_APP_PASSWORD:latest" \
  --add-volume "$VOL" --add-volume-mount volume=files,mount-path=/data --port 8000 --memory 2Gi --cpu 1 --cpu-boost \
  --command sh --args "-c,python manage.py collectstatic --noinput >/dev/null && exec gunicorn config.wsgi -b 0.0.0.0:8000 -w 1 -k gthread --threads 8 --timeout 290 --access-logfile - --error-logfile -" \
  --min-instances 0 --max-instances 2 --concurrency 20 --execution-environment gen2 --allow-unauthenticated
echo "https://$HOST"
