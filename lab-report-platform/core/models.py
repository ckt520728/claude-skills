import re

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models.functions import Upper
from django.utils import timezone

from .crypto import decrypt, encrypt


class Role(models.TextChoices):
    LAB = "lab", "代檢單位"
    MED = "med", "醫護人員"
    CLIN = "clin", "檢驗科"
    ADMIN = "admin", "系統管理者"


class Unit(models.Model):
    class Kind(models.TextChoices):
        DEPT = "dept", "院內單位"
        LAB = "lab", "代檢單位"

    name = models.CharField("名稱", max_length=60, unique=True)
    kind = models.CharField("類別", max_length=4, choices=Kind)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class UserManager(BaseUserManager):
    def get_by_natural_key(self, username):
        return self.get(national_id=username)


class User(AbstractBaseUser):
    national_id = models.CharField("身分證字號", max_length=20, unique=True)
    name = models.CharField("姓名", max_length=60)
    roles = ArrayField(models.CharField(max_length=5, choices=Role))
    unit = models.ForeignKey(Unit, models.PROTECT)
    is_active = models.BooleanField(default=True)
    must_change_password = models.BooleanField(default=True)
    temp_expires = models.DateTimeField(null=True, blank=True)
    totp_cipher = models.TextField(blank=True)
    totp_last_step = models.BigIntegerField(default=0)

    USERNAME_FIELD = "national_id"
    objects = UserManager()

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name

    @property
    def totp_secret(self):
        return decrypt(self.totp_cipher) if self.totp_cipher else ""

    @totp_secret.setter
    def totp_secret(self, value):
        self.totp_cipher = encrypt(value) if value else ""

    @property
    def role_text(self):
        return "、".join(Role(r).label for r in self.roles)

    @property
    def masked_id(self):
        return mask(self.national_id)


class LoginAttempt(models.Model):
    """以帳號的雜湊計數,不存在的帳號也同樣鎖定,避免透露帳號是否存在。"""

    key = models.CharField(max_length=64, unique=True)
    failures = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True)


class TestItem(models.Model):
    __test__ = False
    name = models.CharField("檢驗項目", max_length=80, unique=True)
    days = models.PositiveIntegerField("預計回報天數", default=1)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class NoIdReason(models.TextChoices):
    NEWBORN = "newborn", "新生兒"
    UNKNOWN = "unknown", "身分不明"


def mask(value):
    if not value:
        return ""
    return value[:3] + "*" * max(len(value) - 6, 2) + value[-3:] if len(value) > 6 else value[0] + "***"


class Identity(models.Model):
    national_id = models.CharField("身分證字號", max_length=20, blank=True)
    name = models.CharField("姓名", max_length=80)
    birth_date = models.DateField("出生日期", null=True, blank=True)
    no_id_reason = models.CharField("沒有證號的原因", max_length=8, choices=NoIdReason, blank=True)

    class Meta:
        abstract = True

    @property
    def masked_id(self):
        return mask(self.national_id) if self.national_id else f"無({self.get_no_id_reason_display()})"


class Patient(Identity):
    mrn = models.CharField("病歷號", max_length=30, unique=True)


class Order(Identity):
    """送檢紀錄。身分欄位是登錄當時的資料,不隨病患主檔改變。"""

    class Status(models.TextChoices):
        WAITING = "waiting", "待回報"
        PARTIAL = "partial", "部分回報"
        REPORTED = "reported", "全部回報"
        DONE = "done", "已完成"
        CANCELLED = "cancelled", "已取消"

    code = models.CharField("送檢編號", max_length=30, unique=True, null=True)
    patient = models.ForeignKey(Patient, models.PROTECT, related_name="orders")
    mrn = models.CharField("病歷號", max_length=30, db_index=True)
    order_date = models.DateField("開單日期", db_index=True)
    dept = models.ForeignKey(Unit, models.PROTECT, related_name="sent_orders", verbose_name="送檢單位")
    lab = models.ForeignKey(Unit, models.PROTECT, related_name="lab_orders", verbose_name="代檢單位")
    items = models.ManyToManyField(TestItem, verbose_name="檢驗項目")
    due_date = models.DateField("預計回報日")
    his_no = models.CharField("HIS 單號", max_length=40, blank=True)
    status = models.CharField(max_length=10, choices=Status, default=Status.WAITING, db_index=True)
    has_critical = models.BooleanField(default=False)
    critical_open = models.BooleanField(default=False)
    prior_identity = models.JSONField(null=True)  # 補登證號或真實姓名前的資料
    supplemented = models.BooleanField(default=False)  # 曾補登過;之後再改姓名一律重新核對
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-critical_open", "-has_critical", "-order_date", "-id"]
        indexes = [models.Index(Upper("national_id"), name="order_nid_upper")]

    @property
    def overdue(self):
        return self.status in ("waiting", "partial") and self.due_date < timezone.localdate()

    def current_reports(self):
        return [r for r in self.reports.all() if r.status in Report.ACTIVE]

    def missing_items(self):
        done = {i.pk for r in self.current_reports() for i in r.items.all()}
        return [i for i in self.items.all() if i.pk not in done]


