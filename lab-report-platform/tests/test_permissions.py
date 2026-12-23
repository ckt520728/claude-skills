"""SPEC 第 3 節權限表的每一格(S1、B1),以及全站規則(S2、S3、S5、S7)。"""
import re

import pytest
from django.test import Client
from django.urls import get_resolver

from core.models import AuditLog, Order, Report, Unit, User

from .conftest import html, photo

ROLES = ["lab", "med", "clin", "admin"]
# 每列對應 SPEC 權限表的一列;值是允許的角色
MATRIX = {
    "新增送檢登錄": {"med", "clin"}, "修改送檢登錄": {"med", "clin"}, "取消送檢登錄": {"med", "clin"},
    "上傳報告": {"lab", "clin"}, "上傳更正報告": {"lab", "clin"}, "查詢報告": {"lab", "med", "clin"},
    "檢視報告": {"lab", "med", "clin"}, "下載報告": {"lab", "med", "clin"}, "標示危急值": {"lab", "clin"},
    "填寫危急值通知紀錄": {"med", "clin"}, "核對與歸戶": {"clin"}, "作廢報告": {"clin"}, "查看待處理": {"clin"},
    "對應待處理": {"clin"}, "匯出": {"clin"}, "新增帳號": {"admin"}, "停用帳號": {"admin"}, "重設密碼": {"admin"},
    "管理代檢單位": {"admin"}, "查看存取紀錄": {"admin"},
    "查看公告": {"lab", "med", "clin", "admin"}, "發布公告": {"clin", "admin"}, "撤下公告": {"clin", "admin"},
}


