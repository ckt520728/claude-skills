---
name: cognitive-task-pilot
description: Simulates, quality-checks and analyses pilot data from cognitive psychology or neuroscience task batteries. Use when running headless virtual participants, checking a task's data schema, analysing newly collected participant sessions, comparing them with a simulation baseline, planning participant and trial numbers, checking split-half reliability, or turning the battery and its results into a shareable members-only website with Next.js, Supabase and Vercel. 適用於認知作業模擬、pilot 資料分析、受試者資料品質檢查、樣本數與試次數規劃、分半信度，以及把作業庫與結果做成可分享的登入制網站。
---

# 認知作業 pilot：模擬、品質檢查、推論、規劃與分享

2.1 版 · 朱國大醫師 (Kwo-Ta Chu, MD, PhD) 認知神經科學實驗室

## 先選工作

| 使用者的情況 | 執行 |
| :--- | :--- |
| 還沒有真人資料，想確認流程、計分與欄位 | A. 模擬 |
| 剛收到受試者 JSON／JSONL | B. 比對與品質檢查 |
| 已有一批真人資料，要整組統計 | C. 群體分析 |
| 要決定收幾人、每個條件幾題 | D. 規劃 |
| 要用作業分數做個體差異、相關或分組 | E. 信度 |
| 要把作業庫與結果分享給同事 | F. 分享網站 |

使用者不熟命令列時：一次給一個步驟，說明在哪裡輸入、預期看到什麼，再給下一步。

## 不可違反的規則

1. **模擬與真人分開。** 模擬場次必須標 `data_source: 'simulation'` 與 `simulation_provenance.ui_executed: false`。模擬效應量是反應器設定值：不能當常模、不能決定樣本數、不能支持理論。
2. **分析單位是受試者。** 每人每作業一場，預設取最新的有效場次；登錄表 `session_policy: "first"` 的作業（A12）只有第一次有效，取最早一場，那一場無效就排除該受試者。只合併同一 cohort（研究、版本、platform、fidelity、設定；seed、participant_id、group 除外）。
3. **不可估計就寫不可估計。** N < 2 或零變異時沒有 t、p、d，不得寫成 p = 0。
4. **主要 DV 不可替換。** summary 沒有登錄表的 `dvKey` 時停下來說明，不改用別的欄位，也不在模擬中補寫。
5. **先看品質，再看效應。** 正確率未高於猜測、搶按過多的資料，即使效應顯著也不能解讀。
6. **回報未檢查的項目。** 沒有警示不等於結果符合理論；未達顯著不等於沒有效應。抽查幾項不能寫成「已核對」，要寫明核對了幾項、共幾項。

## 準備

```bash
pip install -r "<skill-dir>/requirements.txt"
```

資料格式：每場次有 `participant_id`、`task_id`、`completion`、`started_at`、`config`、`summary`、`trials[]`；每試次有 `is_practice`、`condition`、`response.rt_ms`、`correct`、`flags`、`dropped_frames`。

## A. 模擬

[`scripts/simulate_battery_template.mjs`](scripts/simulate_battery_template.mjs) 是函式庫，由專案自己的腳本匯入（用法在檔頭）。專案需有 `tests/helpers/run-task.mjs`、`tests/helpers/validate.mjs`、`web/js/core/rng.js`。

寫反應器時：

- 簽名是 `(req, plan, { rng, ability, gain })`；條件在 `plan.condition`，刺激在 `plan.stimulus`。欄位名以實際 plan 為準（例如 A12 是 `trial_number`）。
- 正確率用機率決定，不要寫死。模板會為每個 RT 加高斯雜訊（SD 40 ms）；ability 為 ±0.08、gain 為 0.8–1.2 的均勻分布。
- 選擇題依 `req.options` 或 `plan.stimulus.correct_response` 作答。**每題都答同一個選項會得到猜測水準的正確率，效應卻仍可能顯著**（專案的 A05 即如此）。
- 模板會在 responder 讀到不存在的欄位時報錯。不要關掉 `strictFields` 來閃避；可有可無的欄位先用 `'x' in plan.stimulus` 判斷。
- 同一畫面分多次作答時（例如 A02 逐列回報），responder 要記住目前答到第幾列。
- 組間設計要真的分組：M08 用 `overrides(i)` 分派 control／misled，並用 full preset。

