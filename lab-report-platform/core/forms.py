from datetime import datetime, time, timedelta

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.db.models import Q
from django.utils import timezone

from .documents import clean, clean_id
from .models import Announcement, NoIdReason, Order, Role, TestItem, Unit, User

REQ = {"required": "請填寫或選擇「%s」。"}


class Form(forms.Form):
    def __init__(self, *a, **k):
        super().__init__(*a, label_suffix="", **k)
        for f in self.fields.values():
            name = f"「{f.label}」"
            f.error_messages["required"] = REQ["required"] % f.label
            for code in ("invalid_choice", "invalid_list", "invalid_pk_value"):
                f.error_messages[code] = f"{name}的選項已變更或停用,請重新選擇。"
            f.error_messages["invalid"] = f"{name}的格式不正確,請重新填寫。"
            f.error_messages["null_characters_not_allowed"] = f"{name}含有無法使用的字元,請重新填寫。"
            if getattr(f, "max_length", None):
                f.error_messages["max_length"] = f"{name}最多 {f.max_length} 個字,請縮短後再送出。"


def date_field(label, **k):
    return forms.DateField(label=label, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                           **k)


def text(label, n, **k):
    return forms.CharField(label=label, max_length=n, **k)


class SearchForm(Form):
    mrn = text("病歷號", 30, required=False)
    national_id = text("身分證字號", 20, required=False)
    name = text("姓名", 80, required=False)
    code = text("送檢編號", 30, required=False)
    date_from = date_field("開單日期(起)", required=False)
    date_to = date_field("開單日期(迄)", required=False)
    lab = forms.ModelChoiceField(Unit.objects.filter(kind="lab"), label="代檢單位", required=False, empty_label="全部")
    status = forms.ChoiceField(label="狀態", required=False, choices=[("", "全部"), *Order.Status.choices])


class OrderForm(Form):
    mrn = text("病歷號", 30)
    national_id = text("身分證字號", 20, required=False)
    name = text("姓名", 80)
    no_id_reason = forms.ChoiceField(label="沒有證號的原因", required=False, choices=[("", "有證號"), *NoIdReason.choices])
    birth_date = date_field("出生日期(新生兒必填)", required=False)
    order_date = date_field("開單日期")
    dept = forms.ModelChoiceField(Unit.objects.filter(kind="dept", active=True), label="送檢單位", empty_label="請選擇")
    lab = forms.ModelChoiceField(Unit.objects.filter(kind="lab", active=True), label="代檢單位", empty_label="請選擇")
    due_date = date_field("預計回報日(空白時依項目計算)", required=False)
    his_no = text("HIS 單號(選填)", 40, required=False)
    items = forms.ModelMultipleChoiceField(TestItem.objects.filter(active=True), label="檢驗項目",
                                           widget=forms.CheckboxSelectMultiple)

    def __init__(self, *a, order=None, **k):
        super().__init__(*a, **k)
        if order:  # 項目或單位停用後,仍保留這筆送檢原有的選項
            f = self.fields
            f["items"].queryset = TestItem.objects.filter(Q(active=True) | Q(pk__in=order.items.values("pk")))
            f["dept"].queryset = Unit.objects.filter(kind="dept").filter(Q(active=True) | Q(pk=order.dept_id))
            f["lab"].queryset = Unit.objects.filter(kind="lab").filter(Q(active=True) | Q(pk=order.lab_id))

    def clean_mrn(self):
        return clean_id(self.cleaned_data["mrn"])

    def clean_national_id(self):
        return clean_id(self.cleaned_data["national_id"])

    def clean_name(self):
        return clean(self.cleaned_data["name"])

    def clean_birth_date(self):
        d = self.cleaned_data["birth_date"]
        if d and d > timezone.localdate():
            raise forms.ValidationError("出生日期不能是未來的日期,請重新選擇。")
        return d

    def clean_order_date(self):
        d = self.cleaned_data["order_date"]
        if d > timezone.localdate():
            raise forms.ValidationError("開單日期不能是未來的日期,請重新選擇。")
        return d

    def clean(self):
        d = super().clean()
        if d.get("due_date") and d.get("order_date") and d["due_date"] < d["order_date"]:
            raise forms.ValidationError("預計回報日不能早於開單日期,請修改其中一個日期。")
        return d


class OrderEditForm(OrderForm):
    reason = text("修改理由", 200)


class UploadForm(Form):
    lab = forms.ModelChoiceField(Unit.objects.filter(kind="lab"), label="代檢單位", required=False)
    items = forms.ModelMultipleChoiceField(TestItem.objects.none(), label="檢驗項目")
    kind = forms.ChoiceField(label="上傳類型", required=False, choices=[("", ""), ("partial", ""), ("correction", "")])
    critical = forms.BooleanField(label="危急值", required=False)
    called = forms.BooleanField(label="已打電話", required=False)

    def __init__(self, *a, items, **k):
        super().__init__(*a, **k)
        self.fields["items"].queryset = items


class DocForm(Form):
    """報告原件上的病患資料。"""

    name = text("姓名", 80)
    mrn = text("病歷號", 30)
    national_id = text("身分證字號", 20, required=False)
    birth_date = date_field("出生日期", required=False)
    date = date_field("報告日期", required=False)
    ok = forms.BooleanField(label="已對照原件", error_messages={})

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["ok"].error_messages["required"] = "請先逐項對照報告原件,再勾選確認。"

    def clean_mrn(self):
        return clean_id(self.cleaned_data["mrn"])

    def clean_national_id(self):
        return clean_id(self.cleaned_data["national_id"])

    def clean_name(self):
        return clean(self.cleaned_data["name"])


