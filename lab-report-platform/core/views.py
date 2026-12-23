import hashlib
from io import BytesIO

import pyotp
import qrcode
import qrcode.image.svg
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_not_required
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import get_resolver
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from . import auth, documents, forms, services
from .adapters import get_storage
from .audit import log
from .context import alert_orders
from .crypto import decrypt, encrypt
from .models import (Announcement, AuditLog, Feedback, Order, OrderRevision, Patient, ReadReceipt, Report, ReportFile, TestItem, Unit, UploadDraft,
                     User)
from .perms import can, can_cancel_order, can_edit_order, current_announcements, get_order, is_lab, need, visible_orders, visible_reports

LIST = ("dept", "lab")


def _post(request):
    return request.POST if request.method == "POST" else None


def _number(text):
    return text.isascii() and text.isdigit() and len(text) < 10


def error_text(form):
    return " ".join(dict.fromkeys(e for errs in form.errors.values() for e in errs))


# ---------- 登入 ----------

def home(request):
    for perm, name in (("report.todo", "todo"), ("report.view", "search"), ("account.manage", "accounts")):
        if can(request.user, perm):
            return redirect(name)
    return redirect("password")


def _enter(request, user, how):
    request.session.pop("pending", None)
    login(request, user)
    log(request, "登入", detail=how)
    if auth.limit_devices(request, user):
        log(request, "超過裝置上限,登出其他裝置")
        messages.info(request, f"這個帳號最多同時在 {settings.MAX_DEVICES} 台裝置登入,已登出最久沒使用的裝置。若不是您本人登入,請立即更改密碼並通知系統管理者。")
    return redirect("home")


@login_not_required
@sensitive_post_parameters()
def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    error = ""
    if request.method == "POST":
        national_id = request.POST.get("national_id", "")[:40]
        user = auth.check_password(request, national_id, request.POST.get("password", "")[:200])
        if not user:
            known = User.objects.filter(national_id=auth.normalize_id(national_id)).first()
            log(request, "登入失敗", user=known, detail="" if known else "帳號未建檔")
            error = auth.LOGIN_ERROR
        elif not auth.needs_second_factor(request, user):
            auth.clear_failures(national_id)
            return _enter(request, user, "院內,密碼")
        elif not user.totp_cipher and not auth.may_enroll(request, user):
            log(request, "登入失敗", user=user, detail="尚未設定驗證器")
            error = "這個帳號尚未設定手機驗證器,無法從院外登入。請先在院內登入後,到「更改密碼」頁設定。"
        else:
            request.session.cycle_key()
            request.session["pending"] = {"uid": user.pk, "at": timezone.now().timestamp()}
            return redirect("otp" if user.totp_cipher else "otp_setup")
    demo = User.objects.filter(national_id__in=auth.DEMO_IDS, is_active=True).select_related("unit") if settings.DEMO_MODE else []
    return render(request, "core/login.html", {"error": error, "demo": demo, "news": current_announcements()[:3],
                                               "max_devices": settings.MAX_DEVICES,
                                               "demo_password": auth.demo_password() if settings.DEMO_MODE else ""}, status=400 if error else 200)


def _pending(request):
    p = request.session.get("pending")
    if not p or timezone.now().timestamp() - p["at"] > 600:
        return None
    return auth.Backend().get_user(p["uid"])  # 停用或非展示模式的展示帳號會得到 None


@login_not_required
def otp(request):
    user = _pending(request)
    if not user or not user.totp_cipher:
        return redirect("login")
    error = ""
    if request.method == "POST":
        if not auth.is_locked(user.national_id) and auth.verify_totp(user, request.POST.get("code")):
            auth.clear_failures(user.national_id)
            return _enter(request, user, "密碼與驗證器")
        auth.record_failure(user.national_id)
        log(request, "登入失敗", user=user, detail="驗證碼錯誤")
        if auth.is_locked(user.national_id):
            request.session.flush()
            messages.error(request, auth.LOGIN_ERROR)
            return redirect("login")
        error = "驗證碼不正確或已使用過。請等手機顯示新的號碼後再輸入。"
    return render(request, "core/otp.html", {"error": error}, status=400 if error else 200)


def _qr(user, secret):
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.name, issuer_name="示範醫院檢驗報告平台")
    out = BytesIO()
    qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=12).save(out)
    return mark_safe(out.getvalue().decode().split("?>", 1)[-1])


