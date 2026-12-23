"""SPEC 第 11 節的驗收條件。測試名稱含條件編號。"""
import csv
import io
import json
import re
import zipfile
from datetime import timedelta

import pyotp
import pytest
import time_machine
from django.test import Client
from django.utils import timezone
from pypdf import PdfReader

from core.auth import LOGIN_ERROR, issue_temp_password
from core.adapters.his import read_package
from core.models import AuditLog, Order, Report, UploadDraft, User

from .conftest import PW, html, photo

SECRET = "JBSWY3DPEHPK3PXP"


def plain(r):
    """去掉每次都不同的防偽碼,才能比較兩個頁面是否完全相同。"""
    return re.sub(r'csrfmiddlewaretoken" value="\w+"', "", html(r))


def sign_in(c, user, password=PW):
    return c.post("/login/", {"national_id": user if isinstance(user, str) else user.national_id, "password": password})


# ---------- A 登入 ----------

def test_A1_unknown_account_same_message(w):
    a, b = sign_in(Client(), "TEST777777"), sign_in(Client(), w.users["med"], "wrong")
    assert a.status_code == b.status_code == 400
    assert a.context["error"] == b.context["error"] == LOGIN_ERROR
    for _ in range(6):  # 未建檔帳號鎖定後,訊息仍相同
        a = sign_in(Client(), "TEST777777")
    assert a.context["error"] == LOGIN_ERROR


def test_A2_must_change_default_password(w):
    u = w.users["med"]
    temp = issue_temp_password(u)
    u.save()
    c = Client()
    assert sign_in(c, u, temp).status_code == 302
    for url in ("/", "/reports/", "/orders/new/", "/alerts/", "/login/setup/"):
        assert c.get(url).url == "/password/"
    assert c.post("/orders/new/", w.data()).url == "/password/" and Order.objects.count() == 0
    r = c.post("/password/", {"old": temp, "new": "short", "again": "short"})
    assert r.status_code == 400 and "12" in html(r)
    bad = "abc" + u.national_id.lower() + "xyz"
    assert "不可包含身分證字號" in html(c.post("/password/", {"old": temp, "new": bad, "again": bad}))
    assert c.post("/password/", {"old": temp, "new": "a-new-long-passphrase", "again": "a-new-long-passphrase"}).status_code == 302
    assert c.get("/reports/").status_code == 200


def test_A2_default_password_expires_after_7_days(w):
    u = w.users["med"]
    temp = issue_temp_password(u)
    u.save()
    with time_machine.travel(timezone.now() + timedelta(days=6, hours=23)):
        assert sign_in(Client(), u, temp).status_code == 302
    with time_machine.travel(timezone.now() + timedelta(days=7, minutes=1)):
        assert sign_in(Client(), u, temp).status_code == 400


def test_A3_lock_after_five_failures_for_15_minutes(w):
    u = w.users["med"]
    for _ in range(4):
        sign_in(Client(), u, "wrong")
    assert sign_in(Client(), u).status_code == 302  # 第 5 次之前仍可登入,並歸零
    for _ in range(5):
        sign_in(Client(), u, "wrong")
    assert sign_in(Client(), u).status_code == 400
    with time_machine.travel(timezone.now() + timedelta(minutes=14)):
        assert sign_in(Client(), u).status_code == 400
    with time_machine.travel(timezone.now() + timedelta(minutes=15, seconds=5)):
        assert sign_in(Client(), u).status_code == 302


def test_A3_idle_15_minutes_logs_out(w):
    start = timezone.now()
    c = Client()
    with time_machine.travel(start, tick=False) as t:
        sign_in(c, w.users["med"])
        t.move_to(start + timedelta(minutes=14))
        assert c.get("/reports/").status_code == 200  # 有操作就重新計時
        t.move_to(start + timedelta(minutes=28))
        assert c.get("/reports/").status_code == 200
        t.move_to(start + timedelta(minutes=43, seconds=5))
        assert c.get("/reports/").url.startswith("/login/")


