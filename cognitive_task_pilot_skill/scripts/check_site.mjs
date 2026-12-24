#!/usr/bin/env node
// 分享網址之前的檢查（只讀取，不登入、不寫入）。
// 用法：node check_site.mjs <網站網址> <Supabase 專案網址> <publishable key> [受保護的檔案路徑…]
// 結束碼：0 全部通過；1 有項目不通過。
const [siteArg, supabaseArg, key, ...paths] = process.argv.slice(2);
if (!key) {
  console.error('用法：node check_site.mjs <網站網址> <Supabase 專案網址> <publishable key> [受保護的檔案路徑…]');
  process.exit(2);
}
if (/^sb_secret_/.test(key)) {
  console.error('這是 secret 金鑰。請只使用 publishable key，並立即到 Supabase 撤換這把金鑰。');
  process.exit(2);
}
const site = new URL(siteArg), supabase = new URL(supabaseArg);
let failed = 0;
const report = (ok, name, detail = '') => { if (!ok) failed++; console.log(`${ok ? '通過' : '不通過'}  ${name}${detail ? `：${detail}` : ''}`); };

for (const path of ['/', ...paths]) {
  const res = await fetch(new URL(path, site), { redirect: 'manual' });
  const to = res.headers.get('location') && new URL(res.headers.get('location'), site);
  const vercel = to?.hostname === 'vercel.com';
  report(res.status >= 300 && res.status < 400 && to?.origin === site.origin && to.pathname === '/login', `未登入開啟 ${path} 會轉到登入頁`,
    vercel ? '被轉到 Vercel 登入頁，同事會進不來。請檢查 Vercel 的 Deployment Protection' : `HTTP ${res.status}${to ? ` → ${to.origin}${to.pathname}` : ''}`);
}
const login = await fetch(new URL('/login', site), { redirect: 'manual' });
const html = await login.text();
report(login.status === 200 && html.includes('name="password"'), '登入頁打得開，而且已接上 Supabase', `HTTP ${login.status}`);

const settings = await fetch(new URL('/auth/v1/settings', supabase), { headers: { apikey: key } });
const auth = settings.ok ? await settings.json() : null;
report(auth?.disable_signup === true, '自行註冊已關閉', auth ? `disable_signup = ${auth.disable_signup}` : `HTTP ${settings.status}`);
report(auth?.external?.anonymous_users === false, '匿名登入已關閉', auth ? `anonymous_users = ${auth.external?.anonymous_users}` : `HTTP ${settings.status}`);

const notes = await fetch(new URL('/rest/v1/task_notes?select=id&limit=1', supabase), { headers: { apikey: key } });
report([401, 403].includes(notes.status), '未登入讀不到筆記資料表', `HTTP ${notes.status}`);

console.log(failed ? `\n${failed} 項不通過，請先不要分享網址。` : '\n全部通過。最後請用無痕視窗，以一個同事帳號實際登入一次。');
process.exit(failed ? 1 : 0);
