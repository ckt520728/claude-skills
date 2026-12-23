"""獨立驗收找到的缺陷。每個測試對應驗收報告的一項。"""
import io
import re
import threading
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings as conf
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import Client
from django.utils import timezone

from core import services
from core.adapters.storage import MemoryStorage
from core.auth import DEMO_IDS, demo_password
from core.models import AuditLog, Order, Patient, Report, UploadDraft, User

from .conftest import PW, html, photo


def edit(w, o, who="clin", **k):
    o.refresh_from_db()
    d = {"mrn": o.mrn, "national_id": o.national_id, "name": o.name, "no_id_reason": o.no_id_reason,
         "birth_date": o.birth_date or "", "order_date": o.order_date, "dept": o.dept_id, "lab": o.lab_id,
         "due_date": o.due_date, "his_no": o.his_no, "items": [i.pk for i in o.items.all()], "reason": "更正", **k}
    r = w.c[who].post(f"/orders/{o.code}/edit/", d)
    if r.status_code == 400 and r.context["ack"]:
        r = w.c[who].post(f"/orders/{o.code}/edit/", {**d, "ack": r.context["ack"]})
    o.refresh_from_db()
    return r


def run_together(*jobs):
    gate, out = threading.Barrier(len(jobs)), []

    def go(job):
        try:
            gate.wait(10)
            out.append(job())
        except Exception as e:
            out.append(e)
        finally:
            connection.close()

    ts = [threading.Thread(target=go, args=(j,)) for j in jobs]
    [t.start() for t in ts]
    [t.join(30) for t in ts]
    return out


# ---------- 缺陷 0:確認與取消同時發生 ----------

@pytest.mark.django_db(transaction=True)
def test_D2_confirm_and_discard_together_never_loses_file(w):
    for _ in range(6):
        o = w.register()
        url = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [photo(size=(300, 400))], "items": [w.k.pk]}).url
        a, b = Client(), Client()
        a.force_login(w.users["lab"]), b.force_login(w.users["lab"])
        run_together(lambda: a.post(url, w.doc(o)), lambda: b.post(url, {"discard": "1"}))
        assert not UploadDraft.objects.exists()
        for r in o.reports.all():
            assert all(f.key in MemoryStorage.data for f in r.files.all())
        if not o.reports.exists():
            assert not [k for k in MemoryStorage.data if k not in set(Report.objects.values_list("files__key", flat=True))]


def test_D2_discard_after_confirm_keeps_file(w):
    o = w.register()
    url = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [photo()], "items": [w.k.pk]}).url
    d = UploadDraft.objects.get()
    w.c["lab"].post(url, w.doc(o))
    with pytest.raises(services.Problem):
        services.drop_draft(d)
    assert all(f.key in MemoryStorage.data for f in o.reports.get().files.all())


# ---------- 缺陷 1:更正與作廢提醒 ----------

def reminded(w, who="med"):
    return "已有更正版" in html(w.c[who].get("/orders/new/"))


def test_E4_reminder_after_two_corrections(w):
    o = w.register()
    w.upload(o)
    w.c["med"].get(f"/orders/{o.code}/")
    w.upload(o, kind="correction")
    w.upload(o, kind="correction")
    assert reminded(w) and not reminded(w, "med2")
    w.c["med"].get(f"/orders/{o.code}/")
    assert not reminded(w)


def test_E4_reminder_after_correction_was_voided(w):
    o = w.register()
    w.upload(o)
    w.c["med"].get(f"/orders/{o.code}/")
    r = w.upload(o, kind="correction")
    w.c["clin"].post(f"/reports/{r.pk}/void/", {"reason": "x"})
    w.upload(o)
    assert reminded(w)


def test_E4_opening_file_or_check_page_counts_as_read(w):
    for who, url in (("clin", "/reports/{r}/check/"), ("med", "/files/{f}/")):
        o = w.register()
        r = w.upload(o)
        w.c[who].get(url.format(r=r.pk, f=r.files.get().pk))
        w.upload(o, kind="correction")
        assert reminded(w, who)


def test_E4_partial_supplement_is_not_a_correction(w):
    o = w.register()
    w.upload(o, items=[w.k])
    w.c["med"].get(f"/orders/{o.code}/")
    w.upload(o, items=[w.cr], kind="partial")
    assert not reminded(w)