@login_not_required
def otp_setup(request):
    """首次登入時設定;醫護人員也可在院內登入後自行設定。"""
    inside = request.user.is_authenticated
    if inside and request.user.must_change_password:
        return redirect("password")
    user = request.user if inside else _pending(request)
    allowed = user and not user.totp_cipher and (auth.is_internal(request) if inside else auth.may_enroll(request, user))
    if not allowed:
        return redirect("home" if inside else "login")
    secret = request.session.get("new_totp")
    if not secret:
        secret = pyotp.random_base32()
        request.session["new_totp"] = secret = encrypt(secret)
    plain = decrypt(secret)
    error = ""
    if request.method == "POST":
        if auth.verify_totp(user, request.POST.get("code"), plain):
            user.refresh_from_db()
            user.totp_secret = plain
            user.save(update_fields=["totp_cipher"])
            request.session.pop("new_totp", None)
            auth.clear_failures(user.national_id)
            log(request, "設定驗證器", user=user)
            if inside:
                messages.success(request, "手機驗證器已設定完成。")
                return redirect("password")
            return _enter(request, user, "密碼與驗證器")
        error = "驗證碼不正確。請確認手機時間是自動設定,再輸入目前顯示的號碼。"
    return render(request, "core/otp_setup.html", {"error": error, "qr": _qr(user, plain), "secret": plain},
                  status=400 if error else 200)


@login_not_required
@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        log(request, "登出")
    logout(request)
    return redirect("login")


@sensitive_post_parameters()
def password(request):
    user = request.user
    form = forms.PasswordForm(_post(request), user=user)
    if request.method == "POST" and form.is_valid():
        user.set_password(form.cleaned_data["new"])
        user.must_change_password, user.temp_expires = False, None
        user.save()
        update_session_auth_hash(request, user)
        log(request, "更改密碼")
        messages.success(request, "密碼已更改。")
        return redirect("home")
    can_setup = not user.must_change_password and not user.totp_cipher and auth.is_internal(request)
    return render(request, "core/password.html", {"form": form, "can_setup": can_setup},
                  status=400 if form.errors else 200)


# ---------- 查詢與檢視 ----------

@need("report.view")
def search(request):
    """條件用 POST 傳送並存在伺服器端,網址不會出現病患資料。"""
    if request.method == "POST":
        if "clear" in request.POST:
            request.session.pop("search", None)
            return redirect("search")
        form = forms.SearchForm(request.POST)
        if form.is_valid():
            request.session["search"] = {k: v for k, v in request.POST.items() if k in form.fields and v}
            log(request, "查詢報告", detail="條件:" + ("、".join(
                forms.SearchForm().fields[k].label for k in request.session["search"]) or "全部"))
            return redirect("search")
        qs = Order.objects.none()
    else:
        form = forms.SearchForm(request.session.get("search", {}))
        form.is_valid()
        d = form.cleaned_data
        qs = visible_orders(request.user)
        if d.get("mrn"):
            qs = qs.filter(mrn=documents.clean_id(d["mrn"]))
        if d.get("national_id"):
            qs = qs.filter(national_id__iexact=documents.clean_id(d["national_id"]))
        if d.get("name"):
            qs = qs.filter(name__contains=documents.clean(d["name"]))
        if d.get("code"):
            qs = qs.filter(code__icontains=documents.clean_id(d["code"]))
        if d.get("date_from"):
            qs = qs.filter(order_date__gte=d["date_from"])
        if d.get("date_to"):
            qs = qs.filter(order_date__lte=d["date_to"])
        if d.get("lab"):
            qs = qs.filter(lab=d["lab"])
        if d.get("status"):
            qs = qs.filter(status=d["status"])
    if is_lab(request.user):
        del form.fields["lab"]
    page = Paginator(qs.select_related(*LIST).prefetch_related("items", "reports"), 50).get_page(request.GET.get("page"))
    if request.method == "GET":
        log(request, "查看報告清單", detail=f"第 {page.number} 頁,共 {page.paginator.count} 筆")
    return render(request, "core/search.html", {"form": form, "page": page, "error": error_text(form)})


def _mark_read(user, reports):
    ReadReceipt.objects.bulk_create([ReadReceipt(report=r, user=user) for r in reports], ignore_conflicts=True)


