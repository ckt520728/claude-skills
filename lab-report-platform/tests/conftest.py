import io
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from core import services
from core.adapters.storage import MemoryStorage
from core.demo import fake_page, fake_pdf
from core.models import Order, TestItem, Unit, User

PW = "correct-horse-battery"


@pytest.fixture(autouse=True)
def _settings(settings, tmp_path):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # 只為加快測試;正式設定另有測試
    settings.STORAGES = {**settings.STORAGES, "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}
    settings.DEMO_MODE = settings.TRIAL_MODE = False
    settings.NETWORK_MODE = "internal"
    settings.HTTPS = settings.SECURE_SSL_REDIRECT = False
    settings.DATA_DIR = tmp_path
    settings.REPORT_STORAGE = "core.adapters.storage.MemoryStorage"
    settings.OCR_ENGINE = "core.adapters.ocr.NullEngine"
    settings.HIS_ADAPTER = "core.adapters.his.SimulatedReceiver"
    MemoryStorage.data.clear()


def make_user(n, name, roles, unit, **k):
    u = User(national_id=f"TEST80000{n}", name=name, roles=roles, unit=unit, **{"must_change_password": False, **k})
    u.set_password(PW)
    u.totp_secret = "JBSWY3DPEHPK3PXP"
    u.save()
    return u


@pytest.fixture
def w(db):
    """一組基本的單位、項目、使用者與已登入的瀏覽器。"""
    s = SimpleNamespace()
    s.lab1, s.lab2 = (Unit.objects.create(name=n, kind="lab") for n in ("代檢甲", "代檢乙"))
    s.er, s.ward, s.clinlab = (Unit.objects.create(name=n, kind="dept") for n in ("急診", "病房", "檢驗科"))
    s.k, s.cr, s.tsh = (TestItem.objects.create(name=n, days=d) for n, d in (("血鉀", 0), ("肌酸酐", 0), ("甲促素", 2)))
    s.users = {
        "med": make_user(1, "護理師", ["med"], s.er), "med2": make_user(2, "病房護理師", ["med"], s.ward),
        "clin": make_user(3, "醫檢師", ["clin"], s.clinlab), "lab": make_user(4, "代檢甲人員", ["lab"], s.lab1),
        "lab2": make_user(5, "代檢乙人員", ["lab"], s.lab2), "admin": make_user(6, "管理者", ["admin"], s.er),
        "clin2": make_user(7, "醫檢師二", ["clin"], s.clinlab)}
    s.c = {}
    for k, u in s.users.items():
        s.c[k] = Client()
        s.c[k].force_login(u)
    s.n = 0

    def data(**k):
        s.n += 1
        d = {"mrn": f"T{s.n:05d}", "national_id": f"TEST{s.n:06d}", "name": f"測試病患{s.n}", "no_id_reason": "",
             "birth_date": "", "order_date": str(timezone.localdate()), "dept": s.er.pk, "lab": s.lab1.pk, "due_date": "",
             "his_no": "", "items": [s.k.pk, s.cr.pk]}
        return {**d, **k}

    def register(client="med", **k):
        """經由網頁登錄;遇到提醒時確認後再送一次。"""
        d = data(**k)
        r = s.c[client].post("/orders/new/", d)
        if r.status_code == 400 and r.context.get("ack"):
            r = s.c[client].post("/orders/new/", {**d, "ack": r.context["ack"]})
        assert r.status_code == 302, r.content.decode()[-1500:]
        return Order.objects.get(code=r.url.strip("/").split("/")[-1])

    def pdf(order=None, items=None, name="report.pdf", **wrong):
        if order is None:
            order = SimpleNamespace(lab=s.lab1, name="某人", mrn="X1", national_id="TEST999999", order_date="2026-01-01", birth_date=None)
        return SimpleUploadedFile(name, fake_pdf(order, items or [], **wrong), "application/pdf")

    def upload(order, client="lab", items=None, **k):
        items = items or list(order.items.all())
        r = s.c[client].post(f"/orders/{order.code}/upload/", {"files": [pdf(order, items)], "items": [i.pk for i in items], **k})
        assert r.status_code == 302, r.content.decode()[-1500:]
        return order.reports.order_by("-pk").first()

    def doc(order, **k):
        return {"mrn": order.mrn, "national_id": order.national_id, "name": order.name, "ok": "on",
                "birth_date": order.birth_date or "", **k}

    def attribute(report, client="clin", **k):
        r = s.c[client].post(f"/reports/{report.pk}/check/", doc(report.order, **k))
        report.refresh_from_db()
        return r

    def notice(order, client="med"):
        t = timezone.localtime() - timedelta(minutes=2)
        return s.c[client].post(f"/orders/{order.code}/notice/", {
            "date": t.date(), "received": t.strftime("%H:%M"), "notified": t.strftime("%H:%M"), "doctor": "值班醫師", "read_back": "on"})

    s.data, s.register, s.pdf, s.upload, s.doc, s.attribute, s.notice = data, register, pdf, upload, doc, attribute, notice
    s.PW = PW
    return s


def photo(fmt="JPEG", name="p.jpg", order=None, size=None):
    o = order or SimpleNamespace(lab=SimpleNamespace(name="代檢甲"), name="測試病患", mrn="T1", national_id="TEST000001",
                                 order_date="2026-12-23", birth_date=None)
    im = fake_page(o, ["血鉀"])
    if size:
        im = im.resize(size)
    b = io.BytesIO()
    im.save(b, fmt)
    return SimpleUploadedFile(name, b.getvalue())


def html(r):
    return r.content.decode()


assert services
