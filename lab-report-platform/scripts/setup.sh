#!/bin/sh
# 產生 .env(隨機金鑰與密碼)。已存在時不覆寫。
cd "$(dirname "$0")/.." || exit 1
[ -f .env ] && { echo ".env 已存在,未變更。"; exit 0; }
r() { head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'; }
umask 077
printf 'SECRET_KEY=%s\nFIELD_KEY=%s\nDB_OWNER_PASSWORD=%s\nDB_APP_PASSWORD=%s\nDEMO_MODE=1\nNETWORK_MODE=internal\n' "$(r)" "$(r)" "$(r)" "$(r)" > .env
echo "已建立 .env(展示模式)。"