def test_E4_reader_is_told_when_report_is_voided(w):
    o = w.register()
    r = w.upload(o)
    w.c["med"].get(f"/orders/{o.code}/")
    w.c["clin"].post(f"/reports/{r.pk}/void/", {"reason": "傳錯病患"})
    told = lambda who: "您看過的報告已作廢" in html(w.c[who].get("/orders/new/"))  # noqa: E731
    assert told("med") and not told("med2")
    page = html(w.c["med"].get(f"/orders/{o.code}/"))
    assert "1 份報告已作廢" in page
    assert not told("med")


# ---------- 缺陷 2:換過代檢單位 ----------

def test_B2_S2_new_lab_cannot_open_old_labs_reports(w):
    o = w.register()
    old = w.upload(o)
    new = w.upload(o, kind="correction")
    w.c["clin"].post(f"/reports/{new.pk}/void/", {"reason": "x"})
    assert edit(w, o, lab=w.lab2.pk).status_code == 302 and o.lab == w.lab2
    f = old.files.get()
    for who in ("lab", "lab2"):
        assert w.c[who].get(f"/files/{f.pk}/").status_code == 404
    page = html(w.c["lab2"].get(f"/orders/{o.code}/"))
    assert f"/files/{f.pk}/" not in page and "代檢甲人員" not in page
    assert w.c["clin"].get(f"/files/{f.pk}/").status_code == 200


# ---------- 缺陷 3:展示帳號 ----------

def test_S4_demo_accounts_die_with_demo_mode(w, settings):
    settings.DEMO_MODE = True
    call_command("seed_demo")
    assert demo_password() in html(Client().get("/login/"))
    c = Client()
    c.post("/login/", {"national_id": "TEST900005", "password": demo_password()})
    pending = Client()
    pending.post("/login/", {"national_id": "TEST900005", "password": demo_password()})
    c.post("/login/verify/", {"code": "123456"})
    assert c.get("/accounts/").status_code == 200
    settings.DEMO_MODE = False
    assert c.get("/accounts/").url.startswith("/login/")  # 已登入的也失效
    assert pending.get("/login/verify/").url == "/login/"
    for i in DEMO_IDS:
        assert Client().post("/login/", {"national_id": i, "password": demo_password()}).status_code == 400
    assert demo_password() not in html(Client().get("/login/"))


def test_S4_no_secret_in_any_source_file(db):
    root = Path(conf.BASE_DIR)
    files = [f for d in ("core", "config", "static", "scripts", "deploy") for f in (root / d).rglob("*") if f.suffix in
             (".py", ".html", ".js", ".sh", ".ps1", ".yaml")] + [root / "compose.yaml", root / "Dockerfile"]
    assert len(files) > 60
    literal = re.compile(r"""(?i)(password|secret|_key)\w*["']?\s*[:=]\s*["'][^"'${}\s.:<]{8,}["']""")
    base32 = re.compile(r"\b(?=[A-Z]*[2-7])[A-Z2-7]{16,}\b")
    assert literal.search('PASSWORD = "abc-def-2026"') and base32.search('x = "JBSWY3DPEHPK3PXP"')
    for f in files:
        for line in f.read_text("utf-8").splitlines():
            assert not literal.search(line) and not base32.search(line), (f.name, line.strip())


# ---------- 缺陷 4:MPO ----------

def test_D1_multi_picture_jpg_from_phones(w):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (600, 800), "white").save(b, "MPO", save_all=True, append_images=[Image.new("RGB", (300, 400), "gray")])
    o = w.register()
    r = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [SimpleUploadedFile("IMG_0001.JPG", b.getvalue())], "items": [w.k.pk]})
    assert r.status_code == 302 and r.url.startswith("/drafts/")
    w.c["lab"].post(r.url, w.doc(o))
    f = o.reports.get().files.get(role="original")
    assert f.content_type == "image/jpeg" and w.c["lab"].get(f"/files/{f.pk}/").content == b.getvalue()


# ---------- 缺陷 5:紀錄檔 ----------

