// 40 個閒置連線(瀏覽器會預先開啟)存在時,網站仍須正常回應
const net = require("net");
const port = Number(process.argv[2] || 8100);
const idle = Array.from({ length: 40 }, () => net.connect(port, "127.0.0.1").on("error", () => {}));
setTimeout(async () => {
  let bad = 0;
  await Promise.all(Array.from({ length: 10 }, () => fetch(`http://localhost:${port}/login/`, { signal: AbortSignal.timeout(10000) }).then((r) => { if (!r.ok) bad++; }, () => { bad++; })));
  console.log(`${bad ? "FAIL" : "PASS"} 40 個閒置連線時網站仍可使用(10 次中失敗 ${bad} 次)`);
  idle.forEach((s) => s.destroy());
  process.exit(bad ? 1 : 0);
}, 1000);