@need("report.view")
def order_view(request, code):
    user = request.user
    order = get_order(user, code)
    reports = list(visible_reports(user).filter(order=order).select_related("uploaded_by", "attributed_by")
                   .prefetch_related("items", "files"))
    current = [r for r in reports if r.status in Report.ACTIVE]
    unseen = [r for r in current if not r.reads.filter(user=user).exists()]
    _mark_read(user, unseen)
    ReadReceipt.objects.filter(user=user, report__order=order, report__status__in=["voided", "superseded"]).update(void_seen=True)
    log(request, "檢視報告" if current else "檢視送檢", order.code)
    return render(request, "core/order.html", {
        "order": order, "current": current, "old": [r for r in reports if r.status == "superseded"],
        "missing": order.missing_items(), "can_edit": can_edit_order(user, order),
        "can_cancel": can_cancel_order(user, order), "can_upload": can(user, "report.upload") and order.status != "cancelled",
        "can_notice": can(user, "notice.create") and order.status != "cancelled"
                      and (order.critical_open or bool(order.missing_items())),
        "voided": 0 if is_lab(user) else order.reports.filter(status="voided").count(),
        "can_attribute": can(user, "report.attribute"),
        "revisions": order.revisions.select_related("by") if can(user, "order.edit") else OrderRevision.objects.none(),
        "notices": order.notices.select_related("by")})


def _send(f, data, name, download):
    r = HttpResponse(data, content_type=f)
    r["Content-Disposition"] = f'{"attachment" if download else "inline"}; filename="{name}"'
    r["X-Content-Type-Options"] = "nosniff"
    return r


@need("report.view")
def report_file(request, pk):
    f = get_object_or_404(ReportFile.objects.select_related("report__order"), pk=pk)
    if not visible_reports(request.user).filter(pk=f.report_id).exists():
        raise Http404
    download = "download" in request.GET
    data = get_storage().read(f.key)
    if documents.sha256(data) != f.sha256:
        log(request, "檔案內容異常", f.report.ref)
        return render(request, "core/error.html", {"title": "檔案內容異常", "text":
                      "這個檔案與上傳時不同,已停止開啟。請通知系統管理者,並向代檢單位取得原始報告。"}, status=500)
    log(request, "下載報告" if download else "開啟報告檔案", f.report.ref)
    _mark_read(request.user, [f.report])
    ext = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/heic": "heic"}[f.content_type]
    code = f.report.order.code if f.report.order else "unmatched"
    return _send(f.content_type, data, f"{code}_R{f.report_id}_{f.role}{f.page or ''}.{ext}", download or ext == "heic")


# ---------- 送檢登錄 ----------

def _ack(warnings):
    return hashlib.sha256("|".join(warnings).encode()).hexdigest()[:16]


def _order_form(request, form, title, save, order=None):
    warnings, error = [], ""
    if request.method == "POST":
        if form.is_valid():
            d = form.cleaned_data
            error = services.identity_errors(d)
            if not error:
                warnings = services.order_warnings(d, order)
                if not warnings or request.POST.get("ack") == _ack(warnings):
                    try:
                        return save(d)
                    except services.Problem as e:
                        error, warnings = str(e), []
        else:
            error = error_text(form)
    return render(request, "core/order_form.html", {
        "form": form, "title": title, "warnings": warnings, "ack": _ack(warnings) if warnings else "", "error": error,
        "order": order}, status=400 if error or warnings else 200)


@need("order.create")
def order_new(request):
    def save(d):
        order = services.create_order(request.user, d)
        log(request, "送檢登錄", order.code)
        messages.success(request, f"已登錄,送檢編號 {order.code}。代檢單位現在可以看到這筆送檢。")
        return redirect("order", order.code)

    dept = request.user.unit if request.user.unit.kind == "dept" else None
    initial = {"order_date": timezone.localdate(), "dept": dept}
    return _order_form(request, forms.OrderForm(_post(request), initial=initial), "送檢登錄", save)


@need("order.edit")
def order_edit(request, code):
    order = get_order(request.user, code)
    if not can_edit_order(request.user, order):
        messages.error(request, "這筆送檢屬於其他單位、已有報告或已取消,不能修改。請洽檢驗科。")
        return redirect("order", code)

    def save(d):
        services.edit_order(request.user, order, d, d["reason"])
        log(request, "修改送檢登錄", code)
        messages.success(request, "送檢登錄已修改,原資料與理由都已保留。")
        return redirect("order", code)

    initial = {k: getattr(order, k) for k in (*services.IDENTITY, "order_date", "dept", "lab", "due_date", "his_no")}
    initial["items"] = order.items.all()
    return _order_form(request, forms.OrderEditForm(_post(request), initial=initial, order=order), "修改送檢登錄", save, order)


