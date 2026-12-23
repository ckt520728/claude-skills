"""送檢與報告的業務規則。每個操作都在同一個資料庫交易內完成。"""
import csv
import io
import json
import logging
import zipfile
from datetime import timedelta

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from . import documents as docs
from .adapters import get_his, get_storage
from .models import (CriticalNotice, ExportBatch, Order, OrderRevision, Patient, Report, ReportFile, TestItem, Unit,
                     UploadDraft, valid_national_id)
from .perms import CLIN, can, can_cancel_order, can_edit_order, is_lab

IDENTITY = ("mrn", "national_id", "name", "birth_date", "no_id_reason")


class Problem(Exception):
    """可直接顯示給使用者的說明。"""


# ---------- 狀態 ----------

def outstanding_criticals(order):
    return [r for r in order.reports.filter(status__in=Report.ACTIVE, critical=True) if not r.notices.exists()]


def refresh(order):
    order = Order.objects.prefetch_related("items", "reports__items").get(pk=order.pk)
    active = order.current_reports()
    order.has_critical = any(r.critical for r in active)
    order.critical_open = bool(outstanding_criticals(order))
    if order.status != "cancelled":
        if not active:
            order.status = "waiting"
        elif order.missing_items():
            order.status = "partial"
        elif all(r.status == "attributed" for r in active) and not order.critical_open:
            order.status = "done"
        else:
            order.status = "reported"
    order.save(update_fields=["has_critical", "critical_open", "status"])
    return order


def lock(order):
    return Order.objects.select_for_update().get(pk=order.pk)


# ---------- 送檢登錄 ----------

def identity_errors(d):
    if not d["national_id"] and not d["no_id_reason"]:
        return "請填寫身分證字號,或選擇沒有證號的原因。"
    if d["national_id"] and d["no_id_reason"]:
        return "已填寫身分證字號,請將「沒有證號的原因」改為「有證號」。"
    if d["no_id_reason"] == "newborn" and not d["birth_date"]:
        return "新生兒請填寫出生日期。"
    return ""


def order_warnings(d, exclude=None):
    out = []
    if d["national_id"] and not valid_national_id(d["national_id"]):
        out.append("身分證字號的格式或檢查碼不符。若是臨時證號,請再次對照證件。")
    p = Patient.objects.filter(mrn=d["mrn"]).first()
    if p and (p.name != d["name"] or p.national_id != d["national_id"]):
        out.append("這個病歷號先前登錄的姓名或身分證字號與這次不同,請確認病歷號是否正確。")
    if d["national_id"] and Patient.objects.filter(national_id=d["national_id"]).exclude(mrn=d["mrn"]).exists():
        out.append("這個身分證字號先前登錄在另一個病歷號,請確認病歷號是否正確。")
    items = {i.pk for i in d["items"]}
    same = Order.objects.filter(mrn=d["mrn"], order_date=d["order_date"], lab=d["lab"]).exclude(status="cancelled")
    if exclude:
        same = same.exclude(pk=exclude.pk)
    for o in same.prefetch_related("items"):
        if {i.pk for i in o.items.all()} == items:
            out.append(f"可能重複:送檢編號 {o.code} 的病歷號、開單日期、代檢單位和項目都相同。")
    return out


def _patient(d):
    Patient.objects.bulk_create([Patient(**{k: d[k] for k in IDENTITY})], ignore_conflicts=True)
    return Patient.objects.get(mrn=d["mrn"])


@transaction.atomic
def create_order(user, d):
    order = Order.objects.create(
        patient=_patient(d), **{k: d[k] for k in IDENTITY}, order_date=d["order_date"], dept=d["dept"], lab=d["lab"],
        due_date=d["due_date"] or d["order_date"] + timedelta(days=max(i.days for i in d["items"])),
        his_no=d["his_no"], created_by=user)
    order.items.set(d["items"])
    order.code = f"S{order.order_date:%y%m%d}-{order.pk:04d}"
    order.save(update_fields=["code"])
    return order


def _snapshot(order):
    return {**{k: str(getattr(order, k) or "") for k in IDENTITY}, "order_date": str(order.order_date),
            "dept": order.dept.name, "lab": order.lab.name, "due_date": str(order.due_date), "his_no": order.his_no,
            "items": [i.name for i in order.items.all()]}