class OrderRevision(models.Model):
    order = models.ForeignKey(Order, models.PROTECT, related_name="revisions")
    before = models.JSONField()
    after = models.JSONField()
    reason = models.CharField(max_length=200)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-id"]


class Report(models.Model):
    class Kind(models.TextChoices):
        FULL = "full", "完整報告"
        PARTIAL = "partial", "分批報告"
        CORRECTION = "correction", "更正報告"

    class Status(models.TextChoices):
        UNMATCHED = "unmatched", "待處理"
        PENDING = "pending", "待確認"
        ATTRIBUTED = "attributed", "已歸戶"
        SUPERSEDED = "superseded", "已被更正"
        VOIDED = "voided", "已作廢"

    ACTIVE = ("pending", "attributed")

    order = models.ForeignKey(Order, models.PROTECT, null=True, related_name="reports")
    lab = models.ForeignKey(Unit, models.PROTECT)
    kind = models.CharField(max_length=10, choices=Kind)
    version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING, db_index=True)
    items = models.ManyToManyField(TestItem)
    critical = models.BooleanField(default=False)
    replaced_by = models.ForeignKey("self", models.PROTECT, null=True, related_name="replaces")
    # 報告原件上的病患資料
    doc_mrn = models.CharField(max_length=30, blank=True)
    doc_national_id = models.CharField(max_length=20, blank=True)
    doc_name = models.CharField(max_length=80, blank=True)
    doc_birth_date = models.DateField(null=True)
    doc_date = models.DateField(null=True)
    doc_confirmed = models.BooleanField(default=False)  # 已由人員對照原件
    from_photo = models.BooleanField(default=False)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="+")
    uploaded_at = models.DateTimeField(default=timezone.now)
    attributed_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, null=True, related_name="+")
    attributed_at = models.DateTimeField(null=True)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, null=True, related_name="+")
    voided_at = models.DateTimeField(null=True)
    void_reason = models.CharField(max_length=200, blank=True)
    exported_at = models.DateTimeField(null=True)
    needs_reexport = models.BooleanField(default=False)
    recalled_at = models.DateTimeField(null=True)  # 匯出後作廢,已確認通知 HIS 端停用

    class Meta:
        ordering = ["id"]
        constraints = [models.CheckConstraint(
            condition=models.Q(order__isnull=False) | models.Q(status__in=["unmatched", "voided"]),
            name="report_has_order_unless_unmatched")]

    @property
    def ref(self):
        return f"{self.order.code if self.order else '待處理'}/R{self.pk}"


class ReportFile(models.Model):
    class Role(models.TextChoices):
        FINAL = "final", "報告"
        ORIGINAL = "original", "原始檔"

    report = models.ForeignKey(Report, models.PROTECT, related_name="files")
    role = models.CharField(max_length=8, choices=Role)
    page = models.PositiveIntegerField(default=0)
    key = models.CharField(max_length=80, unique=True)
    sha256 = models.CharField(max_length=64)
    size = models.PositiveBigIntegerField()
    content_type = models.CharField(max_length=40)

    class Meta:
        ordering = ["role", "page"]


