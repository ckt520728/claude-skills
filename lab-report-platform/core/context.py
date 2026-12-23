from django.conf import settings

from . import services
from .models import Feedback, Order, Report
from .perms import can, current_announcements

NAV = [
    ("todo", "尚未回報", "report.todo"), ("search", "報告查詢", "report.view"), ("match", "核對與歸戶", "report.attribute"),
    ("unmatched", "待處理", "report.unmatched"), ("order_new", "送檢登錄", "order.create"), ("alerts", "提醒", "alert.view"),
    ("export", "匯出 HIS", "export"), ("accounts", "帳號管理", "account.manage"), ("units", "單位與項目", "unit.manage"),
    ("audit", "存取紀錄", "audit.view"), ("board", "公告", "announcement.view"),
]


def alert_orders(user):
    from django.db.models import Q
    from django.utils import timezone

    qs = Order.objects.exclude(status="cancelled")
    if "clin" not in user.roles:
        qs = qs.filter(dept=user.unit)
    qs = qs.prefetch_related("items", "reports").select_related("dept", "lab")
    return {
        "critical": qs.filter(critical_open=True),
        "overdue": qs.filter(status__in=["waiting", "partial"], due_date__lt=timezone.localdate()),
        "unread": qs.filter(Q(pk__in=services.unread_reports().values("order_id"))),
    }


def site(request):
    user = getattr(request, "user", None)
    page = request.resolver_match.url_name if getattr(request, "resolver_match", None) else ""
    out = {"DEMO_MODE": settings.DEMO_MODE, "TRIAL_MODE": settings.TRIAL_MODE, "page_name": page}
    if not user or not user.is_authenticated or user.must_change_password:
        return out
    counts = {}
    if can(user, "report.attribute"):
        counts["match"] = Report.objects.filter(status="pending").count()
        counts["unmatched"] = Report.objects.filter(status="unmatched").count()
    if can(user, "report.todo"):
        counts["todo"] = Order.objects.filter(lab=user.unit, status__in=["waiting", "partial"]).count()
    if can(user, "alert.view"):
        ids = set()
        for qs in alert_orders(user).values():
            ids |= set(qs.values_list("pk", flat=True))
        counts["alerts"] = len(ids)
        if can(user, "report.unmatched"):
            counts["alerts"] += Report.objects.filter(status="unmatched", critical=True).count()
        out["voided_seen"] = list(services.void_reminders(user)[:20])
        out["corrections"] = list(services.correction_reminders(user)[:20])
    current = request.resolver_match.url_name if request.resolver_match else ""
    news = current_announcements(user)
    counts["board"] = news.exclude(readers=user).count()
    if current in ("todo", "search", "accounts"):  # 各角色登入後的第一頁固定保留看板
        out["board"], out["board_more"] = list(news[:3]), max(news.count() - 3, 0)
        out["show_board"] = True
    elif current != "board":
        important = news.filter(important=True)
        out["board"], out["board_more"] = list(important[:3]), max(important.count() - 3, 0)
    nav = list(NAV)
    if settings.TRIAL_MODE and can(user, "feedback.manage"):
        nav.append(("feedback_list", "問題回報", "feedback.manage"))
        counts["feedback_list"] = Feedback.objects.filter(done=False).count()
    out["nav"] = [(n, label, counts.get(n, 0), n == current) for n, label, perm in nav if can(user, perm)]
    return out