@pytest.mark.parametrize("who", ["clin", "lab", "admin"])
def test_A4_second_factor_always_required(w, who):
    c = Client()
    assert sign_in(c, w.users[who]).url == "/login/verify/"
    assert c.get("/").url.startswith("/login/")
    assert c.post("/login/verify/", {"code": "000000"}).status_code == 400
    assert c.get("/").url.startswith("/login/")
    code = pyotp.TOTP(SECRET).now()
    assert c.post("/login/verify/", {"code": code}).url == "/"
    assert c.get("/").status_code == 302 and not c.get("/").url.startswith("/login/")
    c2 = Client()  # 同一組號碼不能再用一次
    sign_in(c2, w.users[who])
    assert c2.post("/login/verify/", {"code": code}).status_code == 400


def test_A4_medical_staff_second_factor_only_outside(w, settings):
    c = Client()
    assert sign_in(c, w.users["med"]).url == "/"
    settings.NETWORK_MODE = "external"
    c = Client()
    assert sign_in(c, w.users["med"]).url == "/login/verify/"
    assert c.get("/reports/").url.startswith("/login/")
    u = w.users["med2"]
    u.totp_secret = ""
    u.save()
    c = Client()
    r = sign_in(c, u)  # 沒設定過驗證器,不能從院外登入或自行設定
    assert r.status_code == 400 and "請先在院內登入" in html(r)
    assert c.get("/login/setup/").url == "/login/"
    settings.NETWORK_MODE, settings.INTERNAL_NETWORKS = "auto", ["10.0.0.0/8"]
    assert sign_in(Client(REMOTE_ADDR="10.1.2.3"), w.users["med"]).url == "/"
    assert sign_in(Client(REMOTE_ADDR="8.8.8.8"), w.users["med"]).url == "/login/verify/"
    assert sign_in(Client(REMOTE_ADDR="8.8.8.8", headers={"X-Forwarded-For": "10.1.2.3"}), w.users["med"]).url == "/login/verify/"


def test_A4_enroll_needs_fresh_default_password(w):
    u = w.users["clin"]
    u.totp_secret = ""
    u.save()
    assert sign_in(Client(), u).status_code == 400  # 只知道舊密碼的人不能自行綁定驗證器
    temp = issue_temp_password(u)
    u.save()
    c = Client()
    assert sign_in(c, u, temp).url == "/login/setup/"
    page = c.get("/login/setup/")
    secret = page.context["secret"]
    assert c.post("/login/setup/", {"code": "123456"}).status_code == 400
    assert c.post("/login/setup/", {"code": pyotp.TOTP(secret).now()}).status_code == 302
    u.refresh_from_db()
    assert u.totp_secret == secret and secret not in u.totp_cipher


def test_A5_disabled_account_loses_session(w):
    c = w.c["lab"]
    assert c.get("/todo/").status_code == 200
    assert w.c["admin"].post(f"/accounts/{w.users['lab'].pk}/toggle/").status_code == 302
    assert c.get("/todo/").url.startswith("/login/")
    assert sign_in(Client(), w.users["lab"]).context["error"] == LOGIN_ERROR


# ---------- B 權限(完整矩陣在 test_permissions.py) ----------

def test_B2_lab_cannot_reach_other_lab(w):
    o = w.register()
    r = w.upload(o)
    f = r.files.get(role="final")
    other = w.c["lab2"]
    missing = other.get("/orders/S000000-0000/")
    for url in (f"/orders/{o.code}/", f"/orders/{o.code}/upload/", f"/files/{f.pk}/", f"/files/{f.pk}/?download"):
        x = other.get(url)
        assert x.status_code == 404 and plain(x) == plain(missing) and o.name not in html(x)
    assert other.post(f"/orders/{o.code}/upload/", {"files": [w.pdf(o)], "items": [w.k.pk]}).status_code == 404
    other.post("/reports/", {"mrn": o.mrn})
    page = html(other.get("/reports/"))
    assert "共 0 筆" in page and o.name not in page
    assert o.code not in html(other.get("/todo/"))


def test_B3_medical_can_register_but_not_upload_or_attribute(w):
    o = w.register("med")
    assert w.c["med"].post(f"/orders/{o.code}/upload/", {"files": [w.pdf(o)], "items": [w.k.pk]}).status_code == 403
    r = w.upload(o)
    assert w.c["med"].post(f"/reports/{r.pk}/check/", w.doc(o)).status_code == 403
    r.refresh_from_db()
    assert r.status == "pending" and o.reports.count() == 1