class UploadDraft(models.Model):
    """照片辨識後、人員確認前的暫存。確認前不會成為正式報告。"""

    order = models.ForeignKey(Order, models.CASCADE, null=True)
    lab = models.ForeignKey(Unit, models.PROTECT)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE)
    payload = models.JSONField()
    files = models.JSONField()
    extracted = models.JSONField()
    blurry = models.JSONField(default=list)
    created_at = models.DateTimeField(default=timezone.now)


class CriticalNotice(models.Model):
    order = models.ForeignKey(Order, models.PROTECT, related_name="notices")
    reports = models.ManyToManyField(Report, related_name="notices")
    received_at = models.DateTimeField("接獲電話時間")
    doctor = models.CharField("通知的醫師", max_length=60)
    notified_at = models.DateTimeField("通知醫師時間")
    read_back = models.BooleanField("醫師已複誦確認", default=False)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]


class ReadReceipt(models.Model):
    report = models.ForeignKey(Report, models.CASCADE, related_name="reads")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE)
    at = models.DateTimeField(default=timezone.now)

    void_seen = models.BooleanField(default=False)  # 報告作廢後,本人是否已看過說明

    class Meta:
        constraints = [models.UniqueConstraint(fields=["report", "user"], name="one_read_per_user")]


class ExportBatch(models.Model):
    reports = models.ManyToManyField(Report)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT)
    at = models.DateTimeField(default=timezone.now)
    sha256 = models.CharField(max_length=64)
    result = models.CharField(max_length=200)


class AuditLog(models.Model):
    """只能新增。資料庫觸發器與權限都禁止修改和刪除。內容不含姓名或身分證字號。"""

    at = models.DateTimeField(default=timezone.now, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, null=True)
    action = models.CharField(max_length=40, db_index=True)
    target = models.CharField(max_length=80, blank=True)
    detail = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True)

    class Meta:
        ordering = ["-id"]


def valid_national_id(value):
    """台灣身分證字號、新式(數字 8、9)與舊式居留證號的檢查碼。"""
    if not re.fullmatch(r"[A-Z][0-9A-D][0-9]{8}", value) or value[1] in "034567":
        return False
    letters = "ABCDEFGHJKLMNPQRSTUVXYWZIO"
    n = letters.index(value[0]) + 10
    second = value[1] if value[1].isdigit() else str((letters.index(value[1]) + 10) % 10)
    digits = [n // 10, n % 10, int(second), *map(int, value[2:])]
    return sum(d * w for d, w in zip(digits, [1, 9, 8, 7, 6, 5, 4, 3, 2, 1, 1])) % 10 == 0


class Announcement(models.Model):
    """電子看板的公告。撤下而不刪除,保留誰在何時發布。"""

    class Audience(models.TextChoices):
        ALL = "all", "全部使用者"
        DEPT = "dept", "只有院內人員"
        LAB = "lab", "只有代檢單位"

    title = models.CharField(max_length=60)
    body = models.TextField(max_length=1000)
    important = models.BooleanField(default=False)
    audience = models.CharField(max_length=4, choices=Audience.choices, default=Audience.ALL)
    on_login = models.BooleanField(default=False)
    start = models.DateField()
    end = models.DateField(null=True, blank=True)
    by = models.ForeignKey(User, models.PROTECT, related_name="+")
    at = models.DateTimeField(auto_now_add=True)
    withdrawn_by = models.ForeignKey(User, models.PROTECT, null=True, related_name="+")
    withdrawn_at = models.DateTimeField(null=True)
    readers = models.ManyToManyField(User, related_name="+")

    class Meta:
        ordering = ["-important", "-start", "-id"]

    @property
    def state(self):
        today = timezone.localdate()
        if self.withdrawn_at:
            return "已撤下"
        if self.start > today:
            return "尚未開始"
        return "已結束" if self.end and self.end < today else "顯示中"


class Feedback(models.Model):
    """試用期間使用者回報的問題。"""

    text = models.TextField(max_length=2000)
    page = models.CharField(max_length=60, blank=True)
    browser = models.CharField(max_length=200, blank=True)
    by = models.ForeignKey(User, models.PROTECT, related_name="+")
    at = models.DateTimeField(auto_now_add=True)
    done = models.BooleanField(default=False)

    class Meta:
        ordering = ["done", "-id"]
