import ipaddress
import secrets
import time
from datetime import timedelta

import pyotp
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.password_validation import CommonPasswordValidator
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .crypto import keyed_hash
from .models import LoginAttempt, Role, User

LOGIN_ERROR = (
    "帳號或密碼錯誤,或帳號暫時鎖定。連續錯誤 5 次會鎖定 15 分鐘,請稍後再試。"
    "預設密碼超過 7 天會失效,請洽系統管理者重設。"
)


DEMO_IDS = {f"TEST90000{i}" for i in range(1, 7)}


def demo_password():
    """展示帳號的密碼,由本機金鑰算出,不寫在程式裡。只有展示模式會顯示和接受。"""
    return "demo-" + keyed_hash("demo-password")[:12]


class Backend(ModelBackend):
    """離開展示模式後,展示帳號不能登入,已登入的連線也立即失效。"""

    def user_can_authenticate(self, user):
        if user.national_id in DEMO_IDS and not settings.DEMO_MODE:
            return False
        return super().user_can_authenticate(user)


class CommonPassword(CommonPasswordValidator):
    TEXT = "這個密碼太常見,容易被猜中。請改用較長、不常見的密碼。"

    def validate(self, password, user=None):
        try:
            super().validate(password, user)
        except ValidationError as e:
            raise ValidationError(self.TEXT) from e
        if password.isdigit() or password in (password + password)[1:-1]:  # 全部數字,或同一段文字重複
            raise ValidationError(self.TEXT)


class NoNationalIdValidator:
    def validate(self, password, user=None):
        if user and user.national_id.upper() in password.upper():
            raise ValidationError("新密碼不可包含身分證字號,請換一組密碼。")

    def get_help_text(self):
        return "不可包含身分證字號。"


def normalize_id(value):
    return (value or "").strip().upper()


def _key(national_id):
    return keyed_hash("login:" + normalize_id(national_id))


def is_locked(national_id):
    a = LoginAttempt.objects.filter(key=_key(national_id)).first()
    return bool(a and a.locked_until and a.locked_until > timezone.now())


def record_failure(national_id):
    with transaction.atomic():
        LoginAttempt.objects.get_or_create(key=_key(national_id))
        a = LoginAttempt.objects.select_for_update().get(key=_key(national_id))
        if a.locked_until and a.locked_until <= timezone.now():
            a.failures, a.locked_until = 0, None
        a.failures += 1
        if a.failures >= settings.LOCK_AFTER:
            a.locked_until = timezone.now() + timedelta(minutes=settings.LOCK_MINUTES)
        a.save()


def clear_failures(national_id):
    LoginAttempt.objects.filter(key=_key(national_id)).delete()


def check_password(request, national_id, password):
    """成功回傳使用者,任何失敗一律回傳 None。"""
    locked = is_locked(national_id)
    user = authenticate(request, username=normalize_id(national_id), password=password)
    if locked:
        return None
    if user and user.must_change_password and (not user.temp_expires or user.temp_expires < timezone.now()):
        user = None
    if not user:
        record_failure(national_id)
    return user


def limit_devices(request, user):
    """登入後呼叫。超過裝置上限時,登出最久沒使用的連線。回傳登出的數量。"""
    with transaction.atomic():
        User.objects.select_for_update().get(pk=user.pk)  # 同時登入時逐一處理
        request.session.save()
        live = [s for s in Session.objects.filter(expire_date__gt=timezone.now()).order_by("-expire_date")
                if s.session_key != request.session.session_key and s.get_decoded().get("_auth_user_id") == str(user.pk)]
        old = live[max(settings.MAX_DEVICES - 1, 0):]
        Session.objects.filter(pk__in=[s.pk for s in old]).delete()
    return len(old)


def client_ip(request):
    if settings.TRUSTED_PROXY:
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")[-1].strip()
        if forwarded:
            try:
                return str(ipaddress.ip_address(forwarded))
            except ValueError:
                pass
    return request.META.get("REMOTE_ADDR")


def is_internal(request):
    if settings.NETWORK_MODE != "auto":
        return settings.NETWORK_MODE == "internal"
    try:
        ip = ipaddress.ip_address(client_ip(request) or "")
    except ValueError:
        return False
    return any(ip in ipaddress.ip_network(n) for n in settings.INTERNAL_NETWORKS)


def needs_second_factor(request, user):
    return set(user.roles) != {Role.MED} or not is_internal(request)


def may_enroll(request, user):
    """只有持有新發預設密碼的人能設定驗證器;醫護人員還必須在院內。"""
    return user.must_change_password and (set(user.roles) != {Role.MED} or is_internal(request))


def verify_totp(user, code, secret=None):
    code = (code or "").strip()
    if settings.DEMO_MODE and user.national_id.startswith("TEST") and code == "123456":
        return True
    if not (code.isascii() and code.isdigit() and len(code) == 6):
        return False
    totp = pyotp.TOTP(secret or user.totp_secret)
    now_step = int(time.time()) // 30
    with transaction.atomic():
        u = User.objects.select_for_update().get(pk=user.pk)
        for step in (now_step - 1, now_step, now_step + 1):
            if step > u.totp_last_step and secrets.compare_digest(totp.at(step * 30), code):
                User.objects.filter(pk=u.pk).update(totp_last_step=step)
                return True
    return False


def issue_temp_password(user):
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    password = "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(4))
    user.set_password(password)
    user.must_change_password = True
    user.temp_expires = timezone.now() + timedelta(days=settings.TEMP_PASSWORD_DAYS)
    return password