# ---------- C 送檢 ----------

def test_C1_new_order_visible_to_chosen_lab(w):
    o = w.register(lab=w.lab1.pk)
    assert o.code in html(w.c["lab"].get("/todo/")) and o.name in html(w.c["lab"].get("/todo/"))
    assert o.code not in html(w.c["lab2"].get("/todo/"))


def test_C2_duplicate_warning(w):
    o = w.register()
    same = w.data(mrn=o.mrn, national_id=o.national_id, name=o.name)
    r = w.c["med"].post("/orders/new/", same)
    assert r.status_code == 400 and f"可能重複:送檢編號 {o.code}" in html(r)
    assert Order.objects.count() == 1
    r = w.c["med"].post("/orders/new/", {**same, "ack": r.context["ack"]})
    assert r.status_code == 302 and Order.objects.count() == 2


def test_C3_upload_keeps_single_order(w):
    o = w.register()
    w.upload(o)
    assert Order.objects.count() == 1 and o.reports.count() == 1


def test_C4_unmatched_report_creates_no_order(w):
    w.register()
    r = w.c["lab"].post("/upload/", {"files": [w.pdf()], "items": [w.k.pk]})
    assert r.status_code == 302 and Order.objects.count() == 1
    rep = Report.objects.get()
    assert rep.status == "unmatched" and rep.order is None and rep.lab == w.lab1
    assert "代檢甲" in html(w.c["clin"].get("/unmatched/"))
    o = Order.objects.get()
    assert w.c["clin"].post(f"/reports/{rep.pk}/link/", {"order": o.code}).status_code == 302
    rep.refresh_from_db()
    assert rep.order == o and rep.status == "pending" and rep.kind == "partial" and Order.objects.count() == 1


# ---------- D 檔案 ----------

@pytest.mark.parametrize("fmt,name", [("JPEG", "a.jpg"), ("PNG", "a.png"), ("HEIF", "a.heic")])
def test_D1_photo_formats_accepted(w, fmt, name):
    o = w.register()
    r = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [photo(fmt, name, o)], "items": [w.k.pk]})
    assert r.status_code == 302 and r.url.startswith("/drafts/")
    r = w.c["lab"].post(r.url, w.doc(o))
    assert r.status_code == 302
    assert o.reports.get().files.filter(role="original").count() == 1


def test_D1_pdf_accepted(w):
    assert w.upload(w.register()).files.get().content_type == "application/pdf"


@pytest.mark.parametrize("name,data", [
    ("report.pdf", b"MZ\x90\x00 this is a program"), ("report.pdf", None), ("photo.png", b"%PDF-1.4 fake"),
    ("photo.jpg", b"<html><script>alert(1)</script>"), ("broken.pdf", b"%PDF-1.7\ngarbage"), ("x.exe", b"%PDF-1.7\n")])
def test_D1_disguised_files_rejected(w, name, data):
    from django.core.files.uploadedfile import SimpleUploadedFile
    o = w.register()
    data = data or photo().read()  # 副檔名是 pdf,內容其實是 JPG
    r = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [SimpleUploadedFile(name, data)], "items": [w.k.pk]})
    assert r.status_code == 400 and not o.reports.exists() and not UploadDraft.objects.exists()


def test_D1_over_20mb_rejected(w):
    from django.core.files.uploadedfile import SimpleUploadedFile
    o = w.register()
    big = SimpleUploadedFile("big.pdf", w.pdf(o).read() + b"\0" * (20 * 1024 * 1024))
    r = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [big], "items": [w.k.pk]})
    assert r.status_code == 400 and "20 MB" in html(r) and not o.reports.exists()


def test_D2_photos_merged_in_order(w):
    o = w.register()
    shots = [photo(size=(600, 800)), photo(size=(700, 800)), photo(size=(500, 800))]
    r = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": shots, "items": [w.k.pk]})
    w.c["lab"].post(r.url, w.doc(o))
    f = o.reports.get().files.get(role="final")
    pages = PdfReader(io.BytesIO(w.c["lab"].get(f"/files/{f.pk}/").content)).pages
    ratios = [round(float(p.mediabox.width / p.mediabox.height), 2) for p in pages]
    assert ratios == [0.75, 0.88, 0.62]


