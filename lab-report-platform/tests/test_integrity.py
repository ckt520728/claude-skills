"""資料正確性、資料庫層保護與可替換元件(RUBRIC 的 S4、S6、D1–D3、M2)。"""
import io
import re
import threading
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings as conf
from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.db import DatabaseError, connection, transaction
from django.test import Client
from django.utils import timezone

from core import documents, services
from core.adapters import get_storage, his
from core.adapters.storage import LocalStorage, MemoryStorage
from core.auth import issue_temp_password
from core.demo import fake_page
from core.models import (AuditLog, ExportBatch, Order, Patient, Report, UploadDraft, User, valid_national_id)

from .conftest import PW, html, photo


def test_S4_argon2_and_no_plain_secrets(w, settings, caplog):
    import config.settings as real
    assert real.PASSWORD_HASHERS == ["django.contrib.auth.hashers.Argon2PasswordHasher"]
    settings.PASSWORD_HASHERS = real.PASSWORD_HASHERS
    u = w.users["med"]
    temp = issue_temp_password(u)
    u.save()
    assert u.password.startswith("argon2$argon2id$")
    Client().post("/login/", {"national_id": u.national_id, "password": temp})
    with connection.cursor() as c:
        c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
        for (t,) in c.fetchall():
            c.execute(f'SELECT count(*) FROM "{t}" x WHERE x::text LIKE %s OR x::text LIKE %s', [f"%{temp}%", "%JBSWY3DPEHPK3PXP%"])
            assert c.fetchone()[0] == 0, t
    assert temp not in caplog.text
    root = Path(conf.BASE_DIR)
    for f in [*root.glob("config/*.py"), root / "compose.yaml", root / "Dockerfile"]:
        assert not re.search(r"(?i)(password|secret_key|field_key)\s*[:=]\s*[\"'][^\"'${]{8,}", f.read_text("utf-8")), f


def test_S6_audit_log_is_append_only(w):
    AuditLog.objects.create(action="測試")
    call_command("setup_db_roles")
    for sql in ("UPDATE core_auditlog SET action='x'", "DELETE FROM core_auditlog"):  # 觸發器:連管理帳號也不行
        with pytest.raises(DatabaseError, match="append-only"), transaction.atomic(), connection.cursor() as c:
            c.execute(sql)
    for sql in ("UPDATE core_auditlog SET action='x'", "DELETE FROM core_auditlog", "TRUNCATE core_auditlog",
                "ALTER TABLE core_auditlog DISABLE TRIGGER ALL", "DROP TABLE core_auditlog"):  # 網站帳號:沒有權限
        with pytest.raises(DatabaseError, match="permission denied|must be owner"), transaction.atomic(), connection.cursor() as c:
            c.execute("SET LOCAL ROLE lab_app")
            c.execute(sql)
    with transaction.atomic(), connection.cursor() as c:
        c.execute("SET LOCAL ROLE lab_app")
        c.execute("INSERT INTO core_auditlog (at, action, target, detail) VALUES (now(), 'ok', '', '')")
        c.execute("RESET ROLE")
    assert AuditLog.objects.filter(action="ok").exists()


@pytest.mark.django_db(transaction=True)
def test_D1_only_one_of_two_people_can_attribute(w):
    r = w.upload(w.register())
    gate, out = threading.Barrier(2), {}
    doc = {"mrn": r.order.mrn, "national_id": r.order.national_id, "name": r.order.name}

    def go(who):
        try:
            mine = Report.objects.select_related("order").get(pk=r.pk)
            gate.wait(10)
            out[who] = services.attribute(w.users[who], mine, doc)
        except services.Problem as e:
            out[who] = str(e)
        finally:
            connection.close()

    ts = [threading.Thread(target=go, args=(x,)) for x in ("clin", "clin2")]
    [t.start() for t in ts]
    [t.join(20) for t in ts]
    assert sorted(map(str, out.values())) == sorted(["[]", "這份報告已由其他人處理,請重新整理清單。"])
    winner = next(k for k, v in out.items() if v == [])
    r.refresh_from_db()
    assert r.attributed_by == w.users[winner]
    page = w.c["clin"].post(f"/reports/{r.pk}/check/", w.doc(r.order), follow=True)
    assert "已由其他人處理" in html(page)


def test_D2_failed_upload_leaves_nothing(w, monkeypatch):
    o = w.register()
    real = MemoryStorage.save

    def broken(self, data):
        if MemoryStorage.data:
            raise OSError("disk full")
        return real(self, data)

    c = w.c["lab"]
    c.raise_request_exception = False
    monkeypatch.setattr(MemoryStorage, "save", broken)
    r = c.post(f"/orders/{o.code}/upload/", {"files": [photo(), photo()], "items": [w.k.pk]})
    assert r.status_code == 500 and "系統發生錯誤" in html(r)
    assert not MemoryStorage.data and not Report.objects.exists() and not UploadDraft.objects.exists()
    monkeypatch.setattr(MemoryStorage, "save", real)
    monkeypatch.setattr(services.ReportFile.objects, "bulk_create", lambda *a: 1 / 0)
    assert c.post(f"/orders/{o.code}/upload/", {"files": [w.pdf(o)], "items": [w.k.pk]}).status_code == 500
    assert not MemoryStorage.data and not Report.objects.exists()
    o.refresh_from_db()
    assert o.status == "waiting"


