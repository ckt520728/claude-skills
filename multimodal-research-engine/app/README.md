# ICMOL 2026 多模態研究引擎 v2

Next.js 網站，Supabase 為選用。僅供研究與教學，請勿放入病歷或可識別的受試者資料。

| 頁面 | 內容 |
|---|---|
| `/` | 首頁與原四步驟工作台（六個案例，沿用原 Python 引擎的固定輸出） |
| `/structures` | AlphaFold DB 風格的 3D 結構、pLDDT、PAE、胜肽標示 |
| `/fragpipe` | FragPipe 與 TMT-Integrator 結果匯入、彙整與兩組比較 |
| `/legacy/ms3d.html` | 原 MS3D 體液質譜示範（合成資料） |

原本的 Python 引擎沒有改動，仍在 Google Drive 資料夾，可照原 README 執行。

## 在 Windows 電腦開啟

1. 到 <https://nodejs.org/> 下載標示 LTS 的安裝檔，一路按「下一步」安裝。需要 22.18 以上版本。
2. 將壓縮檔解壓縮到「文件」等一般資料夾，不要放在 Google Drive 同步資料夾內，否則安裝會很慢。
3. 進入 `icmol-engine` 資料夾，在 `start.bat` 上按兩下。第一次會下載元件並建置，需要網路，請等幾分鐘。
4. 看到 `Ready` 後，用 Chrome 開啟 <http://localhost:3000>。
5. 用完後關閉黑色視窗即可。

若 Windows 顯示「已保護您的電腦」，按「其他資訊」，確認檔名是 `start.bat` 後再決定是否執行。

## 3D 結構頁

- 拖曳旋轉，滾輪縮放，右鍵拖曳平移。
- 輸入 UniProt accession（例如 IL-6 的 `P05231`）可載入其他蛋白。這時瀏覽器會直接連線 AlphaFold DB，只送出這組代號。PTX3、FGF19、IL-17A 已內附，不需連線。
- 在 PAE 圖上拖曳框選，3D 圖會標出對應的兩個區段。
- 可用網址指定蛋白與胜肽：`/structures?acc=P26022&peptides=序列一,序列二`。

## 啟用 Supabase（選用）

未設定時網站使用內附的三個蛋白，其他功能不受影響。設定後可在 Supabase 後台增刪蛋白按鈕，不必改程式。

1. 登入 <https://supabase.com/dashboard>，建立一個專案。
2. 左側點 **SQL Editor**，貼上 `supabase/migrations/0001_structure_targets.sql` 的全部內容，按 **Run**。
3. 到專案的 **Settings → API Keys**，複製 publishable key。Project URL 在同一區的設定中。
4. 將 `.env.example` 複製一份並改名為 `.env.local`，填入這兩個值。不要填 secret 或 service_role 金鑰。
5. 刪除 `.next` 資料夾，重新執行 `start.bat`。

資料表對外只能讀取，網站不能寫入。

## 檢查

```
npm test
npm run typecheck
npm run build
```

`lib/structures/structures.test.ts` 會核對內附結構檔的 SHA-256，並與原 Python 引擎的殘基數、平均 pLDDT 比對。

## 來源與授權

結構：AlphaFold DB v6（Google DeepMind 與 EMBL-EBI，CC BY 4.0）。檢視器：Mol*（MIT）。文獻：Chen 等（2026），doi 10.1186/s13075-026-03880-0。

## 發布到 GitHub Pages（kidney-cognition-lab/icmol）

線上版是靜態輸出，放在 `ckt520728/kidney-cognition-lab` 的 `icmol/` 資料夾。更新時執行下列設定並建置，再以 `out/` 的內容取代 `icmol/`：

```
NEXT_PUBLIC_BASE_PATH=/kidney-cognition-lab/icmol STATIC_EXPORT=1 npm run build
```

該 repository 的 `vercel.json` 會把 Vercel 網址轉到同一組路徑。