def test_D3_ocr_is_not_formal_until_confirmed(w, settings):
    settings.OCR_ENGINE = "core.adapters.ocr.FixedEngine"
    o = w.register()
    r = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [photo()], "items": [w.k.pk]})
    page = w.c["lab"].get(r.url)
    assert 'value="T000101"' in html(page)  # 有帶出辨識結果
    assert not Report.objects.exists()
    o.refresh_from_db()
    assert o.status == "waiting"
    d = w.doc(o)
    d.pop("ok")
    assert w.c["lab"].post(r.url, d).status_code == 400 and not Report.objects.exists()
    assert w.c["lab"].post(r.url, w.doc(o)).status_code == 302
    rep = Report.objects.get()
    assert rep.doc_mrn == o.mrn and rep.doc_confirmed


# ---------- E 核對與歸戶 ----------

@pytest.mark.parametrize("field,value", [("mrn", "WRONG1"), ("national_id", "TEST999998"), ("name", "別人"), ("national_id", "")])
def test_E1_any_mismatch_blocks(w, field, value):
    r = w.upload(w.register())
    x = w.attribute(r, **{field: value})
    assert x.status_code == 400 and "不能歸戶" in html(x) and r.status == "pending"
    assert w.attribute(r).status_code == 302 and r.status == "attributed"


def test_E2_pending_report_visible_with_warning(w):
    o = w.register()
    r = w.upload(o)
    page = html(w.c["med2"].get(f"/orders/{o.code}/"))
    assert "待檢驗科確認" in page and "請自行核對病患姓名與病歷號" in page
    assert w.c["med2"].get(f"/files/{r.files.get().pk}/").status_code == 200


def test_E3_partial_until_all_items_arrive(w):
    o = w.register()
    a = w.upload(o, items=[w.k])
    o.refresh_from_db()
    assert o.status == "partial" and "部分回報" in html(w.c["med"].get(f"/orders/{o.code}/"))
    w.attribute(a)
    o.refresh_from_db()
    assert o.status == "partial"
    r = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [w.pdf(o)], "items": [w.cr.pk]})
    assert r.status_code == 400  # 已有報告,必須選擇補齊或更正
    b = w.upload(o, items=[w.cr], kind="partial")
    o.refresh_from_db()
    assert o.status == "reported"
    w.attribute(b)
    o.refresh_from_db()
    assert o.status == "done"


def test_E4_correction_shows_new_keeps_old_and_reminds(w):
    o = w.register()
    old = w.upload(o)
    w.attribute(old)
    w.c["med"].get(f"/orders/{o.code}/")
    new = w.upload(o, kind="correction")
    old.refresh_from_db()
    assert old.status == "superseded" and new.status == "pending" and new.version == 2
    reminded, other = html(w.c["med"].get("/reports/")), html(w.c["med2"].get("/reports/"))
    assert "已有更正版" in reminded and "已有更正版" not in other
    page = html(w.c["med"].get(f"/orders/{o.code}/"))
    assert "這是更正後的報告" in page and "查看舊版" in page
    assert page.count('<iframe class="doc"') == 1 and f'src="/files/{new.files.get().pk}/#' in page
    assert w.c["med"].get(f"/files/{old.files.get().pk}/").status_code == 200
    assert "已有更正版" not in html(w.c["med"].get("/reports/"))


def test_E5_missing_id_needs_reason_and_alternatives(w):
    r = w.c["med"].post("/orders/new/", w.data(national_id=""))
    assert r.status_code == 400 and "沒有證號的原因" in html(r) and not Order.objects.exists()
    r = w.c["med"].post("/orders/new/", w.data(national_id="", no_id_reason="newborn"))
    assert r.status_code == 400 and "出生日期" in html(r) and not Order.objects.exists()
    dob = str(timezone.localdate())
    r = w.upload(w.register(national_id="", no_id_reason="newborn", birth_date=dob))
    for bad in ({"birth_date": "2020-01-01"}, {"birth_date": ""}, {"mrn": "X9"}, {"name": "別人"}):
        assert w.attribute(r, **bad).status_code == 400 and r.status == "pending"
    assert w.attribute(r).status_code == 302 and r.status == "attributed"
    r = w.upload(w.register(national_id="", no_id_reason="unknown", name="無名氏一"))
    for bad in ({"mrn": "X9"}, {"name": "別人"}):
        assert w.attribute(r, **bad).status_code == 400
    assert w.attribute(r).status_code == 302 and r.status == "attributed"