產物：`SIMxx.json`、`sessions.json`、`trials.csv`、`execution-audit.json`。接著執行 C，確認 `qc_report.json` 沒有警示。

**主要指標顯著，不代表 responder 正確。** 新增或修改作業後，再做兩項校準：

```bash
python "<skill-dir>/scripts/check_calibration.py" recovery <有效應 sessions.json> --task A02 --expected 4.7
python "<skill-dir>/scripts/check_calibration.py" null <無效應 sessions.json> --task A21
```

- `recovery`：至少 30 人，建議 120 人以上，看平均是否等於程式設定的效應。10 人的平均太不穩，不能用來判斷。
- `null`：responder 拿掉條件效應，至少 1,000 人，每 10 人當一個研究，看誤判率是否約 5%。取最小值、最大值或比值的指標一定要做。用正式施測的 preset，試次數不同，誤判率也不同。

## B. 新受試者：比對與品質檢查

```bash
python "<skill-dir>/scripts/compare_empirical_pilot.py" --empirical <檔案或資料夾> --baseline <模擬 sessions.json> --out <輸出資料夾>
```

產物：`comparative_report.html`、`comparative_report.md`、`comparison_metrics.csv`、`diagnostic_alerts.json`、`figures/fig_empirical_vs_simulation.png`。

| 狀態 | 觸發條件 | 先檢查什麼 |
| :--- | :--- | :--- |
| `EFFECT_REVERSED` | N ≥ 2、未校正 p < .05、方向相反 | 條件標籤、按鍵對應、計分 |
| `DESIGN_TOO_DIFFICULT` | 正確率的 Wilson 95% CI 下限 ≤ 登錄表 `chance` | 指導語、練習、刺激時間 |
| `DESIGN_TIMING_ISSUE` | 掉格試次 > 5% | 螢幕更新率、背景程式 |
| `OPERATIONAL_DEVIATION` | 超時 > 5%、搶按 > 5%，或任何切頁 | 受試者狀態、作答時限 |
| `DESIGN_CEILING` | 正確率 > 98%，且主要 DV 以正確率計算 | 難度 |
| `NO_PRIMARY_DV` | summary 沒有有效的主要 DV | `summarize` |
| `NOT_EVALUABLE` | N < 2 | 繼續收案 |
| `NORMAL` | 未觸發已實作的檢查 | 看附註的未檢查項目 |

- 搶按：RT 短於 `config.min_rt_ms`（預設 150 ms）或有 anticipation 旗標。
- 門檻是操作慣例，不是文獻標準；正式收案前寫進預先登記的排除規則。
- 「排除候選」只是名單。是否排除由研究者依事先訂好的規則決定，不可看過效應再決定。
- 反向警示是未校正的篩檢；結論看 `p_holm_emp`。

## C. 群體分析

```bash
python "<skill-dir>/scripts/analyze_battery_template.py" --out <含 sessions.json 的資料夾>              # 模擬
python "<skill-dir>/scripts/analyze_battery_template.py" --out <含 sessions.json 的資料夾> --empirical  # 真人
python "<skill-dir>/scripts/verify_battery_template.py" <資料夾> --write   # 分析後建立 SHA-256 清單
python "<skill-dir>/scripts/verify_battery_template.py" <資料夾>           # 之後驗證檔案未被更動
```

產物：`inferential_metrics.csv`、`descriptive_statistics.csv`、`qc_report.json`、`<TASK>_participant_summary.csv`、`figures/fig_battery_forest.png`。

設計由 [`references/hypotheses_registry.json`](references/hypotheses_registry.json) 的 `design` 決定：

