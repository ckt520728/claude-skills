"""對外試用模式:沒有展示帳號,可回報問題。"""
import pytest
from django.core.management import call_command
from django.test import Client

from core.models import AuditLog, Feedback, Order, User

from .conftest import html


@pytest.fixture
def trial(settings):
    settings.TRIAL_MODE = True


def test_trial_has_no_usable_demo_account(w, trial):
    call_command("seed_demo")
    assert Order.objects.count() == 6
    page = html(Client().get("/login/"))
    assert "請勿輸入真實病患資料" in page and "展示帳號" not in page and "demo-password" not in page
    people = User.objects.filter(national_id__startswith="TEST90000")
    assert people.count() == 6
    for u in people:
        assert not u.is_active and not u.has_usable_password()
        assert Client().post("/login/", {"national_id": u.national_id, "password": "demo-password-2026"}).status_code == 400


def test_trial_feedback(w, trial):
    for who in ("lab", "med", "clin", "admin"):
        assert "回報問題" in html(w.c[who].get("/reports/" if who != "admin" else "/accounts/"))
        r = w.c[who].post("/feedback/", {"text": f"<b>{who}</b> 按鈕沒反應", "page": "search"})
        assert r.status_code == 302
    r = w.c["med"].post("/feedback/", {"text": ""})
    assert r.status_code == 400 and "請先寫下遇到的問題" in html(r)
    assert Feedback.objects.count() == 4 and AuditLog.objects.filter(action="回報問題").count() == 4
    page = html(w.c["admin"].get("/feedback/list/"))
    assert "&lt;b&gt;med&lt;/b&gt;" in page and "<b>med</b>" not in page
    f = Feedback.objects.first()
    for who in ("lab", "med", "clin"):
        assert w.c[who].get("/feedback/list/").status_code == 403
        assert w.c[who].post(f"/feedback/{f.pk}/toggle/").status_code == 403
    w.c["admin"].post(f"/feedback/{f.pk}/toggle/")
    f.refresh_from_db()
    assert f.done


def test_feedback_absent_outside_trial(w):
    for url in ("/feedback/", "/feedback/list/"):
        assert w.c["admin"].get(url).status_code == 404
    assert "回報問題" not in html(w.c["med"].get("/reports/"))
