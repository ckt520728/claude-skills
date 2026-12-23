from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import UploadDraft
from core.services import Problem, drop_draft


class Command(BaseCommand):
    help = "清除超過 24 小時未確認的照片草稿。不影響正式報告。"

    def handle(self, **options):
        old = UploadDraft.objects.filter(created_at__lt=timezone.now() - timedelta(hours=24))
        n = 0
        for d in old:
            try:
                drop_draft(d)
                n += 1
            except Problem:  # 剛好被確認或取消
                pass
        self.stdout.write(f"已清除 {n} 份草稿。")
