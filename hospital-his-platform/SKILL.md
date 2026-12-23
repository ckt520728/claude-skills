---
name: hospital-his-platform
description: End-to-end workflow for building an in-hospital web platform that exchanges data with a HIS (hospital information system), from requirements interview to prototype, build, independent verification, trial site and go-live checklist. Covers role permissions, patient matching, critical values, corrected reports, audit logs, Taiwan medical-record and privacy rules, a replaceable HIS adapter with a simulated receiver, and de-identified release. Use whenever someone wants to build, plan, extend or review a hospital or clinic system that handles patient records or must import from or export to a HIS, LIS or EMR, such as lab-report portals, outsourced-lab upload, referral, bed, consult or chronic-care platforms, even if they never say "HIS". Also use for 醫院平台, 檢驗報告平台, 代檢報告, 院內系統, 串接 HIS, HIS 匯入匯出, 歸戶, 危急值. Not for a one-off analysis of exported HIS data, or for a static hospital website.
---

# 建置可對接 HIS 的院內平台

這套流程整理自一個已完成第一版的「外送代檢報告整合平台」（Django、PostgreSQL、Docker）。使用者多半是臨床人員，不是工程師，所以用對方的語言、以非技術說法溝通。

**已驗證與未驗證的範圍要講清楚。** 參考專案做完了需求、開發、獨立驗收和雲端試用，但 HIS 端只有「匯出介面加模擬接收端」，**沒有連過真實 HIS，也沒有放過真實病患資料**。`references/his-integration.md` 的真實對接部分是規劃建議，不是實績。

## 核心想法

1. **最貴的錯誤是「報告掛錯病人」。** 遇到不確定時，系統停下來交給人判斷，不自動猜。
2. **自己寫的測試全過，不代表做對了。** 參考專案自測全過後，獨立驗收仍找出 21 個缺陷；修正時又新造成一個，也是複驗才抓到。
3. **院方答不出來的事很多**（HIS 格式、法規、主機）。做成可替換的設定，記下要問誰、何時之前要有答案，不要自行假設，也不要停工等待。

## 必守規則

把這些寫進新專案的 `CLAUDE.md`（範本：`assets/CLAUDE.template.md`）：

- 只用虛構病患資料，姓名和證號要一看就知道是假的（「測試病患一」「TEST000001」）。需求檔裡若夾帶真實資料，請使用者刪除，並提醒雲端硬碟的舊版本紀錄也要清。
- 每個操作都由伺服器檢查權限，並附「無權限者被拒絕」的測試。隱藏按鈕不算權限控管。
- 不把病患資料或影像傳給外部服務，包括雲端 OCR 和 AI API。
- 沒有使用者明確同意，不部署到公開網路、不連真實 HIS、不推送到遠端儲存庫。同意試用版不等於同意正式版。
- 密碼和金鑰不寫進文件、手冊、筆記或 git。

## 流程

每個階段結束都**停下來等使用者確認**，並更新 `handoffs.md`，讓下一個 session 能接續。各階段可直接貼用的提示詞在 `assets/stage-prompts.md`。

小改動（例如加一個欄位）不必跑完全部階段，但必守規則、權限測試和偏離紀錄仍然適用。若是既有專案，先讀 `handoffs.md` 和 SPEC，從目前的階段接續。

### 階段 1：釐清需求（不寫程式）

先讀 `references/discovery.md`，內有必問問題、法規查核和常見盲點。

1. 用 `map-vs-territory` 分類已知與未知，再用 `blindspot-pass` 找出臨床流程、資安、法規的遺漏。
2. 用 `grilling` 訪談：一次一題，附建議答案和理由，先問會影響架構的。
3. 請使用者走一遍現行紙本流程，並索取去識別化的表單與報告範例。表單上**有沒有單號**，會決定整個資料模型。
4. 用 `domain-modeling` 定義名詞。同一件事只用一個詞，介面、程式、文件都一致。

產出：`docs/SPEC.md`（含角色權限表、不做的事、**有編號的驗收條件**、未決事項）、`CONTEXT.md`、`docs/adr/`、`docs/LEGAL.md`、`CLAUDE.md`、`handoffs.md`。

### 階段 2：計畫、原型、驗收標準

1. 用 `decision-first-plan` 寫 `docs/PLAN.md`：技術、部署、資料表、登入、檔案、HIS 介面、開發順序放前面，每項附建議、理由和一個替代方案。技術建議見 `references/architecture.md`。
2. 做可點選的畫面原型（假資料、不接後端），桌機和手機都要能看。臨床人員看到畫面，才說得出流程哪裡不對。
3. **開發前**寫好 `docs/RUBRIC.md`，從 `assets/RUBRIC.template.md` 開始改。事後才訂標準，容易遷就已經做出來的東西。

計畫核准前不開始正式開發。

### 階段 3：開發

先讀 `references/architecture.md`；動到匯入匯出時讀 `references/his-integration.md`。

- 順序：帳號與權限、存取紀錄 → 主要資料流 → 核對與例外處理 → 提醒 → 影像辨識 → HIS 介面。先做權限和紀錄，是因為事後補很容易漏。
- 測試名稱帶驗收編號（例如 `test_E1_...`），之後才找得到證據。
- SPEC 沒寫、或做法與計畫不同的地方，當下就記到 `docs/deviation-log.md`（範本：`assets/deviation-log.template.md`）。會影響使用方式的標「請確認」。
- 程式放本機資料夾，不放雲端同步硬碟；儘早提交到本機 git。

### 階段 4：獨立驗收

讀 `references/verification.md`。要點：

- 驗收者不能是寫程式的那個 context。用 `verify-with-rubric`；啟動 sub-agent 前先確認使用者同意。
- 每項只有「通過」或「不通過」，須附證據。只做到一部分算不通過。
- 修正後**全部重驗**，不要只驗修過的項目。
- 全過後用 `comprehension-quiz` 考使用者 1 到 3 題（權限、歸戶、HIS 匯出）。答錯就說明後換題再考。

### 階段 5：試用與發布

讀 `references/trial-and-release.md`。包括試用版部署、個別帳號、使用者手冊、「回報問題」，以及公開儲存庫的去識別化。公開前執行：

```
python scripts/check_deid.py <要公開的資料夾> --terms <院名等禁用詞清單.txt>
```

它只能抓到已知的樣式。圖片、PDF 仍要人眼看過。

### 階段 6：上線前（多半要由人處理）

逐項確認偏離紀錄的「請確認」，並完成 `references/trial-and-release.md` 的上線檢查表。**驗收通過不等於可以輸入真實資料**，回報時要明說這一點。

## 收尾

整理一份踩坑筆記，寫清楚做完什麼、沒做完什麼、下一步由誰做。已知的坑在 `references/pitfalls.md`；開發和除錯前先看一遍，新遇到且可通用的坑也補進去。

## 參考實作

去識別化的完整程式在 GitHub：`ckt520728/claude-skills` 的 `lab-report-platform/`（Django）。做類似平台時先讀它的 `core/perms.py`、`core/services.py`、`core/adapters/` 和 `tests/`，沿用做法而不是整份複製，因為歸戶規則和角色會隨醫院而不同。