@need("order.edit")
@require_POST
def order_cancel(request, code):
    order = get_order(request.user, code)
    form = forms.ReasonForm(request.POST)
    try:
        if not form.is_valid():
            raise services.Problem(error_text(form))
        services.cancel_order(request.user, order, form.cleaned_data["reason"])
        log(request, "取消送檢", code)
        messages.success(request, "這筆送檢已取消。")
    except services.Problem as e:
        messages.error(request, str(e))
    return redirect("order", code)


@need("order.create")
@require_POST
def patient_lookup(request):
    p = Patient.objects.filter(mrn=documents.clean_id(request.POST.get("mrn", ""))).first()
    log(request, "帶出病患資料", detail="找到" if p else "無資料")
    if not p:
        return JsonResponse({})
    return JsonResponse({"national_id": p.national_id, "name": p.name, "no_id_reason": p.no_id_reason,
                         "birth_date": str(p.birth_date or "")})


@need("notice.create")
def notice(request, code):
    order = get_order(request.user, code)
    if order.status == "cancelled":
        messages.error(request, "這筆送檢已取消,不能填寫通知紀錄。")
        return redirect("order", code)
    now = timezone.localtime()
    form = forms.NoticeForm(_post(request), initial={
        "date": now.date(), "received": now.strftime("%H:%M"), "notified": now.strftime("%H:%M")})
    if request.method == "POST" and form.is_valid():
        services.add_notice(request.user, order, form.cleaned_data)
        log(request, "填寫危急值通知", code)
        messages.success(request, "危急值通知紀錄已儲存。")
        return redirect("order", code)
    return render(request, "core/notice.html", {"order": order, "form": form, "error": error_text(form)},
                  status=400 if form.errors else 200)


# ---------- 上傳 ----------

@need("report.todo")
def todo(request):
    qs = visible_orders(request.user).filter(status__in=["waiting", "partial"]).order_by("-critical_open", "-has_critical", "due_date", "id")
    log(request, "查看尚未回報清單")
    page = Paginator(qs.select_related(*LIST).prefetch_related("items", "reports"), 50).get_page(request.GET.get("page"))
    return render(request, "core/todo.html", {"page": page})


@need("report.upload")
def upload(request, code=None):
    user = request.user
    order = get_order(user, code) if code else None
    if order and order.status == "cancelled":
        messages.error(request, "這筆送檢已取消,不能上傳。")
        return redirect("order", code)
    items = order.items.all() if order else TestItem.objects.filter(active=True)
    lab = order.lab if order else (user.unit if is_lab(user) else None)
    form = forms.UploadForm(_post(request), items=items)
    error = ""
    if request.method == "POST":
        if form.is_valid():
            d = form.cleaned_data
            try:
                report, d2 = services.upload(user, order, request.FILES.getlist("files"), list(d["items"]), d["kind"],
                                             d["critical"], d["called"], lab or d["lab"])
                if d2:
                    log(request, "上傳照片待核對", code or "待處理")
                    return redirect("draft", d2.pk)
                return _uploaded(request, report)
            except services.Problem as e:
                error = str(e)
        else:
            error = error_text(form)
    active = order.current_reports() if order else []
    missing = order.missing_items() if order else []
    same = (visible_orders(user).filter(mrn=order.mrn, status__in=["waiting", "partial"]).exclude(pk=order.pk)
            .prefetch_related("items") if order else [])
    if request.method == "POST":
        checked = set(request.POST.getlist("items"))
    else:
        checked = {str(i.pk) for i in missing} if order else set()
    return render(request, "core/upload.html", {
        "order": order, "items": items, "checked": checked, "active": active, "missing": missing, "same": same,
        "need_lab": lab is None, "form": form, "error": error, "post": request.POST}, status=400 if error else 200)


def _uploaded(request, report):
    log(request, "上傳更正報告" if report.kind == "correction" else "上傳報告", report.ref)
    if report.order:
        messages.success(request, "報告已上傳,狀態為「待確認」。")
        return redirect("order", report.order.code)
    messages.success(request, "報告已上傳至「待處理」,由檢驗科找出對應的送檢。")
    return redirect("home")


