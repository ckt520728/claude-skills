#!/bin/sh
# 在獨立的展示環境(連接埠 8100)同時執行桌機、手機、純鍵盤三種瀏覽器流程。
# 需要主機上的 Node.js 與 Chrome。完成後移除該環境;加 --keep 則保留。
cd "$(dirname "$0")/.." || exit 1
# 三種流程同時使用相同的展示帳號,所以放寬裝置數;裝置上限由伺服器測試檢查
export MAX_DEVICES=50 WEB_PORT=8100 DEMO_MODE=1 NETWORK_MODE=internal SHOTS=e2e/shots
dc="docker compose -p labe2e"
[ -d e2e/node_modules ] || (cd e2e && npm install --no-audit --no-fund) || exit 1
mkdir -p e2e/shots
$dc up -d web >/dev/null 2>&1 || exit 1
until curl -sf -o /dev/null http://localhost:8100/login/; do sleep 1; done
$dc exec -T web python manage.py seed_demo
code=0
node e2e/idle.js 8100 || code=1
pids=""
for m in desktop phone keyboard; do node e2e/run.js $m > "e2e/shots/$m.log" 2>&1 & pids="$pids $!"; done
for p in $pids; do wait "$p" || code=1; done
cat e2e/shots/desktop.log e2e/shots/phone.log e2e/shots/keyboard.log
[ "$1" = --keep ] || $dc down -v >/dev/null 2>&1
exit $code
