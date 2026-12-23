from datetime import timedelta

import pyotp
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core import services
from core.auth import DEMO_IDS, demo_password
from core.demo import ITEMS, LABS, fake_pdf
from core.models import CriticalNotice, Report, TestItem, Unit, User


class Command(BaseCommand):
    help = "建立虛構的展示資料。只能在展示模式使用。"

    @transaction.atomic
    def handle(self, **options):
        if not (settings.DEMO_MODE or settings.TRIAL_MODE):
            raise CommandError("只有 DEMO_MODE=1 或 TRIAL_MODE=1 時才能建立虛構資料。")
        if User.objects.filter(national_id="TEST900001").exists():
            if settings.DEMO_MODE:  # 金鑰更換或升級後,讓登入頁顯示的密碼仍然可用
                for u in User.objects.filter(national_id__in=DEMO_IDS):
                    u.set_password(demo_password())
                    u.totp_secret = pyotp.random_base32()
                    if u.must_change_password:
                        u.temp_expires = timezone.now() + timedelta(days=7)
                    u.save()
            self.stdout.write("展示資料已存在,沒有新增資料。")
            return
        units = {n: Unit.objects.get_or_create(name=n, defaults={"kind": k})[0] for n, k in
                 [*[(x, "lab") for x in LABS], *[(x, "dept") for x in ("急診", "內科病房", "外科病房", "檢驗科", "資訊")]]}
        items = {n: TestItem.objects.get_or_create(name=n, defaults={"days": d})[0] for n, d in ITEMS.items()}
        people = {}
        for i, (name, role, unit, first) in enumerate([
                ("測試護理師甲", "med", "急診", 0), ("測試醫檢師乙", "clin", "檢驗科", 0), ("測試代檢人員丙", "lab", "代檢甲醫院", 0),
                ("測試代檢人員丁", "lab", "代檢乙檢驗所", 0), ("測試管理者戊", "admin", "資訊", 0), ("測試新進醫師己", "med", "內科病房", 1)], 1):
            u = User(national_id=f"TEST90000{i}", name=name, roles=[role], unit=units[unit], must_change_password=bool(first),
                     temp_expires=timezone.now() + timedelta(days=7) if first else None)
            if settings.TRIAL_MODE:  # 對外試用:這些人只是虛構資料的登錄人,不能登入
                u.set_unusable_password()
            else:
                u.set_password(demo_password())
                u.totp_secret = pyotp.random_base32()
            u.save()
            people[i] = u
        today = timezone.localdate()

        def order(n, name, its, dept, lab, ago, reason="", dob=None):
            return services.create_order(people[1], {
                "mrn": f"T0001{n:02d}", "national_id": "" if reason else f"TEST0000{n:02d}", "name": name, "birth_date": dob,
                "no_id_reason": reason, "order_date": today - timedelta(days=ago), "dept": units[dept], "lab": units[lab],
                "due_date": None, "his_no": "", "items": [items[x] for x in its]})

        def report(o, its, who, critical=False, hours=2, **wrong):
            data = fake_pdf(o, its, **wrong)
            saved = services.store_files([("final", 0, data, "application/pdf")])
            r = services.make_report(people[who], o, o.lab, [items[x] for x in its], "partial", critical, critical, saved,
                                     services.docs.extract_identity(services.docs.pdf_text(data)), False, False)
            Report.objects.filter(pk=r.pk).update(uploaded_at=timezone.now() - timedelta(hours=hours))
            return r

        report(order(1, "測試病患一", ["血鉀", "血中肌酸酐"], "急診", "代檢甲醫院", 0), ["血鉀", "血中肌酸酐"], 3, critical=True)
        o = order(2, "測試病患二", ["血鉀", "甲狀腺刺激素"], "內科病房", "代檢甲醫院", 1)
        report(o, ["血鉀"], 3)
        order(1, "測試病患一", ["血液培養"], "急診", "代檢甲醫院", 3)
        order(3, "測試病患三", ["維生素 B12"], "外科病房", "代檢乙檢驗所", 5)
        report(order(4, "測試病患四", ["甲狀腺刺激素"], "內科病房", "代檢乙檢驗所", 2), ["甲狀腺刺激素"], 4, hours=30, mrn="T000140")
        report(order(5, "測試新生兒五", ["血中肌酸酐"], "急診", "代檢乙檢驗所", 0, "newborn", today - timedelta(days=1)), ["血中肌酸酐"], 4)
        assert not CriticalNotice.objects.exists()
        if settings.TRIAL_MODE:
            User.objects.filter(pk__in=[u.pk for u in people.values()]).update(is_active=False)
        self.stdout.write("展示資料已建立。")