def _own_draft(request, pk):
    return get_object_or_404(UploadDraft, pk=pk, by=request.user)


@need("report.upload")
def draft(request, pk):
    d = _own_draft(request, pk)
    if request.method == "POST" and "discard" in request.POST:
        try:
            services.drop_draft(d)
        except services.Problem as e:
            messages.error(request, str(e))
            return redirect("home")
        log(request, "取消照片上傳", d.order.code if d.order else "待處理")
        messages.success(request, "已取消,照片沒有上傳。")
        return redirect("upload", d.order.code) if d.order else redirect("upload_unmatched")
    form = forms.DocForm(_post(request), initial=d.extracted)
    error, ack = "", ""
    if request.method == "POST":
        if form.is_valid():
            c = form.cleaned_data
            bad = services.compare(d.order, {**c, "birth_date": c["birth_date"] or (d.order.birth_date or "")}) if d.order else []
            ack = _ack(bad) if bad else ""
            if bad and request.POST.get("ack") != ack:
                error = f"{'、'.join(bad)}與送檢登錄不同。請再次對照原圖;若原圖確實如此,請再按一次「確認並上傳」,由檢驗科查明。"
            else:
                try:
                    return _uploaded(request, services.confirm_draft(request.user, d, c))
                except services.Problem as e:
                    error = str(e)
        else:
            error = error_text(form)
    return render(request, "core/draft.html", {"draft": d, "form": form, "error": error, "ack": ack},
                  status=400 if error else 200)


@need("report.upload")
def draft_file(request, pk):
    d = _own_draft(request, pk)
    f = next(x for x in d.files if x["role"] == "final")
    log(request, "開啟照片草稿", d.order.code if d.order else "待處理")
    return _send("application/pdf", get_storage().read(f["key"]), f"draft{pk}.pdf", False)


# ---------- 核對與歸戶 ----------

@need("report.attribute")
def match(request):
    log(request, "查看待核對清單")
    qs = (Report.objects.filter(status="pending").select_related("order", "lab").prefetch_related("items")
          .order_by("-critical", "uploaded_at"))
    return render(request, "core/match.html", {"page": Paginator(qs, 50).get_page(request.GET.get("page"))})


@need("report.attribute")
def check(request, pk):
    r = get_object_or_404(Report.objects.select_related("order", "uploaded_by"), pk=pk, order__isnull=False)
    if r.status != "pending":
        messages.error(request, "這份報告已由其他人處理,不需要再核對。")
        return redirect("match")
    form = forms.DocForm(_post(request), initial={
        "mrn": r.doc_mrn, "national_id": r.doc_national_id, "name": r.doc_name, "birth_date": r.doc_birth_date})
    bad, error = [], ""
    if request.method == "POST":
        if form.is_valid():
            try:
                bad = services.attribute(request.user, r, form.cleaned_data)
                if not bad:
                    log(request, "歸戶", r.ref)
                    messages.success(request, f"{r.order.code} 的報告已歸戶。")
                    return redirect("match")
                log(request, "歸戶未通過", r.ref, "不一致:" + "、".join(bad))
            except services.Problem as e:
                messages.error(request, str(e))
                return redirect("match")
        else:
            error = error_text(form)
    else:
        log(request, "核對報告", r.ref)
        _mark_read(request.user, [r])
    return render(request, "core/check.html", {"r": r, "order": r.order, "form": form, "bad": bad, "error": error},
                  status=400 if bad or error else 200)


@need("report.void")
@require_POST
def void(request, pk):
    r = get_object_or_404(Report, pk=pk)
    form = forms.ReasonForm(request.POST)
    try:
        if not form.is_valid():
            raise services.Problem(error_text(form))
        services.void_report(request.user, r, form.cleaned_data["reason"])
        log(request, "作廢報告", r.ref)
        messages.success(request, "報告已作廢。代檢單位可以重新上傳。")
    except services.Problem as e:
        messages.error(request, str(e))
    return redirect("order", r.order.code) if r.order else redirect("unmatched")


@need("report.unmatched")
def unmatched(request):
    qs = Report.objects.filter(status="unmatched").select_related("lab", "uploaded_by").prefetch_related("items", "files").order_by("-critical", "id")
    log(request, "查看待處理清單")
    return render(request, "core/unmatched.html", {"reports": qs})