@transaction.atomic
def edit_order(user, order, d, reason):
    order = lock(order)
    if not can_edit_order(user, order):
        raise Problem("這筆送檢已有報告或已取消,不能修改。請洽檢驗科。")
    active = order.current_reports()
    if active and (d["lab"] != order.lab or not set(d["items"]) >= {i for r in active for i in r.items.all()}):
        raise Problem("已有報告,不能更換代檢單位或移除已回報的項目。請先作廢報告。")
    before = _snapshot(order)
    identity_changed = any(getattr(order, k) != d[k] for k in IDENTITY)
    # 補登:原本沒有證號的病患取得證號,或身分不明者取得真實姓名。病歷號和已知的出生日期都不能變,否則須重新核對
    got_id = bool(d["national_id"]) and not d["no_id_reason"]
    got_name = order.no_id_reason == "unknown" and d["no_id_reason"] == "unknown" and d["name"] != order.name
    renamed_again = order.supplemented and d["name"] != order.name  # 已補登過一次,再改姓名可能是換了人
    supplement = (bool(order.no_id_reason) and d["mrn"] == order.mrn and (got_id or got_name) and not renamed_again
                  and order.birth_date in (None, d["birth_date"]))
    exported_changed = identity_changed or d["order_date"] != order.order_date or d["dept"] != order.dept
    if supplement and not order.prior_identity:
        order.prior_identity = {k: before[k] for k in IDENTITY}
    order.supplemented = order.supplemented or supplement
    for k in IDENTITY:
        setattr(order, k, d[k])
    done = order.reports.filter(status="attributed")
    if exported_changed:
        done.exclude(exported_at=None).update(needs_reexport=True, exported_at=None)
    if identity_changed:
        same_patient = order.patient.mrn == d["mrn"]
        patient = _patient(d)
        if same_patient:
            for k in IDENTITY:
                setattr(patient, k, d[k])
            patient.save()
        order.patient = patient
        if not supplement:  # 病患改了,先前的核對不再有效
            order.prior_identity = None
            done.update(status="pending", attributed_by=None, attributed_at=None)
    order.order_date, order.dept, order.lab, order.his_no = d["order_date"], d["dept"], d["lab"], d["his_no"]
    order.due_date = d["due_date"] or order.due_date
    order.save()
    order.items.set(d["items"])
    order = Order.objects.get(pk=order.pk)
    OrderRevision.objects.create(order=order, before=before, after=_snapshot(order), reason=reason, by=user)
    return refresh(order)


@transaction.atomic
def cancel_order(user, order, reason):
    order = lock(order)
    if not can_cancel_order(user, order):
        raise Problem("這筆送檢已有報告或已取消,不能取消。請洽檢驗科。")
    before = _snapshot(order)
    order.status = "cancelled"
    order.save(update_fields=["status"])
    OrderRevision.objects.create(order=order, before=before, after={"status": "cancelled"}, reason=reason, by=user)


# ---------- 上傳 ----------

def plan_upload(user, order, items, kind, critical, called, lab=None):
    """檢查這次上傳是否合理。回傳 (報告類型, 會被取代的報告)。"""
    if not can(user, "report.upload"):
        raise Problem("您沒有上傳報告的權限,請洽系統管理者。")
    if not items:
        raise Problem("請選擇這份報告包含的檢驗項目。")
    if critical and not called:
        raise Problem("請先打電話通知送檢單位,再勾選「我已打電話通知送檢單位」。")
    if order is None:
        if not lab or lab.kind != Unit.Kind.LAB:
            raise Problem("請選擇代檢單位。")
        return "full", []
    if is_lab(user) and order.lab_id != user.unit_id:
        raise Problem("找不到這筆送檢,請回到清單重新選擇。")
    if order.status == "cancelled":
        raise Problem("這筆送檢已取消,不能上傳。請洽送檢單位。")
    all_items = set(order.items.all())
    chosen = set(items)
    if not chosen <= all_items:
        raise Problem("所選項目不在這筆送檢中,請重新選擇。")
    active = order.current_reports()
    if not active:
        return ("full" if chosen == all_items else "partial"), []
    if kind == "partial":
        if not chosen <= set(order.missing_items()):
            raise Problem("「補齊其他項目」只能選擇尚未回報的項目。若要修改已回報的項目,請選「更正先前的報告」。")
        return "partial", []
    if kind == "correction":
        old = [r for r in active if set(r.items.all()) & chosen]
        if not old:
            raise Problem("所選項目沒有先前的報告可以更正,請改選「補齊其他項目」。")
        if not {i for r in old for i in r.items.all()} <= chosen:
            raise Problem("更正報告須包含原報告的全部項目,請重新勾選。")
        return "correction", old
    raise Problem("這筆送檢已有報告,請選擇「補齊其他項目」或「更正先前的報告」。")


