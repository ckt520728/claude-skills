"""所有權限規則集中在這裡。畫面和伺服器操作都由此判斷。"""
from functools import wraps

from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.utils import timezone

from .models import Announcement, Order, Report, Role

LAB, MED, CLIN, ADMIN = Role.LAB, Role.MED, Role.CLIN, Role.ADMIN
PERMS = {
    "order.create": {MED, CLIN},
    "order.edit": {MED, CLIN},  # 另受 can_edit_order 限制
    "report.view": {LAB, MED, CLIN},
    "report.upload": {LAB, CLIN},
    "report.todo": {LAB},
    "notice.create": {MED, CLIN},
    "alert.view": {MED, CLIN},
    "report.attribute": {CLIN},
    "report.void": {CLIN},
    "report.unmatched": {CLIN},
    "export": {CLIN},
    "account.manage": {ADMIN},
    "unit.manage": {ADMIN},
    "audit.view": {ADMIN},
    "feedback.create": {LAB, MED, CLIN, ADMIN},  # 只在 TRIAL_MODE 開放
    "feedback.manage": {ADMIN},
    "announcement.view": {LAB, MED, CLIN, ADMIN},
    "announcement.manage": {CLIN, ADMIN},
}


def can(user, action):
    return user.is_authenticated and user.is_active and bool(PERMS[action] & set(user.roles))


def need(action):
    def wrap(view):
        @wraps(view)
        def inner(request, *args, **kwargs):
            if not can(request.user, action):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        inner.required_permission = action
        return inner

    return wrap


def is_lab(user):
    return LAB in user.roles


def visible_orders(user):
    if not can(user, "report.view"):
        return Order.objects.none()
    qs = Order.objects.all()
    return qs.filter(lab=user.unit) if is_lab(user) else qs


def visible_reports(user):
    if not can(user, "report.view"):
        return Report.objects.none()
    qs = Report.objects.exclude(status="voided")
    if is_lab(user):
        return qs.filter(order__lab=user.unit, lab=user.unit)  # 換過代檢單位時,看不到前一個單位的報告
    return qs if CLIN in user.roles else qs.exclude(status="unmatched")


def get_order(user, code):
    order = visible_orders(user).filter(code=code).first()
    if not order:
        raise Http404  # 不透露是否存在
    return order


def can_edit_order(user, order):
    if order.status == "cancelled" or not can(user, "order.edit"):
        return False
    if CLIN in user.roles:
        return True
    return order.dept_id == user.unit_id and not order.reports.exists()


def can_cancel_order(user, order):
    return can_edit_order(user, order) and not order.current_reports()


def current_announcements(user=None):
    """目前應顯示的公告。未登入時只有指定放在登入頁的公告。"""
    today = timezone.localdate()
    qs = Announcement.objects.filter(withdrawn_at=None, start__lte=today).exclude(end__lt=today)
    if user is None:
        return qs.filter(on_login=True, audience="all")
    return qs.filter(audience__in=["all", user.unit.kind])