@need("report.unmatched")
def link(request, pk):
    r = get_object_or_404(Report.objects.select_related("lab"), pk=pk, status="unmatched")
    orders = list(Order.objects.filter(lab=r.lab, status__in=["waiting", "partial"]).select_related(*LIST)
                  .prefetch_related("items", "reports__items").order_by("-order_date"))
    wanted = set(r.items.all())
    orders = [o for o in orders if wanted <= set(o.missing_items())]
    orders.sort(key=lambda o: not (r.doc_mrn and o.mrn == r.doc_mrn))
    if request.method == "POST":
        try:
            order = next((o for o in orders if o.code == request.POST.get("order")), None)
            if not order:
                raise services.Problem("請先選擇一筆送檢紀錄。若清單中沒有,請返回後補登送檢。")
            services.link_report(request.user, r, order)
            r.refresh_from_db()
            log(request, "對應待處理報告", r.ref)
            messages.success(request, "已對應到送檢紀錄,請接著核對。")
            return redirect("check", r.pk)
        except services.Problem as e:
            messages.error(request, str(e))
    log(request, "查看可對應的送檢", r.ref)
    return render(request, "core/link.html", {"r": r, "orders": orders, "file": r.files.filter(role="final").first()})


# ---------- 提醒與匯出 ----------

@need("alert.view")
def alerts(request):
    a = alert_orders(request.user)
    log(request, "查看提醒")
    urgent = Report.objects.filter(status="unmatched", critical=True).count() if can(request.user, "report.unmatched") else 0
    return render(request, "core/alerts.html", {"urgent": urgent, "sections": [
        ("危急值未通知", "請立即確認醫師已知悉,並填寫通知紀錄。", a["critical"]),
        ("逾期未回報", "已超過預計回報日,請聯絡代檢單位。", a["overdue"]),
        ("超過 24 小時未讀", "報告已回來,但送檢單位還沒有人看過。", a["unread"])]})


@need("export")
def export(request):
    if request.method == "POST":
        ids = [int(i) for i in request.POST.getlist("reports") if _number(i)]
        try:
            batch, data = services.export(request.user, ids)
            for r in batch.reports.select_related("order"):
                log(request, "匯出 HIS", r.ref, f"批次 {batch.pk}")
            return _send("application/zip", data, f"his-export-{batch.pk}.zip", True)
        except services.Problem as e:
            messages.error(request, str(e) if ids else "請至少選取一份報告。")
            return redirect("export")
    qs = (Report.objects.filter(status="attributed").select_related("order", "attributed_by").prefetch_related("items"))
    log(request, "查看匯出清單")
    if request.GET.get("show") != "all":
        qs = qs.filter(exported_at=None)
    return render(request, "core/export.html", {"page": Paginator(qs.order_by("-attributed_at"), 100).get_page(request.GET.get("page")),
                                                "show_all": request.GET.get("show") == "all",
                                                "recalled": services.recalled_exports()})


@need("export")
@require_POST
def recalled(request, pk):
    r = get_object_or_404(Report.objects.exclude(exported_at=None), pk=pk, status="voided", recalled_at=None)
    r.recalled_at = timezone.now()
    r.save(update_fields=["recalled_at"])
    log(request, "確認已通知 HIS 停用舊報告", r.ref)
    messages.success(request, "已記錄。這份報告不再列在匯出提醒中。")
    return redirect("export")


# ---------- 系統管理 ----------

@need("account.manage")
def accounts(request):
    log(request, "查看帳號清單")
    return render(request, "core/accounts.html", {"users": User.objects.select_related("unit")})


def _show_password(request, user, password):
    return render(request, "core/temp_password.html", {"account": user, "password": password})


@need("account.manage")
def account_new(request):
    form = forms.AccountForm(_post(request))
    if request.method == "POST" and form.is_valid():
        user = User(**form.cleaned_data)
        password = auth.issue_temp_password(user)
        User.objects.bulk_create([user], ignore_conflicts=True)
        saved = User.objects.get(national_id=user.national_id)
        if saved.password == user.password:
            log(request, "建立帳號", f"帳號#{saved.pk}")
            return _show_password(request, saved, password)
        form.add_error("national_id", forms.DUPLICATE)
    return render(request, "core/account_new.html", {"form": form, "error": error_text(form)},
                  status=400 if form.errors else 200)


