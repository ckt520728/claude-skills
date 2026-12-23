"""A6:同一帳號最多同時在兩台裝置登入。"""
import pytest
from django.db import connection
from django.test import Client

from core.models import AuditLog

from .conftest import PW, html
from .test_regressions import run_together


def sign(w, who="med"):
    c = Client()
    r = c.post("/login/", {"national_id": w.users[who].national_id, "password": PW}, follow=True)
    assert r.status_code == 200
    return c, html(r)


def alive(c):
    return c.get("/reports/").status_code == 200


@pytest.fixture(autouse=True)
def fresh(w):
    for c in w.c.values():
        c.logout()


def test_A6_two_devices_work_third_logs_out_least_recent(w):
    phone, _ = sign(w)
    pc, page = sign(w)
    assert "已登出最久沒使用" not in page
    assert alive(pc) and alive(phone)  # 手機是最近使用的
    new, page = sign(w)
    assert "已登出最久沒使用的裝置" in page
    assert not alive(pc) and pc.get("/reports/").url.startswith("/login/")
    assert alive(phone) and alive(new)
    assert AuditLog.objects.filter(user=w.users["med"], action="超過裝置上限,登出其他裝置").count() == 1


def test_A6_logged_out_device_does_not_count(w):
    a, _ = sign(w)
    b, _ = sign(w)
    b.post("/logout/")
    c, page = sign(w)
    assert "已登出最久沒使用" not in page and alive(a) and alive(c)


def test_A6_limit_is_per_account(w):
    a, _ = sign(w)
    b, _ = sign(w)
    sign(w, "med2"), sign(w, "med2"), sign(w, "med2")
    assert alive(a) and alive(b)


def test_A6_still_counts_after_password_change(w):
    a, _ = sign(w)
    a.post("/password/", {"old": PW, "new": "another-long-pass-88", "again": "another-long-pass-88"})
    assert alive(a)
    for _ in range(2):
        Client().post("/login/", {"national_id": w.users["med"].national_id, "password": "another-long-pass-88"})
    assert not alive(a)


def test_A6_limit_is_a_setting(w, settings):
    settings.MAX_DEVICES = 1
    a, _ = sign(w)
    b, _ = sign(w)
    assert alive(b) and not alive(a)


@pytest.mark.django_db(transaction=True)
def test_A6_simultaneous_logins_cannot_exceed_limit(w):
    cs = [x for x in run_together(*[lambda: sign(w)[0]] * 5) if isinstance(x, Client)]
    assert len(cs) == 5
    assert sum(alive(c) for c in cs) == 2
    connection.close()


def test_A6_logged_out_in_the_middle_goes_to_login(w, monkeypatch):
    from django.contrib.sessions.models import Session

    from core.urls import urlpatterns
    c, _ = sign(w)
    page = next(p for p in urlpatterns if p.name == "search")
    real = page.callback

    def evicted(request):
        r = real(request)
        Session.objects.all().delete()
        return r

    monkeypatch.setattr(page, "callback", evicted)
    r = c.get("/reports/")
    assert r.status_code == 302 and r.url == "/login/"
