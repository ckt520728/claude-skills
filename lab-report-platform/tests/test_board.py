"""電子看板(SPEC J1–J3)。"""
from datetime import timedelta

import time_machine
from django.test import Client
from django.utils import timezone

from core.models import Announcement, AuditLog

from .conftest import html


def publish(w, title="系統維護", **k):
    d = {"title": title, "body": "今晚十點暫停服務", "audience": "all", "start": str(timezone.localdate()), "end": "", **k}
    r = w.c["admin"].post("/board/new/", d)
    assert r.status_code == 302, html(r)[-900:]
    return Announcement.objects.latest("id")


HOME = {"med": "/reports/", "clin": "/reports/", "lab": "/todo/", "admin": "/accounts/"}


def test_J3_board_on_every_first_page(w):
    for who, url in HOME.items():
        page = html(w.c[who].get(url))
        assert "電子看板" in page and "目前沒有公告" in page
    publish(w)
    for who, url in HOME.items():
        page = html(w.c[who].get(url))
        assert "系統維護" in page and "今晚十點暫停服務" in page and "目前沒有公告" not in page


def test_J3_unread_count_clears_after_reading(w):
    def count(who):
        return next(n for name, _, n, _ in w.c[who].get(HOME[who]).context["nav"] if name == "board")

    publish(w)
    publish(w, "第二則")
    assert count("med") == count("lab") == 2
    assert "系統維護" in html(w.c["med"].get("/board/"))
    assert count("med") == 0 and count("lab") == 2


def test_J3_important_shows_on_other_pages(w):
    publish(w, "一般消息")
    publish(w, "緊急消息", important="on")
    page = html(w.c["med"].get("/orders/new/"))
    assert "緊急消息" in page and "一般消息" not in page


def test_J2_audience_is_enforced(w):
    publish(w, "院內限定", audience="dept")
    publish(w, "代檢限定", audience="lab")
    for who, yes, no in (("med", "院內限定", "代檢限定"), ("lab", "代檢限定", "院內限定")):
        for url in (HOME[who], "/board/"):
            page = html(w.c[who].get(url))
            assert yes in page and no not in page


def test_J2_dates_and_withdraw(w):
    today = timezone.localdate()
    a = publish(w, "限期", start=str(today + timedelta(days=1)), end=str(today + timedelta(days=2)))
    for days, shown in ((0, False), (1, True), (2, True), (3, False)):
        with time_machine.travel(timezone.now() + timedelta(days=days)):
            w.c["med"].force_login(w.users["med"])
            assert ("限期" in html(w.c["med"].get("/board/"))) == shown, days
    w.c["med"].force_login(w.users["med"])
    a = publish(w, "要撤下")
    assert "要撤下" in html(w.c["med"].get("/reports/"))
    w.c["admin"].post(f"/board/{a.pk}/withdraw/")
    assert "要撤下" not in html(w.c["med"].get("/reports/")) + html(w.c["med"].get("/board/"))
    a.refresh_from_db()
    assert a.withdrawn_by == w.users["admin"]
    assert "先前已經撤下" in html(w.c["admin"].post(f"/board/{a.pk}/withdraw/", follow=True))
    for act in ("發布公告", "撤下公告"):
        assert AuditLog.objects.filter(action=act, target=f"公告#{a.pk}", user=w.users["admin"]).exists()


def test_J2_login_page_only_when_chosen(w):
    publish(w, "內部消息")
    publish(w, "公開消息", on_login="on")
    page = html(Client().get("/login/"))
    assert "公開消息" in page and "內部消息" not in page
    r = w.c["admin"].post("/board/new/", {"title": "x", "body": "x", "audience": "lab", "start": "2030-01-01", "on_login": "on"})
    assert r.status_code == 400 and Announcement.objects.count() == 2


def test_J1_only_admin_and_clinical_lab_can_publish_or_withdraw(w):
    a = publish(w)
    for who in ("lab", "med"):
        assert w.c[who].get("/board/new/").status_code == 403
        assert w.c[who].post("/board/new/", {"title": "x", "body": "x", "audience": "all", "start": "2026-01-01"}).status_code == 403
        assert w.c[who].post(f"/board/{a.pk}/withdraw/").status_code == 403
        assert "發布公告" not in html(w.c[who].get("/board/"))
    a.refresh_from_db()
    assert Announcement.objects.count() == 1 and a.withdrawn_at is None
    for who in ("clin", "admin"):
        assert "發布公告" in html(w.c[who].get("/board/"))
        r = w.c[who].post("/board/new/", {"title": "停止收件", "body": "x", "audience": "lab", "start": str(timezone.localdate())})
        b = Announcement.objects.latest("id")
        assert r.status_code == 302 and b.by == w.users[who]
        assert "停止收件" in html(w.c["lab"].get("/todo/"))
        w.c[who].post(f"/board/{b.pk}/withdraw/")
        assert "停止收件" not in html(w.c["lab"].get("/todo/"))


def test_J1_text_is_escaped(w):
    publish(w, "<script>alert(1)</script>", body="<img src=x onerror=alert(1)>", on_login="on")
    for page in (html(w.c["med"].get("/reports/")), html(w.c["med"].get("/board/")), html(Client().get("/login/"))):
        assert "<script>alert" not in page and "<img src=x" not in page and "&lt;script&gt;" in page
