# 踩過的坑

## Mol* 檢視器

1. **第一次載入只剩輪廓、看不到飄帶。** 資料剛載入就用 `managers.camera.reset` 和 `orientAxes`，相機半徑還沒更新，結構會被近裁切面切掉。解法：自行計算主軸與投影範圍，用 `canvas3d.requestCameraReset({ snapshot })` 一次給足 `target`、`position`、`up`、`radius`、`radiusMax`。
2. **長形蛋白顯得很小。** Mol* 預設以外接球取景。改依畫布長寬比與實際投影範圍計算距離。
3. **連續切換時畫面互相覆蓋。** 狀態更新是非同步的，要放進佇列依序執行。
4. **每次切換蛋白都重建 WebGL。** 載入期間保留原畫布，只在上層蓋住載入訊息。
5. **序列條與 3D 圖顏色不一致。** 分級界線要與 Mol* 的 `plddt-confidence` 相同：大於 90、大於 70、大於 50。

## AlphaFold DB

6. **命令列下載回 403。** `/files/` 會拒絕 curl 的預設識別。設定一個通用的 User-Agent 即可，不要放個人資料。瀏覽器可直接跨網域讀取，不受影響。
7. **metadata 可能含多筆。** 要挑 `uniprotAccession` 相符且 `sequenceStart` 為 1 的那筆，並核對序列與 PAE 維度。
8. **metadata 的平均 pLDDT 與逐殘基平均略有差異。** 標示時說明是哪一個。

## Next.js 靜態發布

9. **子目錄下資源全部 404。** `basePath` 只處理 `Link` 和 `_next`。`fetch`、`img`、`iframe`、一般 `a` 與 `history.replaceState` 都要自行加上 `BASE_PATH`。
10. **伺服器端讀取 `searchParams` 會讓頁面無法靜態輸出。** 改在 client 元件用 `useSearchParams`，外層包 `Suspense`。
11. **同一份檔案要供 GitHub Pages（有前綴）與 Vercel（無前綴）使用。** 在 `vercel.json` 把 `/icmol/*` 轉址到帶前綴的路徑，再把前綴改寫回根目錄。
12. **GitHub Pages 會忽略底線開頭的資料夾。** repository 根目錄需有 `.nojekyll`，否則 `_next/` 讀不到。

## 樣式

13. **全站按鈕樣式蓋掉元件樣式。** 全站元素規則放進 `:where()`，讓優先權為零。實際發生過按鈕文字與底色同色。
14. **中文直排座標軸在部分字型會疊字。** 改用橫排標籤。