def run(w, action, c):
    """直接呼叫伺服器,回傳 (回應, 是否真的生效)。"""
    if action == "新增送檢登錄":
        d = w.data()
        r = c.post("/orders/new/", d)
        if r.status_code == 400:
            r = c.post("/orders/new/", {**d, "ack": r.context["ack"]})
        return r, Order.objects.exists()
    if action == "修改送檢登錄":
        o = w.register()
        d = {**w.data(mrn=o.mrn, national_id=o.national_id, name=o.name), "his_no": "H1", "reason": "x"}
        r = c.post(f"/orders/{o.code}/edit/", d)
        if r.status_code == 400:
            r = c.post(f"/orders/{o.code}/edit/", {**d, "ack": r.context["ack"]})
        o.refresh_from_db()
        return r, o.his_no == "H1"
    if action == "取消送檢登錄":
        o = w.register()
        r = c.post(f"/orders/{o.code}/cancel/", {"reason": "x"})
        o.refresh_from_db()
        return r, o.status == "cancelled"
    if action in ("上傳報告", "標示危急值"):
        o = w.register()
        k = {"critical": "on", "called": "on"} if action == "標示危急值" else {}
        r = c.post(f"/orders/{o.code}/upload/", {"files": [w.pdf(o)], "items": [w.k.pk], **k})
        return r, o.reports.filter(critical=bool(k)).exists()
    if action == "上傳更正報告":
        o = w.register()
        w.upload(o)
        r = c.post(f"/orders/{o.code}/upload/", {"files": [w.pdf(o)], "items": [w.k.pk, w.cr.pk], "kind": "correction"})
        return r, o.reports.filter(kind="correction").exists()
    if action == "查詢報告":
        o = w.register()
        r = c.post("/reports/", {"mrn": o.mrn})
        return r, o.code in html(c.get("/reports/"))
    if action in ("檢視報告", "下載報告"):
        o = w.register()
        rep = w.upload(o)
        r = c.get(f"/orders/{o.code}/" if action == "檢視報告" else f"/files/{rep.files.get().pk}/?download")
        return r, (o.name in html(r)) if action == "檢視報告" else r.content[:5] == b"%PDF-"
    if action == "填寫危急值通知紀錄":
        o = w.register()
        w.upload(o, critical="on", called="on")
        w.c["tmp"] = c
        return w.notice(o, "tmp"), o.notices.exists()
    if action == "核對與歸戶":
        rep = w.upload(w.register())
        r = c.post(f"/reports/{rep.pk}/check/", w.doc(rep.order))
        rep.refresh_from_db()
        return r, rep.status == "attributed"
    if action == "作廢報告":
        rep = w.upload(w.register())
        r = c.post(f"/reports/{rep.pk}/void/", {"reason": "x"})
        rep.refresh_from_db()
        return r, rep.status == "voided"
    if action in ("查看待處理", "對應待處理"):
        w.c["clin2"].post("/upload/", {"files": [w.pdf()], "items": [w.k.pk], "lab": w.lab1.pk})
        rep = Report.objects.get(status="unmatched")
        if action == "查看待處理":
            r = c.get("/unmatched/")
            return r, "代檢甲" in html(r) and r.status_code == 200
        o = w.register()
        r = c.post(f"/reports/{rep.pk}/link/", {"order": o.code})
        rep.refresh_from_db()
        return r, rep.order_id == o.pk
    if action == "匯出":
        rep = w.upload(w.register())
        w.attribute(rep, "clin2")
        r = c.post("/export/", {"reports": [rep.pk]})
        return r, r.content[:2] == b"PK"
    target = w.users["med2"]
    if action == "新增帳號":
        r = c.post("/accounts/new/", {"national_id": "TEST800088", "name": "新", "unit": w.er.pk, "roles": ["med"]})
        return r, User.objects.filter(national_id="TEST800088").exists()
    if action == "停用帳號":
        r = c.post(f"/accounts/{target.pk}/toggle/")
        return r, not User.objects.get(pk=target.pk).is_active
    if action == "重設密碼":
        r = c.post(f"/accounts/{target.pk}/reset/")
        return r, User.objects.get(pk=target.pk).must_change_password
    if action == "管理代檢單位":
        r = c.post("/units/", {"what": "lab", "name": "丙"})
        return r, Unit.objects.filter(name="丙").exists()
    if action == "查看存取紀錄":
        r = c.get("/audit/")
        return r, r.status_code == 200
    from core.models import Announcement
    if action == "發布公告":
        r = c.post("/board/new/", {"title": "新", "body": "新", "audience": "all", "start": "2026-01-01"})
        return r, Announcement.objects.exists()
    a = Announcement.objects.create(title="看板測試", body="x", start="2026-01-01", by=w.users["clin2"])
    if action == "查看公告":
        r = c.get("/board/")
        return r, "看板測試" in html(r)
    if action == "撤下公告":
        r = c.post(f"/board/{a.pk}/withdraw/")
        a.refresh_from_db()
        return r, a.withdrawn_at is not None
    raise AssertionError(action)


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("action", MATRIX)
def test_S1_B1_permission_cell(w, action, role):
    r, worked = run(w, action, w.c[role])
    allowed = role in MATRIX[action]
    assert worked == allowed, (action, role, r.status_code)
    if not allowed:
        assert r.status_code == 403


def test_S1_medical_limits(w):
    """醫護人員只能修改、取消自己單位且尚無報告的送檢;檢驗科不受限。"""
    o = w.register()
    d = {**w.data(mrn=o.mrn, national_id=o.national_id, name=o.name, his_no="H9"), "reason": "x"}
    for who, blocked in (("med2", True), ("med", False)):
        r = w.c[who].post(f"/orders/{o.code}/edit/", d)
        if r.status_code == 400:
            w.c[who].post(f"/orders/{o.code}/edit/", {**d, "ack": r.context["ack"]})
        o.refresh_from_db()
        assert (o.his_no == "") == blocked
    w.upload(o)
    w.c["med"].post(f"/orders/{o.code}/edit/", {**d, "his_no": "H10"})
    w.c["med"].post(f"/orders/{o.code}/cancel/", {"reason": "x"})
    o.refresh_from_db()
    assert o.his_no == "H9" and o.status != "cancelled"


def test_S1_multiple_roles_combine(w):
    w.users["admin"].roles = ["admin", "med"]
    w.users["admin"].save()
    o = w.register()
    assert w.c["admin"].get(f"/orders/{o.code}/").status_code == 200
    assert w.c["admin"].get("/accounts/").status_code == 200
    assert w.c["admin"].get("/match/").status_code == 403
    r = w.c["admin"].post("/accounts/new/", {"national_id": "T1", "name": "x", "unit": w.lab1.pk, "roles": ["lab", "clin"]})
    assert r.status_code == 400  # 代檢人員不能兼任院內角色