def store_files(files):
    """files: [(role, page, bytes, content_type)]。任何一步失敗就清除已寫入的檔案。"""
    st, saved = get_storage(), []
    try:
        for role, page, data, ctype in files:
            key = st.save(data)
            saved.append({"role": role, "page": page, "key": key, "sha256": docs.sha256(data), "size": len(data),
                          "content_type": ctype})
            if docs.sha256(st.read(key)) != saved[-1]["sha256"]:
                raise OSError("stored file differs")
    except Exception:
        discard_files(saved)
        raise
    return saved


def discard_files(saved):
    for f in saved:
        try:
            get_storage().delete(f["key"])
        except Exception:
            logging.getLogger(__name__).warning("could not remove stored file")


def make_report(user, order, lab, items, kind, critical, called, saved, doc, confirmed, photo):
    """建立報告。交易失敗時由呼叫端決定是否清除檔案。"""
    with transaction.atomic():
        if order:
            order = lock(order)
            lab = order.lab
        kind, old = plan_upload(user, order, items, kind, critical, called, lab)
        version = 1
        if order:
            version = (order.reports.aggregate(m=Max("version"))["m"] or 0) + 1
        r = Report.objects.create(
            order=order, lab=lab, kind=kind, version=version, status="pending" if order else "unmatched",
            critical=critical, uploaded_by=user, doc_mrn=doc.get("mrn", ""), doc_name=doc.get("name", ""),
            doc_national_id=doc.get("national_id", ""), doc_date=doc.get("date") or None, doc_confirmed=confirmed,
            from_photo=photo)
        r.items.set(items)
        ReportFile.objects.bulk_create([ReportFile(report=r, **f) for f in saved])
        for o in old:
            o.status, o.replaced_by = "superseded", r
            o.save(update_fields=["status", "replaced_by"])
        gone = order.reports.filter(status="voided", items__in=items).exclude(exported_at=None).exists() if order else False
        if gone or any(o.exported_at or o.needs_reexport for o in old):
            r.needs_reexport = True
            r.save(update_fields=["needs_reexport"])
        if order:
            if critical:  # 電話先到、已先填的通知紀錄
                for n in order.notices.filter(reports=None):
                    n.reports.add(r)
            refresh(order)
        return r


def upload(user, order, uploads, items, kind, critical, called, lab=None):
    """PDF 直接成為報告;照片先成為草稿,等人員核對辨識結果。"""
    plan_upload(user, order, items, kind, critical, called, lab)
    if not uploads:
        raise Problem("請選擇報告檔案。")
    if len(uploads) > docs.settings.MAX_PHOTOS:
        raise Problem(f"一次最多 {docs.settings.MAX_PHOTOS} 張照片。請減少張數,或改用 PDF 上傳。")
    try:
        parts = [docs.inspect(f) for f in uploads]
    except docs.BadFile as e:
        raise Problem(str(e)) from e
    pdfs = [p for p in parts if p[1] == "application/pdf"]
    if pdfs and len(parts) > 1:
        raise Problem("一次只能上傳一個 PDF,或多張照片。PDF 和照片不能一起上傳。")
    if pdfs:
        data = pdfs[0][0]
        saved = store_files([("final", 0, data, "application/pdf")])
        try:
            r = make_report(user, order, lab, items, kind, critical, called, saved,
                            docs.extract_identity(docs.pdf_text(data)), False, False)
        except Exception:
            discard_files(saved)
            raise
        return r, None
    done = [docs.process_photo(p[0]) for p in parts]
    images = [d[0] for d in done]
    saved = store_files([("final", 0, docs.to_pdf(images), "application/pdf")]
                        + [("original", i, p[0], p[1]) for i, p in enumerate(parts, 1)])
    try:
        draft = UploadDraft.objects.create(
            order=order, lab=order.lab if order else lab, by=user, files=saved,
            blurry=[i for i, d in enumerate(done, 1) if d[1]],
            payload={"items": [i.pk for i in items], "kind": kind, "critical": critical, "called": called},
            extracted=docs.extract_identity(docs.get_ocr().text(images[0])))
    except Exception:
        discard_files(saved)
        raise
    return None, draft


def confirm_draft(user, draft, doc):
    with transaction.atomic():
        draft = UploadDraft.objects.select_for_update().filter(pk=draft.pk, by=user).first()
        if not draft:
            raise Problem("這份照片已經上傳或已取消,請回到清單查看。")
        p = draft.payload
        items = list(TestItem.objects.filter(pk__in=p["items"]))
        r = make_report(user, draft.order, draft.lab, items, p["kind"], p["critical"], p["called"], draft.files, doc,
                        True, True)
        draft.delete()
        return r




