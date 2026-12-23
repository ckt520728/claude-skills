import os

from django.core.management.base import BaseCommand, CommandError

from core.auth import issue_temp_password, normalize_id
from core.models import AuditLog, Role, Unit, User


class Command(BaseCommand):
    help = "由主機建立帳號(預設為第一個系統管理者),並顯示預設密碼。"

    def add_arguments(self, parser):
        parser.add_argument("national_id")
        parser.add_argument("name")
        parser.add_argument("--role", choices=Role.values, default=Role.ADMIN)
        parser.add_argument("--unit", help="既有單位的名稱")

    def handle(self, national_id, name, role=Role.ADMIN, unit=None, **options):
        national_id = normalize_id(national_id)
        if User.objects.filter(national_id=national_id).exists():
            raise CommandError("這個帳號已存在。")
        if unit:
            unit = Unit.objects.filter(name=unit, active=True).first()
            if not unit:
                raise CommandError("找不到這個單位,請確認名稱。")
        elif role != Role.ADMIN:
            raise CommandError("請用 --unit 指定單位。")
        else:
            unit, _ = Unit.objects.get_or_create(name="資訊", defaults={"kind": "dept"})
        if (unit.kind == "lab") != (role == "lab"):
            raise CommandError("單位和角色不相符:代檢單位人員只能屬於代檢單位。")
        user = User(national_id=national_id, name=name, unit=unit, roles=[role])
        password = issue_temp_password(user)
        preset = os.environ.get("ADMIN_TEMP_PASSWORD")  # 雲端執行時由金鑰服務提供,避免密碼寫進紀錄檔
        if preset:
            user.set_password(preset)
        user.save()
        AuditLog.objects.create(user=user, action="建立帳號", target=f"帳號#{user.pk}", detail="由主機指令建立")
        self.stdout.write("已建立,使用指定的預設密碼。" if preset else f"已建立。預設密碼(7 天內有效,只顯示這一次):{password}")