@pytest.mark.django_db(transaction=True)
def test_S5_same_account_created_together(w, caplog, capfd):
    cs = [Client() for _ in range(3)]
    [c.force_login(w.users["admin"]) for c in cs]
    d = {"national_id": "TEST810001", "name": "新人甲", "unit": w.er.pk, "roles": ["med"]}
    out = run_together(*[lambda c=c: c.post("/accounts/new/", d).status_code for c in cs])
    assert sorted(out) == [200, 400, 400] and User.objects.filter(national_id="TEST810001").count() == 1
    assert "TEST810001" not in caplog.text + "".join(capfd.readouterr())


def test_S5_log_formatter_hides_exception_text():
    import logging
    import sys

    import config.settings as real
    from core.logs import SafeFormatter
    assert real.LOGGING["formatters"]["safe"]["()"] == "core.logs.SafeFormatter"
    assert all(h["formatter"] == "safe" for h in real.LOGGING["handlers"].values())
    value = "A123" + "456789"
    try:
        raise ValueError(f"Key (national_id)=({value}) already exists")
    except ValueError:
        rec = logging.LogRecord("x", 40, "f", 1, "Internal Server Error", None, sys.exc_info())
    text = SafeFormatter().format(rec)
    assert "A123456789" not in text and "ValueError" in text and "test_regressions" in text


# ---------- 缺陷 6:沒有證號的病患改成另一人 ----------

def test_E5_changing_newborn_identity_requires_recheck(w):
    today = timezone.localdate()

    def newborn():
        o = w.register(national_id="", no_id_reason="newborn", birth_date=str(today))
        r = w.upload(o)
        w.attribute(r)
        assert r.status == "attributed"
        return o, r

    for change in ({"name": "別人"}, {"name": "別人", "birth_date": str(today - timedelta(days=1))},
                   {"birth_date": str(today - timedelta(days=1)), "national_id": "A123456789", "no_id_reason": ""}):
        o, r = newborn()
        assert edit(w, o, **change).status_code == 302
        r.refresh_from_db()
        assert r.status == "pending", change
    o, r = newborn()
    edit(w, o, national_id="A123456789", no_id_reason="", name="取名後")
    r.refresh_from_db()
    assert r.status == "attributed"  # 取得證號才是補登


# ---------- 缺陷 7:紀錄 ----------

def test_H1_every_list_and_page_with_patients_is_logged(w):
    o = w.register()
    r = w.upload(o)
    draft = w.c["lab"].post(f"/orders/{w.register().code}/upload/", {"files": [photo()], "items": [w.k.pk]}).url
    w.c["lab"].post("/upload/", {"files": [w.pdf()], "items": [w.k.pk]})
    un = Report.objects.get(status="unmatched")
    for who, url in (("med", "/reports/"), ("med", "/reports/?page=1"), ("lab", "/todo/"), ("clin", "/match/"), ("clin", "/export/"),
                     ("clin", "/unmatched/"), ("clin", f"/reports/{un.pk}/link/"), ("clin", f"/reports/{r.pk}/check/"),
                     ("clin", "/alerts/"), ("med", f"/orders/{o.code}/"), ("lab", draft + "file/")):
        n = AuditLog.objects.filter(user=w.users[who]).count()
        assert w.c[who].get(url).status_code == 200
        assert AuditLog.objects.filter(user=w.users[who]).count() == n + 1, url


def test_H1_first_admin_is_logged(db):
    call_command("create_admin", "TEST820001", "首任管理者")
    u = User.objects.get(national_id="TEST820001")
    assert AuditLog.objects.filter(action="建立帳號", target=f"帳號#{u.pk}").exists()


# ---------- 缺陷 8:危急值 ----------

def test_F_critical_first_in_every_list(w):
    a = w.register(due_date=str(timezone.localdate()))
    b = w.register(due_date=str(timezone.localdate() + timedelta(days=5)))
    w.upload(a, items=[w.k])
    w.upload(b, items=[w.k], critical="on", called="on")
    for who, url in (("lab", "/todo/"), ("med", "/reports/"), ("clin", "/match/")):
        page = html(w.c[who].get(url))
        assert page.index(b.name) < page.index(a.name), url
    for crit in ({}, {"critical": "on", "called": "on"}):
        w.c["lab"].post("/upload/", {"files": [w.pdf()], "items": [w.k.pk], **crit})
    assert [r.critical for r in w.c["clin"].get("/unmatched/").context["reports"]] == [True, False]
    assert "「待處理」中有 1 份危急值報告" in html(w.c["clin"].get("/alerts/"))
    assert "「待處理」中有" not in html(w.c["med"].get("/alerts/"))


