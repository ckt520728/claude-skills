# 程式資料夾

醫院檢驗報告整合平台(公開範例版)。架構與指令見 `README.md`。

- 測試:`sh scripts/test.sh`;瀏覽器:`sh scripts/e2e.sh`
- 新增網址時加上 `@need("權限")`,並在 `tests/test_permissions.py` 的 `MATRIX` 補上每個角色。
- 改了 `core/models.py` 後要產生 migration,有測試會檢查。
- 只用虛構資料。