def drop_draft(draft):
    """取消照片。先鎖定並確認草稿還在;已被確認成報告時不能刪檔。"""
    with transaction.atomic():
        d = UploadDraft.objects.select_for_update().filter(pk=draft.pk).first()
        if not d:
            raise Problem("這份照片已經上傳或已取消,請回到清單查看。")
        files = d.files
        d.delete()
    discard_files(files)


# ---------- 核對與歸戶 ----------

def compare(order, doc):
    """回傳不一致的欄位名稱。沒有證號者改用替代資料;補登前後的資料都接受。"""
    current = {k: str(getattr(order, k) or "") for k in IDENTITY}
    best = None
    for ident in [current] + ([order.prior_identity] if order.prior_identity else []):
        keys = [("mrn", "病歷號"), ("name", "姓名")]
        if ident["no_id_reason"] == "newborn":
            keys.append(("birth_date", "出生日期"))
        elif not ident["no_id_reason"]:
            keys.insert(1, ("national_id", "身分證字號"))
        bad = [label for k, label in keys if not doc.get(k) or str(doc[k]) != ident[k]]
        if best is None or len(bad) < len(best):
            best = bad
    return best


@transaction.atomic
def attribute(user, report, doc):
    order = lock(report.order)
    r = Report.objects.select_for_update().get(pk=report.pk)
    if r.status != "pending":
        raise Problem("這份報告已由其他人處理,請重新整理清單。")
    bad = compare(order, doc)
    r.doc_mrn, r.doc_national_id, r.doc_name = doc["mrn"], doc["national_id"], doc["name"]
    r.doc_birth_date, r.doc_confirmed = doc.get("birth_date"), True
    if not bad:
        r.status, r.attributed_by, r.attributed_at = "attributed", user, timezone.now()
    r.save()
    if not bad:
        refresh(order)
    return bad


@transaction.atomic
def void_report(user, report, reason):
    if report.order:
        lock(report.order)
    r = Report.objects.select_for_update().get(pk=report.pk)
    if r.status not in ("pending", "attributed", "unmatched"):
        raise Problem("這份報告已被更正或作廢,不能再次作廢。請重新整理頁面查看目前狀態。")
    r.status, r.voided_by, r.voided_at, r.void_reason = "voided", user, timezone.now(), reason
    r.save()
    if r.order:
        refresh(r.order)


@transaction.atomic
def link_report(user, report, order):
    order = lock(order)
    r = Report.objects.select_for_update().get(pk=report.pk)
    if r.status != "unmatched":
        raise Problem("這份報告已由其他人處理,請重新整理清單。")
    if order.lab_id != r.lab_id or order.status == "cancelled":
        raise Problem("這筆送檢的代檢單位不同或已取消,請重新選擇。")
    if not set(r.items.all()) <= set(order.missing_items()):
        raise Problem("報告的檢驗項目與這筆送檢尚未回報的項目不符,請重新選擇。")
    r.kind = "full" if set(r.items.all()) == set(order.items.all()) else "partial"
    r.version = (order.reports.aggregate(m=Max("version"))["m"] or 0) + 1
    r.order, r.status = order, "pending"
    r.save()
    if r.critical:
        for n in order.notices.filter(reports=None):
            n.reports.add(r)
    refresh(order)


@transaction.atomic
def add_notice(user, order, d):
    order = lock(order)
    n = CriticalNotice.objects.create(order=order, by=user, **d)
    n.reports.set(outstanding_criticals(order))
    refresh(order)
    return n


# ---------- HIS 匯出 ----------

COLUMNS = ["order_code", "mrn", "national_id", "name", "birth_date", "no_id_reason", "order_date", "dept", "lab",
           "items", "kind", "version", "critical", "attributed_by", "attributed_at", "pdf", "sha256"]


