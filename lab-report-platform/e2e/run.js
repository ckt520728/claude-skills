// 在真正的 Chrome 操作主要流程。用法:node e2e/run.js <desktop|phone|keyboard> [網址]
// 只能對「展示模式」的系統執行;會新增虛構資料。
const { chromium } = require("playwright-core");
const { createHash } = require("crypto");
const fs = require("fs"), path = require("path"), os = require("os");
const mode = process.argv[2] || "desktop", base = process.argv[3] || "http://localhost:8100";
const width = mode === "phone" ? 390 : 1440;
const seed = String(Date.now()).slice(-6) + { desktop: 1, phone: 2, keyboard: 3 }[mode];
const shots = process.env.SHOTS, tmp = fs.mkdtempSync(path.join(os.tmpdir(), "labe2e-"));
let pass = 0, fail = 0;
const ok = (c, name, extra = "") => { c ? pass++ : fail++; console.log(`${c ? "PASS" : "FAIL"} [${mode}] ${name}${c ? "" : " " + extra}`); };
const sha = (f) => createHash("sha256").update(fs.readFileSync(f)).digest("hex");
const people = { med: "TEST900001", clin: "TEST900002", lab: "TEST900003", lab2: "TEST900004", admin: "TEST900005", fresh: "TEST900006" };
const P = { mrn: "E" + seed, id: "TEST" + seed, name: "測試" + [...seed].map((d) => "甲乙丙丁戊己庚辛壬癸"[d]).join("") };