class NoticeForm(Form):
    date = date_field("日期")
    received = forms.TimeField(label="接獲電話時間", widget=forms.TimeInput(attrs={"type": "time"}))
    doctor = text("通知的醫師", 60)
    notified = forms.TimeField(label="通知醫師時間", widget=forms.TimeInput(attrs={"type": "time"}))
    read_back = forms.BooleanField(label="醫師已複誦確認", required=False)

    def clean(self):
        d = super().clean()
        if self.errors:
            return d
        a, b = (timezone.make_aware(datetime.combine(d["date"], d[k] or time())) for k in ("received", "notified"))
        if b < a:
            b += timedelta(days=1)  # 跨過午夜
        if a > timezone.now() or b > timezone.now():
            raise forms.ValidationError("通知時間不能晚於現在,請重新確認日期和時間。")
        return {"received_at": a, "notified_at": b, "doctor": clean(d["doctor"]), "read_back": d["read_back"]}


class ReasonForm(Form):
    reason = text("理由", 200)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["reason"].error_messages["required"] = "請填寫理由後再送出。"


DUPLICATE = "這個身分證字號已經建檔。請到帳號管理找到這個人,需要時重設密碼或重新啟用。"


class AccountForm(Form):
    national_id = text("身分證字號(登入帳號)", 20)
    name = text("姓名", 60)
    unit = forms.ModelChoiceField(Unit.objects.filter(active=True), label="單位", empty_label="請選擇")
    roles = forms.MultipleChoiceField(label="角色(可多選)", choices=Role.choices, widget=forms.CheckboxSelectMultiple)

    def clean_national_id(self):
        v = clean_id(self.cleaned_data["national_id"])
        if User.objects.filter(national_id=v).exists():
            raise forms.ValidationError(DUPLICATE)
        return v

    def clean(self):
        d = super().clean()
        if d.get("unit") and d.get("roles"):
            if (d["unit"].kind == "lab") != ("lab" in d["roles"]) or ("lab" in d["roles"] and len(d["roles"]) > 1):
                raise forms.ValidationError("角色與單位不符:代檢單位人員必須屬於代檢單位,且不能兼任院內角色。請重新選擇單位或角色。")
        return d


class AccountEditForm(AccountForm):
    """帳號(身分證字號)不能改;姓名、單位和角色可以。"""

    def __init__(self, *a, account, **k):
        super().__init__(*a, **k)
        del self.fields["national_id"]
        self.fields["unit"].queryset = Unit.objects.filter(Q(active=True) | Q(pk=account.unit_id))


class PasswordForm(Form):
    old = forms.CharField(label="目前密碼", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    new = forms.CharField(label="新密碼", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                          help_text="至少 12 個字元,不可包含身分證字號,也不要使用常見密碼。")
    again = forms.CharField(label="再次輸入新密碼", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def __init__(self, *a, user, **k):
        self.user = user
        super().__init__(*a, **k)

    def clean(self):
        d = super().clean()
        if d.get("old") and not self.user.check_password(d["old"]):
            raise forms.ValidationError("目前密碼不正確,請重新輸入。忘記密碼請洽系統管理者重設。")
        if d.get("new") and d.get("again"):
            if d["new"] != d["again"]:
                raise forms.ValidationError("兩次輸入的新密碼不同,請重新輸入。")
            if d["new"] == d.get("old"):
                raise forms.ValidationError("新密碼不能和目前密碼相同,請換一組密碼。")
            validate_password(d["new"], self.user)
        return d


class AnnouncementForm(Form):
    title = text("標題", 60)
    body = forms.CharField(label="內容", max_length=1000, widget=forms.Textarea(attrs={"rows": 5}),
                           error_messages={"max_length": "「內容」最多 1000 個字,請縮短後再發布。"})
    audience = forms.ChoiceField(label="顯示對象", choices=Announcement.Audience.choices)
    start = date_field("開始日期")
    end = date_field("結束日期(空白表示顯示到撤下為止)", required=False)
    important = forms.BooleanField(label="重要公告(顯示在每一頁上方)", required=False)
    on_login = forms.BooleanField(label="也顯示在登入頁(未登入的人也看得到)", required=False)

    def clean(self):
        d = super().clean()
        if d.get("end") and d["end"] < timezone.localdate():
            raise forms.ValidationError("結束日期已經過去,公告不會顯示。請改選今天或之後的日期。")
        if d.get("end") and d.get("start") and d["end"] < d["start"]:
            raise forms.ValidationError("結束日期不能早於開始日期,請重新選擇。")
        if d.get("on_login") and d.get("audience") not in (None, "all"):
            raise forms.ValidationError("登入頁任何人都看得到,只有對象為「全部使用者」的公告可以放在登入頁。請修改對象或取消勾選。")
        return d


class FeedbackForm(Form):
    text = forms.CharField(label="遇到什麼問題?", max_length=2000, widget=forms.Textarea(attrs={"rows": 6}),
                           error_messages={"max_length": "最多 2000 個字,請縮短後再送出。"})
    page = forms.CharField(max_length=60, required=False, widget=forms.HiddenInput)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["text"].error_messages["required"] = "請先寫下遇到的問題,再按送出。"