def test_E6_foreign_resident_number_works(w):
    o = w.register(national_id="A800000014", name="TEST FOREIGNER")
    w.c["med"].post("/reports/", {"national_id": "a800000014"})
    assert o.code in html(w.c["med"].get("/reports/"))
    assert w.attribute(w.upload(o)).status_code == 302
    o = w.register(national_id="AB12345", name="TEMP ID PERSON")  # 格式不同的臨時證號:警告後可繼續
    assert w.attribute(w.upload(o)).status_code == 302


# ---------- F 危急值與提醒 ----------

def test_F1_critical_needs_notice_before_done(w):
    o = w.register()
    r = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [w.pdf(o)], "items": [w.k.pk, w.cr.pk], "critical": "on"})
    assert r.status_code == 400 and "請先打電話" in html(r)
    rep = w.upload(o, critical="on", called="on")
    w.attribute(rep)
    o.refresh_from_db()
    assert rep.status == "attributed" and o.status == "reported" and o.critical_open
    assert "危急值未通知" in html(w.c["med"].get(f"/orders/{o.code}/"))
    assert w.notice(o).status_code == 302
    o.refresh_from_db()
    assert o.status == "done" and not o.critical_open


def test_F1_phone_call_before_upload(w):
    o = w.register()
    w.notice(o)
    w.attribute(w.upload(o, critical="on", called="on"))
    o.refresh_from_db()
    assert o.status == "done"
    w.attribute(w.upload(o, critical="on", called="on", kind="correction"))
    o.refresh_from_db()
    assert o.status == "reported" and o.critical_open  # 更正後的危急值要重新通知


def test_F2_overdue_and_unread_lists(w):
    old = str(timezone.localdate() - timedelta(days=3))
    late = w.register(order_date=old)
    unread = w.register()
    r = w.upload(unread)
    Report.objects.filter(pk=r.pk).update(uploaded_at=timezone.now() - timedelta(hours=25))
    fresh = w.register()
    w.upload(fresh)

    def sections(who):
        return {t: {o.code for o in q} for t, _, q in w.c[who].get("/alerts/").context["sections"]}

    for who in ("med", "clin"):
        s = sections(who)
        assert s["逾期未回報"] == {late.code} and s["超過 24 小時未讀"] == {unread.code}
    assert not any(sections("med2").values())  # 別的單位
    w.c["med"].get(f"/orders/{unread.code}/")
    assert sections("med")["超過 24 小時未讀"] == set()


# ---------- G 查詢與匯出 ----------

@pytest.mark.parametrize("field", ["mrn", "national_id", "name"])
def test_G1_search_each_key_and_download(w, field):
    for _ in range(3):
        w.register()
    o = w.register(name="獨特姓名")
    r = w.upload(o)
    c = w.c["med"]
    c.post("/reports/", {field: getattr(o, field)})
    page = html(c.get("/reports/"))
    assert "共 1 筆" in page and o.code in page
    view = html(c.get(f"/orders/{o.code}/"))
    url = f"/files/{r.files.get().pk}/?download"
    assert url in view
    d = c.get(url)
    assert d.status_code == 200 and d.content[:5] == b"%PDF-" and "attachment" in d["Content-Disposition"]