def test_F1_phone_first_for_remaining_items(w):
    o = w.register()
    w.attribute(w.upload(o, items=[w.k]))
    assert f"/orders/{o.code}/notice/" in html(w.c["med"].get(f"/orders/{o.code}/"))
    w.notice(o)
    w.attribute(w.upload(o, items=[w.cr], kind="partial", critical="on", called="on"))
    o.refresh_from_db()
    assert o.status == "done"


# ---------- 缺陷 9:訊息 ----------

def test_U5_messages_say_what_to_do_next(w):
    today = timezone.localdate()
    nxt = re.compile("請|改用|可重新")
    cases = [
        ("med", "/orders/new/", w.data(order_date="abc")), ("med", "/orders/new/", w.data(order_date=str(today + timedelta(days=2)))),
        ("med", "/orders/new/", w.data(due_date=str(today - timedelta(days=2)))), ("med", "/orders/new/", w.data(name="長" * 90)),
        ("med", "/orders/new/", w.data(items=["99999"])), ("med", "/orders/new/", w.data(items=["abc"])),
        ("med", "/orders/new/", w.data(lab="99999")), ("med", "/orders/new/", w.data(birth_date="2999-01-01")),
        ("med", "/reports/", {"date_from": "abc"}), ("med", "/password/", {"old": "x", "new": "y" * 14, "again": "y" * 14}),
        ("med", "/password/", {"old": PW, "new": "password1234", "again": "password1234"}),
        ("admin", "/accounts/new/", {"national_id": "TEST800001", "name": "x", "unit": w.er.pk, "roles": ["med"]}),
        ("admin", "/accounts/new/", {"national_id": "TEST800077", "name": "x", "unit": w.er.pk, "roles": ["zzz"]}),
        ("admin", "/board/new/", {"title": "長" * 61, "body": "x", "audience": "all", "start": str(today)})]
    o = w.register()
    cases += [("med", f"/orders/{o.code}/notice/", {"date": "x", "received": "x", "notified": "25:99", "doctor": "d"}),
              ("lab", f"/orders/{o.code}/upload/", {"items": ["x"]}), ("lab", f"/orders/{o.code}/upload/", {"items": [w.k.pk]})]
    for who, url, d in cases:
        r = w.c[who].post(url, d)
        msg = r.context["error"] if "error" in r.context else " ".join(e for v in r.context["form"].errors.values() for e in v)
        assert msg and nxt.search(msg), (url, d, msg)
        assert "選擇有效" not in msg and "不是一個有效" not in msg and "輸入有效" not in msg and not re.search("[a-z]{4}", msg), msg


def test_U5_flash_messages(w):
    rep = w.upload(w.register())

    def flash(who, url, d):
        return [str(m) for m in w.c[who].post(url, d, follow=True).context["messages"]]

    assert flash("clin", f"/reports/{rep.pk}/void/", {"reason": "長" * 201}) == ["「理由」最多 200 個字,請縮短後再送出。"]
    assert flash("clin", f"/reports/{rep.pk}/void/", {}) == ["請填寫理由後再送出。"]
    assert "請" in flash("admin", "/units/", {"what": "zzz", "name": "x"})[0]
    assert "請" in flash("admin", "/units/", {"what": "lab", "name": "代檢甲"})[0]


# ---------- 缺陷 10–13 ----------

def test_edit_keeps_items_disabled_later(w):
    o = w.register()
    w.cr.active = w.lab1.active = False
    w.cr.save(), w.lab1.save()
    page = html(w.c["clin"].get(f"/orders/{o.code}/edit/"))
    assert "肌酸酐" in page and "代檢甲" in page
    assert edit(w, o, his_no="H1").status_code == 302
    assert o.his_no == "H1" and set(o.items.all()) == {w.k, w.cr}
    assert "肌酸酐" not in html(w.c["med"].get("/orders/new/"))


def test_edit_does_not_overwrite_another_patient(w):
    a, b = w.register(name="甲病患"), w.register(name="乙病患")
    assert edit(w, b, "med", mrn=a.mrn).status_code == 302
    p = Patient.objects.get(mrn=a.mrn)
    assert p.name == "甲病患" and p.national_id == a.national_id and b.patient == p and b.name == "乙病患"