def test_D3_downloaded_file_is_identical(w, settings):
    settings.REPORT_STORAGE = "core.adapters.storage.LocalStorage"
    o = w.register()
    original = w.pdf(o).read()
    from django.core.files.uploadedfile import SimpleUploadedFile
    w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [SimpleUploadedFile("a.pdf", original)], "items": [w.k.pk]})
    f = o.reports.get().files.get()
    got = w.c["med"].get(f"/files/{f.pk}/?download").content
    assert documents.sha256(got) == documents.sha256(original) == f.sha256
    path = LocalStorage()._path(f.key)  # 檔案被竄改時,拒絕開啟與匯出
    path.chmod(0o600)
    path.write_bytes(got + b"x")
    assert w.c["med"].get(f"/files/{f.pk}/").status_code == 500


def test_M2_components_are_swappable(w, settings):
    settings.REPORT_STORAGE = "core.adapters.storage.LocalStorage"
    key = get_storage().save(b"abc")
    assert get_storage().read(key) == b"abc" and (settings.DATA_DIR / "reports" / key).exists()
    settings.REPORT_STORAGE = "core.adapters.storage.MemoryStorage"
    assert get_storage().read(get_storage().save(b"xyz")) == b"xyz"
    im = documents.Image.new("RGB", (50, 50))
    settings.OCR_ENGINE = "core.adapters.ocr.FixedEngine"
    assert documents.extract_identity(documents.get_ocr().text(im))["mrn"] == "T000101"
    settings.OCR_ENGINE = "core.adapters.ocr.NullEngine"
    assert documents.get_ocr().text(im) == ""
    rep = w.upload(w.register())
    w.attribute(rep)
    settings.HIS_ADAPTER = "core.adapters.his.FolderAdapter"
    sent = w.c["clin"].post("/export/", {"reports": [rep.pk]}).content
    files = list((settings.DATA_DIR / "his-outbox").glob("*.zip"))
    assert len(files) == 1 and files[0].read_bytes() == sent
    settings.HIS_ADAPTER = "core.adapters.his.SimulatedReceiver"
    w.c["clin"].post("/export/", {"reports": [rep.pk]})
    receipt = next((settings.DATA_DIR / "his-simulated").glob("*.json")).read_text("utf-8")
    assert rep.order.code in receipt and rep.order.name not in receipt and rep.order.national_id not in receipt
    assert ExportBatch.objects.count() == 2


def test_export_failure_changes_nothing(w, monkeypatch):
    rep = w.upload(w.register())
    w.attribute(rep)

    def down(self, data):
        raise his.HisError("down")

    monkeypatch.setattr("core.adapters.his.SimulatedReceiver.send", down)
    r = w.c["clin"].post("/export/", {"reports": [rep.pk]}, follow=True)
    rep.refresh_from_db()
    assert "匯出失敗" in html(r) and rep.exported_at is None and not ExportBatch.objects.exists()


def test_real_ocr_reads_identity_from_clear_photo(w, settings):
    """以清楚的虛構影像測試 Tesseract 真的可用;不代表實際照片的準確度。"""
    settings.OCR_ENGINE = "core.adapters.ocr.TesseractEngine"
    o = w.register(mrn="T000123", national_id="A123456789", name="王小明")
    page = fake_page(o, ["血鉀"])
    scene = documents.Image.new("RGB", (1700, 2200), (40, 45, 50))  # 深色桌面上略為傾斜的報告
    turned = page.rotate(4, expand=True, fillcolor=(40, 45, 50), resample=documents.Image.BICUBIC)
    scene.paste(turned, (150, 150))
    b = io.BytesIO()
    scene.save(b, "JPEG", quality=92)
    im, blurry = documents.process_photo(b.getvalue())
    assert abs(im.width / im.height - 1240 / 1754) < 0.03 and not blurry  # 有裁切並拉正
    got = documents.extract_identity(documents.get_ocr().text(im))
    assert got["mrn"] == "T000123" and got["national_id"] == "A123456789"
    assert documents.process_photo(_blurred(page))[1]


def _blurred(page):
    from PIL import ImageFilter
    b = io.BytesIO()
    page.filter(ImageFilter.GaussianBlur(9)).save(b, "JPEG")
    return b.getvalue()


@pytest.mark.parametrize("text,want", [
    ("姓 名 : 王 小 明 性別:男\n病歷號碼:00123456\n身分證字號 A123456789\n報告日期:115/12/23", ("王小明", "00123456", "A123456789", "2026-12-23")),
    ("姓名:陳大文\n病歷號:T1-22", ("陳大文", "T1-22", "", "")), ("沒有資料", ("", "", "", ""))])
