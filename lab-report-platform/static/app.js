"use strict";
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-fill]");
  if (b) {
    document.querySelector("[name=national_id]").value = b.dataset.fill;
    document.querySelector("[name=password]").focus();
  }
});
document.addEventListener("submit", (e) => {
  // 避免連按兩次重複送出;匯出是下載,不鎖定
  const f = e.target;
  if (f.dataset.sent) { e.preventDefault(); return; }
  if (f.dataset.repeat === undefined) f.dataset.sent = "1";
  const b = f.querySelector("[data-busy]");
  if (b) { b.dataset.label = b.textContent; b.textContent = b.dataset.busy; }
});
window.addEventListener("pageshow", () => {
  document.querySelectorAll("form").forEach((f) => delete f.dataset.sent);
  document.querySelectorAll("[data-label]").forEach((b) => { b.textContent = b.dataset.label; });
});
const mrn = document.querySelector("[data-lookup] [name=mrn]");
if (mrn) mrn.addEventListener("change", async () => {
  const form = mrn.form, note = document.getElementById("lookup-note");
  if (!mrn.value.trim()) return;
  const body = new FormData();
  body.append("mrn", mrn.value);
  body.append("csrfmiddlewaretoken", form.csrfmiddlewaretoken.value);
  try {
    const r = await fetch(form.dataset.lookup, { method: "POST", body });
    if (!r.ok) return;
    const d = await r.json();
    if (d.name === undefined) { note.textContent = "這個病歷號第一次登錄,請填寫病患資料。"; return; }
    for (const k of ["national_id", "name", "no_id_reason", "birth_date"]) form.elements[k].value = d[k];
    note.textContent = "已帶出先前登錄的病患資料,請核對。";
  } catch { note.textContent = "無法帶出資料,請自行填寫。"; }
});
const crit = document.querySelector("[name=critical]");
if (crit) {
  const row = document.getElementById("called");
  const show = () => { row.hidden = !crit.checked; };
  crit.addEventListener("change", show);
  show();
}
