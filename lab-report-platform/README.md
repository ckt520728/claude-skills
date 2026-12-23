# 示範醫院檢驗報告整合平台

讓送檢單位登錄送檢、代檢單位線上交回報告(PDF 或照片)、檢驗科核對並歸戶,院內人員查閱,再匯出給 HIS(目前只有模擬接收端)。

**這是去識別化的範例版,只能使用虛構資料。** 醫院名稱、標誌、代檢單位都是佔位內容。程式中「SPEC」「ADR」等字樣指未公開的內部文件。
用於真實病患前,須自行完成法規、資安、網路與 HIS 對接的評估。

## 第一次啟動

需要 Docker Desktop(先開啟並等它顯示執行中)。在這個資料夾開啟 PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1     # 產生隨機金鑰(.env),只需一次
docker compose up -d --build web                               # 第一次約數分鐘
docker compose exec web python manage.py seed_demo             # 建立虛構的展示資料
```

用瀏覽器開啟 http://localhost:8000 。登入頁會列出展示帳號、密碼和驗證碼。
macOS、Linux 或 Git Bash 改用 `sh scripts/setup.sh`,其餘相同。

| 要做的事 | 指令 |
|---|---|
| 停止(資料保留) | `docker compose stop` |
| 再次啟動 | `docker compose up -d web` |
| 看伺服器紀錄 | `docker compose logs web` |

## 測試

以下在 Git Bash 執行。測試使用另外建立的空資料庫,不影響展示資料。

| 指令 | 內容 |
|---|---|
| `sh scripts/test.sh` | 全部伺服器測試。只跑某一條:`sh scripts/test.sh -v -k E5` |
| `sh scripts/e2e.sh` | 用 Chrome 執行桌機、手機、純鍵盤流程。需要 Node.js 20 以上和 Chrome |
| `sh scripts/e2e.sh --keep` 後執行 `sh scripts/test-restore.sh` | 備份還原測試 |
| `sh scripts/audit.sh` | 相依套件弱點掃描 |

## 備份與還原

```sh
sh scripts/backup.sh                     # 存到 backups/<時間>/
sh scripts/restore.sh <時間>             # 只能還原到空的環境
docker compose exec web python manage.py verify_data   # 列出各表筆數並檢查檔案
```

備份含完整個資,須存放在加密磁碟。`.env` 的 `FIELD_KEY` 要另外妥善保管;遺失時所有人必須重設手機驗證器。

## 設定(`.env`)

| 名稱 | 說明 |
|---|---|
| `DEMO_MODE` | `1` 為展示模式:登入頁列出展示帳號,6 個展示帳號可用固定驗證碼。**正式環境必須是 `0`**,展示帳號會立即失效 |
| `TRIAL_MODE` | `1` 為試用模式:每頁提醒不可輸入真實資料,並有「回報問題」。不可與 `DEMO_MODE` 同時開啟 |
| `MAX_DEVICES` | 同一帳號可同時登入的裝置數,預設 `2`。超過時登出最久沒使用的裝置;同一台電腦的不同瀏覽器各算一台 |
| `NETWORK_MODE` | `internal`、`external` 模擬院內或院外;正式環境用 `auto`,依 `INTERNAL_NETWORKS`(例如 `10.0.0.0/8`)判斷 |
| `HTTPS` | 前方有 HTTPS 代理伺服器時設 `1`,只允許加密連線 |
| `TRUSTED_PROXY` | 前方有代理伺服器時設 `1`,從代理標頭取得來源位址 |
| `REPORT_STORAGE`、`OCR_ENGINE`、`HIS_ADAPTER` | 檔案儲存、文字辨識、HIS 匯出的實作,填入 `core/adapters/` 中的類別即可更換 |

改完後執行 `docker compose up -d web`。

## 正式環境的第一個管理者

```sh
docker compose exec web python manage.py create_admin <身分證字號> <姓名>
```

會顯示只出現一次的預設密碼。未確認的照片草稿以 `python manage.py cleanup_drafts` 清除(超過 24 小時者),建議每天執行。

## 雲端試用版

`PROJECT=<專案代號> sh deploy/trial.sh` 把試用版部署到 Google Cloud(只含虛構資料,不是正式環境)。`deploy/test.yaml` 在 Cloud Build 執行全部測試,本機資源不足時使用。

## 程式位置

| 檔案 | 內容 |
|---|---|
| `core/perms.py` | 全部權限規則 |
| `core/services.py` | 送檢、上傳、歸戶、更正、匯出的規則 |
| `core/documents.py` | 檔案檢查、照片處理、病患資料擷取 |
| `core/adapters/` | 可替換的檔案儲存、文字辨識、HIS 匯出 |
| `core/views.py`、`core/templates/` | 網頁 |
| `tests/`、`e2e/` | 測試,名稱含驗收條件編號 |