def test_G2_export_readable_and_matches(w):
    o = w.register(name="=1+1 測試")
    done = w.upload(o)
    pending = w.upload(w.register())
    w.attribute(done)
    assert w.c["clin"].post("/export/", {"reports": [pending.pk, done.pk]}).status_code == 302  # 含未歸戶,整批拒絕
    assert not AuditLog.objects.filter(action="匯出 HIS").exists()
    r = w.c["clin"].post("/export/", {"reports": [done.pk]})
    m = read_package(r.content)["reports"]
    assert len(m) == 1
    x = m[0]
    assert (x["order_code"], x["mrn"], x["national_id"], x["name"], x["lab"]) == (o.code, o.mrn, o.national_id, o.name, "代檢甲")
    assert x["items"] == ["血鉀", "肌酸酐"] and x["sha256"] == done.files.get().sha256
    z = zipfile.ZipFile(io.BytesIO(r.content))
    row = next(csv.DictReader(io.StringIO(z.read("manifest.csv").decode("utf-8-sig"))))
    assert row["name"].startswith("'=")  # 防止試算表把姓名當公式執行
    assert row["mrn"] == o.mrn
    assert o.name not in "".join(z.namelist()) and o.national_id not in "".join(z.namelist())
    done.refresh_from_db()
    assert done.exported_at
    new = w.upload(o, kind="correction")
    w.attribute(new)
    assert "需要重新匯出" in html(w.c["clin"].get("/export/"))


# ---------- H 紀錄 ----------

def test_H1_every_operation_is_logged(w, settings):
    c, last = w.c, []

    def expect(action):
        assert AuditLog.objects.filter(action=action, pk__gt=last[-1] if last else 0).exists(), action
        last.append(AuditLog.objects.first().pk)

    x = Client()
    sign_in(x, w.users["med2"], "wrong"); expect("登入失敗")
    sign_in(x, w.users["med2"]); expect("登入")
    x.post("/password/", {"old": PW, "new": "another-long-passphrase", "again": "another-long-passphrase"}); expect("更改密碼")
    x.post("/logout/"); expect("登出")
    o = w.register(); expect("送檢登錄")
    c["med"].post("/orders/lookup/", {"mrn": o.mrn}); expect("帶出病患資料")
    c["med"].post(f"/orders/{o.code}/edit/", {**w.data(mrn=o.mrn, name="改名"), "reason": "打錯"})
    r = c["med"].post(f"/orders/{o.code}/edit/", {**w.data(mrn=o.mrn, name="改名"), "reason": "打錯"})
    d = {**w.data(mrn=o.mrn, name="改名", national_id=o.national_id), "reason": "打錯"}
    r = c["med"].post(f"/orders/{o.code}/edit/", d)
    if r.status_code == 400:
        c["med"].post(f"/orders/{o.code}/edit/", {**d, "ack": r.context["ack"]})
    expect("修改送檢登錄")
    o.refresh_from_db()
    c["lab"].get("/todo/"); expect("查看尚未回報清單")
    a = w.upload(o, critical="on", called="on"); expect("上傳報告")
    c["med"].post("/reports/", {"mrn": o.mrn}); expect("查詢報告")
    c["med"].get(f"/orders/{o.code}/"); expect("檢視報告")
    c["med"].get(f"/files/{a.files.get().pk}/"); expect("開啟報告檔案")
    c["med"].get(f"/files/{a.files.get().pk}/?download"); expect("下載報告")
    w.notice(o); expect("填寫危急值通知")
    c["clin"].get(f"/reports/{a.pk}/check/"); expect("核對報告")
    w.attribute(a, mrn="X"); expect("歸戶未通過")
    w.attribute(a); expect("歸戶")
    c["clin"].post("/export/", {"reports": [a.pk]}); expect("匯出 HIS")
    b = w.upload(o, kind="correction"); expect("上傳更正報告")
    c["clin"].post(f"/reports/{b.pk}/void/", {"reason": "錯"}); expect("作廢報告")
    p = c["lab"].post(f"/orders/{o.code}/upload/", {"files": [photo()], "items": [w.k.pk]}); expect("上傳照片待核對")
    c["lab"].post(p.url, {"discard": 1}); expect("取消照片上傳")
    c["lab"].post("/upload/", {"files": [w.pdf()], "items": [w.k.pk]}); expect("上傳報告")
    c["clin"].get("/unmatched/"); expect("查看待處理清單")
    o2 = w.register(items=[w.k.pk])
    c["clin"].post(f"/reports/{Report.objects.get(status='unmatched').pk}/link/", {"order": o2.code}); expect("對應待處理報告")
    o3 = w.register()
    c["med"].post(f"/orders/{o3.code}/cancel/", {"reason": "重複"}); expect("取消送檢")
    c["med"].get("/alerts/"); expect("查看提醒")
    ad = c["admin"]
    ad.get("/accounts/"); expect("查看帳號清單")
    ad.post("/accounts/new/", {"national_id": "TEST800099", "name": "新人", "unit": w.er.pk, "roles": ["med"]}); expect("建立帳號")
    n = User.objects.get(national_id="TEST800099")
    ad.post(f"/accounts/{n.pk}/reset/"); expect("重設密碼")
    ad.post(f"/accounts/{n.pk}/reset/", {"totp": "on"}); expect("重設密碼與驗證器")
    ad.post(f"/accounts/{n.pk}/toggle/"); expect("停用帳號")
    ad.post(f"/accounts/{n.pk}/toggle/"); expect("啟用帳號")
    ad.post("/units/", {"what": "lab", "name": "新代檢"}); expect("新增單位")
    ad.post("/units/", {"what": "item", "name": "新項目", "days": "1"}); expect("新增檢驗項目")
    ad.get("/audit/"); expect("查看存取紀錄")
    c["med"].get("/accounts/"); expect("拒絕存取")
    for e in AuditLog.objects.all():  # 有時間、人員、對象,且不含個資
        assert e.at and (e.user or e.action == "登入失敗")
        text = e.target + e.detail
        assert "測試病患" not in text and "改名" not in text and "TEST" not in text
    assert AuditLog.objects.filter(action="歸戶", target=a.ref, user=w.users["clin"]).exists()


