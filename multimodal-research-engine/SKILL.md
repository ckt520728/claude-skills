---
name: multimodal-research-engine
description: |
  Run, extend and publish the ICMOL 2026 multimodal research engine: a Next.js site with an AlphaFold DB-style 3D protein viewer (Mol*, pLDDT colours, PAE box selection, peptide mapping), a FragPipe / TMT-Integrator page and six synthetic analysis cases. Also use its viewer as a starting point for any page that shows AlphaFold structures.
  Use when the user asks to "update the ICMOL engine", "add a protein to the 3D page", "show an AlphaFold structure on a web page", "map peptides onto a structure", "import FragPipe / tmt-report results", "publish the engine to my homepage", or says 「更新多模態研究引擎」「加一個蛋白的 3D 結構」「把胜肽標在結構上」「匯入 FragPipe 結果」「發布引擎到首頁」.
---

# 多模態研究引擎

`app/` 是完整的 Next.js 專案（App Router、TypeScript），Supabase 為選用。線上版在 <https://ckt520728.github.io/kidney-cognition-lab/icmol/>。

僅供研究與教學。請勿匯入病歷或可識別的受試者資料。

## 結構

| 路徑 | 內容 |
|---|---|
| `app/app/` | 頁面：首頁、`/structures`、`/fragpipe` |
| `app/components/structures/` | 3D 檢視器。`MolstarCanvas.tsx` 只畫圖，`StructureExplorer.tsx` 管理狀態，`PaePlot.tsx` 畫 PAE |
| `app/lib/structures/` | 讀取 AlphaFold DB、解析 mmCIF、胜肽定位、蛋白目錄，附測試 |
| `app/lib/fragpipe/` | 解析 `psm.tsv`、`tmt-report`，教學版 TMT 彙整與兩組比較，附測試 |
| `app/public/structures/` | 內附的 PTX3、FGF19、IL-17A 模型（可離線） |
| `app/public/legacy/`、`fixtures/` | 前一版工作台與 Python 引擎的固定輸出，請原樣保留 |
| `app/supabase/migrations/` | 選用的蛋白目錄資料表 |

## 常見工作

**在本機開啟**：Windows 使用者解壓縮後在 `app/start.bat` 按兩下。其他環境執行 `npm ci`、`npm run dev`。需要 Node.js 22.18 以上。

**看一個新蛋白**：不必改程式。開啟 `/structures/?acc=<UniProt accession>`，可加 `&peptides=序列一,序列二`。

**把蛋白加入固定按鈕**：編輯 `lib/structures/targets.ts`。若已設定 Supabase，改在 `structure_targets` 資料表新增一列。`direction` 與 `caveat` 只能依據已核對的文獻填寫，沒有就留空。

**離線內附模型**：把 metadata、mmCIF、PAE 三個檔放進 `public/structures/`，再把 accession 加入 `lib/structures/afdb.ts` 的 `BUNDLED`。

**發布到首頁**：

1. 在 `app/` 執行 `NEXT_PUBLIC_BASE_PATH=/kidney-cognition-lab/icmol STATIC_EXPORT=1 npm run build`。
2. 以 `out/` 的全部內容取代 `kidney-cognition-lab` repository 的 `icmol/`。
3. commit、push 到 `main`，再確認 GitHub Pages 與 Vercel 都部署成功。

## 修改後必做

1. `npm test`、`npm run typecheck`、`npm run build`。
2. 用真的瀏覽器開 `/structures/`，看到飄帶圖才算完成。建置成功不代表 3D 圖有畫出來。
3. 走一次 `/fragpipe/` → 載入示範資料 → 點 PTX3 → 胜肽標示在 3D 圖上。

## 不可省略的判讀限制

- AlphaFold 模型是預測的單鏈結構，不是檢體的實測構形。蛋白濃度改變不代表構形改變。
- pLDDT 低於 50 的區段不宜解讀。兩個區段的相對位置要看 PAE。
- 胜肽標示只比對序列，不能取代蛋白鑑定。
- TMT 彙整是獨立撰寫的教學版，尚未用 TMT-Integrator 的實際輸出驗證。論文請引用 FragPipe 官方報表。

踩過的坑見 `references/pitfalls.md`。