def test_S2_other_users_draft_is_hidden(w):
    o = w.register()
    url = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [photo()], "items": [w.k.pk]}).url
    for who in ("lab2", "clin"):
        assert w.c[who].get(url).status_code == 404 and w.c[who].get(url + "file/").status_code == 404
        assert w.c[who].post(url, w.doc(o)).status_code == 404


def test_S2_lab_cannot_open_unmatched_of_others(w):
    w.c["lab"].post("/upload/", {"files": [w.pdf()], "items": [w.k.pk]})
    f = Report.objects.get().files.get()
    assert w.c["lab2"].get(f"/files/{f.pk}/").status_code == 404
    assert w.c["lab"].post("/upload/", {"files": [w.pdf()], "items": [w.k.pk], "lab": w.lab2.pk}).status_code == 302
    assert set(Report.objects.values_list("lab", flat=True)) == {w.lab1.pk}  # 不能冒用別的單位


def all_urls():
    out = {}
    for p in get_resolver().url_patterns[0].url_patterns:
        out[p.name] = "/" + re.sub(r"<(\w+):\w+>", lambda m: {"int": "1", "str": "S260101-0001"}[m.group(1)], str(p.pattern))
    return out


def test_S3_all_urls_require_login(db):
    urls = all_urls()
    assert len(urls) == len(get_resolver().url_patterns[0].url_patterns) >= 30
    for name, url in urls.items():
        for method in ("get", "post"):
            r = getattr(Client(), method)(url)
            if name in ("login", "logout"):
                assert r.status_code in (200, 302, 400, 405)
            else:
                assert r.status_code == 302 and r.url.startswith("/login/"), (name, method, r.status_code)


def test_S5_no_patient_data_in_urls_or_logs(w, caplog):
    seen = []
    for c in w.c.values():
        orig = c.request

        def spy(_o=orig, **req):
            r = _o(**req)
            seen.extend([req.get("PATH_INFO", "") + "?" + str(req.get("QUERY_STRING", "")), getattr(r, "url", "")])
            return r

        c.request = spy
    o = w.register(national_id="A123456789", name="獨特姓名")
    c = w.c["med"]
    for q in ({"national_id": "A123456789"}, {"name": "獨特姓名"}, {"mrn": o.mrn}):
        c.post("/reports/", q)
        c.get("/reports/")
    c.post("/orders/lookup/", {"mrn": o.mrn})
    w.attribute(w.upload(o))
    c.get("/orders/none/")
    assert len(seen) > 10
    text = " ".join(map(str, seen)) + caplog.text + " ".join(f"{a.target}{a.detail}" for a in AuditLog.objects.all())
    assert "A123456789" not in text and "獨特姓名" not in text and "%E7%8D%A8" not in text
    # 頁面中的連結與表單也不得把這些欄位放進網址
    page = html(c.get("/reports/"))
    assert 'method="post"' in page and "?name=" not in page and "?national_id=" not in page


def test_S7_csrf_required_everywhere(w):
    for name, url in all_urls().items():
        c = Client(enforce_csrf_checks=True)
        if name not in ("login", "otp", "otp_setup", "logout"):
            c.force_login(w.users["admin"])
        r = c.post(url, {})
        assert r.status_code == 403 and "頁面已過期" in html(r), name


def test_S8_text_is_escaped(w):
    evil = "<script>alert(1)</script>"
    o = w.register(name=evil)
    rep = w.upload(o)
    w.c["clin"].post(f"/orders/{o.code}/notice/", {})
    for who, url in (("med", "/reports/"), ("med", f"/orders/{o.code}/"), ("lab", "/reports/"), ("clin", "/match/"),
                     ("clin", f"/reports/{rep.pk}/check/")):
        page = html(w.c[who].get(url))
        assert evil not in page and "&lt;script&gt;" in page
        assert "script" not in w.c[who].get(url)["Content-Security-Policy"].replace("default-src 'self'", "")