// 版面、對比、觸控大小與標籤
const audit = () => {
  const out = [], de = document.documentElement;
  if (de.scrollWidth > innerWidth) out.push(`橫向捲動 ${de.scrollWidth}`);
  const cv = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgb = (c) => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); return [...cv.getImageData(0, 0, 1, 1).data]; };
  const lum = (c) => c.slice(0, 3).map((v) => (v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
  const vis = (e) => { const r = e.getBoundingClientRect(); return e.checkVisibility() && r.width > 0 && r.right > 0; };
  for (const e of document.querySelectorAll("body *")) {
    if (!vis(e) || e.closest("svg,.skip")) continue;
    const s = getComputedStyle(e);
    if ([...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim())) {
      let b = e, bg;
      while (b && !(bg = rgb(getComputedStyle(b).backgroundColor))[3]) b = b.parentElement;
      const [x, y] = [lum(rgb(s.color)), lum(b ? bg : [255, 255, 255])], c = (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
      if (c < 4.5 && !e.disabled) out.push(`對比 ${c.toFixed(1)}「${e.textContent.trim().slice(0, 12)}」`);
      if (e.scrollWidth > e.clientWidth + 1 && s.overflowX !== "visible" && s.display !== "inline") out.push(`文字截斷「${e.textContent.trim().slice(0, 12)}」`);
    }
    if (e.matches("a,button,summary,select,textarea,input:not([type=hidden])")) {
      const t = e.matches("[type=checkbox],[type=radio]") ? e.closest("label") : e, r = t.getBoundingClientRect();
      if (innerWidth < 500 && r.height < 43.5) out.push(`觸控高度 ${r.height}「${(t.textContent || t.name).trim().slice(0, 12)}」`);
      if (r.right > innerWidth + 1 || r.left < -1) out.push(`超出畫面「${t.textContent.trim().slice(0, 12)}」`);
      if (e.matches("input,select,textarea") && !(e.labels?.length || e.getAttribute("aria-label"))) out.push(`欄位沒有標籤 ${e.name}`);
    }
  }
  const btn = [...document.querySelectorAll("a.btn,button,summary")].filter(vis).map((e) => [e, e.getBoundingClientRect()]);
  btn.forEach(([a, p], i) => btn.slice(i + 1).forEach(([b, q]) => {
    if (!a.contains(b) && Math.min(p.right, q.right) - Math.max(p.left, q.left) > 1 && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > 1) out.push(`按鈕重疊「${a.textContent.trim()}」「${b.textContent.trim()}」`);
  }));
  if (/避免使用|轉檢單位|外送單位|委外|綁定|審核通過/.test(document.body.innerText)) out.push("用詞");
  return [...new Set(out)];
};

(async () => {
  const browser = await chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH, args: ["--no-sandbox"] } : { channel: "chrome" });
  const errors = [], seen = new Set();
  let page, ctx, shot = 0;

  const look = async (name) => {
    if (seen.has(name)) return;
    seen.add(name);
    let bad;
    for (let t = 0; !bad; t++) try { bad = await page.evaluate(audit); } catch (e) { if (t > 3 || !/context was destroyed/.test(e)) throw e; await page.waitForLoadState(); }
    ok(!bad.length, `版面檢查:${name}`, bad.join(";"));
    if (shots) await page.screenshot({ path: path.join(shots, `${mode}-${String(++shot).padStart(2, "0")}-${name}.png`), fullPage: true });
  };
  // 鍵盤模式:只用 Tab、空白鍵、Enter 和打字,並檢查每一個焦點都看得見
  let invisible = new Set();
  const tabTo = async (loc) => {
    for (let t = 0; ; t++) try { return await tabOnce(loc); } catch (e) { if (t > 3 || !/context was destroyed|navigation/.test(e)) throw e; await page.waitForLoadState(); }
  };
  const tabOnce = async (loc) => {
    await loc.first().waitFor();
    for (let i = 0; i < 160; i++) {
      if (await loc.first().evaluate((e) => e === document.activeElement)) return;
      await page.keyboard.press("Tab");
      const bad = await page.evaluate(() => {
        const e = document.activeElement;
        if (!e || e === document.body || e.tagName === "IFRAME") return "";
        const s = getComputedStyle(e);
        return s.outlineStyle !== "none" && parseFloat(s.outlineWidth) >= 2 ? "" : e.outerHTML.slice(0, 80);
      });
      if (bad) invisible.add(bad);
    }
    throw new Error("鍵盤無法到達:" + loc);
  };
  const click = async (loc) => {
    await press(loc);
    await page.waitForTimeout(150); // 可能換頁,等載入完成
    await page.waitForLoadState();
  };
  const press = async (loc) => {
    if (mode !== "keyboard") {
      await loc.first().scrollIntoViewIfNeeded(); // 先捲到定位,否則點擊可能落在旁邊的 PDF 檢視器
      await page.waitForTimeout(80);
      return loc.first().click();
    }
    await tabTo(loc);
    const space = await loc.first().evaluate((e) => e.matches("[type=checkbox],[type=radio],summary"));
    await page.keyboard.press(space ? "Space" : "Enter");
  };
  const fill = async (loc, v) => {
    if (mode !== "keyboard") return loc.first().fill(v);
    await tabTo(loc);
    await page.keyboard.press("Control+A");
    await page.keyboard.type(v);
  };
  const F = (n) => page.locator(`main [name=${n}]`);
  const B = (t) => page.getByRole("button", { name: t }).or(page.getByRole("link", { name: t }));
  const choose = async (name, label) => {
    if (mode !== "keyboard") return F(name).selectOption({ label });
    await tabTo(F(name));
    for (let i = 0; i < 12 && await F(name).evaluate((e) => e.selectedOptions[0].text) !== label; i++) await page.keyboard.press("ArrowDown");
    if (await F(name).evaluate((e) => e.selectedOptions[0].text) !== label) throw new Error("鍵盤選單沒有選到 " + label);
  };
  const check = async (loc) => { if (!(await loc.first().isChecked())) await click(loc); };
  const files = async (list) => {
    if (mode !== "keyboard") return F("files").setInputFiles(list);
    await tabTo(F("files"));
    const [fc] = await Promise.all([page.waitForEvent("filechooser"), page.keyboard.press("Space")]);
    await fc.setFiles(list);
  };
  const go = (label) => submit(page.locator("body > nav a", { hasText: label }));
  const text = () => page.locator("main").innerText();
  const has = async (t, name) => { try { await page.locator("main").getByText(t).locator("visible=true").first().waitFor({ timeout: 15000 }); ok(true, name); } catch { ok(false, name, `找不到「${t}」:${(await text()).slice(0, 300)}`); } };
  const login = async (who) => {
    if (ctx) await ctx.close();
    ctx = await browser.newContext({ viewport: { width, height: mode === "phone" ? 844 : 900 }, hasTouch: mode === "phone", acceptDownloads: true, locale: "zh-TW" });
    page = await ctx.newPage();
    page.setDefaultTimeout(25000);
    page.on("filechooser", () => {}); await page.evaluate(() => 1); // 先啟用攔截,避免按鍵早於設定生效
    page.on("pageerror", (e) => { if (!/chrome-extension:/.test(e.stack)) errors.push(e.stack); }); // 略過 Chrome 內建 PDF 閱讀器
    page.on("console", (m) => { if (m.type() === "error" && !/status of (400|403|404)/.test(m.text())) errors.push(m.text()); });
    page.on("request", (r) => { const u = decodeURIComponent(r.url()); if (!u.startsWith(base) && !/^(data|blob|chrome-extension|chrome|about):/.test(u)) errors.push("外部連線 " + u); if (u.includes(P.name) || u.includes(P.id)) errors.push("網址含個資 " + u); });
    await page.goto(base + "/");
    await look("登入");
    if (await page.locator(".board").count()) await look("登入頁看板");
    await fill(F("national_id"), people[who] || who);
    await fill(F("password"), await page.locator("#demo-password").innerText()); // 展示密碼每個環境不同,顯示在登入頁
    await click(page.getByRole("button", { name: "登入", exact: true }));
    if (["clin", "lab", "lab2", "admin"].includes(who)) { await F("code").waitFor(); await look("第二道驗證"); await fill(F("code"), "123456"); await click(B("確認")); await page.locator("body > nav").waitFor(); }
    await page.waitForLoadState();
  };
  const register = async (p, items) => {
    await go("送檢登錄");
    await fill(F("mrn"), p.mrn);
    await fill(F("national_id"), p.id);
    await fill(F("name"), p.name);
    await choose("lab", "代檢甲醫院");
    for (const i of items) await check(page.getByLabel(i, { exact: true }));
    await look("送檢登錄");
    await click(B("完成登錄"));
    await has("請再次確認", "證號格式不符時提醒");
    await look("送檢登錄提醒");
    await click(B("資料無誤,仍要儲存"));
    await has("已登錄,送檢編號", "送檢登錄成功");
    return page.url().match(/S\d{6}-\d+/)[0];
  };
  // 送出後等到新頁面載入完成
  const submit = async (loc) => { await Promise.all([page.waitForEvent("framenavigated", (f) => f === page.mainFrame()), press(loc)]); await page.waitForLoadState(); };
  const find = async (field, v) => { await submit(page.locator("body > nav a", { hasText: "報告查詢" })); await submit(B("清除")); await fill(F(field), v); await submit(page.getByRole("button", { name: "查詢", exact: true })); };
  const attribute = async (code) => {
    await go("核對與歸戶");
    await look("待核對清單");
    await click(page.getByRole("link", { name: new RegExp("核對.*" + code) }));
    await F("mrn").waitFor();
    await look("核對與歸戶");
    await fill(F("name"), P.name); await fill(F("mrn"), P.mrn); await fill(F("national_id"), P.id);
    await check(F("ok"));
    await click(B("核對並歸戶"));
    await has("已歸戶", "歸戶成功");
  };

  try {
    // 虛構報告:PDF 與照片
    const maker = await (await browser.newContext({ viewport: { width: 1240, height: 1600 } })).newPage();
    await maker.setContent(`<body style="font:34px 'Microsoft JhengHei';padding:70px;line-height:2;background:#fff"><h1>代檢甲醫院 檢驗報告</h1>姓名:${P.name}<br>病歷號:${P.mrn}<br>身分證字號:${P.id}<br>報告日期:2026-12-23<br><br>血鉀 (虛構數值)<br>血中肌酸酐 (虛構數值)<br>虛構報告 僅供測試`);
    const pdf = path.join(tmp, "report.pdf"), photo = path.join(tmp, "photo.png");
    await maker.pdf({ path: pdf }); await maker.screenshot({ path: photo }); await maker.close();

    await login("TEST999999"); await has("登入", "未建檔的人停留在登入頁"); ok((await text()).includes("無法登入") || !(await page.locator("body > nav").count()), "未建檔的人無法登入");
    await look("登入失敗");

    await login("med");
    const code = await register(P, ["血鉀", "血中肌酸酐"]);
    const code2 = await (async () => { await go("送檢登錄"); await fill(F("mrn"), P.mrn); await page.keyboard.press("Tab"); await page.waitForFunction((n) => document.querySelector("[name=name]").value === n, P.name); ok(true, "輸入病歷號自動帶出病患資料"); await choose("lab", "代檢甲醫院"); await check(page.getByLabel("甲狀腺刺激素", { exact: true })); await click(B("完成登錄")); await click(B("資料無誤,仍要儲存")); await has("已登錄", "第二筆送檢登錄成功"); return page.url().match(/S\d{6}-\d+/)[0]; })();

    await login("lab");
    await look("尚未回報");
    await click(page.getByRole("link", { name: new RegExp("上傳.*" + code) }));
    await files([pdf]);
    ok(!(await page.locator("#called").isVisible()), "未勾危急值時不顯示電話選項");
    await check(F("critical"));
    await look("上傳報告");
    await click(B("上傳"));
    await has("請先打電話通知送檢單位", "危急值未電話通知時擋下");
    await files([pdf]); await check(F("critical")); await check(F("called"));
    await click(page.getByRole("button", { name: "上傳" }));
    await has("報告已上傳", "代檢單位上傳 PDF 成功");
    await go("尚未回報");
    await click(page.getByRole("link", { name: new RegExp("上傳.*" + code2) }));
    await files([photo, photo]);
    await click(page.getByRole("button", { name: "上傳" }));
    await has("核對照片辨識結果", "照片進入辨識核對");
    ok((await F("mrn").inputValue()) === P.mrn, "照片辨識出病歷號", await F("mrn").inputValue());
    await look("照片核對");
    await fill(F("name"), P.name); await fill(F("mrn"), P.mrn); await fill(F("national_id"), P.id); await check(F("ok"));
    await click(B("確認並上傳"));
    await has("報告已上傳", "照片合併上傳成功");
    await go("尚未回報"); await click(B("清單中找不到這位病患")); await look("上傳至待處理");
    await files([pdf]); await check(page.getByLabel("維生素 B12", { exact: true })); await click(page.getByRole("button", { name: "上傳" }));
    await has("由檢驗科找出對應的送檢", "無對應送檢的報告進入待處理");

    await login("lab2");
    ok(!(await text()).includes(P.name), "其他代檢單位清單看不到這位病患");
    await find("mrn", P.mrn); await has("共 0 筆", "其他代檢單位查不到");
    const denied = await page.goto(`${base}/orders/${code}/`); ok(denied.status() === 404, "其他代檢單位直接輸入網址也看不到"); await look("找不到資料");

    await login("med");
    for (const [k, v] of [["mrn", P.mrn], ["national_id", P.id], ["name", P.name]]) {
      await find(k, v); await has("共 2 筆", `用${{ mrn: "病歷號", national_id: "身分證字號", name: "姓名" }[k]}查到報告`); await look("查詢結果");
      await click(page.getByRole("link", { name: new RegExp("檢視.*" + code + "$") }));
      await has("待檢驗科確認", "顯示待確認警示"); await look("報告檢視");
      const [d] = await Promise.all([page.waitForEvent("download"), click(B("下載 PDF"))]);
      const f = path.join(tmp, "d-" + k + ".pdf"); await d.saveAs(f);
      ok(sha(f) === sha(pdf), "下載的 PDF 與上傳的完全相同");
    }
    await go("提醒"); await has("危急值未通知", "提醒清單列出危急值"); await look("提醒");
    await page.goto(`${base}/orders/${code}/`);
    await click(B("填寫通知紀錄")); await look("危急值通知"); await fill(F("doctor"), "測試值班醫師"); await check(F("read_back")); await click(B("儲存"));
    await has("通知紀錄已儲存", "危急值通知紀錄已填");

    await login("clin");
    await attribute(code); await attribute(code2);
    await go("待處理"); await look("待處理");
    await click(B("選擇送檢紀錄")); await look("選擇送檢紀錄");
    await go("匯出 HIS"); await look("匯出");
    const boxes = page.getByRole("checkbox"); for (let i = 0; i < await boxes.count(); i++) { const l = await boxes.nth(i).getAttribute("aria-label"); if (!l.includes(code) && !l.includes(code2) && await boxes.nth(i).isChecked()) await click(boxes.nth(i)); }
    const [z] = await Promise.all([page.waitForEvent("download"), click(B("匯出並下載"))]);
    const zf = path.join(tmp, "out.zip"); await z.saveAs(zf); const raw = fs.readFileSync(zf);
    ok(raw.slice(0, 2).toString() === "PK" && raw.includes("manifest.json") && raw.includes(code), "HIS 匯出檔可下載並含清單與報告");
    await page.goto(`${base}/orders/${code2}/`, { waitUntil: "load" });
    await click(page.locator("summary", { hasText: "作廢報告" })); await has("作廢後不再顯示於查詢", "作廢前需再次確認"); await look("作廢確認");
    await fill(page.locator("details[open] [name=reason]"), "測試作廢"); await click(B("確認作廢")); await has("報告已作廢", "作廢成功");

    await login("lab");
    await page.goto(`${base}/orders/${code}/upload/`);
    await check(page.locator("[name=kind][value=correction]")); await check(page.getByLabel("血鉀", { exact: true })); await check(page.getByLabel("血中肌酸酐", { exact: true }));
    await files([pdf]); await look("上傳更正"); await click(page.getByRole("button", { name: "上傳" })); await has("這是更正後的報告", "更正報告上傳成功");
    await login("med"); await has("您看過的報告已有更正版", "看過舊版的人收到更正提醒"); await look("更正提醒");

    await login("admin");
    await look("帳號管理"); await click(B("新增帳號")); await look("新增帳號");
    await fill(F("national_id"), "TESTU" + seed); await fill(F("name"), "測試新人"); await choose("unit", "急診"); await check(page.getByLabel("醫護人員")); await click(B("建立並產生預設密碼"));
    await has("只顯示這一次", "建立帳號並顯示預設密碼"); await look("預設密碼");
    await click(B("完成")); await click(page.locator("tr", { hasText: ("TESTU" + seed).slice(-3) }).locator("summary", { hasText: "停用" })); await has("停用後立即無法使用系統", "停用前需再次確認");
    await go("單位與項目"); await look("單位與項目"); await go("存取紀錄"); await look("存取紀錄"); await has("匯出 HIS", "存取紀錄留有操作");
    const news = "測試公告" + seed;
    await go("公告"); await click(B("發布公告")); await fill(F("title"), news); await fill(F("body"), "今晚十點暫停服務,請提早上傳。"); await check(F("important")); await check(F("on_login")); await look("發布公告");
    await click(page.getByRole("button", { name: "發布", exact: true })); await has("公告已發布", "管理者發布公告"); await look("公告管理");
    const no = await page.goto(`${base}/match/`); ok(no.status() === 403, "管理者不能歸戶"); await look("沒有權限");
    await login("lab2"); await has(news, "代檢單位在首頁看板看到新公告"); await look("電子看板");
    await go("公告"); await has("今晚十點暫停服務", "公告頁顯示內容"); await look("公告頁");
    await login("admin"); await go("公告"); await click(page.locator("tr", { hasText: news }).locator("summary", { hasText: "撤下" })); await has("撤下後使用者不會再看到", "撤下前需再次確認"); await submit(page.locator("details[open]").getByRole("button", { name: "確認撤下" })); await has("公告已撤下", "撤下公告");
    await login("fresh"); await has("必須先更改密碼", "預設密碼必須先更改"); await look("更改密碼");
    if (mode === "keyboard") ok(!invisible.size, "鍵盤焦點都看得見", [...invisible].join("\n"));
  } catch (e) {
    ok(false, "流程中斷", String(e).slice(0, 900) + "\n" + page?.url() + "\n" + (await text().catch(() => "")).slice(0, 700));
    if (shots) await page.screenshot({ path: path.join(shots, `${mode}-error.png`), fullPage: true }).catch(() => {});
  }
  ok(!errors.length, "沒有程式錯誤、外部連線或網址個資", [...new Set(errors)].join("\n"));
  await browser.close();
  fs.rmSync(tmp, { recursive: true, force: true });
  console.log(`[${mode}] ${fail ? "FAIL" : "PASS"} I1 ${width}px 主要流程:${pass} 項通過,${fail} 項失敗`);
  process.exit(fail ? 1 : 0);
})();