| design | 計算 | 進入 Holm |
| :--- | :--- | :---: |
| `one_sample`（預設） | 每人差值對 0 的雙尾 t、dz、95% CI、精確符號翻轉（N ≤ 16） | 是 |
| `between`（M08） | Welch t、組間 d、組別標籤精確置換 | 是 |
| `proportion`（A12） | k/n 與 Wilson 95% CI | 否 |
| `estimate`（A14、A15、A17、A21） | 估計與 95% CI。前三項必為正值，檢定「大於 0」永遠成立；A21 取最差的延遲，會系統性偏高 | 否 |

- `n_missing_dv` > 0 時，估計只代表有數值的人，必須在報告中寫明人數。
- 「supported」需可估計、方向相符且 Holm p < .05。在模擬資料上，它只表示管線找回植入的效應。

## D. 樣本數與試次數

```bash
python "<skill-dir>/scripts/plan_sample_size.py" --effect 30 --sd-between 25 --sd-trial 120 --tests 30
python "<skill-dir>/scripts/plan_sample_size.py" --pilot <真人 inferential_metrics.csv>
```

- 第一種用文獻或理論上最小有意義的效應（原單位），列出「每條件試次數 → 所需 N」。`--tests` 是 Holm 家族大小。
- 第二種用 pilot dz 的 80% 信賴下限，因為小樣本 pilot 的 dz 誤差很大。模擬資料會被拒絕。
- 只適用單樣本／配對設計；M08 等組間設計需另外計算。
- 對照：Brysbaert & Stevens (2018) 建議反應時間的重複量數實驗每條件至少 1,600 個觀察值（受試者 × 試次）。[來源](https://pmc.ncbi.nlm.nih.gov/articles/PMC6646942)

## E. 分半信度

```bash
python "<skill-dir>/scripts/split_half.py" <sessions.json> --task A03 --factor compat --levels incompatible compatible --where load=low
```

群體效應顯著不代表分數能分辨個體。Hedge 等人 (2018) 的重測信度：flanker RT 代價 .40／.57，Stroop RT 代價 .60／.66。[來源](https://pmc.ncbi.nlm.nih.gov/articles/PMC5990556) 分數要用於相關、分組或臨床判讀時，先回報本研究自己的信度與 N。

## F. 分享網站

範本在 [`assets/share-website/`](assets/share-website/)：Next.js 網站，用 Supabase 登入與存放共用筆記，部署在 Vercel。**開始前先讀 [`references/share-website.md`](references/share-website.md)**，裡面有完整步驟、哪些要由使用者操作，以及權限設計。

```bash
python "<skill-dir>/scripts/export_site_data.py" --analysis <分析資料夾> --title "作業庫名稱" --out <網站>/data/site.json
node "<skill-dir>/scripts/check_site.mjs" <網站網址> <Supabase 專案網址> <publishable key>
```

- 只發布群體層級的結果；受試者資料、知情同意書與研究設定不上網。
- 搬移既有網站前，先列出舊版所有功能，搬完逐項對照。
- 自行註冊預設是開啟的。`check_site.mjs` 全部通過之前，不要把網址給任何人。
- 不要把專案代號、金鑰、帳號或受試者資料寫進公開存放庫。

## 參考檔案

- [`references/hypotheses_registry.json`](references/hypotheses_registry.json)：35 項作業的主要 DV、設計、方向、猜測水準與文獻查核狀態。
- [`references/task_benchmarks_and_design_guidelines.md`](references/task_benchmarks_and_design_guidelines.md)：各作業的模擬結果、已知缺陷與設計建議。引用參考值前先看「文獻查核」欄。
- [`references/share-website.md`](references/share-website.md)：建立、部署與檢查分享網站的步驟。
- [`references/web-panel.md`](references/web-panel.md)：網站與技能兩份分析規則的差異。

修改腳本或登錄表後，在技能資料夾內執行：

```bash
python -m unittest discover -s tests
node --test tests/simulate.test.mjs
```

## 移植到其他作業電池

換掉登錄表即可。每項作業至少要有 `id`、`name`、`dvKey`、`unit`、`expectedDirection`、`benchmark_check`；二選一作業加 `chance: 0.5`；試次的 `correct` 不屬於主要作業時加 `trial_accuracy: "secondary"`；只有第一次有效的作業加 `session_policy: "first"`。登錄表測試中的「35 項」也要一併修改。
