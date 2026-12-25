# 上線與監測

每一步會影響外部的動作都先取得使用者同意。

1. **盤點**：現有頻道的 webhook 網址、會改寫它的排程、原服務。檢查設定時只輸出「有／沒有」，不輸出值。
2. **備份**資料庫，寫下還原步驟。
3. **金鑰**放在專案外的檔案，由啟動程式載入。
4. **只公開一個路徑**。Tailscale Funnel 範例：
   `tailscale funnel --bg --https=443 --set-path=/line/webhook http://127.0.0.1:8000/line/webhook`
   不要公開整個網站。用 `tailscale funnel status` 核對。
5. **從外部測試**：webhook 無簽章 → 403；`/`、API 與登入頁 → 404。
6. **設定 webhook**，再呼叫 `POST https://api.line.me/v2/bot/channel/webhook/test`，要看到 `success: true`。
7. 請使用者在 LINE Developers → Messaging API 開啟 **Use webhook** 與 **Webhook redelivery**，並關閉官方帳號的自動回應訊息。
8. 發綁定代碼：一人一碼、一次有效、有期限。

## 額度
- **Reply 不計入**每月訊息額度，**push 會計入**。專業人員回覆、排程關懷與過期的 reply token 都用 push。
- 上線前列出**所有已啟用的排程**，估算每月則數。示範資料裡的排程一旦綁定真手機，就會真的傳出去。

## 連線監測
- 每 2 分鐘呼叫一次 webhook test，失敗時 5 秒後重試一次，記錄失敗率（上限每小時 60 次）。
- 這只測連線，**不會補回遺失的訊息**；補送靠 redelivery。
- 開啟 redelivery 後，重複事件的紀錄要存進資料庫；只放記憶體，重新啟動就會忘記。
- 失敗率要標明觀察時間與次數，一小時正常不等於永遠穩定。長期使用應改放固定的雲端主機。