@need("account.manage")
def account_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    form = forms.AccountEditForm(_post(request), account=user, initial={"name": user.name, "unit": user.unit, "roles": user.roles})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        if user == request.user and "admin" not in d["roles"]:
            form.add_error("roles", "不能移除自己的系統管理者角色,請由其他管理者操作。")
        else:
            changed = [form.fields[k].label for k in ("name", "unit", "roles") if getattr(user, k) != d[k]]
            user.name, user.unit, user.roles = d["name"], d["unit"], d["roles"]
            user.save(update_fields=["name", "unit", "roles"])
            log(request, "修改帳號", f"帳號#{user.pk}", "修改:" + ("、".join(changed) or "無"))
            messages.success(request, f"已儲存 {user.name} 的帳號資料。")
            return redirect("accounts")
    return render(request, "core/account_edit.html", {"form": form, "account": user, "error": error_text(form)},
                  status=400 if form.errors else 200)


@need("account.manage")
@require_POST
def account_reset(request, pk):
    with transaction.atomic():
        user = get_object_or_404(User.objects.select_for_update(), pk=pk)
        password = auth.issue_temp_password(user)
        both = "totp" in request.POST
        if both:
            user.totp_secret = ""
        user.save()
    auth.clear_failures(user.national_id)
    log(request, "重設密碼與驗證器" if both else "重設密碼", f"帳號#{user.pk}")
    return _show_password(request, user, password)