def test_odd_input_never_crashes(w):
    c = Client()
    c.post("/login/", {"national_id": w.users["clin"].national_id, "password": PW})
    for code in ("²²²²²²", "123456", "１２３４５６", "", "a\0b"):
        assert c.post("/login/verify/", {"code": code}).status_code in (302, 400)
    for who, url, d in (("admin", "/units/", {"what": "item", "name": "x", "days": "²"}), ("admin", "/units/", {"what": "toggle_unit", "id": "abc"}),
                        ("admin", "/units/", {"what": "lab", "name": "a\0"}), ("clin", "/export/", {"reports": ["²", "9" * 30]}),
                        ("med", "/orders/lookup/", {"mrn": "a\0"}), ("med", "/reports/", {"name": "a\0"})):
        assert w.c[who].post(url, d).status_code in (302, 400, 404), (url, d)
    assert Client().post("/login/", {"national_id": "a\0", "password": "x"}).status_code == 400
    assert w.c["admin"].get("/audit/?action=%00").status_code == 400
    assert w.c["med"].get("/orders/%00/").status_code == 400


def test_G2_changes_after_export_are_flagged(w):
    o = w.register()
    r = w.upload(o)
    w.attribute(r)
    w.c["clin"].post("/export/", {"reports": [r.pk]})
    edit(w, o, his_no="only")
    r.refresh_from_db()
    assert r.exported_at and not r.needs_reexport  # 沒有匯出的欄位不影響
    edit(w, o, dept=w.ward.pk)
    r.refresh_from_db()
    assert r.needs_reexport and r.status == "attributed"
    w.c["clin"].post("/export/", {"reports": [r.pk]})
    w.c["clin"].post(f"/reports/{r.pk}/void/", {"reason": "x"})
    assert "HIS 端可能仍留有舊報告" in html(w.c["clin"].get("/export/"))
    n = w.upload(o)
    w.attribute(n)
    n.refresh_from_db()
    assert n.needs_reexport
    w.c["clin"].post("/export/", {"reports": [n.pk]})
    assert "HIS 端可能仍留有舊報告" not in html(w.c["clin"].get("/export/"))


# ---------- 缺陷 16、19 ----------

def test_admin_can_correct_account(w):
    u = w.users["med"]
    r = w.c["admin"].post(f"/accounts/{u.pk}/edit/", {"name": "改名", "unit": w.clinlab.pk, "roles": ["clin"], "national_id": "HACK"})
    u.refresh_from_db()
    assert r.status_code == 302 and (u.name, u.unit, u.roles, u.national_id) == ("改名", w.clinlab, ["clin"], "TEST800001")
    assert w.c["med"].get("/match/").status_code == 200
    for who in ("clin", "lab"):
        assert w.c[who].post(f"/accounts/{u.pk}/edit/", {"name": "x", "unit": w.er.pk, "roles": ["admin"]}).status_code == 403
    me = w.users["admin"]
    assert w.c["admin"].post(f"/accounts/{me.pk}/edit/", {"name": "x", "unit": w.er.pk, "roles": ["med"]}).status_code == 400
    assert w.c["admin"].post(f"/accounts/{u.pk}/edit/", {"name": "x", "unit": w.lab1.pk, "roles": ["med"]}).status_code == 400


def test_clinical_lab_has_entry_to_unmatched_upload(w):
    assert 'href="/upload/"' in html(w.c["clin"].get("/unmatched/"))


assert Order


def test_S4_preset_admin_password_is_not_printed(db, monkeypatch, capsys):
    monkeypatch.setenv("ADMIN_TEMP_PASSWORD", "preset-" + "x" * 12)
    call_command("create_admin", "TEST820002", "試用管理者")
    u = User.objects.get(national_id="TEST820002")
    assert u.check_password("preset-" + "x" * 12) and u.must_change_password and "preset-" not in capsys.readouterr().out