def _cell(v):
    v = str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def build_package(reports):
    rows, buf, st = [], io.BytesIO(), get_storage()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for r in reports:
            o = r.order
            f = r.files.get(role="final")
            data = st.read(f.key)
            if docs.sha256(data) != f.sha256:
                raise Problem(f"{r.ref} 的檔案內容與上傳時不同,已停止匯出,請通知系統管理者。")
            pdf = f"{o.code}_v{r.version}_R{r.pk}.pdf"
            z.writestr(pdf, data)
            rows.append({
                "order_code": o.code, "mrn": o.mrn, "national_id": o.national_id, "name": o.name,
                "birth_date": str(o.birth_date or ""), "no_id_reason": o.get_no_id_reason_display() if o.no_id_reason else "",
                "order_date": str(o.order_date), "dept": o.dept.name, "lab": o.lab.name,
                "items": [i.name for i in r.items.all()], "kind": r.get_kind_display(), "version": r.version,
                "critical": r.critical, "attributed_by": r.attributed_by.name,
                "attributed_at": timezone.localtime(r.attributed_at).isoformat(), "pdf": pdf, "sha256": f.sha256})
        z.writestr("manifest.json", json.dumps({"format": "lab-report-export/1", "reports": rows}, ensure_ascii=False, indent=1))
        s = io.StringIO()
        w = csv.DictWriter(s, COLUMNS)
        w.writeheader()
        for row in rows:
            w.writerow({k: _cell("、".join(v) if isinstance(v, list) else v) for k, v in row.items()})
        z.writestr("manifest.csv", s.getvalue().encode("utf-8-sig"))
    return buf.getvalue()


@transaction.atomic
def export(user, ids):
    reports = list(Report.objects.select_for_update(of=("self",)).filter(pk__in=ids, status="attributed")
                   .select_related("order__dept", "order__lab", "attributed_by"))
    if not reports or len(reports) != len(set(ids)):
        raise Problem("所選報告中有未歸戶或已變更的報告,請重新整理後再選取。")
    data = build_package(reports)
    try:
        result = get_his().send(data)
    except Exception as e:
        logging.getLogger(__name__).error("HIS export failed: %s", type(e).__name__)
        raise Problem("匯出失敗,接收端沒有收下檔案。報告狀態未變更,請稍後重試或通知系統管理者。") from e
    batch = ExportBatch.objects.create(by=user, sha256=docs.sha256(data), result=result)
    batch.reports.set(reports)
    Report.objects.filter(pk__in=ids).update(exported_at=timezone.now(), needs_reexport=False)
    return batch, data


def unread_reports():
    from django.db.models import Exists, OuterRef

    from .models import ReadReceipt
    seen = ReadReceipt.objects.filter(report=OuterRef("pk"), user__unit=OuterRef("order__dept"))
    return Report.objects.filter(status__in=Report.ACTIVE, uploaded_at__lt=timezone.now() - timedelta(hours=24)).exclude(Exists(seen))


def correction_reminders(user):
    """看過的舊報告已被更正或作廢後重新上傳,而新報告還沒看過。中間隔了幾版都要提醒。"""
    from django.db.models import Exists, OuterRef

    from .models import ReadReceipt
    if not ({"med", CLIN} & set(user.roles)):
        return Report.objects.none()
    seen = ReadReceipt.objects.filter(
        user=user, report__order=OuterRef("order"), report__status__in=["superseded", "voided"],
        report__items=OuterRef("items"), report__lt=OuterRef("pk"))
    return (Report.objects.filter(Exists(seen), status__in=Report.ACTIVE).exclude(reads__user=user)
            .select_related("order").distinct())


def void_reminders(user):
    """看過的報告已作廢,本人還沒有回去看過。"""
    from django.db.models import Exists, OuterRef, Q

    from .models import ReadReceipt
    if not ({"med", CLIN} & set(user.roles)):
        return Order.objects.none()
    later = Report.objects.filter(order=OuterRef("report__order"), pk__gt=OuterRef("report"), items=OuterRef("report__items"))
    # 看過的是舊版,而取代它的更正版在本人看到前就作廢:目前沒有有效報告
    orphan = Q(report__status="superseded") & Exists(later.filter(status="voided")) & ~Exists(later.filter(status__in=Report.ACTIVE))
    return Order.objects.filter(pk__in=ReadReceipt.objects.filter(
        Q(report__status="voided") | orphan, user=user, void_seen=False).values("report__order"))


def recalled_exports():
    """已匯出後才作廢,而且全部項目還沒有由新報告匯出,也沒有人確認已通知 HIS 端。"""
    out = []
    for r in (Report.objects.filter(status="voided", order__isnull=False, recalled_at=None).exclude(exported_at=None)
              .select_related("order").prefetch_related("items")):
        newer = r.order.reports.filter(pk__gt=r.pk, status__in=Report.ACTIVE).exclude(exported_at=None)
        if set(r.items.all()) - {i for n in newer.prefetch_related("items") for i in n.items.all()}:
            out.append(r)
    return out