@need("account.manage")
@require_POST
def account_toggle(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user == request.user:
        messages.error(request, "不能停用自己的帳號,請由其他管理者操作。")
        return redirect("accounts")
    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    log(request, "啟用帳號" if user.is_active else "停用帳號", f"帳號#{user.pk}")
    messages.success(request, f"已{'啟用' if user.is_active else '停用'} {user.name} 的帳號。")
    return redirect("accounts")


@need("unit.manage")
def units(request):
    if request.method == "POST":
        name = documents.clean(request.POST.get("name", ""))[:60]
        what = request.POST.get("what")
        days = request.POST.get("days", "")
        pk = request.POST.get("id", "")
        pk = int(pk) if _number(pk) else 0
        try:
            if what == "toggle_unit":
                u = get_object_or_404(Unit, pk=pk)
                u.active = not u.active
                u.save()
                log(request, "啟用單位" if u.active else "停用單位", u.name)
            elif what == "toggle_item":
                i = get_object_or_404(TestItem, pk=pk)
                i.active = not i.active
                i.save()
                log(request, "啟用檢驗項目" if i.active else "停用檢驗項目", i.name)
            elif not name:
                raise services.Problem("請填寫名稱後再新增。")
            elif what in ("lab", "dept"):
                if Unit.objects.filter(name=name).exists():
                    raise services.Problem("這個單位已存在。請在清單中找到它,若已停用可重新啟用。")
                Unit.objects.create(name=name, kind=what)
                log(request, "新增單位", name)
            elif what == "item":
                if not _number(days) or int(days) > 365:
                    raise services.Problem("預計回報天數請填 0 到 365 的整數。")
                item, new = TestItem.objects.update_or_create(name=name, defaults={"days": int(days)})
                log(request, "新增檢驗項目" if new else "修改檢驗項目", name)
            else:
                raise services.Problem("無法辨識這項操作,請重新整理頁面後再試一次。")
            messages.success(request, "已儲存。")
        except services.Problem as e:
            messages.error(request, str(e))
        return redirect("units")
    return render(request, "core/units.html", {
        "labs": Unit.objects.filter(kind="lab"), "depts": Unit.objects.filter(kind="dept"), "items": TestItem.objects.all()})


@need("audit.view")
def audit_view(request):
    log(request, "查看存取紀錄")
    qs = AuditLog.objects.select_related("user")
    action = request.GET.get("action", "")
    if action:
        qs = qs.filter(action=action)
    return render(request, "core/audit.html", {
        "page": Paginator(qs, 100).get_page(request.GET.get("page")), "action": action,
        "actions": AuditLog.objects.order_by("action").values_list("action", flat=True).distinct()})


# ---------- 電子看板 ----------

@need("announcement.view")
def board(request):
    news = list(current_announcements(request.user).select_related("by__unit"))
    unread = set(current_announcements(request.user).exclude(readers=request.user).values_list("pk", flat=True))
    for a in news:
        a.is_new = a.pk in unread
        if a.is_new:
            a.readers.add(request.user)
    manage = can(request.user, "announcement.manage")
    history = Announcement.objects.select_related("by", "withdrawn_by").order_by("-id") if manage else Announcement.objects.none()
    return render(request, "core/board.html", {
        "news": news, "manage": manage, "page": Paginator(history, 50).get_page(request.GET.get("page"))})


@need("announcement.manage")
def announcement_new(request):
    form = forms.AnnouncementForm(_post(request), initial={"start": timezone.localdate(), "audience": "all"})
    if request.method == "POST" and form.is_valid():
        a = Announcement.objects.create(by=request.user, **form.cleaned_data)
        log(request, "發布公告", f"公告#{a.pk}")
        messages.success(request, "公告已發布。" if a.state == "顯示中" else f"公告已建立,將從 {a.start} 開始顯示。")
        return redirect("board")
    return render(request, "core/announcement_new.html", {"form": form, "error": error_text(form)},
                  status=400 if form.errors else 200)


@need("announcement.manage")
@require_POST
def announcement_withdraw(request, pk):
    get_object_or_404(Announcement, pk=pk)
    if Announcement.objects.filter(pk=pk, withdrawn_at=None).update(withdrawn_at=timezone.now(), withdrawn_by=request.user):
        log(request, "撤下公告", f"公告#{pk}")
        messages.success(request, "公告已撤下,使用者不會再看到。")
    else:
        messages.error(request, "這則公告先前已經撤下,不需要再操作。")
    return redirect("board")


# ---------- 試用:回報問題 ----------

def _trial_only():
    if not settings.TRIAL_MODE:
        raise Http404


@need("feedback.create")
def feedback(request):
    _trial_only()
    known = {p.name for p in get_resolver().url_patterns[0].url_patterns}
    page = request.POST.get("page") or request.GET.get("page", "")
    page = page if page in known else ""
    form = forms.FeedbackForm(_post(request), initial={"page": page})
    if request.method == "POST" and form.is_valid():
        f = Feedback.objects.create(by=request.user, text=form.cleaned_data["text"], page=page,
                                    browser=request.headers.get("User-Agent", "")[:200])
        log(request, "回報問題", f"問題#{f.pk}")
        messages.success(request, "謝謝,問題已送出。")
        return redirect("home")
    return render(request, "core/feedback.html", {"form": form, "error": error_text(form)}, status=400 if form.errors else 200)


@need("feedback.manage")
def feedback_list(request):
    _trial_only()
    qs = Feedback.objects.select_related("by__unit")
    return render(request, "core/feedback_list.html", {"page": Paginator(qs, 50).get_page(request.GET.get("page"))})


@need("feedback.manage")
@require_POST
def feedback_toggle(request, pk):
    _trial_only()
    f = get_object_or_404(Feedback, pk=pk)
    f.done = not f.done
    f.save(update_fields=["done"])
    log(request, "標示問題已處理" if f.done else "重新開啟問題", f"問題#{f.pk}")
    return redirect("feedback_list")


# ---------- 錯誤頁 ----------

def _error(request, status, title, text):
    return render(request, "core/error.html", {"title": title, "text": text}, status=status)


def error400(request, exception=None):
    return _error(request, 400, "資料格式不正確", "系統無法處理這次送出的內容。請返回上一頁,確認後再試一次。")


def error403(request, exception=None):
    if request.user.is_authenticated:
        log(request, "拒絕存取", request.resolver_match.url_name if request.resolver_match else "")
    return _error(request, 403, "沒有權限", "您的帳號不能使用這項功能。若工作上需要,請洽系統管理者。")


def error404(request, exception=None):
    return _error(request, 404, "找不到資料", "這筆資料不存在,或您沒有查看的權限。請返回清單重新選擇。")


def error500(request):
    return HttpResponse(
        "<!DOCTYPE html><html lang='zh-Hant'><meta charset='utf-8'><title>系統發生錯誤</title><h1>系統發生錯誤</h1>"
        "<p>這次操作可能沒有完成。請返回清單確認後再試;若持續發生,請通知系統管理者。</p>", status=500)


def csrf_failure(request, reason=""):
    return _error(request, 403, "頁面已過期", "為了安全,這次操作沒有執行。請重新整理頁面後再試一次。")