def test_H1_no_way_to_change_log_in_platform(w):
    w.c["admin"].get("/accounts/")
    before = AuditLog.objects.count()
    for m in ("post", "put", "patch", "delete"):
        getattr(w.c["admin"], m)("/audit/")
    assert AuditLog.objects.count() >= before
    from core.urls import urlpatterns
    assert [str(p.pattern) for p in urlpatterns if "audit" in str(p.pattern)] == ["audit/"]


def test_H2_ids_masked_in_lists(w):
    o = w.register(national_id="A123456789")
    r = w.upload(o)
    for who, url in (("med", "/reports/"), ("lab", "/todo/"), ("lab", "/reports/"), ("clin", "/match/"), ("clin", "/alerts/"),
                     ("clin", "/unmatched/"), ("clin", "/export/")):
        assert "A123456789" not in html(w.c[who].get(url)), url
    assert "A12****789" in html(w.c["med"].get("/reports/"))
    assert "A123456789" in html(w.c["med"].get(f"/orders/{o.code}/"))
    w.attribute(r)
    assert "A123456789" not in html(w.c["clin"].get("/export/"))
    assert "TEST800001" not in html(w.c["admin"].get("/accounts/"))


def test_I1_pages_are_traditional_chinese(w):
    """桌機與手機的實際操作在 e2e/ 以瀏覽器測試;這裡確認語言設定。"""
    for who, url in (("med", "/reports/"), ("lab", "/todo/"), ("clin", "/match/"), ("admin", "/accounts/")):
        r = w.c[who].get(url)
        assert '<html lang="zh-Hant">' in html(r) and 'name="viewport"' in html(r)
    r = w.c["med"].post("/orders/new/", {})
    assert "請填寫或選擇" in html(r) and "This field" not in html(r) and "這個欄位" not in html(r)



def test_U7_glossary_terms_in_ui():
    """CONTEXT.md 列為「避免使用」的名詞不得出現在畫面與訊息中。"""
    from pathlib import Path

    from django.conf import settings
    avoid = "合作醫院|外送單位|委託單位|開單單位|送檢單(?!位)|申請單|訂單|補發|重傳|比對"
    files = [*Path(settings.BASE_DIR, "core/templates").rglob("*.html"), Path(settings.BASE_DIR, "static/app.js"),
             *(Path(settings.BASE_DIR, "core", f) for f in ("views.py", "forms.py", "services.py", "models.py", "context.py"))]
    assert len(files) > 25
    for f in files:
        assert not re.search(avoid, f.read_text("utf-8")), (f.name, re.search(avoid, f.read_text("utf-8")))


assert json