def test_extract_identity(text, want):
    d = documents.extract_identity(text)
    assert (d["name"], d["mrn"], d["national_id"], d["date"]) == want


@pytest.mark.parametrize("value,ok", [("A123456789", True), ("A123456788", False), ("A800000014", True), ("TEST000001", False), ("A923456789", False)])
def test_national_id_check(value, ok):
    assert valid_national_id(value) == ok


def test_identity_change_requires_recheck_but_supplement_does_not(w):
    o = w.register()
    r = w.upload(o)
    w.attribute(r)

    def edit(**k):
        o.refresh_from_db()
        d = {**w.data(mrn=o.mrn, national_id=o.national_id, name=o.name, no_id_reason=o.no_id_reason), "reason": "更正", **k}
        x = w.c["clin"].post(f"/orders/{o.code}/edit/", d)
        if x.status_code == 400:
            x = w.c["clin"].post(f"/orders/{o.code}/edit/", {**d, "ack": x.context["ack"]})
        assert x.status_code == 302, x.context["error"]

    edit(name="另一個人")
    r.refresh_from_db()
    assert r.status == "pending" and o.revisions.get().before["name"] != "另一個人"
    o = w.register(national_id="", no_id_reason="unknown", name="無名氏二")
    r1 = w.upload(o, items=[w.k])
    w.attribute(r1)
    r2 = w.upload(o, items=[w.cr], kind="partial")
    edit(national_id="A123456789", name="真實姓名", no_id_reason="")
    r1.refresh_from_db()
    assert r1.status == "attributed"  # 補登不推翻先前核對
    assert w.attribute(r2, name="無名氏二", national_id="").status_code == 302  # 報告上仍是暫用名稱
    assert Patient.objects.get(mrn=o.mrn).name == "真實姓名"


def test_order_keeps_identity_at_registration(w):
    a = w.register(name="舊名")
    w.register(mrn=a.mrn, national_id=a.national_id, name="新名")
    a.refresh_from_db()
    assert a.name == "舊名" and Patient.objects.get(mrn=a.mrn).name == "舊名"


def test_correction_must_cover_replaced_items(w):
    o = w.register()
    w.upload(o)
    r = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [w.pdf(o)], "items": [w.k.pk], "kind": "correction"})
    assert r.status_code == 400 and "全部項目" in html(r)


def test_void_reopens_order(w):
    o = w.register()
    r = w.upload(o)
    assert w.c["clin"].post(f"/reports/{r.pk}/void/", {}).status_code == 302
    r.refresh_from_db()
    assert r.status == "pending"  # 沒有理由不能作廢
    w.c["clin"].post(f"/reports/{r.pk}/void/", {"reason": "傳錯病患"})
    o.refresh_from_db()
    assert o.status == "waiting" and "傳錯" not in html(w.c["med"].get(f"/orders/{o.code}/"))
    assert w.c["med"].get(f"/files/{r.files.get().pk}/").status_code == 404
    assert Report.objects.filter(pk=r.pk).exists() and MemoryStorage.data


def test_draft_mismatch_needs_second_confirmation(w):
    o = w.register()
    url = w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [photo()], "items": [w.k.pk]}).url
    r = w.c["lab"].post(url, w.doc(o, mrn="OTHER"))
    assert r.status_code == 400 and not Report.objects.exists()
    assert w.c["lab"].post(url, {**w.doc(o, mrn="OTHER"), "ack": r.context["ack"]}).status_code == 302
    assert w.attribute(Report.objects.get(), mrn="OTHER").status_code == 400


def test_old_drafts_are_removed(w):
    o = w.register()
    for _ in range(2):
        w.c["lab"].post(f"/orders/{o.code}/upload/", {"files": [photo()], "items": [w.k.pk]})
    d = UploadDraft.objects.first()
    UploadDraft.objects.filter(pk=d.pk).update(created_at=timezone.now() - timedelta(hours=25))
    call_command("cleanup_drafts")
    assert UploadDraft.objects.count() == 1 and len(MemoryStorage.data) == 2


def test_demo_shortcuts_absent_outside_demo(w, settings):
    page = html(Client().get("/login/"))
    assert "展示帳號" not in page and "demo-password" not in page
    c = Client()
    c.post("/login/", {"national_id": w.users["clin"].national_id, "password": PW})
    assert c.post("/login/verify/", {"code": "123456"}).status_code == 400
    with pytest.raises(Exception, match="DEMO_MODE"):
        call_command("seed_demo")


def test_reset_password_ends_existing_session(w):
    assert w.c["med"].get("/reports/").status_code == 200
    w.c["admin"].post(f"/accounts/{w.users['med'].pk}/reset/")
    assert w.c["med"].get("/reports/").url.startswith("/login/")


def test_migrations_match_models(db):
    call_command("makemigrations", check=True, dry_run=True)


assert Order and User and make_password
