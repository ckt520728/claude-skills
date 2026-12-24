# 把作業電池做成可分享的網站（Next.js + Supabase + Vercel）

範本在 [`assets/share-website/`](../assets/share-website/)：需要登入的網站，列出每項作業的假說、群體結果與判讀文字，並有成員共用筆記。網站不收受試者資料，也不執行作業。

**標示〔使用者〕的步驟要由使用者在瀏覽器操作**：一次給一步，附連結，說明會看到什麼，等對方回報再給下一步。按鈕名稱可能改版，畫面不同時請對方貼截圖。

## 開始前

1. **確認要放什麼。** 先打開使用者給的檔案，確認內容真的是網站或作業程式。備份 zip 裡可能是別的東西，例如有版權的書，那就不能放上網站。
2. **已有舊網站時，先列出舊版每一項功能**，搬完逐項打勾才算完成。這一步最容易漏掉圖表、統計、匯入與匯出。
3. **確認不公開的內容**：受試者資料、知情同意書、研究設定、金鑰。
4. **存放庫設為私人**：`gh repo view --json visibility`。

## 1. 產生網站資料

先完成 C. 群體分析，再執行：

```bash
cp -r "<skill-dir>/assets/share-website" <新網站資料夾>
python "<skill-dir>/scripts/export_site_data.py" --analysis <分析資料夾> --title "作業庫名稱" --out <新網站資料夾>/data/site.json
```

只會輸出群體層級的結果。結果欄位出現受試者或場次代碼時會中止。登錄表的說明文字會原樣公開給成員，匯出前先讀過一次。

## 2. 在本機確認

```bash
npm ci
npm run build
npm start
```

此時還沒有 Supabase 設定，任何網址都應該轉到 `/login`，並顯示「暫時不開放」。這是刻意的：缺設定時網站保持關閉，不會變成公開。

## 3. Supabase

1. 〔使用者〕連接 Supabase 連接器。**看到登入成功不等於授權完成**：必須選好組織（Organization），按 **Authorize**，再回到 Claude 確認顯示已連接。先用工具實際查一次，再說「已連上」。
2. 建立專案，區域選離使用者最近的。會產生費用時先問。
3. 套用 [`supabase/migrations/`](../assets/share-website/supabase/migrations/) 的 SQL。資料表已存在時先看結構，不要覆蓋。
4. 執行 [`supabase/tests/task_notes_rls.sql`](../assets/share-website/supabase/tests/task_notes_rls.sql)，應顯示 `task_notes permissions OK`。它會建立兩個測試帳號，最後全部 rollback。再跑一次 Supabase 的安全檢查（advisors）。
5. 〔使用者〕**關閉自行註冊**：Authentication 的登入設定頁，關掉 **Allow new users to sign up**，按 **Save changes**。預設是開啟的，沒關的話任何人都能註冊後讀到全部內容。匿名登入（Anonymous sign-ins）也要維持關閉，因為匿名使用者同樣屬於 `authenticated` 角色。
6. 〔使用者〕建立帳號：Users 頁 > **Add user** > **Create new user**，勾選 **Auto Confirm User**。同事也用同樣方式加入。密碼不要貼到對話裡。

### 權限設計

| 層次 | 設計 |
| :--- | :--- |
| 登入 | `proxy.ts` 用 `getClaims()` 驗證；`public/` 的檔案也要登入。不可用 `getSession()` 判斷，cookie 可以偽造 |
| 讀取 | 成員可讀全部筆記；未登入者沒有任何權限 |
| 新增 | 只能填 `task_id` 和 `body`；作者與時間由資料庫填，無法冒名 |
| 刪除 | 只能刪自己的 |
| 修改 | 不開放 |

瀏覽器只用 publishable key，它本來就是公開的。這個網站完全不需要 `service_role` 或 secret 金鑰。

## 4. Vercel

1. 把網站推送到私人 GitHub 存放庫。
2. 〔使用者〕開啟 https://vercel.com/new ，用 GitHub 登入，找到存放庫按 **Import**。清單沒有時按 **Adjust GitHub App Permissions** 加入。Vercel 連接器不一定有建立專案的權限（曾回 403），遇到時改用這個方法。
3. 〔使用者〕在 **Environment Variables** 填入 `.env.example` 的兩個值，再按 **Deploy**。這兩個值在建置時寫入，**之後才補或修改，都要重新部署才會生效**。
4. 函式區域設在資料庫附近：在 `vercel.json` 寫 `{ "regions": ["hnd1"] }`（東京）。
5. 之後推送到 `main` 會自動部署。

## 5. 分享前檢查

```bash
node "<skill-dir>/scripts/check_site.mjs" https://網站網址 https://專案.supabase.co <publishable key> /tasks/A03
```

檢查：未登入會轉到登入頁、自行註冊與匿名登入已關閉、未登入讀不到筆記。任何一項不通過就先不要分享。

再由〔使用者〕開無痕視窗（Chrome：`Ctrl + Shift + N`）實際登入，寫一則筆記再刪除。看到的若是 **Vercel** 的英文登入頁，表示 Deployment Protection 擋住了同事。Standard Protection 不保護正式網域，所以要分享正式網域，不要分享單次部署的長網址。[來源](https://vercel.com/kb/guide/locking-down-deployments)

統計內容也要檢查：

- **逐項核對全部作業**，不要抽查幾項就說「已核對」。曾經只抽 3 項，後來全面檢查才找到 6 項作業有問題。
- 核對**畫面上顯示的數字**，不只核對函式的輸出。
- 說明網站是初步檢視工具，並寫明哪些沒有驗證（真人資料、混合效果模型、文獻參考值）。

## 上線後

- **免費方案會暫停**：Supabase 免費專案 7 天活動量過低會被暫停，事前會寄信給擁有者；到 Dashboard 按 **Resume project** 可恢復。[來源](https://supabase.com/docs/guides/platform/free-project-pausing)
- **成員離開**：在 Users 頁刪除帳號，他的筆記會一併刪除（`on delete cascade`）；已登入的連線要等存取權杖過期（預設 1 小時）才失效。
- **Vercel 預覽圖的中文變成方框**：只是截圖環境缺字型，以實際網站為準。

## 範本驗證範圍（2026-12-24）

已驗證：正式建置；未設定 Supabase 時全部關閉；在真實 PostgreSQL 上的讀寫刪權限，以及 4 種故意弄錯的權限都會被測試抓到；兩個帳號在瀏覽器中登入、寫筆記、刪除、登出；偽造 cookie 進不去。

未驗證：登入服務是本機模擬，範本本身沒有部署到真正的 Supabase 與 Vercel。同一套設計已用在實驗室的正式網站上。