def test_command_creates_other_roles_with_matching_unit(w):
    from django.core.management.base import CommandError
    call_command("create_admin", "TEST820003", "主管", role="med", unit=w.ward.name)
    assert User.objects.get(national_id="TEST820003").roles == ["med"]
    for bad in ({"role": "med"}, {"role": "med", "unit": "沒有這個單位"}, {"role": "med", "unit": w.lab1.name}, {"role": "lab", "unit": w.ward.name}):
        with pytest.raises(CommandError):
            call_command("create_admin", "TEST820004", "x", **bad)
    assert not User.objects.filter(national_id="TEST820004").exists()


# ---------- 第二輪複驗 N1–N8 ----------

def test_J3_more_important_news_is_announced(w):
    from .test_board import publish
    for i in range(5):
        publish(w, f"緊急{i}", important="on")
    page = html(w.c["med"].get("/alerts/"))
    assert "緊急4" in page and "緊急0" not in page and "另有 2 則重要公告" in page


def test_G2_recall_warning_until_every_item_replaced(w):
    o = w.register()
    r = w.upload(o)
    w.attribute(r)
    w.c["clin"].post("/export/", {"reports": [r.pk]})
    w.c["clin"].post(f"/reports/{r.pk}/void/", {"reason": "x"})
    warned = lambda: "HIS 端可能仍留有舊報告" in html(w.c["clin"].get("/export/"))  # noqa: E731
    for item, still in ((w.k, True), (w.cr, False)):
        n = w.upload(o, items=[item], **({"kind": "partial"} if item == w.cr else {}))
        w.attribute(n)
        w.c["clin"].post("/export/", {"reports": [n.pk]})
        assert warned() == still


def test_G2_recall_warning_can_be_confirmed_only_by_clinical_lab(w):
    o = w.register()
    r = w.upload(o)
    w.attribute(r)
    assert w.c["clin"].post(f"/reports/{r.pk}/recalled/").status_code == 404
    w.c["clin"].post("/export/", {"reports": [r.pk]})
    w.c["clin"].post(f"/reports/{r.pk}/void/", {"reason": "x"})
    for who in ("med", "lab", "admin"):
        assert w.c[who].post(f"/reports/{r.pk}/recalled/").status_code == 403
    r.refresh_from_db()
    assert r.recalled_at is None
    page = html(w.c["clin"].get("/export/"))
    assert page.index("也不能復原") < page.index("確認已通知")  # 展開說明後才有確認按鈕
    assert page.rindex("<details", 0, page.index("確認已通知")) > page.rfind("</details>", 0, page.index("確認已通知"))
    assert w.c["clin"].post(f"/reports/{r.pk}/recalled/").status_code == 302
    assert "HIS 端可能仍留有舊報告" not in html(w.c["clin"].get("/export/"))
    assert AuditLog.objects.filter(action="確認已通知 HIS 停用舊報告", user=w.users["clin"]).exists()


def test_E5_unknown_patient_renamed_twice_requires_recheck(w):
    o = w.register(national_id="", no_id_reason="unknown", name="身分不明甲")
    r = w.upload(o)
    w.attribute(r)
    edit(w, o, name="測試王甲")
    r.refresh_from_db()
    assert r.status == "attributed"
    edit(w, o, name="測試李乙")
    r.refresh_from_db()
    assert r.status == "pending"
    w.attribute(r)
    r.refresh_from_db()
    assert r.status == "attributed"
    edit(w, o, name="測試陳丙")  # 重新歸戶後再改名,仍須核對
    r.refresh_from_db()
    assert r.status == "pending"


def test_E4_told_when_unseen_correction_is_voided(w):
    o = w.register()
    w.upload(o)
    w.c["med"].get(f"/orders/{o.code}/")
    n = w.upload(o, kind="correction")
    w.c["clin"].post(f"/reports/{n.pk}/void/", {"reason": "x"})
    told = lambda: "您看過的報告已作廢" in html(w.c["med"].get("/orders/new/"))  # noqa: E731
    assert told()
    w.c["med"].get(f"/orders/{o.code}/")
    assert not told()


def test_A2_repeated_or_numeric_password_rejected(w):
    for bad in ("123456789012", "passwordpassword", "aaaaaaaaaaaaaa"):
        assert w.c["med"].post("/password/", {"old": PW, "new": bad, "again": bad}).status_code == 400, bad


def test_no_missing_migrations(db):
    call_command("makemigrations", check=True, dry_run=True, verbosity=0)
